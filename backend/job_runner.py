import asyncio
import json
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, or_, select, update

from backend.auth import account_client
from backend.database import SessionLocal
from backend.db_models import BookingJob, JobLog, ProviderAccount, utc_now
from backend.models import BookingCandidate, BookingConfig
from backend.vinhomes_client import (
    AuthenticationError,
    BookingCancelledError,
    BookingError,
    BookingRejectedError,
    PreparedBooking,
    VinhomesClient,
    UnknownSubmissionError,
)

MAX_ATTEMPTS = 30
LEASE_SECONDS = 300
# A scheduled job is claimed this many seconds early so every preflight read
# (token refresh, slot, place, ticket info) is done before the opening time and
# only the booking POST remains at the scheduled instant.
PREPARE_LEAD_SECONDS = max(0, min(120, int(os.getenv("BOOKING_PREPARE_LEAD_SECONDS", "45"))))
# How often a waiting job re-reads the stop flag.
CANCEL_POLL_SECONDS = 0.5
# Jobs with a frozen candidate list send at most this many booking POSTs, one at a time,
# each only after the previous one was explicitly rejected (HTTP 4xx).
MAX_SUBMISSIONS = 20
# Courts that still look free after a rejection are retried only this long after the
# opening time (clock skew, or Vinhomes opening a few seconds late).
GRACE_SECONDS = 60
ROUND_PAUSE_SECONDS = 1.0


def _fire_offset() -> timedelta:
    try:
        milliseconds = int(os.getenv("BOOKING_FIRE_OFFSET_MS", "0"))
    except ValueError:
        milliseconds = 0
    return timedelta(milliseconds=max(-2000, min(2000, milliseconds)))


FIRE_OFFSET = _fire_offset()
STOPPED_AFTER_REJECTION = "Stopped after a rejected attempt; no further request sent."


class CandidatesExhausted(Exception):
    """No candidate is left to try; the job ends as failed without another request."""


class SubmissionStateLost(Exception):
    """The row left ``submitting`` while a request was in flight (recovery or an operator
    moved it). Whatever it now says wins: send nothing more and leave the row as it is."""


