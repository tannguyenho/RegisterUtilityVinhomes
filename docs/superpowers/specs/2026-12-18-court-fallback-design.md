# Gửi thẳng đúng giờ, tự chuyển sân & nhiều khung giờ ưu tiên — thiết kế

Ngày: 18/12/2026 · Trạng thái: chờ duyệt · Nền: code đang chạy trên Heroku (`8c83659f`, đã đưa vào
nhánh ở commit `ea64313`).

## Vì sao — số liệu thật từ production

Log job #6 (16/12) và #9 (18/12) trong database production cho thấy cùng một kịch bản:

| Thời điểm (giờ VN) | Chuyện gì xảy ra |
|---|---|
| 08:29:20 | Đọc sớm (45 giây trước giờ mở) thất bại: `HTTP 400` — Vinhomes chưa trả dữ liệu trước 08:30 |
| 08:30:00 → 08:30:09.9 | Đọc lại toàn bộ (4 lệnh) ngay lúc mở; máy chủ Vinhomes chậm, mất **~10 giây** |
| 08:30:09.9 | Lượt gửi đầu tiên — bị từ chối (4xx) |
| 08:30:21 → 08:31:51 | Gửi lại **đúng sân cũ** 12 lần nữa, mỗi ~9 giây, lần nào cũng bị từ chối |
| 08:31:58 | "Session expired" → job dừng hẳn (`failed`) |

Ngày 16/12 giống hệt: 20 lần gửi cùng một sân, đều bị từ chối, tới khi người dùng bấm dừng.

Kết luận:

1. **Mất 10 giây đầu** vì phải đọc lại mọi thứ lúc Vinhomes đang quá tải — đó là lúc sân bị lấy.
2. **Gửi lại cùng một sân** 13–20 lần là vô ích và dễ bị Vinhomes để ý.
3. **Không biết vì sao bị từ chối** — tool vứt lý do của Vinhomes.

Mã khung giờ và mã sân **giữ nguyên giữa các ngày**: job cho ngày 25/08, 28/08, 17/12, 19/12
đều dùng khung `8`, sân `1155` / place-utility `837`. Lệnh gửi đặt sân chỉ cần `utilityId`,
`timeConstraintId`, `placeId`, ngày và số vé (+ checksum tự tính) — không cần đọc gì lúc 08:30.

## Mục tiêu

1. **Gửi thẳng đúng giờ.** Đúng giờ mở, gửi lệnh đặt bằng các mã đã chụp sẵn, không đọc gì trước.
2. **Tự chuyển sân.** Bị từ chối → gửi ngay sân kế tiếp (thứ tự Vinhomes trả về), không chờ.
3. **Nhiều khung giờ ưu tiên.** Chọn 1–5 khung giờ, xếp ①②③; hết sân khung này sang khung sau.
4. **Phân biệt lý do từ chối.** Ghi nguyên văn lý do của Vinhomes; cuối lượt phân loại "hết sân
   thật" hay "bị từ chối vì lý do khác".

## Không làm

- Không đặt nhiều hơn một sân trong một job; không gửi song song.
- Không cho tự xếp thứ tự sân (thứ tự Vinhomes trả về — người dùng đã chọn).
- Không đổi cách xử lý phản hồi mơ hồ (timeout, 5xx, 401 khi gửi, edge block, không phải JSON,
  2xx không rõ thành công) → vẫn `manual_review`, dừng cả job.
- Không thêm trạng thái job mới (8 trạng thái giữ nguyên).
- Không sửa lỗi "session expired sau ~2 phút" trong thiết kế này (xem Ghi chú) — job mới xong
  trong vài giây nên ít bị ảnh hưởng.

## Phản mục tiêu

- Hai lượt đặt thành công trong một job, hoặc gửi tiếp sau một phản hồi mơ hồ.
- Lặp gửi cùng sân hàng phút như hôm nay.
- Gửi quá giới hạn cứng (20 lượt/job) trong mọi trường hợp.
- Tự bật chế độ sân tự động mà người dùng không bấm.
- Ghi toàn bộ body phản hồi, payload, checksum hay token vào log/DB.

