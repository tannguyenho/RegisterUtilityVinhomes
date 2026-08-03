import { createContext, ReactNode, useContext, useEffect, useState } from "react";
import { flushSync } from "react-dom";

type Theme = "light" | "dark";
const STORAGE_KEY = "courtkeeper:theme";

type ThemeContextValue = {
  theme: Theme;
  /** `origin` là toạ độ nút bấm, để vòng tròn loang ra từ đúng chỗ chạm. */
  toggle: (origin?: { x: number; y: number }) => void;
};

/** View Transitions API chưa có trong lib DOM mặc định của TypeScript. */
type ViewTransitionDocument = Document & {
  startViewTransition?: (callback: () => void) => { finished: Promise<void> };
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

function systemTheme(): Theme {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function storedTheme(): Theme | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return value === "dark" || value === "light" ? value : null;
  } catch {
    // Trình duyệt chặn localStorage (chế độ riêng tư) — cứ theo hệ điều hành.
    return null;
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [explicit, setExplicit] = useState<Theme | null>(() => storedTheme());
  const [system, setSystem] = useState<Theme>(() => systemTheme());
  const theme = explicit ?? system;

  // Chưa chọn thủ công thì đổi theo hệ điều hành ngay khi hệ thống đổi.
  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const update = () => setSystem(query.matches ? "dark" : "light");
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    // Thanh trạng thái trình duyệt trên di động cũng phải đổi theo.
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#141a24" : "#1D7A55");
  }, [theme]);

  function toggle(origin?: { x: number; y: number }) {
    const next: Theme = theme === "dark" ? "light" : "dark";
    const apply = () => {
      setExplicit(next);
      try {
        localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // Không lưu được thì vẫn đổi cho phiên hiện tại.
      }
    };

    const doc = document as ViewTransitionDocument;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Không có API, hoặc người dùng đã tắt chuyển động → đổi thẳng, không hoạt hoạ.
    if (!doc.startViewTransition || reduced) {
      apply();
      return;
    }

    // Vòng tròn loang từ nút ra góc xa nhất màn hình.
    const x = origin?.x ?? window.innerWidth - 48;
    const y = origin?.y ?? 48;
    const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    const root = document.documentElement;
    root.style.setProperty("--vt-x", `${x}px`);
    root.style.setProperty("--vt-y", `${y}px`);
    root.style.setProperty("--vt-r", `${radius}px`);

    // startViewTransition chụp ảnh DOM ngay trong callback, nên state phải
    // được áp đồng bộ — React mặc định gom lại và áp sau.
    doc.startViewTransition(() => flushSync(apply));
  }

  return (
    <ThemeContext.Provider value={{ theme, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}
