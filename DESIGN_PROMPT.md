# Prompt cho Claude Design — Thiết kế lại toàn bộ giao diện "Trung tâm điều khiển tiện ích"

> Cách dùng: copy toàn bộ nội dung từ mục **"PROMPT BẮT ĐẦU TỪ ĐÂY"** trở xuống và gửi cho Claude Design.

---

# PROMPT BẮT ĐẦU TỪ ĐÂY

## 0. Vai trò của bạn

Bạn là **Senior Product Designer + Design System Lead**, chuyên về sản phẩm consumer tiếng Việt, mobile-first, và các giao diện có "hành động không thể hoàn tác" (irreversible action). Tôi cần bạn **thiết kế lại hoàn toàn từ đầu** giao diện của một web app đang chạy thật.

Đây **không phải** yêu cầu chỉnh sửa CSS. Tôi muốn bạn:

1. Đặt lại vấn đề (reframe) về mặt trải nghiệm, không bị trói bởi cấu trúc màn hình hiện tại.
2. **Chủ động đề xuất** hướng đi — đừng chỉ làm theo mô tả. Nếu bạn thấy luồng hiện tại sai, hãy nói rõ sai ở đâu và đề xuất luồng mới.
3. Thiết kế **đầy đủ 100% chức năng đã có** (liệt kê chi tiết ở mục 4). Không được bỏ sót màn hình, trạng thái, hay hộp thoại nào.
4. Giao ra một **design system hoàn chỉnh** + **spec chi tiết từng màn hình** đủ để một dev React implement lại mà không cần hỏi thêm.

---

## 1. Sản phẩm này là gì

**Tên hiện tại:** "Trung tâm điều khiển tiện ích" (Utility Control Desk)

Đây là công cụ **không chính thức** giúp cư dân Vinhomes **đặt chỗ tiện ích nội khu** (sân cầu lông, tennis, bể bơi, phòng gym, BBQ...). Vấn đề thực tế mà nó giải quyết:

> Các sân "hot" mở slot đặt vào một khung giờ cố định mỗi ngày (ví dụ 0h00) và **hết chỗ trong vài giây**. Cư dân phải thức canh app điện thoại, thao tác tay, và thường thua.

Công cụ này cho phép cư dân:

- Đăng nhập bằng tài khoản Vinhomes của chính họ.
- Chọn trước **chính xác** sân/khung giờ muốn đặt cho một ngày cụ thể.
- **Hẹn giờ** để hệ thống tự động gửi yêu cầu đặt chỗ đúng thời điểm mở slot (kể cả lúc 0h đêm, khi người dùng đang ngủ).
- Theo dõi tiến trình, và biết chắc chắn kết quả cuối cùng.

**Bối cảnh quan trọng nhất về mặt thiết kế:**

- API phía sau là **API production thật của Vinhomes**. Không có môi trường thử nghiệm.
- Khi hệ thống bấm nút đặt cuối cùng, **đó là một lượt đặt chỗ thật, không thể hoàn tác từ công cụ này.** Người dùng phải vào app Vinhomes chính chủ để hủy.
- Vì vậy toàn bộ trải nghiệm phải cân bằng giữa hai thứ đối nghịch: **dễ dùng đến mức ai cũng làm được** và **an toàn đến mức không ai đặt nhầm**.

---

## 2. Người dùng mục tiêu

**Chân dung chính — "Cô Hằng, 45 tuổi"**

- Cư dân chung cư, không rành công nghệ. Dùng điện thoại là chính (iPhone/Android tầm trung).
- Muốn: "đặt cho tôi sân cầu lông số 3, tối thứ Bảy, 19h".
- **Không hiểu và không quan tâm**: "utility_id", "time_constraint_id", "classify_id", "place_utility_id", "idempotency key", "tác vụ #12", "lease", "preflight".
- Sợ nhất: bấm nhầm rồi mất tiền / bị phạt / đặt trùng.
- Ngưỡng kiên nhẫn thấp: nếu màn hình hiện ra một bức tường thuật ngữ, cô sẽ đóng tab.

**Chân dung phụ — "Anh Dũng, 30 tuổi"**

