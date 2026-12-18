import { useEffect, useState } from "react";
import { Link } from "wouter";

import { api } from "../api";
import { ErrorNotice } from "../components/ErrorNotice";
import { EmptyState, Skeleton, StatusBadge } from "../components/Feedback";
import { ResolveDialog } from "../components/ResolveDialog";
import { STOPPED_BEFORE_REQUEST, stateCopy, stoppedAfterRequests } from "../copy";
import { Icons } from "../icons";
import { useRuntime } from "../RuntimeContext";
import type { BookingJob, LogEntry } from "../types";
import { clockOf, formatDateTime, shortStamp, viApiDate } from "../utils";

type Filter = "all" | "manual_review" | "succeeded" | "failed";

const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "Tất cả" },
  { value: "manual_review", label: "Cần kiểm tra" },
  { value: "succeeded", label: "Đặt được" },
  { value: "failed", label: "Không được" },
];

/** Vì sao lượt này kết thúc như vậy — một câu, tiếng Việt thường. */
function why(job: BookingJob): string {
  switch (job.state) {
    case "succeeded":
      return `Đặt được sau ${job.attempt_count} lần kiểm tra.`;
    case "failed":
      return `Hết chỗ trước khi tới lượt mình, sau ${job.attempt_count} lần thử.`;
    case "cancelled":
      return job.submission_count > 0 ? stoppedAfterRequests(job.submission_count) : STOPPED_BEFORE_REQUEST;
    case "manual_review":
      return "Vinhomes Resident trả lời không rõ. Bạn mở app kiểm tra xem đã có vé chưa.";
    default:
      return stateCopy(job.state).detail;
  }
}

/** Câu chuyện 3–5 mốc — thứ Bạn Hằng đọc; log gốc nằm trong accordion bên dưới. */
function story(job: BookingJob, utility: string) {
  const items: { text: string; meta: string; tone?: "danger" | "attn" }[] = [
    {
      text: `Bạn hẹn giờ lúc ${clockOf(job.created_at)}`,
      meta: `Chọn ${utility}, ${job.resident_ticket} vé`,
    },
    {
      text: "Đến giờ, hệ thống bắt đầu canh",
      meta: `${clockOf(job.scheduled_for)} · kiểm tra sân còn chỗ hay không`,
    },
  ];

  if (job.attempt_count > 1) {
    items.push({
      text: `Đã kiểm tra ${job.attempt_count} lần`,
      meta: "Thử lại theo khoảng đã đặt cho tới khi thấy chỗ",
    });
  }

  if (job.state === "succeeded") {
    items.push({
      text: "Tìm được chỗ — gửi yêu cầu đặt",
      meta: "Từ lúc này không dừng được",
      tone: "danger",
    });
    items.push({
      text: "Vinhomes Resident xác nhận — đặt được",
      meta: "Vé vào app Vinhomes Resident của bạn",
    });
  } else if (job.state === "failed") {
    items.push({
      text: "Hết lượt thử — hệ thống dừng lại",
      meta: job.message || "Không còn chỗ trống nào",
      tone: "danger",
    });
  } else if (job.state === "cancelled") {
    items.push({
      text: "Bạn dừng lượt này",
      meta:
        job.submission_count > 0
          ? `Đã gửi ${job.submission_count} yêu cầu, đều bị từ chối; không gửi thêm`
          : "Chưa gửi yêu cầu nào đi cả",
    });
  } else if (job.state === "manual_review") {
    items.push({
      text: "Đã gửi yêu cầu đặt",
      meta: "Từ lúc này không dừng được",
      tone: "danger",
    });
    items.push({
      text: "Vinhomes Resident trả lời không rõ — hệ thống chủ động dừng",
      meta: "Không gửi lại, để bạn không bị đặt trùng",
      tone: "attn",
    });
  }

  return items;
}

