import { Fragment, useEffect, useRef, useState, type CSSProperties, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { ArrowLeftRight, ArrowRight, Check, ChevronDown, Copy, Download, ExternalLink, Eye, EyeOff, Minus, Play, Plus, RefreshCw } from "lucide-react";
import { api, post } from "../../api";
import VisibilityReport from "./VisibilityReport";
import { download, formatDate, labels, number, type Metric } from "./format";
import "./visibility.css";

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
type Phase = keyof typeof phaseLabels;
type CorpusKind = "newsroom" | "mini_web" | "mini_web_geo";
type Stat = { mean: number | null; std: number | null; n: number; missing: number };
type JobRow = { id: string; status: string; article_title: string; brand_name: string; created_at: string; topics?: string[];
  question_count?: number; corpus_kind?: CorpusKind; published_url?: string | null; hidden?: boolean };
type ArticleStats = {
  word_count: number; total_claims: number; supported_claims: number; accepted_claims: number;
  contradicted_claims: number; evidence_rate: number | null; acceptable_rate: number | null;
  published_url?: string | null;
};
type ArticleOption = {
  id: string; title: string; status: string; revision_id: string;
  published?: boolean; published_url?: string | null; published_at?: string | null;
  word_count?: number; evidence_rate?: number | null; supported_claims?: number; total_claims?: number;
};
type Source = { title: string; url: string | null; quote: string; chunk_id: string; brand_domain?: boolean;
  /** Passage id in the prompt (s1, s2, …) and, for a citation, the answer paragraph that used it. */
  id?: string; paragraph?: number };
type CorpusSource = {
  id: string; title: string; url: string | null; origin: string;
  snapshot_id: string | null; version: number | null;
  /** Address made up for a mini-web run; there is no page to open. */
  simulated_url?: boolean;
};
type TaskKey = { prompt_id: string; repeat: number; phase: Phase };
type PromptInput = {
  run_id: string; name: string; brand: { version: number }; prompt_set: { id?: string; version: number };
  topics: string[]; label?: string | null; prompts: { id: string; text: string }[];
};
type Options = {
  prompt_input: PromptInput | null;
  /** Every passed set of the profile, newest first. */
  prompt_inputs: PromptInput[];
  model: { name: string } | null;
  sources: CorpusSource[]; repeats: number;
  /** Frozen acceptance corpus; null when the package is missing. */
  mini_web: { source_count: number; web_count: number } | null;
  /** 50-page Hien Tra controlled experiment corpus; shown only on hientrablog.wordpress.com newsrooms. */
  mini_web_geo?: { source_count: number; site_count: number } | null;
  is_hientra?: boolean;
  articles: ArticleOption[];
};
type GroupCount = { named: number; answered: number };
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
    /** sentiment is null when no model labelled the mention; it is then left out of the mean. */
    mentions: { quote: string; start: number; end: number; sentiment: string | null; entity: string }[];
    metrics?: Record<Metric, number | null>;
    /** Present when a separate agent read the answer; code keeps its own count when they disagree. */
    agent?: { status: "verified" | "needs_review" | "unavailable"; repairs: number; rounds: { issues: { message: string }[] }[];
      /** Words the code matched without being sure, which the agent read as not a name. */
      set_aside?: { quote: string; entity: string }[] };
  } | null })[];
  missing: TaskKey[];
  corpus_manifest?: Record<Phase, CorpusSource[]>;
  corpus_kind?: CorpusKind;
  article_stats?: ArticleStats | null;
  brand_mention_rate?: Record<Phase, number | null>;
  duration_seconds?: number;
  article_title: string; brand_name: string; source_count: number; sample_source_count: number; topics?: string[];
  repeat_metrics: Record<Phase, Record<Metric, Stat>>;
  /** Why a figure is missing or thin, per store; the server writes it. */
  metric_explanations: Record<Phase, Partial<Record<Metric, string>>>;
  matched_share_of_voice: Record<Phase, number | null>;
  /** Server count of After answers that cite or retrieve the measured revision, matched by snapshot id. */
  article_use: { answered: number; cited: number; retrieved: number; repeat_rate: Stat };
  questions: Record<string, string>;
  question_groups?: { group: string; label: string; prompt_ids: string[]; before: GroupCount; after: GroupCount }[];
  analysis_agent?: { analysed: number; verified: number; first_try: number; needs_review: number; unavailable: number } | null;
  pricing?: { input: number; output: number; source: string | null; cost: number | null; covered: number; total: number } | null;
  stop_reason: string | null;
  resumed_at?: string | null;
  /** Code reads the five metrics together; absent on runs read by an older server. */
  signals?: Signals;
  /** Finished tasks worth another try; null when there are none or the model setup has changed. */
  retry?: { answers: number; analyses: number } | null;
  calls: number;
  charged_tokens: number;
  limits: { max_calls: number; max_tokens: number };
  attempt_log: (TaskKey & { attempt_id: string; status: string; error: string | null; charged_tokens: number;
    stage?: "answer" | "analysis"; round?: number; started_at?: string | null; finished_at?: string | null })[]; // ui-lint-ignore: TypeScript intersection, not display text.
};

const formatMetric = (value: number | null, suffix = "") => value === null ? "Chưa có" : number.format(value) + suffix;
const keyFor = (item: TaskKey) => [item.prompt_id, item.phase, item.repeat].join("/");
const active = (status?: string) => status === "pending" || status === "running";
const sentimentLabels: Record<string, string> = { positive: "Tích cực", neutral: "Trung tính", negative: "Tiêu cực" };
const attemptLabels: Record<string, string> = { succeeded: "Thành công", failed: "Lỗi", running: "Đang chạy", pending: "Đang chờ" };

/** Both stores side by side. A finished run shows the mean of its repeats, as the report does. Until then only
 * questions answered in both stores count, so Before, After and the difference always come from the same pairs. */
function comparison(job: Job) {
  const total = job.config.prompt_ids.length * job.config.repeats;
  const answered = new Map(job.details.flatMap(item => item.analysis?.metrics ? [[keyFor(item), item.analysis.metrics] as const] : []));
  const pairs = job.details.filter(item => item.phase === "before").flatMap(item => {
    const before = answered.get(keyFor(item)), after = answered.get(keyFor({ ...item, phase: "after" }));
    return before && after ? [{ before, after }] : [];
  });
  const provisional = job.result.progress.succeeded < job.result.progress.total;
  const value = (phase: Phase, metric: Metric) => {
    if (!provisional) return job.repeat_metrics[phase][metric].mean;
    if (metric === "share_of_voice") return pairs.length ? job.matched_share_of_voice[phase] : null;
    const seen = pairs.map(pair => pair[phase][metric]).filter((item): item is number => item !== null);
    return seen.length ? seen.reduce((sum, item) => sum + item, 0) / seen.length : null;
  };
  /** Whole counts behind the averages, from the same pairs. */
  const sum = (phase: Phase, metric: Metric) => pairs.reduce((all, pair) => all + (pair[phase][metric] ?? 0), 0);
  return { provisional, done: pairs.length, total, value, sum };
}
type Comparison = ReturnType<typeof comparison>;
const round = (value: number) => Math.round(value * 100) / 100;

/** The article under test has no website URL yet; it is recognised by its title in the run's source list. */
function articleTitleOf(job: Job) {
  return job.corpus_manifest?.after.find(source => source.origin === "article_revision")?.title ?? job.article_title;
}

/** Self-written pages use reserved .example hosts, so a link to them would open nothing. */
function openableUrl(url: string | null) {
  try {
    return url && !new URL(url).hostname.endsWith(".example") ? url : null;
  } catch {
    return null;
  }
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
          {group.title === article && <span className="vr-chip" data-tone="accent">Bài viết đang đo</span>}
          <span className="vr-source-count">{group.items.length} đoạn</span>
          <ChevronDown size={14} aria-hidden="true" />
        </summary>
        <ol className="vr-passages">
          {group.items.map((source, index) => <li key={source.chunk_id + index}>{cleanQuote(source.quote)}</li>)}
        </ol>
        {group.title !== article && openableUrl(group.url) && <a className="vr-link" href={openableUrl(group.url)!} target="_blank" rel="noreferrer">Mở trang nguồn</a>}
      </details>
    </li>)}
  </ul>;
}

/** Which answer paragraph used which passage read: one row per passage, one column per paragraph.
 * A passage used by several paragraphs is counted once per paragraph, which is why the cited count
 * can exceed the read count. Older saved answers without paragraph numbers show no map. */
function CitationMap({ citations, retrieved, text, article }: { citations: Source[]; retrieved: Source[]; text: string; article: string }) {
  if (!citations.length || citations.some(item => item.paragraph == null)) return null;
  const paragraphs = text.split("\n\n");
  const count = Math.max(paragraphs.length, ...citations.map(item => (item.paragraph ?? 0) + 1));
  const columns = Array.from({ length: count }, (_, index) => index);
  const keyOf = (item: Source) => item.id ?? item.chunk_id;
  const used = (row: Source, column: number) => citations.some(item => keyOf(item) === keyOf(row) && item.paragraph === column);
  const distinct = retrieved.filter(row => columns.some(column => used(row, column))).length;
  return <figure className="vr-cite-map">
    <table>
      <caption className="sr-only">Đoạn văn nào của câu trả lời dùng đoạn nguồn nào</caption>
      <thead><tr>
        <th scope="col">Đoạn nguồn được đọc</th>
        {columns.map(column => <th scope="col" key={column} title={paragraphs[column]?.slice(0, 160)}>Đoạn văn {column + 1}</th>)}
        <th scope="col" className="vr-cite-total">Lượt</th>
      </tr></thead>
      <tbody>{retrieved.map((row, index) => {
        const hits = columns.filter(column => used(row, column)).length;
        return <tr key={keyOf(row) + index} data-used={hits ? "yes" : "no"}>
          <th scope="row" title={cleanQuote(row.quote).slice(0, 200)}><span className="vr-cite-source">
            <span className="vr-cite-id">{row.id ?? `s${index + 1}`}</span>
            <span className="vr-cite-title">{row.title}</span>
            {row.title === article && <span className="vr-chip" data-tone="accent">Bài viết đang đo</span>}
          </span></th>
          {columns.map(column => <td key={column}>{used(row, column)
            ? <span className="vr-cite-dot" role="img" aria-label="Có trích" />
            : <span className="vr-cite-none" aria-label="Không trích"><Minus size={12} aria-hidden="true" /></span>}</td>)}
          <td className="vr-cite-total">{hits || "Không dùng"}</td>
        </tr>; })}</tbody>
    </table>
    <figcaption>{citations.length} lượt trích, dùng {distinct}/{retrieved.length} đoạn đã đọc. Mỗi chấm là một lượt: đoạn nguồn được nhiều đoạn văn dùng thì đếm mỗi lần.</figcaption>
  </figure>;
}

