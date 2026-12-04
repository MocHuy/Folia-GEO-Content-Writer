import { useEffect, useState } from 'react';
import { api, post, currentNewsroomId } from '../../api';

type Evidence = { id: string; url: string; excerpt: string; purpose?: string };
type Assessment = { id: string; domain: string; outcome: string; reason?: string; checkedAt?: string; organization?: string; sourceType?: string;
  trustTier: string | null; categories: string[]; evidence: Evidence[]; checks?: {
    safeBrowsing?: { matches: unknown[] }; crawl?: { allowed: boolean }; usage?: { outcome: string; quote: string; scope: string };
  } };
type Registry = { domain: string; policyStatus: string; trustTier: string | null; decisionReason: string };
type Candidate = { id: string; url: string; title: string; excerpt: string; discoveredAt: string };
type Discovery = { discoveryCandidates: Candidate[]; domainAssessments: Assessment[]; sourceDomains: Registry[] };

export default function SourceDiscovery({ canEdit, refresh, initialUrl = '', embedded = false }: { canEdit: boolean; refresh: () => Promise<void>; initialUrl?: string; embedded?: boolean }) {
  const [data, setData] = useState<Discovery>({ discoveryCandidates: [], domainAssessments: [], sourceDomains: [] });
  const [query, setQuery] = useState('');
  const [url, setUrl] = useState('');
  const [termsUrl, setTermsUrl] = useState('');
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [evidenceId, setEvidenceId] = useState('');
  const [quote, setQuote] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [impact, setImpact] = useState<{ token: string; articles: { id: string; title: string }[]; urls: { articleId: string; id: string; originalUrl: string }[] } | null>(null);
  const load = async () => setData(await api<Discovery>('/research/discovery'));
  const newsroom = currentNewsroomId();
  useEffect(() => {
    setData({ discoveryCandidates: [], domainAssessments: [], sourceDomains: [] });
    setAssessment(null); setUrl(initialUrl); setTermsUrl(''); setQuote(''); setReason(''); setImpact(null);
    void api<Discovery>('/research/discovery').then(r => {
      setData(r);
      if (initialUrl) {
        const host = new URL(initialUrl).hostname;
        setAssessment(r.domainAssessments.slice().reverse().find(a => a.domain === host) || null);
      }
    }).catch(e => setMessage(String(e)));
  }, [newsroom, initialUrl]);
  const existing = !!assessment && data.sourceDomains.some(d => d.domain === assessment.domain);
  useEffect(() => { setImpact(null); }, [assessment?.id]);
  async function run(action: () => Promise<void>) {
    setBusy(true); setMessage('');
    try { await action(); await load(); await refresh(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  const content = <>
    <form className="research-form" onSubmit={e => { e.preventDefault(); void run(async () => { await post('/research/discovery/search', { query }); }); }}>
      <label>Tìm kiếm tự do<input required minLength={3} maxLength={300} value={query} onChange={e => setQuery(e.target.value)} /></label>
      <button className="button button-primary" disabled={busy}>Tìm ứng viên</button>
    </form>
    <p>Các kết quả dưới đây được lưu để xem lại. Bé Tiêu chỉ tìm và tải trong tên miền đã được duyệt.</p>
    <div className="table-wrap"><table><thead><tr><th>Trang đã tìm</th><th>Thời điểm</th><th /></tr></thead>
      <tbody>{data.discoveryCandidates.slice().reverse().map(c => <tr key={c.id}>
        <td><a href={c.url} target="_blank" rel="noreferrer">{c.title || c.url}</a><p>{c.excerpt}</p></td>
        <td>{new Date(c.discoveredAt).toLocaleString('vi-VN')}</td>
        <td><button className="button button-secondary" disabled={busy} onClick={() => setUrl(c.url)}>Chọn URL</button></td>
      </tr>)}</tbody></table></div>
    <form className="research-form" onSubmit={e => { e.preventDefault(); void run(async () => {
      const result = await post<{ assessment: Assessment }>('/research/discovery/assess', { url, termsUrl: termsUrl || undefined, reassess: true });
      setAssessment(result.assessment); setEvidenceId(''); setQuote('');
    }); }}>
      <label>URL cần đánh giá<input required type="url" value={url} onChange={e => setUrl(e.target.value)} /></label>
      <label>Trang điều khoản sử dụng nếu biết<input type="url" value={termsUrl} onChange={e => setTermsUrl(e.target.value)} /></label>
      <button className="button button-secondary" disabled={busy}>Đánh giá nguồn</button>
    </form>
    <details><summary>Lịch sử đánh giá ({data.domainAssessments.length})</summary>
      {data.domainAssessments.slice().reverse().map(a => <p key={a.id}><button className="button button-secondary" onClick={() => { setAssessment(a); setEvidenceId(''); setQuote(''); }}>{a.domain}</button> {a.outcome === 'review_required' ? 'Chờ xét duyệt' : a.reason || 'Kiểm tra chưa hoàn tất'}</p>)}
    </details>
    {assessment && <section aria-label="Bằng chứng đánh giá">
      <p>{assessment.domain}: độ tin cậy đề xuất {assessment.trustTier || 'chưa xác định'}. {assessment.categories.join(', ')}. {assessment.reason}</p>
      <p>{assessment.organization || 'Chưa xác định tổ chức'} · {assessment.checkedAt ? new Date(assessment.checkedAt).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' }) : 'Chưa có ngày đánh giá'}</p>
      <dl><dt>Google Safe Browsing</dt><dd>{assessment.checks?.safeBrowsing ? assessment.checks.safeBrowsing.matches.length ? 'Phát hiện nguy hiểm' : 'Không phát hiện nguy hiểm tại thời điểm kiểm tra' : 'Chưa hoàn tất'}</dd>
        <dt>Thu thập và robots.txt</dt><dd>{assessment.checks?.crawl?.allowed ? 'Đã qua kiểm tra thu thập' : 'Chưa hoàn tất'}</dd>
        <dt>Điều khoản sử dụng</dt><dd>{({ allowed: 'Có căn cứ cho phép, chờ người duyệt', prohibited: 'Có điều khoản cấm', unknown: 'Chưa xác nhận được quyền sử dụng' }[assessment.checks?.usage?.outcome || 'unknown'])}</dd></dl>
      {assessment.checks?.usage?.quote && <blockquote>{assessment.checks.usage.quote}</blockquote>}
      {assessment.evidence.map(e => <details key={e.id}><summary>{e.url}</summary><p>{e.excerpt}</p>
        {e.purpose === 'usage_terms' && <button className="button button-secondary" onClick={() => setEvidenceId(e.id)}>Chọn làm căn cứ sử dụng</button>}
      </details>)}
      {existing && <><button className="button button-secondary" disabled={busy} onClick={() => void run(async () => {
        setImpact(await post('/research/manage/impact', { domain: assessment.domain }));
      })}>Xem URL và bài bị ảnh hưởng</button>
        {impact && <div><p>{impact.urls.length} nguồn thuộc {impact.articles.length} bài. Lịch sử trích dẫn được giữ khi đổi quyền truy cập.</p>
          <ul>{impact.articles.map(a => <li key={a.id}>{a.title}</li>)}</ul><details><summary>URL liên quan</summary>{impact.urls.map(u => <p key={`${u.articleId}:${u.id}`}>{u.originalUrl}</p>)}</details></div>}</>}
      {canEdit && <form className="research-form" onSubmit={e => { e.preventDefault(); void run(async () => {
        await post('/research/discovery/decide', { assessmentId: assessment.id, policyStatus: 'allowlist', reason, impactToken: impact?.token, usageEvidence: { evidenceId, quote } });
        setMessage('Đã duyệt domain. Có thể tải lại các URL đã tìm để gắn vào bài.');
      }); }}>
        <label>Trích nguyên văn điều khoản đã chọn<textarea required value={quote} onChange={e => setQuote(e.target.value)} /></label>
        <label>Lý do quyết định<textarea required value={reason} onChange={e => setReason(e.target.value)} /></label>
        <button className="button button-primary" disabled={busy || assessment.outcome !== 'review_required' || !evidenceId || (existing && !impact)}>Cho phép sử dụng</button>
        <button type="button" className="button button-secondary" disabled={busy || !reason.trim() || (existing && !impact)} onClick={() => void run(async () => {
          await post('/research/discovery/decide', { assessmentId: assessment.id, policyStatus: 'blocklist', reason, impactToken: impact?.token });
        })}>Chặn sử dụng</button>
      </form>}
    </section>}
    <div className="table-wrap"><table><thead><tr><th>Tên miền</th><th>Quyết định</th><th>Độ tin cậy</th><th>Lý do</th></tr></thead>
      <tbody>{data.sourceDomains.map(d => <tr key={d.domain}><td>{d.domain}</td><td>{d.policyStatus === 'allowlist' ? 'Được phép' : 'Bị chặn'}</td><td>{d.trustTier || 'Chưa xác định'}</td><td>{d.decisionReason}</td></tr>)}</tbody>
    </table></div>
    {busy && <p role="status">Đang xử lý nguồn…</p>}
    {message && <p role="status">{message}</p>}
  </>;
  return embedded ? <div className="source-discovery-panel">{content}</div> : <details className="research-settings" open><summary>Khám phá và xét duyệt nguồn</summary>{content}</details>;
}
