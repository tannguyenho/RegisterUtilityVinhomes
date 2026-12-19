# Vinhome Register

Ứng dụng web **không chính thức** giúp cư dân Vinhomes xem tiện ích, chọn chính xác ngày/giờ/sân và hẹn hệ thống gửi yêu cầu đặt chỗ.

> Không thuộc, không được Vinhomes xác nhận hoặc vận hành. Ứng dụng gọi **API production thật** của Vinhomes Resident; không có sandbox.

## Tính năng

- Đăng nhập Vinhomes Resident phía server; mật khẩu không được lưu.
- Session trình duyệt opaque, cookie `HttpOnly`, CSRF protection.
- Mã hóa access/refresh token trước khi lưu.
- Khám phá tiện ích, khung giờ, loại sân và sân cụ thể.
- Lưu cấu hình đặt chỗ theo từng tài khoản.
- Hẹn giờ hoặc gửi ngay với xác nhận gõ `BOOK`.
- Chỉ retry lỗi kiểm tra dữ liệu; không tự gửi lại booking POST mơ hồ.
- Kết quả không rõ ràng chuyển sang `manual_review`, yêu cầu kiểm tra trong app Vinhomes Resident.
- Lịch sử lượt đặt, log an toàn, trạng thái loading/error/empty responsive mobile.
- Supabase PostgreSQL được dùng qua SQLAlchemy; không cần Supabase JS hoặc Supabase Auth.

## 1. Yêu cầu hệ thống

### Phát triển local

- Python 3.10+
- Node.js 20+
- npm
- Git

### Production Docker

- Docker Engine
- Docker Compose v2
- Một domain trỏ DNS về máy chủ
- HTTPS cho domain (Caddy tự xin chứng chỉ)

### Production Wasmer

- Tài khoản Wasmer
- Wasmer CLI 7+
- Supabase PostgreSQL hoặc PostgreSQL tương thích
- Hai device header hợp lệ cho Vinhomes Resident

## 2. Cài đặt từ GitHub

Repository hiện ở chế độ private:

```bash
git clone https://github.com/Superherokiner/vinhome-register.git
cd vinhome-register
```

Nếu repository private, đăng nhập GitHub trước bằng GitHub CLI hoặc dùng SSH:

```bash
gh auth login
gh repo clone Superherokiner/vinhome-register
cd vinhome-register
```

## 3. Chạy local

### 3.1. Cài backend

```bash
python3 -m venv .venv
source .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 3.2. Cài frontend

```bash
npm --prefix frontend ci
```

### 3.3. Tạo biến môi trường

```bash
cp .env.example .env
```

Mở `.env`, thay `device-inf` và `device-id` bằng giá trị hợp lệ của deployment. Không commit `.env`.

Các biến local chính:

```dotenv
APP_ENV=development
DATABASE_URL=sqlite:///./control_panel.db
TOKEN_ENCRYPTION_KEY=
COOKIE_SECURE=0
ALLOWED_HOSTS=127.0.0.1,localhost,testserver
ALLOWED_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
RUN_JOB_WORKER_IN_WEB=1
REGISTRATION_MODE=open
```

Không thêm username/password Vinhomes vào file cấu hình. Người dùng nhập chúng tại màn hình `/login`; password chỉ tồn tại trong request đăng nhập.

### 3.4. Khởi động

Mở hai terminal tại thư mục project.

Terminal 1:

```bash
source .venv/bin/activate
python -m uvicorn backend.main:app --reload --port 8000
```

Terminal 2:

```bash
npm --prefix frontend run dev
```

Mở <http://127.0.0.1:5173>.

Vite proxy request `/api` sang backend port `8000`.

### 3.5. Chạy single-server sau khi build

```bash
npm --prefix frontend run build
source .venv/bin/activate
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Mở <http://127.0.0.1:8000>.

FastAPI chỉ mount `frontend/dist` khi process khởi động. Nếu build sau khi server đã chạy, phải restart server.

## 4. Supabase PostgreSQL

Ứng dụng dùng Supabase như PostgreSQL managed, không dùng Supabase Auth.

### 4.1. Tạo database

1. Mở <https://supabase.com/dashboard>.
2. Tạo project mới.
3. Vào **Project Settings → Database → Connect**.
4. Chọn **Session pooler** khi deploy trên Wasmer hoặc môi trường mạng hạn chế.
5. Sao chép connection string, không đưa password vào Git.

Định dạng biến bắt buộc:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/postgres?sslmode=require
```

Nếu password có ký tự đặc biệt (`@`, `#`, `/`, `:`...), URL-encode password trước khi ghép URL.

Ví dụ cấu trúc pooler, dùng giá trị của project thật:

```text
postgresql+psycopg://postgres.PROJECT_REF:PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres?sslmode=require
```