/** One plain sentence for a first reader: did the article change how often AI names the brand? */
function summary(compare: Comparison) {
  const before = compare.value("before", "brand_mentions"), after = compare.value("after", "brand_mentions");
  if (before === null || after === null) return null;
  const [from, to] = [round(before), round(after)];
  const trend = to > from ? "tăng" : to < from ? "giảm" : "không đổi";
  return <>{compare.provisional ? <>Tạm tính trên <strong>{compare.done}/{compare.total}</strong> cặp: lượt</> : "Sau khi thêm bài viết, lượt"} nhắc thương hiệu trung bình mỗi câu trả lời <strong>{trend}</strong>
    {trend === "không đổi" ? <> ở mức <strong>{number.format(to)}</strong>.</>
      : <> từ <strong>{number.format(from)}</strong> {trend === "tăng" ? "lên" : "xuống"} <strong>{number.format(to)}</strong>.</>}</>;
}

/** Subtracts the rounded figures on screen, so a reader who checks the sum gets the same answer. */
function Delta({ before, after, suffix, move }: { before: number | null; after: number | null; suffix: string; move?: Move }) {
  if (before === null || after === null) return <span className="vr-delta">Chưa so được</span>;
  const value = round(round(after) - round(before));
  if (value === 0) return <span className="vr-delta">Không đổi</span>;
  // A change no larger than the spread between repeats is shown without the colour of a rise or a fall.
  const flat = move === "within_spread" || move === "few";
  const tip = (suffix ? `Sau trừ Trước: ${value > 0 ? "+" : ""}${formatMetric(value)} điểm phần trăm.` : "Sau trừ Trước.")
    + (move === "few" ? " Chưa đủ lượt đo để đọc chiều." : flat ? " Chênh lệch không lớn hơn độ dao động giữa các lượt." : "");
  return <span className="visibility-delta vr-delta" data-direction={flat ? "flat" : value > 0 ? "up" : "down"} data-tip={tip}>
    {value > 0 ? "+" : ""}{formatMetric(value, suffix ? " điểm %" : "")}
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

/** What the figure is measured against, for metrics that are not a plain count. */
const scales: Partial<Record<Metric, string>> = {
  share_of_voice: "So với đối thủ",
  sentiment: "Thang -1 đến 1",
  prominence: "Thang 0 đến 1",
};

function MetricRow({ job, metric, compare }: { job: Job; metric: Metric; compare: Comparison }) {
  const before = compare.value("before", metric), after = compare.value("after", metric);
  const empty = before === null && after === null;
  const suffix = metric === "share_of_voice" ? "%" : "";
  const peak = Math.max(before ?? 0, after ?? 0);
  const counted = metric === "brand_mentions" || metric === "citation";
  const tip = (phase: Phase) => compare.provisional ? `Tạm tính trên ${compare.done}/${compare.total} cặp câu trả lời.`
    : job.metric_explanations[phase][metric] ?? `Trung bình của ${job.repeat_metrics[phase][metric].n} lượt.`;
  return <li className="vr-metric" data-empty={empty ? "yes" : undefined}>
    <span className="vr-metric-name" data-tip={hints[metric]}>{metric === "citation" ? "Trích dẫn website" : labels[metric]}
      {!empty && (!counted || compare.done > 0) && <small>{counted
        ? <>Tổng {number.format(compare.sum("before", metric))} <span aria-hidden="true">→</span><span className="sr-only">lên</span> {number.format(compare.sum("after", metric))} lần</>
        : scales[metric]}</small>}</span>
    {empty ? <span className="vr-metric-na">{compare.provisional && !compare.done ? "Đang chờ cặp câu trả lời đầu tiên"
      : metric === "sentiment" || metric === "share_of_voice" ? "Chưa tính, chưa có lượt nhắc" : "Chưa tính, chưa đủ dữ liệu"}</span> : <>
      <span className="vr-bars" aria-hidden="true">
        {([["before", before], ["after", after]] as const).map(([phase, value]) =>
          <span key={phase} className="vr-bar" data-phase={phase}><i style={{ inlineSize: `${Math.max(0, Math.min(1, share(metric, value, peak))) * 100}%` }} /></span>)}
      </span>
      <span className="vr-metric-values">
        <span data-tip={tip("before")}><span className="sr-only">Trước: </span>{formatMetric(before, suffix)}</span>
        <ArrowRight size={12} aria-hidden="true" />
        <strong data-tip={tip("after")}><span className="sr-only">Sau: </span>{formatMetric(after, suffix)}</strong>
      </span>
      <Delta before={before} after={after} suffix={suffix} move={compare.provisional ? undefined : job.signals?.moves[metric]} />
    </>}
  </li>;
}

type Move = "up" | "down" | "within_spread" | "same" | "unknown" | "few";
type Signals = {
  moves: Record<Metric, Move>;
  found: { id: string; label: string; tension: boolean }[];
  tone: Record<Phase, { positive: number; neutral: number; negative: number; unrated: number; answers: number; rated_answers: number; negative_rate: number | null }>;
  /** How many repeats gave each metric a value. */
  observed: Record<Metric, Record<Phase, number>>;
  questions: { up: number; down: number; same: number; unpaired: number; steady: number };
  rule: string;
};

/** Pairs of metrics that move apart come first: they change what the headline means. */
function SignalNotes({ signals }: { signals: Signals }) {
  const tensions = signals.found.filter(item => item.tension);
  const other = signals.found.filter(item => !item.tension);
  const { questions, tone } = signals;
  const rate = (phase: Phase) => tone[phase].negative_rate === null ? "chưa có lượt nào được đánh giá" : `${formatMetric(tone[phase].negative_rate)}%`;
  const unrated = ([["before", "Trước"], ["after", "Sau"]] as const).filter(([phase]) => tone[phase].unrated > 0);
  return <div className="vr-signals">
    {tensions.length > 0 && <ul className="vr-signal-list" aria-label="Chỉ số đi ngược chiều">
      {tensions.map(item => <li key={item.id} data-tone="warning">{item.label}</li>)}</ul>}
    {other.map(item => <p key={item.id} className="vr-use-note">{item.label}.</p>)}
    <p className="vr-use-note" data-tip={signals.rule}>Theo câu hỏi: {questions.up} câu tăng lượt nhắc, {questions.down} câu giảm, {questions.same} câu không đổi
      {questions.steady > 0 && <>; {questions.steady} câu cùng chiều ở mọi lượt</>}.</p>
    {tone.before.negative + tone.after.negative > 0 && <p className="vr-use-note" data-tip="Tỷ lệ tính trên số lượt nhắc đã được đánh giá sắc thái. Được nhắc nhiều hơn thì số lượt tiêu cực cũng dễ tăng, nên cần xem cả tỷ lệ.">
      Lượt nhắc tiêu cực: {tone.before.negative} ở kho Trước ({rate("before")}), {tone.after.negative} ở kho Sau ({rate("after")}).</p>}
    {unrated.length > 0 && <p className="vr-use-note">
      Chưa được đánh giá sắc thái: {unrated.map(([phase, label]) => `${tone[phase].unrated} lượt nhắc ở kho ${label}`).join(", ")}.</p>}
  </div>;
}

/** Middle and slowest call, from the saved call log. */
function callTimes(log: Job["attempt_log"]) {
  const seconds = log.flatMap(item => item.status === "succeeded" && item.started_at && item.finished_at
    ? [(Date.parse(item.finished_at) - Date.parse(item.started_at)) / 1000] : []).sort((a, b) => a - b);
  if (!seconds.length) return null;
  const middle = seconds.length >> 1;
  return { median: seconds.length % 2 ? seconds[middle] : (seconds[middle - 1] + seconds[middle]) / 2, slowest: seconds[seconds.length - 1] };
}

const corpusGroups: { label: string; match: (source: CorpusSource) => boolean }[] = [
  { label: "Bài viết đang đo, chỉ ở kho Sau", match: source => source.origin === "article_revision" },
  { label: "Trang đối chứng Hiên Trà (mô phỏng)", match: source => source.origin === "synthetic" },
  { label: "Trang tự soạn", match: source => source.origin === "self-authored-fixture" },
  { label: "Trang web thật", match: source => source.origin === "mini_web" },
  { label: "Tài liệu của tòa soạn", match: source => !["article_revision", "self-authored-fixture", "mini_web", "synthetic"].includes(source.origin) },
];
const corpusShortLabel = (kind?: CorpusKind) => kind === "mini_web_geo" ? "Mini-web Hiên Trà"
  : kind === "mini_web" ? "Mini-web nghiệm thu" : "Nguồn tòa soạn";
const articleStatusLabels: Record<string, string> = {
  published: "Đã đăng", approved: "Đã duyệt", review: "Chờ duyệt", draft: "Bản thảo", failed: "Cần xử lý",
};

const money = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 4 });
const stageLabel = (item: Job["attempt_log"][number]) => item.stage !== "analysis" ? "Trả lời"
  : (item.round ?? 1) > 1 ? `Sửa phân tích lần ${item.round! - 1}` : "Phân tích";

