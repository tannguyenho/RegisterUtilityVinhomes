import { useAuth } from "../AuthContext";
import { Dialog } from "./Dialog";
import { Icons } from "../icons";
import { formatDateTime, initialOf } from "../utils";

/** Phiên trình duyệt có tuổi thọ tuyệt đối 7 ngày (xem backend/auth.py). */
const SESSION_DAYS = 7;

function daysLeft(lastLoginAt: string | null | undefined): string {
  if (!lastLoginAt) return "Không rõ";
  const started = new Date(lastLoginAt).getTime();
  if (Number.isNaN(started)) return "Không rõ";
  const expires = started + SESSION_DAYS * 24 * 60 * 60 * 1000;
  const remaining = Math.ceil((expires - Date.now()) / (24 * 60 * 60 * 1000));
  if (remaining <= 0) return "Sắp hết hạn";
  return `Còn hiệu lực ${remaining} ngày`;
}

/** Hồ sơ & bảo mật — trả lời "công cụ đang giữ gì của tôi?". */
export function AccountDialog({
  open,
  onClose,
  onSignOut,
}: {
  open: boolean;
  onClose: () => void;
  onSignOut: () => void;
}) {
  const { auth } = useAuth();

  return (
    <Dialog eyebrow="Hồ sơ & bảo mật" onClose={onClose} open={open} title="Tài khoản của bạn">
      <div className="row" style={{ marginBottom: 16 }}>
        <span aria-hidden="true" className="avatar" style={{ width: 44, height: 44 }}>
          {initialOf(auth?.account_label)}
        </span>
        <div style={{ minWidth: 0 }}>
          <strong className="t-h3">{auth?.account_label || "Cư dân"}</strong>
          <p className="t-sm">Tài khoản Vinhomes Resident đang kết nối</p>
        </div>
      </div>

      <dl className="kv">
        <div className="kv__row">
          <dt>Phiên đăng nhập</dt>
          <dd>{daysLeft(auth?.last_login_at)}</dd>
        </div>
        <div className="kv__row">
          <dt>Đăng nhập lúc</dt>
          <dd>{formatDateTime(auth?.last_login_at)}</dd>
        </div>
        <div className="kv__row">
          <dt>Mật khẩu</dt>
          <dd>
            <span aria-hidden="true">************</span>
            {/* Trình đọc màn hình đọc 12 dấu sao là vô nghĩa — cho nó câu thật. */}
            <span className="visually-hidden">Không lưu ở đâu cả</span>
          </dd>
        </div>
        <div className="kv__row">
          <dt>Múi giờ</dt>
          <dd>Việt Nam (UTC+7) · cố định</dd>
        </div>
      </dl>

      <div className="security-note" style={{ marginTop: 16 }}>
        <Icons.Shield />
        <div>
          <strong>Công cụ giữ gì của bạn</strong>
          <p>
            Mật khẩu không được lưu lại. Trình duyệt chỉ nhận một cookie bảo mật (HttpOnly); mã truy
            cập Vinhomes Resident được mã hoá trước khi lưu và không bao giờ gửi xuống trình duyệt.
          </p>
        </div>
      </div>

      <div className="dialog__actions">
        <button className="btn btn-secondary" onClick={onClose} type="button">
          Đóng
        </button>
        <button className="btn btn-danger" onClick={onSignOut} type="button">
          Đăng xuất
        </button>
      </div>
      <p className="t-sm" style={{ marginTop: 10, textAlign: "center" }}>
        Đăng xuất không huỷ lượt đã hẹn — máy chủ vẫn chạy đúng giờ.
      </p>
    </Dialog>
  );
}
