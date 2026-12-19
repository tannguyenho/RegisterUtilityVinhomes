import { useEffect, useState } from "react";
import { Link } from "wouter";

import { api } from "../api";
import { DashboardStats } from "../components/DashboardStats";
import { ErrorNotice } from "../components/ErrorNotice";
import { ResolveDialog } from "../components/ResolveDialog";
import { StatusBadge } from "../components/Feedback";
import { isStoppable } from "../copy";
import { Icons } from "../icons";
import { jobClock } from "../layout/AppShell";
import { useRuntime } from "../RuntimeContext";
import type { BookingJob, VinhomesBooking } from "../types";
import { shortStamp, viApiDate } from "../utils";

/** Đọc màn hình: đếm từng giây thì không ai dùng nổi — chỉ đọc lại ở mốc quan trọng. */
function milestone(msLeft: number, started: boolean, state: string): string {
  if (state === "submitting") return "Đang gửi yêu cầu đặt thật tới Vinhomes Resident.";
  if (started) return "Đã tới giờ — hệ thống đang kiểm tra chỗ trống.";
  if (msLeft <= 60_000) return "Còn một phút nữa hệ thống bắt đầu canh.";
  if (msLeft <= 300_000) return "Còn năm phút nữa hệ thống bắt đầu canh.";
  return "Đã hẹn giờ, đang chờ tới giờ canh.";
}

function Ring({
  label,
  value,
  sub,
  still,
}: {
  label: string;
  value: string;
  sub: string;
  still?: boolean;
}) {
  return (
    <div aria-hidden="true" className={still ? "ring ring--still" : "ring"}>
      <span className="ring__label">{label}</span>
      <span className="ring__time">{value}</span>
      <span className="ring__sub">{sub}</span>
    </div>
  );
}