/** The questions of one group with how often each answer named the brand. Opens on hover, focus or click. */
function GroupQuestions({ job, row, onOpenAnswer }: {
  job: Job; row: NonNullable<Job["question_groups"]>[number]; onOpenAnswer: (promptId: string, repeat: number) => void;
}) {
  const [open, setOpen] = useState<"below" | "above" | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const show = (wait = 0) => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      const place = box.current?.getBoundingClientRect();
      if (!place) return;
      // Grow towards the side of the window that has more room.
      setOpen(current => current ?? (window.innerHeight - place.bottom >= Math.min(420, place.top) ? "below" : "above"));
    }, wait);
  };
  const hide = () => { window.clearTimeout(timer.current); setOpen(null); };
  useEffect(() => () => window.clearTimeout(timer.current), []);
  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(null); };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [open]);
  const count = (id: string, phase: Phase) => {
    const answers = job.details.filter(item => item.prompt_id === id && item.phase === phase && item.analysis);
    return { named: answers.filter(item => item.analysis!.mentions.some(mention => mention.entity === "brand")).length, answered: answers.length };
  };
  return <div className="vr-group-name" ref={box} onMouseEnter={() => show(150)} onMouseLeave={hide}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) hide(); }}>
    <button type="button" className="vr-group-open" aria-expanded={!!open} onFocus={() => show()} onClick={() => show()}>
      <strong>{row.label}</strong> <small>{row.prompt_ids.length} câu hỏi</small></button>
    <p>Ví dụ: {job.questions[row.prompt_ids[0]]}</p>
    {open && <div className="vr-group-card" data-side={open}><div>
      <p className="vr-group-card-head"><span>Câu hỏi trong nhóm</span><span>Trước</span><span>Sau</span></p>
      <ul aria-label={`Câu hỏi nhóm ${row.label}`}>{row.prompt_ids.map(id => {
        const [before, after] = [count(id, "before"), count(id, "after")];
        return <li key={id}><button type="button" onClick={() => onOpenAnswer(id, 1)}>
          <span>{job.questions[id]}</span>
          {([["Trước", before], ["Sau", after]] as const).map(([name, value]) => <span key={name} className="vr-group-card-count" data-named={value.named > 0 ? "yes" : undefined}>
            <span className="sr-only">{name}: </span>{value.answered ? `${value.named}/${value.answered}` : "Chưa có"}</span>)}
        </button></li>;
      })}</ul>
      <p className="vr-group-card-foot">Số câu trả lời có nhắc tên. Bấm một câu để xem câu trả lời.</p>
    </div></div>}
  </div>;
}

/** Where the change comes from: the groups that moved most come first, each with a real question as its example. */
function Groups({ job, onOpenAnswer }: { job: Job; onOpenAnswer: (promptId: string, repeat: number) => void }) {
  if (!job.question_groups?.length) return null;
  const rate = (count: GroupCount) => count.answered ? count.named / count.answered : 0;
  const gain = (row: { before: GroupCount; after: GroupCount }) => rate(row.after) - rate(row.before);
  const rows = [...job.question_groups].sort((a, b) => gain(b) - gain(a));
  return <section className="vr-groups" aria-label="Theo nhóm câu hỏi">
    <header>
      <h3>AI nhắc {job.brand_name} ở loại câu hỏi nào?</h3>
      <p className="vr-muted">Đếm câu trả lời có nhắc tên, mỗi câu hỏi {job.config.repeats} lượt.</p>
      <p className="vr-legend" aria-hidden="true"><span data-phase="before">Trước</span><span data-phase="after">Sau</span></p>
    </header>
    <ul>{rows.map(row => {
      const added = row.after.named - row.before.named;
      return <li key={row.group}>
        <GroupQuestions job={job} row={row} onOpenAnswer={onOpenAnswer} />
        <span className="vr-bars" aria-hidden="true">
          {(["before", "after"] as const).map(phase => <span key={phase} className="vr-bar" data-phase={phase}>
            <i style={{ inlineSize: `${100 * rate(row[phase])}%` }} /></span>)}
        </span>
        <span className="vr-metric-values">
          <span><span className="sr-only">Trước: </span>{row.before.named}/{row.before.answered}</span>
          <ArrowRight size={12} aria-hidden="true" />
          <strong><span className="sr-only">Sau: </span>{row.after.named}/{row.after.answered}</strong>
        </span>
        {row.before.answered !== row.after.answered ? <span className="vr-delta">Chưa so được</span>
          : added === 0 ? <span className="vr-delta">Không đổi</span>
          : <span className="vr-delta" data-direction={added > 0 ? "up" : "down"} data-tip="Sau trừ Trước.">{added > 0 ? "+" : ""}{added}</span>}
      </li>;
    })}</ul>
  </section>;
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
  const spreads = (Object.keys(labels) as Metric[]).flatMap(metric => {
    const [before, after] = (["before", "after"] as const).map(phase => job.repeat_metrics[phase][metric].std);
    return before === null || after === null ? [] : [[labels[metric], formatMetric(before), formatMetric(after)]];
  });
  return <details className="vr-glossary" ref={box}>
    <summary>Cách đọc</summary>
    <dl>
      {(Object.keys(labels) as Metric[]).map(metric => <div key={metric}><dt>{labels[metric]}</dt><dd>{hints[metric]}</dd></div>)}
      <div><dt>Vì sao có số thập phân</dt><dd>Số lớn là trung bình trên mỗi câu trả lời. Ví dụ 3 lần nhắc trong 4 câu thì ghi 0,75. Dòng "Tổng" là số lần đếm được.</dd></div>
      {spreads.length > 0 && <div><dt>Độ lệch chuẩn</dt><dd>Càng nhỏ thì {job.config.repeats} lượt đo càng giống nhau.
        <table><thead><tr><th scope="col">Chỉ số</th><th scope="col">Trước</th><th scope="col">Sau</th></tr></thead>
          <tbody>{spreads.map(([name, before, after]) => <tr key={name}><th scope="row">{name}</th><td>{before}</td><td>{after}</td></tr>)}</tbody></table></dd></div>}
      <div><dt>Câu trả lời trích bài này</dt><dd>Đếm câu trả lời ở kho Sau có trích đúng bài đang đo.
        {job.article_use.repeat_rate.mean !== null && <> Tính theo lượt, bài được trích ở trung bình {formatMetric(job.article_use.repeat_rate.mean, "%")} số câu.</>}
        {" "}Khác chỉ số "Trích dẫn website thương hiệu", vốn đếm mọi nguồn thuộc tên miền thương hiệu.</dd></div>
      <div><dt>Hai thanh</dt><dd>Thanh xám là kho Trước, thanh đất nung là kho Sau; mỗi số là trung bình {job.config.repeats} lượt hỏi. Khi chưa đo xong, số tạm tính chỉ dùng những câu đã có đủ trả lời ở cả hai kho.</dd></div>
      <div><dt>Lưu ý</dt><dd>{job.corpus_kind === "mini_web" || job.corpus_kind === "mini_web_geo" ? "Bài chưa đăng được gán địa chỉ mô phỏng trên website thương hiệu để đo trích dẫn website." : "Bài chưa xuất bản chưa có URL, nên chưa tính là trích dẫn website."}</dd></div>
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
        {analysis.mentions.map((item, index) => <li key={index}>{item.quote}: {item.sentiment ? sentimentLabels[item.sentiment] : "Chưa đánh giá sắc thái"}</li>)}
      </ul>}
      {!!analysis?.agent?.set_aside?.length && <p className="vr-set-aside">
        Không tính là lượt nhắc sau khi agent đọc câu: {analysis.agent.set_aside.map(item => `"${item.quote}"`).join(", ")}</p>}
      {analysis?.agent && analysis.agent.status !== "verified" && <details className="vr-review">
        <summary>{analysis.agent.status === "unavailable" ? "Agent phân tích không trả lời, dùng số của bộ đếm" : "Agent phân tích và bộ đếm chưa khớp, cần xem lại"}</summary>
        <ul>{analysis.agent.rounds[analysis.agent.rounds.length - 1]?.issues.map((item, index) => <li key={index}>{item.message}</li>)}</ul>
      </details>}
      {analysis && <footer>
        <span className="vr-footer-label">Nguồn</span>
        <button type="button" aria-expanded={view === "cited"} onClick={() => toggle("cited")}>
          <strong>{analysis.citations.length}</strong> được trích</button>
        <button type="button" aria-expanded={view === "read"} onClick={() => toggle("read")}>
          <strong>{analysis.retrieved.length}</strong> được đọc</button>
      </footer>}
      {analysis && view && <div className="vr-source-panel">
        <p>{view === "cited" ? "Đoạn AI dùng làm căn cứ cho câu trả lời." : "Đoạn AI được đọc trước khi trả lời, không nhất thiết dùng hết."}</p>
        {view === "cited" && <CitationMap citations={analysis.citations} retrieved={analysis.retrieved}
          text={task.response.text} article={article} />}
        <SourceList sources={view === "cited" ? analysis.citations : analysis.retrieved} article={article} />
      </div>}
    </> : <p className="vr-empty">{task?.errors[0] ? `${task.errors[0].message} (${task.errors[0].code})` : "Chưa có câu trả lời cho lượt này."}</p>}
  </section>;
}

type Tab = "groups" | "report" | "answers" | "technical";

