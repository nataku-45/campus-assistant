import type { CSSProperties } from "react";

/**
 * Geometric brand mark: a signal bar, two chevrons and an accent dot.
 * The silhouette reads as "В" and a moving route; colors adapt through
 * currentColor and --logo-accent, so the same SVG works on any surface.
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
  const dot = accent ?? (tone === "mono" ? "currentColor" : "var(--logo-accent, #6c4cf1)");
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
      <rect x="11" y="16" width="10" height="32" rx="5" fill="currentColor" />
      <g fill="currentColor" stroke="currentColor" strokeWidth="3" strokeLinejoin="round">
        <path d="M26 16.5 46 26 26 35.5Z" />
        <path d="M26 28.5 46 38 26 47.5Z" />
      </g>
      <circle cx="48.5" cy="16.5" r="6.5" fill={dot} />
    </svg>
  );
}
