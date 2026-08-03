import { FormEvent, ReactNode, useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";

import { Icons } from "../icons";

/**
 * Bottom-sheet ≤767px, hộp giữa ≥768px.
 * Bẫy focus, focus đầu vào tiêu đề, Esc đóng — trừ khi đang gửi (busy).
 */
export function Dialog({
  open,
  title,
  eyebrow,
  danger = false,
  children,
  onClose,
  onSubmit,
  busy = false,
}: {
  open: boolean;
  title: string;
  eyebrow: string;
  danger?: boolean;
  children: ReactNode;
  onClose: () => void;
  onSubmit?: (event: FormEvent) => void;
  busy?: boolean;
}) {
  const titleId = useId();
  const titleRef = useRef<HTMLHeadingElement>(null);
  const cardRef = useRef<HTMLFormElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    previousFocus.current = document.activeElement as HTMLElement | null;
    const focusTimer = window.setTimeout(() => titleRef.current?.focus(), 0);

    function keydown(event: KeyboardEvent) {
      // Khoá Esc khi đang gửi: khoảnh khắc này không được phép thoát bằng nhầm phím.
      if (event.key === "Escape" && !busy) onClose();
      if (event.key !== "Tab" || !cardRef.current) return;
      const focusable = Array.from(
        cardRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
        ),
      );
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", keydown);
    document.body.classList.add("modal-open");
    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener("keydown", keydown);
      document.body.classList.remove("modal-open");
      previousFocus.current?.focus();
    };
  }, [open, busy, onClose]);

  if (!open) return null;

  // Portal ra body: page wrapper có animation nên sẽ giam overlay trong stacking context.
  return createPortal(
    <div className="dialog-backdrop" role="presentation">
      <form
        aria-labelledby={titleId}
        aria-modal="true"
        className="dialog"
        onSubmit={onSubmit || ((event) => event.preventDefault())}
        ref={cardRef}
        role="dialog"
      >
        <div className="dialog__head">
          <div>
            <span className={`dialog__eyebrow${danger ? "" : " dialog__eyebrow--calm"}`}>
              {eyebrow}
            </span>
            <h2 className="t-h1" id={titleId} ref={titleRef} tabIndex={-1}>
              {title}
            </h2>
          </div>
          <button
            aria-label="Đóng"
            className="dialog__close"
            disabled={busy}
            onClick={onClose}
            type="button"
          >
            <Icons.Close />
          </button>
        </div>
        {children}
      </form>
    </div>,
    document.body,
  );
}
