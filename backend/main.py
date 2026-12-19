import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import (
    account_client,
    account_read,
    account_write,
    auth_status,
    csrf_protected,
    current_context,
    current_user,
    login,
    logout,
)
from backend.candidates import CandidateError, build_candidates
from backend.config_store import load_config, save_config
from backend.database import DATABASE_URL, get_db, init_db
from backend import errors
from backend.errors import AppError
from backend.db_models import BookingJob, JobLog, ProviderAccount, User, WebSession, utc_now
from backend.job_runner import JobRunner
from backend.models import (
    AuthStatus,
    BookingCandidate,
    BookingConfig,
    BookingHistoryItem,
    CancelBookingRequest,
    CategoryItem,
    ClassifyItem,
    JobCreateRequest,
    JobSummary,
    LogEntry,
    LoginRequest,
    ManualReviewRequest,
    PlaceItem,
    TicketInfo,
    TimeSlotItem,
    UtilityItem,
)
from backend.security import SecretBox
from backend.vinhomes_client import (
    AuthenticationError,
    BookingError,
    UnknownSubmissionError,
    UpstreamStatusError,
    UpstreamTimeoutError,
    UpstreamUnreachableError,
    is_supported_utility,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
dotenv.load_dotenv(ROOT_DIR / ".env")

runner = JobRunner()


def _validate_runtime() -> None:
    if os.getenv("APP_ENV", "development").lower() != "production":
        return
    if DATABASE_URL.startswith("sqlite"):
        raise RuntimeError("Production requires PostgreSQL via DATABASE_URL")
    if not os.getenv("TOKEN_ENCRYPTION_KEY"):
        raise RuntimeError("Production requires TOKEN_ENCRYPTION_KEY")
    SecretBox()
    if os.getenv("COOKIE_SECURE", "1") != "1":
        raise RuntimeError("Production requires secure cookies")
    if not os.getenv("ALLOWED_HOSTS") or not os.getenv("ALLOWED_ORIGINS"):
        raise RuntimeError("Production requires ALLOWED_HOSTS and ALLOWED_ORIGINS")
    registration_mode = os.getenv("REGISTRATION_MODE", "").lower()
    if registration_mode not in {"open", "allowlist"}:
        raise RuntimeError("Production requires REGISTRATION_MODE=open or allowlist")
    if registration_mode == "allowlist" and not (
        os.getenv("ALLOWED_UPSTREAM_SUBJECTS") or os.getenv("ALLOWED_USERNAMES")
    ):
        raise RuntimeError("Allowlist registration requires ALLOWED_UPSTREAM_SUBJECTS or ALLOWED_USERNAMES")


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    _validate_runtime()
    init_db()
    run_worker_in_web = os.getenv(
        "RUN_JOB_WORKER_IN_WEB",
        "0" if os.getenv("APP_ENV", "development").lower() == "production" else "1",
    ) == "1"
    if run_worker_in_web:
        runner.start()
    yield
    if run_worker_in_web:
        await runner.stop()


app = FastAPI(
    title="Utility Control Desk",
    version="2.0.0",
    lifespan=lifespan,
)
allowed_origins = [
    value.strip()
    for value in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if value.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    del request
    return JSONResponse(
        status_code=422,
        content={
            "code": errors.INVALID_INPUT,
            "detail": [
                {
                    "loc": list(error.get("loc", ())),
                    "msg": error.get("msg", "Invalid value"),
                    "type": error.get("type", "value_error"),
                }
                for error in exc.errors()
            ],
        },
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    """Every API error reaches the browser with a stable `code` it can phrase in Vietnamese.

    `detail` is only ever a curated message raised by this codebase — upstream payloads,
    tokens, cookies, and exception bodies never reach here.
    """
    del request
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": getattr(exc, "code", None) or errors.code_for_status(exc.status_code),
            "detail": exc.detail,
        },
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    """Never leak a traceback or driver message; the client shows a generic recovery message."""
    del request, exc
    return JSONResponse(
        status_code=500,
        content={"code": "server_error", "detail": "Unexpected server error"},
    )
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        value.strip()
        for value in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
        if value.strip()
    ],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https: data:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; "
        "connect-src 'self' http://127.0.0.1:8000 http://localhost:8000; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if os.getenv("APP_ENV", "development").lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


Db = Annotated[Session, Depends(get_db)]
UserContext = Annotated[User, Depends(current_user)]
AccountContext = Annotated[
    tuple[User, ProviderAccount, WebSession],
    Depends(current_context),
]
ProtectedContext = Annotated[
    tuple[User, ProviderAccount, WebSession],
    Depends(csrf_protected),
]


def _job_summary(job: BookingJob) -> JobSummary:
    return JobSummary(
        id=job.id,
        state=job.state,
        message=job.result_message or job.last_error,
        booking_date=job.booking_date,
        start_time=job.start_time,
        timezone=job.timezone,
        utility_id=job.utility_id,
        time_constraint_id=job.time_constraint_id,
        classify_id=job.classify_id,
        place_id=job.place_id,
        place_utility_id=job.place_utility_id,
        resident_ticket=job.resident_ticket,
        scheduled_for=job.scheduled_for,
        next_attempt_at=job.next_attempt_at
        if job.state in {"scheduled", "retry_wait", "running", "submitting"}
        else None,
        attempt_count=job.attempt_count,
        cancel_requested=job.cancel_requested_at is not None,
        created_at=job.created_at,
        time_constraint_ids=(
            json.loads(job.time_constraint_ids) if job.time_constraint_ids else [job.time_constraint_id]
        ),
        place_mode=job.place_mode or "exact",
        candidates=[BookingCandidate(**item) for item in json.loads(job.candidates or "[]")],
        submission_count=job.submission_count or 0,
    )


def _scheduled_for(config: BookingConfig) -> datetime:
    zone = ZoneInfo(config.timezone)
    now = datetime.now(zone)
    if not config.start_time:
        return now.astimezone(timezone.utc)
    if " " in config.start_time:
        local = datetime.strptime(config.start_time, "%d/%m/%Y %H:%M:%S").replace(tzinfo=zone)
    else:
        target = datetime.strptime(config.start_time, "%H:%M:%S").time()
        local = datetime.combine(now.date(), target, zone)
        if local <= now:
            local += timedelta(days=1)
    return local.astimezone(timezone.utc)


def _upstream_error(exc: BookingError) -> HTTPException:
    """Một lỗi upstream mơ hồ là lỗi không sửa được — tách rõ từng nguyên nhân."""
    if isinstance(exc, AuthenticationError):
        return AppError(401, errors.SESSION_EXPIRED, str(exc))
    if isinstance(exc, UpstreamTimeoutError):
        return AppError(504, errors.UPSTREAM_TIMEOUT, str(exc))
    if isinstance(exc, UpstreamUnreachableError):
        return AppError(502, errors.UPSTREAM_UNREACHABLE, str(exc))
    if isinstance(exc, UpstreamStatusError):
        # 429 là "gọi quá nhiều", hoàn toàn khác "yêu cầu sai" — lời khuyên cũng khác.
        if exc.status_code == 429:
            return AppError(429, errors.UPSTREAM_RATE_LIMITED, str(exc))
        # 4xx nghĩa là yêu cầu của chúng ta sai, không phải Vinhomes Resident sập.
        if 400 <= exc.status_code < 500:
            return AppError(502, errors.UPSTREAM_REJECTED, str(exc))
        return AppError(502, errors.UPSTREAM_UNAVAILABLE, str(exc))
    return AppError(502, errors.UPSTREAM_UNAVAILABLE, str(exc))


def _slot(
    client,
    utility_id: int,
    booking_date: str,
    timezone_name: str,
    time_constraint_id: int,
) -> TimeSlotItem:
    slots = client.booking_times(utility_id, booking_date, timezone_name)
    result = next((item for item in slots if item.id == time_constraint_id), None)
    if result is None:
        raise AppError(404, errors.UPSTREAM_MISSING_DATA, "Time slot was not returned by Vinhomes Resident")
    return result


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": "2.0.0"}


@app.post("/api/auth/login", response_model=AuthStatus)
def auth_login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    db: Db,
) -> AuthStatus:
    return login(request, response, payload, db)


