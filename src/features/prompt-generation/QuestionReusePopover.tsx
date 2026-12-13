import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import { ChevronDown } from "lucide-react";

export function QuestionReusePopover({ label, name, icon, children }: {
  label: string;
  name?: string;
  icon?: ReactNode;
  children: ReactNode;
}) {
  const root = useRef<HTMLDetailsElement>(null);
  const summary = useRef<HTMLElement>(null);
  useEffect(() => {
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target) && root.current) root.current.open = false;
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape" && root.current?.open) {
        root.current.open = false;
        summary.current?.focus();
        event.preventDefault();
      }
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, []);
  return <details ref={root} className="prompt-reuse-popover">
    <summary ref={summary} className="button button-secondary" aria-label={name ? `${label}: ${name}` : undefined}>
      {icon}{label}<ChevronDown size={14} aria-hidden="true" />
    </summary>
    <div className="prompt-reuse-content">{children}</div>
  </details>;
}
