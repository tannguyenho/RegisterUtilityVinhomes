/* Microcopy tập trung — bảng "trước / sau" của Giai đoạn 4.
   Nguyên tắc: nói việc chứ không nói trạng thái nội bộ; mọi tin xấu kèm việc nên làm;
   danh xưng thống nhất là "bạn" (quyết định cho bản chạy thật, thay cho "cô" trong bản thiết kế),
   hoặc bỏ hẳn chủ ngữ khi câu vẫn tự nhiên. */

export const PRODUCT_NAME = "Vinhome Register";
export const UNOFFICIAL_NOTICE = "Công cụ không chính thức, không trực thuộc Vinhomes.";
export const USER_RESPONSIBILITY_NOTICE = "Bạn tự chịu trách nhiệm với các lịch đặt đã kích hoạt.";
export type JobState =
  | "scheduled"
  | "retry_wait"
  | "running"
  | "submitting"
  | "succeeded"
  | "cancelled"
  | "failed"
  | "manual_review";

export type StateTone = "wait" | "live" | "danger" | "ok" | "neutral" | "bad" | "attn";

export type StateCopy = {
  /** Nhãn ngắn cho badge — luôn đi kèm icon riêng về hình dạng. */
  label: string;
  /** Câu tường thuật đầy đủ. */
  detail: string;
  tone: StateTone;
  /** Badge đặc (filled) để tách khỏi 6 trạng thái còn lại ngay từ ngoại vi thị giác. */
  filled?: boolean;
};

export const STATE_COPY: Record<JobState, StateCopy> = {
  scheduled: {
    label: "Đã hẹn giờ",
    detail: "Đã hẹn giờ, đang chờ đến giờ canh",
    tone: "wait",
  },
  retry_wait: {
    label: "Sẽ thử lại",
    detail: "Sân chưa mở chỗ — vẫn đang thử",
    tone: "wait",
  },
  running: {
    label: "Đang kiểm tra chỗ",
    detail: "Đang xem sân còn trống không",
    tone: "live",
  },
  submitting: {
    label: "Đang gửi yêu cầu",
    detail: "Yêu cầu thật đã bay đi — không dừng được",
    tone: "danger",
    filled: true,
  },
  succeeded: {
    label: "Đặt được rồi",
    detail: "Đặt được rồi! Vé nằm trong app Vinhomes Resident",
    tone: "ok",
  },
  cancelled: {
    label: "Bạn đã dừng",
    detail: "Bạn đã dừng lượt này, chưa gửi yêu cầu nào",
    tone: "neutral",
  },
  failed: {
    label: "Không đặt được",
    detail: "Hết chỗ trước khi tới lượt mình",
    tone: "bad",
  },
  manual_review: {
    label: "Cần bạn kiểm tra",
    detail: "Mở app Vinhomes Resident xem đã có vé chưa",
    tone: "attn",
    filled: true,
  },
};

export function stateCopy(state: string): StateCopy {
  return (
    STATE_COPY[state as JobState] ?? {
      label: state,
      detail: "Trạng thái không xác định",
      tone: "neutral",
    }
  );
}

/** Các trạng thái còn "sống" — khoá việc tạo lượt mới. */
export const ACTIVE_STATES: string[] = [
  "scheduled",
  "retry_wait",
  "running",
  "submitting",
];

export function isActiveState(state: string): boolean {
  return ACTIVE_STATES.includes(state);
}

/** Sau khi bắt đầu gửi thì không dừng được nữa. */
export function isStoppable(state: string): boolean {
  return isActiveState(state) && state !== "submitting";
}

/* ---- Nhiều khung giờ & sân tự động ---- */
export const MAX_SLOTS = 5;
/** Số thứ tự ưu tiên — hiện bằng chữ số, không chỉ bằng màu. */
export const PRIORITY_MARKS = ["①", "②", "③", "④", "⑤"];
export const SLOT_PRIORITY_TITLE = "Thứ tự ưu tiên";
export const SLOT_PRIORITY_HINT =
  "Hết sân ở khung trên thì tự chuyển sang khung dưới. Chạm thêm khung giờ để làm dự phòng.";
export const SLOT_LIMIT_HINT = `Chọn tối đa ${MAX_SLOTS} khung giờ.`;
export const COURT_AUTO_TITLE = "Tự động — sân nào còn trống";
export const COURT_AUTO_DETAIL =
  "Gửi lần lượt theo thứ tự Vinhomes; bị từ chối thì chuyển ngay sân khác.";
export const COURT_AUTO_SUMMARY = "Tự động (mọi sân, theo thứ tự Vinhomes)";
export const CANDIDATES_TITLE = "Sẽ thử lần lượt";

/** Dừng sau khi đã có yêu cầu bị Vinhomes từ chối — không được nói "chưa gửi yêu cầu nào". */
export function stoppedAfterRequests(count: number): string {
  return `Bạn dừng lượt này sau ${count} yêu cầu bị từ chối; không gửi thêm yêu cầu nào.`;
}
export const STOPPED_BEFORE_REQUEST = "Bạn dừng lượt này, chưa gửi yêu cầu nào.";
