import { useEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';

/** Non-modal context: the source table remains readable and usable alongside it. */
export default function SourcePanel({ open, onOpenChange, title, children }: {
  open: boolean; onOpenChange: (open: boolean) => void; title: string; children: ReactNode;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!open) return;
    previousFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const stacked = window.matchMedia('(max-width: 1100px)').matches || !!heading.current?.closest('.source-manager-embedded');
    heading.current?.focus({ preventScroll: !stacked });
    return () => { if (previousFocus.current?.isConnected) previousFocus.current.focus({ preventScroll: !stacked }); };
  }, [open]);
  return <aside hidden={!open} className="source-side-panel" aria-label={title} onKeyDown={e => {
    if (e.key === 'Escape' && !e.defaultPrevented && !(e.target instanceof HTMLSelectElement)) { e.stopPropagation(); onOpenChange(false); }
  }}>
    <header><h2 ref={heading} tabIndex={-1}>{title}</h2>
      <button type="button" className="source-icon-button" aria-label="Đóng chi tiết" title="Đóng chi tiết" onClick={() => onOpenChange(false)}><X size={16} /></button>
    </header>
    <div className="source-side-body">{children}</div>
  </aside>;
}
