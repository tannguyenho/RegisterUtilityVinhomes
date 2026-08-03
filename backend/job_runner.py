import asyncio
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update

from backend.auth import account_client
from backend.database import SessionLocal
from backend.db_models import BookingJob, JobLog, ProviderAccount, utc_now
from backend.models import BookingConfig
from backend.vinhomes_client import (
    AuthenticationError,
    BookingCancelledError,
    BookingError,
    UnknownSubmissionError,
)

MAX_ATTEMPTS = 30
LEASE_SECONDS = 300


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _config(job: BookingJob) -> BookingConfig:
    return BookingConfig(
        booking_date=job.booking_date,
        start_time=job.start_time,
        timezone=job.timezone,
        utility_id=job.utility_id,
        time_constraint_id=job.time_constraint_id,
        classify_id=job.classify_id,
        place_id=job.place_id,
        place_utility_id=job.place_utility_id,
        resident_ticket=job.resident_ticket,
        countdown_seconds=job.retry_interval_seconds,
    )


def _success(result: dict[str, Any]) -> bool:
    """Vinhomes Resident answers an accepted booking with a 2xx envelope whose ``code``,
    ``message`` and ``error`` are all null and whose ``data`` is an object. It does
    not return a booking id. Rejections arrive as HTTP 4xx and raise before this
    point, so requiring an id here would mark every real success for manual review.
    """
    response = result.get("response") or {}
    if response.get("error") is not None:
        return False
    if response.get("code") not in (None, "200", 200):
        return False
    if response.get("status") not in (None, "OK"):
        return False
    return isinstance(response.get("data"), dict)


def _message(result: dict[str, Any]) -> str:
    response = result.get("response") or {}
    message = response.get("message") or response.get("status") or response.get("code")
    return str(message or "Vinhomes Resident returned a response")


