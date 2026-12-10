import { useEffect, useState, type FormEvent } from 'react';
import { post } from '../../api';
import { sourceUrl } from './source-url';

type Assessment = {
  id: string; domain: string; outcome: string; reason?: string; organization?: string;
  trustTier: string | null; categories: string[]; domainProhibition?: boolean;
  checks?: { usage?: { outcome: string; scope: string; evidenceId: string; quote: string } };
};
type Decision = { domain: string; policyStatus: string; decisionReason: string };

export default function SourceDiscovery({ canEdit, refresh, initialUrl = '', embedded = false }: {
  canEdit: boolean; refresh: () => Promise<void>; initialUrl?: string; embedded?: boolean;
}) {
  const [url, setUrl] = useState(initialUrl);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  useEffect(() => { setUrl(initialUrl); setAssessment(null); setDecision(null); setMessage(''); }, [initialUrl]);

  async function assess(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setMessage(''); setAssessment(null); setDecision(null);
    try {
      const result = await post<{ assessment: Assessment }>('/research/discovery/assess', {
        url: sourceUrl(url), reassess: true,
      });
      const next = result.assessment;
      setAssessment(next);
      const usage = next.checks?.usage;
      const status = next.outcome === 'review_required' && usage?.outcome === 'allowed' && usage.scope === 'domain'
        && next.trustTier && next.organization ? 'allowlist'
        : next.domainProhibition ? 'blocklist' : null;
      if (canEdit && status) {
        // Server checks assessment age, evidence and affected articles again.
        const impact = await post<{ token: string }>('/research/manage/impact', { domain: next.domain });
        const saved = await post<{ decision: Decision }>('/research/discovery/decide', {
          assessmentId: next.id, policyStatus: status, impactToken: impact.token,
          reason: next.reason || 'Đã kiểm tra an toàn, quyền thu thập và metadata từ nội dung website.',
          ...(status === 'allowlist' && usage ? { usageEvidence: { evidenceId: usage.evidenceId, quote: usage.quote } } : {}),
        });
        setDecision(saved.decision);
      }
      await refresh();
    } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); }
  }

  const content = <>
    <form className="research-form" onSubmit={assess}>
      <label>URL cần đánh giá<input required type="text" inputMode="url" placeholder="example.org/bai-viet" value={url}
        disabled={busy} onChange={event => { setUrl(event.target.value); setAssessment(null); setDecision(null); setMessage(''); }} /></label>
      <button className="button button-primary" disabled={busy || !url.trim()}>{busy ? 'Đang đánh giá…' : 'Đánh giá tài liệu'}</button>
    </form>
    {busy && <p role="status">Đang đọc website và đánh giá tài liệu…</p>}
    {assessment && <section className="source-assessment-result" aria-label="Kết quả đánh giá tài liệu" role="status">
      <strong>{assessment.domain}</strong>
      <p>{decision ? decision.policyStatus === 'allowlist' ? 'Đã đưa vào Nguồn tin cậy' : 'Đã đưa vào Nguồn không uy tín'
        : 'Chưa đưa vào Nguồn tin cậy/Nguồn không uy tín'}</p>
      <p>{decision?.decisionReason || assessment.reason || (canEdit ? 'Chưa đủ căn cứ để quyết định cho toàn bộ tên miền.' : 'Cần người có quyền duyệt tài liệu xác nhận.')}</p>
      {assessment.organization && <small>{assessment.organization}{assessment.trustTier && ` · Độ tin cậy ${assessment.trustTier}`}</small>}
    </section>}
    {message && <p role="alert" className="error-inline">{message}</p>}
  </>;
  return embedded ? <div className="source-discovery-panel">{content}</div>
    : <details className="research-settings" open><summary>Xét duyệt tài liệu</summary>{content}</details>;
}
