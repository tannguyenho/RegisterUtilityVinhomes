from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_SLOTS = 5


class BookingConfig(BaseModel):
    booking_date: str = Field(default="", description="DD/MM/YYYY HH:MM:SS")
    start_time: str = Field(default="", description="HH:MM:SS or DD/MM/YYYY HH:MM:SS")
    timezone: str = Field(default="Asia/Ho_Chi_Minh")
    utility_id: int | None = Field(default=None, gt=0)
    time_constraint_id: int | None = Field(default=None, gt=0)
    classify_id: int | None = Field(default=None, gt=0)
    place_id: int | None = Field(default=None, gt=0)
    place_utility_id: int | None = Field(default=None, gt=0)
    # Upstream maxTicket varies per utility and has been observed above 20, so the
    # real bound is enforced against ticket-info during preflight, not here.
    resident_ticket: int = Field(default=4, ge=1, le=100)
    countdown_seconds: int = Field(default=60, ge=1, le=3600)
    # Khung giờ theo thứ tự ưu tiên; phần tử đầu luôn trùng ``time_constraint_id``.
    time_constraint_ids: list[int] = Field(default_factory=list)
    # "auto": thử mọi sân của từng khung theo thứ tự Vinhomes — người dùng phải chủ động chọn.
    place_mode: Literal["exact", "auto"] = "exact"

    @field_validator("time_constraint_ids")
    @classmethod
    def validate_time_constraint_ids(cls, value: list[int]) -> list[int]:
        unique = list(dict.fromkeys(value))
        if any(item <= 0 for item in unique):
            raise ValueError("Time slot ids must be positive")
        if len(unique) > MAX_SLOTS:
            raise ValueError(f"Choose at most {MAX_SLOTS} time slots")
        return unique

    @model_validator(mode="after")
    def sync_selection(self) -> "BookingConfig":
        # The current client always sends time_constraint_id == time_constraint_ids[0]
        # and clears place_id when it picks auto. A disagreement means an older tab that
        # only knows the single fields changed them while echoing the rest: its explicit
        # single choice wins, so the job never books a slot or court the user moved off.
        ids, single = self.time_constraint_ids, self.time_constraint_id
        if ids and single is not None and single != ids[0]:
            self.time_constraint_ids = [single]
        elif ids:
            self.time_constraint_id = ids[0]
        elif single is not None:
            self.time_constraint_ids = [single]
        if self.place_id is not None:
            self.place_mode = "exact"
        elif self.place_mode == "auto":
            self.place_utility_id = None
        return self

    @field_validator("booking_date")
    @classmethod
    def validate_booking_date(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return value
        try:
            datetime.strptime(value, "%d/%m/%Y %H:%M:%S")
        except ValueError as exc:
            raise ValueError("Use DD/MM/YYYY HH:MM:SS") from exc
        return value

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return value
        for date_format in ("%H:%M:%S", "%d/%m/%Y %H:%M:%S"):
            try:
                datetime.strptime(value, date_format)
                return value
            except ValueError:
                continue
        raise ValueError("Use HH:MM:SS or DD/MM/YYYY HH:MM:SS")

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Use a valid IANA timezone") from exc
        return value

    def is_complete(self) -> bool:
        if not (self.booking_date and self.utility_id and self.time_constraint_ids):
            return False
        if self.place_mode == "auto":
            return True
        return self.place_id is not None and self.place_utility_id is not None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=1024)


class AuthStatus(BaseModel):
    authenticated: bool
    credentials_configured: bool
    account_label: str | None = None
    csrf_token: str | None = None
    last_login_at: datetime | None = None
    message: str


class CatalogItem(BaseModel):
    id: int
    name: str
    name_en: str | None = None
    description: str | None = None
    image_url: str | None = None
    group_id: int | None = None
    group_name: str | None = None


class CategoryItem(BaseModel):
    id: int
    name: str
    name_en: str | None = None
    icon_url: str | None = None
    utility_count: int = 0


class UtilityItem(CatalogItem):
    has_time_constraint: bool = True
    classify: bool = True
    location: str | None = None


class TimeSlotItem(BaseModel):
    id: int
    utility_id: int
    label: str
    from_time: int
    to_time: int
    is_full: bool = False


class ClassifyItem(CatalogItem):
    place_utility_id: int | None = None
    is_full: bool = False


class PlaceItem(CatalogItem):
    place_utility_id: int | None = None
    status: str | None = None
    is_full: bool = False


class TicketInfo(BaseModel):
    available: bool | None = None
    message: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class BookingHistoryItem(BaseModel):
    """Một lượt đặt thật đọc từ Vinhomes Resident. Chỉ các trường được phép lộ ra."""

    id: int
    name: str
    place: str | None = None
    # Mã trạng thái gốc của Vinhomes Resident ("R", "C", …) — client tự dịch, không đoán hộ.
    status: str | None = None
    booked_at: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    monthly_ticket: bool = False
    refund_success: bool | None = None
    icon_url: str | None = None
    cancellable: bool = False


class CancelBookingRequest(BaseModel):
    confirmation: Literal["CANCEL"]


class BookingCandidate(BaseModel):
    """Một cặp khung giờ × sân được chụp lúc hẹn giờ; worker gửi theo đúng thứ tự này."""

    time_constraint_id: int
    slot_label: str
    from_time: int
    place_id: int
    place_utility_id: int | None = None
    place_name: str


class JobSummary(BaseModel):
    id: int
    state: str
    message: str | None = None
    booking_date: str
    start_time: str
    timezone: str
    utility_id: int
    time_constraint_id: int
    place_id: int | None = None
    place_utility_id: int | None = None
    resident_ticket: int
    scheduled_for: datetime
    next_attempt_at: datetime | None = None
    attempt_count: int
    cancel_requested: bool = False
    created_at: datetime
    classify_id: int | None = None
    time_constraint_ids: list[int] = Field(default_factory=list)
    place_mode: str = "exact"
    candidates: list[BookingCandidate] = Field(default_factory=list)
    submission_count: int = 0


class JobCreateRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=128)
    confirmation: Literal["BOOK"]
    run_immediately: bool = False


class ManualReviewRequest(BaseModel):
    resolution: Literal["booking_exists", "no_booking"]
    confirmation: Literal["RESOLVE"]


class LogEntry(BaseModel):
    id: int | None = None
    timestamp: datetime
    level: Literal["info", "success", "warning", "error"]
    message: str
    job_id: int | None = None
