import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { CalendarDays, ChevronLeft, ChevronRight, Pencil, Plus, X } from "lucide-react";
import type { Calendar, CalendarItem } from "./ContentCalendar";
import "./calendar-layout.css";

const DAY = 86_400_000;
const WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const weeks = [1, 2, 3, 4];
const dateValue = (day: string) => new Date(`${day}T00:00:00Z`);
const add = (date: Date, days: number) => new Date(date.getTime() + days * DAY);
const dayKey = (value: Date) => value.toISOString().slice(0, 10);
const format = new Intl.DateTimeFormat("vi-VN", { day: "numeric", month: "numeric", timeZone: "UTC" });
const full = new Intl.DateTimeFormat("vi-VN", { weekday: "long", day: "numeric", month: "numeric", year: "numeric", timeZone: "UTC" });

const statuses: Record<string, string> = {
  todo: "Chưa chạy", researching: "Tìm nguồn", drafting: "Đang xử lý",
  review: "Chờ duyệt", approved: "Đã duyệt", failed: "Lỗi xử lý", deleted: "Đã xóa bài",
};

export const calendarToday = () => new Date().toLocaleDateString("sv-SE", {timeZone: "Asia/Ho_Chi_Minh"});

export function localClockNow(): { today: string; hour: number; minute: number } {
  const now = new Date();
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(now);
  const pick = (type: string) => parts.find((part) => part.type === type)?.value ?? "00";
  return {
    today: `${pick("year")}-${pick("month")}-${pick("day")}`,
    hour: Number(pick("hour")) % 24,
    minute: Number(pick("minute")),
  };
}

export function defaultPublishTimeForDate(
  isoDate: string,
  leadHours = 5,
): { time: string; isTodayLead: boolean; overflowedMidnight: boolean } {
  const { today, hour, minute } = localClockNow();
  if (isoDate === today) {
    const shiftedHour = hour + leadHours;
    if (shiftedHour < 24) {
      return {
        time: `${String(shiftedHour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`,
        isTodayLead: true,
        overflowedMidnight: false,
      };
    }
    return {
      time: "23:59",
      isTodayLead: true,
      overflowedMidnight: true,
    };
  }
  return {
    time: "00:00",
    isTodayLead: false,
    overflowedMidnight: false,
  };
}

export function nextLocalDay() {
  return dayKey(add(dateValue(calendarToday()), 1));
}

function daysInView(startDate: string, endDate: string) {
  const from = dateValue(startDate);
  const to = dateValue(endDate);
  const monday = (day: Date) => add(day, -((day.getUTCDay() + 6) % 7));
  const firstOfMonth = new Date(from.getTime());
  firstOfMonth.setUTCDate(1);
  const monthStart = monday(firstOfMonth);
  const leading = add(monthStart, 41) >= to ? monthStart : add(monday(from), -7);
  const startOffset = Math.round((from.getTime() - leading.getTime()) / DAY);
  const days = Math.round((to.getTime() - from.getTime()) / DAY) + 1;
  const count = Math.max(42, Math.ceil((days + startOffset) / 7) * 7);
  return Array.from({ length: count }, (_, index) => {
    const date = add(leading, index);
    const offset = index - startOffset;
    const week = offset >= 0 && offset < days ? Math.floor(offset / 7) + 1 : 0;
    return { date, week, offset };
  });
}

const monthLabel = new Intl.DateTimeFormat("vi-VN", { month: "long", year: "numeric", timeZone: "UTC" });

