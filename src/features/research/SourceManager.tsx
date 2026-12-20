import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { ArrowUpRight, BookOpen, ChartNoAxesColumnIncreasing, ChevronDown, ChevronLeft, ChevronRight, Maximize2, Minimize2, Compass, FileText, Globe2, Info, ListFilter, MoreHorizontal, Plus, RefreshCw, Search, Trash2, X } from 'lucide-react';
import { api, post, currentNewsroomId } from '../../api';
import { Modal, PageHeading } from '../../components';
import SourcePanel from './SourcePanel';
import SourceViewMenu from './SourceViewMenu';
import AttachSource from './AttachSource';
import SourceDiscovery from './SourceDiscovery';
import { CategoryChoices } from './ArticleCategories';
import QuickTopics from './QuickTopics';
import DateTimeFilter from '../articles/DateTimeFilter';
import './source-manager.css';

type Ref = { location: string; quote?: string; usedAt?: string };
type Row = { id: string; articleId: string; articleTitle: string; originalUrl?: string; normalizedUrl: string; domain?: string;
  title: string; author?: string; categories: string[]; trustTier?: string; sourceKind: string; sourceRelation?: 'brand' | 'competitor' | 'general'; matchedEntities?: string[]; contentStatus: string; sourceId?: string;
  snapshotId?: string; candidateSnapshotId?: string; publishedAt?: string; sourceUpdatedAt?: string; fetchedAt?: string; removedAt?: string; cited: boolean;
  lastFailure?: { message: string; at: string }; usedChunkCount?: number;
  citations: Ref[]; researchExcerpts?: { quote: string; questions: string[] }[]; token: string; tierMode?: string; metadataOverrides?: { tierEvidence?: { quote: string; reason: string } } };
type Domain = { domain: string; organization?: string; categories: string[]; trustTier?: string; policyStatus: string;
  urlCount: number; articleCount: number; citingArticleIds: string[]; assessedAt?: string; decidedAt?: string; archivedAt?: string; decisionReason?: string; assessmentId?: string };
type Article = { id: string; title: string; categories?: string[]; sourceWarnings?: { message: string; reason: string }[] };
type Listing = { urls: Row[]; domains: Domain[]; topics: string[]; articles: Article[] };
type RecordRow = { articleId?: string; articleTitle?: string; membershipId?: string; url?: string; domain?: string };
type Stat = { label: string; count: number; records: RecordRow[] };
type Stats = Record<string, Stat[]>;
type Detail = { source?: { content: string; snapshotId: string }; candidate?: { content: string; title: string; fetchedAt?: string };
  domain?: { evidence?: { id: string; url: string; excerpt: string }[]; decisionReason?: string };
  usedExcerpts: Ref[]; history: { snapshotId: string; capturedAt?: string }[] };
type Impact = { token: string; articles: Article[]; urls: Row[] };
const stamp = (value?: string) => value ? new Date(value).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' }) : 'Chưa có';
const label = (value: string) => value.replaceAll('_', ' ');
const statuses: Record<string, string> = { ready: 'Có nội dung', not_fetched: 'Chưa tải', fetch_failed: 'Tải thất bại', needs_refresh: 'Cần bóc tách lại' };
const kinds: Record<string, string> = { external_source: 'Tài liệu bên ngoài', brand_material: 'Tài liệu thương hiệu' };
const relations: Record<string, string> = { brand: 'Trực tiếp thương hiệu', competitor: 'Liên quan đối thủ', general: 'Tham khảo chung' };
const relationRank = (value?: string) => value === 'brand' ? 0 : value === 'competitor' ? 1 : 2;
const relationTag = (row: Pick<Row, 'sourceRelation' | 'matchedEntities'>) => {
  const entities = row.matchedEntities?.length ? row.matchedEntities.slice(0, 2).join(', ') : '';
  if (row.sourceRelation === 'brand') return entities ? `Trực tiếp: ${entities}` : 'Trực tiếp thương hiệu';
  if (row.sourceRelation === 'competitor') return entities ? `Đối thủ: ${entities}` : 'Liên quan đối thủ';
  return 'Tham khảo chung';
};
const statNames: Record<string, string> = { domains: 'Tên miền được trích dẫn nhiều nhất', urls: 'URL được trích dẫn nhiều nhất',
  domainCategories: 'Số tên miền theo chủ đề', urlCategories: 'Số URL theo chủ đề', articleCategories: 'Số bài theo chủ đề' };
const articleLink = (id: string) => `#newsrooms/${currentNewsroomId()}/articles/${id}`;
const shortDate = (value?: string) => value ? new Date(value).toLocaleDateString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric' }) : 'Chưa có';
const decisionText = (value?: string) => value?.startsWith('Chuyển domain từ nguồn URL')
  ? 'Giữ quyền truy cập của tên miền có URL đã lưu từ phiên bản cũ. Chưa đánh giá lại; độ tin cậy kế thừa dữ liệu cũ.'
  : value || 'Chưa có căn cứ xét duyệt.';
const Tier = ({ value }: { value?: string }) => <span className="source-tier" title={value ? `Độ tin cậy ${value}` : 'Chưa xác định độ tin cậy'}>{value || '?'}</span>;