- Rành công nghệ, muốn kiểm soát chi tiết, muốn xem log để hiểu chuyện gì đã xảy ra.
- Chấp nhận (và thích) thông tin kỹ thuật — **nhưng phải nằm ở lớp sâu hơn, không đập vào mặt Cô Hằng.**

→ **Nguyên tắc thiết kế cốt lõi: "Progressive disclosure".** Mặc định phải đơn giản như một app đặt lịch bình thường. Chi tiết kỹ thuật (ID, số lần thử, timestamp, payload) nằm sau nút "Xem chi tiết" / accordion / trang riêng.

**Bối cảnh sử dụng thực tế cần thiết kế cho:**

- Dùng trên điện thoại, một tay, buổi tối, đôi khi trên giường trước khi ngủ.
- Dùng vội lúc sắp đến giờ mở slot (áp lực thời gian cao).
- Mở lại vào sáng hôm sau chỉ để hỏi đúng một câu: **"Tôi đặt được chưa?"** — câu trả lời này phải hiện ra trong **1 giây, không cần cuộn, không cần bấm.**

---

## 3. Giao diện hiện tại — và tại sao tôi muốn đập đi làm lại

Hiện tại là một dashboard kiểu "control desk / operator console": sidebar tối màu, bảng màu xanh rêu (evergreen) + kem (limestone) + đồng (bronze), typography Be Vietnam Pro, nhiều số thứ tự "01 / 02 / 03", nhiều chữ in hoa nhỏ.

**Vấn đề tôi nhìn thấy (bạn hãy tự đánh giá và bổ sung):**

1. **Ngôn ngữ dành cho kỹ sư, không dành cho cư dân.** Menu ghi "Kho dữ liệu", "Nhật ký", "Tác vụ". Card ghi "Mã tiện ích sân #4821". Cô Hằng không hiểu gì.
2. **ID rò rỉ khắp nơi.** Mỗi lựa chọn đều gắn badge `#12345`. Đây là thông tin debug bị đẩy lên làm nội dung chính.
3. **Trang đặt chỗ là một form dài 6 section** đổ dồn cùng lúc, dù thực tế là một quy trình **tuần tự bắt buộc** (chọn cái này mới mở được cái kia). Cấu trúc không phản ánh luồng tư duy.
4. **Không có onboarding.** Lần đầu vào, người dùng bị ném thẳng vào dashboard trống rỗng, không biết bắt đầu từ đâu.
5. **Kết quả quan trọng nhất bị chôn.** "Đặt được hay chưa" là câu hỏi số 1, nhưng phải đọc badge trạng thái + tự suy luận.
6. **Yếu tố thời gian — thứ quyết định thành bại của sản phẩm này — gần như vô hình.** Không có đếm ngược, không có cảm giác "hệ thống đang canh giúp bạn".
7. **Desktop-first.** Layout sidebar + workspace 2 cột được bóp lại cho mobile, thay vì thiết kế cho mobile trước.
8. **Thẩm mỹ an toàn nhưng nhạt.** Trông như một admin panel nội bộ, không tạo được cảm giác tin cậy lẫn thích thú.

**Bạn được toàn quyền:** đổi bảng màu, đổi typography, đổi cấu trúc điều hướng, gộp/tách màn hình, đổi toàn bộ thuật ngữ tiếng Việt, đổi tên sản phẩm. Không có gì là bất khả xâm phạm **trừ** các ràng buộc nghiệp vụ ở mục 5.

---

## 4. Phạm vi bắt buộc — MỌI chức năng dưới đây phải được thiết kế

Đây là toàn bộ chức năng đã code xong và đang chạy. **Không được bỏ sót.** Bạn có thể sắp xếp lại chúng vào cấu trúc màn hình khác, gộp lại, tách ra — nhưng mọi khả năng dưới đây phải tồn tại trong thiết kế mới.

### 4.1. Đăng nhập (`/login`)