class WorkerStopping(Exception):
    """The worker is shutting down while a claimed job waits for its start time."""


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
        # Seen by the worker thread while a job waits for its start time.
        self.halt = threading.Event()

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.stop_event = asyncio.Event()
            self.halt = threading.Event()
            self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self.stop_event.set()
        self.halt.set()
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
                    or_(
                        and_(
                            BookingJob.state.in_(["scheduled", "retry_wait"]),
                            BookingJob.next_attempt_at <= now,
                        ),
                        # First attempt only: claim early to prepare before the
                        # opening time. Retries never start early.
                        and_(
                            BookingJob.state == "scheduled",
                            BookingJob.attempt_count == 0,
                            BookingJob.next_attempt_at <= now + timedelta(seconds=PREPARE_LEAD_SECONDS),
                        ),
                    ),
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
            job_id = job.id
            fire_at = _utc(job.next_attempt_at)
            try:
                # Claimed before the opening: renew the Vinhomes session now, while it is
                # quiet, so no token expires mid-run (production lost both 16/12 and 18/12
                # runs to a token that died ~2 minutes after 08:30).
                client = account_client(
                    db,
                    account,
                    refresh_ahead=fire_at > utc_now(),
                    on_refresh_failure=lambda reason: self._log(
                        db,
                        job,
                        "warning",
                        f"Could not renew the Vinhomes Resident session before the opening ({reason}); "
                        "using the current one.",
                    ),
                )
                gate = lambda: self._submission_gate(job_id)  # noqa: E731
                if job.candidates:
                    # Every ID was read when the job was armed: send at the opening
                    # instant without any read in front of the first POST.
                    db.commit()
                    self._wait_until(job_id, fire_at + FIRE_OFFSET)
                    result = self._run_candidates(job, client)
                elif fire_at > utc_now():
                    result = self._prepare_then_fire(db, job, client, fire_at, gate)
                else:
                    result = client.book(_config(job), before_submit=gate)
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
            except SubmissionStateLost:
                # Another actor (recovery → manual_review) owns the row now; do not overwrite it.
                db.rollback()
            except CandidatesExhausted as exc:
                db.refresh(job)
                self._finish_error(db, job, str(exc), terminal=True)
            except BookingCancelledError:
                db.refresh(job)
                job.state = "cancelled"
                job.result_message = (
                    STOPPED_AFTER_REJECTION
                    if job.submission_count
                    else "Cancelled before the booking request was submitted."
                )
                job.lease_until = None
                job.claimed_by = None
                self._log(db, job, "info", job.result_message)
                db.commit()
            except WorkerStopping:
                # Nothing was sent. Hand the job back so the next worker runs it
                # at its scheduled time through the normal path.
                db.refresh(job)
                job.state = "scheduled"
                job.lease_until = None
                job.claimed_by = None
                job.result_message = "Worker restarted before the scheduled time; the job is still armed."
                self._log(db, job, "warning", job.result_message)
                db.commit()
            except BookingError as exc:
                self._retry_or_fail(db, job, str(exc))
        finally:
            db.close()

    def _prepare_then_fire(
        self,
        db,
        job: BookingJob,
        client,
        fire_at: datetime,
        gate,
    ) -> dict[str, Any]:
        """Preflight before the start time, then send only the POST at ``fire_at``.

        If the early preflight fails (for example Vinhomes Resident does not list
        the slot until it opens), nothing is lost: the full preflight runs again
        at ``fire_at``, exactly as a job without early claiming would.
        """
        config = _config(job)
        prepared: PreparedBooking | None = None
        try:
            prepared = client.prepare_booking(config)
            self._log(
                db,
                job,
                "info",
                "Preflight finished early; only the booking request is left for the scheduled time.",
            )
        except AuthenticationError:
            raise
        except BookingError as exc:
            self._log(
                db,
                job,
                "warning",
                f"Early preflight failed; it will run again at the scheduled time: {exc}",
            )
        # End the transaction so no row lock or idle transaction is held while waiting.
        db.commit()
        self._wait_until(job.id, fire_at)
        if prepared is not None:
            return client.submit_booking(prepared, before_submit=gate)
        return client.book(config, before_submit=gate)

    def _run_candidates(self, job: BookingJob, client) -> dict[str, Any]:
        """Send the frozen candidates in order until one is accepted.

        A new POST starts only after the previous one was explicitly rejected (HTTP
        4xx). Anything ambiguous propagates and ends the job in manual review.
        """
        candidates = [BookingCandidate(**item) for item in json.loads(job.candidates or "[]")]
        outcomes: list[str] = json.loads(job.candidate_outcomes) if job.candidate_outcomes else []
        if len(outcomes) != len(candidates):
            outcomes = ["pending"] * len(candidates)
        grace_until = _utc(job.scheduled_for) + FIRE_OFFSET + timedelta(seconds=GRACE_SECONDS)
        last_reason: str | None = None
        while True:
            order = [index for index, outcome in enumerate(outcomes) if outcome in ("pending", "unclear")]
            for position, index in enumerate(order):
                candidate = candidates[index]
                label = f"{candidate.slot_label} · {candidate.place_name}"
                prepared = VinhomesClient.build_prepared(
                    booking_date=job.booking_date,
                    timezone_name=job.timezone,
                    utility_id=job.utility_id,
                    resident_ticket=job.resident_ticket,
                    time_constraint_id=candidate.time_constraint_id,
                    place_id=candidate.place_id,
                    selection={
                        "utilityId": job.utility_id,
                        "timeConstraintId": candidate.time_constraint_id,
                        "placeId": candidate.place_id,
                        "placeUtilityId": candidate.place_utility_id,
                    },
                )
                try:
                    return client.submit_booking(
                        prepared,
                        before_submit=lambda: self._submission_gate(job.id, label),
                    )
                except BookingRejectedError as exc:
                    outcomes[index] = "rejected"
                    last_reason = exc.upstream_message or str(exc)
                    if exc.status_code == 403:
                        # Vinhomes refused the request itself, not this court (19/12: every
                        # court, free or not, got 403). More attempts only look like a bot.
                        self._reopen_after_rejection(job.id, outcomes, f"Rejected {label} ({exc}) → stopping")
                        raise CandidatesExhausted(
                            f"Vinhomes Resident refused the booking request itself ({exc}); "
                            "no further request sent. Book in the Vinhomes app instead."
                        )
                    following = (
                        f"trying {candidates[order[position + 1]].place_name}"
                        if position + 1 < len(order)
                        else "no courts left this round"
                    )
                    self._reopen_after_rejection(
                        job.id, outcomes, f"Rejected {label} ({exc}) → {following}"
                    )
            self._classify(job, client, candidates, outcomes)
            taken = outcomes.count("taken")
            unclear = outcomes.count("unclear")
            self._save_outcomes(
                job.id, outcomes, f"Round finished: {taken} courts taken, {unclear} still look free."
            )
            if not unclear:
                raise CandidatesExhausted("Tried every court in every chosen slot; none could be booked.")
            if utc_now() >= grace_until:
                raise CandidatesExhausted(
                    f'Vinhomes Resident kept rejecting courts that still look free. Last reason: "{last_reason}"'
                )
            self._wait_until(job.id, utc_now() + timedelta(seconds=ROUND_PAUSE_SECONDS))

    @staticmethod
    def _classify(job: BookingJob, client, candidates: list[BookingCandidate], outcomes: list[str]) -> None:
        """Re-read each slot once: a rejected court that is now full or gone was taken."""
        slot_ids = list(
            dict.fromkeys(
                candidates[index].time_constraint_id
                for index, outcome in enumerate(outcomes)
                if outcome == "rejected"
            )
        )
        for slot_id in slot_ids:
            indexes = [
                index
                for index, outcome in enumerate(outcomes)
                if outcome == "rejected" and candidates[index].time_constraint_id == slot_id
            ]
            try:
                places = client.places(job.utility_id, None, candidates[indexes[0]].from_time, slot_id)
            except Exception:  # noqa: BLE001 - an unreadable answer must never strand the job
                for index in indexes:
                    outcomes[index] = "unclear"
                continue
            by_id = {place.id: place for place in places}
            for index in indexes:
                place = by_id.get(candidates[index].place_id)
                outcomes[index] = "taken" if place is None or place.is_full else "unclear"

    @staticmethod
    def _reopen_after_rejection(job_id: int, outcomes: list[str], message: str) -> None:
        """After an explicit rejection, hand the job back to ``running`` unless it was stopped."""
        db = SessionLocal()
        try:
            job = db.scalar(select(BookingJob).where(BookingJob.id == job_id).with_for_update())
            if job is None:
                raise BookingCancelledError("Booking job disappeared")
            if job.state != "submitting":
                db.add(JobLog(user_id=job.user_id, job_id=job.id, level="warning", message=(
                    f"{message.split(' → ')[0]}; the job is now {job.state}, so no further request is sent."
                )))
                db.commit()
                raise SubmissionStateLost(job.state)
            job.candidate_outcomes = json.dumps(outcomes)
            db.add(JobLog(user_id=job.user_id, job_id=job.id, level="warning", message=message))
            if job.cancel_requested_at is not None:
                job.state = "cancelled"
                job.result_message = STOPPED_AFTER_REJECTION
                job.lease_until = None
                job.claimed_by = None
                db.commit()
                raise BookingCancelledError(STOPPED_AFTER_REJECTION)
            job.state = "running"
            job.lease_until = utc_now() + timedelta(seconds=LEASE_SECONDS)
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _save_outcomes(job_id: int, outcomes: list[str], message: str) -> None:
        db = SessionLocal()
        try:
            job = db.get(BookingJob, job_id)
            if job is None:
                return
            job.candidate_outcomes = json.dumps(outcomes)
            db.add(JobLog(user_id=job.user_id, job_id=job.id, level="info", message=message))
            db.commit()
        finally:
            db.close()

    def _wait_until(self, job_id: int, fire_at: datetime) -> None:
        """Sleep until ``fire_at``; stop early if the job is cancelled or the worker halts."""
        next_check = 0.0
        while True:
            remaining = (fire_at - utc_now()).total_seconds()
            if remaining <= 0:
                return
            if self.halt.is_set():
                raise WorkerStopping()
            if time.monotonic() >= next_check:
                if self._cancel_requested(job_id):
                    raise BookingCancelledError("Booking was cancelled before submission")
                next_check = time.monotonic() + CANCEL_POLL_SECONDS
            # Short sleeps near the deadline keep the POST within a few ms of it.
            time.sleep(min(remaining, 0.05 if remaining < 1 else 0.25))

    @staticmethod
    def _cancel_requested(job_id: int) -> bool:
        db = SessionLocal()
        try:
            job = db.get(BookingJob, job_id)
            return job is None or job.cancel_requested_at is not None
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
            # A job claimed early can fail before its start time; its retry must
            # still never run before the scheduled instant.
            job.next_attempt_at = max(
                utc_now() + timedelta(seconds=job.retry_interval_seconds),
                _utc(job.scheduled_for),
            )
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
    def _submission_gate(job_id: int, label: str | None = None) -> None:
        db = SessionLocal()
        try:
            job = db.scalar(
                select(BookingJob).where(BookingJob.id == job_id).with_for_update()
            )
            if job is None or job.cancel_requested_at is not None:
                raise BookingCancelledError("Booking was cancelled before submission")
            if job.state != "running":
                raise BookingCancelledError("Booking is no longer eligible for submission")
            if job.candidates and (job.submission_count or 0) >= MAX_SUBMISSIONS:
                raise CandidatesExhausted(
                    f"Reached the limit of {MAX_SUBMISSIONS} booking requests for this job; none was accepted."
                )
            job.state = "submitting"
            job.submission_count = (job.submission_count or 0) + 1
            job.lease_until = utc_now() + timedelta(seconds=60)
            started = "Final submission started"
            if label:
                started += f" for {label}"
            db.add(
                JobLog(
                    user_id=job.user_id,
                    job_id=job.id,
                    level="warning",
                    message=f"{started}; a stop request can no longer interrupt it.",
                )
            )
            db.commit()
        finally:
            db.close()
