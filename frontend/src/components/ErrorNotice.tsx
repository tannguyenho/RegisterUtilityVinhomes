import { useState } from "react";
import { Link } from "wouter";

import { describeError, technicalLine } from "../errors";
import { Icons } from "../icons";

/**
 * Một chỗ duy nhất để hiện lỗi máy chủ.
 * Người dùng thường đọc câu tiếng Việt + việc nên làm;
 * người kỹ thuật mở "Chi tiết kỹ thuật" xem nguyên văn máy chủ trả về.
 */
export function ErrorNotice({
  error,
  retry,
  variant = "block",
}: {
  error: unknown;
  retry?: () => void;
  /** "block" cho khối lỗi chiếm chỗ, "inline" cho lỗi cạnh form. */
  variant?: "block" | "inline";
}) {
  const [copied, setCopied] = useState(false);
  if (!error) return null;

  const view = describeError(error);
  const technical = technicalLine(error);

  async function copyTechnical() {
    try {
      await navigator.clipboard.writeText(technical);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className={`alert alert--bad${variant === "block" ? " alert--block" : ""}`} role="alert">
      <Icons.Warning />
      <div className="alert__body">
        <strong className={variant === "block" ? "t-h2" : undefined}>{view.title}</strong>
        <p>{view.hint}</p>

        <div className="row" style={{ marginTop: 12 }}>
          {view.retryable && retry && (
            <button className="btn btn-secondary" onClick={retry} type="button">
              Thử lại
            </button>
          )}
          {view.needsLogin && (
            <Link className="btn btn-secondary" href="/login">
              Đăng nhập lại
            </Link>
          )}
        </div>

        <details className="tech" style={{ marginTop: 10 }}>
          <summary>
            Chi tiết kỹ thuật
            <Icons.Chevron />
          </summary>
          <div className="tech__log">
            <div>{technical}</div>
          </div>
          <button
            className="btn btn-secondary"
            onClick={() => void copyTechnical()}
            style={{ marginTop: 10 }}
            type="button"
          >
            {copied ? "Đã copy" : "Copy chi tiết"}
          </button>
        </details>
      </div>
    </div>
  );
}
