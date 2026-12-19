"""Vinhomes session handling around the opening instant.

Production 16/12 and 18/12: the access token died ~2–3 minutes after 08:30 while the
stored expiry still looked valid, and on 18/12 the refresh that followed failed while
Vinhomes was overloaded — the job ended as "session expired" although the session
worked again later that morning.
"""

import base64
import os
import unittest
from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault(
    "TOKEN_ENCRYPTION_KEY",
    base64.urlsafe_b64encode(b"test-key-that-is-exactly-32-byte").decode("ascii"),
)

from backend import auth  # noqa: E402
from backend.database import Base  # noqa: E402
from backend.db_models import JobLog, ProviderAccount, User, utc_now  # noqa: E402
from backend.security import SecretBox  # noqa: E402
from backend.vinhomes_client import (  # noqa: E402
    AuthenticationError,
    UpstreamStatusError,
    UpstreamTimeoutError,
    VinhomesClient,
)


def _response(status: int, body: bytes = b"{}") -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = body
    response.headers["content-type"] = "application/json"
    response.url = "https://example.invalid/iam/v0/security/refresh-token"
    return response


class RefreshClassificationTests(unittest.TestCase):
    def _client(self, **request) -> VinhomesClient:
        client = VinhomesClient(access_token="a", refresh_token="r")
        client.http.request = Mock(**request)
        return client

    def test_refresh_timeout_is_transient_not_a_dead_session(self) -> None:
        client = self._client(side_effect=requests.Timeout())
        with self.assertRaises(UpstreamTimeoutError):
            client.refresh()

    def test_refresh_server_error_is_transient_not_a_dead_session(self) -> None:
        client = self._client(return_value=_response(503))
        with self.assertRaises(UpstreamStatusError) as ctx:
            client.refresh()
        self.assertNotIsInstance(ctx.exception, AuthenticationError)
        self.assertEqual(ctx.exception.status_code, 503)

    def test_explicit_refresh_rejection_means_the_session_is_gone(self) -> None:
        for status in (400, 401, 403):
            with self.subTest(status=status):
                with self.assertRaises(AuthenticationError):
                    self._client(return_value=_response(status)).refresh()


class AccountClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        box = SecretBox()
        with self.Session() as db:
            db.add(User(id=1, upstream_subject="1"))
            db.add(ProviderAccount(
                id=1, user_id=1, username_hash="h",
                encrypted_access_token=box.encrypt("old-access", "provider-account:1:access"),
                encrypted_refresh_token=box.encrypt("old-refresh", "provider-account:1:refresh"),
                access_expires_at=utc_now() + timedelta(hours=10),
            ))
            db.commit()

    def _account(self, db) -> ProviderAccount:
        return db.scalar(select(ProviderAccount).where(ProviderAccount.id == 1))

    def test_a_valid_token_is_not_refreshed_on_an_ordinary_call(self) -> None:
        with self.Session() as db, patch.object(VinhomesClient, "refresh") as refresh:
            auth.account_client(db, self._account(db))
        refresh.assert_not_called()

    def test_refresh_ahead_renews_even_when_the_stored_expiry_looks_far_away(self) -> None:
        data = {"accessToken": "new-access", "refreshToken": "new-refresh", "expiresIn": 600}
        with self.Session() as db, patch.object(VinhomesClient, "refresh", return_value=data) as refresh:
            account = self._account(db)
            version = account.token_version
            auth.account_client(db, account, refresh_ahead=True)
        refresh.assert_called_once()
        with self.Session() as db:
            account = self._account(db)
            self.assertEqual(account.token_version, version + 1)
            remaining = (auth._aware(account.access_expires_at) - utc_now()).total_seconds()
            self.assertLess(remaining, 601)
            self.assertEqual(SecretBox().decrypt(account.encrypted_access_token, "provider-account:1:access"),
                             "new-access")

    def test_refresh_ahead_failure_keeps_the_current_token_and_reports_why(self) -> None:
        reasons: list[str] = []
        failure = UpstreamTimeoutError("Vinhomes Resident read request timed out")
        with self.Session() as db, patch.object(VinhomesClient, "refresh", side_effect=failure):
            account = self._account(db)
            version = account.token_version
            client = auth.account_client(db, account, refresh_ahead=True, on_refresh_failure=reasons.append)
        self.assertEqual(client.headers["authorization"], "Bearer old-access")
        self.assertEqual(reasons, ["Vinhomes Resident read request timed out"])
        with self.Session() as db:
            self.assertEqual(self._account(db).token_version, version)

    def test_refresh_ahead_failure_with_an_expired_token_still_raises(self) -> None:
        with self.Session() as db:
            self._account(db).access_expires_at = utc_now() - timedelta(minutes=1)
            db.commit()
        with self.Session() as db, patch.object(VinhomesClient, "refresh", side_effect=AuthenticationError("gone")):
            with self.assertRaises(AuthenticationError):
                auth.account_client(db, self._account(db), refresh_ahead=True, on_refresh_failure=lambda _: None)