@app.get("/api/auth/status", response_model=AuthStatus)
def get_auth_status(request: Request, response: Response, db: Db) -> AuthStatus:
    return auth_status(request, response, db)


@app.post("/api/auth/logout", status_code=204)
def auth_logout(
    request: Request,
    response: Response,
    db: Db,
    context: ProtectedContext,
) -> Response:
    del context
    logout(request, response, db)
    response.status_code = 204
    return response


@app.get("/api/config", response_model=BookingConfig)
def get_config(db: Db, user: UserContext) -> BookingConfig:
    return load_config(db, user.id)


@app.put("/api/config", response_model=BookingConfig)
def update_config(
    config: BookingConfig,
    db: Db,
    context: ProtectedContext,
) -> BookingConfig:
    user, _, _ = context
    active = db.scalar(
        select(func.count(BookingJob.id)).where(
            BookingJob.user_id == user.id,
            BookingJob.state.in_(["scheduled", "retry_wait", "running", "submitting"]),
            BookingJob.cancel_requested_at.is_(None),
        )
    )
    if active:
        raise AppError(409, errors.JOB_ACTIVE, "Cancel the active booking job before editing")
    # Classification is no longer selected by the UI. Keep only legacy IDs
    # when reconstructing old jobs; new drafts use the unfiltered places query.
    config.classify_id = None
    return save_config(db, user.id, config)