export function TimeSelect({
  value,
  disabled = false,
  ariaLabel,
  onChange,
}: {
  value: string;
  disabled?: boolean;
  ariaLabel: string;
  onChange: (nextTime: string) => void;
}) {
  const [rawHour = "00", rawMinute = "00"] = (value || "00:00").split(":");
  const hour = /^\d{2}$/.test(rawHour) ? rawHour : "00";
  const minute = /^\d{2}$/.test(rawMinute) ? rawMinute : "00";
  return (
    <span className="calendar-time-select" role="group" aria-label={ariaLabel}>
      <select
        className="select-sm"
        aria-label={`${ariaLabel}, giờ`}
        value={hour}
        disabled={disabled}
        onChange={(event) => onChange(`${event.target.value}:${minute}`)}
      >
        {Array.from({ length: 24 }, (_, idx) => {
          const item = String(idx).padStart(2, "0");
          return (
            <option key={item} value={item}>
              {item}
            </option>
          );
        })}
      </select>
      <span className="calendar-time-sep" aria-hidden="true">:</span>
      <select
        className="select-sm"
        aria-label={`${ariaLabel}, phút`}
        value={minute}
        disabled={disabled}
        onChange={(event) => onChange(`${hour}:${event.target.value}`)}
      >
        {Array.from({ length: 60 }, (_, idx) => {
          const item = String(idx).padStart(2, "0");
          return (
            <option key={item} value={item}>
              {item}
            </option>
          );
        })}
      </select>
    </span>
  );
}

export function CalendarStartPicker({
  value,
  disabled,
  onChange,
  firstTime,
  defaultTime,
  onFirstTimeChange,
  onDefaultTimeChange,
  singleMode = false,
}: {
  value: string;
  disabled: boolean;
  onChange: (date: string) => void;
  firstTime?: string;
  defaultTime?: string;
  onFirstTimeChange?: (time: string) => void;
  onDefaultTimeChange?: (time: string) => void;
  singleMode?: boolean;
}) {
  function firstOfMonth(date: Date) {
    const first = new Date(date);
    first.setUTCDate(1);
    return first;
  }
  const today = calendarToday();
  const [month, setMonth] = useState(() => firstOfMonth(dateValue(value >= today ? value : today)));
  const beginning = add(month, -((month.getUTCDay() + 6) % 7));
  const days = Array.from({ length: 42 }, (_, index) => add(beginning, index));
  const leadInfo = defaultPublishTimeForDate(value);

  function changeMonth(delta: number) {
    const target = new Date(month);
    target.setUTCMonth(month.getUTCMonth() + delta);
    if (target >= firstOfMonth(dateValue(today))) setMonth(target);
  }

  return <div className="calendar-layout calendar-start-picker">
    <p className="content-calendar-note">
      {singleMode ? "Nhấn vào một ngày để chọn ngày đăng bài." : "Nhấn vào một ngày để chọn ngày bắt đầu lên lịch."}
    </p>
    <div className="calendar-board">
      <div className="calendar-board-header">
        <strong aria-live="polite"><CalendarDays size={15} aria-hidden="true" /> {monthLabel.format(month)}</strong>
        <div className="calendar-start-month-controls">
          <button type="button" disabled={disabled || month <= firstOfMonth(dateValue(today))} aria-label="Tháng trước" onClick={() => changeMonth(-1)}>
            <ChevronLeft size={16} aria-hidden="true" />
          </button>
          <button type="button" disabled={disabled} aria-label="Tháng sau" onClick={() => changeMonth(1)}>
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        </div>
      </div>
      <div className="calendar-grid" role="group" aria-label={singleMode ? "Chọn ngày đăng bài" : "Chọn ngày bắt đầu lên lịch"}>
        {WEEKDAYS.map(day => <span key={day} className="calendar-weekday" aria-hidden="true">{day}</span>)}
        {days.map((day, index) => {
          const key = dayKey(day);
          const past = key < today;
          return <button key={key} type="button" disabled={disabled || past} className="calendar-day"
            data-start-day={key} data-start-past={past || undefined}
            aria-current={key === today ? "date" : undefined}
            aria-label={full.format(day)} aria-pressed={!past && key === value}
            data-start-adjacent={day.getUTCMonth() !== month.getUTCMonth() || undefined}
            onClick={() => { onChange(key); setMonth(firstOfMonth(day)); }}
            onKeyDown={event => {
              const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
              if (!step) return;
              event.preventDefault();
              for (let next = index + step; days[next]; next += step) {
                const target = event.currentTarget.parentElement?.querySelector<HTMLButtonElement>(
                  `[data-start-day="${dayKey(days[next])}"]:not(:disabled)`);
                if (target) { target.focus(); break; }
              }
            }}>
            <span>{day.getUTCDate()}</span>
          </button>;
        })}
      </div>
    </div>
    {firstTime !== undefined && onFirstTimeChange && (
      <div className="calendar-time-panel">
        <div className="calendar-time-fields">
          <div className="calendar-time-field">
            <span>{singleMode ? "Giờ đăng dự kiến" : `Bài đầu (${format.format(dateValue(value))})`}</span>
            <TimeSelect
              value={firstTime}
              disabled={disabled}
              ariaLabel={singleMode ? "Giờ đăng dự kiến" : "Giờ đăng bài đầu tiên"}
              onChange={onFirstTimeChange}
            />
          </div>
          {!singleMode && defaultTime !== undefined && onDefaultTimeChange && (
            <div className="calendar-time-field">
              <span>Các ngày sau</span>
              <TimeSelect
                value={defaultTime}
                disabled={disabled}
                ariaLabel="Giờ đăng các ngày sau"
                onChange={onDefaultTimeChange}
              />
            </div>
          )}
        </div>
        <p className="calendar-time-hint">
          {leadInfo.isTodayLead
            ? leadInfo.overflowedMidnight
              ? "Chọn hôm nay cộng 5 giờ trừ hao viết bài đã chạm cuối ngày (23:59). Bài chỉ đăng sau khi bạn duyệt."
              : `Chọn hôm nay tự cộng 5 giờ trừ hao viết bài (${leadInfo.time}). Các ngày sau mặc định 00:00 nếu đã duyệt.`
            : singleMode
              ? "Ngày hôm sau mặc định 00:00 sáng, chỉ tự đăng sau khi bài đã được duyệt."
              : "Các ngày sau mặc định 00:00 sáng (chỉ tự đăng sau khi bài đã được duyệt)."}
        </p>
      </div>
    )}
    {!singleMode && (
      <p className="content-calendar-note" aria-live="polite">
        {value >= today ? <strong>Bắt đầu {format.format(dateValue(value))}.</strong>
          : <strong>Chọn một ngày từ hôm nay trở đi.</strong>} Folia gợi ý 8 ngày viết trong 4 tuần.
      </p>
    )}
  </div>;
}

