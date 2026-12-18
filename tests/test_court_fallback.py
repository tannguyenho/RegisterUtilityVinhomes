import base64
import json
import os
import unittest
from unittest.mock import Mock, patch

import requests

os.environ.setdefault(
    "TOKEN_ENCRYPTION_KEY",
    base64.urlsafe_b64encode(b"test-key-that-is-exactly-32-byte").decode("ascii"),
)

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


if __name__ == "__main__":
    unittest.main()
