import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import cast
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import requests

from backend.models import (
    BookingConfig,
    BookingHistoryItem,
    ClassifyItem,
    PlaceItem,
    TimeSlotItem,
    TicketInfo,
    UtilityItem,
)

BASE_URL = "https://vh.vinhomes.vn/api/vhr"
DEFAULT_TIMEOUT = 20
# Mã trạng thái quan sát được từ getUtilityHistory: R = còn hiệu lực, C = đã huỷ.
RESERVED_STATUS = "R"
# requests mã hoá bool Python thành "False"/"True" chữ hoa trên query string.
# Upstream cần đúng chữ thường, nên giá trị này phải là chuỗi.
MONTHLY_TICKET_DISABLED = "false"


class BookingError(RuntimeError):
    pass


class AuthenticationError(BookingError):
    pass


class UpstreamResponseError(BookingError):
    pass


class UpstreamStatusError(BookingError):
    """Vinhomes Resident answered a read with an HTTP error status.

    The status code is kept because it is the difference between "our request was
    wrong" and "Vinhomes Resident is down"; the response body is never carried along.
    """

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class UpstreamTimeoutError(BookingError):
    """Vinhomes Resident did not answer a read within the timeout."""


class UpstreamUnreachableError(BookingError):
    """The read never reached Vinhomes Resident (DNS, TLS, or connection failure)."""


class UnknownSubmissionError(BookingError):
    """The booking POST may have reached Vinhomes Resident; never retry automatically."""

    pass


class BookingCancelledError(BookingError):
    pass


DEFAULT_USER_AGENT = "Dart/3.9 (dart:io)"
DEFAULT_APP_VERSION = "1.5.7"

_REASON_MAX = 200
_CODE_MAX = 40


def _clean(value: Any, limit: int) -> str | None:
    """Keep a short, single-line, printable excerpt of an upstream field."""
    if value is None:
        return None
    text = "".join(ch if ch.isprintable() else " " for ch in str(value))
    text = " ".join(text.split())[:limit].strip()
    return text or None


