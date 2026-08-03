import { ApiError } from "./api";

/**
 * Dịch lỗi máy chủ sang câu người dùng đọc được.
 * Ba nguyên tắc: nói việc chứ không nói mã lỗi; mọi tin xấu kèm việc nên làm;
 * tách rõ lỗi hệ thống với lỗi của người dùng.
 * Nguyên văn máy chủ vẫn được giữ và hiện trong "Chi tiết kỹ thuật".
 */
export type ErrorView = {
  title: string;
  hint: string;
  /** Lỗi phía hệ thống — nói rõ "không phải do bạn". */
  systemFault: boolean;
  /** Bấm "Thử lại" có ý nghĩa hay không. */
  retryable: boolean;
  /** Cần đăng nhập lại. */
  needsLogin?: boolean;
};

const BY_CODE: Record<string, ErrorView> = {
  network: {
    title: "Chưa kết nối được máy chủ",
    hint: "Không phải do mật khẩu của bạn. Kiểm tra wifi / 4G, chờ một phút rồi bấm Thử lại. Lượt đặt đã hẹn giờ vẫn được máy chủ giữ nguyên.",
    systemFault: true,
    retryable: true,
  },
  login_failed: {
    title: "Sai số điện thoại hoặc mật khẩu",
    hint: "Bạn thử đăng nhập app Vinhomes Resident trên điện thoại xem mật khẩu có đúng không, rồi nhập lại ở đây.",
    systemFault: false,
    retryable: false,
  },
  login_rate_limited: {
    title: "Thử đăng nhập hơi nhiều lần",
    hint: "Để bảo vệ tài khoản, hệ thống tạm khoá vài phút. Bạn chờ một lát rồi đăng nhập lại nhé.",
    systemFault: false,
    retryable: false,
  },
  account_not_allowed: {
    title: "Tài khoản này chưa được cấp quyền dùng công cụ",
    hint: "Công cụ chỉ mở cho một số tài khoản. Bạn liên hệ người quản trị để được thêm vào danh sách.",
    systemFault: false,
    retryable: false,
  },
  session_expired: {
    title: "Phiên đăng nhập đã hết hạn",
    hint: "Vì lý do bảo mật, phiên tự đóng sau một thời gian không dùng. Bạn đăng nhập lại là quay đúng về trang đang xem. Lượt đặt đã hẹn giờ không bị ảnh hưởng.",
    systemFault: false,
    retryable: false,
    needsLogin: true,
  },
  csrf_failed: {
    title: "Phiên làm việc không còn hợp lệ",
    hint: "Bạn tải lại trang rồi thao tác lại giúp nhé. Chưa có yêu cầu nào được gửi tới Vinhomes Resident.",
    systemFault: false,
    retryable: false,
    needsLogin: true,
  },
  origin_failed: {
    title: "Yêu cầu bị chặn vì đến từ địa chỉ lạ",
    hint: "Bạn mở lại công cụ từ đúng đường dẫn quen thuộc, đừng dùng link được gửi từ nơi khác.",
    systemFault: false,
    retryable: false,
    needsLogin: true,
  },
  account_disconnected: {
    title: "Tài khoản Vinhomes Resident chưa được kết nối",
    hint: "Bạn đăng nhập lại bằng tài khoản Vinhomes Resident để công cụ đọc được danh sách sân.",
    systemFault: false,
    retryable: false,
    needsLogin: true,
  },
  job_active: {
    title: "Đang có một lượt chạy",
    hint: "Mỗi tài khoản chỉ chạy được một lượt cùng lúc — để không bao giờ đặt trùng hai sân. Dừng lượt đang chạy nếu bạn muốn đặt sân khác.",
    systemFault: false,
    retryable: false,
  },
  job_needs_review: {
    title: "Còn một lượt chưa rõ kết quả",
    hint: "Bạn mở app Vinhomes Resident kiểm tra lượt đó rồi ghi lại kết quả ở trang Lịch sử. Xong là mở lại việc đặt mới ngay.",
    systemFault: false,
    retryable: false,
  },
  job_not_found: {
    title: "Không tìm thấy lượt đặt này",
    hint: "Có thể lượt đã được xử lý ở thiết bị khác. Bạn quay lại trang Lịch sử để xem danh sách mới nhất.",
    systemFault: false,
    retryable: false,
  },
  job_not_reviewable: {
    title: "Lượt này không cần kiểm tra nữa",
    hint: "Kết quả đã được ghi nhận rồi. Bạn tải lại trang Lịch sử để xem trạng thái mới.",
    systemFault: false,
    retryable: false,
  },
  selection_incomplete: {
    title: "Còn thiếu lựa chọn",
    hint: "Bạn quay lại và chọn đủ ngày, tiện ích, khung giờ, loại sân và sân cụ thể — hệ thống không tự chọn hộ bất kỳ mục nào.",
    systemFault: false,
    retryable: false,
  },
  upstream_unavailable: {
    title: "Máy chủ Vinhomes Resident chưa phản hồi",
    hint: "Không phải do bạn. Máy chủ Vinhomes Resident đang quá tải hoặc bảo trì. Bạn chờ một lát rồi thử lại. Lượt đặt đã hẹn giờ vẫn được giữ.",
    systemFault: true,
    retryable: true,
  },
  upstream_rejected: {
    title: "Vinhomes Resident từ chối yêu cầu này",
    hint: "Thường là do lựa chọn đã cũ: sân hoặc khung giờ vừa đổi ở phía Vinhomes Resident. Bạn chọn lại từ bước ngày giúp nhé — chưa có yêu cầu đặt nào được gửi đi.",
    systemFault: false,
    retryable: true,
  },
  upstream_rate_limited: {
    title: "Gọi tới Vinhomes Resident hơi nhiều lần",
    hint: "Vinhomes Resident tạm chặn vì nhận quá nhiều yêu cầu trong thời gian ngắn. Bạn chờ khoảng một phút rồi thử lại — không phải lựa chọn của bạn sai, và chưa có yêu cầu đặt nào được gửi đi.",
    systemFault: true,
    retryable: true,
  },
  upstream_timeout: {
    title: "Vinhomes Resident phản hồi quá chậm",
    hint: "Không phải do bạn. Máy chủ Vinhomes Resident đang chậm bất thường. Bạn chờ một lát rồi bấm Thử lại.",
    systemFault: true,
    retryable: true,
  },
  upstream_unreachable: {
    title: "Không liên lạc được với Vinhomes Resident",
    hint: "Máy chủ của công cụ không kết nối được tới Vinhomes Resident. Không phải do mạng của bạn. Bạn thử lại sau vài phút; lượt đặt đã hẹn giờ vẫn được giữ.",
    systemFault: true,
    retryable: true,
  },
  upstream_missing_data: {
    title: "Vinhomes Resident không trả về dữ liệu cho mục này",
    hint: "Có thể sân vừa đóng khung giờ đó. Bạn thử đổi ngày hoặc chọn tiện ích khác.",
    systemFault: true,
    retryable: true,
  },
  invalid_input: {
    title: "Dữ liệu chưa hợp lệ",
    hint: "Bạn kiểm tra lại các ô vừa nhập rồi gửi lại giúp nhé.",
    systemFault: false,
    retryable: false,
  },
  not_found: {
    title: "Không tìm thấy nội dung này",
    hint: "Có thể đường dẫn đã cũ. Bạn về bảng điều khiển để xem lượt đặt của mình.",
    systemFault: false,
    retryable: false,
  },
  cancel_rejected: {
    title: "Vinhomes Resident không huỷ lượt này",
    hint: "Có thể đã quá hạn huỷ, hoặc lượt đã được huỷ trước đó. Bạn mở app Vinhomes Resident kiểm tra lại trạng thái thật của lượt đặt.",
    systemFault: false,
    retryable: false,
  },
  cancel_ambiguous: {
    title: "Chưa rõ lượt này đã huỷ hay chưa",
    hint: "Yêu cầu huỷ đã gửi đi nhưng Vinhomes Resident trả lời không rõ. Hệ thống chủ động KHÔNG gửi lại để tránh huỷ nhầm hai lần. Bạn mở app Vinhomes Resident xem lượt còn hay đã mất, rồi làm mới trang này.",
    systemFault: true,
    retryable: false,
  },
  server_error: {
    title: "Máy chủ gặp sự cố",
    hint: "Không phải do bạn. Bạn thử lại sau một lát; nếu vẫn vậy thì báo cho người quản trị kèm phần chi tiết kỹ thuật bên dưới.",
    systemFault: true,
    retryable: true,
  },
};

