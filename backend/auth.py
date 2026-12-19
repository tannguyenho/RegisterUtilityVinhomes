from datetime import datetime, timedelta, timezone
import os
from typing import Annotated, Callable

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend import errors
from backend.database import get_db
from backend.db_models import LoginAttempt, ProviderAccount, User, WebSession, utc_now
from backend.errors import AppError
from backend.models import AuthStatus, LoginRequest
from backend.security import SecretBox, digest, masked_identifier, new_token, safe_json, stable_identifier
from backend.vinhomes_client import AuthenticationError, BookingError, VinhomesClient

SESSION_TTL = timedelta(days=7)
IDLE_TTL = timedelta(hours=12)


def _production() -> bool:
    return os.getenv("APP_ENV", "development").lower() == "production"


def _session_cookie_name() -> str:
    return "__Host-vh_session" if _production() else "vh_session"


def _csrf_cookie_name() -> str:
    return "__Host-vh_csrf" if _production() else "vh_csrf"


def _device_headers() -> tuple[str, str]:
    return (
        os.getenv("device-inf") or os.getenv("DEVICE_INF", ""),
        os.getenv("device-id") or os.getenv("DEVICE_ID", ""),
    )


def _profile_data(response: dict) -> dict:
    data = response.get("data")
    return data if isinstance(data, dict) else {}


def _subject(profile: dict, login_data: dict, username: str) -> str:
    for source in (profile, login_data.get("customerInfo") or {}):
        if isinstance(source, dict):
            for key in ("id", "customerId", "residentId", "userId", "username"):
                if source.get(key) is not None:
                    return str(source[key])
    return stable_identifier(username)


def _account_label(profile: dict, username: str) -> str:
    name = profile.get("fullName") or profile.get("name") or profile.get("username")
    return str(name) if name else masked_identifier(username)


def _expires_at(data: dict, key: str, fallback_hours: int) -> datetime:
    value = data.get(key)
    if isinstance(value, (int, float)):
        return utc_now() + timedelta(seconds=max(60, int(value)))
    return utc_now() + timedelta(hours=fallback_hours)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        _session_cookie_name(),
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=_production() or os.getenv("COOKIE_SECURE", "0") == "1",
        samesite="lax",
        path="/",
    )


def _set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        _csrf_cookie_name(),
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=False,
        secure=_production() or os.getenv("COOKIE_SECURE", "0") == "1",
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    """Xoá cookie phải khai báo cùng thuộc tính như lúc đặt.

    Ở production tên cookie mang tiền tố `__Host-`, mà trình duyệt chỉ chấp nhận
    Set-Cookie cho tên đó khi có `Secure`. Starlette mặc định `secure=False`,
    nên nếu không truyền vào thì lệnh xoá bị từ chối và cookie chết vẫn nằm lại
    trong trình duyệt sau khi đăng xuất.
    """
    secure = _production() or os.getenv("COOKIE_SECURE", "0") == "1"
    response.delete_cookie(
        _session_cookie_name(), path="/", secure=secure, httponly=True, samesite="lax"
    )
    response.delete_cookie(
        _csrf_cookie_name(), path="/", secure=secure, httponly=False, samesite="lax"
    )


def _login_source(request: Request) -> str:
    return stable_identifier(request.client.host if request.client else "unknown")


def _check_login_rate(request: Request, db: Session) -> LoginAttempt:
    cutoff = utc_now() - timedelta(minutes=5)
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < utc_now() - timedelta(days=1)))
    source_hash = _login_source(request)
    attempts = db.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.source_hash == source_hash,
            LoginAttempt.created_at >= cutoff,
        )
    )
    if attempts and attempts >= 10:
        raise AppError(429, errors.LOGIN_RATE_LIMITED, "Too many login attempts. Try again later.")
    attempt = LoginAttempt(source_hash=source_hash)
    db.add(attempt)
    db.commit()
    return attempt


