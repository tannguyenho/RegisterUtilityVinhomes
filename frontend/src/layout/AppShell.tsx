import { ReactNode, useState } from "react";
import { Link, useLocation } from "wouter";

import { useAuth } from "../AuthContext";
import { AccountDialog } from "../components/AccountDialog";
import { ErrorNotice } from "../components/ErrorNotice";
import {
  isStoppable,
  PRODUCT_NAME,
  stateCopy,
  UNOFFICIAL_NOTICE,
  USER_RESPONSIBILITY_NOTICE,
} from "../copy";
import { Icons } from "../icons";
import { useRuntime } from "../RuntimeContext";
import { useTheme } from "../ThemeContext";
import { formatDuration, initialOf, viApiDate } from "../utils";

const NAVIGATION = [
  { to: "/dashboard", label: "Bảng điều khiển", icon: Icons.Today },
  { to: "/booking", label: "Đặt sân", icon: Icons.Calendar },
  { to: "/explore", label: "Khám phá", icon: Icons.Explore },
  { to: "/tickets", label: "Vé của tôi", icon: Icons.Ticket },
  { to: "/history", label: "Lịch sử", icon: Icons.History },
];

/** Còn bao lâu tới giờ canh; sau giờ canh thì đếm lên. */
export function jobClock(scheduledFor: string, now: number) {
  const target = new Date(scheduledFor).getTime();
  if (Number.isNaN(target)) return { label: "CÒN", value: "--:--:--", started: false };
  if (now < target) {
    return { label: "CÒN", value: formatDuration(target - now), started: false };
  }
  return { label: "ĐÃ CANH", value: formatDuration(now - target), started: true };
}

function NavLinks({ badgeCount }: { badgeCount: number }) {
  const [location] = useLocation();
  return (
    <>
      {NAVIGATION.map(({ to, label, icon: Icon }) => {
        const active = location === to;
        return (
          <Link
            aria-current={active ? "page" : undefined}
            className={active ? "nav-item is-active" : "nav-item"}
            href={to}
            key={to}
          >
            <Icon />
            <span>{label}</span>
            {to === "/history" && badgeCount > 0 && (
              <b className="nav-item__badge">
                {badgeCount}
                <span className="visually-hidden">việc cần bạn kiểm tra</span>
              </b>
            )}
          </Link>
        );
      })}
    </>
  );
}