Không dùng `anon key` hoặc `service_role key` thay cho `DATABASE_URL`.

### 4.2. Chạy migration local

```bash
source .venv/bin/activate
alembic upgrade head
```

Migration tạo các bảng user, session, provider account, booking config, booking job và job log. Production không tự gọi `create_all()`; phải chạy migration trước.

### 4.3. Kiểm tra kết nối

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
curl http://127.0.0.1:8000/api/health
```

Kết quả mong đợi:

```json
{"status":"ok","version":"2.0.0"}
```

## Heroku + Supabase

Heroku dùng `heroku.yml` và image Docker hiện tại. Manifest chạy migration trong release phase, web đọc `$PORT`, worker chạy riêng.

### Tạo app và deploy

Tên app Heroku phải duy nhất toàn cầu. Ví dụ:

```bash
heroku login
heroku create registerutilityvinhomes
heroku stack:set container --app registerutilityvinhomes
heroku git:remote --app registerutilityvinhomes
```

Thiết lập Config Vars trong Heroku Dashboard → Settings → Config Vars trước khi push. Không commit, in ra hoặc lưu secret vào shell history.

```text
APP_ENV=production
DATABASE_URL=postgresql+psycopg://<SUPABASE_SESSION_POOLER_USER>:<URL_ENCODED_PASSWORD>@<POOLER_HOST>:<PORT>/postgres?sslmode=require
TOKEN_ENCRYPTION_KEY=<base64url-32-byte-key>
COOKIE_SECURE=1
ALLOWED_HOSTS=registerutilityvinhomes.herokuapp.com
ALLOWED_ORIGINS=https://registerutilityvinhomes.herokuapp.com
REGISTRATION_MODE=open
ALLOWED_USERNAMES=
ALLOWED_UPSTREAM_SUBJECTS=
RUN_JOB_WORKER_IN_WEB=0
AUTO_CREATE_SCHEMA=0
DEVICE_INF=<device-inf>
DEVICE_ID=<device-id>
```

Dùng Supabase **Session Pooler** ban đầu. Không dùng `anon key` hoặc `service_role key` thay cho `DATABASE_URL`; URL-encode password nếu có ký tự đặc biệt. Giữ nguyên `TOKEN_ENCRYPTION_KEY`: đổi key làm token Vinhomes đã lưu không giải mã được.

```bash
git add heroku.yml backend/auth.py tests/test_backend.py .env.production.example README.md CLAUDE.md
git commit -m "Deploy container app on Heroku"
git push heroku HEAD:main
heroku ps:scale web=1:basic worker=1:basic --app registerutilityvinhomes
```

`web=1` phục vụ website; `worker=1` xử lý booking jobs. Hai Basic dyno có tính phí. Không dùng Eco/sleeping dyno cho job đặt chỗ theo thời gian.

### Kiểm tra

Release phải hoàn tất `alembic upgrade head` trước khi web/worker chạy. Sau deploy:

```bash
heroku ps --app registerutilityvinhomes
curl --fail --silent --show-error https://registerutilityvinhomes.herokuapp.com/api/health
curl --fail --silent --show-error --output /dev/null https://registerutilityvinhomes.herokuapp.com/
heroku logs --tail --dyno worker.1 --app registerutilityvinhomes
```

`REGISTRATION_MODE=open` cho phép mọi tài khoản Vinhomes Resident hợp lệ đăng nhập, gồm số điện thoại và email; Vinhomes vẫn xác thực thông tin đăng nhập. Không tạo booking thật để kiểm tra deploy; chỉ test đăng nhập/catalog sau khi xác nhận đúng device headers và database. Nếu tên app đã bị dùng, chọn slug khác rồi cập nhật `ALLOWED_HOSTS`/`ALLOWED_ORIGINS`.

## 5. Deploy bằng Docker Compose

Prepared config `.env.production.example` dùng `DEVICE_INF`/`DEVICE_ID` cho Heroku; Compose vẫn chấp nhận `device-inf`/`device-id` legacy.


## 5. Deploy bằng Docker Compose

Cách này chạy PostgreSQL local trong Compose, **không dùng Supabase**.

Nếu muốn dùng Supabase, dùng hướng dẫn Wasmer ở mục 6 hoặc tự chỉnh `compose.yaml` để không ghi đè `DATABASE_URL` về service `db`.

### 5.1. Tạo file production

```bash
cp .env.production.example .env.production
```

Tạo khóa mã hóa 32 byte:

```bash
python3 -c 'import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'
```

Điền các biến sau trong `.env.production`:

```dotenv
APP_ENV=production
DATABASE_URL=postgresql+psycopg://utility:change-me@db:5432/utility_control
TOKEN_ENCRYPTION_KEY=<khóa-vừa-tạo>
COOKIE_SECURE=1
ALLOWED_HOSTS=booking.example.com
ALLOWED_ORIGINS=https://booking.example.com
RUN_JOB_WORKER_IN_WEB=0
APP_DOMAIN=booking.example.com
POSTGRES_PASSWORD=<mật-khẩu-postgres-mạnh>
REGISTRATION_MODE=open
ALLOWED_USERNAMES=
device-inf=<device-header-hợp-lệ>
device-id=<device-header-hợp-lệ>
```

`ALLOWED_HOSTS` và `ALLOWED_ORIGINS` phải khớp domain thật. Không dùng `*` trong production.

### 5.2. Khởi động

```bash
docker compose --env-file .env.production up --build -d
```

Compose khởi động theo thứ tự:

1. PostgreSQL
2. Migration (`alembic upgrade head`)
3. Web FastAPI
4. Worker xử lý booking
5. Caddy HTTPS

Xem log:

```bash
docker compose --env-file .env.production logs -f web worker caddy
```

Dừng ứng dụng:

```bash
docker compose --env-file .env.production down
```

Không dùng `docker compose down -v` nếu chưa muốn xóa volume database.

## 6. Deploy lên Wasmer + Supabase

App mặc định đang chạy tại:

<https://vinhome-register.wasmer.app>

### 6.1. Cài và đăng nhập Wasmer CLI

Cài Wasmer theo tài liệu: <https://docs.wasmer.io/edge/cli>.

```bash
wasmer --version
wasmer auth login
wasmer whoami
```

### 6.2. Build frontend trước khi deploy

```bash
npm --prefix frontend ci
npm --prefix frontend run build
```

`frontend/dist` phải tồn tại. FastAPI dùng thư mục này để phục vụ `/` và các route SPA.

### 6.3. Tạo secret trên Wasmer

Thay các giá trị trong dấu `<...>`. Không dán secret vào shell history nếu máy dùng chung.

```bash
APP=chadashi_work/vinhome-register

