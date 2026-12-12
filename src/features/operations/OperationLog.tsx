import { useState } from 'react';
import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';
import { PageHeading } from '../../components';
import { useAdminData } from '../admin/useAdminData';
import DateTimeFilter from '../articles/DateTimeFilter';
import './operations.css';

const names: Record<string, string> = { research: 'Bé Tiêu', curator: 'Bé Bắp', outline: 'Bé Mè', writer: 'Bé Gạo', check: 'Bé Đậu', editor: 'Bé Cám', system: 'Hệ thống' };
const statuses: Record<string, string> = { researching: 'Tìm nguồn', writing: 'Đang viết', checking: 'Đang kiểm', review: 'Chờ duyệt', failed: 'Gặp lỗi', error: 'Có lỗi', paused_by_budget: 'Hết ngân sách', published: 'Đã đăng' };
const origins: Record<string, string> = { dependency: 'Dịch vụ phụ thuộc', output_contract: 'Kết quả không đạt hợp đồng', budget: 'Ngân sách', workflow: 'Luồng xử lý', policy: 'Quyết định lọc nguồn' };
const reasons: Record<string, string> = { citation_mismatch: 'Trích dẫn không khớp', no_relevant_sources: 'Chưa có đoạn nguồn phù hợp', tier_insufficient: 'Nguồn chưa đủ điều kiện', unchecked: 'Chưa kiểm xong' };
const date = (value: string) => new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value));
const duration = (ms?: number) => ms ? `${Math.floor(ms / 60000)} phút ${Math.round(ms % 60000 / 1000)} giây` : 'Chưa đo';
type Run = { id: string; newsroomId: string; articleId?: string; title: string; updatedAt: string; status: string; historical?: boolean; engine?: string; model?: string; activeMs?: number; calls?: number; sourceCount?: number; claimCount?: number; unresolved?: number; errorCount?: number; droppedEvents?: number; verificationCalls?: number; verificationLimit?: number; reuse?: { units?: number; checkedClaims?: number }; reasons?: Record<string, number>; agents?: Record<string, { completed: number; errors: number; durationMs: number }> };
type Event = { id: string; at: string; level: string; agent?: string; reporter?: string; stage: string; operation?: string; message: string; code?: string; origin?: string; model?: string; durationMs?: number; taskId?: string; attempt?: number; contentVersion?: number; decision?: Record<string, string>; sample?: unknown };
type Listing = { runs: Run[]; hasMore: boolean; rooms: { id: string; name: string }[]; lastCleanupAt?: string; retention: { summariesDays: number; eventsDays: number; samplesDays: number; maxRunBytes: number } };

