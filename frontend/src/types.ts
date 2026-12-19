export type AuthStatus = {
  authenticated: boolean;
  credentials_configured: boolean;
  account_label: string | null;
  csrf_token: string | null;
  last_login_at: string | null;
  message: string;
};

export type BookingConfig = {
  booking_date: string;
  start_time: string;
  timezone: string;
  utility_id: number | null;
  time_constraint_id: number | null;
  classify_id: number | null;
  place_id: number | null;
  place_utility_id: number | null;
  resident_ticket: number;
  countdown_seconds: number;
  /** Khung giờ theo thứ tự ưu tiên; phần tử đầu trùng `time_constraint_id`. */
  time_constraint_ids: number[];
  /** "auto": thử mọi sân theo thứ tự Vinhomes — chỉ bật khi người dùng chạm chọn. */
  place_mode: "exact" | "auto";
};

/** Một cặp khung giờ × sân được chụp lúc hẹn giờ, gửi theo đúng thứ tự. */
export type BookingCandidate = {
  time_constraint_id: number;
  slot_label: string;
  from_time: number;
  place_id: number;
  place_utility_id: number | null;
  place_name: string;
};

export type Category = {
  id: number;
  name: string;
  name_en: string | null;
  icon_url: string | null;
  utility_count: number;
};

export type Utility = {
  id: number;
  name: string;
  name_en: string | null;
  description: string | null;
  image_url: string | null;
  group_id: number | null;
  group_name: string | null;
  has_time_constraint: boolean;
  classify: boolean;
  location: string | null;
};

export type TimeSlot = {
  id: number;
  utility_id: number;
  label: string;
  from_time: number;
  to_time: number;
  is_full: boolean;
};

export type Place = {
  id: number;
  name: string;
  name_en: string | null;
  description: string | null;
  image_url: string | null;
  group_id: number | null;
  group_name: string | null;
  place_utility_id: number | null;
  status: string | null;
  is_full: boolean;
};

export type TicketInfo = {
  available: boolean | null;
  message: string | null;
  details: Record<string, unknown>;
};

export type BookingJob = {
  id: number;
  state: string;
  message: string | null;
  booking_date: string;
  start_time: string;
  timezone: string;
  utility_id: number;
  time_constraint_id: number;
  classify_id: number | null;
  place_id: number | null;
  place_utility_id: number | null;
  resident_ticket: number;
  scheduled_for: string;
  next_attempt_at: string | null;
  attempt_count: number;
  cancel_requested: boolean;
  created_at: string;
  time_constraint_ids: number[];
  place_mode: "exact" | "auto";
  candidates: BookingCandidate[];
  submission_count: number;
};

export type LogEntry = {
  id: number | null;
  timestamp: string;
  level: "info" | "success" | "warning" | "error";
  message: string;
  job_id: number | null;
};

/** Một lượt đặt thật đọc từ tài khoản Vinhomes Resident (getUtilityHistory). */
export type VinhomesBooking = {
  id: number;
  name: string;
  place: string | null;
  /** Mã gốc của Vinhomes Resident: "R" còn hiệu lực, "C" đã huỷ. */
  status: string | null;
  booked_at: string | null;
  start_at: string | null;
  end_at: string | null;
  monthly_ticket: boolean;
  refund_success: boolean | null;
  icon_url: string | null;
  cancellable: boolean;
};
