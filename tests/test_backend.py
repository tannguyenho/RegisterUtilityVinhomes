import base64
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import requests
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault(
    "TOKEN_ENCRYPTION_KEY",
    base64.urlsafe_b64encode(b"test-key-that-is-exactly-32-byte").decode("ascii"),
)

from backend.auth import _device_headers  # noqa: E402
from backend.database import Base, get_db, upgrade_legacy_schema  # noqa: E402
from backend.job_runner import _success  # noqa: E402
from backend.main import app  # noqa: E402
from backend.models import (  # noqa: E402
    BookingConfig,
    ClassifyItem,
    PlaceItem,
    TicketInfo,
    TimeSlotItem,
)
from backend.security import SecretBox  # noqa: E402
from backend.vinhomes_client import (  # noqa: E402
    BookingError,
    UnknownSubmissionError,
    UpstreamResponseError,
    UpstreamStatusError,
    UpstreamTimeoutError,
    UpstreamUnreachableError,
    VinhomesClient,
)


class EnvironmentTests(unittest.TestCase):
    def test_heroku_device_aliases_are_used(self) -> None:
        with patch.dict(
            os.environ,
            {"DEVICE_INF": "Heroku device", "DEVICE_ID": "heroku-id"},
            clear=True,
        ):
            self.assertEqual(_device_headers(), ("Heroku device", "heroku-id"))

    def test_legacy_device_names_take_precedence(self) -> None:
        with patch.dict(
            os.environ,
            {
                "device-inf": "legacy device",
                "device-id": "legacy-id",
                "DEVICE_INF": "Heroku device",
                "DEVICE_ID": "heroku-id",
            },
            clear=True,
        ):
            self.assertEqual(_device_headers(), ("legacy device", "legacy-id"))


class BookingConfigTests(unittest.TestCase):
    def test_requires_exact_selection_to_be_complete(self) -> None:
        incomplete = BookingConfig(booking_date="18/01/2026 00:00:00")
        complete = BookingConfig(
            booking_date="18/01/2026 00:00:00",
            utility_id=67,
            time_constraint_id=524,
            classify_id=91,
            place_id=567,
            place_utility_id=452,
        )

        self.assertFalse(incomplete.is_complete())
        self.assertTrue(complete.is_complete())
        no_classify = BookingConfig(
            booking_date="18/01/2026 00:00:00",
            utility_id=67,
            time_constraint_id=524,
            place_id=567,
            place_utility_id=452,
        )
        self.assertTrue(no_classify.is_complete())
        self.assertNotIn("monthly_ticket", complete.model_dump())

    def test_timezone_conversion_is_explicit(self) -> None:
        epoch = VinhomesClient.booking_timestamp(
            "01/01/2026 07:00:00",
            "Asia/Ho_Chi_Minh",
        )
        expected = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(epoch, expected)


class SecurityTests(unittest.TestCase):
    def test_secret_box_binds_ciphertext_to_account(self) -> None:
        box = SecretBox(b"0123456789abcdef0123456789abcdef")
        encrypted = box.encrypt("token-value", "account:1")

        self.assertEqual(box.decrypt(encrypted, "account:1"), "token-value")
        with self.assertRaises(Exception):
            box.decrypt(encrypted, "account:2")


class SchemaUpgradeTests(unittest.TestCase):
    def test_removes_monthly_ticket_from_legacy_sqlite_tables(self) -> None:
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE booking_configs "
                "(id INTEGER PRIMARY KEY, monthly_ticket BOOLEAN NOT NULL)"
            )
            connection.exec_driver_sql(
                "CREATE TABLE booking_jobs "
                "(id INTEGER PRIMARY KEY, monthly_ticket BOOLEAN NOT NULL)"
            )

        upgrade_legacy_schema(engine)

        from sqlalchemy import inspect

        inspector = inspect(engine)
        self.assertNotIn(
            "monthly_ticket",
            {column["name"] for column in inspector.get_columns("booking_configs")},
        )
        self.assertNotIn(
            "monthly_ticket",
            {column["name"] for column in inspector.get_columns("booking_jobs")},
        )