export function OperationRunDetails({ runId, admin = false }: { runId: string; admin?: boolean }) {
  const [agent, setAgent] = useState('');
  const [level, setLevel] = useState('');
  const query = new URLSearchParams({ agent, level });
  const { data, error, loading, refresh } = useAdminData<{ run: Run; events: Event[] }>(`${admin ? '/admin' : ''}/operations/runs/${encodeURIComponent(runId)}?${query}`);
  return <section className="operation-detail" aria-label="Chi tiết lượt chạy">
    <div className="operation-filters">
      <label>Bé <select value={agent} onChange={e => setAgent(e.target.value)}><option value="">Tất cả các bé</option>{Object.entries(names).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <label>Sự kiện <select value={level} onChange={e => setLevel(e.target.value)}><option value="">Tất cả</option><option value="error">Lỗi</option><option value="warning">Cảnh báo</option><option value="info">Hoạt động</option></select></label>
      <button className="button button-secondary" disabled={loading} onClick={refresh}><RefreshCw size={14} /> Tải lại</button>
    </div>
    {loading && <p role="status">Đang tải lượt chạy…</p>}
    {error && <p className="error-inline" role="alert">{error}</p>}
    {!loading && !error && data && <>
      <div className="operation-summary">
        <span>{data.run.engine === 'demo' ? 'Dữ liệu demo' : data.run.model || 'Chưa ghi model'}</span>
        <span>{data.run.sourceCount ?? 0} nguồn</span><span>{data.run.claimCount ?? 0} khẳng định, {data.run.unresolved ?? 0} chưa xác minh</span>
        <span>Kiểm chứng: {data.run.verificationCalls ?? 0}/{data.run.verificationLimit ?? 60} lượt</span>
        <span>Tái sử dụng {data.run.reuse?.units ?? 0} mục</span>
        {data.run.articleId && <a href={`#newsrooms/${data.run.newsroomId}/articles/${data.run.articleId}`}>Mở bài viết</a>}
      </div>
      {!!data.run.historical && <p className="muted">Nhập từ lịch sử bài cũ; chi tiết tác vụ có thể chưa đầy đủ.</p>}
      {!!data.run.droppedEvents && <p className="muted">Đã lược {data.run.droppedEvents} sự kiện do giới hạn dung lượng. Bằng chứng duyệt bài được lưu riêng.</p>}
      {!!Object.keys(data.run.reasons || {}).length && <ul className="operation-reasons">{Object.entries(data.run.reasons || {}).map(([key, count]) => <li key={key}>{reasons[key] || key}: {count}</li>)}</ul>}
      {!!Object.keys(data.run.agents || {}).length && <div className="table-scroll"><table className="article-table"><thead><tr><th>Bé phụ trách</th><th>Lượt hoàn tất</th><th>Sự kiện lỗi</th><th>Thời gian tác vụ</th></tr></thead><tbody>{Object.entries(data.run.agents || {}).map(([id, row]) => <tr key={id}><td>{names[id] || id}</td><td>{row.completed}</td><td>{row.errors}</td><td>{duration(row.durationMs)}</td></tr>)}</tbody></table></div>}
      <p className="muted">Thời gian tác vụ có thể chồng nhau. Các số đếm chưa phải điểm chất lượng AI.</p>
      {!data.events.length && <p>Chưa có sự kiện trong bộ lọc này, hoặc sự kiện đã hết hạn lưu.</p>}
      <ol className="operation-events">{data.events.map(event => <li key={event.id} className={`operation-event operation-event-${event.level}`}>
        <div className="operation-event-meta"><time dateTime={event.at}>{date(event.at)}</time><strong>{names[event.agent || 'system'] || event.stage}</strong>{event.operation && <code>{event.operation}</code>}{event.attempt && <span>Lần {event.attempt}</span>}</div>
        <p>{event.message}</p>
        {(event.code || event.origin) && <p>{event.code && <code>{event.code}</code>}{event.origin && `${event.code ? ", " : ""}${origins[event.origin] || event.origin}`}{event.reporter && event.reporter !== event.agent && `${event.code || event.origin ? ", " : ""}báo lại: ${names[event.reporter]}`}</p>}
        {(event.taskId || event.contentVersion !== undefined || event.sample || event.decision) && <details><summary>Chi tiết tác vụ</summary><dl><dt>Mã tác vụ</dt><dd>{event.taskId || 'Chưa ghi'}</dd><dt>Phiên bản bài</dt><dd>{event.contentVersion ?? 'Chưa ghi'}</dd><dt>Thời gian</dt><dd>{duration(event.durationMs)}</dd></dl>{event.decision && <pre>{JSON.stringify(event.decision, null, 2)}</pre>}{!!event.sample && <pre>{JSON.stringify(event.sample, null, 2)}</pre>}</details>}
      </li>)}</ol>
    </>}
  </section>;
}

export default function OperationLog() {
  const [room, setRoom] = useState('');
  const [problem, setProblem] = useState(false);
  const [offset, setOffset] = useState(0);
  const [agent, setAgent] = useState('');
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState('');
  const { data, error, loading, refresh } = useAdminData<Listing>(`/operations?${new URLSearchParams({ room, problem: String(problem), offset: String(offset), agent, since, until, q: query })}`);
  return <section className="operation-log">
    <PageHeading title="Nhật ký vận hành" />
    <div className="list-toolbar operation-filters">
      <label>Tòa soạn <select value={room} onChange={e => { setRoom(e.target.value); setOffset(0); setSelected(''); }}><option value="">Tất cả tòa soạn của tôi</option>{data?.rooms.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
      <label>Bé phụ trách <select value={agent} onChange={e => { setAgent(e.target.value); setOffset(0); }}><option value="">Tất cả</option>{Object.entries(names).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <DateTimeFilter label="Từ" dateOnly value={since} onChange={value => { setSince(value); setOffset(0); }} />
      <DateTimeFilter label="Đến" dateOnly value={until} onChange={value => { setUntil(value); setOffset(0); }} />
      <label>Tên bài <input type="search" maxLength={120} value={query} onChange={e => { setQuery(e.target.value); setOffset(0); }} /></label>
      <label><input type="checkbox" checked={problem} onChange={e => { setProblem(e.target.checked); setOffset(0); setSelected(''); }} /> Có lỗi hoặc nội dung cần xử lý</label>
      <button className="button button-secondary" disabled={loading} onClick={refresh}><RefreshCw size={15} /> Tải lại</button>
    </div>
    {error && <p className="error-inline" role="alert">{error}</p>}
    {loading && <p role="status">Đang tải nhật ký…</p>}
    {!loading && !error && !data?.runs.length && <p>Chưa có lượt chạy trong phạm vi này. Các lượt viết mới sẽ xuất hiện tại đây.</p>}
    {!loading && !error && !!data?.runs.length && <div className="table-scroll"><table className="article-table operation-table"><thead><tr><th>Lượt chạy</th><th>Tòa soạn</th><th>Trạng thái</th><th>Thời gian xử lý</th><th>Gọi AI</th><th>Cần xử lý</th></tr></thead><tbody>{data.runs.map(run => <tr key={run.id}><td><button className="operation-open" aria-expanded={selected === run.id} onClick={() => setSelected(selected === run.id ? '' : run.id)}>{selected === run.id ? <ChevronDown size={14} /> : <ChevronRight size={14} />}<span>{run.title}<small>{date(run.updatedAt)}</small></span></button></td><td>{data.rooms.find(r => r.id === run.newsroomId)?.name || 'Chưa có'}</td><td>{statuses[run.status] || run.status}</td><td>{duration(run.activeMs)}</td><td>{run.calls ?? 0}</td><td>{run.errorCount ?? 0} lỗi, {run.unresolved ?? 0} khẳng định</td></tr>)}</tbody></table></div>}
    {data && <div className="operation-pagination"><button className="button button-secondary" disabled={!offset || loading} onClick={() => { setOffset(Math.max(0, offset - 50)); setSelected(''); }}>Trang trước</button><span>Trang {offset / 50 + 1}</span><button className="button button-secondary" disabled={!data.hasMore || loading} onClick={() => { setOffset(offset + 50); setSelected(''); }}>Trang sau</button></div>}
    {selected && <OperationRunDetails key={selected} runId={selected} />}
    {data && <details className="operation-retention"><summary>Giới hạn lưu trữ và tự dọn</summary><p>Tổng kết {data.retention.summariesDays} ngày, sự kiện {data.retention.eventsDays} ngày, mẫu lỗi {data.retention.samplesDays} ngày. Mỗi lượt tối đa {Math.round(data.retention.maxRunBytes / 1024)} KiB sự kiện. Mặc định lưu mã tham chiếu và thông tin ngắn.</p>{data.lastCleanupAt && <p>Dọn gần nhất: {date(data.lastCleanupAt)}.</p>}</details>}
  </section>;
}