@app.get("/api/catalog/utilities", response_model=list[UtilityItem])
def catalog_utilities(
    db: Db,
    context: AccountContext,
    refresh: bool = False,
) -> list[UtilityItem]:
    _, account, _ = context
    now = utc_now()
    if not refresh and account.utilities_cache_json and account.utilities_cached_at:
        cached_at = account.utilities_cached_at
        if cached_at.tzinfo is None:
            cached_at = cached_at.replace(tzinfo=timezone.utc)
        if cached_at >= now - timedelta(minutes=10):
            try:
                return [
                    utility
                    for utility in (
                        UtilityItem.model_validate(item)
                        for item in json.loads(account.utilities_cache_json)
                    )
                    if is_supported_utility(utility)
                ]
            except (ValueError, TypeError, json.JSONDecodeError):
                pass
    try:
        utilities = account_read(db, context, lambda client: client.utilities())
    except BookingError as exc:
        raise _upstream_error(exc) from exc
    account.utilities_cache_json = json.dumps(
        [item.model_dump() for item in utilities], ensure_ascii=False
    )
    account.utilities_cached_at = now
    db.commit()
    return utilities


@app.get("/api/account/bookings", response_model=list[BookingHistoryItem])
def account_bookings(
    db: Db,
    context: AccountContext,
    page: int = Query(default=0, ge=0, le=200),
    page_size: int = Query(default=20, ge=1, le=50),
) -> list[BookingHistoryItem]:
    """Lịch sử đặt thật đọc thẳng từ tài khoản Vinhomes Resident. Chỉ đọc."""
    try:
        return account_read(
            db,
            context,
            lambda client: client.utility_history(page_size=page_size, page_number=page),
        )
    except BookingError as exc:
        raise _upstream_error(exc) from exc


