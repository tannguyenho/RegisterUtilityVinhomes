import { FormEvent, useState } from "react";

import { Dialog } from "./Dialog";
import { useRuntime } from "../RuntimeContext";
import type { BookingJob } from "../types";
import { viApiDate } from "../utils";

type Choice = "booking_exists" | "no_booking" | "not_yet";

/**
 * "Bạn thấy gì trong app Vinhomes Resident?" — E4.
 * Công cụ chỉ ghi lại kết quả; nó không đặt hay hủy thêm bất cứ thứ gì.
 */
export function ResolveDialog({
  job,
  open,
  onClose,
  onDone,
}: {
  job: BookingJob | null;
  open: boolean;
  onClose: () => void;
  onDone?: () => void;
}) {
  const { resolve, utilityName } = useRuntime();
  const [choice, setChoice] = useState<Choice | "">("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function close() {
    setChoice("");
    setConfirmation("");
    setError("");
    onClose();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!job || !choice) return;
    if (choice === "not_yet") {
      close();
      return;
    }
    if (confirmation !== "RESOLVE") return;
    setBusy(true);
    setError("");
    try {
      await resolve(job.id, choice);
      onDone?.();
      close();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Chưa ghi lại được, bạn thử lại nhé.");
    } finally {
      setBusy(false);
    }
  }

  const needsConfirmation = choice === "booking_exists" || choice === "no_booking";

  return (
    <Dialog
      busy={busy}
      eyebrow="Chỉ ghi lại — không đặt gì thêm"
      onClose={close}
      onSubmit={submit}
      open={open && job !== null}
      title="Bạn thấy gì trong app Vinhomes Resident?"
    >
      <p className="dialog__copy">
        Chọn đúng điều bạn nhìn thấy. Chúng tôi chỉ ghi lại — không đặt hay hủy gì thêm.
      </p>

      {job && (
        <dl className="kv" style={{ marginBottom: 16 }}>
          <div className="kv__row">
            <dt>Sân</dt>
            <dd>{utilityName(job.utility_id)}</dd>
          </div>
          <div className="kv__row">
            <dt>Ngày chơi</dt>
            <dd>{viApiDate(job.booking_date)}</dd>
          </div>
        </dl>
      )}

      <div className="stack" style={{ gap: 10 }}>
        <label className={`radio-card${choice === "booking_exists" ? " is-selected" : ""}`}>
          <input
            checked={choice === "booking_exists"}
            name="resolution"
            onChange={() => setChoice("booking_exists")}
            type="radio"
          />
          <span>
            <strong>Có vé rồi — đặt được</strong>
            <small>Ghi lượt này là thành công.</small>
          </span>
        </label>
        <label className={`radio-card${choice === "no_booking" ? " is-selected" : ""}`}>
          <input
            checked={choice === "no_booking"}
            name="resolution"
            onChange={() => setChoice("no_booking")}
            type="radio"
          />
          <span>
            <strong>Không thấy vé nào</strong>
            <small>Ghi là không đặt được, mở lại việc đặt mới.</small>
          </span>
        </label>
        <label className={`radio-card${choice === "not_yet" ? " is-selected" : ""}`}>
          <input
            checked={choice === "not_yet"}
            name="resolution"
            onChange={() => setChoice("not_yet")}
            type="radio"
          />
          <span>
            <strong>Tôi chưa xem được</strong>
            <small>Để nguyên, nhắc tôi sau.</small>
          </span>
        </label>
      </div>

      {needsConfirmation && (
        <label className="field" style={{ marginTop: 16 }}>
          <span className="field__label">Gõ RESOLVE để xác nhận bạn đã tự kiểm tra</span>
          <input
            autoComplete="off"
            className="input"
            onChange={(event) => setConfirmation(event.target.value.toUpperCase())}
            placeholder="RESOLVE"
            value={confirmation}
          />
        </label>
      )}

      {error && (
        <p className="field__error" role="alert" style={{ marginTop: 12 }}>
          {error}
        </p>
      )}

      <div className="dialog__actions">
        <button className="btn btn-secondary" disabled={busy} onClick={close} type="button">
          Quay lại
        </button>
        <button
          className="btn btn-primary"
          disabled={busy || !choice || (needsConfirmation && confirmation !== "RESOLVE")}
          type="submit"
        >
          {busy && <span aria-hidden="true" className="spinner" />}
          {busy ? "Đang ghi…" : "Ghi lại kết quả"}
        </button>
      </div>
    </Dialog>
  );
}
