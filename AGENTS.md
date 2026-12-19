# Repository Guide

## Runtime Safety

- `backend.main:app` is safe to import/start: no upstream authentication or booking occurs at startup. Catalog calls require web login; booking requires a saved exact selection plus `BOOK` confirmation.
- Every upstream endpoint is production; there is no sandbox. Automated tests must mock `VinhomesClient`, and no test/preview may call live endpoints.
- A booking POST is never resent. Transport failure, malformed response, worker death, or a non-success envelope must become `manual_review`, never another automatic POST. The only thing that may follow a POST is a POST for a *different* frozen candidate, and only after an explicit HTTP 4xx rejection (`BookingRejectedError`, never 401).
- The legacy CLI (`app.py`) and its runtime files (`session.json`, `app.log`) are removed from this branch; the web application is the only entry point.
- `.env`, `session.json`, and `app.log` remain in Git history on `main` and may contain secrets. Do not read/print them, include values in patches, or migrate legacy tokens. Deleting them here does not remove historical exposure — rotate the credentials.

## Setup And Verification

- Install with `python3 -m pip install -r requirements.txt` and `npm --prefix frontend install`.
- Run backend tests with `python3 -m unittest discover -s tests`; they use an in-memory database and mocked upstream calls.
- Run `npm --prefix frontend run build` and `npm --prefix frontend audit --omit=dev` for frontend verification.
- Local development uses two processes: `python3 -m uvicorn backend.main:app --reload` and `npm --prefix frontend run dev`.
- FastAPI serves `frontend/dist` only if it exists at process startup. Build before single-server mode.

## Architecture

- `backend/main.py` owns authenticated HTTP routes, security middleware, DTO projection, and SPA serving.
- `backend/auth.py` owns opaque web sessions, CSRF/origin checks, encrypted upstream tokens, refresh coordination, login rate limiting, and optional allowlisting. Passwords are never persisted.
- `backend/vinhomes_client.py` is account-scoped and never reads credentials/session files. Preserve the coupled flow: utilities -> booking times -> classifies -> places -> ticket info -> booking.
- `backend/job_runner.py` claims durable jobs from PostgreSQL/SQLite. Production runs it separately via `python3 -m backend.worker`; `RUN_JOB_WORKER_IN_WEB` defaults off in production.
- `backend/db_models.py` is tenant-scoped. Ownership always comes from the authenticated session, never request-supplied user IDs.
- `migrations/` is the production schema source. Production does not auto-create tables; run `alembic upgrade head` first.
- React pages live under `frontend/src/pages/`; `api.ts` is the only browser API wrapper and keeps the CSRF token in memory.

## Data And Selection Rules

- Catalog endpoints are explicit read adapters, not a generic upstream proxy. Return allowlisted DTO fields only; do not expose raw provider JSON, tokens, cookies, headers, or exception bodies.
- “Categories” are derived from optional `utilityGroup` values returned by `GET /utility/v0/utility`; no independent category endpoint is verified.
- `BookingConfig.is_complete` is the definition of a bookable selection: `booking_date`, `utility_id`, 1–5 prioritised `time_constraint_ids` (the first mirrors `time_constraint_id`), and either `place_mode="auto"` or both `place_id` and `place_utility_id`. Never silently select index zero or substitute a different result; `place_mode="auto"` (try every court in Vinhomes order) is the one exception and only an explicit user tap turns it on.
- Monthly-ticket mode is intentionally unsupported. Do not add it to DTOs, persistence, jobs, or UI; the two required upstream query parameters stay hardcoded to `false` inside `VinhomesClient`.
- IDs are read fresh from Vinhomes when a job is armed (`backend/candidates.py:build_candidates`) and frozen on the job as an ordered `candidates` list (slot priority, then Vinhomes court order, max 20). Vinhomes answers HTTP 400 before opening and is slow at opening, so the worker does not re-read before POSTing; a wrong ID is rejected by Vinhomes, not booked. Slot and court IDs have been observed stable across dates; when the target date is not readable yet the builder uses today's catalog and shifts `from_time`.
- Timestamps use an explicit IANA timezone (default `Asia/Ho_Chi_Minh`) and are persisted as UTC instants. Do not reintroduce host-local naive conversion from legacy code.

## Job Semantics

- Job creation uses a per-user idempotency key and freezes an immutable selection snapshot. Editing defaults later must not change an armed job.
- A scheduled job's first attempt is claimed `BOOKING_PREPARE_LEAD_SECONDS` (default 45, max 120) early: `VinhomesClient.prepare_booking` runs the whole preflight, the worker waits (polling stop every 0.5s), and only `submit_booking` runs at `scheduled_for`. A failed early preflight falls back to the full `book()` at the scheduled time. No POST and no retry ever starts before `scheduled_for`; a worker shutdown during the wait re-arms the job.
- Jobs with `candidates` skip the early preflight and send candidate #1 at `scheduled_for` (+`BOOKING_FIRE_OFFSET_MS`, default 0, ±2000). Each explicit 4xx is logged with Vinhomes' trimmed reason and the next candidate is sent immediately, each through the stop gate (`_submission_gate` → `submitting`, `_reopen_after_rejection` → `running`). When the list is exhausted one `places` re-read per slot classifies each rejected court: full/missing → `taken` (never resent); still free or unreadable → `unclear`, retried after 1s only within 60s of opening; otherwise the job `failed`. Hard cap: 20 POSTs per job. A 4xx never schedules `retry_wait`. An HTTP 403 is a refusal of the request itself (observed 19/12 on free and full courts alike): the job stops after that one POST and fails, it never tries the next candidate. Rejection logs carry Vinhomes' `code`/`error`, the JSON field *names* (never values) or the content type, and the `Server` header. Jobs without `candidates` (armed before this change) keep the legacy path.
- A job claimed before its opening calls `account_client(..., refresh_ahead=True)`: the Vinhomes token is renewed then, whatever the stored expiry says (production tokens died ~2 min after 08:30 while still looking valid). If that renewal fails and the current token has not expired, the run continues with it and logs a warning. `VinhomesClient.refresh` raises `AuthenticationError` only for an explicit 400/401/403; a timeout, 5xx or 429 stays a transient read error and is retried, never reported as an expired session.
- Retry only preflight/read failures. Jobs stop after 30 attempts or two hours. `manual_review` blocks another job for the same upstream account until explicitly resolved.
- Stop and final submission share a database gate. If stop commits first, no POST begins; after state becomes `submitting`, stop cannot interrupt the HTTP request.
- Worker recovery may retry expired `running` preflight leases, but expired `submitting` jobs must become `manual_review`.
- User-visible logs are persisted in `job_logs`; never log credentials, tokens, cookies, authorization headers, request checksums, or complete upstream payloads.

## Production Constraints

- Public deployment requires `APP_ENV=production`, PostgreSQL `DATABASE_URL`, a URL-safe base64 32-byte `TOKEN_ENCRYPTION_KEY`, secure cookies, explicit `ALLOWED_HOSTS`/`ALLOWED_ORIGINS`, and explicit `REGISTRATION_MODE`.
- Prefer `REGISTRATION_MODE=allowlist` for this unofficial integration. Compose must be invoked with `docker compose --env-file .env.production ...` so interpolation does not consume the legacy root `.env`.
- Use Caddy/HTTPS and a separate worker. SQLite and in-web workers are development-only and rejected/defaulted off in production.
- Changing/deleting the encryption key makes stored upstream tokens unreadable; users must sign in again. Do not add compatibility fallback to plaintext legacy sessions.