@app.post("/api/account/bookings/{booking_id}/cancel", response_model=list[BookingHistoryItem])
def account_cancel_booking(
    booking_id: int,
    payload: CancelBookingRequest,
    db: Db,
    context: ProtectedContext,
) -> list[BookingHistoryItem]:
    """Huỷ một lượt đặt thật ở Vinhomes Resident.

    Không hoàn tác được và không bao giờ tự gửi lại: một phản hồi mơ hồ trở thành
    lỗi bắt người dùng tự kiểm tra, đúng như luật của bước gửi đặt.
    """
    del payload  # Literal["CANCEL"] đã là cổng xác nhận.
    try:
        account_write(db, context, lambda client: client.cancel_booking(booking_id))
    except UnknownSubmissionError as exc:
        raise AppError(502, errors.CANCEL_AMBIGUOUS, str(exc)) from exc
    except AuthenticationError as exc:
        raise AppError(401, errors.SESSION_EXPIRED, str(exc)) from exc
    except (UpstreamTimeoutError, UpstreamUnreachableError, UpstreamStatusError) as exc:
        # Read-type failures can only come from the token refresh before the cancel:
        # the cancel itself was never sent.
        raise _upstream_error(exc) from exc
    except BookingError as exc:
        raise AppError(502, errors.CANCEL_REJECTED, str(exc)) from exc
    try:
        return account_read(db, context, lambda client: client.utility_history())
    except BookingError:
        # Huỷ đã thành công; đọc lại danh sách hỏng không được biến nó thành lỗi.
        return []


@app.get("/api/catalog/categories", response_model=list[CategoryItem])
def catalog_categories(db: Db, context: AccountContext) -> list[CategoryItem]:
    utilities = catalog_utilities(db, context)
    groups: dict[int, CategoryItem] = {}
    ungrouped = 0
    for utility in utilities:
        if utility.group_id is None:
            ungrouped += 1
            continue
        group = groups.get(utility.group_id)
        if group is None:
            group = CategoryItem(id=utility.group_id, name=utility.group_name or f"Group {utility.group_id}")
            groups[utility.group_id] = group
        group.utility_count += 1
    if ungrouped:
        groups[-1] = CategoryItem(id=-1, name="Tiện ích", utility_count=ungrouped)
    return sorted(groups.values(), key=lambda item: item.name.casefold())


@app.get("/api/catalog/time-slots", response_model=list[TimeSlotItem])
def catalog_time_slots(
    db: Db,
    context: AccountContext,
    utility_id: int = Query(gt=0),
    booking_date: str = Query(min_length=19, max_length=19),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
) -> list[TimeSlotItem]:
    try:
        return account_read(
            db,
            context,
            lambda client: client.booking_times(utility_id, booking_date, timezone_name),
        )
    except (BookingError, ValueError) as exc:
        if isinstance(exc, BookingError):
            raise _upstream_error(exc) from exc
        raise AppError(422, errors.INVALID_INPUT, str(exc)) from exc


@app.get("/api/catalog/classifies", response_model=list[ClassifyItem])
def catalog_classifies(
    db: Db,
    context: AccountContext,
    utility_id: int = Query(gt=0),
    booking_date: str = Query(min_length=19, max_length=19),
    time_constraint_id: int = Query(gt=0),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
) -> list[ClassifyItem]:
    try:
        return account_read(
            db,
            context,
            lambda client: client.classifies(
                utility_id,
                time_constraint_id,
                _slot(client, utility_id, booking_date, timezone_name, time_constraint_id).from_time,
            ),
        )
    except BookingError as exc:
        raise _upstream_error(exc) from exc


@app.get("/api/catalog/places", response_model=list[PlaceItem])
def catalog_places(
    db: Db,
    context: AccountContext,
    utility_id: int = Query(gt=0),
    booking_date: str = Query(min_length=19, max_length=19),
    time_constraint_id: int = Query(gt=0),
    classify_id: int | None = Query(default=None, gt=0),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
) -> list[PlaceItem]:
    try:
        return account_read(
            db,
            context,
            lambda client: client.places(
                utility_id,
                classify_id,
                _slot(client, utility_id, booking_date, timezone_name, time_constraint_id).from_time,
                time_constraint_id,
            ),
        )
    except BookingError as exc:
        raise _upstream_error(exc) from exc