wasmer app secret create --app "$APP" APP_ENV production --non-interactive
wasmer app secret create --app "$APP" COOKIE_SECURE 1 --non-interactive
wasmer app secret create --app "$APP" DATABASE_URL '<SUPABASE_POOLER_URL>' --non-interactive
wasmer app secret create --app "$APP" ALLOWED_HOSTS vinhome-register.wasmer.app --non-interactive
wasmer app secret create --app "$APP" ALLOWED_ORIGINS https://vinhome-register.wasmer.app --non-interactive
wasmer app secret create --app "$APP" AUTO_CREATE_SCHEMA 0 --non-interactive
wasmer app secret create --app "$APP" REGISTRATION_MODE open --non-interactive
wasmer app secret create --app "$APP" ALLOWED_USERNAMES '' --non-interactive
wasmer app secret create --app "$APP" device-inf '<DEVICE_INF_HOP_LE>' --non-interactive
wasmer app secret create --app "$APP" device-id '<DEVICE_ID_HOP_LE>' --non-interactive
```

Tạo `TOKEN_ENCRYPTION_KEY` riêng cho deployment:

```bash
TOKEN_KEY="$(openssl rand 32 | base64 -w0 | tr '+/' '-_' | tr -d '=')"
wasmer app secret create --app "$APP" TOKEN_ENCRYPTION_KEY "$TOKEN_KEY" --non-interactive
unset TOKEN_KEY
```

Nếu secret đã tồn tại, dùng `update` thay cho `create`:

```bash
wasmer app secret update --app "$APP" DATABASE_URL '<SUPABASE_POOLER_URL>' --non-interactive
```

### 6.4. Deploy

```bash
wasmer app deploy \
  --dir . \
  --app-name vinhome-register \
  --owner chadashi_work \
  --build-remote \
  --no-wait
```

Wasmer Anybuild sẽ cài Python dependencies, chạy migration post-deploy và khởi động Uvicorn.

Kiểm tra:

```bash
curl https://vinhome-register.wasmer.app/api/health
wasmer app logs "$APP" --from 10m --max 100
```

Log thành công cần có các dòng tương tự:

```text
Context impl PostgresqlImpl
Application startup complete
Uvicorn running on http://0.0.0.0:8080
```

Sau deploy, mở:

<https://vinhome-register.wasmer.app>

### 6.5. Worker trên Wasmer

Ứng dụng production khuyến nghị web và worker chạy tách biệt. Compose đã có service `worker`; Wasmer app một service không tự tạo worker riêng.

Nếu chỉ cần preview giao diện/API, giữ:

```text
RUN_JOB_WORKER_IN_WEB=0
```

Muốn chạy booking job trên một instance Wasmer duy nhất, phải đánh giá rõ trade-off và vận hành worker trong web process; không dùng cấu hình này cho hệ thống production nhiều instance nếu chưa có cơ chế claim job riêng.

## 7. Kiểm thử

Backend tests dùng database in-memory và mock toàn bộ upstream Vinhomes:

```bash
python3 -m unittest discover -s tests
```

Build frontend:

```bash
npm --prefix frontend run build
```

Audit dependency production:

```bash
npm --prefix frontend audit --omit=dev
```

Không test booking thật bằng test tự động. API upstream là production.

## 8. Luồng đặt chỗ an toàn

```text
utilities
  → booking times
  → classifies
  → places
  → ticket info
  → exact booking POST
