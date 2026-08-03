import { FormEvent, useEffect, useState } from "react";

import { api } from "../api";
import { Dialog } from "../components/Dialog";
import { ErrorNotice } from "../components/ErrorNotice";
import { Alert, EmptyState, Skeleton, Toast } from "../components/Feedback";
import { Icons } from "../icons";
import type { VinhomesBooking } from "../types";
import { useRuntime } from "../RuntimeContext";
import { vnClock, vnDate } from "../utils";

type Filter = "all" | "active" | "cancelled";

const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "Tất cả" },
  { value: "active", label: "Còn hiệu lực" },
  { value: "cancelled", label: "Đã huỷ" },
];

/** Vinhomes Resident trả về mã trạng thái thô; chỉ dịch những mã đã quan sát được. */
function statusView(booking: VinhomesBooking) {
  if (booking.status === "R") {
    return { label: "Còn hiệu lực", tone: "ok" as const, Icon: Icons.Check };
  }
  if (booking.status === "C") {
    return { label: "Đã huỷ", tone: "neutral" as const, Icon: Icons.Square };
  }
  return {
    label: booking.status ? `Trạng thái ${booking.status}` : "Không rõ trạng thái",
    tone: "neutral" as const,
    Icon: Icons.Question,
  };
}

function slotOf(booking: VinhomesBooking): string {
  if (!booking.start_at) return "Không rõ giờ";
  const start = vnClock(booking.start_at);
  const end = booking.end_at ? vnClock(booking.end_at) : "";
  return end ? `${start} – ${end}` : start;
}

