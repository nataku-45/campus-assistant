import type { CSSProperties } from "react";

/**
 * Adaptive brand mark: "В" inside a calendar frame with a spark.
 * Uses currentColor for the frame and --logo-accent (or the accent prop)
 * for the spark, so one SVG works on light, dark and partner surfaces.
 */
export function LogoMark({
  size = 32,
  accent,
  tone = "inherit",
  title,
  className,
  style,
}: {
  size?: number;
  accent?: string;
  tone?: "inherit" | "mono" | "inverse";
  title?: string;
  className?: string;
  style?: CSSProperties;
}) {
  const spark = accent ?? (tone === "mono" ? "currentColor" : "var(--logo-accent, #f5d76e)");
  return (
    <svg
      className={className ? `logo-mark ${className}` : "logo-mark"}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
      style={style}
    >
      <g fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
        <rect x="9" y="15" width="46" height="40" rx="10" />
        <path d="M21 7v12M43 7v12" />
        <path d="M22 27v18M22 27h7a5.5 5.5 0 0 1 0 11h-7m0 0h9a5 5 0 0 1 0 10h-9" />
      </g>
      <path
        d="M49 13c1.5 5 2.5 6 7 7.5-4.5 1.5-5.5 2.5-7 7.5-1.5-5-2.5-6-7-7.5 4.5-1.5 5.5-2.5 7-7.5z"
        fill={spark}
      />
    </svg>
  );
}
