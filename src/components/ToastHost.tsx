// Lucian UX/UI Prompt #435 | MIT License (c) 2026 Seokwoooo | https://lucianlabs.dev/uxui-prompt/#435
import { useEffect, useRef } from "react";
import "./ToastHost.css";

export type ToastTone = "ok" | "info" | "warn" | "error";

export type ToastInput = {
  message: string;
  tone?: ToastTone;
  duration?: number;
  undoLabel?: string;
  undoneMessage?: string;
  onUndo?: () => void;
  system?: boolean;
};

export interface SystemNotice {
  id: string;
  message: string;
  tone: ToastTone;
  at: string;
}

type ToastListener = (payload: ToastInput) => void;
type SystemListener = (items: SystemNotice[]) => void;

const listeners = new Set<ToastListener>();
const systemListeners = new Set<SystemListener>();
const pendingQueue: ToastInput[] = [];
let systemNotices: SystemNotice[] = [];
let noticeSeq = 0;

function emitSystemNotices() {
  const snapshot = [...systemNotices];
  systemListeners.forEach((fn) => fn(snapshot));
}

export function getSystemNotices(): SystemNotice[] {
  return [...systemNotices];
}

export function clearSystemNotices(): void {
  if (!systemNotices.length) return;
  systemNotices = [];
  emitSystemNotices();
}

export function subscribeSystemNotices(listener: SystemListener): () => void {
  systemListeners.add(listener);
  listener([...systemNotices]);
  return () => {
    systemListeners.delete(listener);
  };
}

function inferTone(message: string): ToastTone {
  const lower = message.toLowerCase();
  if (/(không thể|chưa |lỗi|thất bại|vượt quá|bị từ chối|hết lượt)/.test(lower)) return "error";
  if (/(cảnh báo|tạm dừng|chờ|lưu ý)/.test(lower)) return "warn";
  return "ok";
}

export function notifyToast(input: string | ToastInput): void {
  const normalized: ToastInput = typeof input === "string"
    ? { message: input.trim(), tone: inferTone(input) }
    : { ...input, message: input.message.trim(), tone: input.tone ?? inferTone(input.message) };
  if (!normalized.message) return;
  if (normalized.system || normalized.tone === "warn" || normalized.tone === "error") {
    const entry: SystemNotice = {
      id: `sys-${++noticeSeq}`,
      message: normalized.message,
      tone: normalized.tone ?? "info",
      at: new Date().toISOString(),
    };
    const prev = systemNotices[0];
    if (!prev || prev.message !== entry.message || Date.now() - Date.parse(prev.at) > 4000) {
      systemNotices = [entry, ...systemNotices].slice(0, 15);
      emitSystemNotices();
    }
  }
  if (listeners.size === 0) {
    pendingQueue.push(normalized);
    if (pendingQueue.length > 5) pendingQueue.shift();
    return;
  }
  listeners.forEach((fn) => fn(normalized));
}

type ToastEntry = {
  el: HTMLDivElement;
  left: number;
  t0: number;
  tm?: number;
  gone?: boolean;
  undone?: boolean;
  dx?: number;
  v?: number;
};

function iconSvgForTone(tone: ToastTone): string {
  if (tone === "error") {
    return '<svg viewBox="0 0 24 24"><path d="M12 7v6"/><path d="M12 17h.01"/></svg>';
  }
  if (tone === "warn") {
    return '<svg viewBox="0 0 24 24"><path d="M12 8v5"/><path d="M12 17h.01"/></svg>';
  }
  if (tone === "info") {
    return '<svg viewBox="0 0 24 24"><path d="M12 3l1.9 5.3L19 10l-5.1 1.7L12 17l-1.9-5.3L5 10l5.1-1.7z"/></svg>';
  }
  return '<svg viewBox="0 0 24 24"><path d="m6 12.5 4 4 8-9"/></svg>';
}

