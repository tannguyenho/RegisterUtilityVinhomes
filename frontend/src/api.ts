import type {
  AuthStatus,
  BookingConfig,
  BookingJob,
  Category,
  Classify,
  LogEntry,
  Place,
  TicketInfo,
  TimeSlot,
  Utility,
  VinhomesBooking,
} from "./types";

let csrfToken: string | null = null;

/**
 * Mọi lỗi rời khỏi lớp này đều là ApiError — không có TypeError "Failed to fetch"
 * nào lọt lên UI. `detail` là câu máy chủ trả về (đã được backend làm sạch),
 * `code` là mã ổn định để dịch sang tiếng Việt kèm việc nên làm.
 */
export class ApiError extends Error {
  /** 0 nghĩa là không gọi tới được máy chủ (mất mạng, máy chủ tắt, CORS). */
  status: number;
  code: string;
  /** Nguyên văn từ máy chủ, để người dùng mở "chi tiết kỹ thuật" xem được. */
  detail: string;
  path: string;

  constructor(input: { message: string; status: number; code: string; detail: string; path: string }) {
    super(input.message);
    this.name = "ApiError";
    this.status = input.status;
    this.code = input.code;
    this.detail = input.detail;
    this.path = input.path;
  }
}

export function setCsrfToken(value: string | null) {
  csrfToken = value;
}

function readDetail(body: { detail?: unknown }): string {
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) {
    return body.detail
      .map((item) => {
        if (!item || typeof item !== "object") return "Dữ liệu không hợp lệ";
        const { loc, msg } = item as { loc?: unknown[]; msg?: unknown };
        const field = Array.isArray(loc) ? loc.filter((part) => part !== "body").join(".") : "";
        return field ? `${field}: ${String(msg)}` : String(msg);
      })
      .join("; ");
  }
  return "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  let response: Response;
  try {
    response = await fetch(path, { ...init, headers, credentials: "include" });
  } catch (caught) {
    // fetch chỉ ném khi không tới được máy chủ — đây không phải lỗi của người dùng.
    throw new ApiError({
      message: "Không kết nối được tới máy chủ",
      status: 0,
      code: "network",
      detail: caught instanceof Error ? caught.message : String(caught),
      path,
    });
  }

  if (!response.ok) {
    let code = "";
    let detail = "";
    try {
      const body = (await response.json()) as { detail?: unknown; code?: unknown };
      if (typeof body.code === "string") code = body.code;
      detail = readDetail(body);
    } catch {
      // Phản hồi không phải JSON (proxy lỗi, trang 502 của gateway…).
      detail = response.statusText;
    }
    if (response.status === 401) {
      window.dispatchEvent(new CustomEvent("uc:session-expired"));
    }
    throw new ApiError({
      message: detail || `Yêu cầu thất bại (${response.status})`,
      status: response.status,
      code: code || `http_${response.status}`,
      detail,
      path,
    });
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function params(values: Record<string, string | number | boolean | null | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== null && value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  }
  return search.toString();
}

export const api = {
  authStatus: () => request<AuthStatus>("/api/auth/status"),
  login: (username: string, password: string) =>
    request<AuthStatus>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),

  config: () => request<BookingConfig>("/api/config"),
  saveConfig: (config: BookingConfig) =>
    request<BookingConfig>("/api/config", {
      method: "PUT",
      body: JSON.stringify(config),
    }),

  categories: () => request<Category[]>("/api/catalog/categories"),
  utilities: (refresh = false) =>
    request<Utility[]>(`/api/catalog/utilities?refresh=${refresh}`),
  timeSlots: (utilityId: number, bookingDate: string, timezone: string) =>
    request<TimeSlot[]>(
      `/api/catalog/time-slots?${params({
        utility_id: utilityId,
        booking_date: bookingDate,
        timezone,
      })}`,
    ),
  classifies: (input: {
    utilityId: number;
    bookingDate: string;
    timeConstraintId: number;
    timezone: string;
  }) =>
    request<Classify[]>(
      `/api/catalog/classifies?${params({
        utility_id: input.utilityId,
        booking_date: input.bookingDate,
        time_constraint_id: input.timeConstraintId,
        timezone: input.timezone,
      })}`,
    ),
  places: (input: {
    utilityId: number;
    bookingDate: string;
    timeConstraintId: number;
    classifyId: number;
    timezone: string;
  }) =>
    request<Place[]>(
      `/api/catalog/places?${params({
        utility_id: input.utilityId,
        booking_date: input.bookingDate,
        time_constraint_id: input.timeConstraintId,
        classify_id: input.classifyId,
        timezone: input.timezone,
      })}`,
    ),
  ticketInfo: (input: {
    bookingDate: string;
    placeUtilityId: number;
    timeConstraintId: number;
    timezone: string;
  }) =>
    request<TicketInfo>(
      `/api/catalog/ticket-info?${params({
        booking_date: input.bookingDate,
        place_utility_id: input.placeUtilityId,
        time_constraint_id: input.timeConstraintId,
        timezone: input.timezone,
      })}`,
    ),

  /** Lịch sử đặt thật ở Vinhomes Resident — khác với "jobs" là lượt hẹn giờ của công cụ. */
  vinhomesBookings: (page = 0, pageSize = 20) =>
    request<VinhomesBooking[]>(`/api/account/bookings?${params({ page, page_size: pageSize })}`),
  cancelVinhomesBooking: (bookingId: number) =>
    request<VinhomesBooking[]>(`/api/account/bookings/${bookingId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ confirmation: "CANCEL" }),
    }),

  jobs: () => request<BookingJob[]>("/api/jobs"),
  activeJob: () => request<BookingJob | null>("/api/jobs/active"),
  createJob: (idempotencyKey: string, runImmediately = false) =>
    request<BookingJob>("/api/jobs", {
      method: "POST",
      body: JSON.stringify({
        idempotency_key: idempotencyKey,
        confirmation: "BOOK",
        run_immediately: runImmediately,
      }),
    }),
  cancelJob: (jobId: number) =>
    request<BookingJob>(`/api/jobs/${jobId}/cancel`, { method: "POST" }),
  resolveJob: (jobId: number, resolution: "booking_exists" | "no_booking") =>
    request<BookingJob>(`/api/jobs/${jobId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ resolution, confirmation: "RESOLVE" }),
    }),
  logs: (filters: { level?: string; jobId?: number; limit?: number } = {}) =>
    request<LogEntry[]>(
      `/api/logs?${params({
        level: filters.level,
        job_id: filters.jobId,
        limit: filters.limit || 200,
      })}`,
    ),
};