function LiveAnswer({ job }: { job: BookingJob }) {
  const { now, cancel, utilityName, reconnecting } = useRuntime();
  const clock = jobClock(job.scheduled_for, now);
  const canStop = isStoppable(job.state);
  const target = new Date(job.scheduled_for).getTime();
  const msLeft = Number.isNaN(target) ? 0 : target - now;
  const name = utilityName(job.utility_id);

  const headline =
    job.state === "submitting"
      ? "Đang gửi yêu cầu đặt thật"
      : job.state === "scheduled"
        ? "Bạn cứ ngủ ngon."
        : "Đang tìm chỗ cho bạn";

  const lede =
    job.state === "submitting" ? (
      <>
        Yêu cầu đã gửi tới Vinhomes Resident nên <strong>không thể dừng ở bước này</strong> — không phải lỗi,
        đây là điều bình thường. Kết quả sẽ hiện ngay tại đây trong vài giây.
      </>
    ) : job.state === "scheduled" ? (
      <>
        Đúng giờ đã hẹn, hệ thống sẽ tự đặt <strong>{name}</strong> ngày{" "}
        {viApiDate(job.booking_date)} cho bạn. Không cần mở máy, không cần thức.
      </>
    ) : (
      <>
        Sân chưa mở chỗ — vẫn đang thử. Hệ thống sẽ thử tối đa 30 lần hoặc trong 2 giờ, rồi tự dừng.
      </>
    );

  return (
    <>
      <p className="visually-hidden" role="status">
        {milestone(msLeft, clock.started, job.state)}
      </p>

      <div className="answer">
        <div className="ring-wrap">
          <Ring
            label={job.state === "submitting" ? "ĐANG GỬI" : clock.label}
            still={job.state === "submitting"}
            sub={
              job.state === "submitting"
                ? "đang chờ Vinhomes Resident trả lời"
                : clock.started
                  ? `lần kiểm tra thứ ${job.attempt_count}`
                  : "tới giờ canh đã hẹn"
            }
            value={clock.value}
          />
          <div className="ring-wrap__body">
            <StatusBadge state={job.state} />
            <h2 className="answer__title" style={{ marginTop: 14 }}>
              {headline}
            </h2>
            <p className="answer__lede">{lede}</p>

            {clock.started && job.state !== "submitting" && (
              <div className="attempt-track" aria-hidden="true">
                {Array.from({ length: 7 }).map((_, index) => (
                  <i
                    className={index < Math.min(7, Math.ceil(job.attempt_count / 5)) ? "is-done" : ""}
                    key={index}
                  />
                ))}
              </div>
            )}

            <div className="answer__actions">
              <button
                className="btn btn-lg btn-night"
                disabled={!canStop}
                onClick={() => void cancel(job.id)}
                type="button"
              >
                {canStop ? "Dừng lượt đặt này" : "Không dừng được lúc này"}
              </button>
            </div>
            <p className="answer__note">
              {canStop
                ? "Dừng bây giờ thì không có yêu cầu nào được gửi đi cả."
                : "Nếu Vinhomes Resident không trả lời rõ ràng, hệ thống sẽ dừng lại và hỏi bạn — tuyệt đối không tự gửi lại."}
            </p>
            {reconnecting && <p className="answer__note">Đang kết nối lại…</p>}
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel__head">
          <h2>Lượt đặt đang canh</h2>
        </div>
        <dl className="kv">
          <div className="kv__row">
            <dt>Sân</dt>
            <dd>{name}</dd>
          </div>
          <div className="kv__row">
            <dt>Ngày chơi</dt>
            <dd>{viApiDate(job.booking_date)}</dd>
          </div>
          {job.candidates.length > 0 && (
            <>
              <div className="kv__row">
                <dt>Khung giờ</dt>
                <dd>
                  {job.candidates[0].slot_label}
                  {job.time_constraint_ids.length > 1 &&
                    ` · +${job.time_constraint_ids.length - 1} khung dự phòng`}
                </dd>
              </div>
              <div className="kv__row">
                <dt>Chọn sân</dt>
                <dd>
                  {job.place_mode === "auto"
                    ? `Tự động · ${job.candidates.length} lượt thử`
                    : job.candidates[0].place_name}
                </dd>
              </div>
            </>
          )}
          <div className="kv__row">
            <dt>Số vé</dt>
            <dd>{job.resident_ticket} vé cư dân</dd>
          </div>
          <div className="kv__row">
            <dt>Đã kiểm tra</dt>
            <dd>{job.attempt_count} lần</dd>
          </div>
        </dl>
      </div>
    </>
  );
}

function ManualReviewMode({ job, onResolve }: { job: BookingJob; onResolve: () => void }) {
  const { utilityName } = useRuntime();
  return (
    <>
      <div className="answer answer--attn" role="alert">
        <span className="answer__icon">
          <Icons.Question />
        </span>
        <h2 className="answer__title">Chưa rõ đặt được hay chưa</h2>
        <p className="answer__lede">
          Hệ thống đã gửi yêu cầu, nhưng Vinhomes Resident trả lời không rõ ràng. Có thể đã đặt được, có thể
          chưa.
        </p>
        <p className="answer__lede">
          Hệ thống đã <strong>chủ động dừng, không gửi lại</strong> — để bạn không bị đặt trùng và mất
          tiền hai lần.
        </p>

        <h3 className="t-h2" style={{ marginTop: 22 }}>
          Bạn làm giúp 3 việc này
        </h3>
        <ol className="checklist">
          <li>
            <b>1</b>
            <div>
              <strong>Mở app Vinhomes Resident trên điện thoại</strong>
            </div>
          </li>
          <li>
            <b>2</b>
            <div>
              <strong>Vào Lịch sử đặt tiện ích, tìm đúng lượt này</strong>
              <small>
                {utilityName(job.utility_id)} · {viApiDate(job.booking_date)} ·{" "}
                {job.resident_ticket} vé
              </small>
            </div>
          </li>
          <li>
            <b>3</b>
            <div>
              <strong>Quay lại đây và cho biết bạn thấy gì</strong>
            </div>
          </li>
        </ol>

        <button className="btn btn-lg btn-primary btn-block" onClick={onResolve} type="button">
          Tôi đã kiểm tra xong
        </button>
        <p className="answer__note">Chưa xong thì cứ để đấy — lượt này không tự chạy lại.</p>
      </div>

      <div className="lock-note">
        <strong>Tạm khoá đặt lượt mới</strong>
        Xong việc kiểm tra ở trên là mở lại ngay. Đây là chốt chặn chống đặt trùng.
      </div>
    </>
  );
}