class WorkerRefreshTests(unittest.TestCase):
    def setUp(self) -> None:
        from backend import job_runner
        from backend.db_models import BookingJob

        self.job_runner = job_runner
        self.BookingJob = BookingJob
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        patcher = patch.object(job_runner, "SessionLocal", self.Session)
        patcher.start()
        self.addCleanup(patcher.stop)
        with self.Session() as db:
            db.add(User(id=1, upstream_subject="1"))
            db.add(ProviderAccount(id=1, user_id=1, username_hash="h"))
            db.commit()
        self.runner = job_runner.JobRunner()

    def _job(self, starts_in: float) -> int:
        import json

        at = utc_now() + timedelta(seconds=starts_in)
        candidate = {"time_constraint_id": 8, "slot_label": "07:00", "from_time": 8_000, "place_id": 1155,
                     "place_utility_id": 837, "place_name": "Tennis 01"}
        with self.Session() as db:
            job = self.BookingJob(
                user_id=1, account_id=1, idempotency_key=f"k{starts_in}", state="scheduled",
                booking_date="19/12/2026 00:00:00", start_time="08:30:00", utility_id=3, time_constraint_id=8,
                place_id=None, place_utility_id=None, resident_ticket=4, retry_interval_seconds=3,
                scheduled_for=at, next_attempt_at=at, retry_deadline=at + timedelta(hours=2),
                time_constraint_ids="[8]", place_mode="auto", candidates=json.dumps([candidate]),
            )
            db.add(job)
            db.commit()
            return job.id

    def _run(self, job_id: int, account_client: Mock) -> Mock:
        client = Mock(spec=VinhomesClient)
        client.submit_booking.side_effect = lambda prepared, before_submit=None: (
            before_submit() if before_submit else None,
            {"response": {"code": None, "message": None, "error": None, "data": {}}},
        )[1]
        account_client.side_effect = lambda db, account, **kwargs: (
            account_client.hook(kwargs) if hasattr(account_client, "hook") else None,
            client,
        )[1]
        self.assertEqual(self.runner._claim_due_job(), job_id)
        with patch.object(self.job_runner, "account_client", account_client):
            self.job_runner.JobRunner._execute(self.runner, job_id)
        return client

    def test_a_job_claimed_before_the_opening_renews_the_session_first(self) -> None:
        job_id = self._job(starts_in=0.3)
        account_client = Mock()
        self._run(job_id, account_client)
        self.assertTrue(account_client.call_args.kwargs.get("refresh_ahead"))

    def test_a_failed_early_renewal_is_logged_and_the_job_still_fires(self) -> None:
        job_id = self._job(starts_in=0.3)
        account_client = Mock()
        account_client.hook = lambda kwargs: kwargs["on_refresh_failure"]("read request timed out")
        client = self._run(job_id, account_client)
        client.submit_booking.assert_called_once()
        with self.Session() as db:
            messages = [log.message for log in db.scalars(select(JobLog).where(JobLog.job_id == job_id))]
            self.assertEqual(db.get(self.BookingJob, job_id).state, "succeeded")
        self.assertTrue(any("Could not renew" in m and "read request timed out" in m for m in messages), messages)

    def test_a_job_claimed_after_the_opening_does_not_force_a_renewal(self) -> None:
        job_id = self._job(starts_in=-5)
        account_client = Mock()
        self._run(job_id, account_client)
        self.assertFalse(account_client.call_args.kwargs.get("refresh_ahead"))


if __name__ == "__main__":
    unittest.main()
