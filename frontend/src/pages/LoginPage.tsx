import { FormEvent, useState } from "react";
import { Redirect, useLocation } from "wouter";

import { useAuth } from "../AuthContext";
import { ErrorNotice } from "../components/ErrorNotice";
import { PageLoader } from "../components/Feedback";
import {
  PRODUCT_NAME,
  UNOFFICIAL_NOTICE,
  USER_RESPONSIBILITY_NOTICE,
} from "../copy";
import { Icons } from "../icons";

const ALLOWED_RETURN = ["/dashboard", "/booking", "/explore", "/tickets", "/history"];

export default function LoginPage() {
  const { auth, loading, login, serviceUnavailable, error: authError } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [, navigate] = useLocation();

  if (loading) return <PageLoader />;
  if (auth?.authenticated) return <Redirect replace to="/dashboard" />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(username, password);
      const search = new URLSearchParams(window.location.search);
      const returnTo = search.get("returnTo");
      const target = returnTo?.split("?", 1)[0];
      navigate(target && ALLOWED_RETURN.includes(target) ? returnTo! : "/dashboard", {
        replace: true,
      });
    } catch (caught) {
      // Lỗi mật khẩu và lỗi máy chủ được ErrorNotice tách ra thành hai câu khác nhau.
      setError(caught);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login">
      <div className="login__inner">
        <div className="brand">
          <span aria-hidden="true" className="brand__mark" />
          {PRODUCT_NAME}
        </div>

        <h1 className="login__promise">
          Bạn cứ ngủ.
          <br />
          Đúng 6h sáng, chúng tôi đặt sân giúp bạn.
        </h1>

        <ol className="login__how">
          <li>
            <b>1</b>
            Chọn trước sân và khung giờ bạn muốn
          </li>
          <li>
            <b>2</b>
            Đặt giờ hẹn — thường là 6h00 sáng
          </li>
          <li>
            <b>3</b>
            Sáng ra mở máy, biết ngay đặt được hay chưa
          </li>
        </ol>

        <form className="login__card" onSubmit={submit}>
          <div>
            <h2 className="t-h2">Đăng nhập bằng tài khoản Vinhomes Resident</h2>
            <p className="t-sm">Chính tài khoản bạn dùng trên app Vinhomes Resident.</p>
          </div>

          {error != null && <ErrorNotice error={error} variant="inline" />}
          {error == null && serviceUnavailable && (
            <ErrorNotice error={authError} variant="inline" />
          )}

          <label className="field">
            <span className="field__label">Số điện thoại hoặc email</span>
            <input
              aria-invalid={error != null}
              autoComplete="username"
              className="input"
              onChange={(event) => setUsername(event.target.value)}
              placeholder="0912 345 678"
              readOnly={submitting}
              required
              value={username}
            />
          </label>

          <label className="field">
            <span className="field__label">Mật khẩu Vinhomes Resident</span>
            <span className="input-wrap">
              <input
                aria-invalid={error != null}
                autoComplete="current-password"
                className="input"
                onChange={(event) => setPassword(event.target.value)}
                readOnly={submitting}
                required
                type={showPassword ? "text" : "password"}
                value={password}
              />
              <button
                className="input-action"
                onClick={() => setShowPassword((current) => !current)}
                type="button"
              >
                {showPassword ? "Ẩn" : "Hiện"}
              </button>
            </span>
          </label>

          {/* Khối bảo mật đặt ngay TRÊN nút — đúng lúc người dùng đang do dự. */}
          <div className="security-note">
            <Icons.Shield />
            <div>
              <strong>Mật khẩu của bạn được giữ an toàn</strong>
              <p>
                Mật khẩu không được lưu lại. Phiên đăng nhập nằm ở máy chủ, trình duyệt chỉ nhận một
                cookie bảo mật (HttpOnly). Mã truy cập được mã hoá.
              </p>
            </div>
          </div>

          <button className="btn btn-lg btn-primary btn-block" disabled={submitting} type="submit">
            {submitting && <span aria-hidden="true" className="spinner" />}
            {submitting ? "Đang kết nối tới Vinhomes Resident…" : "Đăng nhập"}
          </button>
          {submitting && <p className="t-sm">Việc này mất khoảng 3–5 giây.</p>}
        </form>

        <p className="login__disclaimer">
          <strong>{UNOFFICIAL_NOTICE}</strong> {USER_RESPONSIBILITY_NOTICE}
        </p>
      </div>
    </main>
  );
}