## Ràng buộc

- POST đặt sân không bao giờ tự gửi lại sau phản hồi mơ hồ. POST mới chỉ được phép sau một lời
  từ chối 4xx rõ ràng.
- Nút Dừng và mỗi lượt POST dùng chung cổng DB (`_submission_gate`).
- Job đóng băng ảnh chụp lựa chọn lúc tạo.
- Chỉ trả DTO allowlist. Test mock toàn bộ upstream. Schema production qua Alembic.
- UI: chuỗi trạng thái trong `src/copy.ts`, chạm ≥44px, `:hover` trong `@media (hover: hover)`,
  không chỉ dùng màu.

## Cách tiếp cận đã cân nhắc

1. **Chụp danh sách ứng viên lúc hẹn giờ, đúng giờ gửi dồn liên tiếp, đọc lại chỉ để phân loại
   (đã chọn).** Nhanh nhất có thể mà vẫn tuần tự (không bao giờ hai POST cùng lúc).
2. **Giữ bước đọc trước mỗi lần gửi, chỉ thêm chuyển sân.** An toàn theo nghĩa cũ ("kiểm tra lại
   mã ngay trước khi gửi") nhưng vẫn mất ~10 giây lúc mở — chính là nguyên nhân mất sân. Bỏ.
3. **Gửi song song nhiều sân.** Có thể đặt trúng hai sân. Bỏ.

Đánh đổi của cách 1: bỏ quy tắc "kiểm tra lại mọi mã ngay trước khi gửi" trong `AGENTS.md`. Thay
bằng: mã được đọc mới từ Vinhomes lúc hẹn giờ; nếu mã sai, Vinhomes trả 4xx, không đặt nhầm.

## Thiết kế

### Lựa chọn người dùng lưu (`BookingConfig` / `booking_configs`)

- `time_constraint_ids: list[int]` — 1–5 khung giờ theo thứ tự ưu tiên, không trùng. Phần tử đầu
  ghi đồng thời vào `time_constraint_id` cho tương thích.
- `place_mode: "exact" | "auto"`, mặc định `"exact"`.
  - `exact`: `place_id` + `place_utility_id` bắt buộc; mỗi khung giờ chỉ thử đúng sân đó.
  - `auto`: không cần `place_id`; thử mọi sân của từng khung.
- `is_complete`: `utility_id`, ≥1 khung giờ, và (`auto` hoặc có `place_id` + `place_utility_id`).
  `classify_id` giữ như hiện tại (nullable; tiện ích tennis đang dùng không có classify).

### Chụp danh sách ứng viên lúc hẹn giờ (`POST /api/jobs`)

Server (không tin dữ liệu client) đọc Vinhomes khi tạo job:

- Với mỗi khung giờ theo thứ tự: `booking_times` (xác nhận khung có tồn tại), `classifies` nếu có
  `classify_id`, `places`.
- Ứng viên của khung = `auto`: mọi sân trong danh sách, theo thứ tự Vinhomes (**kể cả sân đang
  báo hết chỗ** — trước giờ mở trạng thái hết chỗ không đáng tin); `exact`: đúng `place_id` nếu
  có trong danh sách, không có thì báo lỗi cho khung đó.
- Kết quả: danh sách phẳng có thứ tự `candidates = [{time_constraint_id, slot_label, place_id,
  place_utility_id, place_name}, …]`, lưu đóng băng trong job (JSON). Tối đa 20 phần tử.
- `ticket_info` gọi một lần cho ứng viên đầu để kiểm tra min/max số vé (như preflight hôm nay).
- Đọc thất bại khi tạo job → không tạo job, trả lỗi rõ ràng (người dùng thử lại). Vì mã ổn định
  giữa các ngày, nếu chưa đọc được ngày đích thì server đọc bằng ngày gần nhất đang mở của cùng
  tiện ích và ghi chú điều đó vào log job.
- Hộp xác nhận `BOOK` liệt kê đúng danh sách ứng viên sẽ thử, theo thứ tự.

Job hẹn "chạy ngay" (`run_immediately`) dùng cùng cơ chế.

### Đúng giờ mở

Worker vẫn nhận job sớm `PREPARE_LEAD_SECONDS` (45 giây) để làm mới token, nhưng **bỏ bước đọc
sớm**: payload của từng ứng viên được dựng sẵn từ danh sách đã chụp (cùng hàm checksum). Đúng
`fire_at` (cộng `BOOKING_FIRE_OFFSET_MS`, mặc định 0, để bù lệch đồng hồ nếu sau này cần) gửi
ứng viên #1.

### Vòng gửi (một "lượt")

```
for cand in candidates (theo thứ tự, bỏ những cái đã bị từ chối "sân đã bị lấy"):
    cổng DB: running → submitting (có Dừng → cancelled, không gửi)
    POST một lần
    ├─ 2xx thành công      → succeeded, dừng job
    ├─ phản hồi mơ hồ      → manual_review, dừng job
    └─ 4xx từ chối rõ ràng → log lý do nguyên văn
                             cổng DB: submitting → running (có Dừng → cancelled)
                             gửi ngay ứng viên kế tiếp (không đọc gì xen giữa)
hết ứng viên → bước phân loại
```

### Phân loại cuối lượt

1. Client lấy lý do từ body 4xx nếu là JSON: `message` (≤200 ký tự, bỏ ký tự điều khiển) và
   `code`/`error` (≤40 ký tự), kèm mã HTTP → exception mới `BookingRejectedError(status_code,
   upstream_code, upstream_message)`, lớp con của `BookingError`. Không phải JSON → để trống.
2. Hết ứng viên, đọc lại `places` cho từng khung giờ đã thử (đọc chậm cũng không sao — đã gửi
   xong):
   - Ứng viên nào **biến mất hoặc báo hết chỗ** → đánh dấu "sân đã bị lấy", không gửi lại nữa.
   - Ứng viên nào **vẫn còn trống** → "chưa rõ".
   - Đọc lỗi (ví dụ HTTP 400 vì chưa mở) → mọi ứng viên của khung đó "chưa rõ".
3. Quyết định:
   - Không còn ứng viên "chưa rõ" → `failed`: "Đã thử hết sân của mọi khung giờ đã chọn".
   - Còn ứng viên "chưa rõ" **và đang trong cửa sổ ân hạn** (60 giây kể từ `fire_at`) → chờ 1 giây
     rồi chạy lượt mới chỉ với các ứng viên "chưa rõ". Cửa sổ này che trường hợp đồng hồ lệch
     hoặc Vinhomes mở trễ vài giây ("chưa tới giờ").
   - Còn ứng viên "chưa rõ" **sau cửa sổ ân hạn** → `failed`: "Vinhomes từ chối dù sân vẫn còn
     trống — lý do: «message»". Không gửi thêm.
4. Giới hạn cứng: tổng **20 lượt POST** mỗi job (`MAX_SUBMISSIONS`); đạt giới hạn → `failed`.

Log ví dụ:

```
Rejected 06:00 – 07:00 · S2.03 - Sân Tennis 01 (HTTP 400, "Sân đã được đặt") → trying S2.03 - Sân Tennis 02
Round finished: 3 courts taken, 0 still free. All chosen slots tried; job stopped.
```

### Cổng Dừng

`_submission_gate` thêm chiều `submitting → running` sau lời từ chối 4xx (khoá hàng; có Dừng thì
`cancelled`, log "Stopped after a rejected attempt; no further request sent"). Worker chết khi
`submitting` → `manual_review` như hôm nay.

### Thay đổi hành vi so với hôm nay

- Bỏ đọc sớm/đọc lại trước khi gửi; bỏ `retry_wait` sau lời từ chối 4xx (`AGENTS.md` vốn ghi
  "Retry only preflight/read failures" — code đang lệch, thiết kế này sửa lại).
- `countdown_seconds` / `retry_interval_seconds` chỉ còn dùng cho lỗi đọc/token trước lượt gửi
  đầu (ví dụ không làm mới được token).
- Chế độ `exact` một khung giờ: bị từ chối → phân loại như trên; không còn gửi lại mỗi 9 giây.

### Dữ liệu & migration

`booking_configs`: thêm `time_constraint_ids` (JSON text), `place_mode`.
`booking_jobs`: thêm `time_constraint_ids`, `place_mode`, `candidates` (JSON, đóng băng),
`candidate_outcomes` (JSON: trạng thái từng ứng viên), `submission_count`; `place_id` /
`place_utility_id` nullable. Một migration Alembic mới; bản ghi cũ điền
`time_constraint_ids = [time_constraint_id]`, `place_mode = "exact"`.

`result_json.selection` khi thành công ghi đúng ứng viên đã đặt được.

### API / DTO

`BookingConfig` thêm `time_constraint_ids`, `place_mode`. `JobSummary` thêm `time_constraint_ids`,
`place_mode`, `candidates` (chỉ các trường allowlist ở trên), `submission_count`; `place_id` /
`place_utility_id` nullable.

### Giao diện

- **Khung giờ**: chọn nhiều (tối đa 5), mỗi ô có số ①②③; danh sách "Thứ tự ưu tiên" có nút
  lên/xuống/bỏ (≥44px). Đổi khung ① xoá loại sân/sân như hôm nay.
- **Sân cụ thể**: thẻ đầu tiên **"Tự động — sân nào còn trống"**, dòng phụ "Gửi lần lượt theo thứ
  tự Vinhomes; bị từ chối thì chuyển ngay sân khác". Phải bấm mới chọn.
- **Xác nhận BOOK**: danh sách ứng viên đánh số theo đúng thứ tự sẽ gửi.
- **Hôm nay / Lịch sử**: khung ① kèm "+N khung dự phòng"; khi xong hiện sân + khung đã đặt được.
- Copy mới trong `src/copy.ts`.

### Test (mock upstream)

- Không có lệnh đọc nào giữa `fire_at` và POST đầu tiên.
- Sân 1 bị 4xx → POST sân 2 ngay (không đọc xen giữa) → thành công: đúng 2 POST, `selection` là sân 2.
- Hết ứng viên, đọc lại: tất cả hết chỗ → `failed`, không lượt mới.
- Hết ứng viên trong cửa sổ ân hạn, đọc lại báo còn trống/HTTP 400 → lượt mới chỉ với ứng viên
  "chưa rõ"; sau cửa sổ → `failed` có lý do nguyên văn.
- Phản hồi mơ hồ ở POST thứ 2 → `manual_review`, không POST thứ 3.
- Dừng giữa POST 1 và 2 → `cancelled`, không POST thứ 2.
- Giới hạn 20 POST.
- Client: 4xx JSON → `BookingRejectedError` có message đã cắt; không phải JSON → trống; 401 khi
  POST vẫn `UnknownSubmissionError`.
- Tạo job: dựng `candidates` đúng thứ tự khung → sân; `exact` thiếu sân → lỗi; đọc lỗi → không tạo job.
- Migration: bản ghi cũ đọc ra đúng giá trị mặc định.

### Tài liệu

Cập nhật `AGENTS.md` (Data And Selection Rules, Job Semantics) và `CLAUDE.md`: mã được chụp lúc
hẹn giờ thay cho kiểm tra lại ngay trước khi gửi; chế độ sân `auto` là ngoại lệ có chủ đích của
"không tự chọn"; một job có thể gửi nhiều POST tuần tự, chỉ sau lời từ chối 4xx rõ ràng, luôn qua
cổng Dừng, tối đa 20.

## Để builder quyết định

- Tách code: hàm dựng payload từ một ứng viên (dùng chung checksum) + vòng gửi trong job runner.
- Cách lưu `candidate_outcomes`.
- Chuỗi log và copy tiếng Việt cụ thể.

## Ghi chú ngoài phạm vi

- **Session expired sau ~2 phút** ở cả hai buổi sáng: token hết hạn giữa chừng và làm mới thất
  bại. Nên điều tra riêng (job mới chủ yếu xong trong vài giây nên ít bị chặn hơn).
- `.env.production.example` đang chứa giá trị thật của `DEVICE_INF`/`DEVICE_ID` (đã có trong lịch
  sử git từ trước). Nên thay bằng giá trị mẫu.