export default function TicketsPage() {
  const { jobs } = useRuntime();
  const [bookings, setBookings] = useState<VinhomesBooking[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [target, setTarget] = useState<VinhomesBooking | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState("");

  function load() {
    setLoading(true);
    setError(null);
    return api
      .vinhomesBookings()
      .then(setBookings)
      .catch(setError)
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    void load();
  }, []);

  async function cancel(event: FormEvent) {
    event.preventDefault();
    if (!target || confirmation !== "CANCEL") return;
    setBusy(true);
    setError(null);
    try {
      const next = await api.cancelVinhomesBooking(target.id);
      // Danh sách rỗng nghĩa là huỷ xong nhưng đọc lại hỏng — tải lại cho chắc.
      if (next.length) setBookings(next);
      else await load();
      setToast("Đã gửi yêu cầu huỷ. Vé sẽ biến mất khỏi app Vinhomes Resident trong ít phút.");
      setTarget(null);
      setConfirmation("");
    } catch (caught) {
      setError(caught);
      setTarget(null);
    } finally {
      setBusy(false);
    }
  }

  const filtered = bookings.filter((booking) => {
    if (filter === "active") return booking.status === "R";
    if (filter === "cancelled") return booking.status === "C";
    return true;
  });
  const activeCount = bookings.filter((booking) => booking.status === "R").length;

  // Công cụ báo "đặt được" dựa trên phản hồi lúc gửi; Vinhomes Resident không trả về mã vé.
  // Danh sách này mới là sự thật — nếu lệch, phải nói ra thay vì để người dùng đoán.
  const newestBooked = bookings.reduce(
    (latest, booking) => Math.max(latest, booking.booked_at ? Date.parse(booking.booked_at) : 0),
    0,
  );
  // Chỉ xét lượt trong 24 giờ qua: lượt cũ đã rơi khỏi trang đầu của lịch sử
  // thì vắng mặt là chuyện bình thường, không phải dấu hiệu sai.
  const dayAgo = Date.now() - 24 * 60 * 60 * 1000;
  const unseenSuccess = jobs.find((job) => {
    const at = Date.parse(job.created_at);
    return job.state === "succeeded" && at > dayAgo && at > newestBooked;
  });

  return (
    <div className="stack">
      <div className="page__title">
        <h1>Vé của tôi</h1>
        <p>Lịch sử đặt thật đọc thẳng từ tài khoản Vinhomes Resident của bạn.</p>
      </div>

      <div className="row">
        <div aria-label="Lọc vé" className="filter-rail" style={{ flex: 1 }}>
          {FILTERS.map((item) => (
            <button
              className={filter === item.value ? "is-active" : ""}
              key={item.value}
              onClick={() => setFilter(item.value)}
              type="button"
            >
              {item.label}
              {item.value === "active" && activeCount > 0 ? ` · ${activeCount}` : ""}
            </button>
          ))}
        </div>
        <button className="btn btn-secondary" disabled={loading} onClick={() => void load()} type="button">
          {loading ? <span aria-hidden="true" className="spinner" /> : <Icons.Refresh />}
          Làm mới
        </button>
      </div>

      {error != null && <ErrorNotice error={error} retry={() => void load()} />}

      {!loading && error == null && unseenSuccess && (
        <Alert role="status" title="Có lượt vừa báo đặt được nhưng chưa thấy vé ở đây" tone="attn">
          Vinhomes Resident thường mất vài phút mới hiện vé mới. Bạn bấm Làm mới sau ít phút. Nếu vẫn không
          thấy, mở app Vinhomes Resident kiểm tra — công cụ chỉ đọc lại đúng những gì Vinhomes Resident trả về, và
          không tự đặt lại lần nữa.
        </Alert>
      )}

      {loading ? (
        <Skeleton lines={6} />
      ) : filtered.length ? (
        <div className="card-list stack" style={{ gap: 10 }}>
          {filtered.map((booking) => {
            const view = statusView(booking);
            return (
              <article className="job-row" key={booking.id} style={{ cursor: "default" }}>
                <div className="job-row__top">
                  <div>
                    <strong>{booking.name}</strong>
                    <small>{booking.place || "Không rõ vị trí"}</small>
                  </div>
                  <span className={`badge badge--${view.tone}`}>
                    <view.Icon />
                    {view.label}
                  </span>
                </div>

                <div className="job-row__why">
                  {vnDate(booking.start_at)} · {slotOf(booking)}
                </div>

                {booking.status === "C" && booking.refund_success !== null && (
                  <div className="t-sm">
                    {booking.refund_success
                      ? "Vinhomes Resident ghi nhận đã hoàn phí."
                      : "Vinhomes Resident chưa ghi nhận hoàn phí cho lượt này."}
                  </div>
                )}

                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className="job-row__when">
                    Đặt lúc {vnClock(booking.booked_at)} {vnDate(booking.booked_at)}
                  </span>
                  {booking.cancellable && (
                    <button
                      className="btn btn-danger"
                      onClick={() => {
                        setTarget(booking);
                        setConfirmation("");
                      }}
                      type="button"
                    >
                      Huỷ vé này
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      ) : bookings.length === 0 ? (
        <EmptyState
          description="Khi bạn có vé tiện ích trong app Vinhomes Resident, chúng sẽ hiện ở đây."
          title="Chưa có vé nào"
        />
      ) : (
        <EmptyState
          action={
            <button className="btn btn-secondary" onClick={() => setFilter("all")} type="button">
              Xem tất cả {bookings.length} vé
            </button>
          }
          description="Không có vé nào ở nhóm này."
          title="Không có vé nào"
        />
      )}

      <p className="t-sm">
        Trang này đọc và huỷ vé <strong>thật</strong> trong tài khoản Vinhomes Resident của bạn. Huỷ xong thì
        công cụ không đặt lại hộ — bạn phải hẹn lượt mới.
      </p>

      <Dialog
        busy={busy}
        danger
        eyebrow="Huỷ vé thật · không hoàn tác"
        onClose={() => setTarget(null)}
        onSubmit={cancel}
        open={target !== null}
        title="Huỷ vé này ở Vinhomes Resident?"
      >
        <p className="dialog__copy">
          Yêu cầu huỷ sẽ được gửi thẳng tới Vinhomes Resident bằng tài khoản của bạn. Công cụ không đặt lại
          hộ, và không lấy lại được vé sau khi huỷ.
        </p>

        {target && (
          <dl className="kv">
            <div className="kv__row">
              <dt>Tiện ích</dt>
              <dd>{target.name}</dd>
            </div>
            <div className="kv__row">
              <dt>Vị trí</dt>
              <dd>{target.place || "—"}</dd>
            </div>
            <div className="kv__row">
              <dt>Ngày chơi</dt>
              <dd>{vnDate(target.start_at)}</dd>
            </div>
            <div className="kv__row">
              <dt>Khung giờ</dt>
              <dd>{slotOf(target)}</dd>
            </div>
          </dl>
        )}

        <p className="t-sm" style={{ marginTop: 12 }}>
          Nếu Vinhomes Resident trả lời không rõ ràng, hệ thống dừng lại và báo cho bạn — nó không bao giờ tự
          gửi lại, để tránh huỷ nhầm hai lần.
        </p>

        <label className="field" style={{ marginTop: 16 }}>
          <span className="field__label">Gõ CANCEL để xác nhận bạn đã đọc</span>
          <input
            autoComplete="off"
            className="input"
            onChange={(event) => setConfirmation(event.target.value.toUpperCase())}
            placeholder="CANCEL"
            value={confirmation}
          />
        </label>

        <div className="dialog__actions">
          <button className="btn btn-secondary" disabled={busy} onClick={() => setTarget(null)} type="button">
            Giữ vé lại
          </button>
          <button className="btn btn-danger" disabled={confirmation !== "CANCEL" || busy} type="submit">
            {busy && <span aria-hidden="true" className="spinner" />}
            {busy ? "Đang gửi…" : "Huỷ vé"}
          </button>
        </div>
      </Dialog>

      {toast && <Toast message={toast} onClose={() => setToast("")} />}
    </div>
  );
}