function Results({ job }: { job: Job }) {
  const progress = job.result.progress;
  const [queryId, setQueryId] = useState(job.config.prompt_ids[0]);
  const [repeat, setRepeat] = useState(1);
  const inspect = useRef<HTMLElement>(null);
  const tabList = useRef<HTMLDivElement>(null);
  const [jump, setJump] = useState(0);
  const openAnswer = (promptId: string, turn: number) => {
    setQueryId(promptId);
    setRepeat(turn);
    setPicked("answers");
    setJump(value => value + 1);
  };
  useEffect(() => {
    // After the answers tab is on screen: a hidden section can take neither focus nor scroll.
    if (!jump) return;
    inspect.current?.focus({ preventScroll: true });
    tabList.current?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [jump]);
  const running = active(job.result.status);
  const compare = comparison(job);
  const headline = summary(compare);
  const times = callTimes(job.attempt_log);
  const use = job.article_use;
  const article = articleTitleOf(job);
  const retrieval = job.config.retrieval;
  const manifest = job.corpus_manifest?.after ?? [];
  const tabs = ([
    ["groups", "Loại câu hỏi", !!job.question_groups?.length],
    ["report", "Báo cáo", !running && job.details.length > 0],
    ["answers", "Câu trả lời", true],
    ["technical", "Chi tiết kỹ thuật", true],
  ] as [Tab, string, boolean][]).filter(([, , ready]) => ready);
  const [picked, setPicked] = useState<Tab>("groups");
  const tab = tabs.some(([id]) => id === picked) ? picked : tabs[0][0];
  // Every panel stays mounted, so a report in progress or a chosen question survives switching tabs.
  const panel = (id: Tab) => ({ role: "tabpanel", id: `vr-panel-${id}`, "aria-labelledby": `vr-tab-${id}`, className: "vr-panel", hidden: tab !== id });
  const moveTab = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = tabs[(tabs.findIndex(([id]) => id === tab) + step + tabs.length) % tabs.length][0];
    setPicked(next);
    document.getElementById(`vr-tab-${next}`)?.focus();
  };
  return <div className="vr">
    <header className="vr-head">
      <h2>{job.article_title}</h2>
      <p className="vr-meta">
        {job.result.status !== "completed" && <span className="visibility-status" data-status={job.result.status}>{statusLabels[job.result.status]}</span>}
        {job.topics?.length ? <span>Bộ câu hỏi: {job.topics.join(", ")}</span> : null}
        <span>{job.config.prompt_ids.length} câu, {job.config.repeats} lượt mỗi câu</span>
        {job.corpus_kind === "mini_web_geo" ? <span>Mini-web Hiên Trà: {job.source_count} trang mô phỏng</span>
          : job.corpus_kind === "mini_web" ? <span>Mini-web đóng băng: {job.source_count - job.sample_source_count} trang web thật, {job.sample_source_count} trang tự soạn</span>
          : job.sample_source_count > 0 && <span>Kho có {job.sample_source_count} nguồn minh họa</span>}
      </p>
    </header>
    {job.result.origin === "fixture" && <p className="visibility-notice">Dữ liệu mô phỏng dùng để thử luồng, không phải câu trả lời thật của AI.</p>}
    {job.stop_reason === "budget" && <p className="visibility-notice">Lần đo đã dừng vì chạm giới hạn. Tăng giới hạn ở cuối trang để chạy tiếp.</p>}
    {job.stop_reason === "model_changed" && <p className="visibility-notice">Cần cấu hình lại model và phiên bản phép đo ban đầu để tiếp tục.</p>}
    {job.stop_reason === "provider_refused" && <p className="visibility-notice">Lần đo đã dừng vì nhà cung cấp model từ chối yêu cầu. Kiểm tra khóa API và quyền dùng model, rồi tiếp tục ở cuối trang. Phần đã đo được giữ nguyên.</p>}
    {job.stop_reason === "task_errors" && <p className="visibility-notice">Một số lượt hỏi không có câu trả lời. Mở thẻ Câu trả lời, chọn câu và lượt tương ứng để xem lỗi.{job.retry && " Có thể chạy lại các lượt này ở cuối trang."}</p>}
    {(running || progress.failed > 0 || progress.pending > 0) && <div className="visibility-progress" role="status">
      <span>{running ? "Đang hỏi AI" : "Đã xử lý"} <strong>{progress.succeeded + progress.failed}/{progress.total} lượt</strong></span>
      <progress value={progress.succeeded + progress.failed} max={progress.total} aria-label="Tiến độ đo" />
      <span className="vr-muted">{progress.succeeded} thành công, {progress.failed} lỗi, {progress.pending} chưa xong</span>
    </div>}

    <div className="vr-overview">
      <section className="vr-verdict" aria-label="Kết luận">
        <span className="vr-label">Kết luận</span>
        <p className="visibility-summary">{headline ?? (running ? "Chưa có cặp câu trả lời nào để so sánh. Kết quả tạm tính sẽ hiện ở đây." : "Không có cặp câu trả lời nào đủ để kết luận.")}</p>
        {!running && job.signals && <SignalNotes signals={job.signals} />}
        <div className="vr-use">
          <span className="vr-use-count"><strong>{use.cited}</strong>/{use.answered}</span>
          <span className="vr-use-text">câu trả lời ở kho Sau trích bài này làm nguồn</span>
          {use.answered > 0 && <span className="vr-use-note">AI đọc thấy bài ở {use.retrieved}/{use.answered} câu trả lời.</span>}
        </div>
      </section>
      <section className="vr-metrics" aria-label="Chỉ số">
        <div className="vr-metrics-head">
          <span className="vr-label">{compare.done && !compare.provisional ? `Trung bình trên ${compare.done} câu trả lời mỗi kho` : "Chỉ số, trước và sau khi thêm bài"}
            {compare.provisional && compare.done > 0 && <span className="vr-chip" data-tone="accent">Tạm tính trên {compare.done}/{compare.total} cặp</span>}</span>
          <Glossary job={job} />
        </div>
        <ul className="vr-metric-list" role="region" aria-label="So sánh trước và sau" tabIndex={0}>
          {(Object.keys(labels) as Metric[]).map(metric => <MetricRow key={metric} job={job} metric={metric} compare={compare} />)}
        </ul>
      </section>
    </div>

    <div className="vr-tabs" role="tablist" aria-label="Chi tiết lần đo" ref={tabList} onKeyDown={moveTab}>
      {tabs.map(([id, name]) => <button type="button" role="tab" key={id} id={`vr-tab-${id}`} aria-selected={tab === id}
        aria-controls={`vr-panel-${id}`} tabIndex={tab === id ? 0 : -1} onClick={() => setPicked(id)}>{name}</button>)}
    </div>
    {tabs.some(([id]) => id === "groups") && <div {...panel("groups")}><Groups job={job} onOpenAnswer={openAnswer} /></div>}
    {tabs.some(([id]) => id === "report") && <div {...panel("report")}>
      {/* A run taken up again reads its reports anew: the old ones now say so. */}
      <VisibilityReport key={job.resumed_at} jobId={job.config.id} onOpenAnswer={openAnswer} /></div>}

    <div {...panel("answers")}><section className="vr-inspect" aria-label="Đối chiếu câu trả lời" ref={inspect} tabIndex={-1}>
      {/* Turn and question stay in reach while reading two long answers side by side. */}
      <div className="vr-inspect-bar">
        <label className="vr-question"><span>Câu hỏi</span>
          <select value={queryId} onChange={event => setQueryId(event.target.value)}>
            {job.config.prompt_ids.map(id => <option value={id} key={id}>{job.questions[id]}</option>)}
          </select></label>
        <div className="vr-segment" role="group" aria-label="Lượt hỏi">
          {Array.from({ length: job.config.repeats }, (_, i) => <button type="button" key={i}
            aria-pressed={repeat === i + 1} onClick={() => setRepeat(i + 1)}>Lượt {i + 1}</button>)}
        </div>
      </div>
      <div className="vr-compare">
        {(["before", "after"] as const).map(phase => <Answer key={phase} job={job} phase={phase} queryId={queryId} repeat={repeat} article={article} />)}
      </div>
    </section></div>

    <div {...panel("technical")}><div className="vr-technical">
      <dl className="vr-facts">
        <div><dt>Lượt gọi AI</dt><dd>{number.format(job.calls)}<span> trên {number.format(job.limits.max_calls)}</span></dd></div>
        <div><dt>Token đã dùng</dt><dd>{number.format(job.charged_tokens)}<span> trên {number.format(job.limits.max_tokens)}</span></dd></div>
        {job.analysis_agent && <div><dt>Agent phân tích</dt><dd>{job.analysis_agent.verified}/{job.analysis_agent.analysed}<span> khớp bộ đếm
          {job.analysis_agent.verified > job.analysis_agent.first_try && `, ${job.analysis_agent.verified - job.analysis_agent.first_try} nhờ tự sửa`}
          {job.analysis_agent.needs_review > 0 && `, ${job.analysis_agent.needs_review} cần xem lại`}
          {job.analysis_agent.unavailable > 0 && `, ${job.analysis_agent.unavailable} không trả lời`}</span></dd></div>}
        <div><dt>Chi phí ước tính</dt><dd>{job.pricing?.cost == null ? <span>Chưa nhập đơn giá model</span> : <>{money.format(job.pricing.cost)} USD
          <span>{job.pricing.covered < job.pricing.total ? `, tính trên ${job.pricing.covered}/${job.pricing.total} lượt biết đủ token` : ""}{job.pricing.source ? `. Đơn giá: ${job.pricing.source}` : ""}</span></>}</dd></div>
        {times && <div><dt>Thời gian mỗi lượt gọi</dt><dd>{number.format(round(times.median))} giây<span>, chậm nhất {number.format(round(times.slowest))} giây</span></dd></div>}
        {job.result.usage.cache_hits > 0 && <div><dt>Dùng lại kết quả cũ</dt><dd>{job.result.usage.cache_hits} lượt</dd></div>}
        {retrieval?.implementation && <div><dt>Cách chọn đoạn nguồn</dt>
          <dd>BM25 bản {retrieval.implementation.version}{retrieval.top_k ? <span>, {retrieval.top_k} đoạn mỗi câu</span> : null}</dd></div>}
        {job.analysis_revision && <div><dt>Bộ nhận diện thương hiệu</dt><dd>Bản {job.analysis_revision}</dd></div>}
      </dl>
      {manifest.length > 0 && <>
        <h4>Nguồn AI được đọc ({manifest.length})</h4>
        {corpusGroups.map(group => {
          const items = manifest.filter(group.match);
          return items.length > 0 && <details className="vr-corpus-group" key={group.label}>
            <summary>{group.label} <span>{items.length}</span></summary>
            <ul className="vr-corpus">
              {items.map(source => <li key={source.id}>
                {!source.simulated_url && openableUrl(source.url) ? <a href={openableUrl(source.url)!} target="_blank" rel="noreferrer">{source.title}</a> : source.title}
              </li>)}
            </ul>
          </details>;
        })}
      </>}
      {job.attempt_log.length > 0 && <details className="vr-log">
        <summary>Nhật ký từng lượt gọi ({job.attempt_log.length})</summary>
        <table>
          <thead><tr><th scope="col">Câu</th><th scope="col">Kho</th><th scope="col">Lượt</th><th scope="col">Việc</th><th scope="col">Kết quả</th><th scope="col">Token</th></tr></thead>
          <tbody>{job.attempt_log.map(item => <tr key={item.attempt_id}>
            <td>{item.prompt_id}</td><td>{phaseLabels[item.phase]}</td><td>{item.repeat}</td><td>{stageLabel(item)}</td>
            <td>{item.error ?? attemptLabels[item.status] ?? item.status}</td><td>{number.format(item.charged_tokens)}</td>
          </tr>)}</tbody>
        </table>
      </details>}
      <p className="vr-muted">File JSON chứa đủ câu trả lời, nguồn và mã kiểm tra để đối chiếu lại lần đo.</p>
    </div></div>
  </div>;
}