@app.get("/api/catalog/ticket-info", response_model=TicketInfo)
def catalog_ticket_info(
    db: Db,
    context: AccountContext,
    booking_date: str = Query(min_length=19, max_length=19),
    place_utility_id: int = Query(gt=0),
    time_constraint_id: int = Query(gt=0),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
) -> TicketInfo:
    try:
        return account_read(
            db,
            context,
            lambda client: client.ticket_info(
                booking_date,
                place_utility_id,
                time_constraint_id,
                timezone_name,
            ),
        )
    except BookingError as exc:
        raise _upstream_error(exc) from exc


@app.get("/api/jobs", response_model=list[JobSummary])
def list_jobs(db: Db, user: UserContext, limit: int = Query(default=30, ge=1, le=100)):
    jobs = db.scalars(
        select(BookingJob)
        .where(BookingJob.user_id == user.id)
        .order_by(BookingJob.created_at.desc())
        .limit(limit)
    ).all()
    return [_job_summary(job) for job in jobs]


@app.get("/api/jobs/active", response_model=JobSummary | None)
def active_job(db: Db, user: UserContext):
    job = db.scalar(
        select(BookingJob)
        .where(
            BookingJob.user_id == user.id,
            BookingJob.state.in_(["scheduled", "retry_wait", "running", "submitting"]),
        )
        .order_by(BookingJob.created_at.desc())
    )
    return _job_summary(job) if job else None



