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
function canRetry(event?: ResearchEvent) {
  return event?.code !== 'domain_limit' && (event?.status === 'unavailable' || event?.status === 'pending');
}
function decision(event: ResearchEvent | undefined, active: boolean, running: boolean) {
  if (event?.code === 'domain_limit') return 'Bỏ qua do giới hạn';
  if (event?.status === 'allowed') return 'Nguồn tin cậy';
  if (event?.status === 'reused') return 'Đã có trong Nguồn tin cậy';
  if (event?.status === 'blocked') return 'Nguồn không uy tín';
  if (canRetry(event)) return 'Có thể thử lại';
  if (event) return 'Chưa thêm vào Nguồn tin cậy';
  if (active) return 'Đang kiểm tra';
  return running ? 'Chờ kiểm tra' : 'Chưa có kết luận';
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
  const selections = new Map<string, ResearchEvent>();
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
    if ((event.phase === 'selection' || event.phase === 'credibility') && event.url) selections.set(event.url, event);
  }
  const domains = [...new Set(urls.values())].filter(Boolean);
  const domainPlan = [...events].reverse().find(event => event.phase === 'plan' && event.maxAssessments != null);
  const complete = [...events].reverse().find(event => event.phase === 'complete');
  const decisions = [...policies.values()];
  const added = decisions.filter(event => event.status === 'allowed').length;
  const blocked = decisions.filter(event => event.status === 'blocked').length;
  const reviewed = decisions.filter(event => event.code !== 'domain_limit').length;
  const latest = events.at(-1);
  const readCount = [...fetched.values()].filter(e => e.status === 'read').length;
  const showCounts = !complete && queries.size + urls.size + readCount > 0;
  const discoveryRunning = running && !complete;
  const activeDomain = discoveryRunning && (latest?.phase === 'domain' || latest?.phase === 'check')
    ? latest.domain || host(latest.url || '') : '';
  const selectedUrls = new Set(sources.map(source => source.originalUrl).filter(Boolean));
  return <div className={`activity-research-stream${discovery ? ' activity-discovery-stream' : ''}`}>
    {discovery && <div className="activity-discovery-overview">
      <p className="activity-discovery-count">{urls.size} URL, {domains.length} tên miền</p>
      <div className="activity-discovery-progress activity-research-count">
        <span>Đã xét {reviewed} tên miền</span>
        {domainPlan && <span>Tối đa {domainPlan.maxAssessments} tên miền</span>}
      </div>
    </div>}
    {(discovery ? discoveryRunning : running) ? discovery ? (
      <p className="activity-discovery-current" role="status">
        <Loader2 size={14} className="spin" aria-hidden="true" />
        <span>{latest?.message}</span>
      </p>
    ) : <>
      {showCounts && <p className="activity-research-count">{`${queries.size} truy vấn, ${urls.size} URL tìm thấy, ${readCount} bài đọc`}</p>}
      {latest?.phase !== 'complete' && <p role="status"><Loader2 size={14} className="spin" />{latest?.message}</p>}
    </> : discovery ? <>
      {added > 0 && <p>Bé Bắp đã đưa {added} tên miền vào <strong>Nguồn tin cậy</strong>.</p>}
      {blocked > 0 && <p>{blocked} tên miền thuộc <strong>Nguồn không uy tín</strong>.</p>}
      {!added && !blocked && <p>Chưa có tên miền mới được thêm vào Nguồn tin cậy.</p>}
    </> : supplemental ? <p>Nhật ký tìm nguồn bổ sung.</p> : <>
      <p>Đã chọn {sources.length} nguồn, {new Set(sources.flatMap(source => (source.chunks || []).map(chunk => chunk.id))).size} đoạn bằng chứng:</p>
      {sources.map(source => <div className="research-selected-source" key={source.id}>
        <strong>{source.title}</strong><small>{host(source.originalUrl || '')}, {new Set((source.chunks || []).map(chunk => chunk.id)).size} đoạn được chọn</small>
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
    {(!discovery || domains.length > 0 || complete) && <details className="activity-research-disclosure"><summary>{discovery ? domains.length ? `Xem ${domains.length} tên miền` : 'Chi tiết tìm nguồn' : 'Chi tiết nghiên cứu'}</summary>
    <div className="activity-research">
      {discovery ? <ul className="activity-research-sites">{domains.map(domain => {
        const policy = policies.get(domain);
        const active = domain === activeDomain;
        const status = policy?.code === 'domain_limit' ? 'limited' : policy?.status ?? (active ? 'checking' : undefined);
        const metadata = [...events].reverse().find(event => event.domain === domain && !!(event.organization || event.trustTier));
        return <li key={domain}><details>
          <summary><span className="activity-discovery-site-label">
            <strong>{domain}</strong>
            <small data-status={status}>{decision(policy, active, discoveryRunning)}</small>
          </span></summary>
          <div className="activity-research-site-detail">
            {[...urls].filter(([, h]) => h === domain).map(([url]) => <Link key={url} url={url} />)}
            <p>{policy?.message || (active ? latest?.message : 'Chưa có kết luận cho tên miền này.')}</p>
            {metadata && <p>{metadata.organization} {metadata.sourceType} {metadata.trustTier && `(Tier ${metadata.trustTier})`} {metadata.categories?.join(', ')}</p>}
            {canRetry(policy) && articleId && policy?.url && <button type="button" disabled={busy || running || !!retrying} onClick={() => void retry(policy.url!)}>Thử lại</button>}
          </div>
        </details></li>;
      })}</ul> : <ul className="activity-research-sites">{[...fetched].map(([url, event]) => {
        const selection = selections.get(url);
        const decision = selection && selection.status !== 'accepted' ? selection : event;
        return <li key={url}><details>
        <summary><strong>{host(url)}</strong><em>{selectedUrls.has(url) ? supplemental ? 'Đã có trong bài' : 'Đã chọn bằng chứng'
          : decision.status === 'selected' ? 'Đã chọn bằng chứng'
          : selection?.status === 'unavailable' ? 'Lỗi đánh giá uy tín'
          : selection?.status === 'rejected' || selection?.status === 'insufficient' ? 'Chưa đạt đánh giá uy tín'
          : decision.status === 'read' ? running ? 'Đã đọc, đang xét bằng chứng' : 'Đã đọc, chưa có kết quả chọn'
          : decision.status === 'opening' ? 'Đang đọc bài'
          : decision.status === 'excluded' ? 'Không chọn làm bằng chứng' : 'Chưa tải được bài'}</em></summary>
        <Link url={url} /><p>{decision.reason || decision.message}</p>
        {selection?.code && selection.status === 'unavailable' && <small>Mã lỗi: {selection.code}</small>}
      </details></li>;
      })}</ul>}
      {discovery && complete && <p className="activity-research-result">{complete.message}</p>}
    </div>
    </details>}
    {retryError && <p role="alert">{retryError}</p>}
  </div>;
}