- Form: tài khoản Vinhomes (số điện thoại hoặc email) + mật khẩu.
- Nút hiện/ẩn mật khẩu.
- Trạng thái đang gửi ("Đang kết nối...").
- Lỗi sai mật khẩu / lỗi từ server (hiện thông báo inline).
- Trạng thái "máy chủ không khả dụng" (khác với lỗi sai mật khẩu).
- Trạng thái đang kiểm tra phiên đăng nhập (full-page loader).
- Thông điệp trấn an bảo mật: *mật khẩu không được lưu, phiên được bảo vệ phía máy chủ, trình duyệt chỉ nhận cookie HttpOnly, token được mã hóa.*
- Tuyên bố miễn trừ: **"Công cụ không chính thức, không trực thuộc Vinhomes."**
- Ghi chú trách nhiệm: người dùng tự chịu trách nhiệm với lịch đặt được kích hoạt.
- Sau khi đăng nhập, quay lại đúng trang người dùng định vào trước đó.
- **Đề xuất giúp tôi:** màn hình này nên "bán" giá trị sản phẩm như thế nào cho người lần đầu?

### 4.2. Khung ứng dụng (App Shell)

- Điều hướng chính giữa 4 khu vực (hiện tại: Tổng quan / Lịch đặt / Kho dữ liệu / Nhật ký). **Hãy đề xuất lại cách chia và cách đặt tên.**
- Hiển thị tài khoản đang đăng nhập + nút đăng xuất.
- Nhãn "Không chính thức · API thật" luôn hiện diện.
- **Thanh trạng thái toàn cục**: khi có một tác vụ đang chạy, nó phải hiển thị **ở mọi trang** kèm nút dừng khẩn cấp.
- Điều hướng riêng cho mobile (hiện là bottom nav).
- Footer: thương hiệu + miễn trừ trách nhiệm.
- Skip link cho screen reader.

### 4.3. Tổng quan / Dashboard (`/dashboard`)

- **Khối trạng thái vận hành trực tiếp** — hai chế độ rất khác nhau:
  - **Đang có tác vụ:** mã tác vụ, trạng thái, thông điệp hiện tại, số lần đã thử, thời điểm thử tiếp theo, nút dừng.
  - **Không có tác vụ:** trạng thái "an toàn, không có gì đang chạy" + CTA tạo lịch đặt mới.
- Chỉ số: **số lần đặt thành công**, **số tác vụ cần xác minh thủ công**.
- Truy cập nhanh sang các khu vực khác.
- Hoạt động gần nhất (tác vụ mới nhất + thời gian + thông điệp).
- Trạng thái rỗng khi chưa từng có tác vụ nào.
- Skeleton khi đang tải.
- **Đề xuất giúp tôi:** trang này nên trả lời câu "Tôi đặt được chưa?" ra sao trong 1 giây? Nếu đang chờ đến 0h00, có nên hiện đồng hồ đếm ngược lớn không?

### 4.4. Thiết lập lịch đặt (`/booking`) — màn hình quan trọng nhất

Đây là quy trình **tuần tự, phụ thuộc lẫn nhau**. Mỗi bước chỉ mở khi bước trước đã chọn xong, vì dữ liệu bước sau được tải từ server dựa trên lựa chọn bước trước.

| # | Bước | Nội dung | Ghi chú thiết kế |
|---|------|----------|------------------|
| 1 | **Ngày & giờ kích hoạt** | Ngày muốn dùng tiện ích; giờ hệ thống bắt đầu chạy; múi giờ (hiện chỉ có Việt Nam UTC+7) | "Giờ kích hoạt" là khái niệm khó nhất với người dùng thường — cần giải thích trực quan |
| 2 | **Tiện ích** | Danh sách tiện ích tải từ tài khoản thật (có tên, nhóm, địa điểm, ảnh, mô tả) | Hiện là lưới card |
| 3 | **Khung giờ** | Các slot giờ khả dụng cho ngày + tiện ích đã chọn. Mỗi slot có nhãn giờ và cờ **đã đầy** | Slot đầy phải bị vô hiệu hóa rõ ràng |
| 4 | **Phân loại** | Loại sân/dịch vụ con (ví dụ: sân đơn / sân đôi). Có cờ **đã đầy** | Có thể chỉ có 1 lựa chọn — nhưng **vẫn phải bắt người dùng chọn** (xem mục 5) |
| 5 | **Sân / địa điểm cụ thể** | Sân cụ thể, kèm trạng thái và cờ **đã đầy** | Chọn sân sẽ kéo theo một mã liên kết ẩn cần lưu cùng |
| 6 | **Vé & thử lại** | Số vé cư dân (1–20, có nút +/−); khoảng thời gian giữa các lần thử lại (1–3600 giây) | "Khoảng thử lại" cần diễn đạt lại cho người thường |