def _job_conflict(db: Session, user_id: int, account_id: int, idempotency_key: str) -> BookingJob | None:
    """Return the job this key already created, or raise if the account has an unresolved one."""
    existing = db.scalar(
        select(BookingJob).where(
            BookingJob.user_id == user_id,
            BookingJob.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    active = db.scalar(
        select(BookingJob).where(
            BookingJob.account_id == account_id,
            BookingJob.state.in_(["scheduled", "retry_wait", "running", "submitting", "manual_review"]),
            BookingJob.cancel_requested_at.is_(None),
        )
    )
    if active:
        raise AppError(409, errors.JOB_NEEDS_REVIEW, "This Vinhomes Resident account already has an unresolved job")
    return None

@app.post("/api/jobs", response_model=JobSummary, status_code=201)
def create_job(
    payload: JobCreateRequest,
    db: Db,
    context: ProtectedContext,
) -> JobSummary:
    user, account, _ = context
    existing = _job_conflict(db, user.id, account.id, payload.idempotency_key)
    if existing:
        return _job_summary(existing)
    config = load_config(db, user.id)
    if not config.is_complete():
        raise AppError(422, errors.SELECTION_INCOMPLETE, "Complete and save every booking selection first")
    # Đọc Vinhomes ngay lúc hẹn giờ: lúc mở cổng worker chỉ gửi, không đọc gì.
    try:
        candidates, notes = account_read(db, context, lambda client: build_candidates(client, config))
    except CandidateError as exc:
        raise AppError(422, errors.SELECTION_INCOMPLETE, str(exc)) from exc
    except BookingError as exc:
        raise _upstream_error(exc) from exc
    # The upstream read takes seconds; another tab may have armed a job meanwhile.
    # Serialise on the account row and check again before inserting.
    db.scalar(select(ProviderAccount).where(ProviderAccount.id == account.id).with_for_update())
    existing = _job_conflict(db, user.id, account.id, payload.idempotency_key)
    if existing:
        return _job_summary(existing)
    scheduled_for = utc_now() if payload.run_immediately else _scheduled_for(config)
    job_start_time = "" if payload.run_immediately else config.start_time
    job = BookingJob(
        user_id=user.id,
        account_id=account.id,
        idempotency_key=payload.idempotency_key,
        state="scheduled",
        booking_date=config.booking_date,
        start_time=job_start_time,
        timezone=config.timezone,
        utility_id=config.utility_id,
        time_constraint_id=config.time_constraint_id,
        classify_id=config.classify_id,
        place_id=config.place_id,
        place_utility_id=config.place_utility_id,
        resident_ticket=config.resident_ticket,
        time_constraint_ids=json.dumps(config.time_constraint_ids),
        place_mode=config.place_mode,
        candidates=json.dumps([candidate.model_dump() for candidate in candidates], ensure_ascii=False),
        retry_interval_seconds=config.countdown_seconds,
        scheduled_for=scheduled_for,
        next_attempt_at=scheduled_for,
        retry_deadline=scheduled_for + timedelta(hours=2),
        result_message=(
            "Booking job is queued to run immediately."
            if payload.run_immediately
            else "Booking job is scheduled."
        ),
    )
    db.add(job)
    db.flush()
    db.add(
        JobLog(
            user_id=user.id,
            job_id=job.id,
            level="warning",
            message=(
                "Live booking job queued for immediate execution from the control panel."
                if payload.run_immediately
                else "Live booking job armed from the control panel."
            ),
        )
    )
    for note in notes:
        db.add(JobLog(user_id=user.id, job_id=job.id, level="info", message=note))
    order = ", ".join(
        f"{index}. {candidate.slot_label} · {candidate.place_name}"
        for index, candidate in enumerate(candidates, start=1)
    )
    db.add(
        JobLog(
            user_id=user.id,
            job_id=job.id,
            level="info",
            message=f"Will try {len(candidates)} courts in order: {order}",
        )
    )
    db.commit()
    return _job_summary(job)


@app.post("/api/jobs/{job_id}/cancel", response_model=JobSummary)
def cancel_job(
    job_id: int,
    db: Db,
    context: ProtectedContext,
) -> JobSummary:
    user, _, _ = context
    job = db.scalar(
        select(BookingJob).where(
            BookingJob.id == job_id,
            BookingJob.user_id == user.id,
        )
    )
    if job is None:
        raise AppError(404, errors.JOB_NOT_FOUND, "Booking job not found")
    if job.state in {"succeeded", "cancelled", "failed", "manual_review"}:
        return _job_summary(job)
    job.cancel_requested_at = utc_now()
    if job.state in {"scheduled", "retry_wait"}:
        job.state = "cancelled"
        job.result_message = "Booking job cancelled."
    else:
        job.result_message = "Stop requested; an in-flight request cannot be interrupted."
    db.add(
        JobLog(
            user_id=user.id,
            job_id=job.id,
            level="warning",
            message=job.result_message,
        )
    )
    db.commit()
    return _job_summary(job)


@app.post("/api/jobs/{job_id}/resolve", response_model=JobSummary)
def resolve_job(
    job_id: int,
    payload: ManualReviewRequest,
    db: Db,
    context: ProtectedContext,
) -> JobSummary:
    user, _, _ = context
    job = db.scalar(
        select(BookingJob).where(
            BookingJob.id == job_id,
            BookingJob.user_id == user.id,
        )
    )
    if job is None:
        raise AppError(404, errors.JOB_NOT_FOUND, "Booking job not found")
    if job.state != "manual_review":
        raise AppError(409, errors.JOB_NOT_REVIEWABLE, "Only manual-review jobs can be resolved")
    if payload.resolution == "booking_exists":
        job.state = "succeeded"
        job.result_message = "User confirmed that the booking exists."
        level = "success"
    else:
        job.state = "failed"
        job.result_message = "User confirmed that no booking was created."
        level = "warning"
    db.add(
        JobLog(
            user_id=user.id,
            job_id=job.id,
            level=level,
            message=job.result_message,
        )
    )
    db.commit()
    return _job_summary(job)


@app.get("/api/logs", response_model=list[LogEntry])
def get_logs(
    db: Db,
    user: UserContext,
    level: str | None = Query(default=None),
    job_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[LogEntry]:
    query = select(JobLog).where(JobLog.user_id == user.id)
    if level:
        query = query.where(JobLog.level == level)
    if job_id:
        query = query.where(JobLog.job_id == job_id)
    rows = db.scalars(query.order_by(JobLog.created_at.desc()).limit(limit)).all()
    return [
        LogEntry(
            id=row.id,
            timestamp=row.created_at,
            level=row.level,
            message=row.message,
            job_id=row.job_id,
        )
        for row in rows
    ]


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise AppError(404, errors.NOT_FOUND, "API route not found")
        return FileResponse(FRONTEND_DIST / "index.html")
