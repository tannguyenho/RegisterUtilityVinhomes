import { Link } from "wouter";

export default function NotFoundPage() {
  return (
    <main className="login">
      <div className="login__inner">
        <p className="t-label mono">404</p>
        <h1 className="t-h1">Không có trang này</h1>
        <p className="t-lg t-muted">
          Có thể đường dẫn đã cũ. Bạn về bảng điều khiển để xem lượt đặt của mình nhé.
        </p>
        <Link className="btn btn-lg btn-primary" href="/dashboard">
          Về bảng điều khiển
        </Link>
      </div>
    </main>
  );
}