export default function SourceManager({ articleId, readOnly = false, canEditPolicy = false, refresh, onRecheck, sharedContent, researchVersion }: {
  articleId?: string; readOnly?: boolean; canEditPolicy?: boolean; refresh: () => Promise<void>; onRecheck?: () => void; sharedContent?: ReactNode; researchVersion?: string;
}) {
  const [data, setData] = useState<Listing>({ urls: [], domains: [], articles: [], topics: [] });
  const [page, setPage] = useState('list');
  const [tab, setTab] = useState('urls');
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [stats, setStats] = useState<Stats>({});
  const [message, setMessage] = useState('');
  const [hiddenWarnings, setHiddenWarnings] = useState<string[]>([]);
  const [expandedQuotes, setExpandedQuotes] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [classification, setClassification] = useState<{ done: number; total: number; applied: number; current: string; unit: string } | null>(null);
  const [selected, setSelected] = useState<Row | null>(null);
  const [removing, setRemoving] = useState<Row | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  const [removeError, setRemoveError] = useState('');
  const addSourceButton = useRef<HTMLButtonElement>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [domain, setDomain] = useState<Domain | null>(null);
  const [impact, setImpact] = useState<Impact | null>(null);
  const [action, setAction] = useState('');
  const [reason, setReason] = useState('');
  const [edit, setEdit] = useState(false);
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');
  const [categories, setCategories] = useState<string[]>([]);
  const [tier, setTier] = useState('');
  const [quote, setQuote] = useState('');
  const [drill, setDrill] = useState<Stat | null>(null);
  const [discovery, setDiscovery] = useState<string | null>(null);
  const [attach, setAttach] = useState<Row | null>(null);
  const [adding, setAdding] = useState(false);
  // The list stays hidden during transitions between article panels.
  const articlePanelTrigger = useRef<HTMLButtonElement>(null);
  const activePanel = discovery !== null ? 'discovery' : attach || (adding && !articleId) ? 'attach' : selected ? 'source' : domain ? 'domain' : drill ? 'drill' : '';
  useLayoutEffect(() => {
    if (!activePanel && articlePanelTrigger.current) {
      articlePanelTrigger.current.focus();
      articlePanelTrigger.current = null;
    }
  }, [activePanel]);
  const [sort, setSort] = useState('recent');
  const [relationFilter, setRelationFilter] = useState<'all' | 'brand' | 'competitor' | 'general'>('all');
  const [pageIndex, setPageIndex] = useState(0);
  const [expandedStats, setExpandedStats] = useState<string[]>([]);
  const room = currentNewsroomId();
  const load = async () => { const next = await api<Listing>('/research/manage/list?includeRemoved=true'); setData(next); };
  useEffect(() => {
    if (researchVersion) void load().catch(e => setMessage(String(e)));
  }, [researchVersion]);
  useEffect(() => {
    setData({ urls: [], domains: [], articles: [], topics: [] }); setSelected(null); setDomain(null); setDrill(null); setDiscovery(null); setAttach(null); setAdding(false); setFilters({}); setRelationFilter('all'); setMessage('');
    void load().catch(e => setMessage(String(e)));
  }, [room, articleId]);
  useEffect(() => { setPageIndex(0); }, [page, tab, filters, sort]);
  useEffect(() => {
    if (page !== 'stats') return;
    let active = true;
    setStats({});
    void api<Stats>('/research/manage/stats?' + new URLSearchParams(filters)).then(r => { if (active) setStats(r); }).catch(e => { if (active) setMessage(String(e)); });
    return () => { active = false; };
  }, [page, filters, data, room]);
  const changed = async () => { await load(); await refresh(); };
  async function run(fn: () => Promise<void>) {
    setBusy(true); setMessage('');
    try { await fn(); } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  function filter(key: string, value: string) { setFilters(f => { const n = { ...f }; if (value) n[key] = value; else delete n[key]; return n; }); }
  function changePage(next: string) {
    setPage(next); setFilters(next === 'stats' ? { sourceKind: 'external_source' } : {});
    setSelected(null); setDomain(null); setDrill(null); setDiscovery(null); setAttach(null); setAdding(false);
  }
  const selectFilter = (key: string, name: string, values: [string, string][]) => <label>{name}<select aria-label={name} value={filters[key] || ''} onChange={e => filter(key, e.target.value)}>
    <option value="" disabled={page === 'stats' && key === 'sourceKind'}>{page === 'stats' && key === 'sourceKind' ? 'Chọn loại tài liệu' : 'Tất cả'}</option>{values.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
  </select></label>;
  async function openRow(row: Row) {
    setDomain(null);
    setSelected(row); setDetail(null); setEdit(false); setReason(''); setQuote(''); setAction('');
    setTitle(row.title); setAuthor(row.author || ''); setCategories(row.categories); setTier(row.tierMode === 'override' ? row.trustTier || '' : '');
    setDetail(await post<Detail>('/research/manage/detail', { articleId: row.articleId, membershipId: row.id }));
  }
  async function openDomain(d: Domain) {
    setSelected(null);
    setDomain(d); setImpact(null); setAction(''); setReason(''); setTitle(d.organization || ''); setCategories(d.categories); setTier(d.trustTier || 'C');
    setImpact(await post<Impact>('/research/manage/impact', { domain: d.domain }));
  }
  async function memberAction(verb: string, extra = {}) {
    if (!selected) return;
    await post('/research/manage/member', { articleId: selected.articleId, membershipId: selected.id, token: selected.token, action: verb, ...extra });
    setSelected(null); await changed();
  }
  function confirmRemoval(row: Row) {
    setRemoveError(''); setRemoving(row);
  }
  async function removeRow() {
    if (!removing || readOnly || removeBusy) return;
    setRemoveBusy(true); setRemoveError(''); setMessage('');
    try {
      await post('/research/manage/member', { articleId: removing.articleId, membershipId: removing.id, token: removing.token, action: 'remove' });
    } catch (e) {
      setRemoveError(e instanceof Error ? e.message : String(e));
      setRemoveBusy(false);
      return;
    }
    setData(current => ({ ...current, urls: current.urls.map(r => r.id === removing.id && r.articleId === removing.articleId
      ? { ...r, removedAt: new Date().toISOString() } : r) }));
    setRelationFilter('all'); setSelected(null); setRemoving(null); setRemoveBusy(false);
    try {
      await Promise.all([load(), refresh()]);
      setMessage('Đã gỡ nguồn khỏi bài viết.');
    } catch {
      setMessage('Đã gỡ nguồn nhưng chưa tải lại được dữ liệu. Hãy tải lại trang.');
    }
  }
  async function fetchRow(row: Row) {
    const r = await post<{ results: { outcome: string; message?: string }[] }>('/research/ingest', {
      url: row.originalUrl || undefined, sourceId: row.originalUrl ? undefined : row.sourceId, articleIds: [row.articleId], sourceKind: row.sourceKind, refresh: true,
    });
    await changed(); setSelected(null);
    setMessage(r.results.map(x => x.message || (x.outcome === 'update_available' ? 'Có phiên bản mới. Mở chi tiết để xem và chọn sử dụng.' : x.outcome === 'attached' ? 'Đã tải tài liệu. Bản đang dùng được giữ nguyên nếu nội dung thay đổi.' : 'Đã kiểm tra tài liệu.')).join(' '));
  }
  const rows = data.urls.filter(r => !r.removedAt && (!articleId || r.articleId === articleId)
    && (!filters.q || `${r.title} ${r.originalUrl} ${r.domain} ${r.articleTitle}`.toLocaleLowerCase().includes(filters.q.toLocaleLowerCase()))
    && (!filters.articleId || r.articleId === filters.articleId) && (!filters.domain || r.domain === filters.domain)
    && (!filters.category || r.categories.includes(filters.category)) && (!filters.tier || (r.trustTier || 'unknown') === filters.tier)
    && (!filters.sourceKind || r.sourceKind === filters.sourceKind)
    && (!filters.sourceRelation || (r.sourceRelation || 'general') === filters.sourceRelation)
    && (!filters.contentStatus || r.contentStatus === filters.contentStatus));
  const domains = data.domains.filter(d => (!filters.q || `${d.domain} ${d.organization || ''}`.toLowerCase().includes(filters.q.toLowerCase()))
    && (!filters.category || d.categories.includes(filters.category)) && (!filters.tier || (d.trustTier || 'unknown') === filters.tier)
    && (!filters.policy || d.policyStatus === filters.policy) && (filters.archived === 'true' ? !!d.archivedAt : !d.archivedAt));
  const compare = (a: { name: string; date?: string; citations: number; tier?: string }, b: typeof a) => {
    if (sort === 'name') return a.name.localeCompare(b.name, 'vi');
    if (sort === 'citations') return b.citations - a.citations || a.name.localeCompare(b.name, 'vi');
    if (sort === 'tier') return (a.tier || 'Z').localeCompare(b.tier || 'Z');
    return (Date.parse(b.date || '') || 0) - (Date.parse(a.date || '') || 0);
  };
  rows.sort((a, b) => (articleId ? (relationRank(a.sourceRelation) - relationRank(b.sourceRelation)) || ((b.usedChunkCount ?? b.researchExcerpts?.length ?? 0) - (a.usedChunkCount ?? a.researchExcerpts?.length ?? 0)) : 0)
    || compare({ name: a.title, date: a.fetchedAt, citations: a.citations.length, tier: a.trustTier }, { name: b.title, date: b.fetchedAt, citations: b.citations.length, tier: b.trustTier }));
  const articleBrandCount = rows.filter(r => r.sourceRelation === 'brand').length;
  const articleCompetitorCount = rows.filter(r => r.sourceRelation === 'competitor').length;
  const articleGeneralCount = rows.length - articleBrandCount - articleCompetitorCount;
  const hasArticleRelationGroups = articleBrandCount > 0 || articleCompetitorCount > 0;
  const articleRows = !articleId || relationFilter === 'all' ? rows : rows.filter(r => (r.sourceRelation || 'general') === relationFilter);
  domains.sort((a, b) => compare({ name: a.domain, date: a.assessedAt || a.decidedAt, citations: a.articleCount, tier: a.trustTier }, { name: b.domain, date: b.assessedAt || b.decidedAt, citations: b.articleCount, tier: b.trustTier }));
  const total = tab === 'domains' ? domains.length : rows.length;
  const lastPage = Math.max(0, Math.ceil(total / 20) - 1);
  const currentPage = Math.min(pageIndex, lastPage);
  const visibleRows = rows.slice(currentPage * 20, (currentPage + 1) * 20);
  const visibleDomains = domains.slice(currentPage * 20, (currentPage + 1) * 20);
  const unlabeledRows = visibleRows.filter(row => !row.categories.length && !!row.originalUrl);
  const unlabeledDomains = visibleDomains.filter(item => !item.categories.length);
  async function saveRowTopics(row: Row, values: string[]) {
    await post('/research/manage/member', { articleId: row.articleId, membershipId: row.id,
      token: row.token, action: 'metadata', categories: values });
    await changed();
  }
  async function saveDomainTopics(item: Domain, values: string[]) {
    const current = await post<Impact>('/research/manage/impact', { domain: item.domain });
    await post('/research/manage/domain', { domain: item.domain, token: current.token, action: 'metadata',
      organization: item.organization, categories: values, reason: 'Cập nhật chủ đề từ danh sách tài liệu.' });
    await changed();
  }
  async function applySourceTopics() {
    const domainMode = tab === 'domains';
    const pending = domainMode ? unlabeledDomains.map(item => ({ title: item.domain, endpoint: 'domain-categories', body: { domain: item.domain } }))
      : unlabeledRows.map(row => ({ title: row.title, endpoint: 'source-categories', body: { articleId: row.articleId, membershipId: row.id, token: row.token } }));
    const unit = domainMode ? 'tên miền' : 'URL';
    let applied = 0;
    let done = 0;
    const errors: string[] = [];
    setClassification({ done, total: pending.length, applied, current: '', unit });
    try {
    for (const row of pending) {
      setClassification({ done, total: pending.length, applied, current: row.title, unit });
      try {
        await post('/research/manage/' + row.endpoint, row.body);
        applied += 1;
      } catch (error) { errors.push(`${row.title}: ${error instanceof Error ? error.message : String(error)}`); }
      done += 1;
      setClassification({ done, total: pending.length, applied, current: '', unit });
      setMessage(`Đã gán chủ đề cho ${applied}/${pending.length} ${unit}, đã xử lý ${done}/${pending.length}${errors.length ? `, ${errors.length} lỗi` : ''}`);
    }
    await changed();
    setMessage(`Đã gán chủ đề cho ${applied}/${pending.length} ${unit} trong trang.${errors.length ? ' ' + errors.join('; ') : ''}`);
    } finally { setClassification(null); }
  }
  const filterCount = Object.keys(filters).filter(k => k !== 'q').length;
  const addFromKnowledge = () => { setAdding(true); setDiscovery(null); };
  return <section className={'source-manager' + (articleId ? ' source-manager-embedded' : '')} aria-label={articleId ? 'Tri thức của bài' : 'Kho tri thức'}>
    {!articleId && <PageHeading title="Kho tri thức" />}
    {!articleId && <div className={'source-page-header source-page-header-' + page}>
      <nav className="source-page-tabs" aria-label="Kho tri thức">
        <button aria-current={page === 'list' ? 'page' : undefined} onClick={() => changePage('list')}><ListFilter size={15} />Danh sách tài liệu</button>
        <button aria-current={page === 'stats' ? 'page' : undefined} onClick={() => changePage('stats')}><ChartNoAxesColumnIncreasing size={15} />Thống kê</button>
        {sharedContent && <button aria-current={page === 'shared' ? 'page' : undefined} onClick={() => changePage('shared')}><BookOpen size={15} />Tài liệu thương hiệu</button>}
      </nav>
      {page === 'list' && !readOnly && <button className="button button-primary" onClick={addFromKnowledge}><Plus size={15} />Thêm tài liệu</button>}
    </div>}
    {message && <p role="status" className="source-manager-message">{message}<button className="source-icon-button" aria-label="Ẩn thông báo" onClick={() => setMessage('')}><X size={14} /></button></p>}
    {classification && <div className="source-classification-progress" role="status" aria-live="polite">
      <div><RefreshCw size={14} className="spin" /><span>Đang gán chủ đề: đã xử lý {classification.done}/{classification.total} {classification.unit}, thành công {classification.applied}</span></div>
      <progress max={classification.total || 1} value={classification.done} aria-label="Tiến độ gán chủ đề" />
      {classification.current && <small>Đang đọc: {classification.current}</small>}
    </div>}
    {articleId && data.articles.find(a => a.id === articleId)?.sourceWarnings?.map((w, i) => {
      const key = `${articleId}:${w.message}:${w.reason}`;
      return hiddenWarnings.includes(key) ? null : <p key={i} className="warning-banner source-dismissible"><span>{w.message} {w.reason}</span><button className="source-icon-button" aria-label="Đóng thông báo nguồn" onClick={() => setHiddenWarnings(keys => [...keys, key])}><X size={14} /></button></p>;
    })}
    <div className={'source-manager-layout' + (activePanel ? ' has-panel' : '')}>
    <div className="source-manager-main">
    {articleId && <div className="article-source-actions"><div><strong>Nguồn tham khảo</strong><small>{rows.length} nguồn; {rows.reduce((total, row) => total + (row.researchExcerpts?.length || 0), 0)} đoạn</small></div>{!readOnly && <button ref={addSourceButton} className="button button-primary article-source-add-toggle" aria-label="Thêm nguồn" title="Thêm nguồn" onClick={e => { articlePanelTrigger.current = e.currentTarget; setAdding(value => !value); }} aria-expanded={adding}><Plus size={16} /></button>}</div>}
    {articleId && adding && <div className="article-source-add"><AttachSource expanded articleId={articleId} refresh={changed} onNeedsApproval={setDiscovery} onCancel={() => setAdding(false)} /></div>}
    {!articleId && page !== 'shared' && <div className={'source-toolbar source-toolbar-' + page}>
      {page === 'list' && !articleId && <div className="source-kind-tabs" aria-label="Loại danh sách">
        <button aria-pressed={tab === 'domains'} onClick={() => { setTab('domains'); setFilters({}); }}><Globe2 size={14} />Tên miền<span>{data.domains.filter(d => !d.archivedAt).length}</span></button>
        <button aria-pressed={tab === 'urls'} onClick={() => { setTab('urls'); setFilters({}); }}><FileText size={14} />URL<span>{data.urls.filter(r => !r.removedAt).length}</span></button>
      </div>}
      {page === 'list' && !readOnly && <button className="button button-primary source-toolbar-add" onClick={addFromKnowledge}><Plus size={15} />Thêm tài liệu</button>}
      {page === 'list' && <label className="source-search"><Search size={15} /><input aria-label="Tìm tài liệu" value={filters.q || ''} onChange={e => filter('q', e.target.value)} placeholder="Tìm tài liệu…" /></label>}
      {page === 'stats' && <span className="source-stats-scope">Trích dẫn nội bộ: {filters.history === 'true' ? 'Có lịch sử' : 'Bản hiện tại'}</span>}
      <div className="source-toolbar-end">
      {page === 'list' && !readOnly && (tab === 'urls' || canEditPolicy) && <button className="button button-secondary"
        disabled={busy || !(tab === 'domains' ? unlabeledDomains.length : unlabeledRows.length)} onClick={() => void run(applySourceTopics)}
        title={`Đọc nội dung đã lưu và tự gán chủ đề cho ${tab === 'domains' ? 'tên miền' : 'URL'} chưa có nhãn trong trang này`}>
        {classification ? `Đang gán ${classification.done}/${classification.total}…` : `Tự gán chủ đề (${tab === 'domains' ? unlabeledDomains.length : unlabeledRows.length})`}</button>}
      <SourceViewMenu sort={sort} onSort={setSort} count={filterCount} onReset={() => setFilters(page === 'stats' ? { sourceKind: 'external_source' } : {})} sorting={page === 'list'}>
        {selectFilter('category', 'Chủ đề', data.topics.map(t => [t, label(t)]))}
        {selectFilter('tier', 'Độ tin cậy', ['A', 'B', 'C', 'unknown'].map(t => [t, t === 'unknown' ? 'Chưa xác định' : t]))}
        {(page === 'stats' || tab === 'urls') && selectFilter('sourceKind', 'Loại tài liệu', Object.entries(kinds).concat(page === 'stats' ? [['all', 'Gộp hai loại']] : []))}
        {page === 'list' && tab === 'urls' && <>
          {selectFilter('sourceRelation', 'Nhóm tài liệu', Object.entries(relations))}
          {!articleId && selectFilter('articleId', 'Bài viết', data.articles.map(a => [a.id, a.title]))}
          {selectFilter('domain', 'Tên miền', data.domains.map(d => [d.domain, d.domain]))}
          {selectFilter('contentStatus', 'Nội dung', Object.entries(statuses))}
        </>}
        {page === 'list' && tab === 'domains' && <>{selectFilter('policy', 'Kho nguồn', [['allowlist', 'Nguồn tin cậy'], ['blocklist', 'Nguồn không uy tín']])}
          <label className="source-check-label"><input type="checkbox" checked={filters.archived === 'true'} onChange={e => filter('archived', e.target.checked ? 'true' : '')} />Đã lưu trữ</label></>}
        {page === 'stats' && <><div className="source-date-fields"><span>Từ ngày<DateTimeFilter label="Từ" dateOnly value={filters.from} onChange={v => filter('from', v)} /></span>
          <span>Đến ngày<DateTimeFilter label="Đến" dateOnly value={filters.to} onChange={v => filter('to', v)} /></span></div>
          <label className="source-check-label"><input type="checkbox" checked={filters.history === 'true'} onChange={e => filter('history', e.target.checked ? 'true' : '')} />Tính cả lịch sử bài</label></>}
      </SourceViewMenu>
      <button className="source-icon-button" aria-label="Tải lại danh sách" title="Tải lại danh sách" disabled={busy} onClick={() => void run(load)}><RefreshCw size={15} className={busy ? 'spin' : ''} /></button>
      {!readOnly && <details className="source-action-menu"><summary data-plain aria-label="Thao tác tài liệu" title="Thao tác tài liệu"><MoreHorizontal size={17} /></summary>
        <div><button onClick={e => { e.currentTarget.closest('details')?.removeAttribute('open'); setDiscovery(''); }}><Compass size={14} />Khám phá tài liệu</button>
          {onRecheck && <button onClick={onRecheck}><RefreshCw size={14} />Kiểm chứng lại bài</button>}</div>
      </details>}
      {articleId && !readOnly && <button className="button button-primary" onClick={() => setAdding(true)}><Plus size={14} />Thêm tài liệu</button>}
      </div>
    </div>}
    {filterCount > 0 && page !== 'shared' && <div className="source-active-filters">{Object.entries(filters).filter(([key]) => key !== 'q').map(([key, value]) => <button key={key} onClick={() => filter(key, '')} aria-label={'Bỏ lọc ' + key}>
      {({ category: 'Chủ đề', tier: 'Độ tin cậy', sourceKind: 'Loại', sourceRelation: 'Nhóm', articleId: 'Bài', domain: 'Tên miền', contentStatus: 'Nội dung', policy: 'Kho nguồn', archived: 'Lưu trữ', history: 'Lịch sử', from: 'Từ', to: 'Đến' } as Record<string, string>)[key]}: {key === 'articleId' ? data.articles.find(a => a.id === value)?.title : key === 'from' || key === 'to' ? shortDate(value) : kinds[value] || relations[value] || statuses[value] || ({ true: 'Có', all: 'Gộp hai loại', allowlist: 'Nguồn tin cậy', blocklist: 'Nguồn không uy tín', unknown: 'Chưa xác định' } as Record<string, string>)[value] || label(value)}<X size={11} />
    </button>)}</div>}
    {page === 'list' && tab === 'domains' && <div className="article-source-filters" role="group" aria-label="Lọc theo kho kiểm duyệt của Bé Bắp">
      <button type="button" aria-pressed={!filters.policy} onClick={() => filter('policy', '')}>Tất cả<span>{data.domains.filter(d => filters.archived === 'true' ? !!d.archivedAt : !d.archivedAt).length}</span></button>
      <button type="button" aria-pressed={filters.policy === 'allowlist'} onClick={() => filter('policy', 'allowlist')}>Nguồn tin cậy<span>{data.domains.filter(d => (filters.archived === 'true' ? !!d.archivedAt : !d.archivedAt) && d.policyStatus === 'allowlist').length}</span></button>
      <button type="button" aria-pressed={filters.policy === 'blocklist'} onClick={() => filter('policy', 'blocklist')}>Nguồn không uy tín<span>{data.domains.filter(d => (filters.archived === 'true' ? !!d.archivedAt : !d.archivedAt) && d.policyStatus === 'blocklist').length}</span></button>
    </div>}
    {page === 'list' && tab === 'domains' && <div className="source-table-wrap">{domains.length ? <table className="source-data-table" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Tên miền</th><th role="columnheader" className="source-topic-cell">Chủ đề</th><th role="columnheader">Độ tin cậy</th><th role="columnheader">Kho nguồn</th><th role="columnheader" className="source-number">URL</th></tr></thead><tbody role="rowgroup">
      {visibleDomains.map(d => <tr role="row" key={d.domain} data-selected={domain?.domain === d.domain}>
        <td role="cell" className="source-domain-head">
          <div className="source-name-cell"><span className="source-row-icon"><Globe2 size={16} /></span><div><button className="source-title-button" onClick={() => void run(() => openDomain(d))}>{d.domain}</button>{d.organization && <small>{d.organization}</small>}</div></div>
          <div className="source-domain-actions"><button type="button" className="source-count-button source-domain-citations" aria-label={`${d.articleCount} bài trích dẫn từ ${d.domain}`} title={`${d.articleCount} bài trích dẫn`} onClick={() => {
            setSelected(null);
            setDomain(null);
            setDrill({ label: d.domain, count: d.articleCount, records: data.articles.filter(a => d.citingArticleIds.includes(a.id)).map(a => ({ articleId: a.id, articleTitle: a.title })) });
          }}><BookOpen size={14} aria-hidden="true" />{d.articleCount}<span>bài trích dẫn</span></button>
          <button type="button" className="source-icon-button" aria-label={'Chi tiết ' + d.domain} title="Chi tiết" onClick={() => void run(() => openDomain(d))}><ArrowUpRight size={15} aria-hidden="true" /></button></div>
        </td>
        <td className="source-topic-cell" role="cell"><span className="source-card-label" aria-hidden="true">Chủ đề</span><QuickTopics values={d.categories} topics={data.topics} disabled={!canEditPolicy || busy} save={values => saveDomainTopics(d, values)} /></td><td role="cell"><span className="source-card-label" aria-hidden="true">Độ tin cậy</span><Tier value={d.trustTier} /></td><td role="cell"><span className="source-card-label" aria-hidden="true">Kho nguồn</span><span className={'source-status ' + (d.policyStatus === 'allowlist' ? 'is-allowed' : 'is-blocked')}><i />{d.policyStatus === 'allowlist' ? 'Nguồn tin cậy' : 'Nguồn không uy tín'}</span>{d.archivedAt && <small>Đã lưu trữ</small>}</td>
        <td className="source-number" role="cell"><span className="source-card-label" aria-hidden="true">URL</span><button className="source-count-button" onClick={() => { setTab('urls'); setFilters({ domain: d.domain }); }}>{d.urlCount}</button></td>
      </tr>)}
    </tbody></table> : <div className="source-empty"><Globe2 size={24} /><strong>{filterCount || filters.q ? 'Không có tên miền phù hợp' : 'Chưa có tên miền được quản lý'}</strong><span>{filterCount || filters.q ? 'Thử đổi tìm kiếm hoặc bộ lọc.' : 'Khám phá và xét duyệt tên miền để bắt đầu.'}</span>{!readOnly && !filterCount && !filters.q && <button className="button button-secondary" onClick={() => setDiscovery('')}>Khám phá tài liệu</button>}</div>}</div>}
    {articleId && <div className="article-source-list">
      {hasArticleRelationGroups && <div className="article-source-filters" role="group" aria-label="Lọc theo nhóm tài liệu">
        <button type="button" aria-pressed={relationFilter === 'all'} onClick={() => setRelationFilter('all')}>Tất cả<span>{rows.length}</span></button>
        <button type="button" aria-pressed={relationFilter === 'brand'} onClick={() => setRelationFilter('brand')}>Thương hiệu<span>{articleBrandCount}</span></button>
        <button type="button" aria-pressed={relationFilter === 'competitor'} onClick={() => setRelationFilter('competitor')}>Đối thủ<span>{articleCompetitorCount}</span></button>
        {articleGeneralCount > 0 && <button type="button" aria-pressed={relationFilter === 'general'} onClick={() => setRelationFilter('general')}>Chung<span>{articleGeneralCount}</span></button>}
      </div>}
      {articleRows.map((r, sourceIndex) => <details className="article-source-item" key={r.id} open={sourceIndex === 0 ? true : undefined}>
        <summary data-plain className="article-source-summary"><Tier value={r.trustTier} /><span className="article-source-label"><strong>{r.title}</strong><small>{r.domain || 'Nội bộ'} <span>{r.researchExcerpts?.length || 0} đoạn</span></small></span><ChevronDown size={14} /></summary>
        <div className="article-source-body">
          {r.researchExcerpts?.length ? r.researchExcerpts.map((excerpt, i) => {
            const key = `${r.id}:${i}`;
            const expanded = expandedQuotes.includes(key);
            return <div className="article-source-excerpt" key={i}><header><small>{i + 1}</small>{excerpt.quote.length > 240 && <button className="source-icon-button" aria-label={expanded ? `Thu gọn đoạn ${i + 1}` : `Mở rộng đoạn ${i + 1}`} title={expanded ? 'Thu gọn' : 'Mở rộng'} aria-expanded={expanded} onClick={() => setExpandedQuotes(keys => expanded ? keys.filter(k => k !== key) : [...keys, key])}>{expanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>}</header><blockquote className={expanded || excerpt.quote.length <= 240 ? '' : 'is-collapsed'}>{excerpt.quote}</blockquote></div>;
          }) : <p className="source-muted">{r.contentStatus === 'fetch_failed' ? 'Chưa tải được nội dung.' : 'Chưa có trích đoạn.'}</p>}
          <footer>{r.originalUrl && <a className="source-icon-button" href={r.originalUrl} target="_blank" rel="noreferrer" aria-label="Mở nguồn gốc" title="Mở nguồn gốc"><ArrowUpRight size={14} /></a>}<button className="source-icon-button" aria-label="Chi tiết nguồn" title="Chi tiết nguồn" onClick={e => { articlePanelTrigger.current = e.currentTarget; void run(() => openRow(r)); }}><Info size={14} /></button>{!readOnly && <button type="button" className="source-icon-button article-source-remove" disabled={busy || removeBusy} aria-label={`Gỡ nguồn: ${r.title}`} title="Gỡ nguồn khỏi bài" onClick={() => confirmRemoval(r)}><Trash2 size={15} aria-hidden="true" /></button>}</footer>
        </div>
      </details>)}{!articleRows.length && <p className="source-muted">{rows.length ? 'Chưa có tài liệu thuộc nhóm này.' : 'Chưa có tài liệu cho bài viết.'}</p>}</div>}
    {!articleId && page === 'list' && tab === 'urls' && <div className="source-table-wrap">{rows.length ? <table className="source-data-table" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Tài liệu</th>{!articleId && <th role="columnheader">Bài viết</th>}<th role="columnheader" className="source-topic-cell">Chủ đề</th><th role="columnheader">Độ tin cậy</th><th role="columnheader">Nội dung</th><th role="columnheader">Trích dẫn</th><th role="columnheader" className="source-row-action"><span className="sr-only">Chi tiết</span></th></tr></thead><tbody role="rowgroup">
      {visibleRows.map(r => <tr role="row" key={r.articleId + ':' + r.id} data-selected={selected?.id === r.id && selected?.articleId === r.articleId}><td role="cell"><div className="source-name-cell"><span className="source-row-icon" title={kinds[r.sourceKind]}>{r.sourceKind === 'brand_material' ? <BookOpen size={16} /> : <FileText size={16} />}</span><div><button className="source-title-button" onClick={() => void run(() => openRow(r))}>{r.title}</button>
        <small>{r.domain || 'Nội bộ'}{(r.sourceRelation === 'brand' || r.sourceRelation === 'competitor') && <span className={`source-relation-badge is-${r.sourceRelation}`}>{relationTag(r)}</span>}{r.candidateSnapshotId && <span className="source-new-version">Bản mới</span>}</small></div></div></td>
        {!articleId && <td className="source-table-article" role="cell"><span className="source-card-label" aria-hidden="true">Bài viết</span><a className="source-article-link" href={articleLink(r.articleId)} title={r.articleTitle}>{r.articleTitle}</a></td>}<td className="source-topic-cell" role="cell"><span className="source-card-label" aria-hidden="true">Chủ đề</span><QuickTopics values={r.categories} topics={data.topics} disabled={readOnly || busy} save={values => saveRowTopics(r, values)} /></td><td role="cell"><span className="source-card-label" aria-hidden="true">Độ tin cậy</span><Tier value={r.trustTier} /></td><td role="cell"><span className="source-card-label" aria-hidden="true">Nội dung</span><span className={'source-status ' + (r.contentStatus === 'fetch_failed' ? 'is-blocked' : '')}><i />{statuses[r.contentStatus]}</span></td>
        <td role="cell"><span className="source-card-label" aria-hidden="true">Trích dẫn</span><span className={r.cited ? 'source-cited' : 'source-muted'}>{r.cited ? 'Đã trích dẫn' : 'Chưa dùng'}</span></td><td className="source-row-action" role="cell"><button className="source-icon-button" aria-label={'Chi tiết ' + r.title} title="Chi tiết" onClick={() => void run(() => openRow(r))}><ArrowUpRight size={15} /></button></td></tr>)}
    </tbody></table> : <div className="source-empty"><FileText size={24} /><strong>Chưa có tài liệu phù hợp</strong><span>Thêm tài liệu vào bài hoặc điều chỉnh bộ lọc.</span></div>}</div>}
    {!articleId && page === 'list' && <footer className="source-pagination"><span>{total ? currentPage * 20 + 1 : 0}-{Math.min((currentPage + 1) * 20, total)} trên {total} {tab === 'domains' ? 'tên miền' : 'tài liệu'}</span>
      <div><button className="source-icon-button" aria-label="Trang trước" disabled={currentPage === 0} onClick={() => setPageIndex(currentPage - 1)}><ChevronLeft size={15} /></button><span>Trang {currentPage + 1}/{lastPage + 1}</span><button className="source-icon-button" aria-label="Trang sau" disabled={currentPage === lastPage} onClick={() => setPageIndex(currentPage + 1)}><ChevronRight size={15} /></button></div>
    </footer>}
    {page === 'stats' && <>
      <div className="source-stat-grid">{Object.entries(statNames).map(([key, name]) => {
        const values = stats[key] || [];
        const unit = key === 'domainCategories' ? 'tên miền' : key === 'urlCategories' ? 'URL' : 'bài';
        const shown = expandedStats.includes(key) ? values : values.slice(0, 5);
        return <section className={'source-stat-card' + (key === 'domains' || key === 'urls' ? ' source-stat-featured' : '')} key={key}><header><h2>{name}</h2><span>{unit}</span></header>
          {values.length > 0 ? <><div className="source-stat-leader"><span title={label(values[0].label)}>{key.includes('Categories') ? label(values[0].label) : values[0].label}</span><button aria-label={`${label(values[0].label)}: ${values[0].count} ${unit}`} onClick={() => { setSelected(null); setDomain(null); setDrill(values[0]); }}>{values[0].count}</button></div>
          <div className="source-stat-rows">{shown.slice(1).map(s => {
            const barWidth = s.count / Math.max(values[0].count, 1) * 100;
            return <button key={s.label} title={label(s.label)} onClick={() => { setSelected(null); setDomain(null); setDrill(s); }}>
            <span className="source-stat-label" style={{ width: `${barWidth}%` }}><span>{key.includes('Categories') ? label(s.label) : s.label}</span></span><strong>{s.count}</strong><i style={{ width: `${barWidth}%` }} />
          </button>; })}</div>{values.length > 5 && <button className="source-stat-more" onClick={() => setExpandedStats(keys => keys.includes(key) ? keys.filter(k => k !== key) : [...keys, key])}>{expandedStats.includes(key) ? 'Thu gọn' : 'Xem tất cả (' + values.length + ')'}</button>}</> : <div className="source-stat-empty"><span>0</span>Chưa có dữ liệu phù hợp</div>}
        </section>;
      })}</div>
      <details className="source-method-note"><summary><Info size={14} />Cách tính thống kê</summary>
        <p>Trích dẫn là dẫn tài liệu trong bài của tòa soạn. Mặc định tính phiên bản bài hiện tại, mỗi bài chỉ một lần cho mỗi tên miền hoặc URL.</p>
        <p>Ngày lọc theo giờ Việt Nam: trích dẫn theo ngày sử dụng; tên miền theo ngày đăng ký; URL theo ngày thêm vào bài; bài theo ngày tạo. Bản ghi thiếu ngày được bỏ qua khi lọc ngày.</p>
        <p>Một đối tượng có nhiều chủ đề được tính ở từng nhãn nên tổng các nhãn có thể trùng nhau. Bộ lọc độ tin cậy và loại tài liệu không áp dụng cho chủ đề bài; loại tài liệu không áp dụng cho số tên miền theo chủ đề.</p>
      </details>
    </>}
    {page === 'shared' && <div className="source-shared-content">{sharedContent}</div>}
    </div>
    <SourcePanel open={activePanel === 'source'} title={selected?.title || 'Chi tiết tài liệu'} onOpenChange={open => { if (!open && !busy) setSelected(null); }}>
      {selected && <>
        {message && <p role="status">{message}</p>}
        {selected.originalUrl && <a className="source-external-link" href={selected.originalUrl} target="_blank" rel="noreferrer">{selected.originalUrl}<ArrowUpRight size={13} /></a>}
        <dl className="source-facts"><div><dt>Độ tin cậy</dt><dd><Tier value={selected.trustTier} /><span>{selected.tierMode === 'override' ? 'Điều chỉnh riêng' : 'Kế thừa tên miền'}</span></dd></div>
          <div><dt>Loại tài liệu</dt><dd>{kinds[selected.sourceKind]}</dd></div>
          {selected.sourceRelation && <div><dt>Nhóm tài liệu</dt><dd><span className={`source-relation-badge is-${selected.sourceRelation}`}>{relationTag(selected)}</span></dd></div>}
          <div><dt>Nội dung</dt><dd>{statuses[selected.contentStatus]}</dd></div>
          <div><dt>Tác giả</dt><dd>{selected.author || 'Chưa có'}</dd></div><div><dt>Ngày đăng</dt><dd title={stamp(selected.publishedAt)}>{shortDate(selected.publishedAt)}</dd></div>
          <div><dt>Cập nhật gốc</dt><dd title={stamp(selected.sourceUpdatedAt)}>{shortDate(selected.sourceUpdatedAt)}</dd></div><div><dt>Tải gần nhất</dt><dd>{stamp(selected.fetchedAt)}</dd></div>
          <div><dt>Chủ đề</dt><dd>{selected.categories.map(label).join(', ') || 'Chưa gán'}</dd></div></dl>
        {selected.metadataOverrides?.tierEvidence && <blockquote>{selected.metadataOverrides.tierEvidence.quote}<p>{selected.metadataOverrides.tierEvidence.reason}</p></blockquote>}
        {selected.tierMode !== 'override' && <details><summary>Căn cứ độ tin cậy của tên miền</summary><p>{decisionText(detail?.domain?.decisionReason)}</p>
          {detail?.domain?.evidence?.map(e => <blockquote key={e.id}><a href={e.url} target="_blank" rel="noreferrer">{e.url}</a><p>{e.excerpt}</p></blockquote>)}</details>}
        {selected.removedAt && <p>Đã gỡ khỏi bài. Nội dung và bằng chứng cũ được giữ để đối chiếu.</p>}
        {selected.contentStatus === 'needs_refresh' && <p className="warning-banner">Bản lưu cũ có dấu hiệu chỉ chứa đoạn giới thiệu hoặc bài liên quan. Bấm Kiểm tra cập nhật, đối chiếu rồi chọn phiên bản mới. Bản cũ không dùng cho lần truy xuất tiếp theo.</p>}
        {!readOnly && !selected.removedAt && <div className="source-panel-actions"><button className="button button-secondary" disabled={busy} onClick={() => void run(() => fetchRow(selected))}><RefreshCw size={14} />Kiểm tra cập nhật</button>
          <button className="button button-secondary" disabled={busy} onClick={() => setEdit(!edit)}>Sửa thông tin và chủ đề</button>
          <details className="source-action-menu"><summary data-plain aria-label="Thao tác với URL"><MoreHorizontal size={17} /></summary><div onClick={e => e.currentTarget.parentElement?.removeAttribute('open')}>
            <button disabled={busy} onClick={() => void run(() => fetchRow(selected))}>Tải lại</button>
            <button onClick={() => setEdit(!edit)}>Sửa thông tin</button><button onClick={() => setAttach(selected)}>Thêm vào bài khác</button><button disabled={busy} onClick={e => {
              e.currentTarget.closest('details')?.querySelector('summary')?.focus();
              confirmRemoval(selected);
            }}>Gỡ khỏi bài</button>
          </div></details></div>}
        {edit && <form className="research-form" onSubmit={e => { e.preventDefault(); void run(() => memberAction('metadata', { title, author, categories,
          ...(canEditPolicy ? { trustTier: tier || null, tierEvidence: tier ? { quote, reason, snapshotId: selected.snapshotId } : undefined } : {}),
        })); }}><label>Tiêu đề<input required value={title} onChange={e => setTitle(e.target.value)} /></label><label>Tác giả<input value={author} onChange={e => setAuthor(e.target.value)} /></label>
          <CategoryChoices topics={data.topics} value={categories} onChange={setCategories} />
          {canEditPolicy && <><fieldset><legend>Xác nhận độ tin cậy cho tài liệu trong bài</legend>
            {['', 'A', 'B', 'C'].map(value => <button type="button" key={value} aria-pressed={tier === value} onClick={() => setTier(value)}>{value || 'Kế thừa tên miền'}</button>)}
            <p>A: cơ quan nhà nước/tổ chức ngành. B: báo chí/tài liệu kỹ thuật. C: blog/diễn đàn.</p>
          </fieldset>
            {tier && <><label>Trích nguyên văn căn cứ trong nội dung đã lưu<textarea required value={quote} onChange={e => setQuote(e.target.value)} /></label><label>Lý do<textarea required value={reason} onChange={e => setReason(e.target.value)} /></label></>}</>}
          <button className="button button-primary" disabled={busy}>Lưu thông tin</button></form>}
        {detail?.candidate && <details className="source-update-notice"><summary>Phiên bản mới đang chờ chọn</summary><p>{detail.candidate.title}, {stamp(detail.candidate.fetchedAt)}</p><div className="source-readable">{detail.candidate.content}</div>
          {!readOnly && <><p>Dùng bản mới cho lần nghiên cứu tiếp theo. Trích dẫn hiện tại vẫn giữ bản bằng chứng đã dùng.</p><button className="button button-primary" disabled={busy} onClick={() => void run(() => memberAction('adopt'))}>Dùng phiên bản mới</button></>}</details>}
        <details open className="source-content-section"><summary>Nội dung đang dùng{detail?.source && ` (${detail.source.content.length.toLocaleString('vi-VN')} ký tự)`}</summary><div className="source-readable">{detail ? detail.source?.content || 'Chưa có nội dung để đọc.' : 'Đang tải nội dung…'}</div></details>
        <p>Để gắn trích dẫn: mở bài, bấm Gắn trích dẫn, chọn vị trí và đoạn trích rồi lưu. Người viết được giao bài hoặc người duyệt có thể sửa trích dẫn.</p>
        <a className="button button-secondary" href={articleLink(selected.articleId)}>Mở bài để gắn trích dẫn<ArrowUpRight size={14} /></a>
        <details><summary>Trích đoạn đã dùng ({detail?.usedExcerpts.length || 0})</summary>{detail?.usedExcerpts.length ? detail.usedExcerpts.map((u, i) => <blockquote key={i}>{u.quote}<p>Vị trí: {u.location}, {stamp(u.usedAt)}</p></blockquote>) : <p>Chưa ghi nhận trích dẫn trong phiên bản bài hiện tại.</p>}</details>
        <details><summary>Lịch sử tải và phiên bản</summary>{selected.lastFailure && <p>Lần tải thất bại: {stamp(selected.lastFailure.at)}. {selected.lastFailure.message}</p>}{detail?.history.map((h, i) => <p key={h.snapshotId}>Bản {i + 1}, {stamp(h.capturedAt)}{h.snapshotId === selected.snapshotId ? ', đang chọn' : ''}</p>)}</details>
      </>}
    </SourcePanel>
    <SourcePanel open={activePanel === 'domain'} title={domain?.domain || 'Tên miền'} onOpenChange={open => { if (!open && !busy) setDomain(null); }}>
      {domain && <>{message && <p role="status">{message}</p>}
        <dl className="source-facts"><div><dt>Tổ chức</dt><dd>{domain.organization || 'Chưa có'}</dd></div><div><dt>Độ tin cậy</dt><dd><Tier value={domain.trustTier} /></dd></div>
          <div><dt>Kho nguồn</dt><dd>{domain.policyStatus === 'allowlist' ? 'Nguồn tin cậy' : 'Nguồn không uy tín'}{domain.archivedAt && ', đã lưu trữ'}</dd></div>
          <div><dt>Chủ đề</dt><dd>{domain.categories.map(label).join(', ') || 'Chưa gán'}</dd></div><div><dt>Đánh giá gần nhất</dt><dd>{stamp(domain.assessedAt || domain.decidedAt)}</dd></div>
          <div><dt>Lý do quyết định</dt><dd>{decisionText(domain.decisionReason)}</dd></div></dl>
        <div className="source-impact-counts"><span><strong>{impact?.urls.length ?? '…'}</strong>Tài liệu liên quan</span><span><strong>{impact?.articles.length ?? '…'}</strong>Bài liên quan</span></div>
        <details open={!!action}><summary>Bài viết liên quan</summary><ul>{impact?.articles.map(a => <li key={a.id}><a href={articleLink(a.id)}>{a.title}</a></li>)}</ul>{!impact?.articles.length && <p>Chưa có bài liên quan.</p>}</details>
        <details><summary>URL liên quan</summary>{impact?.urls.map(r => <p key={`${r.articleId}:${r.id}`}><button className="source-text-button" onClick={() => void run(() => openRow(r))}>{r.originalUrl || r.title}</button>, {r.articleTitle}</p>)}</details>
        <div className="source-panel-actions"><button className="button button-secondary" onClick={() => setDiscovery(`https://${domain.domain}/`)}><Compass size={14} />Xem đánh giá và căn cứ</button>
        {canEditPolicy && <details className="source-action-menu"><summary data-plain aria-label="Thao tác với tên miền"><MoreHorizontal size={17} /></summary><div onClick={e => e.currentTarget.parentElement?.removeAttribute('open')}>
          <button onClick={() => setAction('metadata')}>Sửa thông tin</button><button onClick={() => setDiscovery(`https://${domain.domain}/`)}>Đánh giá lại để cho phép</button>
          <button onClick={() => setAction('block')}>Chặn truy cập mới</button><button onClick={() => setAction(domain.archivedAt ? 'restore' : 'archive')}>{domain.archivedAt ? 'Khôi phục danh sách' : 'Lưu trữ'}</button>
        </div></details>}</div>
        {action && canEditPolicy && <form className="research-form" onSubmit={e => { e.preventDefault(); void run(async () => {
          await post('/research/manage/domain', { domain: domain.domain, token: impact?.token, action, reason, organization: title, categories, ...(action === 'metadata' ? { trustTier: tier } : {}) }); setDomain(null); await changed();
        }); }}>
          <p>{action === 'archive' ? 'Ẩn khỏi danh sách hoạt động và ngừng sử dụng cho nghiên cứu mới. Lịch sử bài vẫn được giữ.' : action === 'restore' ? 'Đưa trở lại danh sách ở trạng thái bị chặn. Cần xét duyệt lại để cho phép.' : 'Bài liên quan được báo cập nhật nghiên cứu/kiểm chứng. Nội dung bài vẫn được giữ.'}</p>
          {action === 'metadata' && <><label>Tổ chức<input value={title} onChange={e => setTitle(e.target.value)} /></label>
            <label>Độ tin cậy<select value={tier} onChange={e => setTier(e.target.value)}><option value="A">Tier A: Nguồn chính thức</option><option value="B">Tier B</option><option value="C">Tier C</option></select></label>
            <p>Domain chính thức của thương hiệu có thể đặt Tier A. Nguồn kế thừa Tier mới khi kiểm lại bài; điều chỉnh riêng từng URL vẫn được giữ.</p>
            <CategoryChoices topics={data.topics} value={categories} onChange={setCategories} /></>}
          <label>Lý do<textarea required value={reason} onChange={e => setReason(e.target.value)} /></label><button className="button button-primary" disabled={busy || !impact}>Xác nhận thay đổi</button>
        </form>}
      </>}
    </SourcePanel>
    <SourcePanel open={activePanel === 'drill'} title={drill ? `${label(drill.label)} (${drill.count})` : 'Chi tiết thống kê'} onOpenChange={open => { if (!open) setDrill(null); }}>
      <ul>{drill?.records.map((r, i) => <li key={i}>{r.articleId && <a href={articleLink(r.articleId)}>{r.articleTitle || 'Mở bài'}</a>}
        {r.url && <p>{r.url}</p>}{r.domain && <button className="source-text-button" onClick={() => { const d = data.domains.find(d => d.domain === r.domain); if (d) void run(() => openDomain(d)); }}>{r.domain}</button>}
        {r.membershipId && <button className="button button-secondary" onClick={() => { const row = data.urls.find(x => x.id === r.membershipId && x.articleId === r.articleId); if (row) void run(() => openRow(row)); }}>Xem tài liệu</button>}</li>)}</ul>
    </SourcePanel>
    <SourcePanel open={activePanel === 'discovery'} title="Khám phá và xét duyệt tài liệu" onOpenChange={open => { if (!open) setDiscovery(null); }}>
      {discovery !== null && <SourceDiscovery embedded key={discovery} initialUrl={discovery} canEdit={canEditPolicy} refresh={changed} />}
    </SourcePanel>
    <SourcePanel open={activePanel === 'attach'} title={attach ? 'Gắn tài liệu vào bài khác' : 'Thêm tài liệu'} onOpenChange={open => { if (!open) { setAttach(null); setAdding(false); } }}>
      {(adding || attach) && <AttachSource expanded articleId={attach ? undefined : articleId} initialUrl={attach?.originalUrl} initialSourceId={attach?.originalUrl ? undefined : attach?.sourceId} refresh={changed} onNeedsApproval={setDiscovery} />}
    </SourcePanel>
    </div>
    <Modal open={!!removing} onOpenChange={open => { if (!open && !removeBusy) setRemoving(null); }}
      title="Gỡ nguồn khỏi bài viết?" description={`Gỡ “${removing?.title ?? ''}” khỏi bài “${removing?.articleTitle ?? ''}”?`}
      fallbackFocus={addSourceButton}>
      <p>Nguồn sẽ không được dùng cho lần nghiên cứu và kiểm chứng tiếp theo của bài này. Nội dung bài, trích dẫn cũ và tài liệu trong kho được giữ nguyên.</p>
      {removeError && <p className="error-inline" role="alert">{removeError}</p>}
      <div className="modal-actions">
        <button type="button" className="button button-secondary" disabled={removeBusy} onClick={() => setRemoving(null)}>Hủy</button>
        <button type="button" className="button button-primary" disabled={removeBusy || readOnly} onClick={() => void removeRow()}>
          {removeBusy ? 'Đang gỡ…' : 'Gỡ nguồn'}
        </button>
      </div>
    </Modal>
  </section>;
}