export function ToastHost() {
  const rootRef = useRef<HTMLDivElement>(null);
  const regionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    const rg = regionRef.current;
    if (!root || !rg) return;

    const rm = typeof window !== "undefined"
      && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const H = 64;
    const GAP = 8;
    const DEFAULT_LIFE = 4500;
    const MAX = 3;
    const toasts: ToastEntry[] = [];
    let open = false;
    let paused = false;
    let leaveT = 0;

    function layout() {
      const live = toasts.filter((t) => !t.gone);
      const n = live.length;
      live.forEach((t, k) => {
        const i = n - 1 - k;
        const y = open ? -i * (H + GAP) : -i * 11;
        const s = open ? 1 : 1 - i * 0.055;
        t.el.style.setProperty("--y", `${y}px`);
        t.el.style.setProperty("--s", s.toFixed(3));
        t.el.style.setProperty("--o", i < MAX ? "1" : "0");
        t.el.style.zIndex = String(20 - i);
        t.el.classList.toggle("is-back", !open && i > 0);
      });
      const heightPx = open && n > 1 ? n * H + (n - 1) * GAP : H + 16;
      rg!.style.height = `${heightPx}px`;
    }

    function scheduleTimer(t: ToastEntry) {
      window.clearTimeout(t.tm);
      t.t0 = Date.now();
      if (!paused) {
        t.tm = window.setTimeout(() => {
          if (root!.isConnected) dismiss(t);
        }, t.left);
      }
    }

    function setBar(t: ToastEntry, ms: number) {
      const pb = t.el.querySelector(".u435-pb");
      if (pb) {
        pb.innerHTML = `<i style="animation-duration:${ms}ms"></i>`;
      }
      t.left = ms;
      scheduleTimer(t);
    }

    function dismiss(t: ToastEntry, dir = 0, quiet = false) {
      if (t.gone) return;
      t.gone = true;
      window.clearTimeout(t.tm);
      const el = t.el;
      if (el.contains(document.activeElement)) {
        const other = toasts.filter((x) => !x.gone).pop();
        const nextBtn = other?.el.querySelector<HTMLButtonElement>(".u435-x");
        nextBtn?.focus({ preventScroll: true });
      }
      el.style.pointerEvents = "none";
      const done = () => {
        el.remove();
        const idx = toasts.indexOf(t);
        if (idx >= 0) toasts.splice(idx, 1);
      };
      layout();
      if (rm || !el.animate) {
        done();
        return;
      }
      const y = el.style.getPropertyValue("--y") || "0px";
      const s = Number(el.style.getPropertyValue("--s") || "1");
      if (dir) {
        const v = Math.max(1.2, Math.abs(t.v || 0));
        const dist = 380;
        const dur = Math.max(160, Math.min(320, dist / v));
        el.classList.add("is-drag");
        el.animate(
          [
            { transform: `translate3d(${t.dx || 0}px,${y},0) scale(${s})`, opacity: 1 },
            { transform: `translate3d(${dir * dist}px,${y},0) scale(${s}) rotate(${dir * 6}deg)`, opacity: 0 },
          ],
          { duration: dur, easing: "cubic-bezier(.2,.7,.3,1)", fill: "forwards" },
        ).onfinish = done;
      } else {
        el.animate(
          [
            { opacity: quiet ? 0 : 1 },
            { transform: `translate3d(0,calc(${y} + 14px),0) scale(${(s * 0.94).toFixed(3)})`, opacity: 0 },
          ],
          { duration: 260, easing: "cubic-bezier(.4,0,.6,1)", fill: "forwards" },
        ).onfinish = done;
      }
    }

    function bindSwipe(t: ToastEntry) {
      const el = t.el;
      let dragging = false;
      let x0 = 0;
      let samples: Array<[number, number]> = [];

      el.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 || (e.target as HTMLElement)?.closest("button") || t.gone) return;
        dragging = true;
        x0 = e.clientX;
        t.dx = 0;
        t.v = 0;
        samples = [[e.clientX, e.timeStamp]];
        el.classList.add("is-drag");
        try {
          el.setPointerCapture(e.pointerId);
        } catch {
          // Ignore pointer capture errors on synthetic events.
        }
      });

      el.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        const k = root!.getBoundingClientRect().width / (root!.offsetWidth || 1) || 1;
        t.dx = (e.clientX - x0) / k;
        samples.push([e.clientX, e.timeStamp]);
        if (samples.length > 5) samples.shift();
        el.style.setProperty("--x", `${t.dx.toFixed(1)}px`);
        el.style.opacity = String(Math.max(0.35, 1 - Math.abs(t.dx) / 320));
      });

      const end = () => {
        if (!dragging) return;
        dragging = false;
        const first = samples[0];
        const last = samples[samples.length - 1];
        const k = root!.getBoundingClientRect().width / (root!.offsetWidth || 1) || 1;
        t.v = last && first && last[1] > first[1] ? (last[0] - first[0]) / k / (last[1] - first[1]) : 0;
        el.style.opacity = "";
        const dx = t.dx || 0;
        if (Math.abs(dx) > 80 || Math.abs(t.v) > 0.6) {
          dismiss(t, (Math.abs(t.v) > 0.6 ? t.v : dx) > 0 ? 1 : -1);
          return;
        }
        el.classList.remove("is-drag");
        el.style.setProperty("--x", "0px");
        t.dx = 0;
      };

      el.addEventListener("pointerup", end);
      el.addEventListener("pointercancel", end);
    }

    function pushToast(payload: ToastInput) {
      const tone: ToastTone = payload.tone ?? "ok";
      const life = payload.duration ?? (tone === "error" ? 6000 : DEFAULT_LIFE);
      const el = document.createElement("div");
      el.className = "u435-t";
      el.dataset.tone = tone;
      el.setAttribute("role", "status");
      el.innerHTML =
        `<span class="u435-ic" aria-hidden="true">`
        + `<span class="ok">${iconSvgForTone(tone)}</span>`
        + `<span class="bk"><svg viewBox="0 0 24 24"><path d="M9 14 4.5 9.5 9 5"/><path d="M4.5 9.5h9a5.5 5.5 0 0 1 0 11H11"/></svg></span>`
        + `</span>`
        + `<span class="u435-tx"><b></b><b aria-hidden="true"></b></span>`
        + (payload.onUndo ? `<button type="button" class="u435-un"></button>` : "")
        + `<button type="button" class="u435-x" aria-label="Đóng thông báo"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button>`
        + `<span class="u435-pb" aria-hidden="true"></span>`;

      const bs = el.querySelectorAll<HTMLElement>(".u435-tx b");
      bs[0].textContent = payload.message;
      bs[1].textContent = payload.undoneMessage || "Đã hoàn tác";

      const entry: ToastEntry = { el, left: life, t0: Date.now() };
      const closeBtn = el.querySelector<HTMLButtonElement>(".u435-x");
      closeBtn?.addEventListener("click", () => dismiss(entry));

      const undoBtn = el.querySelector<HTMLButtonElement>(".u435-un");
      if (undoBtn && payload.onUndo) {
        undoBtn.textContent = payload.undoLabel || "Hoàn tác";
        undoBtn.addEventListener("click", () => {
          if (entry.undone) return;
          entry.undone = true;
          el.classList.add("is-undo");
          bs[0].setAttribute("aria-hidden", "true");
          bs[1].removeAttribute("aria-hidden");
          closeBtn?.focus({ preventScroll: true });
          try {
            payload.onUndo?.();
          } catch {
            // Keep toast transition resilient if undo callback throws.
          }
          setBar(entry, 2000);
        });
      }

      bindSwipe(entry);
      toasts.push(entry);

      if (!rm) {
        el.classList.add("is-in");
        el.style.setProperty("--y", "84px");
        el.style.setProperty("--s", ".9");
        el.style.setProperty("--o", "0");
        el.style.transition = "none";
        rg!.appendChild(el);
        void el.offsetWidth;
        el.style.transition = "";
      } else {
        rg!.appendChild(el);
      }

      setBar(entry, life);
      const live = toasts.filter((x) => !x.gone);
      if (live.length > MAX) {
        dismiss(live[0], 0, true);
      }
      layout();
    }

    function setOpen(nextOpen: boolean) {
      if (open === nextOpen) return;
      open = nextOpen;
      paused = nextOpen;
      rg!.classList.toggle("is-paused", nextOpen);
      toasts.forEach((t) => {
        if (t.gone) return;
        if (nextOpen) {
          window.clearTimeout(t.tm);
          t.left = Math.max(500, t.left - (Date.now() - t.t0));
        } else {
          scheduleTimer(t);
        }
      });
      layout();
    }

    const onEnter = () => {
      window.clearTimeout(leaveT);
      setOpen(true);
    };
    const onLeave = () => {
      window.clearTimeout(leaveT);
      leaveT = window.setTimeout(() => {
        if (!rg.contains(document.activeElement)) setOpen(false);
      }, 120);
    };
    const onFocusIn = () => setOpen(true);
    const onFocusOut = (e: FocusEvent) => {
      if (!rg.contains(e.relatedTarget as Node | null)) setOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      const el = (e.target as HTMLElement | null)?.closest(".u435-t");
      const found = toasts.find((x) => x.el === el && !x.gone);
      if (found) {
        e.preventDefault();
        e.stopPropagation();
        dismiss(found);
      }
    };

    rg.addEventListener("pointerenter", onEnter);
    rg.addEventListener("pointerleave", onLeave);
    rg.addEventListener("focusin", onFocusIn);
    rg.addEventListener("focusout", onFocusOut);
    rg.addEventListener("keydown", onKeyDown);

    listeners.add(pushToast);
    while (pendingQueue.length > 0) {
      const next = pendingQueue.shift();
      if (next) pushToast(next);
    }

    return () => {
      listeners.delete(pushToast);
      window.clearTimeout(leaveT);
      toasts.forEach((t) => window.clearTimeout(t.tm));
      rg.removeEventListener("pointerenter", onEnter);
      rg.removeEventListener("pointerleave", onLeave);
      rg.removeEventListener("focusin", onFocusIn);
      rg.removeEventListener("focusout", onFocusOut);
      rg.removeEventListener("keydown", onKeyDown);
      rg.innerHTML = "";
    };
  }, []);

  return (
    <div ref={rootRef} className="u435">
      <section ref={regionRef} className="u435-rg" aria-label="Thông báo" aria-live="polite" />
    </div>
  );
}
