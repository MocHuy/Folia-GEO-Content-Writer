import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowRight, Check, ChevronDown, Download, Play, Plus, RefreshCw } from "lucide-react";
import { api, post } from "../../api";
import "./visibility.css";

const labels = {
  brand_mentions: "Lượt nhắc thương hiệu",
  citation: "Trích dẫn website thương hiệu",
  share_of_voice: "Tỷ trọng lượt nhắc (SoV)",
  sentiment: "Sắc thái",
  prominence: "Độ nổi bật",
} as const;
const hints: Record<keyof typeof labels, string> = {
  brand_mentions: "Số lần AI nhắc tên thương hiệu trong một câu trả lời.",
  citation: "Số lần AI dẫn nguồn thuộc website thương hiệu.",
  share_of_voice: "Phần thương hiệu chiếm trong tổng lượt nhắc, tính cả đối thủ.",
  sentiment: "Từ −1 (tiêu cực) đến +1 (tích cực), khi có nhắc thương hiệu.",
  prominence: "Càng gần 1 khi thương hiệu được nhắc càng sớm.",
};
const statusLabels: Record<string, string> = {
  pending: "Đang chờ", running: "Đang đo", partial: "Kết quả một phần",
  completed: "Đã hoàn tất", failed: "Đo thất bại",
};
const phaseLabels = { before: "Trước", after: "Sau" };
const phaseHints = { before: "Chỉ có nguồn nền", after: "Có thêm bài viết" };
type Metric = keyof typeof labels;
type Phase = keyof typeof phaseLabels;
type Stat = { mean: number | null; std: number | null; n: number; missing: number };
type JobRow = { id: string; status: string; article_title: string; brand_name: string; created_at: string; topics?: string[] };
type Source = { title: string; url: string | null; quote: string; chunk_id: string; brand_domain?: boolean };
type CorpusSource = {
  id: string; title: string; url: string | null; origin: string;
  snapshot_id: string | null; version: number | null;
};
type TaskKey = { prompt_id: string; repeat: number; phase: Phase };
type PromptInput = {
  run_id: string; name: string; brand: { version: number }; prompt_set: { id?: string; version: number };
  topics: string[]; label?: string | null; prompts: { id: string; text: string }[];
};
type Options = {
  prompt_input: PromptInput | null;
  /** Every passed set of the profile, newest first; older backends omit it. */
  prompt_inputs?: PromptInput[];
  model: { name: string } | null;
  sources?: CorpusSource[]; source_count: number; repeats: number;
  articles: { id: string; title: string; status: string; revision_id: string }[];
};
type Job = {
  analysis_revision?: number;
  config: {
    id: string; prompt_ids: string[]; repeats: number; model: { name: string }; corpora: Record<Phase, { content_sha256: string }>;
    retrieval?: { implementation?: { id: string; version: number }; top_k?: number };
  };
  result: {
    created_at: string; status: string; origin: "fixture" | "provider"; progress: { total: number; succeeded: number; failed: number; pending: number };
    tasks: (TaskKey & { status: string; response: { text: string } | null; errors: { code: string; message: string }[] })[]; // ui-lint-ignore: TypeScript intersection, not display text.
    usage: { cache_hits: number; input_tokens: number | null; output_tokens: number | null };
    metrics: Record<Phase, Record<Metric, Stat> & { share_of_voice: Stat & { pooled: { value: number | null } } }>;
  };
  details: (TaskKey & { cache_attempt: string | null; analysis: {
    citations: Source[]; retrieved: Source[];
    mentions: { quote: string; start: number; end: number; sentiment: string; entity: string }[];
  } | null })[];
  missing: TaskKey[];
  corpus_manifest?: Record<Phase, CorpusSource[]>;
  article_title: string; brand_name: string; source_count: number; sample_source_count: number; topics?: string[];
  repeat_metrics: Record<Phase, Record<Metric, Stat>>;
  delta_metrics: Record<Metric, Stat>;
  metric_explanations?: Record<Phase, Partial<Record<Metric, string>>>;
  matched_share_of_voice: Record<Phase, number | null>;
  questions: Record<string, string>;
  stop_reason: string | null;
  calls: number;
  charged_tokens: number;
  limits: { max_calls: number; max_tokens: number };
  attempt_log: (TaskKey & { attempt_id: string; status: string; error: string | null; charged_tokens: number })[]; // ui-lint-ignore: TypeScript intersection, not display text.
};


const number = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const pad = (value: number) => String(value).padStart(2, "0");
/** dd/MM/yyyy HH:mm, as UI_RULES T6 asks. */
const formatDate = (value: string) => {
  const day = new Date(value);
  return `${pad(day.getDate())}/${pad(day.getMonth() + 1)}/${day.getFullYear()} ${pad(day.getHours())}:${pad(day.getMinutes())}`;
};
const formatMetric = (value: number | null, suffix = "") => value === null ? "Chưa có" : number.format(value) + suffix;
const keyFor = (item: TaskKey) => [item.prompt_id, item.phase, item.repeat].join("/");
const active = (status?: string) => status === "pending" || status === "running";
const sentimentLabels: Record<string, string> = { positive: "Tích cực", neutral: "Trung tính", negative: "Tiêu cực" };
const attemptLabels: Record<string, string> = { succeeded: "Thành công", failed: "Lỗi", running: "Đang chạy", pending: "Đang chờ" };

