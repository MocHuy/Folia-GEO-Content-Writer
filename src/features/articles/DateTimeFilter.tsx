import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight, X } from 'lucide-react';

const pad = (value: number) => String(value).padStart(2, '0');
const localDay = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
const display = (value: string) => value ? new Intl.DateTimeFormat('vi-VN', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
}).format(new Date(value)) : 'Chọn ngày và giờ';

export default function DateTimeFilter({ label, value = '', onChange, dateOnly = false, disabled = false }: {
  label: string; value?: string; onChange: (value: string) => void; dateOnly?: boolean; disabled?: boolean;
}) {
  const root = useRef<HTMLDetailsElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const initial = value ? new Date(value) : new Date();
  const [month, setMonth] = useState(new Date(initial.getFullYear(), initial.getMonth(), 1));
  const [draft, setDraft] = useState(value);
  const [position, setPosition] = useState({ top: 0, left: 0 });
  const [time, setTime] = useState(value.slice(11) || (label === 'Đến' ? '23:59' : '00:00'));
  useLayoutEffect(() => {
    if (!root.current?.open || !popup.current) return;
    const bounds = root.current.getBoundingClientRect();
    const { height, width } = popup.current.getBoundingClientRect();
    const top = Math.max(12, Math.min(
      innerHeight - bounds.bottom >= height + 18 ? bounds.bottom + 6 : bounds.top - height - 6,
      innerHeight - height - 12));
    const left = Math.max(12, Math.min(bounds.left, innerWidth - width - 12));
    setPosition(current => current.top === top && current.left === left ? current : { top, left });
  });
  useEffect(() => {
    const close = (event: PointerEvent) => {
      if (root.current?.open && !root.current.contains(event.target as Node)) root.current.open = false;
    };
    const escape = (event: KeyboardEvent) => {
      const activeDialog = event.target instanceof Element ? event.target.closest('[role="dialog"]') : null;
      const calendarDialog = root.current?.closest('[role="dialog"]') ?? null;
      if (event.key === 'Escape' && !event.defaultPrevented && root.current?.open && activeDialog === calendarDialog) {
        event.preventDefault();
        event.stopPropagation();
        root.current.open = false;
        root.current.querySelector('summary')?.focus({ preventScroll: true });
      }
    };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', escape, true);
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', escape, true); };
  }, []);
  const start = (month.getDay() + 6) % 7;
  const total = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  function apply() {
    onChange(draft ? dateOnly ? draft.slice(0, 10) : `${draft.slice(0, 10)}T${time}` : '');
    if (root.current) { root.current.open = false; root.current.querySelector('summary')?.focus(); }
  }
  return <details className="date-time-filter" ref={root} onToggle={event => {
    if (event.currentTarget.open) {
      setDraft(value); setTime(value.slice(11) || (label === 'Đến' ? '23:59' : '00:00'));
      const date = value ? new Date(value) : new Date();
      setMonth(new Date(date.getFullYear(), date.getMonth(), 1));
      const bounds = event.currentTarget.getBoundingClientRect();
      const top = innerHeight - bounds.bottom >= 420 ? bounds.bottom + 6
        : bounds.top >= 420 ? bounds.top - 420 : Math.max(12, innerHeight - 420);
      setPosition({ top, left: Math.max(12, Math.min(bounds.left, innerWidth - 292)) });
    }
  }}>
    <summary data-plain aria-disabled={disabled} aria-label={dateOnly ? label : `${label} thời điểm cập nhật`}
      onClick={event => { if (disabled) event.preventDefault(); }}>
      <CalendarDays size={14} /><span>{value ? `${dateOnly ? '' : label + ' '}${dateOnly ? new Date(value + 'T12:00').toLocaleDateString('vi-VN') : display(value)}` : dateOnly ? 'Chọn ngày' : `${label} ngày`}</span>
    </summary>
    <div ref={popup} className="date-time-popover"
      style={{ top: position.top, left: `min(${position.left}px, max(12px, 100vw - 292px))` }}
      role="group" aria-label={dateOnly ? label : `${label} thời điểm cập nhật`}>
      <div className="calendar-month">
        <button type="button" aria-label="Tháng trước" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft size={16} /></button>
        <strong aria-live="polite">{month.toLocaleDateString('vi-VN', { month: 'long', year: 'numeric' })}</strong>
        <button type="button" aria-label="Tháng sau" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight size={16} /></button>
      </div>
      <div className="calendar-days">
        {['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'].map(day => <span key={day}>{day}</span>)}
        {Array.from({ length: start }, (_, i) => <span key={`empty-${i}`} />)}
        {Array.from({ length: total }, (_, i) => {
          const day = localDay(new Date(month.getFullYear(), month.getMonth(), i + 1));
          return <button key={day} type="button" aria-label={day} aria-pressed={draft.slice(0, 10) === day}
            aria-current={day === localDay(new Date()) ? 'date' : undefined}
            onKeyDown={event => {
              const offset = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
              if (offset) {
                const target = event.currentTarget.parentElement?.querySelector<HTMLButtonElement>(`button[aria-label="${localDay(new Date(month.getFullYear(), month.getMonth(), i + 1 + offset))}"]`);
                if (target) { event.preventDefault(); target.focus(); }
              }
            }} onClick={() => setDraft(`${day}T${time}`)}>{i + 1}</button>;
        })}
      </div>
      {!dateOnly && <div className="calendar-time">
        <div className="time-picker-fields">
          <label>Giờ<select className="select-sm" aria-label={`${label} giờ`} value={time.slice(0, 2)} onChange={event => setTime(`${event.target.value}:${time.slice(3)}`)}>
            {Array.from({ length: 24 }, (_, i) => <option key={i} value={pad(i)}>{pad(i)}</option>)}
          </select></label>
          <label>Phút<select className="select-sm" aria-label={`${label} phút`} value={time.slice(3)} onChange={event => setTime(`${time.slice(0, 2)}:${event.target.value}`)}>
            {Array.from({ length: 60 }, (_, i) => <option key={i} value={pad(i)}>{pad(i)}</option>)}
          </select></label>
        </div>
        <button className="text-link" type="button" onClick={() => setDraft(`${localDay(new Date())}T${time}`)}>Hôm nay</button>
      </div>}
      <div className="calendar-footer">
        <button type="button" className="text-link" onClick={() => { onChange(''); if (root.current) root.current.open = false; }}><X size={13} /> Xóa</button>
        <button type="button" className="button button-primary" disabled={!draft} onClick={apply}>Áp dụng</button>
      </div>
      {!draft && <p className="muted">Chọn ngày để áp dụng.</p>}
    </div>
  </details>;
}