**Bảng xem lại (review panel)** — luôn hiển thị, tóm tắt: ngày dùng, giờ chạy, tiện ích, khung giờ, phân loại, sân, số vé. Kèm kết quả kiểm tra vé từ API (còn chỗ / không khả dụng / thông điệp trả về).

**Ba hành động:**

1. **Lưu cấu hình** (chỉ bật khi có thay đổi chưa lưu).
2. **Kích hoạt lịch đặt** — hẹn giờ, chạy vào thời điểm đã chọn.
3. **Thực hiện ngay lập tức** — chạy luôn, bỏ qua giờ hẹn. Đây là hành động nguy hiểm nhất trên toàn bộ sản phẩm.

**Hộp thoại xác nhận** (nội dung khác nhau cho 2 chế độ trên):

- Nhắc lại chính xác lựa chọn sẽ được dùng.
- Cảnh báo: **"Yêu cầu đặt tiện ích không thể hoàn tác từ công cụ này."**
- Cảnh báo: nếu phản hồi không rõ ràng, hệ thống sẽ **dừng lại chờ xác minh, không tự gửi lại.**
- Bắt buộc **gõ tay chữ `BOOK`** mới cho phép xác nhận.

**Các trạng thái phải thiết kế:**

- Đang tải cấu hình lần đầu (skeleton).
- Đang tải dữ liệu của từng bước (loading riêng cho bước 3/4/5).
- Bước chưa mở khóa ("Chọn ngày và tiện ích để tải khung giờ").
- Server trả về danh sách rỗng ("Không có khung giờ nào cho ngày này").
- Lỗi khi tải / khi lưu.
- Lưu thành công.
- **Toàn bộ form bị khóa** khi đang có tác vụ chạy, kèm giải thích lý do và lối thoát.
- Có thể vào trang này kèm sẵn một tiện ích được chọn trước (từ trang khám phá).

**Đề xuất giúp tôi:** wizard từng bước một màn hình? Accordion? Bottom sheet trên mobile? Có nên có "đặt lại như lần trước" / preset để cư dân đặt sân cố định hàng tuần chỉ mất 2 chạm?

### 4.5. Khám phá tiện ích (`/catalog`)

Nơi xem dữ liệu thật **mà không gửi yêu cầu đặt** — dùng để dò xem còn chỗ không.

**Chế độ A — Danh sách tiện ích:**

- Thống kê: số nhóm danh mục, số tiện ích, số tiện ích có khung giờ.
- Thanh lọc theo danh mục (kèm số lượng mỗi nhóm).
- Ô tìm kiếm (theo tên, tên tiếng Anh, nhóm, địa điểm — có hỗ trợ tiếng Việt).
- Lưới card tiện ích: ảnh (hoặc chữ cái thay thế), nhóm, tên, địa điểm/mô tả, cờ "có khung giờ".
- Nút "Đồng bộ lại từ API" kèm trạng thái đang đồng bộ.
- Trạng thái rỗng khi lọc không ra kết quả.

**Chế độ B — Kiểm tra khả dụng của một tiện ích:**

- Panel thông tin tiện ích đang xem: ảnh, tên, nhóm, có phân loại hay không, có khung giờ hay không, mô tả.
- Chọn ngày cần kiểm tra.
- Ba tầng dữ liệu xổ dần: **khung giờ → phân loại → sân**, mỗi tầng hiện số lượng mục và đánh dấu mục đã đầy.
- Nút "Dùng tiện ích này cho lịch đặt" → nhảy sang trang thiết lập với tiện ích đã chọn sẵn.
- Nút quay lại danh sách.

**Đề xuất giúp tôi:** cách trực quan hóa "còn chỗ / hết chỗ" tốt hơn danh sách văn bản? Dạng lưới lịch (sân × giờ) có phù hợp hơn không?