/** Facts that tell one saved run from another, read from the run itself. */
function runFacts(job: Job): [string, string][] {
  const { total, succeeded, failed } = job.result.progress;
  const compare = comparison(job);
  const before = compare.value("before", "brand_mentions"), after = compare.value("after", "brand_mentions");
  return [
    ["Cỡ lần đo", `${job.config.prompt_ids.length} câu hỏi, ${job.config.repeats} lượt mỗi câu`],
    ["Tiến độ", `Xong ${succeeded}/${total} lượt${failed ? `, ${failed} lỗi` : ""}${job.stop_reason === "budget" ? ", dừng vì chạm giới hạn" : ""}`],
    ["Nguồn nền", job.corpus_kind === "mini_web_geo" ? `Mini-web Hiên Trà, ${job.source_count} trang`
      : job.corpus_kind === "mini_web" ? `Mini-web nghiệm thu, ${job.source_count} trang`
      : `Nguồn tòa soạn, ${job.source_count} nguồn`],
    ["Lượt nhắc", before === null || after === null ? "Chưa đủ dữ liệu"
      : `${formatMetric(before)} lên ${formatMetric(after)}`.replace(" lên ", after < before ? " xuống " : after === before ? ", vẫn " : " lên ") + (compare.provisional ? " (tạm tính)" : "")],
  ];
}

