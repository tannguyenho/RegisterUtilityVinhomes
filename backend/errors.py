"""Stable machine-readable error codes for the browser client.

`detail` stays a curated English string for operators and logs; `code` is what the
React client maps to a Vietnamese sentence plus the action the user should take.
Never put upstream payloads, tokens, cookies, headers, or exception bodies in either.
"""

from fastapi import HTTPException


class AppError(HTTPException):
    """HTTPException carrying a stable `code` alongside the human-readable detail."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.code = code


# Codes the client knows how to phrase. Anything else falls back to the status code.
LOGIN_FAILED = "login_failed"
LOGIN_RATE_LIMITED = "login_rate_limited"
ACCOUNT_NOT_ALLOWED = "account_not_allowed"
SESSION_EXPIRED = "session_expired"
CSRF_FAILED = "csrf_failed"
ORIGIN_FAILED = "origin_failed"
ACCOUNT_DISCONNECTED = "account_disconnected"
JOB_ACTIVE = "job_active"
JOB_NEEDS_REVIEW = "job_needs_review"
JOB_NOT_FOUND = "job_not_found"
JOB_NOT_REVIEWABLE = "job_not_reviewable"
SELECTION_INCOMPLETE = "selection_incomplete"
UPSTREAM_UNAVAILABLE = "upstream_unavailable"
UPSTREAM_REJECTED = "upstream_rejected"
UPSTREAM_TIMEOUT = "upstream_timeout"
UPSTREAM_UNREACHABLE = "upstream_unreachable"
UPSTREAM_RATE_LIMITED = "upstream_rate_limited"
UPSTREAM_MISSING_DATA = "upstream_missing_data"
INVALID_INPUT = "invalid_input"
NOT_FOUND = "not_found"
CANCEL_REJECTED = "cancel_rejected"
CANCEL_AMBIGUOUS = "cancel_ambiguous"


def code_for_status(status_code: int) -> str:
    """Fallback so every error the client sees carries some code."""
    return {
        400: INVALID_INPUT,
        401: SESSION_EXPIRED,
        403: CSRF_FAILED,
        404: NOT_FOUND,
        409: JOB_ACTIVE,
        422: INVALID_INPUT,
        429: LOGIN_RATE_LIMITED,
        502: UPSTREAM_UNAVAILABLE,
    }.get(status_code, "server_error")
