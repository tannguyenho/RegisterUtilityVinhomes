import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function Icon({ children, ...props }: IconProps) {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      height="20"
      viewBox="0 0 24 24"
      width="20"
      {...props}
    >
      {children}
    </svg>
  );
}

export const Icons = {
  /* --- điều hướng: 4 tab --- */
  Today: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M3.6 11 12 4l8.4 7v8.2a1.4 1.4 0 0 1-1.4 1.4H5a1.4 1.4 0 0 1-1.4-1.4z"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Calendar: (props: IconProps) => (
    <Icon {...props}>
      <rect
        height="15"
        rx="3"
        stroke="currentColor"
        strokeWidth="1.8"
        width="16.8"
        x="3.6"
        y="5"
      />
      <path
        d="M3.6 10h16.8M8 3v4M16 3v4"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Explore: (props: IconProps) => (
    <Icon {...props}>
      <circle cx="10.8" cy="10.8" r="6.6" stroke="currentColor" strokeWidth="1.8" />
      <path
        d="M15.8 15.8 20.5 20.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Ticket: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M4 8.5A1.5 1.5 0 0 1 5.5 7h13A1.5 1.5 0 0 1 20 8.5v2a2 2 0 0 0 0 3.9v2a1.5 1.5 0 0 1-1.5 1.6h-13A1.5 1.5 0 0 1 4 16.4v-2a2 2 0 0 0 0-3.9z"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
      <path d="M14 7v11" stroke="currentColor" strokeDasharray="2 2.4" strokeWidth="1.8" />
    </Icon>
  ),
  History: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M4 6.5h16M4 12h16M4 17.5h10"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),

  /* --- 8 trạng thái: mỗi trạng thái một hình dạng riêng, không phụ thuộc màu --- */
  /** scheduled — đồng hồ */
  Clock: (props: IconProps) => (
    <Icon {...props}>
      <circle cx="12" cy="12" r="8.2" stroke="currentColor" strokeWidth="1.8" />
      <path
        d="M12 7.4V12l3.2 2"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  /** retry_wait — mũi tên vòng */
  Retry: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M20 6v5h-5M4 18v-5h5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
      <path
        d="M18.2 10A7 7 0 0 0 6.6 6.2L4 9m16 6-2.6 2.8A7 7 0 0 1 5.8 14"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  /** running — chấm đập */
  PulseDot: (props: IconProps) => (
    <Icon {...props}>
      <circle cx="12" cy="12" r="4" fill="currentColor" />
      <circle cx="12" cy="12" r="8.4" opacity="0.4" stroke="currentColor" strokeWidth="1.6" />
    </Icon>
  ),
  /** submitting — tam giác hướng lên (đang bay đi) */
  Triangle: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M12 4.2 21 19.5H3z"
        fill="currentColor"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeWidth="1.6"
      />
    </Icon>
  ),
  /** succeeded — tick */
  Check: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="m5 12 4 4L19 6"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="2"
      />
    </Icon>
  ),
  /** cancelled — ô vuông đặc */
  Square: (props: IconProps) => (
    <Icon {...props}>
      <rect fill="currentColor" height="12" rx="2" width="12" x="6" y="6" />
    </Icon>
  ),
  /** failed — dấu nhân */
  Cross: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="m6.5 6.5 11 11M17.5 6.5l-11 11"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="2.2"
      />
    </Icon>
  ),
  /** manual_review — dấu hỏi trong vòng tròn */
  Question: (props: IconProps) => (
    <Icon {...props}>
      <circle cx="12" cy="12" r="8.4" fill="currentColor" />
      <path
        d="M9.7 9.4a2.4 2.4 0 1 1 3.1 2.5c-.6.2-.9.7-.9 1.3v.4"
        stroke="var(--surface, #fff)"
        strokeLinecap="round"
        strokeWidth="1.9"
      />
      <circle cx="11.9" cy="16.3" fill="var(--surface, #fff)" r="1.1" />
    </Icon>
  ),

  /* --- tiện dụng --- */
  Arrow: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M5 12h14m0 0-5-5m5 5-5 5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  ArrowLeft: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M19 12H5m0 0 5-5m-5 5 5 5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Search: (props: IconProps) => (
    <Icon {...props}>
      <circle cx="11" cy="11" r="7" stroke="currentColor" strokeWidth="1.8" />
      <path d="m16 16 4 4" stroke="currentColor" strokeLinecap="round" strokeWidth="1.8" />
    </Icon>
  ),
  Refresh: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M20 6v5h-5M4 18v-5h5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
      <path
        d="M18.2 10A7 7 0 0 0 6.6 6.2L4 9m16 6-2.6 2.8A7 7 0 0 1 5.8 14"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Warning: (props: IconProps) => (
    <Icon {...props}>
      <path d="M12 3 2.8 20h18.4L12 3Z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.8" />
      <path d="M12 9v5m0 3v.1" stroke="currentColor" strokeLinecap="round" strokeWidth="2" />
    </Icon>
  ),
  Shield: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M12 3.2 19 6v6.2c0 4-2.9 7-7 8.6-4.1-1.6-7-4.6-7-8.6V6z"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
      <path
        d="m8.8 12.2 2.2 2.2 4.2-4.4"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Sun: (props: IconProps) => (
    <Icon {...props}>
      <circle cx="12" cy="12" r="4.4" stroke="currentColor" strokeWidth="1.8" />
      <path
        d="M12 2.6v2.2M12 19.2v2.2M4.2 12H2m20 0h-2.2M6.3 6.3 4.8 4.8m14.4 14.4-1.5-1.5M6.3 17.7l-1.5 1.5M19.2 4.8l-1.5 1.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Moon: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="M20 14.2A8.4 8.4 0 0 1 9.8 4a8.4 8.4 0 1 0 10.2 10.2z"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
  Close: (props: IconProps) => (
    <Icon {...props}>
      <path d="m6 6 12 12M18 6 6 18" stroke="currentColor" strokeLinecap="round" strokeWidth="1.8" />
    </Icon>
  ),
  Chevron: (props: IconProps) => (
    <Icon {...props}>
      <path
        d="m8 10 4 4 4-4"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </Icon>
  ),
};

/** Icon riêng cho từng trạng thái — hình dạng khác nhau, không chỉ khác màu. */
export const STATE_ICON = {
  scheduled: Icons.Clock,
  retry_wait: Icons.Retry,
  running: Icons.PulseDot,
  submitting: Icons.Triangle,
  succeeded: Icons.Check,
  cancelled: Icons.Square,
  failed: Icons.Cross,
  manual_review: Icons.Question,
} as const;
