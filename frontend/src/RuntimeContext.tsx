import {
  createContext,
  ReactNode,
  startTransition,
  useContext,
  useEffect,
  useState,
} from "react";

import { api } from "./api";
import { useAuth } from "./AuthContext";
import { isActiveState } from "./copy";
import type { BookingJob, Utility } from "./types";

type RuntimeContextValue = {
  activeJob: BookingJob | null;
  /** Tên tiện ích cho một lượt đặt — người dùng nhớ sân, không nhớ mã số. */
  utilityName: (utilityId: number) => string;
  /** manual_review khoá mọi lượt mới — nó là một chế độ toàn app, không phải một badge. */
  manualReviewJob: BookingJob | null;
  jobs: BookingJob[];
  loading: boolean;
  /** Mất kết nối giữa hai nhịp poll — giữ số cũ, chỉ báo đang kết nối lại. */
  reconnecting: boolean;
  /** Lỗi máy chủ gần nhất của vòng poll, để hiện nguyên văn cho người dùng. */
  error: unknown;
  dismissError: () => void;
  /** Đồng hồ chạy client-side giữa hai nhịp poll. */
  now: number;
  /** Chế độ canh đêm: có lượt đang chạy VÀ (21h–06h hoặc OS đang dark). */
  nightWatch: boolean;
  refresh: () => Promise<void>;
  cancel: (jobId: number) => Promise<void>;
  resolve: (jobId: number, resolution: "booking_exists" | "no_booking") => Promise<void>;
};

const RuntimeContext = createContext<RuntimeContextValue | null>(null);

function prefersDark(): boolean {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
}

function isNightHour(at: number): boolean {
  const hour = new Date(at).getHours();
  // Kéo tới 7h thay vì 6h: sân mở lúc 6h00, không để giao diện đổi màu
  // đúng lúc lượt đặt đang gửi.
  return hour >= 21 || hour < 7;
}

export function RuntimeProvider({ children }: { children: ReactNode }) {
  const { auth } = useAuth();
  const [activeJob, setActiveJob] = useState<BookingJob | null>(null);
  const [jobs, setJobs] = useState<BookingJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [reconnecting, setReconnecting] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [utilities, setUtilities] = useState<Utility[]>([]);
  const [error, setError] = useState<unknown>(null);

  async function refresh() {
    if (!auth?.authenticated) return;
    const [nextActive, nextJobs] = await Promise.all([api.activeJob(), api.jobs()]);
    startTransition(() => {
      setActiveJob(nextActive);
      setJobs(nextJobs);
      setReconnecting(false);
      setLoading(false);
      setError(null);
    });
  }

  useEffect(() => {
    if (!auth?.authenticated) return;
    let mounted = true;
    async function poll() {
      try {
        const [nextActive, nextJobs] = await Promise.all([api.activeJob(), api.jobs()]);
        if (!mounted) return;
        startTransition(() => {
          setActiveJob(nextActive);
          setJobs(nextJobs);
          setReconnecting(false);
          setLoading(false);
          setError(null);
        });
      } catch (caught) {
        // Giữ số cũ trên màn hình, nhưng nói rõ máy chủ đang trả về lỗi gì.
        if (mounted) {
          setReconnecting(true);
          setLoading(false);
          setError(caught);
        }
      }
    }
    void poll();
    const interval = window.setInterval(() => void poll(), activeJob ? 2000 : 8000);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, [auth?.authenticated, activeJob?.id]);

  // Danh mục tiện ích tải một lần để đổi mã số thành tên sân trên mọi màn hình.
  useEffect(() => {
    if (!auth?.authenticated) return;
    let mounted = true;
    api
      .utilities()
      .then((items) => {
        if (mounted) setUtilities(items);
      })
      .catch((caught) => {
        // Không nuốt im lặng: thiếu danh mục thì mọi lượt đặt chỉ còn là mã số.
        if (mounted) setError(caught);
      });
    return () => {
      mounted = false;
    };
  }, [auth?.authenticated]);

  // Đồng hồ chỉ chạy khi có việc để đếm — không đốt pin khi màn hình rảnh.
  useEffect(() => {
    if (!activeJob) return;
    setNow(Date.now());
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(tick);
  }, [activeJob?.id]);

  async function cancel(jobId: number) {
    const updated = await api.cancelJob(jobId);
    setActiveJob(isActiveState(updated.state) ? updated : null);
    await refresh();
  }

  async function resolve(jobId: number, resolution: "booking_exists" | "no_booking") {
    await api.resolveJob(jobId, resolution);
    await refresh();
  }

  const manualReviewJob = jobs.find((job) => job.state === "manual_review") ?? null;
  const nightWatch = Boolean(activeJob) && (isNightHour(now) || prefersDark());

  function utilityName(utilityId: number): string {
    return utilities.find((item) => item.id === utilityId)?.name ?? "Tiện ích đã chọn";
  }

  return (
    <RuntimeContext.Provider
      value={{
        activeJob,
        utilityName,
        manualReviewJob,
        jobs,
        loading,
        reconnecting,
        error,
        dismissError: () => setError(null),
        now,
        nightWatch,
        refresh,
        cancel,
        resolve,
      }}
    >
      {children}
    </RuntimeContext.Provider>
  );
}

export function useRuntime() {
  const value = useContext(RuntimeContext);
  if (!value) throw new Error("useRuntime must be used inside RuntimeProvider");
  return value;
}