function SucceededAnswer({ job }: { job: BookingJob }) {
  const { utilityName } = useRuntime();
  return (
    <div className="answer answer--ok" role="status">
      <span className="answer__icon">
        <Icons.Check />
      </span>
      <h2 className="answer__title">Đặt được rồi!</h2>
      <p className="answer__lede">
        {utilityName(job.utility_id)} · {viApiDate(job.booking_date)}
        <br />
        {job.resident_ticket} vé cư dân
      </p>
      <p className="answer__note">
        Xong lúc {shortStamp(job.created_at)} · sau {job.attempt_count} lần kiểm tra
      </p>
      <p className="answer__note">
        Vé đã nằm trong app Vinhomes Resident của bạn. Muốn huỷ, bạn mở tab "Vé của tôi".
      </p>
      <div className="answer__actions">
        <Link className="btn btn-lg btn-secondary" href="/booking">
          Hẹn lượt khác
        </Link>
      </div>
    </div>
  );
}

function FailedAnswer({ job }: { job: BookingJob }) {
  const { utilityName } = useRuntime();
  return (
    <div className="answer answer--bad">
      <span className="answer__icon">
        <Icons.Cross />
      </span>
      <h2 className="answer__title">Lần này không đặt được</h2>
      <p className="answer__lede">
        {utilityName(job.utility_id)}, {viApiDate(job.booking_date)} đã hết chỗ trước khi tới lượt
        mình. Sau {job.attempt_count} lần thử, hệ thống dừng lại.
      </p>
      <div className="suggestions">
        <strong>Bạn có thể thử</strong>
        <ul>
          <li>Chọn sân khác cùng khung giờ — thường ít người tranh hơn</li>
          <li>Đổi sang khung giờ liền trước hoặc liền sau</li>
          <li>Hẹn lại cho tuần sau ngay từ giờ</li>
        </ul>
      </div>
      <div className="answer__actions">
        <Link className="btn btn-lg btn-primary" href="/booking">
          Thử sân khác
        </Link>
        <Link className="btn btn-lg btn-secondary" href="/history">
          Xem hệ thống đã làm gì
        </Link>
      </div>
    </div>
  );
}

function FirstRun() {
  return (
    <div className="answer">
      <span className="answer__icon">
        <Icons.Today />
      </span>
      <h2 className="answer__title">Chưa có lượt đặt nào</h2>
      <p className="answer__lede">
        Mọi thứ đang yên. Không có gì đang chạy, không có yêu cầu nào được gửi đi.
      </p>
      <div className="answer__actions">
        <Link className="btn btn-lg btn-primary" href="/booking">
          Đặt sân đầu tiên
        </Link>
      </div>

      <h3 className="t-h2" style={{ marginTop: 26 }}>
        Ba bước, khoảng 1 phút
      </h3>
      <ol className="steps">
        <li>
          <b>1</b>
          <div>
            <strong>Chọn sân &amp; giờ muốn chơi</strong>
            <small>Danh sách lấy từ chính tài khoản Vinhomes Resident của bạn.</small>
          </div>
        </li>
        <li>
          <b>2</b>
          <div>
            <strong>Hẹn giờ — thường là 6h00 sáng</strong>
            <small>Đó là lúc sân "hot" vừa mở chỗ. Bạn không cần dậy sớm.</small>
          </div>
        </li>
        <li>
          <b>3</b>
          <div>
            <strong>Sáng ra mở máy là biết</strong>
            <small>Kết quả hiện ngay ở trang này, không phải đi tìm.</small>
          </div>
        </li>
      </ol>

      <div className="answer__actions">
        <Link className="btn btn-secondary" href="/explore">
          Xem sân nào còn chỗ trước đã
        </Link>
      </div>
    </div>
  );
}

