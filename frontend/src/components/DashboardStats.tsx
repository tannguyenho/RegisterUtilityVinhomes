import { Link } from "wouter";

import { stateCopy, type JobState } from "../copy";
import { STATE_ICON } from "../icons";
import { useRuntime } from "../RuntimeContext";
import type { BookingJob, VinhomesBooking } from "../types";
import { vnClock, vnDate } from "../utils";

/**
 * Biểu đồ ở đây cố tình KHÔNG dùng bảng màu phân loại.
 * Bộ màu trạng thái của sản phẩm không đạt kiểm định: failed (#b4342b) và
 * manual_review (#9a5b2e) chỉ cách nhau ΔE 8.8 với mắt thường và 1.2 với
 * người mù màu deutan — đặt cạnh nhau là không phân biệt được.
 * Vì vậy: độ lớn dùng MỘT sắc, còn danh tính do icon + chữ mang.
 */

const DAYS_SHOWN = 14;

function startOfDay(ms: number): number {
  const d = new Date(ms);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

/** Một hàng: icon riêng + nhãn chữ + số + thanh độ dài. Không phụ thuộc màu. */
function BarRow({
  state,
  count,
  max,
}: {
  state: JobState;
  count: number;
  max: number;
}) {
  const copy = stateCopy(state);
  const Icon = STATE_ICON[state];
  const percent = max > 0 ? Math.round((count / max) * 100) : 0;
  return (
    <div className="bar-row">
      <span className="bar-row__label">
        <Icon />
        {copy.label}
      </span>
      <span className="bar-row__track">
        <span className="bar-row__fill" style={{ width: `${percent}%` }} />
      </span>
      <span className="bar-row__value mono">{count}</span>
    </div>
  );
}

function StateBreakdown({ jobs }: { jobs: BookingJob[] }) {
  const order: JobState[] = [
    "succeeded",
    "failed",
    "manual_review",
    "cancelled",
    "scheduled",
    "running",
    "retry_wait",
    "submitting",
  ];
  const counts = order
    .map((state) => ({ state, count: jobs.filter((job) => job.state === state).length }))
    .filter((row) => row.count > 0);
  const max = Math.max(1, ...counts.map((row) => row.count));

  if (!counts.length) return <p className="t-sm">Chưa có lượt nào để thống kê.</p>;

  return (
    <>
      <div className="bar-list">
        {counts.map((row) => (
          <BarRow count={row.count} key={row.state} max={max} state={row.state} />
        ))}
      </div>
      <table className="visually-hidden">
        <caption>Kết quả các lượt đã chạy</caption>
        <tbody>
          {counts.map((row) => (
            <tr key={row.state}>
              <th scope="row">{stateCopy(row.state).label}</th>
              <td>{row.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function DailyActivity({ jobs }: { jobs: BookingJob[] }) {
  const today = startOfDay(Date.now());
  const days = Array.from({ length: DAYS_SHOWN }, (_, index) => {
    const day = today - (DAYS_SHOWN - 1 - index) * 86_400_000;
    const count = jobs.filter((job) => startOfDay(Date.parse(job.created_at)) === day).length;
    return { day, count };
  });
  const max = Math.max(1, ...days.map((d) => d.count));
  const total = days.reduce((sum, d) => sum + d.count, 0);

  if (total === 0) return <p className="t-sm">Chưa có hoạt động nào trong {DAYS_SHOWN} ngày qua.</p>;

  return (
    <>
      <div aria-hidden="true" className="col-chart">
        {days.map((d) => (
          <span
            className="col-chart__col"
            key={d.day}
            title={`${vnDate(new Date(d.day).toISOString())}: ${d.count} lượt`}
          >
            <span
              className={`col-chart__bar${d.count === 0 ? " is-empty" : ""}`}
              style={{ height: `${Math.max(3, (d.count / max) * 100)}%` }}
            />
            <small>{new Date(d.day).getDate()}</small>
          </span>
        ))}
      </div>
      <p className="t-sm">
        {total} lượt trong {DAYS_SHOWN} ngày · nhiều nhất {max} lượt/ngày
      </p>
      <table className="visually-hidden">
        <caption>Số lượt theo ngày, {DAYS_SHOWN} ngày gần nhất</caption>
        <tbody>
          {days.map((d) => (
            <tr key={d.day}>
              <th scope="row">{vnDate(new Date(d.day).toISOString())}</th>
              <td>{d.count} lượt</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function TopUtilities({ jobs }: { jobs: BookingJob[] }) {
  const { utilityName } = useRuntime();
  const byUtility = new Map<number, { total: number; won: number }>();
  for (const job of jobs) {
    const row = byUtility.get(job.utility_id) ?? { total: 0, won: 0 };
    row.total += 1;
    if (job.state === "succeeded") row.won += 1;
    byUtility.set(job.utility_id, row);
  }
  const rows = [...byUtility.entries()]
    .map(([id, row]) => ({ id, ...row }))
    .sort((a, b) => b.total - a.total)
    .slice(0, 5);

  if (!rows.length) return <p className="t-sm">Chưa có tiện ích nào được đặt.</p>;

  return (
    <table className="data-table">
      <thead>
        <tr>
          <th scope="col">Tiện ích</th>
          <th scope="col">Lượt</th>
          <th scope="col">Đặt được</th>
          <th scope="col">Tỉ lệ</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <th scope="row">{utilityName(row.id)}</th>
            <td className="mono">{row.total}</td>
            <td className="mono">{row.won}</td>
            <td className="mono">{Math.round((row.won / row.total) * 100)}%</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function UpcomingTickets({ bookings }: { bookings: VinhomesBooking[] }) {
  const now = Date.now();
  const upcoming = bookings
    .filter((b) => b.status === "R" && b.start_at && Date.parse(b.start_at) > now)
    .sort((a, b) => Date.parse(a.start_at!) - Date.parse(b.start_at!))
    .slice(0, 5);

  if (!upcoming.length) {
    return (
      <p className="t-sm">
        Chưa có vé nào sắp tới. <Link href="/booking">Hẹn một lượt</Link>.
      </p>
    );
  }

  return (
    <table className="data-table">
      <thead>
        <tr>
          <th scope="col">Tiện ích</th>
          <th scope="col">Ngày chơi</th>
          <th scope="col">Giờ</th>
        </tr>
      </thead>
      <tbody>
        {upcoming.map((booking) => (
          <tr key={booking.id}>
            <th scope="row">{booking.name}</th>
            <td>{vnDate(booking.start_at)}</td>
            <td className="mono">{vnClock(booking.start_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function DashboardStats({ bookings }: { bookings: VinhomesBooking[] }) {
  const { jobs } = useRuntime();

  const finished = jobs.filter((job) =>
    ["succeeded", "failed", "manual_review"].includes(job.state),
  );
  const won = jobs.filter((job) => job.state === "succeeded");
  const winRate = finished.length ? Math.round((won.length / finished.length) * 100) : null;
  const avgAttempts = won.length
    ? Math.round((won.reduce((sum, job) => sum + job.attempt_count, 0) / won.length) * 10) / 10
    : null;
  const activeTickets = bookings.filter((b) => b.status === "R").length;

  return (
    <>
      <div className="stat-row">
        <div className="stat">
          <strong>{jobs.length}</strong>
          <small>lượt đã chạy</small>
        </div>
        <div className="stat">
          <strong>{winRate === null ? "—" : `${winRate}%`}</strong>
          <small>tỉ lệ đặt được</small>
        </div>
        <div className="stat">
          <strong>{avgAttempts === null ? "—" : avgAttempts}</strong>
          <small>lần kiểm tra trung bình</small>
        </div>
        <div className="stat">
          <strong>{activeTickets}</strong>
          <small>vé còn hiệu lực</small>
        </div>
      </div>

      <div className="panel">
        <div className="panel__head">
          <h2>Kết quả các lượt</h2>
          <Link href="/history">Xem lịch sử</Link>
        </div>
        <StateBreakdown jobs={jobs} />
      </div>

      <div className="panel">
        <div className="panel__head">
          <h2>Hoạt động {DAYS_SHOWN} ngày qua</h2>
        </div>
        <DailyActivity jobs={jobs} />
      </div>

      <div className="panel">
        <div className="panel__head">
          <h2>Tiện ích đặt nhiều nhất</h2>
        </div>
        <TopUtilities jobs={jobs} />
      </div>

      <div className="panel">
        <div className="panel__head">
          <h2>Vé sắp tới</h2>
          <Link href="/tickets">Xem tất cả</Link>
        </div>
        <UpcomingTickets bookings={bookings} />
      </div>
    </>
  );
}
