import { useEffect, useRef, useState } from 'react';
import type { Claim } from '../../types';

export type RepairDraft = { text: string; citations: { sourceId: string; chunkId: string }[] };
export default function ClaimRepair({ claim, onRepair, onSave, onNext }: {
  claim: Claim;
  onRepair?: (id: string, mode: string) => Promise<RepairDraft>;
  onSave: (id: string, text: string, citations: RepairDraft['citations']) => Promise<void>;
  onNext: () => void;
}) {
  const [draft, setDraft] = useState<RepairDraft | null>(null);
  const [busy, setBusy] = useState<'ai' | 'save' | null>(null);
  const [error, setError] = useState('');
  const request = useRef(0);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => () => { request.current++; }, []);
  function cancel() {
    request.current++;
    setDraft(null); setBusy(null); setError('');
  }
  async function repair(mode: string) {
    const token = ++request.current;
    setBusy('ai'); setError('');
    try {
      const result = await onRepair!(claim.id, mode);
      if (token === request.current) setDraft(result);
    } catch (e) {
      if (token === request.current) setError(e instanceof Error ? e.message : 'Chưa tạo được bản sửa.');
    } finally {
      if (token === request.current) setBusy(null);
    }
  }
  async function save() {
    if (!draft) return;
    setBusy('save'); setError('');
    try {
      await onSave(claim.id, draft.text, draft.citations);
      onNext();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Chưa lưu được bản sửa.');
    } finally { setBusy(null); }
  }
  return <details className="claim-repair-options" open>
    <summary>Chỉnh sửa</summary>
    <div className="claim-repair-modes">
      <button type="button" className="button button-secondary" disabled={!!busy} onClick={() => {
        setDraft({ text: claim.text, citations: [] }); setError('');
        requestAnimationFrame(() => input.current?.focus());
      }}>Chỉnh sửa thủ công</button>
      {onRepair && ['Bỏ số liệu không kiểm chứng được', 'Chuyển thành câu định tính', 'Viết lại theo nguồn'].map(mode =>
        <button type="button" key={mode} className="button button-secondary" disabled={!!busy} onClick={() => void repair(mode)}>{mode}</button>)}
    </div>
    {busy === 'ai' && <p role="status">Bé Gạo đang sửa bằng AI…</p>}
    <textarea ref={input} aria-label="Nội dung sau khi chỉnh" placeholder="Nội dung sau khi chỉnh"
      value={draft?.text || ''} disabled={!draft || !!busy} maxLength={5000}
      onChange={event => setDraft({ text: event.target.value, citations: [] })} />
    {draft && !draft.text.trim() && <p>Câu này sẽ được bỏ khỏi bài khi lưu.</p>}
    {error && <p role="alert">{error}</p>}
    <div className="claim-repair-footer">
      <button type="button" className="button button-secondary" disabled={busy === 'save'} onClick={cancel}>Hủy</button>
      <button type="button" className="button button-primary" disabled={!draft || !!busy} onClick={() => void save()}>
        {busy === 'save' ? 'Đang lưu…' : 'Lưu và tiếp tục'}
      </button>
    </div>
    {!draft && !busy && <p className="evidence-caption">Chọn cách chỉnh sửa để tạo nội dung trước khi lưu.</p>}
  </details>;
}
