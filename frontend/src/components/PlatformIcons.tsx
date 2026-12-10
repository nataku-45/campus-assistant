import type { SVGProps } from "react";

type Props = SVGProps<SVGSVGElement> & { size?: number };

export function AndroidLogo({ size = 32, ...rest }: Props) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true" {...rest}>
      <path d="M7.2 9.4h9.6v8.2a1.2 1.2 0 0 1-1.2 1.2h-.9v2.1a1.15 1.15 0 1 1-2.3 0v-2.1h-1.6v2.1a1.15 1.15 0 1 1-2.3 0v-2.1h-.9a1.2 1.2 0 0 1-1.2-1.2V9.4Z" fill="currentColor" />
      <rect x="5.1" y="10.1" width="1.7" height="5.8" rx=".85" fill="currentColor" />
      <rect x="17.2" y="10.1" width="1.7" height="5.8" rx=".85" fill="currentColor" />
      <path d="M7.1 8.6a4.9 4.9 0 0 1 9.8 0H7.1Z" fill="currentColor" />
      <circle cx="9.6" cy="6.9" r=".55" fill="#F4F2F8" />
      <circle cx="14.4" cy="6.9" r=".55" fill="#F4F2F8" />
      <path d="m7.6 4.1 1 1.8M16.4 4.1l-1 1.8" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}

export function AppleLogo({ size = 32, ...rest }: Props) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" {...rest}>
      <path d="M17.05 20.28c-.98.95-2.05.8-3.08.35-1.09-.46-2.09-.48-3.24 0-1.44.62-2.2.44-3.06-.35C2.79 15.25 3.51 7.59 9.05 7.31c1.35.07 2.29.74 3.08.8 1.18-.24 2.31-.93 3.57-.84 1.51.12 2.65.72 3.4 1.8-3.12 1.87-2.38 5.98.48 7.13-.57 1.5-1.31 2.99-2.53 4.08ZM12.03 7.25c-.15-2.23 1.66-4.07 3.74-4.25.29 2.58-2.34 4.5-3.74 4.25Z" />
    </svg>
  );
}

export function DownloadIcon({ size = 20, ...rest }: Props) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...rest}>
      <path d="M12 4v10m0 0 4-4m-4 4-4-4" />
      <path d="M4 17v2a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2" />
    </svg>
  );
}
