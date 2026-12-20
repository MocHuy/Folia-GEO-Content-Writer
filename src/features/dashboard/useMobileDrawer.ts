import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

const MOBILE_DRAWER_QUERY = "(max-width: 960px)";
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function useMobileViewport() {
  const [mobile, setMobile] = useState(() => window.matchMedia(MOBILE_DRAWER_QUERY).matches);
  useEffect(() => {
    const query = window.matchMedia(MOBILE_DRAWER_QUERY);
    const sync = () => setMobile(query.matches);
    query.addEventListener("change", sync);
    sync();
    return () => query.removeEventListener("change", sync);
  }, []);
  return mobile;
}

// Keep the previous panel mounted briefly so closing animates the actual content.
export function useDrawerContent<T>(value: T | null) {
  const [previous, setPrevious] = useState(value);
  useEffect(() => {
    if (value !== null) {
      setPrevious(value);
      return;
    }
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPrevious(null);
      return;
    }
    const timeout = window.setTimeout(() => setPrevious(null), 300);
    return () => window.clearTimeout(timeout);
  }, [value]);
  return value ?? previous;
}

export function useMobileDrawerFocus(open: boolean, onClose: () => void) {
  const panel = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!open) return;
    const node = panel.current;
    const trigger = document.activeElement;
    node?.querySelector<HTMLElement>("[data-drawer-close]")?.focus({ preventScroll: true });
    return () => {
      if (trigger instanceof HTMLElement && trigger.isConnected &&
          (document.activeElement === document.body || node?.contains(document.activeElement))) {
        trigger.focus({ preventScroll: true });
      }
    };
  }, [open]);

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (!open || event.defaultPrevented || !event.currentTarget.contains(event.target as Node) ||
        (event.target instanceof Element && event.target.closest("[popover]"))) return;
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    } else if (event.key === "Tab") {
      const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE))
        .filter(item => item.tabIndex >= 0 && item.getClientRects().length > 0);
      const first = items[0], last = items.at(-1);
      if (event.shiftKey && document.activeElement === first && last) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last && first) {
        event.preventDefault();
        first.focus();
      }
    }
  }
  return { panel, onKeyDown };
}
