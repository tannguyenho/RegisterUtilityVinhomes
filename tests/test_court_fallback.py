import base64
import json
import os
import unittest
from datetime import date
from unittest.mock import Mock, patch

import requests
from pydantic import ValidationError
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault(
    "TOKEN_ENCRYPTION_KEY",
    base64.urlsafe_b64encode(b"test-key-that-is-exactly-32-byte").decode("ascii"),
)

from backend.config_store import load_config, save_config  # noqa: E402
from backend.database import Base, upgrade_legacy_schema  # noqa: E402
from backend.db_models import User  # noqa: E402
from backend.models import BookingConfig, PlaceItem, TicketInfo, TimeSlotItem  # noqa: E402
from backend.candidates import CandidateError, build_candidates  # noqa: E402
from backend.vinhomes_client import (  # noqa: E402
    AuthenticationError,
    BookingRejectedError,
    PreparedBooking,
    UpstreamStatusError,
    UnknownSubmissionError,
    VinhomesClient,
)


class ClientRejectionTests(unittest.TestCase):
    def _post_with(self, status: int, body: str, content_type: str = "application/json") -> VinhomesClient:
        client = VinhomesClient(access_token="a")
        response = requests.Response()
        response.status_code = status
        response._content = body.encode()
        response.headers["content-type"] = content_type
        response.url = "https://example.invalid/x"
        client.http.request = Mock(return_value=response)
        return client

    def test_rejection_keeps_trimmed_upstream_reason(self) -> None:
        long = "Sân đã được đặt " + "x" * 400
        client = self._post_with(400, json.dumps({"code": "BOOKED", "message": long + "\n"}))
        with self.assertRaises(BookingRejectedError) as ctx:
            client._request("POST", "/utility/v0/customer-utility/booking", retry_safe=False, json={})
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.upstream_code, "BOOKED")
        self.assertLessEqual(len(ctx.exception.upstream_message), 200)
        self.assertTrue(ctx.exception.upstream_message.startswith("Sân đã được đặt"))
        self.assertNotIn("\n", ctx.exception.upstream_message)
        self.assertIn("HTTP 400", str(ctx.exception))
        self.assertIn("Sân đã được đặt", str(ctx.exception))

    def test_error_field_is_used_when_code_is_absent(self) -> None:
        client = self._post_with(409, json.dumps({"error": "SLOT_FULL", "message": None}))
        with self.assertRaises(BookingRejectedError) as ctx:
            client._request("POST", "/x", retry_safe=False, json={})
        self.assertEqual(ctx.exception.upstream_code, "SLOT_FULL")
        self.assertIsNone(ctx.exception.upstream_message)

    def test_rejection_without_json_body_has_empty_reason(self) -> None:
        client = self._post_with(403, "<html>nope</html>", "text/html")
        with self.assertRaises(BookingRejectedError) as ctx:
            client._request("POST", "/x", retry_safe=False, json={})
        self.assertIsNone(ctx.exception.upstream_message)
        self.assertIsNone(ctx.exception.upstream_code)
        self.assertEqual(
            str(ctx.exception), "Vinhomes Resident rejected the booking request (HTTP 403; text/html)"
        )

    def test_rejection_names_the_vinhomes_error_and_response_shape_only(self) -> None:
        body = {"timestamp": "2026-12-19T01:30:01.123+00:00", "status": 403, "error": "Forbidden",
                "path": "/utility/v0/customer-utility/booking"}
        client = self._post_with(403, json.dumps(body))
        client.http.request.return_value.headers["server"] = "nginx/1.25"
        with self.assertRaises(BookingRejectedError) as ctx:
            client._request("POST", "/x", retry_safe=False, json={})
        text = str(ctx.exception)
        self.assertIn('HTTP 403, code "Forbidden"', text)
        self.assertIn("JSON keys: error, path, status, timestamp", text)
        self.assertIn('server "nginx/1.25"', text)
        self.assertNotIn("2026-12-19T01:30:01", text)
        self.assertNotIn("customer-utility", text)

    def test_app_version_headers_come_from_the_environment(self) -> None:
        with patch.dict(os.environ, {"APP_VERSION_NAME": "1.6.2", "APP_USER_AGENT": "Dart/3.10 (dart:io)"}):
            headers = VinhomesClient(access_token="a").headers
        self.assertEqual(headers["app-version-name"], "1.6.2")
        self.assertEqual(headers["user-agent"], "Dart/3.10 (dart:io)")
        with patch.dict(os.environ, {"APP_VERSION_NAME": " ", "APP_USER_AGENT": ""}):
            headers = VinhomesClient(access_token="a").headers
        self.assertEqual(headers["app-version-name"], "1.5.7")
        self.assertEqual(headers["user-agent"], "Dart/3.9 (dart:io)")

    def test_unauthorized_post_is_still_unknown_submission(self) -> None:
        client = self._post_with(401, "{}")
        with self.assertRaises(UnknownSubmissionError):
            client._request("POST", "/x", retry_safe=False, json={})

    def test_build_prepared_matches_prepare_booking_payload(self) -> None:
        config = BookingConfig(
            booking_date="18/01/2026 00:00:00",
            timezone="Asia/Ho_Chi_Minh",
            utility_id=67,
            time_constraint_id=524,
            place_id=567,
            place_utility_id=452,
            resident_ticket=4,
        )
        client = VinhomesClient(access_token="a")
        slots = [TimeSlotItem(id=524, utility_id=67, label="x", from_time=100, to_time=200)]
        with (
            patch.object(client, "booking_times", return_value=slots),
            patch.object(client, "places", return_value=[PlaceItem(id=567, name="A", place_utility_id=452)]),
            patch.object(client, "ticket_info", return_value=TicketInfo()),
        ):
            prepared = client.prepare_booking(config)

        built = VinhomesClient.build_prepared(
            booking_date="18/01/2026 00:00:00",
            timezone_name="Asia/Ho_Chi_Minh",
            utility_id=67,
            resident_ticket=4,
            time_constraint_id=524,
            place_id=567,
            selection={"placeId": 567},
        )
        self.assertEqual(built.payload, prepared.payload)
        self.assertEqual(built.selection, {"placeId": 567})