### 4.6. Nhật ký & lịch sử (`/logs`)

- **Băng cảnh báo ưu tiên cao:** khi có tác vụ ở trạng thái **cần xác minh thủ công**, hiển thị nổi bật kèm nút xử lý ngay.
- Dòng log theo thời gian thực: thời gian, cấp độ (thông tin / thành công / cảnh báo / lỗi), tác vụ liên quan, nội dung sự kiện.
- Bộ lọc: theo cấp độ, theo tác vụ, tìm kiếm trong nội dung.
- Nút bật/tắt **cập nhật trực tiếp** (đang tự làm mới mỗi 3 giây) + nút làm mới thủ công.
- **Lịch sử tác vụ:** danh sách mọi tác vụ kèm trạng thái, tiện ích/khung giờ/sân, số lần thử, thời điểm tạo; tác vụ cần xác minh có nút xử lý riêng.
- **Hộp thoại xác minh thủ công** — luồng an toàn quan trọng:
  - Hướng dẫn: mở app Vinhomes chính chủ, kiểm tra lịch sử đặt chỗ đúng ngày/tiện ích/sân **trước khi** kết luận.
  - Hai lựa chọn loại trừ nhau: **"Lịch đặt đã tồn tại"** (đánh dấu thành công) hoặc **"Không có lịch đặt"** (đóng với trạng thái thất bại).
  - Bắt buộc **gõ tay chữ `RESOLVE`**.
- Trạng thái rỗng, trạng thái lỗi, skeleton.

**Đề xuất giúp tôi:** Cô Hằng không cần "log". Có nên tách thành **"Lịch sử đặt chỗ"** (thân thiện, dành cho mọi người) và **"Nhật ký kỹ thuật"** (ẩn sâu, dành cho Anh Dũng)?

### 4.7. Các trạng thái toàn cục

- Trang 404.
- Phiên đăng nhập hết hạn giữa chừng → đá về đăng nhập (hiện chưa có thông báo tử tế, **hãy thiết kế**).
- Máy chủ không phản hồi.
- Loading toàn trang.
- Skeleton từng khối.
- Trạng thái rỗng cho mọi danh sách.
- Trạng thái lỗi kèm nút thử lại.

### 4.8. Tám trạng thái tác vụ — cần hệ thống hình ảnh riêng biệt

| Mã | Nhãn hiện tại | Ý nghĩa thực tế |
|---|---|---|
| `scheduled` | Đã lên lịch | Đang chờ đến giờ hẹn |
| `retry_wait` | Chờ thử lại | Kiểm tra chưa đạt, sẽ thử lại |
| `running` | Đang kiểm tra | Đang xác thực lại dữ liệu trước khi gửi |
| `submitting` | Đang gửi | **Đang gửi yêu cầu thật — không thể dừng** |
| `succeeded` | Thành công | Đặt được rồi |
| `cancelled` | Đã dừng | Người dùng chủ động dừng |
| `failed` | Thất bại | Không đặt được |
| `manual_review` | Cần xác minh | **Không rõ kết quả — cần người kiểm tra thủ công** |

Hai trạng thái `submitting` và `manual_review` là quan trọng nhất về mặt cảm xúc và cần xử lý thị giác đặc biệt.

---

## 5. Ràng buộc nghiệp vụ — KHÔNG được phá vỡ

Đây là các quy tắc an toàn đã được cài đặt trong hệ thống. Thiết kế phải **hỗ trợ** chúng, không được thiết kế ra thứ mâu thuẫn với chúng.

