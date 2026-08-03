import type { ReactNode } from "react";

import { PRODUCT_NAME, stateCopy } from "../copy";
import { Icons, STATE_ICON } from "../icons";

export function PageLoader({ label = "Đang mở lại phiên của bạn…" }: { label?: string }) {
  return (
    <div className="page-loader" role="status">
      <div className="page-loader__ring" aria-hidden="true" />
      <p className="t-lg">{label}</p>
    </div>
  );
}

/** Khung giữ đúng chiều cao thật để polling không làm nhảy layout. */
export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="sk-stack" aria-hidden="true">
      {Array.from({ length: lines }).map((_, index) => (
        <span className="sk" key={index} style={{ width: `${100 - index * 9}%` }} />
      ))}
    </div>
  );
}

export function SkeletonCards({ count = 4 }: { count?: number }) {
  return (
    <div className="choice-grid" aria-hidden="true">
      {Array.from({ length: count }).map((_, index) => (
        <span className="sk sk-card" key={index} />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty__mark" aria-hidden="true">
        <Icons.Explore />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

/**
 * Badge trạng thái — icon riêng về hình dạng + chữ riêng.
 * Không có thông tin nào chỉ truyền tải bằng màu.
 */
export function StatusBadge({ state }: { state: string }) {
  const copy = stateCopy(state);
  const Icon = STATE_ICON[state as keyof typeof STATE_ICON] ?? Icons.Clock;
  return (
    <span
      className={`badge badge--${copy.tone}${copy.filled ? " badge--filled" : ""}`}
      title={copy.detail}
    >
      <Icon />
      {copy.label}
    </span>
  );
}

export function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div className="toast" role="status">
      <span>{message}</span>
      <button onClick={onClose} type="button">
        Đóng
      </button>
    </div>
  );
}

export function Alert({
  tone,
  title,
  children,
  action,
  role,
}: {
  tone: "ok" | "attn" | "info" | "bad";
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  role?: "status" | "alert";
}) {
  const Icon = tone === "ok" ? Icons.Check : tone === "info" ? Icons.Clock : Icons.Warning;
  return (
    <div className={`alert alert--${tone}`} role={role}>
      <Icon />
      <div className="alert__body">
        <strong>{title}</strong>
        {children && <p>{children}</p>}
      </div>
      {action}
    </div>
  );
}
