import type { ReactNode } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { useMobileDrawerFocus } from "../dashboard/useMobileDrawer";

export default function ArticleToolsDrawer({ mobile, open, onClose, leading, trailing, children }: {
  mobile: boolean;
  open: boolean;
  onClose: () => void;
  leading: ReactNode;
  trailing: ReactNode;
  children: ReactNode;
}) {
  const { panel, onKeyDown } = useMobileDrawerFocus(mobile && open, onClose);
  if (!mobile) return children;
  return createPortal(<>
    <div className="article-tools-backdrop" data-open={open} aria-hidden="true"
      onMouseDown={event => event.preventDefault()} onClick={onClose} />
    <section id="article-tools-drawer" className="article-tools-drawer" data-open={open} inert={!open}
      ref={panel} role="dialog" aria-modal={open || undefined} aria-labelledby="article-tools-drawer-title" onKeyDown={onKeyDown}>
      <header className="article-tools-drawer-header">
        <strong id="article-tools-drawer-title">Tiến độ và trao đổi</strong>
        <button type="button" className="icon-button" data-drawer-close aria-label="Đóng tiến độ và trao đổi" onClick={onClose}>
          <X size={18} aria-hidden="true" />
        </button>
      </header>
      <div className="article-tools-drawer-body">{leading}{children}{trailing}</div>
    </section>
  </>, document.body);
}
