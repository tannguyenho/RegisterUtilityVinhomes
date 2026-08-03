import {
  createContext,
  ReactNode,
  useContext,
  useEffect,
  useState,
} from "react";

import { api, ApiError, setCsrfToken } from "./api";
import type { AuthStatus } from "./types";

type AuthContextValue = {
  auth: AuthStatus | null;
  loading: boolean;
  serviceUnavailable: boolean;
  /** Lỗi gần nhất khi kiểm tra phiên — hiện nguyên văn cho người dùng. */
  error: unknown;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [serviceUnavailable, setServiceUnavailable] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function refresh() {
    try {
      const next = await api.authStatus();
      setAuth(next);
      setCsrfToken(next.csrf_token);
      setServiceUnavailable(false);
      setError(null);
    } catch (caught) {
      // 401 là "chưa đăng nhập", không phải sự cố — chỉ báo lỗi cho các trường hợp còn lại.
      const unauthenticated = caught instanceof ApiError && caught.status === 401;
      setAuth(null);
      setCsrfToken(null);
      setServiceUnavailable(!unauthenticated);
      setError(unauthenticated ? null : caught);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
    function expired() {
      setAuth({
        authenticated: false,
        credentials_configured: false,
        account_label: null,
        csrf_token: null,
        last_login_at: null,
        message: "Phiên đăng nhập đã hết hạn.",
      });
      setCsrfToken(null);
    }
    window.addEventListener("uc:session-expired", expired);
    return () => window.removeEventListener("uc:session-expired", expired);
  }, []);

  async function login(username: string, password: string) {
    const next = await api.login(username, password);
    setAuth(next);
    setCsrfToken(next.csrf_token);
    setServiceUnavailable(false);
    setError(null);
  }

  async function logout() {
    await api.logout();
    setAuth({
      authenticated: false,
      credentials_configured: false,
      account_label: null,
      csrf_token: null,
      last_login_at: null,
      message: "Đã đăng xuất.",
    });
    setCsrfToken(null);
  }

  return (
    <AuthContext.Provider
      value={{ auth, loading, serviceUnavailable, error, login, logout, refresh }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