DATE = "18/01/2026 00:00:00"


class SelectionModelTests(unittest.TestCase):
    def test_legacy_single_slot_config_round_trips(self) -> None:
        config = BookingConfig(
            booking_date=DATE, utility_id=3, time_constraint_id=8, place_id=1155, place_utility_id=837
        )
        self.assertEqual(config.time_constraint_ids, [8])
        self.assertEqual(config.place_mode, "exact")
        self.assertTrue(config.is_complete())

    def test_auto_mode_needs_no_place(self) -> None:
        config = BookingConfig(booking_date=DATE, utility_id=3, time_constraint_ids=[8, 7], place_mode="auto")
        self.assertTrue(config.is_complete())
        self.assertIsNone(config.place_id)
        self.assertEqual(config.time_constraint_id, 8)

    def test_stale_client_slot_choice_wins_over_echoed_list(self) -> None:
        # An old SPA tab echoes the list it was given but changes only time_constraint_id.
        config = BookingConfig(booking_date=DATE, utility_id=3, time_constraint_id=9,
                               time_constraint_ids=[8], place_id=1155, place_utility_id=837)
        self.assertEqual(config.time_constraint_ids, [9])
        self.assertEqual(config.time_constraint_id, 9)

    def test_stale_client_court_choice_forces_exact_mode(self) -> None:
        config = BookingConfig(booking_date=DATE, utility_id=3, time_constraint_ids=[8],
                               place_mode="auto", place_id=1155, place_utility_id=837)
        self.assertEqual(config.place_mode, "exact")
        self.assertEqual(config.place_id, 1155)

    def test_slot_list_is_deduplicated_and_capped(self) -> None:
        self.assertEqual(BookingConfig(time_constraint_ids=[8, 7, 8]).time_constraint_ids, [8, 7])
        with self.assertRaises(ValidationError):
            BookingConfig(time_constraint_ids=[1, 2, 3, 4, 5, 6])
        with self.assertRaises(ValidationError):
            BookingConfig(time_constraint_ids=[0])

    def test_exact_mode_without_place_is_incomplete(self) -> None:
        config = BookingConfig(booking_date=DATE, utility_id=3, time_constraint_ids=[8])
        self.assertFalse(config.is_complete())

    def test_clearing_the_slot_list_clears_the_primary_slot(self) -> None:
        config = BookingConfig(time_constraint_ids=[], time_constraint_id=None)
        self.assertIsNone(config.time_constraint_id)
        self.assertEqual(config.time_constraint_ids, [])


class ConfigStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.Session() as db:
            db.add(User(id=1, upstream_subject="1"))
            db.commit()

    def test_prioritised_slots_and_mode_persist(self) -> None:
        with self.Session() as db:
            save_config(
                db,
                1,
                BookingConfig(booking_date=DATE, utility_id=3, time_constraint_ids=[8, 7], place_mode="auto"),
            )
        with self.Session() as db:
            loaded = load_config(db, 1)
        self.assertEqual(loaded.time_constraint_ids, [8, 7])
        self.assertEqual(loaded.place_mode, "auto")
        self.assertEqual(loaded.time_constraint_id, 8)

    def test_row_saved_before_the_feature_loads_as_one_exact_slot(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO booking_configs (user_id, booking_date, start_time, timezone, utility_id,"
                    " time_constraint_id, place_id, place_utility_id, resident_ticket, countdown_seconds,"
                    " updated_at) VALUES (1, :d, '', 'Asia/Ho_Chi_Minh', 3, 8, 1155, 837, 4, 3,"
                    " CURRENT_TIMESTAMP)"
                ),
                {"d": DATE},
            )
        with self.Session() as db:
            loaded = load_config(db, 1)
        self.assertEqual(loaded.time_constraint_ids, [8])
        self.assertEqual(loaded.place_mode, "exact")

    def test_dev_database_gets_the_new_columns(self) -> None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE booking_configs (id INTEGER PRIMARY KEY, user_id INTEGER)")
            connection.exec_driver_sql("CREATE TABLE booking_jobs (id INTEGER PRIMARY KEY, user_id INTEGER)")
        upgrade_legacy_schema(engine)
        from sqlalchemy import inspect

        configs = {c["name"] for c in inspect(engine).get_columns("booking_configs")}
        jobs = {c["name"] for c in inspect(engine).get_columns("booking_jobs")}
        self.assertTrue({"time_constraint_ids", "place_mode"} <= configs)
        self.assertTrue(
            {"time_constraint_ids", "place_mode", "candidates", "candidate_outcomes", "submission_count"} <= jobs
        )


DAY_MS = 86_400_000


def _slot(slot_id: int, from_time: int, label: str = "06:00 – 07:00") -> TimeSlotItem:
    return TimeSlotItem(id=slot_id, utility_id=3, label=label, from_time=from_time, to_time=from_time + 3_600_000)


def _place(place_id: int, name: str, full: bool = False) -> PlaceItem:
    return PlaceItem(id=place_id, name=name, place_utility_id=place_id - 318, is_full=full)