1. **Chọn thay đổi thì xóa hết lựa chọn phía sau.** Đổi ngày → xóa khung giờ, phân loại, sân. Đổi tiện ích → xóa tất cả bước sau. Người dùng phải hiểu ngay tại sao lựa chọn của họ "biến mất".
2. **Không bao giờ tự động chọn mục đầu tiên.** Kể cả khi danh sách chỉ có đúng 1 mục, người dùng vẫn phải chủ động chọn. Đây là quy tắc an toàn cứng — **đừng thiết kế auto-select "cho tiện".**
3. **Một cấu hình chỉ hợp lệ khi có đủ 5 mã định danh** (tiện ích, khung giờ, phân loại, sân, mã liên kết sân-tiện ích). Thiếu một cái là không cho kích hoạt.
4. **Chỉ được có một tác vụ đang chạy tại một thời điểm** cho mỗi tài khoản.
5. **Khi tác vụ đã sang trạng thái "đang gửi", nút dừng phải bị vô hiệu hóa.** Yêu cầu đã bay đi rồi. Cần diễn đạt điều này cho người dùng mà không gây hoảng loạn.
6. **Trạng thái "cần xác minh" khóa toàn bộ việc tạo tác vụ mới** cho tài khoản đó cho đến khi người dùng kết luận. Đây là chốt chặn chống đặt trùng.
7. **Bắt gõ tay `BOOK` và `RESOLVE`** là yêu cầu bắt buộc, không được thay bằng checkbox hay nút gạt.
8. **Hệ thống dừng sau 30 lần thử hoặc sau 2 giờ.**
9. **Chỉ thử lại với lỗi kiểm tra dữ liệu.** Nếu việc gửi yêu cầu cuối cùng gặp sự cố, hệ thống **tuyệt đối không tự gửi lại** — nó chuyển sang "cần xác minh". Người dùng cần hiểu tại sao đây là hành vi đúng chứ không phải lỗi.
10. **Không có chế độ vé tháng.** Đừng thiết kế thêm.
11. **Chỉ hỗ trợ múi giờ Việt Nam (Asia/Ho_Chi_Minh).** Giao diện phải luôn nói rõ đang dùng giờ Việt Nam.
12. **Log tuyệt đối không chứa mật khẩu, token, cookie, header xác thực.** Đừng thiết kế chỗ hiển thị chúng.
13. **Luôn phải có tuyên bố "công cụ không chính thức, không trực thuộc Vinhomes"** ở nơi người dùng đọc được.
14. **Ngày hiển thị theo định dạng Việt Nam** (dd/MM/yyyy, giờ 24h).

---

## 6. Yêu cầu về chất lượng thiết kế

### 6.1. Mobile-first, bắt buộc

Thiết kế mobile (360–430px) **trước**, rồi mới mở rộng lên tablet và desktop. Không làm ngược lại.

- Vùng chạm tối thiểu 44×44px.
- Thao tác chính nằm trong tầm ngón cái.
- Không bảng ngang cuộn được trên mobile.

### 6.2. Khả năng tiếp cận (Accessibility) — WCAG 2.1 AA

- Tương phản màu đạt chuẩn AA cho mọi text và thành phần tương tác.
- **Không dùng riêng màu để truyền tải trạng thái** — luôn kèm icon hoặc chữ (quan trọng với 8 trạng thái tác vụ).
- Focus ring rõ ràng, thứ tự tab hợp lý.
- Hộp thoại: bẫy focus, đóng bằng Esc, trả focus về chỗ cũ.
- Tôn trọng `prefers-reduced-motion`.
- Cỡ chữ thân thiện với người trên 40 tuổi — **đừng dùng chữ 11–12px cho nội dung thật.**
- Cân nhắc chế độ tối (dark mode) — nêu rõ khuyến nghị của bạn.

### 6.3. Ngôn ngữ & microcopy

- **Toàn bộ giao diện bằng tiếng Việt tự nhiên.**
- **Viết lại toàn bộ thuật ngữ.** Đây là phần việc quan trọng ngang với thị giác. Ví dụ hướng cần đi:
  - "Tác vụ" → ? (gợi ý: "lịch đặt", "lượt đặt")
  - "Kho dữ liệu" → ? (gợi ý: "Khám phá tiện ích")
  - "Nhật ký" → ? (gợi ý: "Lịch sử")
  - "Khoảng thử lại" → ? (diễn đạt theo lợi ích, không theo cơ chế)
  - "manual_review" → ? (phải nói rõ người dùng cần **làm gì**, không chỉ mô tả trạng thái)