def login(request: Request, response: Response, payload: LoginRequest, db: Session) -> AuthStatus:
    _validate_origin(request)
    attempt = _check_login_rate(request, db)
    device_inf, device_id = _device_headers()
    client = VinhomesClient(
        username=payload.username,
        password=payload.password,
        device_inf=device_inf,
        device_id=device_id,
    )
    try:
        login_data = client.login()
        try:
            profile_response = client.profile()
            profile = _profile_data(profile_response)
        except Exception:
            profile = login_data.get("customerInfo") or {}
    except AuthenticationError as exc:
        raise AppError(401, errors.LOGIN_FAILED, "Vinhomes Resident login failed") from exc

    attempt.successful = True

    subject = _subject(profile, login_data, payload.username)
    mode = os.getenv(
        "REGISTRATION_MODE",
        "allowlist" if _production() else "open",
    ).lower()
    allowed_subjects = {
        value.strip()
        for value in os.getenv("ALLOWED_UPSTREAM_SUBJECTS", "").split(",")
        if value.strip()
    }
    allowed_usernames = {
        value.strip().lower()
        for value in os.getenv("ALLOWED_USERNAMES", "").split(",")
        if value.strip()
    }
    if mode == "allowlist" and subject not in allowed_subjects and payload.username.lower() not in allowed_usernames:
        raise AppError(403, errors.ACCOUNT_NOT_ALLOWED, "This account is not allowed to use the service")
    user = db.scalar(select(User).where(User.upstream_subject == subject))
    if user is None:
        user = User(upstream_subject=subject, account_label=_account_label(profile, payload.username))
        db.add(user)
        db.flush()
    user.account_label = _account_label(profile, payload.username)
    user.profile_json = safe_json(
        {
            key: profile.get(key)
            for key in ("id", "username", "fullName", "name", "email", "phone")
            if profile.get(key) is not None
        }
    )
    user.last_login_at = utc_now()

    account = user.account
    if account is None:
        account = ProviderAccount(user_id=user.id, username_hash=stable_identifier(payload.username))
        db.add(account)
        db.flush()
    account.username_hash = stable_identifier(payload.username)
    account.profile_json = user.profile_json
    box = SecretBox()
    account.encrypted_access_token = box.encrypt(
        str(login_data["accessToken"]), f"provider-account:{account.id}:access"
    )
    account.encrypted_refresh_token = box.encrypt(
        str(login_data["refreshToken"]), f"provider-account:{account.id}:refresh"
    )
    account.access_expires_at = _expires_at(login_data, "expiresIn", 20)
    account.refresh_expires_at = _expires_at(login_data, "refreshExpiresIn", 30)
    account.token_version += 1

    raw_session = new_token(32)
    raw_csrf = new_token(24)
    db.add(
        WebSession(
            user_id=user.id,
            token_hash=digest(raw_session),
            csrf_hash=digest(raw_csrf),
            expires_at=utc_now() + SESSION_TTL,
        )
    )
    db.commit()
    _set_session_cookie(response, raw_session)
    _set_csrf_cookie(response, raw_csrf)
    return AuthStatus(
        authenticated=True,
        credentials_configured=True,
        account_label=user.account_label,
        csrf_token=raw_csrf,
        last_login_at=user.last_login_at,
        message="Connected to Vinhomes Resident services.",
    )


def _session_from_request(request: Request, db: Session) -> tuple[WebSession, User]:
    raw_token = request.cookies.get(_session_cookie_name())
    if not raw_token:
        raise AppError(401, errors.SESSION_EXPIRED, "Login required")
    session = db.scalar(
        select(WebSession).where(
            WebSession.token_hash == digest(raw_token),
            WebSession.revoked_at.is_(None),
        )
    )
    now = utc_now()
    expires_at = _aware(session.expires_at) if session else None
    last_seen_at = _aware(session.last_seen_at) if session else None
    if session is None or expires_at <= now or last_seen_at + IDLE_TTL <= now:
        raise AppError(401, errors.SESSION_EXPIRED, "Session expired")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AppError(401, errors.SESSION_EXPIRED, "Account unavailable")
    session.last_seen_at = now
    db.commit()
    return session, user


def current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    _, user = _session_from_request(request, db)
    return user


