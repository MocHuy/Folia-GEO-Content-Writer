// Lucian UX/UI Prompt #436 | MIT License (c) 2026 Seokwoooo | https://lucianlabs.dev/uxui-prompt/#436
import { useEffect, useId, useRef, useState, type KeyboardEvent, type RefObject } from "react";
import { createPortal } from "react-dom";
import "./DeleteConfirmDialog.css";

type Phase = "pre" | "open" | "deleting" | "archiving" | "gone";
type HoverIntent = "none" | "delete" | "archive";

export interface DeleteConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  confirmingLabel?: string;
  archiveLabel?: string;
  archivingLabel?: string;
  cancelLabel?: string;
  confirmDisabled?: boolean;
  archiveDisabled?: boolean;
  errorMessage?: string;
  noticeMessage?: string;
  fallbackFocus?: RefObject<HTMLElement | null>;
  onCancel: () => void;
  onConfirm: () => Promise<boolean>;
  onDeleted: () => void;
  onArchive?: () => Promise<boolean>;
  onArchived?: () => void;
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export default function DeleteConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Xóa bài viết",
  confirmingLabel = "Đang xóa…",
  archiveLabel = "Lưu trữ",
  archivingLabel = "Đang lưu trữ…",
  cancelLabel = "Hủy",
  confirmDisabled = false,
  archiveDisabled = false,
  errorMessage,
  noticeMessage,
  fallbackFocus,
  onCancel,
  onConfirm,
  onDeleted,
  onArchive,
  onArchived,
}: DeleteConfirmDialogProps) {
  const uid = useId();
  const [phase, setPhase] = useState<Phase>("pre");
  const [hoverIntent, setHoverIntent] = useState<HoverIntent>("none");
  const [liveMessage, setLiveMessage] = useState("");
  const prevFocusRef = useRef<HTMLElement | null>(null);
  const cancelBtnRef = useRef<HTMLButtonElement>(null);
  const archiveBtnRef = useRef<HTMLButtonElement>(null);
  const confirmBtnRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const timersRef = useRef<number[]>([]);
  const busyRef = useRef(false);

  const hasArchive = Boolean(onArchive && onArchived);

  const clearTimers = () => {
    for (const id of timersRef.current) window.clearTimeout(id);
    timersRef.current = [];
  };

  useEffect(() => {
    if (!open) {
      clearTimers();
      busyRef.current = false;
      setPhase("pre");
      setHoverIntent("none");
      setLiveMessage("");
      return;
    }
    prevFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPhase("pre");
    setHoverIntent("none");
    setLiveMessage("");
    busyRef.current = false;
    let raf2 = 0;
    const raf1 = window.requestAnimationFrame(() => {
      raf2 = window.requestAnimationFrame(() => {
        setPhase("open");
        cancelBtnRef.current?.focus({ preventScroll: true });
      });
    });
    return () => {
      window.cancelAnimationFrame(raf1);
      if (raf2) window.cancelAnimationFrame(raf2);
      clearTimers();
    };
  }, [open]);

  if (!open) return null;

  const restoreFocus = (target: HTMLElement | null) => {
    window.requestAnimationFrame(() => {
      if (target && target.isConnected) {
        target.focus({ preventScroll: true });
      }
    });
  };

  const handleCancel = () => {
    if (busyRef.current) return;
    busyRef.current = true;
    const prev = prevFocusRef.current;
    if (prefersReducedMotion()) {
      onCancel();
      restoreFocus(prev);
      return;
    }
    setPhase("gone");
    const timer = window.setTimeout(() => {
      onCancel();
      restoreFocus(prev);
    }, 240);
    timersRef.current.push(timer);
  };

  const runAction = async (
    kind: "deleting" | "archiving",
    execute: () => Promise<boolean>,
    onDone: () => void,
    doneAnnouncement: string,
  ) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setHoverIntent("none");
    const reduced = prefersReducedMotion();
    const startedAt = Date.now();
    setPhase(kind);

    const ok = await execute();
    if (!ok) {
      busyRef.current = false;
      setPhase("open");
      return;
    }

    const animDuration = reduced ? 160 : hasArchive ? 1380 : 1250;
    const waitMs = Math.max(0, animDuration - (Date.now() - startedAt));
    const afterAnim = window.setTimeout(() => {
      setLiveMessage(doneAnnouncement);
      setPhase("gone");
      const finishTimer = window.setTimeout(() => {
        onDone();
        restoreFocus(fallbackFocus?.current ?? prevFocusRef.current);
      }, reduced ? 40 : 280);
      timersRef.current.push(finishTimer);
    }, waitMs);
    timersRef.current.push(afterAnim);
  };

  const handleConfirm = () => {
    if (confirmDisabled) return;
    void runAction("deleting", onConfirm, onDeleted, "Đã xóa");
  };

  const handleArchive = () => {
    if (!onArchive || !onArchived || archiveDisabled) return;
    void runAction("archiving", onArchive, onArchived, "Đã lưu trữ");
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      if (phase === "deleting" || phase === "archiving" || phase === "gone") return;
      event.preventDefault();
      event.stopPropagation();
      handleCancel();
      return;
    }
    if (event.key === "Tab") {
      const focusables = [cancelBtnRef.current, archiveBtnRef.current, confirmBtnRef.current].filter(
        (el): el is HTMLButtonElement => Boolean(el && !el.disabled),
      );
      if (!focusables.length) return;
      const active = document.activeElement;
      if (event.shiftKey && active === focusables[0]) {
        event.preventDefault();
        focusables[focusables.length - 1].focus({ preventScroll: true });
      } else if (!event.shiftKey && active === focusables[focusables.length - 1]) {
        event.preventDefault();
        focusables[0].focus({ preventScroll: true });
      }
    }
  };

  const isLocked = phase === "deleting" || phase === "archiving" || phase === "gone";
  const trashClipId = `${uid}-trash-clip`;
  const archiveClipId = `${uid}-archive-clip`;
  const titleId = `${uid}-title`;
  const descId = `${uid}-desc`;

  const rootClass = [
    "u436",
    hasArchive ? "has-archive" : "",
    phase === "pre" ? "is-pre" : "",
    phase === "deleting" ? "is-del" : "",
    phase === "archiving" ? "is-arc" : "",
    phase === "gone" ? "is-gone" : "",
    hoverIntent === "delete" ? "hover-del" : "",
    hoverIntent === "archive" ? "hover-arc" : "",
  ]
    .filter(Boolean)
    .join(" ");

  const trashTile = (
    <div className="u436-ic u436-trash" aria-hidden="true">
      <svg viewBox="0 0 32 32">
        <defs>
          <clipPath id={trashClipId}>
            <rect x="-10" y="-30" width="52" height="40.5" />
          </clipPath>
        </defs>
        <g clipPath={`url(#${trashClipId})`}>
          <g className="doc">
            <path d="M12.5 -1.5h5l3 3v8h-8z" />
            <path d="M14.5 3.5h3.5M14.5 6h3.5" strokeWidth="1.2" />
          </g>
        </g>
        <g className="lid">
          <path d="M5.5 9.5h21" />
          <path d="M12.5 9V7a1.5 1.5 0 0 1 1.5-1.5h4A1.5 1.5 0 0 1 19.5 7v2" />
        </g>
        <g className="bd">
          <path d="M8 10.5l1.3 14.6a2.4 2.4 0 0 0 2.4 2.2h8.6a2.4 2.4 0 0 0 2.4-2.2L24 10.5" />
          <path d="M13.5 15v7.5M18.5 15v7.5" />
        </g>
      </svg>
    </div>
  );

  const archiveTile = (
    <div className="u436-ic u436-archive" aria-hidden="true">
      <svg viewBox="0 0 32 32">
        <defs>
          <clipPath id={archiveClipId}>
            <rect x="-10" y="-30" width="52" height="41" />
          </clipPath>
        </defs>
        <g clipPath={`url(#${archiveClipId})`}>
          <g className="adoc">
            <path d="M12 -1.5h5.2l3 3v8.2h-8.2z" />
            <path d="M14.2 3.5h3.6M14.2 6h3.6" strokeWidth="1.2" />
          </g>
        </g>
        <g className="alid">
          <rect x="4.8" y="8.6" width="22.4" height="4.4" rx="1.4" />
        </g>
        <g className="abd">
          <path d="M7.2 13v11.6a2.2 2.2 0 0 0 2.2 2.2h13.2a2.2 2.2 0 0 0 2.2-2.2V13" />
          <path d="M13 18.2h6" />
        </g>
      </svg>
    </div>
  );

  return createPortal(
    <div
      className={rootClass}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) handleCancel();
      }}
      onKeyDown={handleKeyDown}
    >
      <div
        ref={dialogRef}
        className="u436-d"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descId}
        tabIndex={-1}
      >
        {hasArchive ? (
          <div className="u436-stage" aria-hidden="true">
            {trashTile}
            <svg className="u436-trail is-left" viewBox="0 0 56 36">
              <path d="M52 20 Q28 31 5 11" />
            </svg>
            <div className="u436-paper">
              <svg viewBox="0 0 32 36">
                <path className="u436-paper-sheet" d="M6 3h13l7 7v22a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" />
                <path className="u436-paper-fold" d="M19 3v7h7" />
                <path className="u436-paper-lines" d="M9.5 16h13M9.5 21h13M9.5 26h8.5" />
              </svg>
            </div>
            <svg className="u436-trail is-right" viewBox="0 0 56 36">
              <path d="M4 20 Q28 31 51 11" />
            </svg>
            {archiveTile}
          </div>
        ) : (
          trashTile
        )}

        <h3 id={titleId}>{title}</h3>
        <p id={descId} className="u436-desc">
          {description}
        </p>

        {noticeMessage && (
          <p className="u436-alert" role="alert">
            {noticeMessage}
          </p>
        )}
        {errorMessage && (
          <p className="u436-alert" role="alert">
            {errorMessage}
          </p>
        )}

        <div className="u436-bs">
          <button
            ref={cancelBtnRef}
            type="button"
            className="u436-no"
            disabled={isLocked}
            onClick={handleCancel}
          >
            {cancelLabel}
          </button>
          {hasArchive && (
            <button
              ref={archiveBtnRef}
              type="button"
              className={`u436-arc${phase === "archiving" ? " is-busy" : ""}`}
              disabled={isLocked || archiveDisabled}
              onMouseEnter={() => {
                if (!isLocked) setHoverIntent("archive");
              }}
              onMouseLeave={() => setHoverIntent("none")}
              onFocus={() => {
                if (!isLocked) setHoverIntent("archive");
              }}
              onBlur={() => setHoverIntent("none")}
              onClick={handleArchive}
            >
              {phase === "archiving" ? archivingLabel : archiveLabel}
            </button>
          )}
          <button
            ref={confirmBtnRef}
            type="button"
            className={`u436-ok${phase === "deleting" ? " is-busy" : ""}`}
            disabled={isLocked || confirmDisabled}
            onMouseEnter={() => {
              if (!isLocked) setHoverIntent("delete");
            }}
            onMouseLeave={() => setHoverIntent("none")}
            onFocus={() => {
              if (!isLocked) setHoverIntent("delete");
            }}
            onBlur={() => setHoverIntent("none")}
            onClick={handleConfirm}
          >
            {phase === "deleting" ? confirmingLabel : confirmLabel}
          </button>
        </div>
      </div>
      <p className="u436-live" role="status">
        {liveMessage}
      </p>
    </div>,
    document.body,
  );
}