function JobDetail({ job, onResolve }: { job: BookingJob; onResolve: () => void }) {
  const { utilityName } = useRuntime();
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [logsLoading, setLogsLoading] = useState(true);
  const [logsError, setLogsError] = useState<unknown>(null);
  const name = utilityName(job.utility_id);

  function loadLogs() {
    setLogsLoading(true);
    setLogsError(null);
    return api
      .logs({ jobId: job.id, limit: 200 })
      .then(setLogs)
      // Không nuốt im lặng: đây chính là chỗ người kỹ thuật cần khi có sự cố.
      .catch(setLogsError)
      .finally(() => setLogsLoading(false));
  }

  useEffect(() => {
    let mounted = true;
    setLogsLoading(true);
    setLogsError(null);
    api
      .logs({ jobId: job.id, limit: 200 })
      .then((items) => mounted && setLogs(items))
      .catch((caught) => mounted && setLogsError(caught))
      .finally(() => mounted && setLogsLoading(false));
    return () => {
      mounted = false;
    };
  }, [job.id]);

  async function copyLog() {
    const text = logs
      .map((entry) => `${entry.timestamp} ${entry.level.toUpperCase()} ${entry.message}`)
      .join("\n");
    await navigator.clipboard?.writeText(text);
  }

  return (
    <>
      <div className="panel">
        <div className="panel__head">
          <h2>{name}</h2>
          <StatusBadge state={job.state} />
        </div>
        <p className="t-lg">{viApiDate(job.booking_date)}</p>
        <p className="t-sm">{job.resident_ticket} vé cư dân</p>
        <p style={{ marginTop: 10 }}>{why(job)}</p>

        {job.state === "manual_review" && (
          <button
            className="btn btn-lg btn-primary btn-block"
            onClick={onResolve}
            style={{ marginTop: 16 }}
            type="button"
          >
            Tôi đã kiểm tra xong
          </button>
        )}
      </div>

      <div className="panel">
        <div className="panel__head">
          <h2>Chuyện đã xảy ra</h2>
        </div>
        <ol className="story">
          {story(job, name).map((item, index) => (
            <li className={item.tone ? `is-${item.tone}` : ""} key={index}>
              <strong>{item.text}</strong>
              <small>{item.meta}</small>
            </li>
          ))}
        </ol>
      </div>

      <details className="tech panel">
        <summary>
          Chi tiết kỹ thuật
          <span className="t-sm">· {logs.length} dòng</span>
          <Icons.Chevron />
        </summary>
        {logsLoading ? (
          <Skeleton lines={4} />
        ) : logsError != null ? (
          <ErrorNotice error={logsError} retry={() => void loadLogs()} variant="inline" />
        ) : logs.length ? (
          <>
            <button className="btn btn-secondary" onClick={() => void copyLog()} type="button">
              Copy log
            </button>
            <div className="tech__log">
              {logs.map((entry) => (
                <div className={`lvl-${entry.level}`} key={entry.id ?? entry.timestamp}>
                  <time>{formatDateTime(entry.timestamp)}</time>
                  {entry.message}
                </div>
              ))}
            </div>
          </>
        ) : (
          <p className="t-sm">Chưa có dòng nhật ký nào cho lượt này.</p>
        )}
      </details>
    </>
  );
}

export default function HistoryPage() {
  const { jobs, loading, utilityName } = useRuntime();
  const [filter, setFilter] = useState<Filter>("all");
  const [openJobId, setOpenJobId] = useState<number | null>(null);
  const [resolveJob, setResolveJob] = useState<BookingJob | null>(null);

  const reviewCount = jobs.filter((job) => job.state === "manual_review").length;
  const successCount = jobs.filter((job) => job.state === "succeeded").length;
  const filtered = filter === "all" ? jobs : jobs.filter((job) => job.state === filter);
  const openJob = jobs.find((job) => job.id === openJobId) ?? null;

  if (openJob) {
    return (
      <div className="stack">
        <button className="btn btn-ghost" onClick={() => setOpenJobId(null)} type="button">
          <Icons.ArrowLeft />
          Tất cả lượt đặt
        </button>
        <div className="page__title">
          <h1>Lượt đặt {shortStamp(openJob.created_at)}</h1>
        </div>
        <JobDetail job={openJob} onResolve={() => setResolveJob(openJob)} />
        <ResolveDialog
          job={resolveJob}
          onClose={() => setResolveJob(null)}
          onDone={() => setOpenJobId(null)}
          open={resolveJob !== null}
        />
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="page__title">
        <h1>Lịch sử</h1>
        <p>
          {jobs.length} lượt · {successCount} đặt được
          {reviewCount > 0 ? ` · ${reviewCount} cần kiểm tra` : ""}
        </p>
      </div>

      <div aria-label="Lọc lịch sử" className="filter-rail">
        {FILTERS.map((item) => (
          <button
            className={filter === item.value ? "is-active" : ""}
            key={item.value}
            onClick={() => setFilter(item.value)}
            type="button"
          >
            {item.label}
            {item.value === "manual_review" && reviewCount > 0 ? ` · ${reviewCount}` : ""}
          </button>
        ))}
      </div>

      {loading ? (
        <Skeleton lines={6} />
      ) : filtered.length ? (
        <div className="card-list stack" style={{ gap: 10 }}>
          {filtered.map((job) => (
            <button
              className={`job-row${job.state === "manual_review" ? " is-attn" : ""}`}
              key={job.id}
              onClick={() => setOpenJobId(job.id)}
              type="button"
            >
              <span className="job-row__top">
                <span>
                  <strong>{utilityName(job.utility_id)}</strong>
                  <small>
                    {viApiDate(job.booking_date)} · {job.resident_ticket} vé
                  </small>
                </span>
                <StatusBadge state={job.state} />
              </span>
              <span className="job-row__why">{why(job)}</span>
              <span className="job-row__when">{shortStamp(job.created_at)}</span>
            </button>
          ))}
        </div>
      ) : jobs.length === 0 ? (
        <EmptyState
          action={
            <Link className="btn btn-primary" href="/booking">
              Đặt sân đầu tiên
            </Link>
          }
          description="Sau lượt đặt đầu tiên, mọi thứ hệ thống làm sẽ được ghi lại ở đây."
          title="Chưa có gì trong lịch sử"
        />
      ) : (
        <EmptyState
          action={
            <button className="btn btn-secondary" onClick={() => setFilter("all")} type="button">
              Xem tất cả {jobs.length} lượt
            </button>
          }
          description="Không có lượt nào ở nhóm này."
          title="Không có lượt nào"
        />
      )}
    </div>
  );
}