class BookingRejectedError(BookingError):
    """Vinhomes Resident explicitly refused the booking POST with an HTTP 4xx (not 401).

    Only the short ``message`` and ``code``/``error`` fields are kept, trimmed, so the
    reason can be shown to the user without carrying the response body around. To tell
    an application refusal from a gateway block, the response *shape* is kept too: the
    JSON field names (never their values), or the content type, and the ``Server`` header.
    """

    def __init__(
        self,
        status_code: int,
        upstream_code: str | None = None,
        upstream_message: str | None = None,
        *,
        json_keys: list[str] | None = None,
        content_type: str | None = None,
        server: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.upstream_code = _clean(upstream_code, _CODE_MAX)
        self.upstream_message = _clean(upstream_message, _REASON_MAX)
        details = [f"HTTP {status_code}"]
        if self.upstream_code:
            details[0] += f', code "{self.upstream_code}"'
        if json_keys:
            names = [name for name in (_clean(key, 30) for key in sorted(json_keys)[:10]) if name]
            details.append("JSON keys: " + ", ".join(names))
        elif content_type:
            details.append(_clean(content_type.split(";")[0], 40) or "")
        if server:
            details.append(f'server "{_clean(server, 40)}"')
        text = f"Vinhomes Resident rejected the booking request ({'; '.join(d for d in details if d)})"
        if self.upstream_message:
            text += f': "{self.upstream_message}"'
        super().__init__(text)

    @classmethod
    def from_response(cls, response: requests.Response) -> "BookingRejectedError":
        server = response.headers.get("server")
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return cls(response.status_code, content_type=response.headers.get("content-type"), server=server)
        code = body.get("code")
        if code is None:
            code = body.get("error")
        return cls(response.status_code, code, body.get("message"), json_keys=list(body), server=server)


@dataclass(frozen=True)
class PreparedBooking:
    """Kết quả preflight đã kiểm tra xong: chỉ còn đúng một lệnh POST đặt sân.

    Tách ra để worker có thể chuẩn bị trước giờ mở đặt rồi gửi đúng giờ.
    Không chứa token; ``payload`` có checksum nên không bao giờ được ghi log.
    """

    payload: dict[str, Any]
    selection: dict[str, Any]


def _is_edge_rejection(response: requests.Response) -> bool:
    """Vinhomes Resident fronts its API with an edge filter that answers HTTP 200 and an
    HTML block page instead of JSON. Without this check the caller only sees a
    generic decode failure."""
    if "json" in (response.headers.get("content-type") or ""):
        return False
    return "Request Rejected" in response.text[:2048]


def is_supported_utility(utility: UtilityItem) -> bool:
    searchable = " ".join(
        value
        for value in (
            utility.name,
            utility.name_en,
            utility.group_name,
            utility.location,
        )
        if value
    ).casefold()
    return not any(
        blocked in searchable
        for blocked in ("vinpearl", "vinwonders", "vin wonders")
    )


class VinhomesClient:
    """Account-scoped client. It never reads credentials or session files."""

    def __init__(
        self,
        username: str | None = None,
        password: str | None = None,
        access_token: str | None = None,
        refresh_token: str | None = None,
        device_inf: str = "",
        device_id: str = "",
    ) -> None:
        self.username = username
        self.password = password
        self.refresh_token_value = refresh_token
        self.headers = {
            # Overridable so the tool can present the app version residents actually run;
            # Vinhomes may refuse bookings from an outdated app while still serving reads.
            "user-agent": (os.getenv("APP_USER_AGENT") or "").strip() or DEFAULT_USER_AGENT,
            "app-version-name": (os.getenv("APP_VERSION_NAME") or "").strip() or DEFAULT_APP_VERSION,
            "device-inf": device_inf,
            "accept-language": "vi",
            "accept-encoding": "gzip",
            "device-id": device_id,
            "content-type": "application/json;",
        }
        # Vinhomes Resident edge security rejects requests that carry these headers with an
        # empty value. Omitting them entirely is accepted; sending "" is not.
        for header in ("device-inf", "device-id"):
            if not self.headers[header]:
                del self.headers[header]
        if access_token:
            self.headers["authorization"] = f"Bearer {access_token}"
            self.headers["x-vinhome-token"] = access_token
        self.http = requests.Session()

    @staticmethod
    def _checksum(items: list[int]) -> str:
        total = sum(items)
        secret = "tqVtg9GqwUiKbHqkSG4BpMyXPu3BbpUHmzOqgEQa1KYJZ1Ckv8@@@"
        return hashlib.sha256(f"{total}{secret}".encode()).hexdigest()

    @staticmethod
    def booking_timestamp(value: str, timezone_name: str = "Asia/Ho_Chi_Minh") -> int:
        local = datetime.strptime(value, "%d/%m/%Y %H:%M:%S").replace(
            tzinfo=ZoneInfo(timezone_name)
        )
        return int(local.astimezone(timezone.utc).timestamp() * 1000)

    @staticmethod
    def _data(response: dict[str, Any], step: str, allow_empty: bool = False) -> list[dict[str, Any]]:
        data = response.get("data")
        if not isinstance(data, list):
            raise UpstreamResponseError(f"Invalid response for {step}")
        if not data and not allow_empty:
            raise BookingError(f"No available data returned for {step}")
        return data

    def _request(self, method: str, path: str, *, retry_safe: bool = True, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self.http.request(
                method,
                f"{BASE_URL}{path}",
                headers=self.headers,
                timeout=DEFAULT_TIMEOUT,
                **kwargs,
            )
            if response.status_code == 401:
                if not retry_safe:
                    raise UnknownSubmissionError(
                        "Booking returned an authorization error; verify booking history before retrying"
                    )
                raise AuthenticationError("Vinhomes Resident session expired")
            if response.status_code >= 400:
                response.raise_for_status()
            if _is_edge_rejection(response):
                if not retry_safe:
                    # The edge filter blocks before Vinhomes Resident sees the request, but
                    # this path must never assume that. Force manual review.
                    raise UnknownSubmissionError(
                        "Booking request was rejected by Vinhomes Resident edge security; "
                        "verify booking history before retrying"
                    )
                raise UpstreamResponseError(
                    "Vinhomes Resident edge security rejected the request. Check that the "
                    "device-inf and device-id environment values are set and non-empty."
                )
            return response.json()
        except AuthenticationError:
            raise
        except requests.JSONDecodeError as exc:
            if not retry_safe:
                raise UnknownSubmissionError("Booking response was ambiguous; manual review required") from exc
            raise UpstreamResponseError("Vinhomes Resident returned an invalid response") from exc
        except requests.RequestException as exc:
            response = exc.response
            if (
                not retry_safe
                and response is not None
                and 400 <= response.status_code < 500
            ):
                raise BookingRejectedError.from_response(response) from exc
            if not retry_safe:
                raise UnknownSubmissionError("Booking submission outcome is unknown; manual review required") from exc
            # Đường đọc: giữ lại đủ dấu vết để lần ra nguyên nhân. Mã trạng thái
            # không phải nội dung phản hồi, nên đưa ra ngoài là an toàn.
            if isinstance(exc, requests.Timeout):
                raise UpstreamTimeoutError("Vinhomes Resident read request timed out") from exc
            if response is not None:
                raise UpstreamStatusError(
                    f"Vinhomes Resident read request failed with HTTP {response.status_code}",
                    response.status_code,
                ) from exc
            raise UpstreamUnreachableError("Vinhomes Resident could not be reached") from exc

    def login(self) -> dict[str, Any]:
        if not self.username or not self.password:
            raise AuthenticationError("Username and password are required")
        try:
            response = self._request(
                "POST",
                "/iam/v0/security/oauth-login",
                json={"username": self.username, "password": self.password},
            )
        except BookingError as exc:
            raise AuthenticationError("Vinhomes Resident login failed") from exc
        data = response.get("data")
        if response.get("code") not in ("200", 200) or not isinstance(data, dict):
            raise AuthenticationError("Vinhomes Resident login failed")
        access_token = data.get("accessToken")
        refresh_token = data.get("refreshToken")
        if not access_token or not refresh_token:
            raise AuthenticationError("Vinhomes Resident login did not return a session")
        self.headers["authorization"] = f"Bearer {access_token}"
        self.headers["x-vinhome-token"] = access_token
        self.refresh_token_value = str(refresh_token)
        return data

    def refresh(self) -> dict[str, Any]:
        if not self.refresh_token_value:
            raise AuthenticationError("Refresh token is unavailable")
        try:
            response = self._request(
                "POST",
                "/iam/v0/security/refresh-token",
                json={"refreshToken": self.refresh_token_value},
            )
        except AuthenticationError as exc:
            raise AuthenticationError("Vinhomes Resident token refresh failed") from exc
        except UpstreamStatusError as exc:
            # Only an explicit refusal means the session is gone. A timeout, 5xx or
            # 429 at 08:30 is Vinhomes being overloaded: the caller retries.
            if exc.status_code in (400, 401, 403):
                raise AuthenticationError("Vinhomes Resident token refresh failed") from exc
            raise
        data = response.get("data")
        if not isinstance(data, dict) or not data.get("accessToken"):
            raise AuthenticationError("Vinhomes Resident token refresh failed")
        self.headers["authorization"] = f"Bearer {data['accessToken']}"
        self.headers["x-vinhome-token"] = str(data["accessToken"])
        self.refresh_token_value = str(data.get("refreshToken", self.refresh_token_value))
        return data

    def profile(self) -> dict[str, Any]:
        return self._request("GET", "/customer/v0/user/me")

    def utilities(self) -> list[UtilityItem]:
        response = self._request("GET", "/utility/v0/utility")
        utilities = [
            self._utility(item)
            for item in self._data(response, "utilities", allow_empty=True)
        ]
        return [utility for utility in utilities if is_supported_utility(utility)]

    def booking_times(self, utility_id: int, booking_date: str, timezone_name: str) -> list[TimeSlotItem]:
        booking_epoch = self.booking_timestamp(booking_date, timezone_name)
        response = self._request(
            "GET",
            f"/utility/v0/utility/{utility_id}/booking-time",
            params={"bookingDate": booking_epoch},
        )
        return [
            TimeSlotItem(
                id=int(item["id"]),
                utility_id=int(item.get("utilityId", utility_id)),
                label=self._slot_label(item),
                from_time=int(item["fromTime"]),
                to_time=int(item["toTime"]),
                is_full=bool(item.get("isFull", False)),
            )
            for item in self._data(response, "booking times", allow_empty=True)
        ]

    def classifies(
        self,
        utility_id: int,
        time_constraint_id: int,
        from_time: int,
    ) -> list[ClassifyItem]:
        response = self._request(
            "GET",
            f"/utility/v0/utility/{utility_id}/classifies",
            params={
                "timeConstraintId": time_constraint_id,
                "monthlyTicket": MONTHLY_TICKET_DISABLED,
                "fromTime": from_time,
            },
        )
        return [self._classify(item) for item in self._data(response, "classifies", allow_empty=True)]

    @staticmethod
    def _epoch_ms(value: Any) -> datetime | None:
        if not isinstance(value, (int, float)) or value <= 0:
            return None
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)

    def utility_history(self, page_size: int = 20, page_number: int = 0) -> list[BookingHistoryItem]:
        """Lịch sử đặt thật của tài khoản. Chỉ đọc, an toàn thử lại."""
        response = self._request(
            "GET",
            "/utility/v0/customer-utility",
            params={"pageSize": page_size, "pageNumber": page_number},
        )
        payload = response.get("data")
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise UpstreamResponseError("Invalid response for booking history")
        return [self._history_item(item) for item in items if isinstance(item, dict)]

    @staticmethod
    def _history_item(item: dict[str, Any]) -> BookingHistoryItem:
        status = item.get("status")
        start_at = VinhomesClient._epoch_ms(item.get("startTime"))
        # Chỉ lượt còn hiệu lực và chưa tới giờ chơi mới huỷ được.
        cancellable = status == RESERVED_STATUS and (
            start_at is not None and start_at > datetime.now(timezone.utc)
        )
        return BookingHistoryItem(
            id=int(item["id"]),
            name=str(item.get("name") or "Tiện ích"),
            place=item.get("place"),
            status=str(status) if status is not None else None,
            booked_at=VinhomesClient._epoch_ms(item.get("bookingTime")),
            start_at=start_at,
            end_at=VinhomesClient._epoch_ms(item.get("endTime")),
            monthly_ticket=bool(item.get("monthlyTicket", False)),
            refund_success=item.get("refundSuccess"),
            icon_url=item.get("iconUrl"),
            cancellable=cancellable,
        )

    def cancel_booking(self, booking_id: int) -> dict[str, Any]:
        """Huỷ một lượt đặt thật.

        Giống hệt bước gửi đặt: đây là hành động không hoàn tác và
        `retry_safe=False` để một lần gửi mơ hồ không bao giờ tự gửi lại.
        """
        return self._request(
            "POST",
            "/utility/v0/customer-utility/cancel-booking-with-otp",
            json={"id": booking_id},
            retry_safe=False,
        )

    def places(
        self,
        utility_id: int,
        classify_id: int | None,
        from_time: int,
        time_constraint_id: int,
    ) -> list[PlaceItem]:
        params: dict[str, Any] = {
            "fromTime": from_time,
            "timeConstraintId": time_constraint_id,
            "monthlyTicket": MONTHLY_TICKET_DISABLED,
        }
        if classify_id is not None:
            params["classifyId"] = classify_id
        response = self._request(
            "GET",
            f"/utility/v0/utility/{utility_id}/places",
            params=params,
        )
        return [self._place(item) for item in self._data(response, "places", allow_empty=True)]

    def ticket_info(
        self,
        booking_date: str,
        place_utility_id: int,
        time_constraint_id: int,
        timezone_name: str,
    ) -> TicketInfo:
        response = self._request(
            "GET",
            "/utility/v0/utility/ticket-info",
            params={
                "bookingDate": self.booking_timestamp(booking_date, timezone_name),
                "placeUtilityId": place_utility_id,
                "timeConstraintId": time_constraint_id,
            },
        )
        data = response.get("data")
        if isinstance(data, dict):
            details = {
                key: value
                for key, value in data.items()
                if key in {"available", "price", "currency", "minTicket", "maxTicket", "message"}
            }
            return TicketInfo(
                available=data.get("available") if isinstance(data.get("available"), bool) else None,
                message=data.get("message") if isinstance(data.get("message"), str) else None,
                details=details,
            )
        return TicketInfo(message=response.get("message") if isinstance(response.get("message"), str) else None)

    def book(
        self,
        config: BookingConfig,
        before_submit: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        """Preflight rồi gửi ngay. Giữ nguyên hành vi cũ."""
        return self.submit_booking(self.prepare_booking(config), before_submit)

    def prepare_booking(self, config: BookingConfig) -> PreparedBooking:
        """Chạy toàn bộ preflight (chỉ đọc, an toàn thử lại) và dựng sẵn lệnh đặt."""
        if not config.is_complete():
            raise BookingError("Complete utility, time slot, place, and booking date first")
        utility_id = cast(int, config.utility_id)
        time_constraint_id = cast(int, config.time_constraint_id)
        classify_id = config.classify_id
        place_id = cast(int, config.place_id)
        place_utility_id = cast(int, config.place_utility_id)
        slots = self.booking_times(utility_id, config.booking_date, config.timezone)
        slot = next((item for item in slots if item.id == config.time_constraint_id), None)
        if slot is None:
            raise BookingError("Configured time slot is no longer available")
        if classify_id is not None:
            classifies = self.classifies(
                utility_id,
                time_constraint_id,
                slot.from_time,
            )
            classify = next((item for item in classifies if item.id == classify_id), None)
            if classify is None:
                raise BookingError("Configured classify is no longer available")
        places = self.places(
            utility_id,
            classify_id,
            slot.from_time,
            time_constraint_id,
        )
        place = next((item for item in places if item.id == config.place_id), None)
        if place is None:
            raise BookingError("Configured place is no longer available")
        if place.place_utility_id not in (None, config.place_utility_id):
            raise BookingError("Configured place does not match place utility")
        ticket = self.ticket_info(
            config.booking_date,
            place_utility_id,
            time_constraint_id,
            config.timezone,
        )
        if ticket.available is False:
            raise BookingError(ticket.message or "Ticket information reports that booking is unavailable")
        # Upstream rejects a ticket count outside these bounds, so fail preflight
        # here rather than discovering it from a non-retryable booking POST.
        min_ticket = ticket.details.get("minTicket")
        max_ticket = ticket.details.get("maxTicket")
        if isinstance(min_ticket, int) and config.resident_ticket < min_ticket:
            raise BookingError(
                f"This utility requires at least {min_ticket} resident tickets, "
                f"but the saved selection has {config.resident_ticket}"
            )
        if isinstance(max_ticket, int) and config.resident_ticket > max_ticket:
            raise BookingError(
                f"This utility allows at most {max_ticket} resident tickets, "
                f"but the saved selection has {config.resident_ticket}"
            )

        return self.build_prepared(
            booking_date=config.booking_date,
            timezone_name=config.timezone,
            utility_id=utility_id,
            resident_ticket=config.resident_ticket,
            time_constraint_id=time_constraint_id,
            place_id=place_id,
            selection={
                "utilityId": utility_id,
                "timeConstraintId": time_constraint_id,
                "classifyId": classify_id,
                "placeId": place_id,
                "placeUtilityId": place_utility_id,
            },
        )

    @classmethod
    def build_prepared(
        cls,
        *,
        booking_date: str,
        timezone_name: str,
        utility_id: int,
        resident_ticket: int,
        time_constraint_id: int,
        place_id: int,
        selection: dict[str, Any],
    ) -> PreparedBooking:
        """Dựng lệnh đặt từ các mã đã biết, không gọi mạng."""
        booking_epoch = cls.booking_timestamp(booking_date, timezone_name)
        payload: dict[str, Any] = {
            "bookingRequests": [
                {
                    "bookingDate": booking_epoch,
                    "placeId": place_id,
                    "timeConstraintId": time_constraint_id,
                    "utilityId": utility_id,
                    "residentTicket": resident_ticket,
                    "residentChildTicket": None,
                    "guestTicket": None,
                    "guestChildTicket": None,
                }
            ],
            "paymentMethod": None,
            "vinClubPoint": None,
            "deviceType": "ANDROID",
        }
        payload["cs"] = cls._checksum([booking_epoch, place_id, time_constraint_id, utility_id])
        return PreparedBooking(payload=payload, selection=dict(selection))

    def submit_booking(
        self,
        prepared: PreparedBooking,
        before_submit: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        """Gửi đúng một lệnh POST đặt sân. Không bao giờ tự gửi lại."""
        if before_submit:
            before_submit()
        # This POST is deliberately never retried by the client.
        result = self._request(
            "POST",
            "/utility/v0/customer-utility/booking",
            retry_safe=False,
            json=prepared.payload,
        )
        return {
            "response": self._safe_response(result),
            "selection": dict(prepared.selection),
        }

    @staticmethod
    def _safe_response(response: dict[str, Any]) -> dict[str, Any]:
        # "error" is required so the caller can tell a rejected envelope apart from
        # an accepted booking, which returns null code/message.
        allowed = {"code", "status", "message", "data", "error"}
        result = {key: value for key, value in response.items() if key in allowed}
        if isinstance(result.get("data"), dict):
            data = result["data"]
            result["data"] = {
                key: data[key]
                for key in ("id", "bookingId", "status", "message")
                if key in data
            }
        return result

    @staticmethod
    def _slot_label(item: dict[str, Any]) -> str:
        def render(value: Any) -> str:
            try:
                return datetime.fromtimestamp(
                    int(value) / 1000,
                    ZoneInfo("Asia/Ho_Chi_Minh"),
                ).strftime("%H:%M")
            except (TypeError, ValueError, OSError):
                return "?"

        return f"{render(item.get('fromTime'))} – {render(item.get('toTime'))}"

    @staticmethod
    def _utility(item: dict[str, Any]) -> UtilityItem:
        group = item.get("utilityGroup") or {}
        return UtilityItem(
            id=int(item["id"]),
            name=str(item.get("name") or item.get("nameVn") or f"Utility {item['id']}"),
            name_en=item.get("nameEn"),
            description=item.get("description"),
            image_url=item.get("iconUrl") or item.get("imageUrl"),
            group_id=group.get("id"),
            group_name=group.get("nameVn") or group.get("nameEn"),
            has_time_constraint=bool(item.get("hasTimeConstraint", True)),
            classify=bool(item.get("classify", True)),
            location=item.get("areaName") or item.get("location"),
        )

    @staticmethod
    def _classify(item: dict[str, Any]) -> ClassifyItem:
        return ClassifyItem(
            id=int(item["id"]),
            name=str(item.get("name") or item.get("nameVn") or f"Classify {item['id']}"),
            name_en=item.get("nameEn"),
            description=item.get("description"),
            group_id=None,
            group_name=None,
            place_utility_id=item.get("placeUtilityId"),
            is_full=bool(item.get("isFull", False)),
        )

    @staticmethod
    def _place(item: dict[str, Any]) -> PlaceItem:
        return PlaceItem(
            id=int(item["id"]),
            name=str(item.get("name") or item.get("nameVn") or f"Place {item['id']}"),
            name_en=item.get("nameEn"),
            description=item.get("description"),
            place_utility_id=item.get("placeUtilityId"),
            status=item.get("status"),
            is_full=bool(item.get("isFull", False)),
        )
