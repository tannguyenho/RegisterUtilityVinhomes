# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

`AGENTS.md` (imported above) is the authoritative source for runtime-safety rules, data/selection invariants, job semantics, and production constraints. This file only adds what it does not cover.

## Commands

```bash
# Backend tests (in-memory DB, all upstream mocked)
python3 -m unittest discover -s tests

# One class / one test — tests/ has no __init__.py, so use the file-path form
python3 -m unittest discover -s tests -k test_exact_selection_is_used_for_booking
python3 -m unittest discover -s tests -k ClientTests

# Frontend
npm --prefix frontend run build          # tsc -b && vite build
npm --prefix frontend audit --omit=dev

# Alembic
alembic upgrade head
alembic revision -m "description"        # migrations/versions/, YYYYMMDD_NNNN_slug.py naming
```

Dev runs two processes: `python3 -m uvicorn backend.main:app --reload` (port 8000) and `npm --prefix frontend run dev` (port 5173). Vite proxies `/api` → `127.0.0.1:8000`, so the browser only ever talks to 5173 in dev.

## Architecture notes beyond AGENTS.md

**Two schema paths.** `backend/database.py:init_db()` calls `create_all()` + `upgrade_legacy_schema()` in development only; in production it returns early unless `AUTO_CREATE_SCHEMA=1`. `migrations/` is the only production path. `upgrade_legacy_schema()` exists solely to drop the `monthly_ticket` column from pre-Alembic dev databases — the same removal has an Alembic revision.

**Encryption is account-bound.** `SecretBox` (`backend/security.py`) uses AES-GCM with the account identifier as associated data, so ciphertext from one account cannot be decrypted under another. `_application_key()` resolves `TOKEN_ENCRYPTION_KEY` → `APP_SECRET_KEY` → (dev only) a generated `.control_panel.key` at mode `0600`; production raises rather than falling back.

**Worker placement is env-driven.** `RUN_JOB_WORKER_IN_WEB` defaults to `1` in development and `0` in production, so `backend/main.py` starts `JobRunner` in-process locally while production runs `python3 -m backend.worker` as a separate container. `backend/main.py:_validate_runtime()` hard-fails at startup on a production config missing `TOKEN_ENCRYPTION_KEY`, secure cookies, `ALLOWED_HOSTS`/`ALLOWED_ORIGINS`, or an explicit `REGISTRATION_MODE`.

**Backend layering.** `main.py` (routes/DTOs) → `auth.py` (session + upstream tokens) → `vinhomes_client.py` (upstream) with `config_store.py` / `db_models.py` for persistence and `job_runner.py` running independently against the same tables. `models.py` holds the Pydantic DTOs; `BookingConfig.is_complete` is the single definition of "bookable selection".

**Frontend has no framework beyond React.** Routing is `wouter`, state is two contexts (`AuthContext`, `RuntimeContext`), API access is `src/api.ts` only. Styling is the hand-written "Ban Mai" design system: `src/styles/tokens.css` holds the semantic custom properties (colours, type scale, spacing, motion, the `.night` palette) and `src/styles.css` holds every component rule — no Tailwind, no CSS-in-JS, no component library. Components must consume the semantic tokens, never raw hex values, and every `:hover` belongs inside `@media (hover: hover)`.

**Design invariants the UI must keep.** No state is signalled by colour alone — each of the eight job states has its own icon shape in `src/icons.tsx:STATE_ICON` plus its own wording in `src/copy.ts`. Interactive targets are ≥44px (inputs and primary buttons 52px, `font-size: 16px` so iOS does not auto-zoom). `manual_review` is an app-wide mode, not a badge: it takes over Today, locks the booking form, and badges the History tab. Nothing is ever auto-selected — a one-item list still requires an explicit tap; the "Tự động — sân nào còn trống" court card is a choice the user taps, never a default. The slot step is multi-select (max 5) and shows each slot's priority as a number (①②③), with Lên/Xuống/Bỏ buttons. Night watch is a *state*, not a theme toggle: `RuntimeContext.nightWatch` turns on only when a job is live and it is 21:00–06:00 or the OS prefers dark.

