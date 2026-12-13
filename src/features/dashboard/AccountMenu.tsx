// Lucian UX/UI Prompt #408 - MIT License (c) 2026 Seokwoooo - https://lucianlabs.dev/uxui-prompt/#408
import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import { ChevronUp, CircleHelp, LogOut, Settings2, UserRound } from "lucide-react";
import "./account-menu.css";

interface AccountMenuProps {
  username: string;
  accountName?: string;
  subtitle?: string;
  roleLabel: string;
  variant?: "avatar" | "sidebar";
  direction?: "down" | "up";
  showSettings?: boolean;
  onProfile: () => void;
  onSettings?: () => void;
  onHelp: () => void;
  onLogout: () => void;
}

export default function AccountMenu({
  username,
  accountName,
  subtitle = "",
  roleLabel,
  variant = "avatar",
  direction = "up",
  showSettings = false,
  onProfile,
  onSettings,
  onHelp,
  onLogout,
}: AccountMenuProps) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  const displayName = accountName || username.charAt(0).toUpperCase() + username.slice(1);
  const initial = displayName.slice(0, 1).toUpperCase();

  const getItems = () =>
    Array.from(menuRef.current?.querySelectorAll<HTMLButtonElement>(".u408-it") ?? []);

  const openMenu = (focusAt?: number) => {
    setOpen(true);
    if (focusAt !== undefined) {
      window.requestAnimationFrame(() => {
        const items = getItems();
        if (!items.length) return;
        items[(focusAt + items.length) % items.length]?.focus({ preventScroll: true });
      });
    }
  };

  const closeMenu = (returnFocus = false) => {
    setOpen(false);
    if (returnFocus) {
      triggerRef.current?.focus({ preventScroll: true });
    }
  };

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown, true);
    return () => document.removeEventListener("pointerdown", onPointerDown, true);
  }, [open]);

  const onTriggerKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      openMenu(event.key === "ArrowDown" ? 0 : -1);
    } else if (event.key === "Escape" && open) {
      event.stopPropagation();
      closeMenu(false);
    }
  };

  const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const items = getItems();
    const index = items.indexOf(document.activeElement as HTMLButtonElement);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      items[(index + 1) % items.length]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      items[(index - 1 + items.length) % items.length]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      items[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      items[items.length - 1]?.focus();
    } else if (event.key === "Escape") {
      event.stopPropagation();
      closeMenu(true);
    } else if (event.key === "Tab") {
      closeMenu(false);
    }
  };

  const runAction = (action: () => void) => {
    closeMenu(true);
    action();
  };

  const sepIdx = showSettings && onSettings ? 4 : 3;
  const outIdx = sepIdx + 1;

  return (
    <div
      className={`u408 u408-${variant} u408-dir-${direction}${open ? " is-open" : ""}`}
      ref={wrapRef}
    >
      <div className="u408-w">
        <button
          ref={triggerRef}
          type="button"
          className={variant === "sidebar" ? "u408-row" : "u408-av"}
          aria-label={`Tài khoản ${displayName}, mở menu tài khoản`}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-controls={menuId}
          title={`${displayName} (${roleLabel})`}
          onClick={() => (open ? closeMenu(false) : openMenu())}
          onKeyDown={onTriggerKeyDown}
        >
          <span className="u408-av-badge" aria-hidden="true">
            <span className="u408-av-letter">{initial}</span>
            <span className="u408-dot" />
          </span>
          {variant === "sidebar" && (
            <>
              <span className="u408-row-copy">
                <strong>{displayName}</strong>
                <small>{subtitle}</small>
              </span>
              <ChevronUp size={14} className="u408-row-caret" aria-hidden="true" />
            </>
          )}
        </button>

        <div
          id={menuId}
          ref={menuRef}
          className="u408-m"
          role="menu"
          aria-label="Menu tài khoản"
          onKeyDown={onMenuKeyDown}
        >
          <div className="u408-hd" style={{ "--i": 0 } as CSSProperties}>
            <b>{displayName}</b>
            <span>@{username} ({roleLabel})</span>
          </div>

          <button
            type="button"
            className="u408-it"
            role="menuitem"
            tabIndex={-1}
            style={{ "--i": 1 } as CSSProperties}
            onClick={() => runAction(onProfile)}
          >
            <UserRound size={16} aria-hidden="true" />
            <span>Hồ sơ cá nhân</span>
          </button>

          {showSettings && onSettings && (
            <button
              type="button"
              className="u408-it"
              role="menuitem"
              tabIndex={-1}
              style={{ "--i": 2 } as CSSProperties}
              onClick={() => runAction(onSettings)}
            >
              <Settings2 size={16} aria-hidden="true" />
              <span>Cài đặt tòa soạn</span>
            </button>
          )}

          <button
            type="button"
            className="u408-it"
            role="menuitem"
            tabIndex={-1}
            style={{ "--i": showSettings && onSettings ? 3 : 2 } as CSSProperties}
            onClick={() => runAction(onHelp)}
          >
            <CircleHelp size={16} aria-hidden="true" />
            <span>Hướng dẫn sử dụng</span>
          </button>

          <div
            className="u408-hr"
            role="separator"
            style={{ "--i": sepIdx } as CSSProperties}
          />

          <button
            type="button"
            className="u408-it is-out"
            role="menuitem"
            tabIndex={-1}
            style={{ "--i": outIdx } as CSSProperties}
            onClick={() => runAction(onLogout)}
          >
            <LogOut size={16} aria-hidden="true" />
            <span>Đăng xuất</span>
          </button>
        </div>
      </div>
    </div>
  );
}