const BY_STATUS: Record<number, string> = {
  0: "network",
  401: "session_expired",
  403: "csrf_failed",
  404: "not_found",
  409: "job_active",
  422: "invalid_input",
  429: "upstream_rate_limited",
  500: "server_error",
  502: "upstream_unavailable",
  503: "upstream_unavailable",
  504: "upstream_unavailable",
};

const FALLBACK: ErrorView = {
  title: "Có lỗi xảy ra",
  hint: "Bạn thử lại giúp nhé. Nếu vẫn vậy, gửi phần chi tiết kỹ thuật bên dưới cho người quản trị.",
  systemFault: true,
  retryable: true,
};

/** Câu tiếng Việt cho một lỗi bất kỳ (kể cả lỗi không phải từ API). */
export function describeError(error: unknown): ErrorView {
  if (!(error instanceof ApiError)) return FALLBACK;
  return BY_CODE[error.code] ?? BY_CODE[BY_STATUS[error.status]] ?? FALLBACK;
}

/** Dòng kỹ thuật hiện trong accordion — đủ để người quản trị lần ra, không lộ gì thêm. */
export function technicalLine(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  }
  const status = error.status === 0 ? "không kết nối được" : `HTTP ${error.status}`;
  return [`${status} · ${error.code}`, error.path, error.detail].filter(Boolean).join("\n");
}
