import base64
import json
import os
import unittest
from unittest.mock import Mock, patch

import requests
from pydantic import ValidationError
from sqlalchemy import create_engine, text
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
from backend.vinhomes_client import (  # noqa: E402
    BookingRejectedError,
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
        self.assertEqual(str(ctx.exception), "Vinhomes Resident rejected the booking request (HTTP 403)")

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

    def test_auto_mode_needs_no_place_and_drops_stale_one(self) -> None:
        config = BookingConfig(
            booking_date=DATE, utility_id=3, time_constraint_ids=[8, 7], place_mode="auto", place_id=1155
        )
        self.assertTrue(config.is_complete())
        self.assertIsNone(config.place_id)
        self.assertIsNone(config.place_utility_id)
        self.assertEqual(config.time_constraint_id, 8)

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


if __name__ == "__main__":
    unittest.main()
