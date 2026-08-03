# CourtKeeper

An unofficial FastAPI + React control panel for browsing Vinhomes Resident utility data and scheduling or immediately running an exact booking selection.

The name is the product's promise: it keeps watch for the court you want and holds it the moment booking opens, so nobody has to be awake at 06:00. The Vietnamese interface calls it CourtKeeper too — the brand string lives in `frontend/src/copy.ts:PRODUCT_NAME` and nowhere else.

The web application provides:

- Server-side Vinhomes login; passwords are never persisted.
- Encrypted upstream access and refresh tokens.
- Opaque `HttpOnly` browser sessions with CSRF protection.
- Tenant-scoped booking configuration, jobs, and persistent logs.
- Read-only catalog pages for utility groups, utilities, booking times, classifies, places, and ticket information.
- Exact booking snapshots using selected utility, slot, classify, place, and place-utility IDs.
- A manual “run immediately” action that bypasses the saved schedule while retaining the same durable job and submission safeguards.
- Monthly-ticket mode is intentionally not exposed; all upstream catalog requests use the normal ticket mode.
- Responsive desktop/mobile navigation, skeleton loading, empty/error states, and reduced-motion support.
- Safe handling of ambiguous booking responses: the job enters manual review and is not automatically submitted again.

This project is not affiliated with, endorsed by, or operated by Vinhomes.

## Safety

The application calls production Vinhomes endpoints. There is no sandbox.

- Starting FastAPI or the React development server does not authenticate or book anything.
- Catalog reads begin only after the user signs in.
- A booking job requires a complete saved selection and the literal confirmation `BOOK`.
- The final booking `POST` is sent once per authorized attempt and is never retried after an ambiguous transport or response failure.
- Automated tests mock all upstream behavior and never contact Vinhomes.

## Local Development

Requirements:

- Python 3.10+
- Node.js 20+

Install dependencies:

```bash
python3 -m pip install -r requirements.txt
npm --prefix frontend install
```

Copy the non-secret template and set the Vinhomes device headers:

```bash
cp .env.example .env
```

Do not add Vinhomes username/password to the web configuration. Users enter them on `/login`; the password exists only for the upstream login request and is not stored.

Start the backend and frontend in separate terminals:

```bash
python3 -m uvicorn backend.main:app --reload
npm --prefix frontend run dev
```

Open `http://127.0.0.1:5173`.

Development uses `control_panel.db` and creates `.control_panel.key` with mode `0600` when the first token is encrypted. Both files are ignored. Deleting the key makes previously stored tokens unreadable and requires users to sign in again.

## Single-Server Build

```bash
npm --prefix frontend run build
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

FastAPI detects `frontend/dist` only at process startup. Build before starting the server, then open `http://127.0.0.1:8000`.

## Verification

Safe backend tests:

```bash
python3 -m unittest discover -s tests
```

Frontend production build and dependency audit:

```bash
npm --prefix frontend run build
npm --prefix frontend audit --omit=dev
```

## Production Deployment

Public deployment requires HTTPS, PostgreSQL, a separate worker, explicit host/origin values, and an explicit registration policy. SQLite and the in-web worker are rejected when `APP_ENV=production`.

1. Copy `.env.production.example` to `.env.production`.
2. Generate a token-encryption key:

```bash
python3 -c 'import base64, secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'
```

3. Set `APP_DOMAIN`, `POSTGRES_PASSWORD`, `TOKEN_ENCRYPTION_KEY`, `ALLOWED_HOSTS`, `ALLOWED_ORIGINS`, `device-inf`, and `device-id`.
4. Choose `REGISTRATION_MODE=open` or `allowlist`. `allowlist` is recommended; populate `ALLOWED_USERNAMES` or `ALLOWED_UPSTREAM_SUBJECTS`.
5. Build and start PostgreSQL, migration, web, worker, and Caddy:

```bash
docker compose --env-file .env.production up --build -d
```

Caddy obtains TLS certificates for `APP_DOMAIN`. The `web` service is not directly published; Caddy is the only public entrypoint.

Run migrations manually when not using Compose:

```bash
alembic upgrade head
```

Production does not call `Base.metadata.create_all()`. Apply migrations before starting web and worker processes.

## Architecture

- `backend/main.py`: authenticated HTTP API, security headers, catalog adapters, config/job/log routes, and built frontend serving.
- `backend/auth.py`: Vinhomes login, encrypted token persistence, opaque web sessions, CSRF/origin checks, and refresh coordination.
- `backend/vinhomes_client.py`: account-scoped upstream client and coupled read/booking sequence.
- `backend/job_runner.py`: durable PostgreSQL job claiming, retry/preflight handling, cancellation gate, and manual-review safety.
- `backend/worker.py`: standalone production worker entrypoint.
- `backend/db_models.py`: tenant-scoped SQLAlchemy persistence.
- `migrations/`: Alembic production schema migrations.
- `frontend/src/pages/`: Login, Dashboard, Booking, Explore, Tickets, and History screens.

Booking flow:

```text
utilities
  -> booking times
  -> classifies
  -> places
  -> ticket info
  -> exact booking POST
```

The utility list exposes optional `utilityGroup` data. The UI derives its “category” view from those groups because the public documentation does not expose an independent category endpoint.

## Session And Job Behavior

- Browser sessions have a seven-day absolute lifetime and a twelve-hour idle limit.
- The browser never receives Vinhomes access/refresh tokens.
- Access/refresh tokens use AES-GCM at rest; the password is never written to the database.
- Logout revokes the current web session but does not silently delete a scheduled server-side job.
- A stop request cancels jobs that have not reached final submission.
- Once final submission starts, the HTTP request cannot be interrupted. A later success is recorded even if stop was requested.
- A worker restart during final submission moves the job to `manual_review`; the user must inspect Resident booking history and resolve it from the History page.
- Preflight failures retry at the configured interval for up to 30 attempts or two hours, whichever comes first.

## Secret History Warning

`main` still tracks `.env`, `session.json`, and `app.log`; this branch has removed them, but Git history on `main` retains them. Before publishing or deploying:

- Rotate the Vinhomes password, tokens, cookies, and device credentials that may have appeared in Git history.
- Remove secret/runtime files from tracking and rewrite repository history where appropriate.
- Do not migrate the legacy plaintext `session.json`; require a fresh login through the web UI.

Adding these files to `.gitignore` does not remove values already committed to Git history.

## API Documentation

Unofficial public collection: [Vinhomes Resident API](https://documenter.getpostman.com/view/22928217/2sBXc7Ljt5)

Use this integration responsibly and in accordance with applicable terms and privacy obligations.