/** Saved runs under their article, each by time, state and size, with the facts of the one pointed at beside it. */
function RunPicker({ runs, value, onChange, onHide }: {
  runs: JobRow[]; value: string; onChange: (id: string) => void; onHide: (id: string, hidden: boolean) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [showHidden, setShowHidden] = useState(false);
  const [busy, setBusy] = useState("");
  const hiddenHead = useRef<HTMLLIElement>(null);
  // The hidden runs open below the fold of the list, so bring them into view.
  useEffect(() => {
    // Scrolls the list only; scrollIntoView would move the whole page with it.
    const head = hiddenHead.current, box = head?.parentElement;
    if (showHidden && head && box) box.scrollTop += head.getBoundingClientRect().top - box.getBoundingClientRect().top;
  }, [showHidden]);
  const box = useRef<HTMLDivElement>(null);
  const current = runs.find(item => item.id === value);
  const [pointed, setPointed] = useState("");
  const [top, setTop] = useState(0);
  const [facts, setFacts] = useState<Record<string, [string, string][] | "error">>({});
  const shown = runs.find(item => item.id === pointed);
  const known = facts[pointed];
  const point = (id: string, row: HTMLElement) => {
    setPointed(id);
    setTop(row.getBoundingClientRect().top - (row.closest(".visibility-run-menu")?.getBoundingClientRect().top ?? 0));
  };
  useEffect(() => {
    if (!pointed || known) return;
    // A short wait, so sweeping the pointer across the list does not load every run.
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      api<Job>(`/visibility/jobs/${pointed}`, { signal: controller.signal })
        .then(job => setFacts(all => ({ ...all, [pointed]: runFacts(job) })))
        .catch(() => { if (!controller.signal.aborted) setFacts(all => ({ ...all, [pointed]: "error" })); });
    }, 150);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [pointed, known]);
  useEffect(() => {
    // Reopening reads again: a run may have moved on meanwhile.
    if (!open) { setPointed(""); setFacts({}); setShowHidden(false); return; }
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const visible = runs.filter(item => !item.hidden), hidden = runs.filter(item => item.hidden);
  const toggle = async (item: JobRow) => {
    setBusy(item.id);
    setPointed("");
    await onHide(item.id, !item.hidden);
    setBusy("");
  };
  const when = (item: JobRow) => <span className="visibility-run-title">{formatDate(item.created_at)}{item.id === runs[0].id && <small>Mới nhất</small>}</span>;
  const state = (item: JobRow) => <><span className="visibility-run-dot" data-status={item.status} aria-hidden="true" />{statusLabels[item.status] ?? item.status}</>;
  // Runs of one article differ by time and size, so the article is a heading and those two lead each line.
  const list = (items: JobRow[]) => [...new Set(items.map(item => item.article_title))].map(title => <Fragment key={title}>
    <li className="visibility-run-article">{title}</li>
    {items.filter(item => item.article_title === title).map(item => <li key={item.id} className="visibility-run-row"
      data-current={item.id === value ? "yes" : undefined} data-pointed={item.id === pointed ? "yes" : undefined}
      onMouseEnter={event => point(item.id, event.currentTarget)} onFocus={event => point(item.id, event.currentTarget)}>
      <button type="button" className="visibility-run-open" aria-current={item.id === value ? "true" : undefined}
        aria-describedby={shown?.id === item.id ? "visibility-run-detail" : undefined} onClick={() => { onChange(item.id); setOpen(false); }}>
        {when(item)}
        <span className="visibility-run-meta">
          {state(item)}
          {item.question_count ? <span>{item.question_count} câu hỏi</span> : null}
          {item.corpus_kind && <span>{corpusShortLabel(item.corpus_kind)}</span>}
        </span>
      </button>
      {!active(item.status) && <button type="button" className="visibility-run-hide" disabled={!!busy}
        aria-label={`${item.hidden ? "Hiện lại" : "Ẩn"} lần đo ${formatDate(item.created_at)}`} onClick={() => void toggle(item)}>
        {item.hidden ? <Eye size={14} aria-hidden="true" /> : <EyeOff size={14} aria-hidden="true" />}{item.hidden ? "Hiện lại" : "Ẩn"}</button>}
    </li>)}
  </Fragment>);
  return <div className="visibility-run-picker" ref={box}>
    <span className="visibility-run-label" id="visibility-run-label">Lần đo<span className="sr-only"> {visible.length} lần đã lưu</span></span>
    <button type="button" className="visibility-run-trigger" aria-expanded={open}
      aria-labelledby="visibility-run-label" aria-describedby="visibility-run-current" onClick={() => setOpen(state => !state)}>
      <span className="visibility-run-text" id="visibility-run-current">{current ? <>{when(current)}<span className="visibility-run-meta">{state(current)}</span></>
        : <span className="visibility-run-title">{value ? "Lần đo vừa tạo" : "Chọn lần đo đã lưu"}</span>}</span>
      <ChevronDown size={16} aria-hidden="true" />
    </button>
    {open && <div className="visibility-run-menu"><ul aria-label="Các lần đo đã lưu">
      {list(visible)}
      {showHidden && hidden.length > 0 && <><li className="visibility-run-hidden" ref={hiddenHead}>Đã ẩn</li>{list(hidden)}</>}
    </ul>
    {hidden.length > 0 && <button type="button" className="visibility-run-more" aria-expanded={showHidden} onClick={() => { setPointed(""); setShowHidden(value => !value); }}>
      {showHidden ? "Thu các lần đã ẩn" : `Hiện các lần đã ẩn (${hidden.length})`}</button>}
    {/* Beside the row under the pointer or the keyboard; below the list on narrow screens. */}
    {shown && <dl className="visibility-run-detail" id="visibility-run-detail" style={{ "--run-top": `${top}px` } as CSSProperties}>
      <div className="visibility-run-detail-head"><dt>Lần đo</dt><dd>{formatDate(shown.created_at)}</dd></div>
      <div><dt>Bài viết</dt><dd>{shown.article_title}</dd></div>
      {shown.topics?.length ? <div><dt>Bộ câu hỏi</dt><dd>{shown.topics.join(", ")}</dd></div> : null}
      {known === "error" ? <div><dt>Kết quả</dt><dd>Chưa tải được</dd></div>
        : (known ?? [["Cỡ lần đo", "Đang tải…"]]).map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}
    </dl>}
    </div>}
  </div>;
}

function ComparePanel({ runs, initialA, initialB, onClose }: {
  runs: JobRow[]; initialA: string; initialB: string; onClose: () => void;
}) {
  const [idA, setIdA] = useState(initialA);
  const [idB, setIdB] = useState(initialB);
  const [cache, setCache] = useState<Record<string, Job>>({});
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const missing = [idA, idB].filter((id, idx, arr) => id && arr.indexOf(id) === idx && !cache[id]);
    if (!missing.length) return;
    const controller = new AbortController();
    void Promise.all(missing.map(id => api<Job>(`/visibility/jobs/${id}`, { signal: controller.signal }).then(data => [id, data] as const)))
      .then(entries => {
        if (controller.signal.aborted) return;
        setCache(prev => {
          const next = { ...prev };
          for (const [id, data] of entries) next[id] = data;
          return next;
        });
      })
      .catch(problem => { if (!controller.signal.aborted) setError(problem instanceof Error ? problem.message : "Chưa tải được dữ liệu so sánh."); });
    return () => controller.abort();
  }, [idA, idB, cache]);

  const jobA = cache[idA];
  const jobB = cache[idB];
  const pct = (part: number, whole: number) => whole ? round((100 * part) / whole) : null;
  const sameCorpus = !!jobA && !!jobB && jobA.config.corpora.before.content_sha256 === jobB.config.corpora.before.content_sha256;
  const samePrompts = !!jobA && !!jobB && jobA.config.prompt_ids.join(",") === jobB.config.prompt_ids.join(",");
  const fair = sameCorpus && samePrompts;

  type Row = { label: string; a: string; b: string; delta: string; dir?: "up" | "down" | "flat" };
  const diff = (va: number | null | undefined, vb: number | null | undefined, unit = "", lowerBetter = false): { text: string; dir?: "up" | "down" | "flat" } => {
    if (va == null || vb == null) return { text: "Chưa so được" };
    const d = round(round(vb) - round(va));
    if (d === 0) return { text: "Không đổi", dir: "flat" };
    const sign = d > 0 ? "+" : "";
    const dir = lowerBetter ? (d < 0 ? "up" : "down") : (d > 0 ? "up" : "down");
    return { text: `${sign}${formatMetric(d)}${unit}`, dir };
  };

  const rows: Row[] = jobA && jobB ? (() => {
    const cmpA = comparison(jobA), cmpB = comparison(jobB);
    const retA = pct(jobA.article_use.retrieved, jobA.article_use.answered);
    const retB = pct(jobB.article_use.retrieved, jobB.article_use.answered);
    const citA = pct(jobA.article_use.cited, jobA.article_use.answered);
    const citB = pct(jobB.article_use.cited, jobB.article_use.answered);
    const mrA = jobA.brand_mention_rate?.after ?? null;
    const mrB = jobB.brand_mention_rate?.after ?? null;
    const bmA = cmpA.value("after", "brand_mentions"), bmB = cmpB.value("after", "brand_mentions");
    const wcA = cmpA.value("after", "citation"), wcB = cmpB.value("after", "citation");
    const sovA = cmpA.value("after", "share_of_voice"), sovB = cmpB.value("after", "share_of_voice");
    const evA = jobA.article_stats?.evidence_rate ?? null, evB = jobB.article_stats?.evidence_rate ?? null;
    const lenA = jobA.article_stats?.word_count ?? null, lenB = jobB.article_stats?.word_count ?? null;
    const durA = jobA.duration_seconds ?? null, durB = jobB.duration_seconds ?? null;
    const tokA = jobA.charged_tokens, tokB = jobB.charged_tokens;

    const dRet = diff(retA, retB, " điểm %");
    const dCit = diff(citA, citB, " điểm %");
    const dMr = diff(mrA, mrB, " điểm %");
    const dBm = diff(bmA, bmB);
    const dWc = diff(wcA, wcB);
    const dSov = diff(sovA, sovB, " điểm %");
    const dEv = diff(evA, evB, " điểm %");
    const dLen = diff(lenA, lenB, " từ");
    const dDur = diff(durA, durB, " giây", true);
    const dTok = diff(tokA, tokB, "", true);

    return [
      { label: "Tỉ lệ bài được truy hồi", a: retA === null ? "Chưa có" : `${formatMetric(retA, "%")} (${jobA.article_use.retrieved}/${jobA.article_use.answered})`, b: retB === null ? "Chưa có" : `${formatMetric(retB, "%")} (${jobB.article_use.retrieved}/${jobB.article_use.answered})`, delta: dRet.text, dir: dRet.dir },
      { label: "Tỉ lệ AI trích dẫn bài", a: citA === null ? "Chưa có" : `${formatMetric(citA, "%")} (${jobA.article_use.cited}/${jobA.article_use.answered})`, b: citB === null ? "Chưa có" : `${formatMetric(citB, "%")} (${jobB.article_use.cited}/${jobB.article_use.answered})`, delta: dCit.text, dir: dCit.dir },
      { label: "Tỉ lệ câu trả lời nhắc thương hiệu", a: formatMetric(mrA, "%"), b: formatMetric(mrB, "%"), delta: dMr.text, dir: dMr.dir },
      { label: "Lượt nhắc thương hiệu (TB/câu)", a: formatMetric(bmA), b: formatMetric(bmB), delta: dBm.text, dir: dBm.dir },
      { label: "Trích dẫn website (TB/câu)", a: formatMetric(wcA), b: formatMetric(wcB), delta: dWc.text, dir: dWc.dir },
      { label: "Tỷ trọng lượt nhắc (SoV)", a: formatMetric(sovA, "%"), b: formatMetric(sovB, "%"), delta: dSov.text, dir: dSov.dir },
      { label: "Khẳng định có bằng chứng", a: evA === null ? "Chưa kiểm" : `${formatMetric(evA, "%")} (${jobA.article_stats?.supported_claims}/${jobA.article_stats?.total_claims})`, b: evB === null ? "Chưa kiểm" : `${formatMetric(evB, "%")} (${jobB.article_stats?.supported_claims}/${jobB.article_stats?.total_claims})`, delta: dEv.text, dir: dEv.dir },
      { label: "Độ dài bài viết", a: lenA ? `${number.format(lenA)} từ` : "Chưa có", b: lenB ? `${number.format(lenB)} từ` : "Chưa có", delta: dLen.text, dir: "flat" },
      { label: "Thời gian đo (tổng gọi AI)", a: durA !== null ? `${formatMetric(durA)} giây` : "Chưa có", b: durB !== null ? `${formatMetric(durB)} giây` : "Chưa có", delta: dDur.text, dir: dDur.dir },
      { label: "Token tiêu thụ khi đo", a: number.format(tokA), b: number.format(tokB), delta: dTok.text, dir: dTok.dir },
    ];
  })() : [];

  async function copyMarkdown() {
    if (!jobA || !jobB) return;
    const lines = [
      `## Đối chứng có kiểm soát: Bài A và Bài B`,
      `- Bài A: ${jobA.article_title} (${corpusShortLabel(jobA.corpus_kind)}, ${jobA.config.prompt_ids.length} câu)`,
      `- Bài B: ${jobB.article_title} (${corpusShortLabel(jobB.corpus_kind)}, ${jobB.config.prompt_ids.length} câu)`,
      ``,
      `| Chỉ số | Bài A | Bài B | Chênh lệch (B trừ A) |`,
      `|---|---:|---:|---:|`,
      ...rows.map(row => `| ${row.label} | ${row.a} | ${row.b} | ${row.delta} |`),
      ``,
      `Lưu ý: Kết quả từ môi trường thực nghiệm có kiểm soát, không phải số liệu trực tiếp trên Google hay ChatGPT.`,
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Không sao chép được vào bảng nhớ tạm.");
    }
  }

  return <section className="visibility-card vr-ab" aria-label="So sánh đối chứng A/B">
    <header className="vr-ab-head">
      <div>
        <h2>So sánh đối chứng A/B</h2>
        <p className="vr-muted">So sánh trực tiếp 2 lần đo trên kho Sau để trình bày thực nghiệm.</p>
      </div>
      <div className="visibility-result-actions">
        {jobA && jobB && <button type="button" className="button button-secondary button-small" onClick={() => void copyMarkdown()}>
          {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
          {copied ? "Đã sao chép" : "Sao chép bảng Markdown"}
        </button>}
        <button type="button" className="button button-ghost button-small" onClick={onClose}>Quay lại</button>
      </div>
    </header>
    {error && <p className="visibility-notice" role="alert">{error}</p>}
    <div className="vr-ab-pickers">
      <label>
        <span>Bài A (đối chứng)</span>
        <select value={idA} onChange={event => setIdA(event.target.value)}>
          {runs.map(item => <option key={item.id} value={item.id}>
            {item.article_title} ({formatDate(item.created_at)}, {corpusShortLabel(item.corpus_kind)})
          </option>)}
        </select>
      </label>
      <label>
        <span>Bài B (Folia)</span>
        <select value={idB} onChange={event => setIdB(event.target.value)}>
          {runs.map(item => <option key={item.id} value={item.id}>
            {item.article_title} ({formatDate(item.created_at)}, {corpusShortLabel(item.corpus_kind)})
          </option>)}
        </select>
      </label>
    </div>
    {jobA && jobB ? <>
      <p className="vr-ab-check" data-fair={fair ? "yes" : "no"}>
        {fair
          ? `Cùng kho nguồn (${corpusShortLabel(jobA.corpus_kind)}, ${jobA.source_count} trang) và cùng ${jobA.config.prompt_ids.length} câu hỏi.`
          : "Hai lần đo dùng khác kho nguồn hoặc khác bộ câu hỏi, chỉ mang tính tham khảo."}
      </p>
      <div className="vr-ab-table-wrap">
        <table className="vr-ab-table">
          <thead><tr>
            <th scope="col">Chỉ số</th>
            <th scope="col">Bài A</th>
            <th scope="col">Bài B</th>
            <th scope="col">Chênh lệch (B trừ A)</th>
          </tr></thead>
          <tbody>{rows.map(row => <tr key={row.label}>
            <th scope="row">{row.label}</th>
            <td>{row.a}</td>
            <td><strong>{row.b}</strong></td>
            <td><span className="vr-delta" data-direction={row.dir}>{row.delta}</span></td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className="vr-muted">Môi trường thực nghiệm có kiểm soát, giữ nguyên số liệu thật kể cả khi chỉ số thấp hơn.</p>
    </> : <p role="status" className="vr-muted">Đang tải dữ liệu hai lần đo…</p>}
  </section>;
}

export default function VisibilityPanel({ inputKey, profile, onPrompts, onSources, onArticles }: {
  inputKey: string; profile?: { id: string; version: number }; onPrompts: () => void;
  onSources?: () => void; onArticles?: () => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [history, setHistory] = useState<JobRow[]>([]);
  const [article, setArticle] = useState("");
  const [articleFilter, setArticleFilter] = useState<"published" | "all">("all");
  const [sample, setSample] = useState(false);
  const [runId, setRunId] = useState("");
  const pickedFor = useRef<string | undefined>(undefined);
  const [sourceIds, setSourceIds] = useState<string[]>([]);
  const [corpus, setCorpus] = useState<CorpusKind>("newsroom");
  const corpusInitialized = useRef(false);
  const [reloadOptions, setReloadOptions] = useState(0);
  const [resumeCalls, setResumeCalls] = useState(0);
  const [resumeTokens, setResumeTokens] = useState(0);
  const [jobId, setJobId] = useState("");
  const [job, setJob] = useState<Job>();
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  /** A failed read of the run on screen; the next read that works clears it. */
  const [loadError, setLoadError] = useState("");
  const [setupOpen, setSetupOpen] = useState(false);
  const [compareOpen, setCompareOpen] = useState(false);
  const requestId = useRef<{ signature: string; id: string } | undefined>(undefined);
  const promptSets = options?.prompt_inputs ?? [];
  // A deleted default set leaves prompt_input empty; any remaining set can still be measured.
  const promptInput = promptSets.find(item => item.run_id === runId) ?? options?.prompt_input ?? promptSets[0] ?? null;
  const promptCount = promptInput?.prompts.length ?? 0;
  const availableSources = options?.sources ?? [];
  const miniWeb = options?.mini_web ?? null;
  const miniWebGeo = options?.mini_web_geo ?? null;
  const isHientra = !!options?.is_hientra && !!miniWebGeo;
  const activeCorpus: CorpusKind = corpus === "mini_web_geo" && isHientra ? "mini_web_geo"
    : corpus === "mini_web" && isHientra && !!miniWeb ? "mini_web"
    : "newsroom";
  const allArticles = options?.articles ?? [];
  const publishedArticles = allArticles.filter(item => item.published);
  const visibleArticles = articleFilter === "published" && publishedArticles.length > 0 ? publishedArticles : allArticles;
  const selectedArticle = visibleArticles.find(item => item.revision_id === article)
    ?? allArticles.find(item => item.revision_id === article) ?? null;
  const selectedSamples = availableSources.filter(source => source.snapshot_id &&
    sourceIds.includes(source.snapshot_id) && source.origin === "self-authored-fixture").length;
  const repeats = options?.repeats ?? 3;
  const total = (sample ? Math.min(2, promptCount) : promptCount) * repeats * 2;
  // Automatic ceiling with headroom for retries; a run that hits it can be resumed with higher limits.
  // Each answer is read by the analysis agent, and either call may need another try.
  const calls = total ? total * 2 + Math.max(6, Math.ceil(total / 2)) : 0;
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
      setRunId(current => keepPick && data.prompt_inputs.some(item => item.run_id === current)
        ? current : data.prompt_input?.run_id ?? data.prompt_inputs[0]?.run_id ?? "");
      setSourceIds(data.sources.flatMap(source => source.snapshot_id ? [source.snapshot_id] : []));
      if (!corpusInitialized.current || !keepPick) {
        setCorpus(data.is_hientra && data.mini_web_geo ? "mini_web_geo" : "newsroom");
        corpusInitialized.current = true;
      }
      setHistory(past);
      setJobId(current => current || (past.find(item => active(item.status)) ?? past.find(item => !item.hidden))?.id || "");
      const hasPublished = data.articles.some(item => item.published);
      setArticleFilter(prev => !keepPick ? (hasPublished ? "published" : "all") : prev);
      setArticle(current => data.articles.some(item => item.revision_id === current) ? current : (data.articles[0]?.revision_id ?? ""));
    }).catch(problem => { if (!signal.aborted) setError(problem.message); });
    return () => controller.abort();
  }, [inputKey, profile?.id, profile?.version, reloadOptions]);

  useEffect(() => {
    setLoadError("");
    if (!jobId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    const update = async () => {
      try {
        const detail = await api<Job>(`/visibility/jobs/${jobId}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setJob(detail);
        setLoadError("");
        // Each read carries the whole run, and one answer takes longer than this.
        if (active(detail.result.status)) timer = window.setTimeout(update, 5000);
        else setHistory(await api<JobRow[]>("/visibility/jobs", { signal: controller.signal }));
      } catch (problem) {
        if (!controller.signal.aborted) {
          setLoadError(problem instanceof Error ? problem.message : "Chưa tải được lần đo.");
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

  async function hide(id: string, hidden: boolean) {
    setError("");
    try {
      await post(`/visibility/jobs/${id}/hidden`, { hidden });
      const next = history.map(item => item.id === id ? { ...item, hidden } : item);
      setHistory(next);
      // Hiding the run on screen moves on to the newest one still listed.
      if (hidden && id === jobId) {
        setJob(undefined);
        setJobId(next.find(item => !item.hidden)?.id ?? "");
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Chưa ẩn được lần đo.");
    }
  }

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
      const corpusArgs = activeCorpus === "newsroom"
        ? { source_snapshot_ids: sourceIds }
        : { corpus: activeCorpus };
      const args = { ...budget, run_id: input.run_id, revision_id: article, confirm_provider: true, analysis: "agent",
        ...corpusArgs,
        ...(sample ? { prompt_ids: input.prompts.slice(0, 2).map(item => item.id) } : {}) };
      const signature = JSON.stringify(args);
      if (requestId.current?.signature !== signature) requestId.current = { signature, id: crypto.randomUUID() };
      const saved = await post<{ id: string }>("/visibility/jobs", { ...args, request_id: requestId.current.id });
      requestId.current = undefined;
      setJob(undefined);
      setJobId(saved.id);
      setSetupOpen(false);
      setCompareOpen(false);
      setReload(previous => previous + 1);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Chưa thực hiện được lần đo.");
    } finally {
      setBusy(false);
    }
  }

  const sourceCount = activeCorpus === "mini_web_geo" ? (miniWebGeo?.source_count ?? 0)
    : activeCorpus === "mini_web" ? (miniWeb?.source_count ?? 0)
    : sourceIds.length;
  const storedSources = activeCorpus === "mini_web_geo" ? (miniWebGeo?.source_count ?? 0)
    : activeCorpus === "mini_web" ? (miniWeb?.source_count ?? 0)
    : availableSources.length;
  const running = active(job?.result.status);
  const blocker = !options ? "" : !promptInput ? "Cần bộ câu hỏi đã lọc trùng."
    : !storedSources ? "Kho tri thức chưa có tài liệu."
    : !sourceCount ? "Chọn ít nhất 1 nguồn nền."
    : !article ? "Chọn bài viết cần đo."
    : !options.model ? "Chưa cấu hình model."
    : running ? "Đang có lần đo chạy."
    : "";
  const stopped = job?.stop_reason === "budget" || job?.stop_reason === "model_changed" || job?.stop_reason === "provider_refused";
  const retry = !running && !stopped ? job?.retry : null;
  const visibleHistory = history.filter(item => !item.hidden);
  const comparableRuns = visibleHistory.length >= 2 ? visibleHistory : history;
  const showSetup = setupOpen || (!!options && !history.length && !jobId);

  const setup = options && <section className="visibility-setup" aria-label="Cấu hình phép đo">
    <header className="visibility-setup-head">
      <div className="visibility-setup-title">
        <h2>Lần đo mới</h2>
        <span className="visibility-setup-note">Mô phỏng có kiểm soát (Trước/Sau, {repeats} lượt mỗi câu), không phải số liệu trực tiếp trên Google hay ChatGPT.</span>
      </div>
      <div className="visibility-result-actions">
        <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => {
          setError("");
          setReloadOptions(value => value + 1);
        }}><RefreshCw size={14} aria-hidden="true" /> Tải lại</button>
        {!!history.length && <button type="button" className="button button-secondary button-small"
          onClick={() => setSetupOpen(false)}>Hủy</button>}
      </div>
    </header>

    <div className="visibility-grid">
      <div className="visibility-block visibility-block-wide" data-done={article ? "yes" : "no"}>
        <div className="visibility-block-head">
          <strong>Bài viết cần đo</strong>
          {allArticles.length > 0 && <div className="vr-segment" role="group" aria-label="Lọc bài viết">
            <button type="button" aria-pressed={articleFilter === "published"} disabled={!publishedArticles.length}
              onClick={() => {
                setArticleFilter("published");
                if (publishedArticles.length && !publishedArticles.some(item => item.revision_id === article)) {
                  setArticle(publishedArticles[0].revision_id);
                }
              }}>Đã đăng ({publishedArticles.length})</button>
            <button type="button" aria-pressed={articleFilter === "all"}
              onClick={() => setArticleFilter("all")}>Tất cả ({allArticles.length})</button>
          </div>}
          {!allArticles.length && onArticles && <button type="button" className="button button-secondary button-small" onClick={onArticles}>
            Mở Bài viết <ArrowRight size={14} aria-hidden="true" /></button>}
        </div>
        {visibleArticles.length > 0 ? <>
          <label className="visibility-inline-field"><span className="sr-only">Chọn bài viết cần đo</span>
            <select value={article} onChange={event => setArticle(event.target.value)}>
              <option value="">Chọn bài viết…</option>
              {visibleArticles.map(item => <option value={item.revision_id} key={item.revision_id}>
                {item.title}{articleFilter === "all" && item.published ? " (Đã đăng)" : articleFilter === "all" ? ` (${articleStatusLabels[item.status] ?? item.status})` : ""}
              </option>)}
            </select>
          </label>
          {selectedArticle && <div className="visibility-article-meta">
            <span className="vr-chip" data-tone={selectedArticle.published ? "accent" : undefined}>
              {selectedArticle.published ? "Đã đăng" : articleStatusLabels[selectedArticle.status] ?? selectedArticle.status}
            </span>
            {selectedArticle.word_count ? <span>{number.format(selectedArticle.word_count)} từ</span> : null}
            {selectedArticle.evidence_rate != null ? <span>{formatMetric(selectedArticle.evidence_rate, "%")} có bằng chứng ({selectedArticle.supported_claims}/{selectedArticle.total_claims})</span> : null}
            {selectedArticle.published_url && <a href={selectedArticle.published_url} target="_blank" rel="noreferrer" className="visibility-ext-link">
              Xem bài đã đăng <ExternalLink size={12} aria-hidden="true" />
            </a>}
          </div>}
        </> : <span className="visibility-muted">Chưa có bài viết có nội dung.</span>}
      </div>

      <div className="visibility-block visibility-block-wide" data-done={sourceCount > 0 ? "yes" : "no"}>
        <div className="visibility-block-head">
          <strong>Kho nguồn nền</strong>
          {!storedSources && onSources && <button type="button" className="button button-secondary button-small" onClick={onSources}>
            Mở Kho tri thức <ArrowRight size={14} aria-hidden="true" /></button>}
        </div>
        <div className="visibility-scope" role="radiogroup" aria-label="Kho nguồn nền">
          {isHientra && miniWebGeo && <label>
            <input type="radio" name="visibility-corpus" checked={activeCorpus === "mini_web_geo"} onChange={() => setCorpus("mini_web_geo")} />
            <span><strong>Mini-web Hiên Trà</strong><small>{miniWebGeo.source_count} trang trà hoa cúc ({miniWebGeo.site_count} site)</small></span>
          </label>}
          <label>
            <input type="radio" name="visibility-corpus" checked={activeCorpus === "newsroom"} onChange={() => setCorpus("newsroom")} />
            <span><strong>Nguồn tòa soạn</strong><small>{availableSources.length} tài liệu đã lưu</small></span>
          </label>
          {isHientra && miniWeb && <label>
            <input type="radio" name="visibility-corpus" checked={activeCorpus === "mini_web"} onChange={() => setCorpus("mini_web")} />
            <span><strong>Mini-web nghiệm thu</strong><small>{miniWeb.source_count} trang đóng băng</small></span>
          </label>}
        </div>
        {activeCorpus === "newsroom" && availableSources.length > 0 && <details className="visibility-detail">
          <summary>Chọn nguồn ({sourceIds.length}/{availableSources.length}{selectedSamples ? `, ${selectedSamples} minh họa` : ""})</summary>
          <ul className="visibility-corpus">
            {availableSources.map(source => {
              const id = source.snapshot_id;
              if (!id) return null;
              return <li key={source.id}>
                <label><input type="checkbox" checked={sourceIds.includes(id)} onChange={event => {
                  const checked = event.target.checked;
                  setSourceIds(current => checked ? [...current, id] : current.filter(item => item !== id));
                }} /> {source.title}</label>
                <small>v{source.version}, {source.origin === "self-authored-fixture" ? "Minh họa" : source.url ?? "Kho tài liệu"}</small>
              </li>;
            })}
          </ul>
        </details>}
      </div>

      <div className="visibility-block" data-done={promptInput ? "yes" : "no"}>
        <div className="visibility-block-head">
          <strong>Bộ câu hỏi</strong>
          {!promptInput && <button type="button" className="button button-secondary button-small" onClick={onPrompts}>
            Mở Câu hỏi <ArrowRight size={14} aria-hidden="true" /></button>}
        </div>
        {promptInput && promptSets.length > 1 ? (
          <label className="visibility-inline-field"><span className="sr-only">Bộ câu hỏi dùng để đo</span>
            <select value={promptInput.run_id} onChange={event => setRunId(event.target.value)}>
              {promptSets.map(item => <option key={item.run_id} value={item.run_id}>
                {item.label || item.topics.join(", ")}: {item.prompts.length} câu</option>)}
            </select>
          </label>
        ) : promptInput ? (
          <div className="visibility-compact-val">
            <span>{promptInput.label || promptInput.topics.join(", ")}</span>
            <span className="vr-chip">{promptCount} câu</span>
          </div>
        ) : <span className="visibility-muted">Chưa có bộ câu hỏi đã lọc trùng.</span>}
      </div>

      <div className="visibility-block" data-done={promptCount > 0 ? "yes" : "no"}>
        <div className="visibility-block-head">
          <strong>Phạm vi đo</strong>
        </div>
        {promptCount ? <div className="visibility-scope" role="radiogroup" aria-label="Phạm vi câu hỏi">
          <label><input type="radio" name="visibility-scope" checked={sample} onChange={() => setSample(true)} />
            <span><strong>Chạy thử</strong><small>{Math.min(2, promptCount)} câu ({Math.min(2, promptCount) * repeats * 2} lượt)</small></span></label>
          <label><input type="radio" name="visibility-scope" checked={!sample} onChange={() => setSample(false)} />
            <span><strong>Toàn bộ</strong><small>{promptCount} câu ({promptCount * repeats * 2} lượt)</small></span></label>
        </div> : <span className="visibility-muted">Chưa có bộ câu hỏi.</span>}
      </div>
    </div>

    <footer className="visibility-actions">
      {blocker && <span className="visibility-blocker" role="status">{blocker}</span>}
      <button type="button" className="button button-primary" disabled={!!blocker || busy || (!!jobId && !job)} onClick={() => void start()}>
        <Play size={15} aria-hidden="true" /> Bắt đầu đo
      </button>
    </footer>
  </section>;

  return <section className="visibility-panel" aria-label="Đo độ hiện diện AI">
    {(error || loadError) && <p className="visibility-notice" role="alert">{error || loadError}</p>}
    {!options && !error && <p role="status" className="visibility-muted">Đang tải cấu hình…</p>}
    {!!history.length && !showSetup && <div className="visibility-toolbar">
      <RunPicker runs={history} value={jobId} onChange={id => { setCompareOpen(false); if (id !== jobId) { setJob(undefined); setJobId(id); } }} onHide={hide} />
      <div className="visibility-result-actions">
        {comparableRuns.length >= 2 && <button type="button" className="button button-secondary" aria-pressed={compareOpen}
          onClick={() => setCompareOpen(value => !value)}>
          <ArrowLeftRight size={14} aria-hidden="true" /> So sánh A/B
        </button>}
        {job && !running && !compareOpen && <button type="button" className="button button-secondary" onClick={() => download(JSON.stringify(job, null, 2), "application/json", `uc07-${job.config.id}.json`)}>
          <Download size={14} aria-hidden="true" /> Tải JSON</button>}
        <button type="button" className="button button-primary" disabled={!options} onClick={() => { setCompareOpen(false); setSetupOpen(true); }}>
          <Plus size={15} aria-hidden="true" /> Lần đo mới
        </button>
      </div>
    </div>}
    {showSetup && setup}
    {!showSetup && compareOpen && comparableRuns.length >= 2 && (
      <ComparePanel runs={comparableRuns}
        initialA={comparableRuns[1].id}
        initialB={comparableRuns[0].id}
        onClose={() => setCompareOpen(false)} />
    )}
    {!showSetup && !compareOpen && !jobId && !!history.length && <p className="visibility-muted">Các lần đo đều đã ẩn. Mở danh sách Lần đo để hiện lại.</p>}
    {!showSetup && !compareOpen && jobId && !job && <p role="status" className="visibility-muted">Đang tải lần đo…</p>}
    {!showSetup && !compareOpen && job && <section className="visibility-card" aria-label="Kết quả lần đo">
      <Results key={jobId} job={job} />
      {retry && <div className="visibility-resume">
        <div className="visibility-actions">
          <small>{[retry.answers && `${retry.answers} lượt chưa có câu trả lời`, retry.analyses && `${retry.analyses} câu trả lời chưa phân tích được`].filter(Boolean).join(", ")}.
            {" "}Chỉ chạy lại những lượt này, phần đã xong giữ nguyên.</small>
          <button type="button" className="button button-secondary" disabled={busy} onClick={() => void start(true)}>Chạy lại lượt lỗi</button>
        </div>
      </div>}
      {stopped && <div className="visibility-resume">
        {job.stop_reason === "budget" && <div className="visibility-fields">
          <label>Lời gọi tối đa mới<input type="number" min={job.limits.max_calls} value={resumeCalls} onChange={event => setResumeCalls(Number(event.target.value))} /></label>
          <label>Token tối đa mới<input type="number" min={job.limits.max_tokens} value={resumeTokens} onChange={event => setResumeTokens(Number(event.target.value))} /></label>
        </div>}
        <div className="visibility-actions">
          <small>{job.stop_reason === "budget" ? "Tăng ít nhất một giới hạn để chạy tiếp." : job.stop_reason === "provider_refused" ? "Khi model dùng lại được, bạn có thể tiếp tục tại đây." : "Sau khi cấu hình model ban đầu, bạn có thể tiếp tục tại đây."}</small>
          <button type="button" className="button button-secondary" disabled={busy || (job.stop_reason === "budget" &&
            (resumeCalls < job.limits.max_calls || resumeTokens < job.limits.max_tokens ||
            (resumeCalls === job.limits.max_calls && resumeTokens === job.limits.max_tokens)))}
            onClick={() => void start(true)}>Tiếp tục lần đo</button>
        </div>
      </div>}
    </section>}
  </section>;
}