class CandidateBuilderTests(unittest.TestCase):
    def _client(self, slots, places_by_slot, ticket=None) -> Mock:
        client = Mock(spec=VinhomesClient)
        client.booking_times.return_value = slots
        client.places.side_effect = lambda utility, classify, from_time, tcid: places_by_slot[tcid]
        client.ticket_info.return_value = ticket or TicketInfo()
        return client

    def _config(self, **changes) -> BookingConfig:
        values = {"booking_date": "19/12/2026 00:00:00", "utility_id": 3, "time_constraint_ids": [8, 7],
                  "place_mode": "auto", "resident_ticket": 4}
        values.update(changes)
        return BookingConfig(**values)

    def test_auto_orders_slots_then_courts_in_vinhomes_order(self) -> None:
        client = self._client(
            [_slot(7, 1_000, "07:00 – 08:00"), _slot(8, 2_000)],
            {8: [_place(1153, "Tennis 01"), _place(1155, "Tennis 02", full=True), _place(1152, "Tennis 04")],
             7: [_place(1160, "Tennis 05")]},
        )
        candidates, notes = build_candidates(client, self._config())
        self.assertEqual(
            [(c.time_constraint_id, c.place_id) for c in candidates],
            [(8, 1153), (8, 1155), (8, 1152), (7, 1160)],
        )
        self.assertEqual(candidates[0].from_time, 2_000)
        self.assertEqual(candidates[0].place_name, "Tennis 01")
        self.assertEqual(candidates[0].slot_label, "06:00 – 07:00")
        self.assertEqual(candidates[0].place_utility_id, 1153 - 318)
        self.assertEqual(notes, [])
        client.places.assert_any_call(3, None, 2_000, 8)

    def test_exact_uses_only_configured_court_per_slot(self) -> None:
        client = self._client(
            [_slot(8, 2_000), _slot(7, 1_000)],
            {8: [_place(1153, "A"), _place(1155, "B")], 7: [_place(1155, "B"), _place(1160, "C")]},
        )
        config = self._config(place_mode="exact", place_id=1155, place_utility_id=837)
        candidates, _ = build_candidates(client, config)
        self.assertEqual([(c.time_constraint_id, c.place_id) for c in candidates], [(8, 1155), (7, 1155)])
        self.assertTrue(all(c.place_utility_id == 837 for c in candidates))

    def test_exact_court_missing_from_a_slot_is_a_selection_error(self) -> None:
        client = self._client([_slot(8, 2_000), _slot(7, 1_000)], {8: [_place(1155, "B")], 7: [_place(1160, "C")]})
        with self.assertRaises(CandidateError):
            build_candidates(client, self._config(place_mode="exact", place_id=1155, place_utility_id=837))

    def test_unknown_slot_is_a_selection_error(self) -> None:
        client = self._client([_slot(8, 2_000)], {8: [_place(1153, "A")]})
        with self.assertRaises(CandidateError):
            build_candidates(client, self._config())

    def test_fallback_date_shifts_from_time(self) -> None:
        client = self._client([], {8: [_place(1153, "A")], 7: [_place(1160, "C")]})
        client.booking_times.side_effect = lambda utility, date_text, tz: (
            (_ for _ in ()).throw(UpstreamStatusError("HTTP 400", 400))
            if date_text.startswith("19/12/2026")
            else [_slot(8, 2_000), _slot(7, 1_000)]
        )
        candidates, notes = build_candidates(client, self._config(), today=date(2026, 12, 18))
        self.assertEqual(candidates[0].from_time, 2_000 + DAY_MS)
        client.places.assert_any_call(3, None, 2_000, 8)
        self.assertTrue(any("18/12/2026" in note for note in notes))

    def test_authentication_failure_is_not_hidden_by_the_fallback(self) -> None:
        client = self._client([], {})
        client.booking_times.side_effect = AuthenticationError("expired")
        with self.assertRaises(AuthenticationError):
            build_candidates(client, self._config(), today=date(2026, 12, 18))

    def test_ticket_minimum_violation_blocks_arming(self) -> None:
        client = self._client(
            [_slot(8, 2_000), _slot(7, 1_000)],
            {8: [_place(1153, "A")], 7: [_place(1160, "C")]},
            TicketInfo(details={"minTicket": 6}),
        )
        with self.assertRaises(CandidateError):
            build_candidates(client, self._config())

    def test_unreadable_ticket_info_is_only_noted(self) -> None:
        client = self._client([_slot(8, 2_000), _slot(7, 1_000)], {8: [_place(1153, "A")], 7: [_place(1160, "C")]})
        client.ticket_info.side_effect = UpstreamStatusError("HTTP 400", 400)
        candidates, notes = build_candidates(client, self._config())
        self.assertEqual(len(candidates), 2)
        self.assertTrue(any("ticket" in note.lower() for note in notes))

    def test_candidates_are_capped_at_twenty(self) -> None:
        many = [_place(2000 + i, f"Court {i}") for i in range(15)]
        client = self._client([_slot(8, 2_000), _slot(7, 1_000)], {8: many, 7: many})
        candidates, notes = build_candidates(client, self._config())
        self.assertEqual(len(candidates), 20)
        self.assertTrue(any("20" in note for note in notes))

    def test_no_courts_at_all_is_a_selection_error(self) -> None:
        client = self._client([_slot(8, 2_000), _slot(7, 1_000)], {8: [], 7: []})
        with self.assertRaises(CandidateError):
            build_candidates(client, self._config())