**Responsive layout is token-driven.** Components never write their own breakpoints. `src/styles/tokens.css` re-declares five layout variables at 768/1024/1280/1600 — `--gutter`, `--page-y(-end)`, `--content-max`, `--sidebar-w`, `--bottom-nav-h`, `--card-min` — and every rule reads them. `.page` is `max-width: var(--content-max); margin-inline: auto`, so ultra-wide screens centre the column instead of stretching it. The two-column booking wizard, the sticky review aside, and the court × hour matrix all turn on at **1280**, not 1024 (at 1024 the sidebar leaves the wizard's left column ~240px). `BookingPage.TWO_COLUMN_QUERY` must stay in sync with that number.

**Reading real Vinhomes bookings.** `/api/account/bookings` maps upstream `getUtilityHistory` (`GET /utility/v0/customer-utility`); `/api/account/bookings/{id}/cancel` maps `doCancelBooking` (`POST /utility/v0/customer-utility/cancel-booking-with-otp`, body `{"id": …}`). Cancel is destructive and irreversible: it goes through `auth.account_write` (runs the operation **exactly once**, never retries — unlike `account_read`) with `retry_safe=False`, so an ambiguous response becomes `cancel_ambiguous` and the user is told to check the Vinhomes app rather than the tool resending. The UI gates it behind typing `CANCEL`, mirroring `BOOK`/`RESOLVE`. Upstream status codes `"R"` (còn hiệu lực) and `"C"` (đã huỷ) are the only ones observed — unknown codes are shown verbatim, never guessed.

**Booleans on the upstream query string.** `requests` serialises Python `True`/`False` capitalised, which Vinhomes rejects. `MONTHLY_TICKET_DISABLED` is the string `"false"` for that reason; assert the wire format (`monthlyTicket=false` in the prepared URL), not the Python value — a test that mocks `_request` cannot catch this class of bug.

**Error contract.** Every API failure reaches the browser as `{"code": "<stable_slug>", "detail": "<curated English string>"}` — `backend/errors.py` defines the codes, `AppError` carries one, and the `HTTPException`/`Exception` handlers in `backend/main.py` guarantee the envelope (the catch-all returns a generic message so no traceback or driver text escapes). Raise `AppError`, never bare `HTTPException`, so the client can phrase the failure. On the client, `api.ts` converts *everything* — including transport failures, which become `status: 0`, `code: "network"` — into `ApiError`; `src/errors.ts` maps the code to a Vietnamese title plus the action to take, and `components/ErrorNotice.tsx` is the only place errors are rendered (it shows the server's own `detail` behind a "Chi tiết kỹ thuật" disclosure). Never `.catch(() => undefined)` an API call.

**User-facing copy lives in `src/copy.ts`.** Product name, disclaimer, and the per-state label/detail/tone table are defined there; pages import them rather than inlining Vietnamese strings for states. The second person is **"bạn"** throughout (the design documents use "cô"; production overrides that).

## Environment variables

Device headers use legacy `device-inf` / `device-id` names first, then Heroku-safe `DEVICE_INF` / `DEVICE_ID` aliases (`backend/auth.py`). Other keys: `APP_ENV`, `DATABASE_URL`, `TOKEN_ENCRYPTION_KEY`, `COOKIE_SECURE`, `ALLOWED_HOSTS`, `ALLOWED_ORIGINS`, `REGISTRATION_MODE`, `ALLOWED_USERNAMES`, `ALLOWED_UPSTREAM_SUBJECTS`, `RUN_JOB_WORKER_IN_WEB`, `AUTO_CREATE_SCHEMA`. `APP_VERSION_NAME` / `APP_USER_AGENT` override the `app-version-name` / `user-agent` headers sent to Vinhomes (defaults `1.5.7` / `Dart/3.9 (dart:io)`); set them to the version of the Vinhomes Resident app residents run.

Compose must be run as `docker compose --env-file .env.production ...`; without the flag, interpolation picks up the legacy root `.env`.