class ClientTests(unittest.TestCase):
    def test_vinpearl_and_vinwonders_utilities_are_excluded(self) -> None:
        client = VinhomesClient(access_token="access")
        upstream = {
            "data": [
                {
                    "id": 1,
                    "name": "Sân cầu lông Rainbow",
                    "utilityGroup": {"id": 10, "nameVn": "Rainbow"},
                },
                {
                    "id": 2,
                    "name": "Rạp phim",
                    "utilityGroup": {"id": 11, "nameVn": "Vinpearl Theatre Ocean City"},
                },
                {
                    "id": 3,
                    "name": "Công viên nước",
                    "utilityGroup": {"id": 12, "nameVn": "VinWonders Grand Park"},
                },
            ]
        }

        with patch.object(client, "_request", return_value=upstream):
            utilities = client.utilities()

        self.assertEqual([utility.id for utility in utilities], [1])

    def test_catalog_requests_always_disable_monthly_ticket_mode(self) -> None:
        client = VinhomesClient(access_token="access")
        captured: list[dict] = []

        with patch.object(
            client,
            "_request",
            side_effect=lambda method, path, **kwargs: captured.append(kwargs["params"])
            or {"data": []},
        ):
            client.classifies(67, 524, 100)
            client.places(67, 91, 100, 524)

        self.assertEqual(captured[0]["monthlyTicket"], "false")
        self.assertEqual(captured[1]["monthlyTicket"], "false")

    def test_places_omits_classify_filter_when_unset(self) -> None:
        client = VinhomesClient(access_token="access")
        with patch.object(client, "_request", return_value={"data": []}) as request:
            client.places(67, None, 100, 524)

        params = request.call_args.kwargs["params"]
        self.assertNotIn("classifyId", params)
        self.assertEqual(params["monthlyTicket"], "false")

    def test_monthly_ticket_reaches_the_wire_lowercase(self) -> None:
        """requests mã hoá bool Python thành "False" — upstream cần "false"."""
        client = VinhomesClient(access_token="access")
        sent: list[str] = []

        def fake_request(method, url, **kwargs):
            prepared = requests.Request(method, url, params=kwargs.get("params")).prepare()
            sent.append(prepared.url)
            return Mock(status_code=200, json=lambda: {"data": []}, headers={}, text="")

        with patch.object(client.http, "request", side_effect=fake_request):
            client.classifies(67, 524, 100)

        self.assertIn("monthlyTicket=false", sent[0])
        self.assertNotIn("monthlyTicket=False", sent[0])

    def test_read_failures_keep_their_cause(self) -> None:
        client = VinhomesClient(access_token="access")

        rejected = Mock(status_code=400)
        rejected.raise_for_status.side_effect = requests.HTTPError(response=rejected)
        with patch.object(client.http, "request", return_value=rejected):
            with self.assertRaises(UpstreamStatusError) as caught:
                client.classifies(67, 524, 100)
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("400", str(caught.exception))

        with patch.object(client.http, "request", side_effect=requests.Timeout()):
            with self.assertRaises(UpstreamTimeoutError):
                client.classifies(67, 524, 100)

        with patch.object(client.http, "request", side_effect=requests.ConnectionError()):
            with self.assertRaises(UpstreamUnreachableError):
                client.classifies(67, 524, 100)

    def test_rate_limit_is_not_reported_as_a_bad_request(self) -> None:
        """429 = gọi quá nhiều. Gộp nó vào 4xx sẽ khuyên người dùng chọn lại — sai."""
        from backend.main import _upstream_error

        limited = _upstream_error(UpstreamStatusError("read failed with HTTP 429", 429))
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.code, "upstream_rate_limited")

        rejected = _upstream_error(UpstreamStatusError("read failed with HTTP 400", 400))
        self.assertEqual(rejected.code, "upstream_rejected")

        down = _upstream_error(UpstreamStatusError("read failed with HTTP 503", 503))
        self.assertEqual(down.code, "upstream_unavailable")

    def test_utility_history_maps_the_documented_response(self) -> None:
        client = VinhomesClient(access_token="access")
        upstream = {
            "message": None,
            "code": None,
            "data": {
                "items": [
                    {
                        "type": "DC",
                        "id": 1606489,
                        "name": "Sân cầu lông",
                        "place": "Giữa S2 & S3 - Sân cầu Lông",
                        "status": "R",
                        "bookingTime": 1768209523722,
                        "monthlyTicket": False,
                        "startTime": 1768352400000,
                        "endTime": 1768356000000,
                        "refundSuccess": None,
                    },
                    {
                        "type": "DC",
                        "id": 1606487,
                        "name": "Sân cầu lông",
                        "place": "Giữa S2 & S3 - Sân cầu Lông",
                        "status": "C",
                        "bookingTime": 1768209366411,
                        "monthlyTicket": False,
                        "startTime": 1768377600000,
                        "endTime": 1768381200000,
                        "refundSuccess": True,
                    },
                ]
            },
        }

        with patch.object(client, "_request", return_value=upstream) as request:
            history = client.utility_history(page_size=20, page_number=0)

        self.assertEqual(request.call_args.kwargs["params"], {"pageSize": 20, "pageNumber": 0})
        self.assertEqual([item.id for item in history], [1606489, 1606487])
        self.assertEqual(history[0].status, "R")
        self.assertEqual(history[1].status, "C")
        self.assertTrue(history[1].refund_success)
        # Mốc thời gian giữ đúng instant UTC.
        self.assertEqual(
            history[0].start_at,
            datetime.fromtimestamp(1768352400, tz=timezone.utc),
        )
        # Lượt đã qua giờ chơi thì không huỷ được nữa, dù trạng thái vẫn là "R".
        self.assertFalse(history[0].cancellable)

    def test_cancel_booking_is_sent_once_and_never_retried(self) -> None:
        client = VinhomesClient(access_token="access")
        with patch.object(client, "_request", return_value={"data": {}}) as request:
            client.cancel_booking(1624131)
        self.assertEqual(request.call_args.args[0], "POST")
        self.assertEqual(
            request.call_args.args[1],
            "/utility/v0/customer-utility/cancel-booking-with-otp",
        )
        self.assertEqual(request.call_args.kwargs["json"], {"id": 1624131})
        # retry_safe=False là thứ biến một phản hồi mơ hồ thành "phải tự kiểm tra".
        self.assertFalse(request.call_args.kwargs["retry_safe"])

    def test_booking_without_classification_skips_classify_preflight(self) -> None:
        client = VinhomesClient(access_token="access")
        config = BookingConfig(
            booking_date="18/01/2026 00:00:00",
            timezone="Asia/Ho_Chi_Minh",
            utility_id=67,
            time_constraint_id=524,
            place_id=567,
            place_utility_id=452,
            resident_ticket=2,
        )
        slots = [TimeSlotItem(id=524, utility_id=67, label="20:00 – 21:00", from_time=100, to_time=200)]
        submit = Mock(return_value={"code": "200", "message": "OK"})

        with (
            patch.object(client, "booking_times", return_value=slots),
            patch.object(client, "classifies") as classifies,
            patch.object(client, "places", return_value=[PlaceItem(id=567, name="Chosen", place_utility_id=452)]) as places,
            patch.object(client, "ticket_info", return_value=TicketInfo()),
            patch.object(client, "_request", submit),
        ):
            client.book(config)

        classifies.assert_not_called()
        places.assert_called_once_with(67, None, 100, 524)
        self.assertTrue(submit.called)
        self.assertFalse(submit.call_args.kwargs["retry_safe"])

    def test_exact_selection_is_used_for_booking(self) -> None:
        client = VinhomesClient(access_token="access")
        config = BookingConfig(
            booking_date="18/01/2026 00:00:00",
            timezone="Asia/Ho_Chi_Minh",
            utility_id=67,
            time_constraint_id=524,
            classify_id=91,
            place_id=567,
            place_utility_id=452,
            resident_ticket=2,
        )
        slots = [
            TimeSlotItem(
                id=524,
                utility_id=67,
                label="20:00 – 21:00",
                from_time=100,
                to_time=200,
            )
        ]
        classifies = [ClassifyItem(id=90, name="Wrong"), ClassifyItem(id=91, name="Chosen")]
        places = [
            PlaceItem(id=566, name="Wrong", place_utility_id=451),
            PlaceItem(id=567, name="Chosen", place_utility_id=452),
        ]
        calls: list[dict] = []

        with (
            patch.object(client, "booking_times", return_value=slots),
            patch.object(client, "classifies", return_value=classifies),
            patch.object(client, "places", return_value=places),
            patch.object(client, "ticket_info"),
            patch.object(
                client,
                "_request",
                side_effect=lambda method, path, **kwargs: calls.append(kwargs["json"])
                or {"code": "200", "message": "OK"},
            ),
        ):
            result = client.book(config)

        request = calls[0]["bookingRequests"][0]
        self.assertEqual(request["placeId"], 567)
        self.assertEqual(request["residentTicket"], 2)
        self.assertEqual(result["selection"]["classifyId"], 91)

    def test_ambiguous_booking_transport_error_is_not_retryable(self) -> None:
        client = VinhomesClient(access_token="access")
        client.http.request = Mock(side_effect=requests.ReadTimeout("lost response"))

        with self.assertRaises(UnknownSubmissionError):
            client._request("POST", "/booking", retry_safe=False, json={})

    def test_empty_device_headers_are_omitted(self) -> None:
        blank = VinhomesClient(access_token="access")
        self.assertNotIn("device-inf", blank.headers)
        self.assertNotIn("device-id", blank.headers)

        configured = VinhomesClient(
            access_token="access", device_inf="Xiaomi 36", device_id="37ae064a690b504b"
        )
        self.assertEqual(configured.headers["device-inf"], "Xiaomi 36")
        self.assertEqual(configured.headers["device-id"], "37ae064a690b504b")

    def test_edge_rejection_page_is_reported_instead_of_decode_failure(self) -> None:
        rejection = Mock(status_code=200)
        rejection.headers = {"content-type": "text/html; charset=utf-8"}
        rejection.text = "<html><head><title>Request Rejected</title></head></html>"

        client = VinhomesClient(access_token="access")
        client.http.request = Mock(return_value=rejection)
        with self.assertRaises(UpstreamResponseError) as caught:
            client._request("GET", "/utility/v0/utility")
        self.assertIn("device-id", str(caught.exception))

        with self.assertRaises(UnknownSubmissionError):
            client._request("POST", "/booking", retry_safe=False, json={})

    def test_ticket_count_below_upstream_minimum_fails_before_submitting(self) -> None:
        client = VinhomesClient(access_token="access")
        config = BookingConfig(
            booking_date="03/08/2026 00:00:00",
            timezone="Asia/Ho_Chi_Minh",
            utility_id=64,
            time_constraint_id=475,
            classify_id=9,
            place_id=557,
            place_utility_id=363,
            resident_ticket=1,
        )
        slots = [TimeSlotItem(id=475, utility_id=64, label="08:00 – 09:00", from_time=1, to_time=2)]
        ticket = TicketInfo(details={"minTicket": 4, "maxTicket": 20})
        submit = Mock()

        with (
            patch.object(client, "booking_times", return_value=slots),
            patch.object(client, "classifies", return_value=[ClassifyItem(id=9, name="Ban")]),
            patch.object(client, "places", return_value=[PlaceItem(id=557, name="S103", place_utility_id=363)]),
            patch.object(client, "ticket_info", return_value=ticket),
            patch.object(client, "_request", submit),
        ):
            with self.assertRaises(BookingError) as caught:
                client.book(config)

        self.assertIn("at least 4", str(caught.exception))
        submit.assert_not_called()


