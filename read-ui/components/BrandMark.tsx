/** WDB's mark: a document (square) linked to a dataset (circle). Drawn in the text colour. */
export function BrandMark({ size = 22, className }: { size?: number; className?: string }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      focusable="false"
    >
      <rect x="3" y="13" width="8" height="8" rx="1.6" />
      <circle cx="17" cy="7" r="4" />
      <path d="M11 13l3.17-3.17" />
    </svg>
  );
}
