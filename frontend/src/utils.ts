export function apiDateToInput(value: string): string {
  if (!value) return "";
  const match = value.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
  return match ? `${match[3]}-${match[2]}-${match[1]}` : "";
}

export function inputDateToApi(value: string): string {
  if (!value) return "";
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year} 00:00:00`;
}

export function apiTimeToInput(value: string): string {
  if (!value || value.includes(" ")) return "";
  return value.slice(0, 5);
}

export function inputTimeToApi(value: string): string {
  return value ? `${value}:00` : "";
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "Chưa có";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(parsed);
}

export function randomKey(): string {
  return globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`;
}

/* ---------- ngày tháng tiếng Việt ---------- */

const WEEKDAYS = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];
const WEEKDAYS_LONG = [
  "Chủ Nhật",
  "Thứ Hai",
  "Thứ Ba",
  "Thứ Tư",
  "Thứ Năm",
  "Thứ Sáu",
  "Thứ Bảy",
];

export function toInputDate(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function todayInput(): string {
  return toInputDate(new Date());
}

export type DayOption = {
  /** yyyy-mm-dd */
  value: string;
  /** T2 … CN */
  weekday: string;
  /** 01 … 31 */
  day: string;
};

/** Chọn nhanh N ngày tới, bắt đầu từ hôm nay. */
export function upcomingDays(count = 4): DayOption[] {
  const base = new Date();
  base.setHours(0, 0, 0, 0);
  return Array.from({ length: count }, (_, index) => {
    const date = new Date(base);
    date.setDate(base.getDate() + index);
    return {
      value: toInputDate(date),
      weekday: WEEKDAYS[date.getDay()],
      day: String(date.getDate()).padStart(2, "0"),
    };
  });
}

/** "T7, 09/08/2026" — dạng người đọc, dùng khắp phần xem lại. */
export function viDate(inputDate: string): string {
  if (!inputDate) return "Chưa chọn";
  const parsed = new Date(`${inputDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return inputDate;
  const day = String(parsed.getDate()).padStart(2, "0");
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  return `${WEEKDAYS[parsed.getDay()]}, ${day}/${month}/${parsed.getFullYear()}`;
}

/** "Thứ Bảy, 09/08/2026" — bản dài cho tiêu đề. */
export function viDateLong(inputDate: string): string {
  if (!inputDate) return "Chưa chọn";
  const parsed = new Date(`${inputDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return inputDate;
  const day = String(parsed.getDate()).padStart(2, "0");
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  return `${WEEKDAYS_LONG[parsed.getDay()]}, ${day}/${month}/${parsed.getFullYear()}`;
}

/** Ngày của config (DD/MM/YYYY HH:MM:SS) sang dạng "T7, 09/08/2026". */
export function viApiDate(apiDate: string): string {
  return viDate(apiDateToInput(apiDate));
}

/* ---------- đồng hồ ---------- */

/** Mili-giây → "HH:MM:SS", âm thì kẹp về 0. */
export function formatDuration(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  return [hours, minutes, seconds].map((part) => String(part).padStart(2, "0")).join(":");
}

/** Chỉ giờ:phút:giây của một mốc thời gian. */
export function clockOf(value: string | null | undefined): string {
  if (!value) return "--:--:--";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "--:--:--";
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(parsed);
}

/** "02/08 · 00:00:07" — dùng trong danh sách lịch sử. */
export function shortStamp(value: string | null | undefined): string {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "";
  const day = String(parsed.getDate()).padStart(2, "0");
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  return `${day}/${month} · ${clockOf(value)}`;
}

/** Khung giờ upstream trả về phút-trong-ngày; đổi sang "19:00". */
export function minutesToClock(value: number): string {
  const hours = Math.floor(value / 60) % 24;
  const minutes = value % 60;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
}

export function initialOf(label: string | null | undefined): string {
  const trimmed = (label || "").trim();
  return trimmed ? trimmed.charAt(0).toLocaleUpperCase("vi") : "?";
}

/* ---------- mốc thời gian tuyệt đối → giờ Việt Nam ----------
   Máy chủ trả về instant UTC. Cắt chuỗi ISO hoặc dựa vào giờ máy đều sai:
   khung 06:00 giờ VN là 23:00 UTC của *ngày hôm trước*. */

const VN_TZ = "Asia/Ho_Chi_Minh";

function vnParts(value: string | null | undefined): Intl.DateTimeFormatPart[] | null {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: VN_TZ,
    weekday: "short",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(parsed);
}

function partOf(parts: Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): string {
  return parts.find((part) => part.type === type)?.value ?? "";
}

const EN_TO_VI_WEEKDAY: Record<string, string> = {
  Mon: "T2",
  Tue: "T3",
  Wed: "T4",
  Thu: "T5",
  Fri: "T6",
  Sat: "T7",
  Sun: "CN",
};

/** "T2, 03/08/2026" theo giờ Việt Nam. */
export function vnDate(value: string | null | undefined): string {
  const parts = vnParts(value);
  if (!parts) return "Không rõ ngày";
  const weekday = EN_TO_VI_WEEKDAY[partOf(parts, "weekday")] ?? partOf(parts, "weekday");
  return `${weekday}, ${partOf(parts, "day")}/${partOf(parts, "month")}/${partOf(parts, "year")}`;
}

/** "06:00" theo giờ Việt Nam. */
export function vnClock(value: string | null | undefined): string {
  const parts = vnParts(value);
  if (!parts) return "--:--";
  return `${partOf(parts, "hour")}:${partOf(parts, "minute")}`;
}