type Choice = { kind: "move"; item: CalendarItem } | { kind: "add" };

export function CalendarLayout({ plan, busy, reveal, onChange, onStartDateChange, progress }: {
  plan: Calendar;
  busy: boolean;
  reveal: boolean;
  progress?: ReactNode;
  onChange: (day: string, id?: string) => Promise<boolean>;
  onStartDateChange: (day: string) => Promise<boolean>;
}) {
  const [choice, setChoice] = useState<Choice>();
  const [draftStart, setDraftStart] = useState<string | null>(null);
  const startButton = useRef<HTMLButtonElement>(null);
  const [announcement, setAnnouncement] = useState("");
  const board = useRef<HTMLDivElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const focusAfter = useRef<string | undefined>(undefined);
  const cardNodes = useRef(new Map<string, HTMLElement>());
  const positions = useRef(new Map<string, DOMRect>());
  const sorted = [...plan.items]
    .filter((item) => item.status !== "deleted")
    .sort((a, b) => a.plannedFor.localeCompare(b.plannedFor));
  const indexed = new Map(sorted.map((item, index) => [item.plannedFor,
    { item, index, tone: sorted.slice(0, index).filter(other => other.week === item.week).length }]));
  const editable = plan.status === "planned";
  const today = calendarToday();
  const focusWeek = choice?.kind === "move" ? choice.item.week : undefined;
  const visible = daysInView(plan.startDate, plan.endDate);

  useLayoutEffect(() => {
    if (!positions.current.size) return;
    const previous = positions.current;
    positions.current = new Map();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    cardNodes.current.forEach((el, id) => {
      const current = el.getBoundingClientRect();
      const before = previous.get(id);
      if (!before) {
        el.animate([{opacity: 0, transform: "translateY(8px)"}, {opacity: 1, transform: "none"}], {duration: 200});
        return;
      }
      const x = before.left - current.left, y = before.top - current.top;
      if (x || y) el.animate([{transform: `translate(${x}px, ${y}px)`}, {transform: "none"}],
        {duration: 320, easing: "cubic-bezier(.22,.8,.24,1)"});
    });
  }, [plan.items]);

  useLayoutEffect(() => {
    if (!choice) return;
    const first = board.current?.querySelector<HTMLButtonElement>("button[data-day]:not(:disabled)");
    first?.focus({preventScroll: true});
    board.current?.scrollIntoView({block: "nearest", behavior: "instant"});
  }, [choice]);

  useLayoutEffect(() => {
    if (choice || !focusAfter.current) return;
    const id = focusAfter.current;
    focusAfter.current = undefined;
    (id === "add" ? addButton.current : cardNodes.current.get(id)?.querySelector("button"))?.focus({preventScroll: true});
  }, [choice]);

  function endChoice() {
    focusAfter.current = choice?.kind === "move" ? choice.item.articleId : "add";
    setChoice(undefined);
  }

  async function applyStartDate() {
    if (!draftStart || draftStart < calendarToday() || busy) return;
    if (draftStart === plan.startDate || await onStartDateChange(draftStart)) {
      setDraftStart(null);
      setAnnouncement(`Ngày bắt đầu: ${format.format(dateValue(draftStart))}.`);
      startButton.current?.focus({preventScroll: true});
    }
  }

  async function pick(day: string) {
    if (busy || !choice || day < calendarToday()) return;
    positions.current = new Map([...cardNodes.current].map(([id, node]) => [id, node.getBoundingClientRect()]));
    if (await onChange(day, choice.kind === "move" ? choice.item.articleId : undefined)) {
      setAnnouncement(`${choice.kind === "move" ? "Đã chuyển sang" : "Đã thêm"} ngày ${format.format(dateValue(day))}.`);
      endChoice();
    } else {
      positions.current.clear();
    }
  }

  return <div className="calendar-layout" onKeyDown={(event) => {
    if (event.key === "Escape" && choice && !busy) {
      event.stopPropagation();
      endChoice();
    }
  }}>
    {draftStart !== null ? <form className="calendar-start-editor" onSubmit={event => {
        event.preventDefault();
        void applyStartDate();
      }} onKeyDown={event => {
        if (event.key !== "Escape" || busy) return;
        event.stopPropagation();
        setDraftStart(null);
      }}>
        <CalendarStartPicker value={draftStart} disabled={busy} onChange={setDraftStart} />
        <div className="calendar-start-editor-actions">
          <button type="button" className="button button-secondary" disabled={busy}
            onClick={() => setDraftStart(null)}>Hủy đổi ngày</button>
          <button type="submit" className="button button-primary" disabled={!draftStart || draftStart < today || busy}>Áp dụng</button>
        </div>
      </form> : <div ref={board} className="calendar-board" aria-label="Lịch dự kiến bốn tuần" data-reveal={reveal || undefined}>
      <div className="calendar-board-header">
        <div><strong><CalendarDays size={15} aria-hidden="true" /> {format.format(dateValue(plan.startDate))} đến {format.format(dateValue(plan.endDate))}</strong>
          <small>{dateValue(plan.endDate).getUTCFullYear()}</small>
          {editable && <button ref={startButton} type="button" className="calendar-start-pencil"
            aria-label="Đổi ngày bắt đầu" aria-expanded={draftStart !== null} disabled={busy}
            onClick={() => { setChoice(undefined); setDraftStart(value => value === null ? (plan.startDate < today ? today : plan.startDate) : null); }}>
            <Pencil size={14} aria-hidden="true" />
          </button>}
        </div>
        <span>{sorted.length} ngày</span>
      </div>
      <div className="calendar-grid" role="group" aria-label="Ngày trong lịch">
        {WEEKDAYS.map(day => <span key={day} className="calendar-weekday" aria-hidden="true">{day}</span>)}
        {visible.map(({ date, week, offset }, index) => {
          const day = dayKey(date);
          const entry = indexed.get(day);
          const allowed = !!choice && !!week && day >= today && (!focusWeek || week === focusWeek) && !entry;
          const left = index % 7 === 0 || offset % 7 === 0;
          const right = index % 7 === 6 || offset % 7 === 6;
          return <button key={day} type="button" data-day={day} data-week={week || undefined}
            data-edge={left && right ? "both" : left ? "left" : right ? "right" : undefined}
            data-tone={entry ? entry.tone % 2 : undefined}
            data-muted={!!choice && !!focusWeek && week !== focusWeek || undefined}
            data-picked={!!entry || undefined}
            data-selectable={allowed || undefined}
            style={entry ? {"--mark-delay": `${Math.min(entry.index, 7) * 54}ms`} as React.CSSProperties : undefined}
            onKeyDown={event => {
              const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
              if (!step) return;
              event.preventDefault();
              for (let next = index + step; next >= 0 && next < visible.length; next += step) {
                const candidate = board.current?.querySelector<HTMLButtonElement>(
                  `button[data-day="${dayKey(visible[next].date)}"]:not(:disabled)`);
                if (candidate) { candidate.focus(); break; }
              }
            }}
            className="calendar-day" disabled={!editable || busy || (choice ? !allowed : !entry)}
            aria-label={`${full.format(date)}${week ? `, tuần ${week}` : ""}${entry ? `, ${entry.item.title}` : ""}`}
            onClick={() => choice ? void pick(day) : entry && setChoice({kind: "move", item: entry.item})}>
            <span>{date.getUTCDate()}{date.getUTCDate() === 1 && !entry && <sup>/{date.getUTCMonth() + 1}</sup>}</span>
          </button>;
        })}
      </div>
    </div>}
    {progress ? <div className="calendar-inline-progress">{progress}</div> : <>
    <div className="calendar-tools">
      <p role="status">{choice?.kind === "move" ? `Chọn ngày trống trong tuần ${choice.item.week}.`
        : choice?.kind === "add" ? "Chọn một ngày trống trong bốn tuần."
          : editable ? "Bấm vào một ô bài để đổi ngày." : "Lịch tạo bài đã bắt đầu, không thể đổi ngày."}</p>
      {editable && draftStart === null && (choice
        ? <button type="button" className="button button-secondary" disabled={busy} onClick={endChoice}><X size={14} /> Hủy chọn</button>
        : <button type="button" ref={addButton} className="button button-secondary" disabled={busy || sorted.length >= 28}
            onClick={() => setChoice({kind: "add"})}><Plus size={15} /> Thêm ngày</button>)}
    </div>
    <span className="sr-only" aria-live="polite">{announcement}</span>
    <div className="calendar-week-stack" role="region" aria-label="Danh sách ngày theo tuần" tabIndex={0}>
      {weeks.map(week => {
        const start = add(dateValue(plan.startDate), 7 * (week - 1));
        return <section key={week} className="calendar-week-band" data-week={week} data-active={focusWeek === week || undefined}>
          <header><h3>Tuần {week}</h3><span>{format.format(start)} đến {format.format(add(start, 6))}</span></header>
          <ul>{sorted.filter(item => item.week === week).map((item, index) => (
            <li key={item.articleId} data-card={item.articleId} data-tone={index % 2}
              ref={node => { if (node) cardNodes.current.set(item.articleId, node); else cardNodes.current.delete(item.articleId); }}>
              <button type="button" disabled={!editable || busy} title={item.title} aria-pressed={choice?.kind === "move" && choice.item.articleId === item.articleId}
                onClick={() => setChoice({kind: "move", item})} aria-label={`Đổi ngày ${format.format(dateValue(item.plannedFor))}: ${item.title}`}>
                <span className="calendar-slot-date">
                  <time dateTime={item.plannedFor}>{format.format(dateValue(item.plannedFor))}</time>
                  {editable && <Pencil size={12} aria-hidden="true" />}
                </span>
                <strong>{item.title}</strong>
                {!editable && <small>{statuses[item.status] ?? item.status}</small>}
                {item.checkpoint?.error && <small className="error-inline">{item.checkpoint.error}</small>}
              </button>
            </li>
          ))}</ul>
        </section>;
      })}
    </div>
    </>}
  </div>;
}