- Thông báo lỗi phải nói **người dùng nên làm gì tiếp theo**, không chỉ báo có lỗi.
- Giọng điệu: bình tĩnh, đáng tin, tôn trọng — không đùa cợt ở những chỗ liên quan tiền bạc và hành động không thể hoàn tác.

### 6.4. Thẩm mỹ

Tôi muốn giao diện **bắt mắt và hiện đại**, tạo cảm giác đáng tin cậy, không phải một admin panel nội bộ. Nhưng phải phù hợp bối cảnh chung cư/cư dân Việt Nam — không quá "startup Silicon Valley", không quá màu mè.

**Hãy đề xuất cho tôi 2–3 hướng thẩm mỹ khác nhau** (không phải biến thể của cùng một ý tưởng), mỗi hướng gồm:

- Tên gọi và ý tưởng cốt lõi (1 đoạn).
- Bảng màu đầy đủ kèm mã hex và lý do chọn.
- Typography (font, thang cỡ chữ, độ đậm) — ưu tiên font hỗ trợ tiếng Việt tốt.
- Ngôn ngữ hình khối: bo góc, đổ bóng, đường viền, khoảng thở.
- Phong cách icon và hình ảnh minh họa.
- Cảm giác chuyển động.
- **Một màn hình mẫu** (đề xuất: màn hình Tổng quan) để tôi thấy được sự khác biệt.
- Hướng này hợp/không hợp với ai và vì sao.

Sau đó **nêu rõ hướng bạn khuyến nghị và lý do**. Đừng để tôi tự chọn mà không có ý kiến của bạn.

---

## 7. Ràng buộc kỹ thuật (để thiết kế implement được)

- **React 19 + TypeScript + Vite**, routing bằng `wouter`.
- Hiện dùng **CSS thuần với CSS custom properties** (không dùng Tailwind, không dùng thư viện UI). Nếu bạn khuyến nghị đổi (Tailwind, shadcn/ui...), hãy nói rõ và giải thích đánh đổi.
- Font hiện tại: **Be Vietnam Pro** (qua `@fontsource`). Đổi được, nhưng font mới **phải hỗ trợ đầy đủ dấu tiếng Việt** và có thể self-host.
- Icon hiện tại là bộ SVG stroke tự vẽ, 24×24, `strokeWidth 1.8`. Đổi được.
- Dữ liệu cập nhật bằng polling: 2 giây khi có tác vụ chạy, 8 giây khi rảnh, 3 giây cho log. **Không có WebSocket** → đừng thiết kế thứ đòi hỏi realtime mượt tuyệt đối; nhưng hãy thiết kế để việc cập nhật ngắt quãng không gây giật/nhảy layout.
- Ảnh tiện ích lấy từ API bên ngoài, **kích thước và tỉ lệ không đảm bảo** — thiết kế phải chịu được ảnh thiếu, ảnh méo, ảnh xấu.
- Tên tiện ích/sân có thể rất dài hoặc rất ngắn — thiết kế phải chịu được cả hai.
- Danh sách có thể rỗng, có 1 mục, hoặc hàng chục mục.

---

## 8. Sản phẩm bàn giao mong đợi

Hãy làm theo thứ tự sau. **Dừng lại sau Giai đoạn 1 để tôi duyệt trước khi làm tiếp.**

### Giai đoạn 1 — Chiến lược & hướng đi

1. **Đánh giá lại vấn đề**: bạn thấy vấn đề UX lớn nhất của sản phẩm này là gì? (đồng ý/phản đối phần đánh giá của tôi ở mục 3)
2. **Kiến trúc thông tin đề xuất**: cấu trúc điều hướng mới, tên gọi mới, lý do.
3. **Sơ đồ luồng chính**: từ lúc mở app đến lúc biết kết quả — cả trường hợp thành công, thất bại, và cần xác minh.
4. **2–3 hướng thẩm mỹ** như mô tả ở mục 6.4, kèm màn hình mẫu và khuyến nghị của bạn.

### Giai đoạn 2 — Design system