class BookingOutcomeTests(unittest.TestCase):
    def test_accepted_booking_without_an_id_counts_as_success(self) -> None:
        # Observed shape of a genuinely accepted Vinhomes booking.
        self.assertTrue(
            _success({"response": {"code": None, "message": None, "data": {}}})
        )

    def test_rejected_envelope_is_not_reported_as_success(self) -> None:
        self.assertFalse(
            _success({"response": {"code": "400", "error": "Bad Request", "data": None}})
        )
        self.assertFalse(_success({"response": {"code": None, "data": None}}))
        self.assertFalse(_success({"response": {}}))


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.Session = sessionmaker(bind=cls.engine, expire_on_commit=False)

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db

    @classmethod
    def tearDownClass(cls) -> None:
        app.dependency_overrides.clear()
        cls.engine.dispose()

    def setUp(self) -> None:
        Base.metadata.drop_all(self.engine)
        Base.metadata.create_all(self.engine)

    @staticmethod
    def _login_data(subject: int, name: str) -> dict:
        return {
            "accessToken": f"access-{subject}",
            "refreshToken": f"refresh-{subject}",
            "expiresIn": 3600,
            "customerInfo": {"id": subject, "fullName": name},
        }

    def _login(self, client: TestClient, subject: int, name: str) -> str:
        with (
            patch(
                "backend.auth.VinhomesClient.login",
                return_value=self._login_data(subject, name),
            ),
            patch(
                "backend.auth.VinhomesClient.profile",
                return_value={"data": {"id": subject, "fullName": name}},
            ),
        ):
            response = client.post(
                "/api/auth/login",
                json={"username": f"user-{subject}", "password": "secret"},
            )
        self.assertEqual(response.status_code, 200)
        return response.json()["csrf_token"]

    def test_cancel_reports_a_refresh_timeout_as_upstream_timeout_without_sending(self) -> None:
        from backend.db_models import ProviderAccount

        client = TestClient(app)
        csrf = self._login(client, 307, "Resident Cancel Timeout")
        with self.Session() as db:
            db.scalar(select(ProviderAccount)).access_expires_at = datetime.now(timezone.utc)
            db.commit()
        with (
            patch("backend.auth.VinhomesClient.refresh", side_effect=UpstreamTimeoutError("timed out")),
            patch("backend.auth.VinhomesClient.cancel_booking") as cancel,
        ):
            response = client.post(
                "/api/account/bookings/5/cancel",
                json={"confirmation": "CANCEL"},
                headers={"X-CSRF-Token": csrf},
            )
        cancel.assert_not_called()
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["code"], "upstream_timeout")
        self.assertEqual(client.get("/api/config").status_code, 200)

    def test_errors_carry_a_stable_code_for_the_client(self) -> None:
        client = TestClient(app)

        unauthenticated = client.get("/api/config")
        self.assertEqual(unauthenticated.status_code, 401)
        self.assertEqual(unauthenticated.json()["code"], "session_expired")
        self.assertIsInstance(unauthenticated.json()["detail"], str)

        missing = client.get("/api/does-not-exist")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["code"], "not_found")

        csrf = self._login(client, 303, "Resident Three")
        invalid = client.get(
            "/api/catalog/time-slots",
            params={"utility_id": 0, "booking_date": "18/01/2026 00:00:00"},
        )
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(invalid.json()["code"], "invalid_input")

        armed = client.post(
            "/api/jobs",
            headers={"X-CSRF-Token": csrf},
            json={"idempotency_key": "k" * 12, "confirmation": "BOOK"},
        )
        self.assertEqual(armed.status_code, 422)
        self.assertEqual(armed.json()["code"], "selection_incomplete")

        forged = client.post(
            "/api/jobs",
            headers={"X-CSRF-Token": "wrong"},
            json={"idempotency_key": "k" * 12, "confirmation": "BOOK"},
        )
        self.assertEqual(forged.status_code, 403)
        self.assertEqual(forged.json()["code"], "csrf_failed")

    def test_logout_cookie_deletion_carries_secure_attributes(self) -> None:
        """Tên `__Host-` chỉ được trình duyệt nhận khi Set-Cookie có Secure.

        Thiếu Secure thì lệnh xoá bị từ chối và cookie chết nằm lại sau đăng xuất.
        """
        client = TestClient(app)
        csrf = self._login(client, 505, "Resident Five")
        with patch.dict(os.environ, {"COOKIE_SECURE": "1"}):
            response = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(response.status_code, 204)

        # httpx gộp nhiều Set-Cookie thành một chuỗi, nên tách theo tên cookie.
        raw = "".join(
            value for key, value in response.headers.items() if key.lower() == "set-cookie"
        )
        cleared = [part for part in raw.split("vh_") if "Max-Age=0" in part]
        self.assertEqual(len(cleared), 2, raw)
        for header in cleared:
            self.assertIn("secure", header.lower(), raw)
            self.assertIn("path=/", header.lower(), raw)

    def test_default_config_books_four_resident_tickets(self) -> None:
        client = TestClient(app)
        self._login(client, 404, "Resident Four")
        self.assertEqual(client.get("/api/config").json()["resident_ticket"], 4)

    def test_login_csrf_and_tenant_scoped_config(self) -> None:
        first = TestClient(app)
        second = TestClient(app)
        first_csrf = self._login(first, 101, "Resident One")
        second_csrf = self._login(second, 202, "Resident Two")

        config = {
            "booking_date": "18/01/2026 00:00:00",
            "start_time": "",
            "timezone": "Asia/Ho_Chi_Minh",
            "utility_id": 67,
            "time_constraint_id": 524,
            "classify_id": 91,
            "place_id": 567,
            "place_utility_id": 452,
            "resident_ticket": 2,
            "countdown_seconds": 60,
        }
        denied = first.put("/api/config", json=config)
        self.assertEqual(denied.status_code, 403)

        saved = first.put(
            "/api/config",
            json=config,
            headers={"X-CSRF-Token": first_csrf},
        )
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn("monthly_ticket", saved.json())
        self.assertEqual(first.get("/api/config").json()["place_id"], 567)
        self.assertIsNone(second.get("/api/config").json()["place_id"])

        with patch("backend.main.build_candidates", return_value=(self._candidates(), [])):
            created = first.post(
                "/api/jobs",
                json={"idempotency_key": "booking-request-101", "confirmation": "BOOK"},
                headers={"X-CSRF-Token": first_csrf},
            )
            self.assertEqual(created.status_code, 201)
            duplicate = first.post(
                "/api/jobs",
                json={"idempotency_key": "booking-request-101", "confirmation": "BOOK"},
                headers={"X-CSRF-Token": first_csrf},
            )
        self.assertEqual(duplicate.status_code, 201)
        self.assertEqual(created.json()["id"], duplicate.json()["id"])
        self.assertEqual(second.get("/api/jobs").json(), [])

        second_logout = second.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": second_csrf},
        )
        self.assertEqual(second_logout.status_code, 204)
        self.assertEqual(second.get("/api/config").status_code, 401)

    @staticmethod
    def _candidates() -> list:
        from backend.models import BookingCandidate

        return [
            BookingCandidate(time_constraint_id=8, slot_label="06:00 – 07:00", from_time=1, place_id=1153,
                             place_utility_id=835, place_name="Tennis 01"),
            BookingCandidate(time_constraint_id=7, slot_label="07:00 – 08:00", from_time=2, place_id=1160,
                             place_utility_id=842, place_name="Tennis 05"),
        ]

    def _save_auto_config(self, client: TestClient, csrf: str) -> None:
        saved = client.put(
            "/api/config",
            json={
                "booking_date": "19/12/2026 00:00:00",
                "start_time": "08:30:00",
                "timezone": "Asia/Ho_Chi_Minh",
                "utility_id": 3,
                "time_constraint_ids": [8, 7],
                "place_mode": "auto",
                "resident_ticket": 4,
                "countdown_seconds": 3,
            },
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["time_constraint_ids"], [8, 7])

    def test_create_job_freezes_candidates(self) -> None:
        client = TestClient(app)
        csrf = self._login(client, 304, "Resident Auto")
        self._save_auto_config(client, csrf)
        with patch("backend.main.build_candidates", return_value=(self._candidates(), ["a note"])) as builder:
            created = client.post(
                "/api/jobs",
                json={"idempotency_key": "auto-booking-304", "confirmation": "BOOK"},
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(created.status_code, 201)
        job = created.json()
        self.assertEqual(job["place_mode"], "auto")
        self.assertEqual(job["time_constraint_ids"], [8, 7])
        self.assertEqual([c["place_id"] for c in job["candidates"]], [1153, 1160])
        self.assertIsNone(job["place_id"])
        self.assertEqual(builder.call_args.args[1].time_constraint_ids, [8, 7])
        logs = client.get("/api/logs").json()
        self.assertTrue(any("a note" in entry["message"] for entry in logs))
        self.assertTrue(any("Tennis 01" in entry["message"] and "Tennis 05" in entry["message"] for entry in logs))

    def test_create_job_rechecks_for_an_active_job_after_reading_upstream(self) -> None:
        from backend.db_models import BookingJob, ProviderAccount

        client = TestClient(app)
        csrf = self._login(client, 306, "Resident Two Tabs")
        self._save_auto_config(client, csrf)

        def other_tab_arms_meanwhile(*_args, **_kwargs):
            with self.Session() as db:
                account = db.scalar(select(ProviderAccount))
                db.add(BookingJob(
                    user_id=account.user_id, account_id=account.id, idempotency_key="other-tab-key",
                    state="scheduled", booking_date="19/12/2026 00:00:00", utility_id=3, time_constraint_id=8,
                    resident_ticket=4, scheduled_for=datetime.now(timezone.utc),
                    next_attempt_at=datetime.now(timezone.utc),
                ))
                db.commit()
            return self._candidates(), []

        with patch("backend.main.build_candidates", side_effect=other_tab_arms_meanwhile):
            created = client.post(
                "/api/jobs",
                json={"idempotency_key": "this-tab-key-306", "confirmation": "BOOK"},
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(created.status_code, 409)
        self.assertEqual(len(client.get("/api/jobs").json()), 1)

    def test_create_job_reports_selection_error(self) -> None:
        from backend.candidates import CandidateError

        client = TestClient(app)
        csrf = self._login(client, 305, "Resident Broken")
        self._save_auto_config(client, csrf)
        with patch("backend.main.build_candidates", side_effect=CandidateError("Time slot 7 is not offered")):
            created = client.post(
                "/api/jobs",
                json={"idempotency_key": "auto-booking-305", "confirmation": "BOOK"},
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(created.status_code, 422)
        self.assertEqual(created.json()["code"], "selection_incomplete")
        self.assertIn("Time slot 7", created.json()["detail"])
        self.assertIsNone(client.get("/api/jobs/active").json())

    def test_immediate_job_bypasses_saved_schedule_without_changing_config(self) -> None:
        client = TestClient(app)
        csrf = self._login(client, 303, "Resident Immediate")
        config = {
            "booking_date": "18/01/2026 00:00:00",
            "start_time": "23:59:59",
            "timezone": "Asia/Ho_Chi_Minh",
            "utility_id": 67,
            "time_constraint_id": 524,
            "classify_id": 91,
            "place_id": 567,
            "place_utility_id": 452,
            "resident_ticket": 1,
            "countdown_seconds": 60,
        }
        saved = client.put(
            "/api/config",
            json=config,
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(saved.status_code, 200)

        before = datetime.now(timezone.utc)
        with patch("backend.main.build_candidates", return_value=(self._candidates(), [])):
            created = client.post(
                "/api/jobs",
                json={
                    "idempotency_key": "immediate-booking-request-303",
                    "confirmation": "BOOK",
                    "run_immediately": True,
                },
                headers={"X-CSRF-Token": csrf},
            )
        after = datetime.now(timezone.utc)

        self.assertEqual(created.status_code, 201)
        job = created.json()
        scheduled_for = datetime.fromisoformat(job["scheduled_for"])
        self.assertEqual(job["start_time"], "")
        self.assertLessEqual(before, scheduled_for)
        self.assertLessEqual(scheduled_for, after)
        self.assertIn("immediately", job["message"])
        self.assertEqual(client.get("/api/config").json()["start_time"], "23:59:59")


if __name__ == "__main__":
    unittest.main()


class PreparedBookingTests(unittest.TestCase):
    def _config(self) -> BookingConfig:
        return BookingConfig(
            booking_date="18/01/2026 00:00:00",
            timezone="Asia/Ho_Chi_Minh",
            utility_id=67,
            time_constraint_id=524,
            place_id=567,
            place_utility_id=452,
            resident_ticket=4,
        )

    def test_prepare_sends_nothing_and_submit_posts_once(self) -> None:
        client = VinhomesClient(access_token="access")
        slots = [TimeSlotItem(id=524, utility_id=67, label="x", from_time=100, to_time=200)]
        request = Mock(return_value={"code": None, "message": None, "error": None, "data": {}})

        with (
            patch.object(client, "booking_times", return_value=slots),
            patch.object(client, "places", return_value=[PlaceItem(id=567, name="A", place_utility_id=452)]),
            patch.object(client, "ticket_info", return_value=TicketInfo()),
            patch.object(client, "_request", request),
        ):
            prepared = client.prepare_booking(self._config())
            request.assert_not_called()
            result = client.submit_booking(prepared)

        request.assert_called_once()
        self.assertEqual(request.call_args.args[:2], ("POST", "/utility/v0/customer-utility/booking"))
        self.assertFalse(request.call_args.kwargs["retry_safe"])
        self.assertEqual(request.call_args.kwargs["json"]["bookingRequests"][0]["placeId"], 567)
        self.assertEqual(result["selection"]["placeUtilityId"], 452)


class JobRunnerTimingTests(unittest.TestCase):
    def setUp(self) -> None:
        from backend import job_runner
        from backend.db_models import BookingJob, ProviderAccount, User

        self.job_runner = job_runner
        self.BookingJob = BookingJob
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        patcher = patch.object(job_runner, "SessionLocal", self.Session)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.engine.dispose)
        with self.Session() as db:
            db.add(User(id=1, upstream_subject="1"))
            db.add(ProviderAccount(id=1, user_id=1, username_hash="h"))
            db.commit()
        self.runner = job_runner.JobRunner()

    def _job(self, starts_in: float, state: str = "scheduled", attempts: int = 0) -> int:
        from backend.db_models import utc_now
        from datetime import timedelta

        at = utc_now() + timedelta(seconds=starts_in)
        with self.Session() as db:
            job = self.BookingJob(
                user_id=1,
                account_id=1,
                idempotency_key=f"k{starts_in}{state}{attempts}",
                state=state,
                booking_date="18/01/2026 00:00:00",
                start_time="06:00:00",
                utility_id=67,
                time_constraint_id=524,
                place_id=567,
                place_utility_id=452,
                resident_ticket=4,
                retry_interval_seconds=3,
                scheduled_for=at,
                next_attempt_at=at,
                retry_deadline=at + timedelta(hours=2),
                attempt_count=attempts,
            )
            db.add(job)
            db.commit()
            return job.id

    def _get(self, job_id: int):
        with self.Session() as db:
            return db.get(self.BookingJob, job_id)

    def _logs(self, job_id: int) -> list[str]:
        from backend.db_models import JobLog

        with self.Session() as db:
            return [log.message for log in db.scalars(select(JobLog).where(JobLog.job_id == job_id))]

    def test_first_attempt_is_claimed_early_but_not_too_early(self) -> None:
        far = self._job(starts_in=self.job_runner.PREPARE_LEAD_SECONDS + 60)
        self.assertIsNone(self.runner._claim_due_job())
        near = self._job(starts_in=self.job_runner.PREPARE_LEAD_SECONDS - 5)
        self.assertEqual(self.runner._claim_due_job(), near)
        self.assertEqual(self._get(far).state, "scheduled")

    def test_retries_are_never_claimed_early(self) -> None:
        self._job(starts_in=5, state="retry_wait", attempts=1)
        self._job(starts_in=5, state="scheduled", attempts=1)
        self.assertIsNone(self.runner._claim_due_job())

    def _run(self, job_id: int, client: Mock) -> None:
        with patch.object(self.job_runner, "account_client", return_value=client):
            self.job_runner.JobRunner._execute(self.runner, job_id)

    def test_preflight_runs_before_the_start_time_and_only_the_post_waits(self) -> None:
        from backend.db_models import utc_now
        from backend.vinhomes_client import PreparedBooking

        job_id = self._job(starts_in=0.6)
        self.assertEqual(self.runner._claim_due_job(), job_id)
        fire_at = self._get(job_id).next_attempt_at
        times: dict[str, datetime] = {}
        client = Mock()
        client.prepare_booking.side_effect = lambda config: (
            times.setdefault("prepared", utc_now()),
            PreparedBooking(payload={}, selection={}),
        )[1]
        client.submit_booking.side_effect = lambda prepared, before_submit: (
            before_submit(),
            times.setdefault("submitted", utc_now()),
            {"response": {"code": None, "message": None, "error": None, "data": {}}},
        )[2]

        self._run(job_id, client)

        fire_at = fire_at if fire_at.tzinfo else fire_at.replace(tzinfo=timezone.utc)
        self.assertLess(times["prepared"], fire_at)
        self.assertGreaterEqual(times["submitted"], fire_at)
        client.book.assert_not_called()
        self.assertEqual(self._get(job_id).state, "succeeded")

    def test_failed_early_preflight_runs_the_full_flow_at_the_start_time(self) -> None:
        job_id = self._job(starts_in=0.3)
        self.runner._claim_due_job()
        client = Mock()
        client.prepare_booking.side_effect = BookingError("slot not listed yet")
        client.book.side_effect = lambda config, before_submit: (
            before_submit(),
            {"response": {"code": None, "message": None, "error": None, "data": {}}},
        )[1]

        self._run(job_id, client)

        client.book.assert_called_once()
        client.submit_booking.assert_not_called()
        self.assertEqual(self._get(job_id).state, "succeeded")
        self.assertTrue(any("Early preflight failed" in m for m in self._logs(job_id)))

    def test_stop_during_the_wait_sends_nothing(self) -> None:
        from backend.db_models import utc_now
        from backend.vinhomes_client import PreparedBooking

        job_id = self._job(starts_in=5)
        self.runner._claim_due_job()
        client = Mock()

        def prepare(config):
            with self.Session() as db:
                db.get(self.BookingJob, job_id).cancel_requested_at = utc_now()
                db.commit()
            return PreparedBooking(payload={}, selection={})

        client.prepare_booking.side_effect = prepare

        self._run(job_id, client)

        client.submit_booking.assert_not_called()
        client.book.assert_not_called()
        self.assertEqual(self._get(job_id).state, "cancelled")

    def test_worker_shutdown_during_the_wait_rearms_the_job(self) -> None:
        from backend.vinhomes_client import PreparedBooking

        job_id = self._job(starts_in=5)
        self.runner._claim_due_job()
        client = Mock()
        client.prepare_booking.return_value = PreparedBooking(payload={}, selection={})
        self.runner.halt.set()

        self._run(job_id, client)

        client.submit_booking.assert_not_called()
        job = self._get(job_id)
        self.assertEqual(job.state, "scheduled")
        self.assertIsNone(job.claimed_by)

    def test_retry_after_an_early_failure_waits_for_the_start_time(self) -> None:
        from backend.vinhomes_client import AuthenticationError
        from backend.db_models import utc_now
        from datetime import timedelta

        job_id = self._job(starts_in=30)
        self.runner._claim_due_job()
        with self.Session() as db:
            account = db.get(self.job_runner.ProviderAccount, 1)
            account.access_expires_at = utc_now() + timedelta(hours=1)
            db.commit()
        client = Mock()
        client.prepare_booking.side_effect = AuthenticationError("token rejected")

        self._run(job_id, client)

        job = self._get(job_id)
        self.assertEqual(job.state, "retry_wait")
        nxt = job.next_attempt_at if job.next_attempt_at.tzinfo else job.next_attempt_at.replace(tzinfo=timezone.utc)
        sched = job.scheduled_for if job.scheduled_for.tzinfo else job.scheduled_for.replace(tzinfo=timezone.utc)
        self.assertGreaterEqual(nxt, sched)
        client.submit_booking.assert_not_called()