def current_context(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> tuple[User, ProviderAccount, WebSession]:
    session, user = _session_from_request(request, db)
    account = user.account
    if account is None:
        raise AppError(409, errors.ACCOUNT_DISCONNECTED, "Vinhomes Resident account is not connected")
    return user, account, session


def csrf_protected(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> tuple[User, ProviderAccount, WebSession]:
    user, account, session = current_context(request, db)
    _validate_origin(request)
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not hmac_compare(supplied, session.csrf_hash):
        raise AppError(403, errors.CSRF_FAILED, "CSRF validation failed")
    return user, account, session


def hmac_compare(raw_token: str, expected_hash: str) -> bool:
    import hmac

    return hmac.compare_digest(digest(raw_token), expected_hash)


def _validate_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin:
        return
    configured = {
        value.strip().rstrip("/")
        for value in os.getenv(
            "ALLOWED_ORIGINS",
            "http://127.0.0.1:5173,http://localhost:5173",
        ).split(",")
        if value.strip()
    }
    host_origin = f"{request.url.scheme}://{request.url.netloc}".rstrip("/")
    configured.add(host_origin)
    if origin.rstrip("/") not in configured:
        raise AppError(403, errors.ORIGIN_FAILED, "Origin validation failed")


def auth_status(request: Request, response: Response, db: Session) -> AuthStatus:
    try:
        session, user = _session_from_request(request, db)
    except HTTPException:
        return AuthStatus(
            authenticated=False,
            credentials_configured=False,
            message="Sign in with your Vinhomes Resident account to continue.",
        )
    raw_csrf = request.cookies.get(_csrf_cookie_name())
    if not raw_csrf or not hmac_compare(raw_csrf, session.csrf_hash):
        raw_csrf = new_token(24)
        session.csrf_hash = digest(raw_csrf)
        db.commit()
    _set_csrf_cookie(response, raw_csrf)
    return AuthStatus(
        authenticated=True,
        credentials_configured=True,
        account_label=user.account_label,
        csrf_token=raw_csrf,
        last_login_at=user.last_login_at,
        message="Session is active.",
    )


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def logout(request: Request, response: Response, db: Session) -> None:
    raw_token = request.cookies.get(_session_cookie_name())
    if raw_token:
        session = db.scalar(select(WebSession).where(WebSession.token_hash == digest(raw_token)))
        if session:
            session.revoked_at = utc_now()
            db.commit()
    _clear_session_cookie(response)


def account_client(
    db: Session,
    account: ProviderAccount,
    *,
    refresh_ahead: bool = False,
    on_refresh_failure: Callable[[str], None] | None = None,
) -> VinhomesClient:
    """Client for ``account``, refreshing its upstream token when needed.

    ``refresh_ahead`` renews the token even if the stored expiry looks far away: the
    worker uses it just before the opening so the whole run has a full-lifetime token
    (production tokens died mid-run while their stored expiry still looked valid). If
    that renewal fails while the current token has not expired, the current token is
    used and ``on_refresh_failure`` receives the reason.
    """
    expires_at = _aware(account.access_expires_at) if account.access_expires_at else None
    needs_refresh = refresh_ahead or not expires_at or expires_at <= utc_now() + timedelta(minutes=2)
    if needs_refresh:
        account = db.scalar(
            select(ProviderAccount)
            .where(ProviderAccount.id == account.id)
            .with_for_update()
        )
        if account is None:
            raise AuthenticationError("Vinhomes Resident account is unavailable")
    box = SecretBox()
    try:
        access = box.decrypt(
            str(account.encrypted_access_token), f"provider-account:{account.id}:access"
        )
        refresh = box.decrypt(
            str(account.encrypted_refresh_token), f"provider-account:{account.id}:refresh"
        )
    except Exception as exc:
        raise AuthenticationError("Stored Vinhomes Resident session is unavailable") from exc

    device_inf, device_id = _device_headers()
    client = VinhomesClient(
        access_token=access,
        refresh_token=refresh,
        device_inf=device_inf,
        device_id=device_id,
    )
    # Re-read under the row lock: another request may have refreshed meanwhile.
    expires_at = _aware(account.access_expires_at) if account.access_expires_at else None
    if refresh_ahead or not expires_at or expires_at <= utc_now() + timedelta(minutes=2):
        try:
            data = client.refresh()
        except BookingError as exc:
            still_valid = expires_at is not None and expires_at > utc_now()
            if not (refresh_ahead and still_valid):
                raise
            db.rollback()  # release the row lock; nothing was changed
            if on_refresh_failure is not None:
                on_refresh_failure(str(exc))
            return client
        account.encrypted_access_token = box.encrypt(
            str(data["accessToken"]), f"provider-account:{account.id}:access"
        )
        account.encrypted_refresh_token = box.encrypt(
            str(data.get("refreshToken", client.refresh_token_value)),
            f"provider-account:{account.id}:refresh",
        )
        account.access_expires_at = _expires_at(data, "expiresIn", 20)
        account.token_version += 1
        db.commit()
    return client


def account_write(db: Session, context, operation):
    """Chạy đúng một lần, không bao giờ thử lại.

    `account_read` thử lại khi phiên upstream hết hạn — an toàn cho lệnh đọc,
    nhưng với một yêu cầu ghi đã bay đi thì thử lại nghĩa là có nguy cơ tác động
    hai lần. Token được làm mới *trước* khi gửi, nên lỗi xác thực ở bước đó
    xảy ra khi chưa có gì được gửi đi.
    """
    _, account, _ = context
    return operation(account_client(db, account))


def account_read(db: Session, context, operation):
    _, account, session = context
    try:
        return operation(account_client(db, account))
    except AuthenticationError:
        db.refresh(account)
        account.access_expires_at = utc_now()
        db.commit()
        try:
            return operation(account_client(db, account))
        except AuthenticationError:
            session.revoked_at = utc_now()
            db.commit()
            raise
