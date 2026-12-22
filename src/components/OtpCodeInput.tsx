// Lucian UX/UI Prompt #406 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#406
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type CSSProperties,
  type KeyboardEvent,
} from "react";
import "./OtpCodeInput.css";

export type OtpCodeStatus = "idle" | "busy" | "error" | "success";

interface OtpCodeInputProps {
  id: string;
  label?: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  autoFocus?: boolean;
  required?: boolean;
  status?: OtpCodeStatus;
  errorSeq?: number;
  errorAnnouncement?: string;
  successAnnouncement?: string;
  onComplete?: (code: string) => void;
}

const LENGTH = 6;
const EMPTY = ["", "", "", "", "", ""];

function toDigits(value: string): string[] {
  const clean = value.replace(/\D/g, "").slice(0, LENGTH);
  return Array.from({ length: LENGTH }, (_, idx) => clean[idx] ?? "");
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export default function OtpCodeInput({
  id,
  label = "Mã OTP",
  value,
  onChange,
  disabled = false,
  autoFocus = false,
  required = false,
  status = "idle",
  errorSeq = 0,
  errorAnnouncement = "Mã xác thực chưa đúng",
  successAnnouncement = "Đã xác thực",
  onComplete,
}: OtpCodeInputProps) {
  const digits = toDigits(value);
  const [focusedIndex, setFocusedIndex] = useState<number>(-1);
  const [popTicks, setPopTicks] = useState<number[]>([0, 0, 0, 0, 0, 0]);
  const [errorVisual, setErrorVisual] = useState(false);
  const [shakeTick, setShakeTick] = useState(0);
  const [liveMessage, setLiveMessage] = useState("");
  const inputRefs = useRef<(HTMLInputElement | null)[]>([]);
  const clearTimerRef = useRef<number | null>(null);
  const prevDigitsRef = useRef<string[]>(digits);
  const lastErrorSeqRef = useRef(errorSeq);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const cancelPendingClear = useCallback(() => {
    if (clearTimerRef.current !== null) {
      window.clearTimeout(clearTimerRef.current);
      clearTimerRef.current = null;
    }
  }, []);

  const focusBox = useCallback((index: number) => {
    if (index < 0 || index >= LENGTH) {
      setFocusedIndex(-1);
      return;
    }
    setFocusedIndex(index);
    inputRefs.current[index]?.focus({ preventScroll: true });
  }, []);

  useEffect(() => {
    if (!autoFocus || disabled) return;
    const timer = window.setTimeout(() => {
      focusBox(0);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [autoFocus, disabled, focusBox]);

  useEffect(() => {
    return () => cancelPendingClear();
  }, [cancelPendingClear]);

  // Trigger pop animation whenever a digit newly enters a slot
  useEffect(() => {
    const prev = prevDigitsRef.current;
    const changed: number[] = [];
    for (let i = 0; i < LENGTH; i++) {
      if (digits[i] && digits[i] !== prev[i]) changed.push(i);
    }
    prevDigitsRef.current = digits;
    if (changed.length) {
      setPopTicks((ticks) => {
        const next = [...ticks];
        for (const i of changed) next[i] = (next[i] ?? 0) + 1;
        return next;
      });
    }
  }, [value]);

  // Error shake + auto-clear sequence matching Prompt #406 timings
  useEffect(() => {
    if (status !== "error" || errorSeq === lastErrorSeqRef.current) return;
    lastErrorSeqRef.current = errorSeq;
    cancelPendingClear();
    setErrorVisual(true);
    setShakeTick((n) => n + 1);
    setLiveMessage(errorAnnouncement);

    const clearDelay = prefersReducedMotion() ? 300 : 700;
    clearTimerRef.current = window.setTimeout(() => {
      clearTimerRef.current = null;
      onChangeRef.current("");
      setErrorVisual(false);
      focusBox(0);
    }, clearDelay);
  }, [status, errorSeq, errorAnnouncement, cancelPendingClear, focusBox]);

  // Success merge announcement
  useEffect(() => {
    if (status === "success") {
      cancelPendingClear();
      setErrorVisual(false);
      setFocusedIndex(-1);
      setLiveMessage(successAnnouncement);
    } else if (status === "busy") {
      cancelPendingClear();
      setErrorVisual(false);
      setFocusedIndex(-1);
    }
  }, [status, successAnnouncement, cancelPendingClear]);

  const locked = disabled || status === "busy" || status === "success";

  const commitDigits = (next: string[], focusTarget: number, fireComplete = false) => {
    cancelPendingClear();
    setErrorVisual(false);
    const joined = next.join("");
    onChange(joined);
    if (focusTarget < 0) {
      setFocusedIndex(-1);
      inputRefs.current[LENGTH - 1]?.blur();
    } else {
      focusBox(focusTarget);
    }
    if (fireComplete && joined.length === LENGTH) {
      onComplete?.(joined);
    }
  };

  const fillFrom = (startIndex: number, rawText: string, replaceAllIfShortFromZero = false) => {
    const incoming = rawText.replace(/\D/g, "").split("");
    if (!incoming.length) return;
    let start = startIndex;
    const next = [...digits];
    if (incoming.length >= LENGTH) {
      start = 0;
      for (let j = 0; j < LENGTH; j++) next[j] = incoming[j] ?? "";
    } else if (replaceAllIfShortFromZero && startIndex === 0 && incoming.length > 1) {
      for (let j = 0; j < LENGTH; j++) next[j] = incoming[j] ?? "";
    } else {
      incoming.forEach((char, offset) => {
        if (start + offset < LENGTH) next[start + offset] = char;
      });
    }
    const firstEmpty = next.indexOf("");
    if (firstEmpty < 0) {
      commitDigits(next, -1, true);
    } else {
      commitDigits(next, Math.max(firstEmpty, Math.min(LENGTH - 1, start + incoming.length)));
    }
  };

  const handleInputChange = (index: number, rawValue: string) => {
    if (locked) return;
    const clean = rawValue.replace(/\D/g, "");
    const old = digits[index];
    if (!clean) {
      const next = [...digits];
      next[index] = "";
      commitDigits(next, index);
      return;
    }
    // Support Playwright .fill("123456") / .fill("12345") and browser SMS one-time-code autofill on box 0
    if (index === 0 && clean.length >= 3) {
      fillFrom(0, clean, true);
      return;
    }
    let added = clean;
    if (old && clean.length > 1) {
      added = clean.startsWith(old)
        ? clean.slice(old.length)
        : clean.slice(0, clean.length - old.length) || clean;
    }
    fillFrom(index, added);
  };

  const handlePaste = (index: number, event: ClipboardEvent<HTMLInputElement>) => {
    const pasted = event.clipboardData?.getData("text");
    if (!pasted) return;
    event.preventDefault();
    if (!locked) fillFrom(index, pasted);
  };

  const handleKeyDown = (index: number, event: KeyboardEvent<HTMLInputElement>) => {
    if (locked) return;
    if (event.key === "Backspace") {
      event.preventDefault();
      const next = [...digits];
      if (next[index]) {
        next[index] = "";
        commitDigits(next, index);
      } else if (index > 0) {
        next[index - 1] = "";
        commitDigits(next, index - 1);
      }
    } else if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      focusBox(index - 1);
    } else if (event.key === "ArrowRight" && index < LENGTH - 1) {
      event.preventDefault();
      focusBox(index + 1);
    }
  };

  const isBusy = status === "busy";
  const isMerge = status === "success";
  const rowClasses = [
    "u406-row",
    errorVisual ? "is-err" : "",
    errorVisual && shakeTick > 0 ? "is-shake" : "",
    isBusy ? "is-busy" : "",
    isMerge ? "is-merge" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="ux u406">
      {label && (
        <label className="u406-label" htmlFor={id}>
          {label}
        </label>
      )}
      <div className="u406-wrap">
        <div
          key={shakeTick > 0 && errorVisual ? `shake-${shakeTick}` : "row"}
          className={rowClasses}
          role="group"
          aria-label="Mã xác thực 6 chữ số"
        >
          {EMPTY.map((_, index) => {
            const char = digits[index];
            const isFilled = Boolean(char);
            const isCurrent = focusedIndex === index && !locked;
            const boxStyle = {
              "--i": index,
              "--d": Math.abs(2.5 - index) * 2,
            } as CSSProperties;
            return (
              <div
                key={index}
                className={`u406-b${isFilled ? " is-fill" : ""}${isCurrent ? " is-cur" : ""}`}
                style={boxStyle}
              >
                <input
                  ref={(el) => {
                    inputRefs.current[index] = el;
                  }}
                  id={index === 0 ? id : undefined}
                  className="u406-in"
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  autoComplete={index === 0 ? "one-time-code" : "off"}
                  aria-label={index === 0 ? undefined : `Chữ số ${index + 1}`}
                  aria-invalid={errorVisual || undefined}
                  required={required && index === 0}
                  disabled={locked}
                  value={char}
                  onFocus={() => setFocusedIndex(index)}
                  onBlur={() => setFocusedIndex((cur) => (cur === index ? -1 : cur))}
                  onPointerDown={() => {
                    if (!locked) setFocusedIndex(index);
                  }}
                  onChange={(event) => handleInputChange(index, event.target.value)}
                  onPaste={(event) => handlePaste(index, event)}
                  onKeyDown={(event) => handleKeyDown(index, event)}
                />
                <span
                  key={popTicks[index] > 0 ? `g-${popTicks[index]}` : "g-0"}
                  className={`u406-g${char && popTicks[index] > 0 ? " is-pop" : ""}`}
                  aria-hidden="true"
                >
                  {char}
                </span>
              </div>
            );
          })}
        </div>
        <svg className="u406-ck" viewBox="0 0 60 60" aria-hidden="true">
          <circle cx="30" cy="30" r="30" />
          <path d="M18 30.5l8 8L42.5 22" />
        </svg>
      </div>
      <p className="u406-live" role="status">
        {liveMessage}
      </p>
    </div>
  );
}
