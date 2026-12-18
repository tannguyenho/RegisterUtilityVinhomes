# Tự chuyển sân & nhiều khung giờ ưu tiên — thiết kế

Ngày: 18/12/2026 · Trạng thái: chờ duyệt

## Vì sao

Sáng 18/12, lượt đặt sân tennis lúc 08:30 bị Vinhomes từ chối (HTTP 4xx) ngay lần gửi đầu
(`08:30:09` gửi → `08:30:11` bị từ chối). Tool hiện coi lỗi đó là "thử lại được" và hẹn gửi
lại **đúng sân cũ** sau `countdown_seconds` (mặc định 60 giây). Trong cuộc đua giành sân lúc
mở cổng, sân đã có người lấy thì gửi lại sau một phút là vô nghĩa — trong khi các sân khác cùng
khung giờ (ví dụ "S2.03 - Sân Tennis 02", "S2.17 - Sân Tennis 04") có thể vẫn còn trống.

Thêm nữa, tool đang vứt lý do từ chối của Vinhomes, chỉ ghi "Vinhomes Resident rejected the
booking request", nên người dùng không biết bị từ chối vì sân đã có người đặt hay vì căn hộ đã
hết lượt đặt.

Thành công nghĩa là: một job đặt được **một** sân sớm nhất có thể trong danh sách khung giờ và
sân người dùng chấp nhận, và khi thất bại thì log nói rõ vì sao.

## Mục tiêu

1. **Tự chuyển sân.** Ở chế độ "Tự động", khi Vinhomes từ chối rõ ràng vì sân đã bị lấy, tool
   gửi ngay cho sân kế tiếp còn trống của cùng khung giờ, không chờ.
2. **Nhiều khung giờ có thứ tự ưu tiên.** Người dùng chọn một hoặc nhiều khung giờ, xếp thứ tự
   ①②③. Hết sân ở khung này thì sang khung kế tiếp.
3. **Phân biệt lý do từ chối.** Giữ lại lý do Vinhomes trả về và phân loại: *sân đã bị lấy* (đi
   tiếp) hay *lý do không liên quan tới sân* (dừng hẳn, hiện nguyên văn lý do).

## Không làm

- Không đặt nhiều hơn một sân trong một job.
- Không cho người dùng tự xếp thứ tự sân — thứ tự là thứ tự Vinhomes trả về (người dùng đã chọn).
- Không đổi cách xử lý phản hồi mơ hồ: timeout, 5xx, 401 khi gửi, chặn ở lớp bảo mật (edge),
  phản hồi không phải JSON, phong bì 2xx không rõ thành công → vẫn là `manual_review` và dừng
  toàn bộ job.
- Không thêm trạng thái job mới (8 trạng thái hiện có giữ nguyên, kể cả icon/copy).
- Không làm "chuẩn bị trước giờ mở cổng" (xem Ghi chú ngoài phạm vi).

## Phản mục tiêu (làm vậy là hỏng, dù chạy được)

- Hai lượt đặt thành công cho cùng một job, hoặc gửi tiếp sau một phản hồi mơ hồ.
- Rải lượt gửi qua mọi sân khi lý do từ chối là do tài khoản (hết lượt, bị khoá…) — tốn lượt và
  có thể bị Vinhomes để ý.
- Lặp vòng mới sau khi đã thử hết mọi sân/khung giờ.
- Tự bật chế độ tự động mà người dùng không bấm chọn.
- Ghi toàn bộ body phản hồi của Vinhomes vào log/DB.

## Ràng buộc (từ AGENTS.md / CLAUDE.md)

- Lượt POST đặt sân không bao giờ được tự gửi lại **cho cùng lựa chọn** sau một phản hồi mơ hồ.
  Một lượt POST *mới* cho sân *khác* chỉ được phép sau một lời từ chối 4xx rõ ràng.
- Nút Dừng và lượt gửi cuối dùng chung một cổng DB (`_submission_gate`); điều này phải đúng cho
  **từng** lượt POST trong job.