export default function AppShell({ children }: { children: ReactNode }) {
  const { auth, logout } = useAuth();
  const { activeJob, manualReviewJob, cancel, now, utilityName, error, dismissError, refresh } =
    useRuntime();
  const [location, navigate] = useLocation();
  const [accountOpen, setAccountOpen] = useState(false);
  const { theme, toggle: toggleTheme } = useTheme();

  const reviewCount = manualReviewJob ? 1 : 0;
  const clock = activeJob ? jobClock(activeJob.scheduled_for, now) : null;
  const copy = activeJob ? stateCopy(activeJob.state) : null;
  const canStop = activeJob ? isStoppable(activeJob.state) : false;
  // Trên màn Hôm nay chính khối trả lời đã là đồng hồ — không lặp lại thanh trạng thái.
  const showStatusBar = Boolean(activeJob) && location !== "/dashboard";

  async function signOut() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">
        Bỏ qua điều hướng
      </a>

      <aside className="shell__sidebar">
        <Link className="brand" href="/dashboard">
          <span aria-hidden="true" className="brand__mark" />
          {PRODUCT_NAME}
        </Link>
        <nav aria-label="Điều hướng chính" className="sidebar__nav">
          <NavLinks badgeCount={reviewCount} />
        </nav>

        {activeJob && clock && copy ? (
          <div className="sidebar__live">
            <div className="row" style={{ gap: 8 }}>
              <span aria-hidden="true" className="statusbar__dot" />
              <span style={{ color: "var(--lamp)", fontWeight: 600, fontSize: "var(--fs-sm)" }}>
                {copy.label}
              </span>
            </div>
            <div style={{ marginTop: 8, fontWeight: 600 }}>{utilityName(activeJob.utility_id)}</div>
            <div className="t-sm" style={{ color: "var(--night-ink-3)" }}>
              {viApiDate(activeJob.booking_date)}
            </div>
            <span className="mono">{clock.value}</span>
            <div className="t-sm" style={{ color: "var(--night-ink-3)" }}>
              {clock.started ? `lần kiểm tra ${activeJob.attempt_count}` : "tới giờ canh"}
            </div>
            <button
              className="btn btn-block btn-night"
              disabled={!canStop}
              onClick={() => void cancel(activeJob.id)}
              style={{ marginTop: 12 }}
              type="button"
            >
              {canStop ? "Dừng" : "Không dừng được"}
            </button>
          </div>
        ) : (
          <div className="sidebar__safe">
            <strong style={{ color: "var(--brand-press)" }}>An toàn</strong>
            <div>Không có lượt nào đang chạy. Chưa có gì được gửi tới Vinhomes Resident.</div>
          </div>
        )}

        <div className="sidebar__foot">
          <div className="row" style={{ gap: 8, marginBottom: 10 }}>
          <button
            aria-label={theme === "dark" ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
            aria-pressed={theme === "dark"}
            className="theme-toggle"
            onClick={(event) => {
              const box = event.currentTarget.getBoundingClientRect();
              toggleTheme({ x: box.left + box.width / 2, y: box.top + box.height / 2 });
            }}
            type="button"
          >
            {theme === "dark" ? <Icons.Sun /> : <Icons.Moon />}
          </button>
            <span className="t-sm">{theme === "dark" ? "Giao diện tối" : "Giao diện sáng"}</span>
          </div>
          <button className="profile-card" onClick={() => setAccountOpen(true)} type="button">
            <span aria-hidden="true" className="avatar">
              {initialOf(auth?.account_label)}
            </span>
            <span className="profile-card__body">
              <strong>{auth?.account_label || "Cư dân"}</strong>
              <small>Xem thông tin tài khoản</small>
            </span>
            <Icons.Chevron />
          </button>
        </div>
      </aside>

      <div className="shell__main">
        <header className="topbar">
          <Link className="brand" href="/dashboard">
            <span aria-hidden="true" className="brand__mark" />
            {PRODUCT_NAME}
          </Link>
          <span className="topbar__spacer" />
          <button
            aria-label={theme === "dark" ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
            aria-pressed={theme === "dark"}
            className="theme-toggle"
            onClick={(event) => {
              const box = event.currentTarget.getBoundingClientRect();
              toggleTheme({ x: box.left + box.width / 2, y: box.top + box.height / 2 });
            }}
            type="button"
          >
            {theme === "dark" ? <Icons.Sun /> : <Icons.Moon />}
          </button>
          <button
            aria-label={`Hồ sơ của ${auth?.account_label || "cư dân"}`}
            className="avatar"
            onClick={() => setAccountOpen(true)}
            type="button"
          >
            {initialOf(auth?.account_label)}
          </button>
        </header>

        {showStatusBar && activeJob && clock && copy && (
          <div
            className={`statusbar${canStop ? "" : " statusbar--still"}`}
            role="status"
            aria-live="off"
          >
            <span aria-hidden="true" className="statusbar__dot" />
            <div className="statusbar__body">
              <span className="statusbar__title">
                {copy.label} {utilityName(activeJob.utility_id)}
              </span>
              <span className="statusbar__meta">
                {clock.started
                  ? `${clock.value} · lần kiểm tra ${activeJob.attempt_count}`
                  : `còn ${clock.value}`}
              </span>
            </div>
            <button
              className="statusbar__stop"
              disabled={!canStop}
              onClick={() => void cancel(activeJob.id)}
              type="button"
            >
              {canStop ? "Dừng" : "Không dừng được"}
            </button>
          </div>
        )}

        <main className="page" id="main-content">
          {/* Lỗi của vòng poll nền: hiện ở mọi trang, kèm nguyên văn máy chủ. */}
          {error != null && (
            <ErrorNotice
              error={error}
              retry={() => {
                dismissError();
                void refresh();
              }}
              variant="inline"
            />
          )}
          {children}
        </main>

        <footer className="app-footer">
          <div className="app-footer__inner">
            <p className="app-footer__notice">
              <strong>{PRODUCT_NAME}</strong>
              <span>{UNOFFICIAL_NOTICE}</span>
              <span>{USER_RESPONSIBILITY_NOTICE}</span>
            </p>
            <div className="app-footer__meta">
              <span>© {new Date().getFullYear()} {PRODUCT_NAME}</span>
            </div>
          </div>
        </footer>

        <nav aria-label="Điều hướng chính" className="bottom-nav">
          <NavLinks badgeCount={reviewCount} />
        </nav>
      </div>

      <AccountDialog
        onClose={() => setAccountOpen(false)}
        onSignOut={() => void signOut()}
        open={accountOpen}
      />
    </div>
  );
}