class JobRunner:
    def __init__(self) -> None:
        self.worker_id = secrets.token_urlsafe(12)
        self.task: asyncio.Task[None] | None = None
        self.stop_event = asyncio.Event()

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.stop_event = asyncio.Event()
            self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self.stop_event.set()
        if self.task and not self.task.done():
            await self.task

    async def _loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                await asyncio.to_thread(self._recover_stale_jobs)
                claimed = await asyncio.to_thread(self._claim_due_job)
                if claimed is not None:
                    await asyncio.to_thread(self._execute, claimed)
                    continue
            except Exception:
                # The next poll can recover from transient database failures.
                pass
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=1)
            except asyncio.TimeoutError:
                continue

    def _claim_due_job(self) -> int | None:
        db = SessionLocal()
        try:
            now = utc_now()
            candidate = db.scalar(
                select(BookingJob.id)
                .where(
                    BookingJob.state.in_(["scheduled", "retry_wait"]),
                    BookingJob.next_attempt_at <= now,
                    BookingJob.cancel_requested_at.is_(None),
                )
                .order_by(BookingJob.next_attempt_at, BookingJob.id)
                .limit(1)
            )
            if candidate is None:
                return None
            claimed_until = now + timedelta(seconds=LEASE_SECONDS)
            result = db.execute(
                update(BookingJob)
                .where(
                    BookingJob.id == candidate,
                    BookingJob.state.in_(["scheduled", "retry_wait"]),
                    BookingJob.cancel_requested_at.is_(None),
                )
                .values(
                    state="running",
                    claimed_by=self.worker_id,
                    lease_until=claimed_until,
                    attempt_count=BookingJob.attempt_count + 1,
                    updated_at=now,
                )
            )
            if result.rowcount != 1:
                db.rollback()
                return None
            db.commit()
            return int(candidate)
        finally:
            db.close()

    def _recover_stale_jobs(self) -> None:
        db = SessionLocal()
        try:
            now = utc_now()
            running = db.scalars(
                select(BookingJob).where(
                    BookingJob.state == "running",
                    BookingJob.lease_until.is_not(None),
                    BookingJob.lease_until < now,
                ).with_for_update(skip_locked=True)
            ).all()
            for job in running:
                if job.cancel_requested_at is not None:
                    job.state = "cancelled"
                    job.result_message = "Recovered a cancelled job after worker restart."
                else:
                    job.state = "retry_wait"
                    job.next_attempt_at = now
                    job.result_message = "Recovered preflight work after worker restart."
                job.claimed_by = None
                job.lease_until = None
                self._log(db, job, "warning", job.result_message)

            submitting = db.scalars(
                select(BookingJob).where(
                    BookingJob.state == "submitting",
                    BookingJob.lease_until.is_not(None),
                    BookingJob.lease_until < now,
                ).with_for_update(skip_locked=True)
            ).all()
            for job in submitting:
                job.state = "manual_review"
                job.claimed_by = None
                job.lease_until = None
                job.result_message = (
                    "Worker restarted during final submission; verify booking history before any new attempt."
                )
                self._log(db, job, "error", job.result_message)
            db.commit()
        finally:
            db.close()

    def _execute(self, job_id: int) -> None:
        db = SessionLocal()
        try:
            job = db.get(BookingJob, job_id)
            if job is None:
                return
            if job.cancel_requested_at is not None:
                job.state = "cancelled"
                job.result_message = "Cancelled before the next attempt."
                self._log(db, job, "info", job.result_message)
                db.commit()
                return
            account = db.get(ProviderAccount, job.account_id)
            if account is None:
                self._finish_error(db, job, "Provider account is unavailable.", terminal=True)
                return
            try:
                client = account_client(db, account)
                result = client.book(
                    _config(job),
                    before_submit=lambda: self._submission_gate(job.id),
                )
                db.refresh(job)
                if _success(result):
                    job.state = "succeeded"
                    job.result_message = _message(result)
                    job.result_json = json.dumps(result, ensure_ascii=False)
                    if job.cancel_requested_at:
                        self._log(
                            db,
                            job,
                            "warning",
                            "Booking succeeded after a stop request because submission had already started.",
                        )
                    else:
                        self._log(db, job, "success", "Booking succeeded. Scheduler stopped.")
                else:
                    # The POST may have been accepted even if its envelope is not
                    # one of the confirmed success shapes. Do not submit again.
                    job.state = "manual_review"
                    job.result_message = "Booking response is not conclusively successful."
                    job.result_json = json.dumps(result, ensure_ascii=False)
                    self._log(db, job, "warning", "Booking outcome requires manual review; no automatic retry.")
                job.lease_until = None
                job.claimed_by = None
                db.commit()
            except AuthenticationError as exc:
                db.refresh(account)
                expiry = _utc(account.access_expires_at) if account.access_expires_at else None
                if not expiry or expiry <= utc_now() + timedelta(minutes=2):
                    self._finish_error(
                        db,
                        job,
                        "Vinhomes Resident session expired. Sign in again before creating a new job.",
                        terminal=True,
                    )
                else:
                    account.access_expires_at = utc_now()
                    self._retry_or_fail(db, job, str(exc))
            except UnknownSubmissionError as exc:
                job.state = "manual_review"
                job.last_error = str(exc)
                job.result_message = "Booking submission outcome is unknown. No retry was sent."
                job.lease_until = None
                job.claimed_by = None
                self._log(db, job, "error", job.result_message)
                db.commit()
            except BookingCancelledError:
                db.refresh(job)
                job.state = "cancelled"
                job.result_message = "Cancelled before the booking request was submitted."
                job.lease_until = None
                job.claimed_by = None
                self._log(db, job, "info", job.result_message)
                db.commit()
            except BookingError as exc:
                self._retry_or_fail(db, job, str(exc))
        finally:
            db.close()

    def _retry_or_fail(self, db, job: BookingJob, message: str) -> None:
        db.refresh(job)
        if job.cancel_requested_at is not None:
            job.state = "cancelled"
            job.result_message = "Cancelled after the current attempt."
            self._log(db, job, "info", job.result_message)
        elif (
            job.attempt_count >= MAX_ATTEMPTS
            or (job.retry_deadline and _utc(job.retry_deadline) <= utc_now())
        ):
            self._finish_error(db, job, message, terminal=True)
            return
        else:
            job.state = "retry_wait"
            job.last_error = message
            job.next_attempt_at = utc_now() + timedelta(seconds=job.retry_interval_seconds)
            self._log(db, job, "warning", f"Attempt failed; retry scheduled: {message}")
        job.lease_until = None
        job.claimed_by = None
        db.commit()

    def _finish_error(self, db, job, message: str, terminal: bool = False) -> None:
        job.state = "failed" if terminal else "retry_wait"
        job.last_error = message
        job.result_message = message
        job.lease_until = None
        job.claimed_by = None
        self._log(db, job, "error", message)
        db.commit()

    @staticmethod
    def _log(db, job: BookingJob, level: str, message: str) -> None:
        db.add(JobLog(user_id=job.user_id, job_id=job.id, level=level, message=message))

    @staticmethod
    def _submission_gate(job_id: int) -> None:
        db = SessionLocal()
        try:
            job = db.scalar(
                select(BookingJob).where(BookingJob.id == job_id).with_for_update()
            )
            if job is None or job.cancel_requested_at is not None:
                raise BookingCancelledError("Booking was cancelled before submission")
            if job.state != "running":
                raise BookingCancelledError("Booking is no longer eligible for submission")
            job.state = "submitting"
            job.lease_until = utc_now() + timedelta(seconds=60)
            db.add(
                JobLog(
                    user_id=job.user_id,
                    job_id=job.id,
                    level="warning",
                    message="Final submission started; a stop request can no longer interrupt it.",
                )
            )
            db.commit()
        finally:
            db.close()
