import { useEffect, useRef } from "react";
import { MoreHorizontal } from "lucide-react";
import type { NavigationPage } from "./types";
import "./WorkspaceNavigation.css";

export interface WorkspaceNavItem {
  id: NavigationPage;
  name: string;
  shortLabel?: string;
  icon: React.ComponentType<{ size?: number | string; strokeWidth?: number; className?: string }>;
  badge?: number | string;
  badgeLabel?: string;
  secondary?: boolean;
}

export interface WorkspaceNavigationProps {
  tabs: WorkspaceNavItem[];
  activeId?: NavigationPage;
  onSelect: (id: NavigationPage) => void;
}

export default function WorkspaceNavigation({ tabs, activeId, onSelect }: WorkspaceNavigationProps) {
  const menuRef = useRef<HTMLDetailsElement>(null);
  const primary = tabs.filter((tab) => !tab.secondary);
  const secondary = tabs.filter((tab) => tab.secondary);
  const secondaryActive = secondary.some((tab) => tab.id === activeId);

  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      if (menuRef.current?.open && !menuRef.current.contains(event.target as Node)) {
        menuRef.current.open = false;
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && menuRef.current?.open) {
        menuRef.current.open = false;
        menuRef.current.querySelector("summary")?.focus();
      }
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  const select = (id: NavigationPage) => {
    if (menuRef.current) menuRef.current.open = false;
    onSelect(id);
  };

  return (
    <nav className="workspace-nav" aria-label="Điều hướng chính">
      {primary.map((tab) => {
        const Icon = tab.icon;
        return (
          <button key={tab.id} type="button" className="workspace-nav-link" aria-current={tab.id === activeId ? "page" : undefined} onClick={() => select(tab.id)}>
            <Icon size={18} strokeWidth={1.8} />
            <span>{tab.shortLabel || tab.name}</span>
            {tab.badge != null && tab.badge !== 0 && <span className="workspace-nav-badge" aria-label={tab.badgeLabel}>{tab.badge}</span>}
          </button>
        );
      })}
      {secondary.length > 0 && (
        <details className="workspace-nav-more" ref={menuRef}>
          <summary data-plain className="workspace-nav-link" data-active={secondaryActive || undefined}>
            <MoreHorizontal size={18} />
            <span>Thêm</span>
          </summary>
          <div className="workspace-nav-menu" aria-label="Các trang khác">
            {secondary.map((tab) => {
              const Icon = tab.icon;
              return (
                <button key={tab.id} type="button" className="workspace-nav-menu-item" aria-current={tab.id === activeId ? "page" : undefined} onClick={() => select(tab.id)}>
                  <Icon size={17} strokeWidth={1.8} />
                  <span>{tab.name}</span>
                </button>
              );
            })}
          </div>
        </details>
      )}
    </nav>
  );
}