function metricReason(job: Job, phase: Phase, metric: Metric) {
  const supplied = job.metric_explanations?.[phase]?.[metric];
  if (supplied) return supplied;
  if (metric === "sentiment" && job.result.metrics[phase].brand_mentions.mean === 0)
    return "Không áp dụng: câu trả lời không nhắc thương hiệu.";
  return job.repeat_metrics[phase][metric].mean === null ? "Chưa đủ dữ liệu cho chỉ số này." : null;
}

/** The article under test has no website URL yet; it is recognised by its title in the run's source list. */
function articleTitleOf(job: Job) {
  return job.corpus_manifest?.after.find(source => source.origin === "article_revision")?.title ?? job.article_title;
}

/** Display only: drop footnote markers like [4] and a leading list bullet copied from the page. */
const cleanQuote = (text: string) => text.replace(/\s*\[\d+\]/g, "").replace(/^[•\-*]\s*/, "").trim();

function SourceList({ sources, article }: { sources: Source[]; article: string }) {
  if (!sources.length) return <p className="vr-empty">Không có đoạn nào.</p>;
  // Passages of one source sit under a single row, in the order AI received them.
  const groups = sources.reduce<{ title: string; url: string | null; items: Source[] }[]>((list, source) => {
    const found = list.find(item => item.title === source.title && item.url === source.url);
    if (found) found.items.push(source);
    else list.push({ title: source.title, url: source.url, items: [source] });
    return list;
  }, []);
  return <ul className="vr-sources">
    {groups.map(group => <li key={group.title + (group.url ?? "")}>
      <details>
        <summary>
          <span className="vr-source-mark" aria-hidden="true">{group.title.trim().charAt(0).toUpperCase()}</span>
          <span className="vr-source-name">{group.title}</span>
          {!group.url && group.title === article && <span className="vr-chip" data-tone="accent">Bài viết đang đo</span>}
          <span className="vr-source-count">{group.items.length} đoạn</span>
          <ChevronDown size={14} aria-hidden="true" />
        </summary>
        <ol className="vr-passages">
          {group.items.map((source, index) => <li key={source.chunk_id + index}>{cleanQuote(source.quote)}</li>)}
        </ol>
        {group.url && <a className="vr-link" href={group.url} target="_blank" rel="noreferrer">Mở trang nguồn</a>}
      </details>
    </li>)}
  </ul>;
}