```

Các quy tắc không được phá vỡ:

- Chọn lại ngày/tiện ích sẽ xóa các lựa chọn phía sau.
- Không tự chọn mục đầu tiên, kể cả danh sách chỉ có một mục.
- Booking chỉ hợp lệ khi đủ `utility_id`, `time_constraint_id`, `classify_id`, `place_id`, `place_utility_id`.
- Mỗi tài khoản chỉ có một job đang hoạt động.
- Sau khi vào `submitting`, không thể dừng request đang bay.
- Phản hồi mơ hồ chuyển sang `manual_review`, không tự POST lần hai.
- Xác nhận booking bắt buộc gõ `BOOK`; xử lý manual review bắt buộc gõ `RESOLVE`.
- Job dừng sau tối đa 30 lần thử hoặc 2 giờ.
- Không lưu hoặc hiển thị password, token, cookie hay authorization header trong log.

## 9. Cấu trúc chính

- `backend/main.py`: API FastAPI, security middleware và phục vụ SPA.
- `backend/auth.py`: login Vinhomes, session, CSRF, refresh và token encryption.
- `backend/vinhomes_client.py`: client upstream theo từng account.
- `backend/job_runner.py`: claim job, preflight, retry, cancel và manual review.
- `backend/worker.py`: entrypoint worker production riêng.
- `backend/database.py`: SQLAlchemy engine và session.
- `backend/db_models.py`: model tenant-scoped.
- `migrations/`: Alembic schema production.
- `frontend/src/pages/`: Login, Dashboard, Booking, Explore, Tickets và History.
- `frontend/src/api.ts`: browser API wrapper duy nhất.
- `frontend/src/styles/`: design tokens và CSS responsive.

## 10. Xử lý lỗi thường gặp

### `Production requires PostgreSQL via DATABASE_URL`

Đang chạy `APP_ENV=production` nhưng `DATABASE_URL` là SQLite hoặc chưa được inject. Đặt Supabase/PostgreSQL URL dạng `postgresql+psycopg://...` rồi redeploy.

### `couldn't import psycopg` hoặc `libpq library not found`

Đảm bảo `requirements.txt` có các package psycopg hiện tại, sau đó build lại image/deployment:

```bash
pip install -r requirements.txt
npm --prefix frontend run build
```

### Trang `/` trả `404`

Frontend chưa được build hoặc `frontend/dist` bị loại khỏi archive. Chạy:

```bash
npm --prefix frontend run build
ls frontend/dist/index.html
```

Sau đó deploy lại và restart backend.

### `Invalid host header`

`ALLOWED_HOSTS` chưa chứa hostname đang truy cập. Thêm hostname chính xác, ví dụ `vinhome-register.wasmer.app`, rồi redeploy.

### Migration lỗi kết nối Supabase

- Dùng Session pooler port `6543`.
- Thêm `?sslmode=require`.
- Kiểm tra project Supabase còn hoạt động.
- URL-encode password.
- Không dùng `anon key` thay connection string.

### Không thấy job tự chạy

Kiểm tra worker:

```bash
docker compose --env-file .env.production logs -f worker
```

Trên Wasmer, kiểm tra kiến trúc worker trước khi bật booking thật; API/UI healthy không đồng nghĩa worker đang chạy.

## 11. Bảo mật trước khi public

- Đổi mọi credential từng xuất hiện trong Git history hoặc chat.
- Không commit `.env`, database password, `TOKEN_ENCRYPTION_KEY`, Vinhomes password/token/cookie.
- Dùng `REGISTRATION_MODE=allowlist`.
- Dùng HTTPS và cookie secure.
- Giới hạn `ALLOWED_HOSTS`/`ALLOWED_ORIGINS` theo domain thật.
- Không dùng dữ liệu production trong test.
- Kiểm tra quyền truy cập repository GitHub private.
- Nếu phát hiện secret đã commit, rotate secret trước; xóa file khỏi Git không xóa secret khỏi history.

## 12. Tài liệu liên quan

- GitHub: <https://github.com/Superherokiner/vinhome-register>
- Wasmer Edge CLI: <https://docs.wasmer.io/edge/cli>
- Supabase: <https://supabase.com/docs>
- Vinhomes Resident API collection: <https://documenter.getpostman.com/view/22928217/2sBXc7Ljt5>