5. Design tokens đầy đủ (màu, typography, spacing, radius, shadow, motion) ở dạng **CSS custom properties sẵn sàng dùng**.
6. Thư viện component: nút (mọi biến thể/trạng thái), input, chọn ngày, chọn giờ, card lựa chọn, badge trạng thái (đủ 8), hộp thoại, thông báo inline, skeleton, trạng thái rỗng, trạng thái lỗi, toast, thanh trạng thái toàn cục, điều hướng.
7. Bảng ma trận trạng thái: mặc định / hover / focus / active / disabled / loading / lỗi cho từng component.

### Giai đoạn 3 — Thiết kế màn hình

8. Thiết kế đầy đủ **mọi màn hình và mọi trạng thái** ở mục 4, ở **2 breakpoint**: mobile (390px) và desktop (1440px).
9. Ưu tiên xuất ra dạng **HTML + CSS chạy được** (artifact xem trực tiếp) thay vì mô tả bằng chữ. Tôi cần nhìn thấy, không chỉ đọc.
10. Đặc tả tương tác: cái gì xảy ra khi bấm gì, chuyển cảnh ra sao, dữ liệu tải thì hiện gì.

### Giai đoạn 4 — Bàn giao

11. **Bản viết lại toàn bộ microcopy tiếng Việt** (dạng bảng: vị trí → chữ cũ → chữ mới → lý do).
12. Ghi chú accessibility cho từng màn hình.
13. Ghi chú bàn giao cho dev: cấu trúc component đề xuất, thứ tự triển khai, rủi ro cần lưu ý.

---

## 9. Tôi đặc biệt muốn nghe đề xuất của bạn về

1. **Wizard hay một trang?** Quy trình 6 bước phụ thuộc nhau nên trình bày thế nào trên màn hình điện thoại?
2. **Yếu tố thời gian.** Sản phẩm này thắng thua ở việc canh đúng giây. Làm sao để người dùng *cảm* được là hệ thống đang canh giúp mình? Đồng hồ đếm ngược? Thông báo? Hình ảnh ẩn dụ nào phù hợp?
3. **Cân bằng an toàn vs. ma sát.** Gõ tay `BOOK` là ma sát có chủ đích. Còn cách nào vừa an toàn vừa bớt khô cứng không? (Lưu ý: yêu cầu gõ tay là ràng buộc cứng, nhưng phần bao quanh nó thì bạn tự do.)
4. **Trạng thái "cần xác minh".** Đây là khoảnh khắc tệ nhất của trải nghiệm: hệ thống nói *"tôi không chắc bạn đã đặt được hay chưa, mời bạn tự đi kiểm tra"*. Làm sao để người dùng không hoảng và làm đúng việc cần làm?
5. **Người dùng lần đầu.** Onboarding nên trông như thế nào? Có cần không?
6. **Người dùng lặp lại.** Cư dân đặt sân cố định mỗi tuần — có nên có mẫu lưu sẵn / đặt lại nhanh không?
7. **Thứ tôi chưa nghĩ tới.** Nếu bạn thấy một tính năng hiển nhiên đang thiếu (dù không nằm trong phạm vi làm ngay), hãy nêu ra ở phần cuối.

---

## 10. Tiêu chí đánh giá thành công

Thiết kế của bạn đạt yêu cầu khi:

- [ ] Cô Hằng 45 tuổi hoàn thành được việc đặt sân **lần đầu, một mình, trên điện thoại, không cần ai hướng dẫn.**
- [ ] Câu hỏi "tôi đặt được chưa?" được trả lời **trong 1 giây sau khi mở app**, không cần cuộn hay bấm.
- [ ] Không ai vô tình kích hoạt "thực hiện ngay lập tức" khi họ định hẹn giờ.
- [ ] Chữ "utility_id", "classify_id", "place_utility_id" **không xuất hiện ở lớp giao diện mặc định.**
- [ ] Mọi màn hình và mọi trạng thái ở mục 4 đều có thiết kế — **không sót cái nào.**
- [ ] Đạt WCAG AA.
- [ ] Trông đẹp và đáng tin đến mức người dùng dám giao tài khoản Vinhomes của họ cho nó.

---

**Bắt đầu bằng Giai đoạn 1. Nếu có điểm nào trong brief này chưa rõ hoặc bạn thấy mâu thuẫn, hãy hỏi tôi trước khi thiết kế.**