function downloadResults(job: Job) {
  const blob = new Blob([JSON.stringify(job, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "uc07-" + job.config.id + ".json";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** One plain sentence for a first reader: did the article change how often AI names the brand? */
function summary(job: Job) {
  const before = job.repeat_metrics.before.brand_mentions.mean;
  const after = job.repeat_metrics.after.brand_mentions.mean;
  if (before === null || after === null) return null;
  const trend = after > before ? "tăng" : after < before ? "giảm" : "không đổi";
  return <>Sau khi thêm bài viết, lượt nhắc thương hiệu trung bình mỗi câu trả lời <strong>{trend}</strong>
    {trend === "không đổi" ? <> ở mức <strong>{number.format(after)}</strong>.</>
      : <> từ <strong>{number.format(before)}</strong> lên <strong>{number.format(after)}</strong>.</>}</>;
}

/** Read straight from the stored answers: in how many answers with the article did AI cite it? */
function articleUse(job: Job) {
  const article = articleTitleOf(job);
  const answered = job.details.filter(item => item.phase === "after" && item.analysis);
  const cited = answered.filter(item => item.analysis!.citations.some(source => !source.url && source.title === article));
  return { total: answered.length, cited: cited.length };
}

function Delta({ value, suffix }: { value: number | null; suffix: string }) {
  if (value === null || value === 0) return <span className="vr-delta">Không đổi</span>;
  const direction = value > 0 ? "up" : "down";
  return <span className="visibility-delta vr-delta" data-direction={direction} title="Sau trừ Trước, chỉ tính các cặp lượt có dữ liệu ở cả hai kho.">
    {value > 0 ? "+" : ""}{formatMetric(value, suffix)}
  </span>;
}

/** Share of the bar for one value; counts scale to the larger side, the rest have a fixed range. */
function share(metric: Metric, value: number | null, peak: number) {
  if (value === null) return 0;
  if (metric === "share_of_voice") return value / 100;
  if (metric === "sentiment") return (value + 1) / 2;
  if (metric === "prominence") return value;
  return peak ? value / peak : 0;
}

function MetricRow({ job, metric }: { job: Job; metric: Metric }) {
  const [before, after] = (["before", "after"] as const).map(phase => job.repeat_metrics[phase][metric]);
  const [reasonBefore, reasonAfter] = (["before", "after"] as const).map(phase => metricReason(job, phase, metric));
  const reason = reasonBefore && reasonBefore === reasonAfter ? reasonBefore : null;
  const suffix = metric === "share_of_voice" ? "%" : "";
  const voice = job.matched_share_of_voice;
  const delta = metric === "share_of_voice"
    ? voice.before !== null && voice.after !== null ? voice.after - voice.before : null
    : job.delta_metrics[metric].mean;
  const peak = Math.max(before.mean ?? 0, after.mean ?? 0);
  const tip = (phase: Phase) => {
    const values = job.repeat_metrics[phase][metric];
    return metricReason(job, phase, metric) ?? (values.std ? `±${formatMetric(values.std, suffix)} qua ${values.n} lượt` : `${values.n} lượt`);
  };
  return <li className="vr-metric" data-empty={reason ? "yes" : undefined}>
    <span className="vr-metric-name" title={hints[metric]}>{labels[metric]}</span>
    {reason ? <span className="vr-metric-na" title={reason}>Chưa tính, {metric === "sentiment" || metric === "share_of_voice" ? "chưa có lượt nhắc" : "chưa đủ dữ liệu"}</span> : <>
      <span className="vr-bars" aria-hidden="true">
        {([["before", before.mean], ["after", after.mean]] as const).map(([phase, value]) =>
          <span key={phase} className="vr-bar" data-phase={phase}><i style={{ inlineSize: `${Math.max(0, Math.min(1, share(metric, value, peak))) * 100}%` }} /></span>)}
      </span>
      <span className="vr-metric-values">
        <span title={tip("before")}><span className="sr-only">Trước: </span>{formatMetric(before.mean, suffix)}</span>
        <ArrowRight size={12} aria-hidden="true" />
        <strong title={tip("after")}><span className="sr-only">Sau: </span>{formatMetric(after.mean, suffix)}</strong>
      </span>
      <Delta value={delta} suffix={metric === "share_of_voice" ? " điểm %" : ""} />
    </>}
  </li>;
}

function Glossary({ job }: { job: Job }) {
  const box = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    // Behaves like a popover: a click elsewhere or Escape closes it.
    const close = (event: MouseEvent | KeyboardEvent) => {
      const node = box.current;
      if (!node?.open) return;
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !node.contains(event.target as Node)) node.open = false;
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, []);
  return <details className="vr-glossary" ref={box}>
    <summary>Cách đọc</summary>
    <dl>
      {(Object.keys(labels) as Metric[]).map(metric => <div key={metric}><dt>{labels[metric]}</dt><dd>{hints[metric]}</dd></div>)}
      <div><dt>Hai thanh</dt><dd>Thanh xám là kho Trước, thanh đất nung là kho Sau; mỗi số là trung bình {job.config.repeats} lượt hỏi.</dd></div>
      <div><dt>Lưu ý</dt><dd>Bài chưa xuất bản chưa có URL, nên chưa tính là trích dẫn website.</dd></div>
    </dl>
  </details>;
}

function Answer({ job, phase, queryId, repeat, article }: { job: Job; phase: Phase; queryId: string; repeat: number; article: string }) {
  const [view, setView] = useState<"cited" | "read" | null>(null);
  const key = keyFor({ phase, prompt_id: queryId, repeat });
  const task = job.result.tasks.find(item => keyFor(item) === key);
  const analysis = job.details.find(item => keyFor(item) === key)?.analysis;
  const mentioned = analysis?.mentions.some(item => item.entity === "brand");
  const toggle = (next: "cited" | "read") => setView(current => current === next ? null : next);
  return <section className="vr-answer" data-phase={phase} aria-label={phaseLabels[phase]}>
    <header>
      <span className="vr-phase" data-phase={phase}>{phaseLabels[phase]}</span>
      <span className="vr-phase-hint">{phaseHints[phase]}</span>
      {analysis && <span className="visibility-mention-flag vr-mention" data-mentioned={mentioned ? "yes" : "no"}>
        {mentioned && <Check size={12} aria-hidden="true" />}{mentioned ? "Có nhắc thương hiệu" : "Không nhắc thương hiệu"}</span>}
    </header>
    {task?.response ? <>
      <div className="vr-response" key={key}>{task.response.text}</div>
      {!!analysis?.mentions.length && <ul className="vr-mentions" aria-label="Lượt nhắc đã nhận diện">
        {analysis.mentions.map((item, index) => <li key={index}>{item.quote}: {sentimentLabels[item.sentiment]}</li>)}
      </ul>}
      {analysis && <footer>
        <span className="vr-footer-label">Nguồn</span>
        <button type="button" aria-expanded={view === "cited"} onClick={() => toggle("cited")}>
          <strong>{analysis.citations.length}</strong> được trích</button>
        <button type="button" aria-expanded={view === "read"} onClick={() => toggle("read")}>
          <strong>{analysis.retrieved.length}</strong> được đọc</button>
      </footer>}
      {analysis && view && <div className="vr-source-panel">
        <p>{view === "cited" ? "Đoạn AI dùng làm căn cứ cho câu trả lời." : "Đoạn AI được đọc trước khi trả lời, không nhất thiết dùng hết."}</p>
        <SourceList sources={view === "cited" ? analysis.citations : analysis.retrieved} article={article} />
      </div>}
    </> : <p className="vr-empty">{task?.errors[0] ? `${task.errors[0].message} (${task.errors[0].code})` : "Chưa có câu trả lời cho lượt này."}</p>}
  </section>;
}

function Results({ job }: { job: Job }) {
  const progress = job.result.progress;
  const [queryId, setQueryId] = useState(job.config.prompt_ids[0]);
  const [repeat, setRepeat] = useState(1);
  const running = active(job.result.status);
  const headline = summary(job);
  const use = articleUse(job);
  const article = articleTitleOf(job);
  const retrieval = job.config.retrieval;
  const provider = job.result.origin === "provider";
  const manifest = job.corpus_manifest?.after ?? [];
  return <div className="vr">
    <header className="vr-head">
      <div className="vr-head-text">
        <span className="vr-eyebrow">
          <span className="visibility-status" data-status={job.result.status}>{statusLabels[job.result.status]}</span>
          {formatDate(job.result.created_at)}
        </span>
        <h2>{job.article_title}</h2>
        <p className="vr-meta">
          {job.topics?.length ? <span>Bộ câu hỏi: {job.topics.join(", ")}</span> : null}
          <span>{job.config.prompt_ids.length} câu, {job.config.repeats} lượt mỗi câu</span>
        </p>
      </div>
      {!running && <button type="button" className="button button-secondary button-small" onClick={() => downloadResults(job)}>
        <Download size={14} aria-hidden="true" /> Tải JSON
      </button>}
    </header>
    {job.result.origin === "fixture" && <p className="visibility-notice">Dữ liệu mô phỏng dùng để thử luồng, không phải câu trả lời thật của AI.</p>}
    {job.sample_source_count > 0 && <p className="visibility-notice">Kho có {job.sample_source_count} nguồn minh họa.</p>}
    {job.stop_reason === "budget" && <p className="visibility-notice">Lần đo đã dừng vì chạm giới hạn. Tăng giới hạn ở cuối trang để chạy tiếp.</p>}
    {job.stop_reason === "model_changed" && <p className="visibility-notice">Cần cấu hình lại model và phiên bản phép đo ban đầu để tiếp tục.</p>}
    {job.stop_reason === "task_errors" && <p className="visibility-notice">Một số lượt hỏi không có câu trả lời. Chọn câu và lượt tương ứng bên dưới để xem lỗi.</p>}
    {(running || progress.failed > 0 || progress.pending > 0) && <div className="visibility-progress" role="status">
      <span>{running ? "Đang hỏi AI" : "Đã xử lý"} <strong>{progress.succeeded + progress.failed}/{progress.total} lượt</strong></span>
      <progress value={progress.succeeded + progress.failed} max={progress.total} aria-label="Tiến độ đo" />
      <span className="vr-muted">{progress.succeeded} thành công, {progress.failed} lỗi, {progress.pending} chưa xong</span>
    </div>}

    <div className="vr-overview">
      <section className="vr-verdict" aria-label="Kết luận">
        <span className="vr-label">Kết luận</span>
        {headline && <p className="visibility-summary">{headline}</p>}
        <div className="vr-use">
          <span className="vr-use-count"><strong>{use.cited}</strong>/{use.total}</span>
          <span className="vr-use-text">câu trả lời có bài viết dẫn bài làm nguồn</span>
          {use.total > 0 && use.total <= 30 && <span className="vr-dots" aria-hidden="true">
            {Array.from({ length: use.total }, (_, i) => <i key={i} data-on={i < use.cited ? "yes" : undefined} />)}
          </span>}
        </div>
      </section>
      <section className="vr-metrics" aria-label="Chỉ số">
        <div className="vr-metrics-head">
          <span className="vr-label">Chỉ số, trước và sau khi thêm bài</span>
          <Glossary job={job} />
        </div>
        <ul className="vr-metric-list" role="region" aria-label="So sánh trước và sau" tabIndex={0}>
          {(Object.keys(labels) as Metric[]).map(metric => <MetricRow key={metric} job={job} metric={metric} />)}
        </ul>
      </section>
    </div>

    <section className="vr-inspect" aria-label="Đối chiếu câu trả lời">
      {/* Turn and question stay in reach while reading two long answers side by side. */}
      <div className="vr-inspect-bar">
        <div className="vr-inspect-head">
          <h3>Câu trả lời của AI</h3>
          <div className="vr-segment" role="group" aria-label="Lượt hỏi">
            {Array.from({ length: job.config.repeats }, (_, i) => <button type="button" key={i}
              aria-pressed={repeat === i + 1} onClick={() => setRepeat(i + 1)}>Lượt {i + 1}</button>)}
          </div>
        </div>
        <label className="vr-question"><span>Câu hỏi</span>
          <select value={queryId} onChange={event => setQueryId(event.target.value)}>
            {job.config.prompt_ids.map(id => <option value={id} key={id}>{job.questions[id]}</option>)}
          </select></label>
      </div>
      <div className="vr-compare">
        {(["before", "after"] as const).map(phase => <Answer key={phase} job={job} phase={phase} queryId={queryId} repeat={repeat} article={article} />)}
      </div>
    </section>

    <details className="vr-technical">
      <summary>Chi tiết kỹ thuật</summary>
      <dl className="vr-facts">
        {provider && <div><dt>Model trả lời</dt><dd>{job.config.model.name}</dd></div>}
        <div><dt>Lượt gọi AI</dt><dd>{number.format(job.calls)}<span> trên {number.format(job.limits.max_calls)}</span></dd></div>
        <div><dt>Token đã dùng</dt><dd>{number.format(job.charged_tokens)}<span> trên {number.format(job.limits.max_tokens)}</span></dd></div>
        {job.result.usage.cache_hits > 0 && <div><dt>Dùng lại kết quả cũ</dt><dd>{job.result.usage.cache_hits} lượt</dd></div>}
        {retrieval?.implementation && <div><dt>Cách chọn đoạn nguồn</dt>
          <dd>BM25 bản {retrieval.implementation.version}{retrieval.top_k ? <span>, {retrieval.top_k} đoạn mỗi câu</span> : null}</dd></div>}
        {job.analysis_revision && <div><dt>Bộ nhận diện thương hiệu</dt><dd>Bản {job.analysis_revision}</dd></div>}
      </dl>
      {manifest.length > 0 && <>
        <h4>Nguồn AI được đọc</h4>
        <ul className="vr-corpus">
          {manifest.map(source => <li key={source.id}>
            {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : <span>{source.title}</span>}
            {source.origin === "article_revision" && <span className="vr-chip" data-tone="accent">Chỉ ở kho Sau</span>}
            {source.origin === "self-authored-fixture" && <span className="vr-chip">Nguồn minh họa</span>}
          </li>)}
        </ul>
      </>}
      {job.attempt_log.length > 0 && <details className="vr-log">
        <summary>Nhật ký từng lượt gọi ({job.attempt_log.length})</summary>
        <table>
          <thead><tr><th scope="col">Câu</th><th scope="col">Kho</th><th scope="col">Lượt</th><th scope="col">Kết quả</th><th scope="col">Token</th></tr></thead>
          <tbody>{job.attempt_log.map(item => <tr key={item.attempt_id}>
            <td>{item.prompt_id}</td><td>{phaseLabels[item.phase]}</td><td>{item.repeat}</td>
            <td>{item.error ?? attemptLabels[item.status] ?? item.status}</td><td>{number.format(item.charged_tokens)}</td>
          </tr>)}</tbody>
        </table>
      </details>}
      <p className="vr-muted">File JSON chứa đủ câu trả lời, nguồn và mã kiểm tra để đối chiếu lại lần đo.</p>
    </details>
  </div>;
}

/** Saved runs as a two-line list: article, then question set, time and state. */
function RunPicker({ runs, value, onChange }: { runs: JobRow[]; value: string; onChange: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const current = runs.find(item => item.id === value);
  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const line = (item: JobRow) => <>
    <span className="visibility-run-title">{item.article_title}</span>
    <span className="visibility-run-meta">
      <span className="visibility-run-dot" data-status={item.status} aria-hidden="true" />
      {statusLabels[item.status] ?? item.status}
      <span>{formatDate(item.created_at)}</span>
      {item.topics?.length ? <span>{item.topics.join(", ")}</span> : null}
    </span>
  </>;
  return <div className="visibility-run-picker" ref={box}>
    <span className="visibility-run-label" id="visibility-run-label">Lần đo <small>{runs.length} lần đã lưu</small></span>
    <button type="button" className="visibility-run-trigger" aria-haspopup="listbox" aria-expanded={open}
      aria-labelledby="visibility-run-label" onClick={() => setOpen(state => !state)}>
      <span className="visibility-run-text">{current ? line(current) : <span className="visibility-run-title">{value ? "Lần đo vừa tạo" : "Chọn lần đo đã lưu"}</span>}</span>
      <ChevronDown size={16} aria-hidden="true" />
    </button>
    {open && <ul className="visibility-run-menu" role="listbox" aria-labelledby="visibility-run-label">
      {runs.map(item => <li key={item.id} role="option" aria-selected={item.id === value} tabIndex={0}
        onClick={() => { onChange(item.id); setOpen(false); }}
        onKeyDown={event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onChange(item.id); setOpen(false); } }}>
        <span className="visibility-run-text">{line(item)}</span>
        {item.id === value && <Check size={14} aria-hidden="true" />}
      </li>)}
    </ul>}
  </div>;
}

function Step({ index, done, title, children, action }: {
  index: number; done: boolean; title: string; children: ReactNode; action?: ReactNode;
}) {
  return <li className="visibility-step" data-done={done ? "yes" : "no"}>
    <span className="visibility-step-mark" aria-hidden="true">{done ? <Check size={14} /> : index}</span>
    <div className="visibility-step-body">
      <strong>{title}<span className="sr-only">{done ? ": đã sẵn sàng" : ": cần bổ sung"}</span></strong>
      {children}
    </div>
    {action && <div className="visibility-step-action">{action}</div>}
  </li>;
}

export default function VisibilityPanel({ inputKey, profile, onPrompts, onSources, onArticles }: {
  inputKey: string; profile?: { id: string; version: number }; onPrompts: () => void;
  onSources?: () => void; onArticles?: () => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [history, setHistory] = useState<JobRow[]>([]);
  const [article, setArticle] = useState("");
  const [sample, setSample] = useState(false);
  const [runId, setRunId] = useState("");
  const pickedFor = useRef<string | undefined>(undefined);
  const [sourceIds, setSourceIds] = useState<string[]>([]);
  const [reloadOptions, setReloadOptions] = useState(0);
  const [resumeCalls, setResumeCalls] = useState(0);
  const [resumeTokens, setResumeTokens] = useState(0);
  const [jobId, setJobId] = useState("");
  const [job, setJob] = useState<Job>();
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [setupOpen, setSetupOpen] = useState(false);
  const requestId = useRef<{ signature: string; id: string } | undefined>(undefined);
  const promptSets = options?.prompt_inputs ?? (options?.prompt_input ? [options.prompt_input] : []);
  // A deleted default set leaves prompt_input empty; any remaining set can still be measured.
  const promptInput = promptSets.find(item => item.run_id === runId) ?? options?.prompt_input ?? promptSets[0] ?? null;
  const promptCount = promptInput?.prompts.length ?? 0;
  const availableSources = options?.sources;
  const selectedSamples = availableSources?.filter(source => source.snapshot_id &&
    sourceIds.includes(source.snapshot_id) && source.origin === "self-authored-fixture").length ?? 0;
  const repeats = options?.repeats ?? 3;
  const total = (sample ? Math.min(2, promptCount) : promptCount) * repeats * 2;
  // Automatic ceiling with headroom for retries; a run that hits it can be resumed with higher limits.
  const calls = total ? total + Math.max(4, Math.ceil(total / 3)) : 0;
  const tokens = total * 14_000;

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams();
    if (inputKey) query.set("input_key", inputKey);
    if (profile) {
      query.set("profile_id", profile.id);
      query.set("profile_version", String(profile.version));
    }
    const signal = controller.signal;
    void Promise.all([api<Options>(`/visibility/options?${query}`, { signal }),
      api<JobRow[]>("/visibility/jobs", { signal })]).then(([data, past]) => {
      if (signal.aborted) return;
      setOptions(data);
      // Reloading keeps the set the user picked; opening from another set picks that set.
      const keepPick = pickedFor.current === inputKey;
      pickedFor.current = inputKey;
      setRunId(current => keepPick && (data.prompt_inputs ?? []).some(item => item.run_id === current)
        ? current : data.prompt_input?.run_id ?? data.prompt_inputs?.[0]?.run_id ?? "");
      setSourceIds((data.sources ?? []).flatMap(source => source.snapshot_id ? [source.snapshot_id] : []));
      setHistory(past);
      setJobId(current => current || (past.find(item => active(item.status))?.id ?? past[0]?.id ?? ""));
      setArticle(current => data.articles.some(item => item.revision_id === current) ? current : (data.articles[0]?.revision_id ?? ""));
    }).catch(problem => { if (!signal.aborted) setError(problem.message); });
    return () => controller.abort();
  }, [inputKey, profile?.id, profile?.version, reloadOptions]);


  useEffect(() => {
    if (!jobId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    const update = async () => {
      try {
        const detail = await api<Job>(`/visibility/jobs/${jobId}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setJob(detail);
        if (active(detail.result.status)) timer = window.setTimeout(update, 1800);
        else setHistory(await api<JobRow[]>("/visibility/jobs", { signal: controller.signal }));
      } catch (problem) {
        if (!controller.signal.aborted) {
          setError(problem instanceof Error ? problem.message : "Chưa tải được lần đo.");
          timer = window.setTimeout(update, 4500);
        }
      }
    };
    void update();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [jobId, reload]);

  useEffect(() => {
    if (job?.stop_reason === "budget") {
      setResumeCalls(job.limits.max_calls);
      setResumeTokens(job.limits.max_tokens);
    }
  }, [job?.stop_reason, job?.limits.max_calls, job?.limits.max_tokens, jobId]);

  async function start(resume = false) {
    if (busy || (!resume && !promptInput)) return;
    setBusy(true);
    setError("");
    const budget = { max_calls: calls, max_tokens: tokens };
    try {
      if (resume) {
        await post(`/visibility/jobs/${jobId}/resume`, { max_calls: resumeCalls, max_tokens: resumeTokens });
        setJob(await api<Job>(`/visibility/jobs/${jobId}`));
        setReload(previous => previous + 1);
        return;
      }
      const input = promptInput!;
      const args = { ...budget, run_id: input.run_id, revision_id: article, confirm_provider: true,
        ...(availableSources ? { source_snapshot_ids: sourceIds } : {}),
        ...(sample ? { prompt_ids: input.prompts.slice(0, 2).map(item => item.id) } : {}) };
      const signature = JSON.stringify(args);
      if (requestId.current?.signature !== signature) requestId.current = { signature, id: crypto.randomUUID() };
      const saved = await post<{ id: string }>("/visibility/jobs", { ...args, request_id: requestId.current.id });
      requestId.current = undefined;
      setJob(undefined);
      setJobId(saved.id);
      setSetupOpen(false);
      setReload(previous => previous + 1);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Chưa thực hiện được lần đo.");
    } finally {
      setBusy(false);
    }
  }

  const sourceCount = availableSources ? sourceIds.length : options?.source_count ?? 0;
  const storedSources = availableSources?.length ?? options?.source_count ?? 0;
  const running = active(job?.result.status);
  const blocker = !options ? "" : !promptInput ? "Cần một bộ câu hỏi đã lọc trùng."
    : !storedSources ? "Cần ít nhất một tài liệu trong Kho tri thức."
    : !sourceCount ? "Chọn ít nhất một nguồn nền."
    : !article ? "Chọn bài viết cần đo."
    : !options.model ? "Backend chưa cấu hình model trả lời."
    : running ? "Đang có một lần đo chạy. Chờ lần đo này xong."
    : "";
  const stopped = job?.stop_reason === "budget" || job?.stop_reason === "model_changed";
  const showSetup = setupOpen || (!!options && !history.length && !jobId);

  const setup = options && <section className="visibility-setup" aria-label="Cấu hình phép đo">
    <header className="visibility-setup-head">
      <h2>Lần đo mới</h2>
      <div className="visibility-result-actions">
        <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => {
          setError("");
          setReloadOptions(value => value + 1);
        }}><RefreshCw size={14} aria-hidden="true" /> Tải lại bài và nguồn</button>
        {!!history.length && <button type="button" className="button button-secondary button-small"
          onClick={() => setSetupOpen(false)}>Hủy</button>}
      </div>
    </header>
    <div className="visibility-explainer">
      <p className="visibility-explainer-lead">Bài viết của bạn có giúp AI nhắc đến thương hiệu nhiều hơn không?</p>
      <p className="visibility-explainer-text">Khi khách hàng hỏi AI, câu trả lời dựa vào những nguồn AI đọc được. Folia dựng lại tình huống đó hai lần, chỉ khác nhau đúng một bài viết, để thấy bài viết thay đổi câu trả lời ra sao.</p>
      <ol className="visibility-flow">
        <li>
          <span className="visibility-flow-tag">Trước</span>
          <strong>Hỏi AI với nguồn nền</strong>
          <small>AI trả lời {promptCount || "các"} câu hỏi khách hàng, chỉ dựa trên tài liệu đã có trong Kho tri thức.</small>
        </li>
        <li aria-hidden="true" className="visibility-flow-arrow"><ArrowRight size={16} /></li>
        <li>
          <span className="visibility-flow-tag" data-phase="after">Sau</span>
          <strong>Thêm bài viết rồi hỏi lại</strong>
          <small>Giữ nguyên câu hỏi và nguồn nền, chỉ thêm bài viết bạn chọn.</small>
        </li>
        <li aria-hidden="true" className="visibility-flow-arrow"><ArrowRight size={16} /></li>
        <li>
          <span className="visibility-flow-tag" data-phase="compare">So sánh</span>
          <strong>Đọc phần chênh lệch</strong>
          <small>Lượt nhắc thương hiệu, trích dẫn website, tỷ trọng so với đối thủ, sắc thái và độ nổi bật.</small>
        </li>
      </ol>
      <p className="visibility-explainer-note">Mỗi câu được hỏi {repeats} lượt ở mỗi bên để giảm yếu tố ngẫu nhiên. Đây là phép đo mô phỏng trên kho tri thức của tòa soạn, không phải số liệu đo trực tiếp trên ChatGPT, Gemini hay Google.</p>
    </div>
    <ol className="visibility-steps">
      <Step index={1} done={!!promptInput} title="Bộ câu hỏi khách hàng"
        action={!promptInput && <button type="button" className="button button-secondary button-small" onClick={onPrompts}>
          Mở Câu hỏi khách hàng <ArrowRight size={14} aria-hidden="true" /></button>}>
        {promptInput && promptSets.length > 1 ? <>
          <label className="visibility-inline-field"><span className="sr-only">Bộ câu hỏi dùng để đo</span>
            <select value={promptInput.run_id} onChange={event => setRunId(event.target.value)}>
              {promptSets.map(item => <option key={item.run_id} value={item.run_id}>
                {item.label || item.topics.join(", ")} · {item.prompts.length} câu</option>)}
            </select></label>
          <small>{promptSets.length} bộ đã lọc trùng xong của {promptInput.name}. Bộ chưa lọc trùng xong không hiện ở đây.</small>
        </> : promptInput ? <>
          <span>{promptInput.label || promptInput.name} · {promptCount} câu đã lọc trùng</span>
          <small>{promptInput.topics.join(" · ")}</small>
        </> : <span>Chưa có bộ câu hỏi đã hoàn tất lọc trùng.</span>}
      </Step>
      <Step index={2} done={sourceCount > 0} title="Nguồn nền"
        action={!storedSources && onSources && <button type="button" className="button button-secondary button-small" onClick={onSources}>
          Mở Kho tri thức <ArrowRight size={14} aria-hidden="true" /></button>}>
        {!storedSources ? <span>Kho tri thức đang trống. Thêm vài tài liệu về thương hiệu và đối thủ để AI có thông tin nền.</span>
          : availableSources ? <>
            <span>Dùng {sourceIds.length}/{availableSources.length} nguồn cho cả hai kho{selectedSamples ? ` · ${selectedSamples} nguồn minh họa` : ""}</span>
            <details className="visibility-detail">
              <summary>Chọn nguồn</summary>
              <ul className="visibility-corpus">
                {availableSources.map(source => {
                  const id = source.snapshot_id;
                  if (!id) return null;
                  return <li key={source.id}>
                    <label><input type="checkbox" checked={sourceIds.includes(id)} onChange={event => {
                      const checked = event.target.checked;
                      setSourceIds(current => checked ? [...current, id] : current.filter(item => item !== id));
                    }} /> {source.title}</label>
                    <small>Nguồn v{source.version} · {source.origin === "self-authored-fixture" ? "Minh họa" : source.url ?? "Kho tài liệu"}</small>
                  </li>;
                })}
              </ul>
            </details>
          </> : <span>Dùng toàn bộ {options.source_count} nguồn đã lưu.</span>}
      </Step>
      <Step index={3} done={!!article} title="Bài viết cần đo"
        action={!options.articles.length && onArticles && <button type="button" className="button button-secondary button-small" onClick={onArticles}>
          Mở Bài viết <ArrowRight size={14} aria-hidden="true" /></button>}>
        {options.articles.length ? <>
          <label className="visibility-inline-field"><span className="sr-only">Bài viết đưa vào kho Sau</span>
            <select value={article} onChange={event => setArticle(event.target.value)}>
              <option value="">Chọn bài có nội dung</option>
              {options.articles.map(item => <option value={item.revision_id} key={item.id}>{item.title}</option>)}
            </select></label>
          <small>Bài này chỉ được thêm vào kho Sau.</small>
        </> : <span>Chưa có bài viết có nội dung. Viết hoặc nhập một bài trước khi đo.</span>}
      </Step>
      <Step index={4} done={promptCount > 0} title="Phạm vi">
        {promptCount ? <>
          <div className="visibility-scope" role="radiogroup" aria-label="Phạm vi câu hỏi">
            <label><input type="radio" name="visibility-scope" checked={sample} onChange={() => setSample(true)} />
              <span><strong>Chạy thử</strong><small>{Math.min(2, promptCount)} câu đầu, xem nhanh kết quả</small></span></label>
            <label><input type="radio" name="visibility-scope" checked={!sample} onChange={() => setSample(false)} />
              <span><strong>Toàn bộ</strong><small>{promptCount} câu đã lọc trùng</small></span></label>
          </div>
          <small>{total} lượt hỏi AI: mỗi câu {repeats} lượt ở kho Trước và {repeats} lượt ở kho Sau.</small>
        </> : <span>Chọn sau khi có bộ câu hỏi.</span>}
      </Step>
    </ol>
    <footer className="visibility-actions">
      {blocker && <span className="visibility-blocker" role="status">{blocker}</span>}
      <button type="button" className="button button-primary" disabled={!!blocker || busy || (!!jobId && !job)} onClick={() => void start()}>
        <Play size={15} aria-hidden="true" /> Bắt đầu đo
      </button>
    </footer>
  </section>;

  return <section className="visibility-panel" aria-label="Đo độ hiện diện AI">
    {error && <p className="visibility-notice" role="alert">{error}</p>}
    {!options && !error && <p role="status" className="visibility-muted">Đang tải cấu hình…</p>}
    {!!history.length && !showSetup && <div className="visibility-toolbar">
      <RunPicker runs={history} value={jobId} onChange={id => { setJob(undefined); setJobId(id); }} />
      <button type="button" className="button button-primary" disabled={!options} onClick={() => setSetupOpen(true)}>
        <Plus size={15} aria-hidden="true" /> Lần đo mới
      </button>
    </div>}
    {showSetup && setup}
    {!showSetup && jobId && !job && <p role="status" className="visibility-muted">Đang tải lần đo…</p>}
    {!showSetup && job && <section className="visibility-card" aria-label="Kết quả lần đo">
      <Results key={jobId} job={job} />
      {stopped && <div className="visibility-resume">
        {job.stop_reason === "budget" && <div className="visibility-fields">
          <label>Lời gọi tối đa mới<input type="number" min={job.limits.max_calls} value={resumeCalls} onChange={event => setResumeCalls(Number(event.target.value))} /></label>
          <label>Token tối đa mới<input type="number" min={job.limits.max_tokens} value={resumeTokens} onChange={event => setResumeTokens(Number(event.target.value))} /></label>
        </div>}
        <div className="visibility-actions">
          <small>{job.stop_reason === "budget" ? "Tăng ít nhất một giới hạn để chạy tiếp." : "Sau khi cấu hình model ban đầu, bạn có thể tiếp tục tại đây."}</small>
          <button type="button" className="button button-secondary" disabled={busy || (job.stop_reason === "budget" &&
            (resumeCalls < job.limits.max_calls || resumeTokens < job.limits.max_tokens ||
            (resumeCalls === job.limits.max_calls && resumeTokens === job.limits.max_tokens)))}
            onClick={() => void start(true)}>Tiếp tục lần đo</button>
        </div>
      </div>}
    </section>}
  </section>;
}