SUCCESS = {"response": {"code": None, "message": None, "error": None, "data": {}}}


def _cand(tcid: int, place_id: int, name: str) -> dict:
    return {"time_constraint_id": tcid, "slot_label": f"slot {tcid}", "from_time": 1_000 * tcid,
            "place_id": place_id, "place_utility_id": place_id - 318, "place_name": name}


class CandidateRunTests(unittest.TestCase):
    def setUp(self) -> None:
        from backend import job_runner
        from backend.db_models import BookingJob, JobLog, ProviderAccount

        self.job_runner = job_runner
        self.BookingJob = BookingJob
        self.JobLog = JobLog
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        patcher = patch.object(job_runner, "SessionLocal", self.Session)
        patcher.start()
        self.addCleanup(patcher.stop)
        pause = patch.object(job_runner, "ROUND_PAUSE_SECONDS", 0.01)
        pause.start()
        self.addCleanup(pause.stop)
        self.addCleanup(self.engine.dispose)
        with self.Session() as db:
            db.add(User(id=1, upstream_subject="1"))
            db.add(ProviderAccount(id=1, user_id=1, username_hash="h"))
            db.commit()
        self.runner = job_runner.JobRunner()

    def _job(self, candidates: list[dict], *, started_ago: float = 0.0, outcomes: list[str] | None = None) -> int:
        from datetime import timedelta

        from backend.db_models import utc_now

        at = utc_now() - timedelta(seconds=started_ago)
        with self.Session() as db:
            job = self.BookingJob(
                user_id=1, account_id=1, idempotency_key=f"k{len(candidates)}{started_ago}", state="scheduled",
                booking_date="19/12/2026 00:00:00", start_time="08:30:00", utility_id=3,
                time_constraint_id=candidates[0]["time_constraint_id"] if candidates else 8,
                place_id=None, place_utility_id=None, resident_ticket=4, retry_interval_seconds=3,
                scheduled_for=at, next_attempt_at=at, retry_deadline=at + timedelta(hours=2),
                time_constraint_ids=json.dumps(sorted({c["time_constraint_id"] for c in candidates})),
                place_mode="auto", candidates=json.dumps(candidates),
                candidate_outcomes=json.dumps(outcomes) if outcomes else None,
            )
            db.add(job)
            db.commit()
            return job.id

    def _get(self, job_id: int):
        with self.Session() as db:
            return db.get(self.BookingJob, job_id)

    def _logs(self, job_id: int) -> list[str]:
        with self.Session() as db:
            return [row.message for row in db.scalars(select(self.JobLog).where(self.JobLog.job_id == job_id))]

    def _run(self, job_id: int, client: Mock) -> None:
        self.assertEqual(self.runner._claim_due_job(), job_id)
        with patch.object(self.job_runner, "account_client", return_value=client):
            self.job_runner.JobRunner._execute(self.runner, job_id)

    @staticmethod
    def _client(outcomes: list, places=None) -> Mock:
        """``outcomes``: per POST, either an exception to raise or a result to return."""
        client = Mock(spec=VinhomesClient)
        sent: list[PreparedBooking] = []
        queue = list(outcomes)

        def submit(prepared, before_submit=None):
            if before_submit:
                before_submit()
            sent.append(prepared)
            outcome = queue.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return {**outcome, "selection": dict(prepared.selection)}

        client.submit_booking.side_effect = submit
        client.sent = sent
        if isinstance(places, BaseException):
            client.places.side_effect = places
        elif callable(places):
            client.places.side_effect = places
        else:
            client.places.return_value = places or []
        return client

    @staticmethod
    def _rejected(message: str = "Sân đã được đặt") -> BookingRejectedError:
        return BookingRejectedError(400, "BOOKED", message)

    def test_no_read_happens_before_the_first_post(self) -> None:
        job_id = self._job([_cand(8, 1153, "Tennis 01")])
        client = self._client([SUCCESS])
        self._run(job_id, client)
        for name in ("booking_times", "classifies", "places", "ticket_info", "prepare_booking", "book"):
            getattr(client, name).assert_not_called()
        self.assertEqual(self._get(job_id).state, "succeeded")
        payload = client.sent[0].payload["bookingRequests"][0]
        self.assertEqual((payload["placeId"], payload["timeConstraintId"], payload["utilityId"]), (1153, 8, 3))

    def test_rejection_moves_straight_to_next_court(self) -> None:
        job_id = self._job([_cand(8, 1153, "Tennis 01"), _cand(8, 1155, "Tennis 02")])
        client = self._client([self._rejected(), SUCCESS])
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(job.state, "succeeded")
        self.assertEqual(len(client.sent), 2)
        self.assertEqual(json.loads(job.result_json)["selection"]["placeId"], 1155)
        client.places.assert_not_called()
        logs = self._logs(job_id)
        self.assertTrue(any("Sân đã được đặt" in m and "Tennis 02" in m for m in logs))
        self.assertEqual(job.submission_count, 2)

    def test_forbidden_stops_after_the_first_request(self) -> None:
        # 19/12: every court, free or not, got HTTP 403 — Vinhomes refused the request
        # itself, so trying more courts only makes the account look like a bot.
        job_id = self._job([_cand(8, 1153, "Tennis 01"), _cand(8, 1155, "Tennis 02")])
        client = self._client([BookingRejectedError(403, "Forbidden")])
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(len(client.sent), 1)
        self.assertEqual(job.state, "failed")
        self.assertIn("HTTP 403", job.result_message)
        self.assertIn("no further request", job.result_message)
        client.places.assert_not_called()

    def test_next_slot_is_tried_after_the_first_slot_runs_out(self) -> None:
        job_id = self._job([_cand(8, 1153, "Tennis 01"), _cand(7, 1160, "Tennis 05")])
        client = self._client([self._rejected(), SUCCESS])
        self._run(job_id, client)
        selection = json.loads(self._get(job_id).result_json)["selection"]
        self.assertEqual((selection["timeConstraintId"], selection["placeId"]), (7, 1160))

    def test_all_taken_fails_without_new_round(self) -> None:
        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B")])
        full = [_place(1153, "A", full=True), _place(1155, "B", full=True)]
        client = self._client([self._rejected(), self._rejected()], places=full)
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(job.state, "failed")
        self.assertEqual(len(client.sent), 2)
        self.assertIn("Tried every court", job.result_message)
        self.assertEqual(json.loads(job.candidate_outcomes), ["taken", "taken"])
        client.places.assert_called_once_with(3, None, 8_000, 8)

    def test_court_missing_from_the_reread_counts_as_taken(self) -> None:
        job_id = self._job([_cand(8, 1153, "A")])
        client = self._client([self._rejected()], places=[])
        self._run(job_id, client)
        self.assertEqual(self._get(job_id).state, "failed")
        self.assertEqual(len(client.sent), 1)

    def test_still_free_inside_grace_starts_new_round_then_succeeds(self) -> None:
        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B")])
        free = [_place(1153, "A"), _place(1155, "B")]
        client = self._client([self._rejected("Chưa đến giờ"), self._rejected("Chưa đến giờ"), SUCCESS], places=free)
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(job.state, "succeeded")
        self.assertEqual(len(client.sent), 3)
        self.assertEqual(json.loads(job.result_json)["selection"]["placeId"], 1153)

    def test_still_free_after_grace_fails_with_reason(self) -> None:
        job_id = self._job([_cand(8, 1153, "A")], started_ago=61)
        client = self._client([self._rejected("Căn hộ đã hết lượt đặt")], places=[_place(1153, "A")])
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(job.state, "failed")
        self.assertEqual(len(client.sent), 1)
        self.assertIn("Căn hộ đã hết lượt đặt", job.result_message)

    def test_unreadable_classification_counts_as_unclear(self) -> None:
        job_id = self._job([_cand(8, 1153, "A")])
        client = self._client([self._rejected(), SUCCESS], places=UpstreamStatusError("HTTP 400", 400))
        self._run(job_id, client)
        self.assertEqual(self._get(job_id).state, "succeeded")
        self.assertEqual(len(client.sent), 2)

    def test_ambiguous_second_post_goes_to_manual_review(self) -> None:
        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B"), _cand(8, 1152, "C")])
        client = self._client([self._rejected(), UnknownSubmissionError("timeout")])
        self._run(job_id, client)
        self.assertEqual(self._get(job_id).state, "manual_review")
        self.assertEqual(len(client.sent), 2)

    def test_non_success_envelope_goes_to_manual_review(self) -> None:
        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B")])
        odd = {"response": {"code": "500", "message": "?", "error": "x", "data": None}}
        client = self._client([odd])
        self._run(job_id, client)
        self.assertEqual(self._get(job_id).state, "manual_review")
        self.assertEqual(len(client.sent), 1)

    def test_stop_between_posts_sends_no_more(self) -> None:
        from backend.db_models import utc_now

        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B")])
        client = self._client([self._rejected(), SUCCESS])
        original = client.submit_booking.side_effect

        def submit_then_stop(prepared, before_submit=None):
            try:
                return original(prepared, before_submit)
            finally:
                with self.Session() as db:
                    db.get(self.BookingJob, job_id).cancel_requested_at = utc_now()
                    db.commit()

        client.submit_booking.side_effect = submit_then_stop
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(job.state, "cancelled")
        self.assertEqual(len(client.sent), 1)
        self.assertEqual(job.result_message, "Stopped after a rejected attempt; no further request sent.")
        self.assertEqual(self._logs(job_id).count("Stopped after a rejected attempt; no further request sent."), 1)

    def test_rejection_after_the_row_left_submitting_sends_nothing_more(self) -> None:
        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B")])
        client = self._client([self._rejected(), SUCCESS])
        original = client.submit_booking.side_effect

        def submit_then_recovered(prepared, before_submit=None):
            try:
                return original(prepared, before_submit)
            finally:
                with self.Session() as db:
                    db.get(self.BookingJob, job_id).state = "manual_review"
                    db.commit()

        client.submit_booking.side_effect = submit_then_recovered
        self._run(job_id, client)
        self.assertEqual(len(client.sent), 1)
        self.assertEqual(self._get(job_id).state, "manual_review")

    def test_unexpected_reread_error_counts_as_unclear(self) -> None:
        job_id = self._job([_cand(8, 1153, "A")], started_ago=61)
        client = self._client([self._rejected()], places=KeyError("isFull"))
        self._run(job_id, client)
        self.assertEqual(self._get(job_id).state, "failed")
        self.assertEqual(len(client.sent), 1)

    def test_submission_cap_is_enforced(self) -> None:
        candidates = [_cand(8, 2000 + i, f"Court {i}") for i in range(25)]
        job_id = self._job(candidates)
        client = self._client([self._rejected()] * 25)
        self._run(job_id, client)
        job = self._get(job_id)
        self.assertEqual(len(client.sent), 20)
        self.assertEqual(job.state, "failed")
        self.assertIn("20", job.result_message)

    def test_recovered_job_skips_taken_candidates(self) -> None:
        job_id = self._job([_cand(8, 1153, "A"), _cand(8, 1155, "B")], outcomes=["taken", "pending"])
        client = self._client([SUCCESS])
        self._run(job_id, client)
        self.assertEqual(len(client.sent), 1)
        self.assertEqual(client.sent[0].payload["bookingRequests"][0]["placeId"], 1155)

    def test_job_waits_for_the_opening_instant(self) -> None:
        from datetime import timedelta, timezone as tz

        from backend.db_models import utc_now

        job_id = self._job([_cand(8, 1153, "A")], started_ago=-0.4)
        fire_at = self._get(job_id).next_attempt_at.replace(tzinfo=tz.utc)
        stamps: list = []
        client = self._client([SUCCESS])
        original = client.submit_booking.side_effect
        client.submit_booking.side_effect = lambda prepared, before_submit=None: (
            stamps.append(utc_now()), original(prepared, before_submit))[1]
        self._run(job_id, client)
        self.assertGreaterEqual(stamps[0], fire_at - timedelta(milliseconds=1))
        self.assertEqual(self._get(job_id).state, "succeeded")


if __name__ == "__main__":
    unittest.main()
