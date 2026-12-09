import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

export default function QuickTopics({ values, topics, disabled, save }: {
  values: string[]; topics: string[]; disabled: boolean; save: (values: string[]) => Promise<void>;
}) {
  const [position, setPosition] = useState<{ left: number; top: number } | null>(null);
  const [draft, setDraft] = useState(values);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const saving = useRef(false);
  const commit = async () => {
    if (saving.current) return;
    if (JSON.stringify(draft) === JSON.stringify(values)) { setPosition(null); return; }
    saving.current = true; setBusy(true); setError('');
    try { await save(draft); setPosition(null); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { saving.current = false; setBusy(false); }
  };
  useEffect(() => {
    if (!position) return;
    const outside = (event: PointerEvent) => {
      if (!panel.current?.contains(event.target as Node) && !trigger.current?.contains(event.target as Node)) void commit();
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  });
  return <>
    <button ref={trigger} type="button" className="source-topic-trigger" disabled={disabled || busy}
      aria-label="Chọn chủ đề" aria-expanded={!!position} onClick={() => {
        if (position) { void commit(); return; }
        const rect = trigger.current!.getBoundingClientRect();
        setDraft(values); setError('');
        setPosition({ left: Math.max(8, Math.min(rect.right + 8, window.innerWidth - 292)), top: Math.max(8, Math.min(rect.top, window.innerHeight - 320)) });
      }}>{values.length ? values.map(v => v.replaceAll('_', ' ')).join(', ') : 'Chưa gán'}</button>
    {position && createPortal(<div ref={panel} role="dialog" aria-label="Chọn chủ đề tài liệu" className="source-quick-topics"
      style={position} onKeyDown={e => {
        if (e.key === 'Enter') { e.preventDefault(); void commit(); }
        if (e.key === 'Escape') { e.preventDefault(); setPosition(null); trigger.current?.focus(); }
      }}>
      <strong>Chủ đề</strong><div className="source-quick-topic-options">{topics.map((topic, i) => <button key={topic} type="button"
        autoFocus={i === 0} aria-pressed={draft.includes(topic)} disabled={busy} onClick={() => setDraft(current => current.includes(topic)
          ? current.filter(v => v !== topic) : [...current, topic])}>{topic.replaceAll('_', ' ')}</button>)}</div>
      <small>{busy ? 'Đang lưu…' : 'Enter hoặc bấm ra ngoài để lưu · Esc để hủy'}</small>
      {error && <p role="alert">{error}</p>}
    </div>, document.body)}
  </>;
}
