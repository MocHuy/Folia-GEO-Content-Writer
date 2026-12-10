import { ExternalLink, Loader2 } from "lucide-react";
import type { ResearchEvent, Trace, Source } from "../../types";
import { useState } from "react";
import { post } from "../../api";

function host(url: string) {
  try { return new URL(url).hostname.toLowerCase(); } catch { return ""; }
}
function Link({ url }: { url: string }) {
  try { if (new URL(url).protocol !== "https:") return <span>{url}</span>; }
  catch { return <span>{url}</span>; }
  return <a href={url} target="_blank" rel="noreferrer">{url}<ExternalLink size={12} /></a>;
}
function decision(event?: ResearchEvent) {
  if (event?.status === 'allowed') return 'Nguồn tin cậy';
  if (event?.status === 'reused') return 'Đã có trong Nguồn tin cậy';
  if (event?.status === 'blocked') return 'Nguồn không uy tín';
  if (['unavailable', 'pending'].includes(event?.status || '')) return 'Có thể thử lại';
  return 'Chưa thêm vào Nguồn tin cậy';
}
export default function ResearchDisclosure({ entries, running = false, busy = false, articleId, onUpdated, sources = [], onSources }: { entries: Trace[]; running?: boolean; busy?: boolean; articleId?: string; onUpdated?: () => Promise<void>; sources?: Source[]; onSources?: () => void }) {
  const [retrying, setRetrying] = useState('');
  const [retryError, setRetryError] = useState('');
  async function retry(url: string) {
    setRetrying(url); setRetryError('');
    try { await post(`/articles/${articleId}/run`, { retryDomain: url }); await onUpdated?.(); }
    catch (error) { setRetryError(error instanceof Error ? error.message : 'Chưa thử lại được.'); }
    finally { setRetrying(''); }
  }
  const events = entries.flatMap(entry => entry.researchEvent ? [entry.researchEvent] : []);
  const discovery = events[0]?.researchStage === 'discovery';
  const supplemental = entries.some(entry => entry.supplementalRound);
  const urls = new Map<string, string>();
  const policies = new Map<string, ResearchEvent>();
  const queries = new Map<string, ResearchEvent>();
  const fetched = new Map<string, ResearchEvent>();
  const researchQueries = new Set<string>();
  for (const event of events) {
    if (!discovery) {
      // Keep the original query first, then append planned and live follow-ups.
      for (const query of event.queries || []) {
        if (query.trim()) researchQueries.add(query.trim());
      }
      if (event.phase === 'query' && event.query?.trim()) researchQueries.add(event.query.trim());
    }
    for (const candidate of event.candidates || []) urls.set(candidate.url, candidate.domain || host(candidate.url));
    if (event.url) urls.set(event.url, event.domain || host(event.url));
    if (event.phase === 'policy') {
      const domain = event.domain || host(event.url || '');
      // A second URL on the same domain does not turn a newly added decision into reuse.
      if (!(policies.get(domain)?.status === 'allowed' && event.status === 'reused')) policies.set(domain, event);
    }
    if (event.phase === 'query') queries.set(`${event.scope}:${event.query}`, event);
    if (event.phase === 'fetch' && event.url) fetched.set(event.url, event);
  }
  const domains = [...new Set(urls.values())].filter(Boolean);
  const domainPlan = [...events].reverse().find(event => event.phase === 'plan' && event.maxAssessments != null);
  const complete = [...events].reverse().find(event => event.phase === 'complete');
  const added = [...policies].filter(([, event]) => event.status === 'allowed').map(([domain]) => domain);
  const blocked = [...policies].filter(([, event]) => event.status === 'blocked').map(([domain]) => domain);
  const selectedUrls = new Set(sources.map(source => source.originalUrl).filter(Boolean));
  return <div className="activity-research-stream">
    {running ? <>
      <p className="activity-research-count">{discovery
        ? `Bé Tiêu tìm và Bé Bắp duyệt: ${urls.size} URL · ${domains.length} tên miền${domainPlan ? ` · giới hạn ${domainPlan.maxAssessments}` : ''} · đang xét ${policies.size}/${domainPlan?.targetDomains ?? domains.length}`
        : `Bé Bắp cắt lọc Nguồn tin cậy: ${queries.size} truy vấn · ${urls.size} URL tìm thấy · ${[...fetched.values()].filter(e => e.status === 'read').length} bài đọc`}</p>
      {events.at(-1)?.phase !== 'complete' && <p role="status"><Loader2 size={14} className="spin" />{events.at(-1)?.message}</p>}
    </> : discovery ? <>
      {added.length > 0 && <p>Bé Bắp đã đưa <strong>{added.join(', ')}</strong> vào <strong>Nguồn tin cậy</strong>.</p>}
      {blocked.length > 0 && <p>Bé Bắp đã đưa <strong>{blocked.join(', ')}</strong> vào <strong>Nguồn không uy tín</strong>.</p>}
      {!added.length && !blocked.length && <p>Chưa có tên miền mới được thêm vào Nguồn tin cậy.</p>}
    </> : supplemental ? <p>Nhật ký tìm nguồn bổ sung.</p> : <>
      <p>Đã chọn {sources.length} nguồn · {new Set(sources.flatMap(source => (source.chunks || []).map(chunk => chunk.id))).size} đoạn bằng chứng:</p>
      {sources.map(source => <div className="research-selected-source" key={source.id}>
        <strong>{source.title}</strong><small>{host(source.originalUrl || '')} · {new Set((source.chunks || []).map(chunk => chunk.id)).size} đoạn được chọn</small>
      </div>)}
      {onSources && <button className="text-link" onClick={onSources}>Xem chi tiết</button>}
    </>}
    {!discovery && complete && <p className="activity-research-result">{complete.message}</p>}
    {!discovery && researchQueries.size > 0 && <details className="activity-research-disclosure activity-research-query-disclosure">
      <summary>Truy vấn nghiên cứu</summary>
      <ul className="activity-research-query-list">{[...researchQueries].map((query, index) => <li key={query}>
        <strong>{index === 0 ? 'Truy vấn gốc' : `Truy vấn ${index}`}</strong>
        <p>{query}</p>
      </li>)}</ul>
    </details>}
    <details className="activity-research-disclosure"><summary>Chi tiết {discovery ? 'khám phá domain' : 'nghiên cứu'}</summary>
    <div className="activity-research">
      {discovery ? <ul className="activity-research-sites">{domains.map(domain => {
        const policy = policies.get(domain);
        const limited = domainPlan?.domains && !domainPlan.domains.includes(domain);
        const metadata = [...events].reverse().find(event => event.domain === domain && !!(event.organization || event.trustTier));
        return <li key={domain}><details>
          <summary><strong>{domain}</strong><em data-status={policy?.status}>{limited ? 'Bỏ qua do giới hạn' : decision(policy)}</em></summary>
          <div className="activity-research-site-detail">
            {[...urls].filter(([, h]) => h === domain).map(([url]) => <Link key={url} url={url} />)}
            <p>{limited ? 'Bỏ qua do giới hạn domain thử nghiệm.' : policy?.message || (running ? 'Chưa có quyết định.' : 'Chưa xác nhận được quyền truy cập.')}</p>
            {metadata && <p>{metadata.organization} {metadata.sourceType} {metadata.trustTier && `· Tier ${metadata.trustTier}`} {metadata.categories?.join(', ')}</p>}
            {decision(policy) === 'Có thể thử lại' && articleId && policy?.url && <button disabled={busy || running || !!retrying} onClick={() => void retry(policy.url!)}>Thử lại</button>}
          </div>
        </details></li>;
      })}</ul> : <ul className="activity-research-sites">{[...fetched].map(([url, event]) => <li key={url}><details>
        <summary><strong>{host(url)}</strong><em>{selectedUrls.has(url) ? supplemental ? 'Đã có trong bài' : 'Đã chọn bằng chứng'
          : event.status === 'read' ? 'Đã đọc, chưa chọn bằng chứng'
          : event.status === 'opening' ? 'Đang đọc bài'
          : event.status === 'excluded' ? 'Không chọn làm bằng chứng' : 'Chưa tải được bài'}</em></summary>
        <Link url={url} /><p>{event.reason || event.message}</p>
      </details></li>)}</ul>}
      {discovery && complete && <p className="activity-research-result">{complete.message}</p>}
    </div>
    </details>
    {retryError && <p role="alert">{retryError}</p>}
  </div>;
}
