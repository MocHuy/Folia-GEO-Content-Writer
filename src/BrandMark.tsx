export default function BrandMark({ className = "" }: { className?: string }) {
  return (
    <svg
      className={`brand-mark ${className}`}
      viewBox="0 0 32 36"
      fill="none"
      aria-hidden="true"
    >
      <path d="M3 7h19v26H3z" fill="currentColor" opacity=".16" />
      <path d="M9 2h20v26H9z" fill="currentColor" />
      <path d="M14 8h11v3h-8v4h7v3h-7v6h-3V8Z" fill="white" />
    </svg>
  );
}