- Job đóng băng ảnh chụp lựa chọn lúc tạo; sửa cấu hình sau đó không ảnh hưởng job đang chạy.
- Kiểm tra lại mọi ID ngay trước khi gửi (slot, classify, place, place-utility nhất quán).
- Chỉ trả DTO trong allowlist; không lộ JSON gốc, token, header.
- Test không gọi endpoint thật; mock `VinhomesClient` / `requests`.
- Schema production chỉ đi qua Alembic (`migrations/`).
- UI: mọi chuỗi trạng thái trong `src/copy.ts`; mục tiêu chạm ≥44px; `:hover` trong
  `@media (hover: hover)`; không phân biệt trạng thái chỉ bằng màu.

## Cách tiếp cận đã cân nhắc

1. **Đi tiếp ngay trong cùng một lượt chạy (đã chọn).** Sau lời từ chối 4xx, đọc lại danh sách
   sân của khung giờ đó (1 lệnh GET) để xác nhận sân vừa gửi đã hết chỗ, rồi gửi ngay sân kế
   tiếp. Nhanh nhất, và lệnh đọc lại vừa là bằng chứng để phân loại lý do từ chối.
2. **Xếp mỗi sân thành một lượt thử riêng trong hàng đợi.** Dùng lại vòng `retry_wait` hiện có,
   mỗi lượt chạy lại toàn bộ 4 lệnh đọc. Đơn giản hơn về trạng thái nhưng chậm thêm vài giây mỗi
   sân và phải đặt `retry_interval` về 0 — bỏ.
3. **Gửi song song cho nhiều sân cùng lúc.** Nhanh nhất về lý thuyết nhưng có thể đặt được hai
   sân — vi phạm phản mục tiêu số 1. Bỏ.

Thứ tự sân: thử theo thứ tự Vinhomes trả về (người dùng chọn).
Phân loại lý do: dựa vào dữ liệu (sân có còn trống sau khi bị từ chối không), không đoán theo từ
khoá tiếng Việt trong thông báo — vì chưa có mẫu thông báo thật nào được ghi nhận.

## Thiết kế

### Lựa chọn người dùng lưu

`BookingConfig` (và bản ghi `booking_configs`) có thêm:

- `time_constraint_ids: list[int]` — các khung giờ theo thứ tự ưu tiên, 1 đến 5 phần tử, không
  trùng. Phần tử đầu luôn được ghi đồng thời vào `time_constraint_id` để code/DTO cũ vẫn đọc được.
- `place_mode: "exact" | "auto"` — mặc định `"exact"`.
  - `exact`: như hôm nay — `place_id` + `place_utility_id` bắt buộc; ở mỗi khung giờ chỉ thử
    đúng sân đó (cùng `place_id`).
  - `auto`: `place_id` / `place_utility_id` để trống; sân được chọn lúc chạy.

`BookingConfig.is_complete` (định nghĩa duy nhất của "lựa chọn đặt được") thành:
`utility_id`, ít nhất một khung giờ, `classify_id`, và (`place_mode == "auto"` hoặc có đủ
`place_id` + `place_utility_id`).

`classify_id` là loại sân chọn theo khung giờ ①. Lúc chạy, ở mỗi khung giờ phải thấy đúng
`classify_id` đó trong danh sách classify của khung giờ; không thấy thì bỏ qua khung giờ đó (có
log), không thay bằng loại khác.

### Job

`booking_jobs` có thêm `time_constraint_ids` (JSON text, đóng băng lúc tạo), `place_mode`, và bộ
đếm `submission_count` (số lượt POST đã gửi). `place_id` / `place_utility_id` thành nullable.
Một migration Alembic mới thêm các cột này cho cả `booking_configs` và `booking_jobs`; bản ghi
cũ được điền `time_constraint_ids = [time_constraint_id]`, `place_mode = "exact"`.

Giới hạn cứng: **tối đa 15 lượt POST mỗi job** (`MAX_SUBMISSIONS`). Đạt giới hạn → `failed`.

### Một lượt chạy (attempt)

```
for slot in time_constraint_ids (theo thứ tự):
    đọc booking_times → slot còn không? không → log "bỏ qua khung", continue
    đọc classifies(slot) → có classify_id không? không → log, continue
    đọc places(slot) → danh sách ứng viên:
        auto : mọi place không is_full, theo thứ tự Vinhomes
        exact: đúng place_id nếu còn và không is_full
    for place in ứng viên:
        ticket-info (theo place_utility_id của place) → kiểm tra available/min/max
        cổng DB (running → submitting; có Dừng thì huỷ, không gửi)
        POST đặt sân (một lần, không retry)
        ├─ 2xx thành công           → succeeded, dừng job
        ├─ phản hồi mơ hồ           → manual_review, dừng job
        └─ 4xx từ chối rõ ràng      → phân loại (bên dưới)
              ├─ "sân đã bị lấy"    → cổng DB (submitting → running), place kế tiếp
              └─ "lý do khác"       → failed, dừng job, hiện nguyên văn lý do
```