function IdleAnswer() {
  return (
    <div className="answer">
      <span className="answer__icon">
        <Icons.Shield />
      </span>
      <h2 className="answer__title">Chưa hẹn lượt nào</h2>
      <p className="answer__lede">Không có yêu cầu nào đang được gửi tới Vinhomes Resident.</p>
      <div className="answer__actions">
        <Link className="btn btn-lg btn-primary" href="/booking">
          Hẹn lượt đặt mới
        </Link>
      </div>
    </div>
  );
}

export default function TodayPage() {
  const { activeJob, manualReviewJob, jobs, loading, nightWatch, utilityName } = useRuntime();
  const [resolveOpen, setResolveOpen] = useState(false);
  const [bookings, setBookings] = useState<VinhomesBooking[]>([]);
  const [bookingsError, setBookingsError] = useState<unknown>(null);
  const [bookingsReload, setBookingsReload] = useState(0);

  // Vé thật chỉ để thống kê; hỏng thì bảng vẫn hiện phần còn lại, nhưng phải nói rõ.
  useEffect(() => {
    let mounted = true;
    setBookingsError(null);
    api
      .vinhomesBookings()
      .then((items) => mounted && setBookings(items))
      .catch((caught) => mounted && setBookingsError(caught));
    return () => {
      mounted = false;
    };
  }, [bookingsReload]);

  const settled = jobs.find((job) =>
    ["succeeded", "failed", "cancelled"].includes(job.state),
  );
  const recent = jobs.slice(0, 3);

  let body;
  if (loading) {
    body = (
      <>
        <span aria-hidden="true" className="sk sk-answer" />
        <p className="t-sm" role="status">
          Đang tải trạng thái…
        </p>
      </>
    );
  } else if (manualReviewJob) {
    body = <ManualReviewMode job={manualReviewJob} onResolve={() => setResolveOpen(true)} />;
  } else if (activeJob) {
    body = <LiveAnswer job={activeJob} />;
  } else if (settled?.state === "succeeded") {
    body = <SucceededAnswer job={settled} />;
  } else if (settled?.state === "failed") {
    body = <FailedAnswer job={settled} />;
  } else if (jobs.length === 0) {
    body = <FirstRun />;
  } else {
    body = <IdleAnswer />;
  }

  return (
    <>
      <div className={nightWatch && !manualReviewJob ? "night stack" : "stack"}>
        <div className="page__title">
          <h1>{activeJob ? "Đêm nay" : "Bảng điều khiển"}</h1>
          {nightWatch && !manualReviewJob && (
            <p className="t-sm">Chế độ canh đêm · tự bật khi có lượt đang chạy</p>
          )}
        </div>

        {/* Màn rộng: câu trả lời bên trái, chỉ số và lịch sử gần đây bám bên phải. */}
        <div className="split">
          <div className="split__main">{body}</div>

          {!loading && jobs.length > 0 && (
            <aside className="split__aside">
              <div className="panel">
                <div className="panel__head">
                  <h2>Gần đây</h2>
                  <Link href="/history">Xem tất cả</Link>
                </div>
                {recent.map((job) => (
                  <div className="recent-row" key={job.id}>
                    <div className="recent-row__main">
                      <strong>{utilityName(job.utility_id)}</strong>
                      <small>{shortStamp(job.created_at)}</small>
                    </div>
                    <StatusBadge state={job.state} />
                  </div>
                ))}
              </div>
            </aside>
          )}
        </div>

        {!loading && <DashboardStats bookings={bookings} />}
        {bookingsError != null && (
          <ErrorNotice
            error={bookingsError}
            retry={() => setBookingsReload((current) => current + 1)}
            variant="inline"
          />
        )}
      </div>

      <ResolveDialog
        job={manualReviewJob}
        onClose={() => setResolveOpen(false)}
        open={resolveOpen}
      />
    </>
  );
}
