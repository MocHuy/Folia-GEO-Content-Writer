import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

type PickerSet = { key: string; label: string; topics: string[]; count: number; status?: string };

/** The set's own name opens the list of saved sets, newest first. With one set it is plain text. */
export default function PromptSetPicker({ sets, value, disabled, onChange }: {
  sets: PickerSet[]; value: string; disabled: boolean; onChange: (key: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const current = sets.find(item => item.key === value);
  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent) {
        if (event.key !== "Escape") return;
        setOpen(false);
        trigger.current?.focus();
      } else if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  useEffect(() => { if (disabled) setOpen(false); }, [disabled]);
  if (!current) return null;
  return <div className="brand-sets-current" tabIndex={-1} ref={box}
    onBlur={event => { if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
    <span>{current.key === sets[0].key ? "Bộ câu hỏi" : "Bộ câu hỏi cũ"}</span>
    {sets.length === 1 ? <strong>{current.label}</strong>
      : <button type="button" className="brand-sets-trigger" ref={trigger} aria-expanded={open} disabled={disabled}
        title={`Xem ${sets.length} bộ đã lưu`} onClick={() => setOpen(state => !state)}>
        <strong>{current.label}</strong><ChevronDown size={16} aria-hidden="true" />
      </button>}
    {open && <ul className="brand-sets-menu" aria-label="Các bộ câu hỏi đã lưu">
      {sets.map((item, index) => <li key={item.key}>
        <button type="button" aria-current={item.key === value ? "true" : undefined}
          onClick={() => { setOpen(false); if (item.key !== value) onChange(item.key); else trigger.current?.focus(); }}>
          <span className="brand-sets-menu-name"><b>{item.label}</b>{index === 0 && <small>Mới nhất</small>}</span>
          <span className="brand-sets-menu-count">{item.count} câu</span>
          <span className="brand-sets-menu-topics" title={item.topics.join(", ")}>{item.status && `${item.status}. `}{item.topics.join(", ")}</span>
          {item.key === value && <Check size={16} aria-hidden="true" />}
        </button>
      </li>)}
    </ul>}
  </div>;
}