Hết vòng:

- Nếu **đã có ít nhất một POST bị từ chối vì sân đã bị lấy** và không còn ứng viên nào → `failed`
  với thông báo "Đã thử hết sân của mọi khung giờ đã chọn". Không có vòng mới.
- Nếu **chưa gửi POST nào** (slot chưa mở, mọi sân đang `is_full`, classify chưa có…) → coi là lỗi
  đọc như hôm nay: `retry_wait`, thử lại sau `countdown_seconds`, trong giới hạn 30 lượt / 2 giờ.
  Lý do: trước giờ mở cổng Vinhomes có thể báo hết chỗ hoặc chưa trả khung giờ.

Lỗi đọc (timeout, 5xx, JSON sai…) giữa chừng, **sau khi đã có POST bị từ chối** trong lượt này:
dừng lượt, chuyển `retry_wait` như lỗi đọc thường. Lượt sau bắt đầu lại từ khung ①, nhưng sân nào
đã bị từ chối vì "đã bị lấy" thì không gửi lại (danh sách `(slot, place)` đã bị từ chối được lưu
trong job). `submission_count` tính dồn qua mọi lượt.

### Phân loại lời từ chối

1. Khi POST trả 4xx (trừ 401, vốn đã là `manual_review`), client đọc body nếu là JSON và chỉ lấy:
   `message` (chuỗi, cắt còn ≤200 ký tự, bỏ ký tự điều khiển) và `code`/`error` (chuỗi ngắn ≤40
   ký tự). Cùng với mã HTTP, gói vào một exception mới `BookingRejectedError(status_code,
   upstream_code, upstream_message)` — lớp con của `BookingError`. Body không phải JSON → hai
   trường để trống.
2. Job runner đọc lại `places(slot)` (1 GET):
   - sân vừa gửi **biến mất hoặc `is_full`** → **sân đã bị lấy** → đi tiếp.
   - sân vừa gửi **vẫn còn trống** → **lý do không phải sân** → `failed`, dừng toàn bộ job.
   - lệnh đọc lại lỗi → không phân loại được → dừng lượt, `retry_wait` (sân đó được đánh dấu đã
     từ chối để không gửi lại).
3. Log mỗi lời từ chối, có tên sân, khung giờ, mã HTTP và lý do nguyên văn, ví dụ:
   `Rejected 18:00 – 19:00 · S2.03 - Sân Tennis 01 (HTTP 400, "Sân đã được đặt"): court taken, trying S2.03 - Sân Tennis 02`
   `Rejected 18:00 – 19:00 · S2.03 - Sân Tennis 01 (HTTP 400, "Căn hộ đã hết lượt đặt"): court still free, so the reason is not the court; job stopped`

Chuỗi `message` của Vinhomes là dữ liệu người dùng được phép thấy; không ghi phần còn lại của
body, header, checksum hay token.

### Cổng Dừng giữa các lượt POST

`_submission_gate` hiện chỉ cho `running → submitting`. Thêm thao tác ngược `submitting →
running` sau một lời từ chối 4xx, trong cùng một transaction có khoá hàng:

- nếu đã có yêu cầu Dừng → `cancelled` ("Stopped after a rejected attempt; no further request
  sent"), không gửi thêm.
- nếu không → `running`, gia hạn lease.

Worker chết khi đang `submitting` → vẫn `manual_review` như hôm nay (không biết POST cuối ra sao).

### Thay đổi hành vi so với hôm nay

- Lời từ chối 4xx **không còn** dẫn tới `retry_wait` với cùng sân. (`AGENTS.md` vốn ghi "Retry
  only preflight/read failures" — code hiện đang lệch khỏi quy tắc này; thiết kế này sửa lại.)
- Chế độ `exact` với một khung giờ: bị từ chối vì sân đã bị lấy → `failed` ngay ("Sân đã có người
  đặt"), không chờ 60 giây rồi gửi lại.

### Giao diện

- **Bước Khung giờ**: chọn nhiều ô (tối đa 5). Mỗi ô đã chọn hiện số thứ tự ①②③… (số, không chỉ
  màu). Danh sách "Thứ tự ưu tiên" bên dưới có nút lên/xuống (≥44px) và nút bỏ. Bấm lại ô để bỏ.
  Đổi khung ① xoá loại sân và sân đã chọn (như đổi khung giờ hôm nay).
- **Bước Loại sân**: lấy theo khung ①, như hôm nay.
- **Bước Sân cụ thể**: thêm một thẻ đầu danh sách **"Tự động — sân nào còn trống"** với dòng phụ
  "Thử lần lượt theo thứ tự Vinhomes, bị lấy thì chuyển sân khác". Phải bấm mới chọn; danh sách
  một sân vẫn cần bấm. Chọn nhiều khung giờ vẫn cho chọn sân cụ thể (chế độ `exact`).
- **Màn tóm tắt / hộp xác nhận BOOK**: liệt kê khung giờ theo thứ tự và chế độ sân.
- **Hôm nay / Lịch sử**: job hiển thị khung giờ ① kèm "+2 khung dự phòng"; sau khi xong, hiện sân
  và khung giờ thực tế đã đặt được (lấy từ `result_json.selection`).
- Copy mới vào `src/copy.ts`. Không thêm trạng thái mới.

### API / DTO

- `BookingConfig` DTO thêm `time_constraint_ids`, `place_mode`.
- `JobSummary` thêm `time_constraint_ids`, `place_mode`, `submission_count`; `place_id` /
  `place_utility_id` thành nullable.
- Lỗi mới cho cấu hình không hợp lệ dùng mã có sẵn `selection_incomplete` (hoặc mã mới trong
  `backend/errors.py` nếu builder thấy cần).

### Test (mock toàn bộ upstream)

- auto: sân 1 bị 4xx và biến khỏi `places` → POST sân 2 → thành công; đúng 2 POST.
- auto: sân 1 bị 4xx nhưng vẫn còn trống → `failed`, chỉ 1 POST, log có lý do nguyên văn.
- hết sân khung ① → chuyển khung ②; khung ② thiếu `classify_id` → bỏ qua có log.
- thử hết → `failed`, không `retry_wait`.
- chưa POST nào và mọi sân `is_full` → `retry_wait`.
- phản hồi mơ hồ ở POST thứ 2 → `manual_review`, không POST thứ 3.
- Dừng được yêu cầu giữa POST 1 và POST 2 → `cancelled`, không POST thứ 2.
- giới hạn 15 POST.
- client: body 4xx JSON → `BookingRejectedError` có message đã cắt; body không phải JSON → trống;
  401 khi POST vẫn là `UnknownSubmissionError`.
- migration: bản ghi cũ đọc ra `time_constraint_ids == [time_constraint_id]`, `place_mode == "exact"`.

### Tài liệu

Cập nhật `AGENTS.md` (mục Data And Selection Rules, Job Semantics) và `CLAUDE.md` (Design
invariants): "Nothing is ever auto-selected" thêm ngoại lệ — chế độ sân `auto` do người dùng
chủ động chọn; một job có thể gửi nhiều POST, nhưng chỉ sau lời từ chối 4xx rõ ràng đã được xác
nhận là sân bị lấy, và luôn qua cổng Dừng.

## Để builder quyết định

- Lưu danh sách `(slot, place)` đã bị từ chối ở cột JSON riêng hay suy ra từ log.
- Cache `ticket-info` theo `(slot, place_utility_id)` trong một lượt hay gọi lại mỗi sân.
- Cách tách `VinhomesClient.book()` thành các bước đọc + một hàm `submit()` để job runner điều
  phối vòng lặp (client vẫn không tự retry POST).
- Tên chính xác của chuỗi log và copy tiếng Việt, theo giọng văn sẵn có.

## Ghi chú ngoài phạm vi

Trong log sáng 18/12, lượt POST bắt đầu lúc 08:30:09. Nếu job được hẹn đúng 08:30:00 thì khoảng 9
giây đã tốn cho 4 lệnh đọc trước khi gửi. Đọc trước (pre-warm) danh sách sân vài giây trước giờ mở
cổng có thể nhanh hơn đáng kể — nên là một thay đổi riêng sau khi đo thời gian thật.
