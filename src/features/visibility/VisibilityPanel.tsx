import { useEffect, useRef, useState } from "react";
import { ArrowRight, ChartNoAxesColumnIncreasing, Download, Play } from "lucide-react";
import { api, post } from "../../api";
import "./visibility.css";

const labels = {
  brand_mentions: "Lượt nhắc thương hiệu",
  citation: "Trích dẫn website thương hiệu",
  share_of_voice: "Tỷ trọng lượt nhắc (SoV)",
  sentiment: "Sắc thái",
  prominence: "Độ nổi bật",
} as const;
const statusLabels: Record<string, string> = {
  pending: "Đang chờ", running: "Đang đo", partial: "Kết quả một phần",
  completed: "Đã hoàn tất", failed: "Đo thất bại",
};
const phaseLabels = { before: "Trước", after: "Sau" };
type Metric = keyof typeof labels;
type Phase = keyof typeof phaseLabels;
type Stat = { mean: number | null; std: number | null; n: number; missing: number };
type JobRow = { id: string; status: string; article_title: string; brand_name: string; created_at: string };
type Source = { title: string; url: string | null; quote: string; chunk_id: string; brand_domain?: boolean };
type CorpusSource = {
  id: string; title: string; url: string | null; origin: string;
  snapshot_id: string | null; version: number | null;
};
type TaskKey = { prompt_id: string; repeat: number; phase: Phase };
type Options = {
  prompt_input: {
    run_id: string; name: string; brand: { version: number }; prompt_set: { version: number };
    topics: string[]; prompts: { id: string; text: string }[];
  } | null;
  model: { name: string } | null;
  sources?: CorpusSource[]; source_count: number; repeats: number;
  articles: { id: string; title: string; status: string; revision_id: string }[];
};
type Job = {
  analysis_revision?: number;
  config: { id: string; prompt_ids: string[]; repeats: number; model: { name: string }; corpora: Record<Phase, { content_sha256: string }> };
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
  article_title: string; brand_name: string; source_count: number; sample_source_count: number;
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
const date = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });
const formatMetric = (value: number | null, suffix = "") => value === null ? "Chưa có" : number.format(value) + suffix;
const keyFor = (item: TaskKey) => [item.prompt_id, item.phase, item.repeat].join("/");
const active = (status?: string) => status === "pending" || status === "running";
const sentimentLabels: Record<string, string> = { positive: "Tích cực", neutral: "Trung tính", negative: "Tiêu cực" };

function metricReason(job: Job, phase: Phase, metric: Metric) {
  const supplied = job.metric_explanations?.[phase]?.[metric];
  if (supplied) return supplied;
  if (metric === "sentiment" && job.result.metrics[phase].brand_mentions.mean === 0)
    return "Không áp dụng: câu trả lời không nhắc thương hiệu.";
  return job.repeat_metrics[phase][metric].mean === null ? "Chưa đủ dữ liệu cho chỉ số này." : null;
}

function SourceList({ sources }: { sources: Source[] }) {
  return sources.length ? <ul className="visibility-sources">
    {sources.map((source, index) => <li key={source.chunk_id + index}>
      {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : <strong>{source.title}</strong>}
      {!source.url && <small> · Bản lưu nội bộ, chưa có URL website</small>}
      <p>{source.quote}</p>
    </li>)}
  </ul> : <p>Không có đoạn nguồn.</p>;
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

function Results({ job }: { job: Job }) {
  const progress = job.result.progress;
  const [queryId, setQueryId] = useState(job.config.prompt_ids[0]);
  const [repeat, setRepeat] = useState(1);
  const beforeVoice = job.matched_share_of_voice.before;
  const afterVoice = job.matched_share_of_voice.after;
  return <>
    <div className="visibility-title">
      <div><h2>{job.article_title}</h2><p>{job.brand_name} · {job.config.model.name} · {date.format(new Date(job.result.created_at))}</p></div>
      <div className="visibility-result-actions">
        <span className="visibility-status" data-status={job.result.status}>{statusLabels[job.result.status]}</span>
        {!active(job.result.status) && <button type="button" className="button button-secondary" onClick={() => downloadResults(job)}>
          <Download size={15} aria-hidden="true" /> Tải kết quả JSON
        </button>}
      </div>
    </div>
    {job.result.origin === "fixture" && <p className="visibility-notice">Dữ liệu mô phỏng dùng để thử luồng.</p>}
    {job.analysis_revision && <p className="visibility-muted">Chỉ số dùng bộ nhận diện v{job.analysis_revision}. Câu trả lời và nguồn của lần đo được giữ nguyên.</p>}
    {job.sample_source_count > 0 && <p className="visibility-notice">Kho có {job.sample_source_count} nguồn minh họa.</p>}
    <p className="visibility-muted">{job.config.prompt_ids.length} câu · {job.config.repeats} lượt mỗi câu ở mỗi kho · Mô phỏng trên kho nguồn đã lưu</p>
    {job.corpus_manifest && <details className="visibility-detail">
      <summary>Nguồn đã cố định cho lần đo</summary>
      <p>Kho Trước dùng {job.source_count} nguồn nền. Kho Sau thêm bài viết dùng trong lần đo này.</p>
      <ul className="visibility-corpus">
        {job.corpus_manifest.after.map(source => <li key={source.id}>
          {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : source.title}
          <small>{source.origin === "article_revision" ? "Chỉ có ở kho Sau" : "Có ở cả hai kho"}
            {source.version ? " · nguồn v" + source.version : ""}
            {source.origin === "self-authored-fixture" ? " · nguồn minh họa" : ""}</small>
        </li>)}
      </ul>
    </details>}
    <div className="visibility-progress" role="status">
      <span>Đã xử lý <strong>{progress.succeeded + progress.failed}/{progress.total} tác vụ</strong></span>
      <progress value={progress.succeeded + progress.failed} max={progress.total} aria-label="Tiến độ đo" />
      <small>{progress.succeeded} thành công · {progress.failed} lỗi · {progress.pending} chưa xong · {job.result.usage.cache_hits} dùng lại từ cache</small>
    </div>
    {job.stop_reason === "budget" && <p className="visibility-notice">Đã chạm giới hạn. Tăng ngân sách để tiếp tục các tác vụ còn lại.</p>}
    {job.stop_reason === "model_changed" && <p className="visibility-notice">Cần cấu hình lại model và phiên bản phép đo ban đầu để tiếp tục.</p>}
    {job.stop_reason === "task_errors" && <p className="visibility-notice">Một số tác vụ không có câu trả lời. Mở câu cùng lượt tương ứng để xem lỗi.</p>}
    <div className="visibility-table" role="region" aria-label="So sánh trước và sau" tabIndex={0}>
      <table>
        <caption>Trung bình và độ lệch chuẩn qua các lượt hỏi</caption>
        <thead><tr><th scope="col">Chỉ số</th><th scope="col">Trước</th><th scope="col">Sau</th><th scope="col">Chênh lệch cặp</th></tr></thead>
        <tbody>{(Object.keys(labels) as Metric[]).map(metric => {
          const delta = metric === "share_of_voice"
            ? beforeVoice !== null && afterVoice !== null ? afterVoice - beforeVoice : null
            : job.delta_metrics[metric].mean;
          return <tr key={metric}>
            <th scope="row">{labels[metric]}</th>
            {(["before", "after"] as const).map(phase => {
              const values = job.repeat_metrics[phase][metric];
              const suffix = metric === "share_of_voice" ? "%" : "";
              return <td key={phase}>{formatMetric(values.mean, suffix)}
                {metricReason(job, phase, metric) && <small>{metricReason(job, phase, metric)}</small>}
                <small>{values.std === null ? "Chưa đủ lượt hợp lệ để tính độ lệch chuẩn" : `Độ lệch chuẩn ${formatMetric(values.std, suffix)}`} · {values.n}/{job.config.repeats} lượt</small>
                {metric === "share_of_voice" && <small>Trên tổng lượt nhắc {formatMetric(job.result.metrics[phase].share_of_voice.pooled.value, "%")}</small>}
              </td>;
            })}
            <td>{delta === null ? "Chưa đủ dữ liệu để so sánh" : <>{delta > 0 ? "+" : ""}{formatMetric(delta, metric === "share_of_voice" ? " điểm %" : "")}</>}</td>
          </tr>;
        })}</tbody>
      </table>
    </div>
    <details className="visibility-detail">
      <summary>Cách đọc chỉ số</summary>
      <p>Trích dẫn website thương hiệu đếm lượt dẫn đoạn nguồn có URL thuộc tên miền thương hiệu trong hồ sơ, không phải tổng nguồn được dùng. Một nguồn có thể được dẫn trong nhiều đoạn trả lời. Nguồn chỉ được truy xuất chưa được tính là trích dẫn.</p>
      <p>SoV là lượt nhắc thương hiệu chia cho tổng lượt nhắc thương hiệu và đối thủ. Sắc thái chạy từ −1 đến +1 và chỉ áp dụng khi có nhắc thương hiệu. Độ nổi bật bằng 1 chia cho thứ tự nhắc thương hiệu đầu tiên trong các lượt nhắc đã nhận diện; không nhắc là 0.</p>
      <p>“Chưa có” nghĩa là chưa đủ dữ liệu. Tỷ trọng cần thông tin đối thủ và ít nhất một lượt nhắc. Sắc thái cần ít nhất một lượt nhắc thương hiệu. Chênh lệch chỉ dùng các cặp có dữ liệu.</p>
    </details>
    <div className="visibility-inspect">
      <h3>Đối chiếu câu trả lời</h3>
      <div className="visibility-fields">
        <label>Câu hỏi<select value={queryId} onChange={event => setQueryId(event.target.value)}>
          {job.config.prompt_ids.map(id => <option value={id} key={id}>{job.questions[id]}</option>)}
        </select></label>
        <label>Lượt hỏi<select value={repeat} onChange={event => setRepeat(Number(event.target.value))}>
          {Array.from({ length: job.config.repeats }, (_, i) => <option value={i + 1} key={i}>Lượt {i + 1}</option>)}
        </select></label>
      </div>
      <div className="visibility-compare">
        {(["before", "after"] as const).map(phase => {
          const key = keyFor({ phase, prompt_id: queryId, repeat });
          const task = job.result.tasks.find(item => keyFor(item) === key);
          const detail = job.details.find(item => keyFor(item) === key);
          return <section className="visibility-answer" key={phase}>
            <h4>{phaseLabels[phase]} {detail?.cache_attempt && <small>Đã dùng cache</small>}</h4>
            {task?.response ? <>
              <div className="visibility-response">{task.response.text}</div>
              {!!detail?.analysis?.mentions.length && <ul className="visibility-mentions">
                {detail.analysis.mentions.map((item, index) => <li key={index}>{item.quote} · {sentimentLabels[item.sentiment]}</li>)}
              </ul>}
              {detail?.analysis && <p className="visibility-muted">
                {detail.analysis.mentions.some(item => item.entity === "brand") ? "Có nhắc thương hiệu trong câu trả lời." : "Câu trả lời không nhắc thương hiệu."}
              </p>}
              <details className="visibility-detail"><summary>Đoạn nguồn thực sự được trích ({detail?.analysis?.citations.length ?? 0} lượt)</summary>
                <p>Những đoạn AI gắn làm bằng chứng cho câu trả lời; có thể gồm bài nháp chưa có URL.</p>
                <SourceList sources={detail?.analysis?.citations ?? []} />
              </details>
              <details className="visibility-detail"><summary>Đoạn được truy xuất cho AI ({detail?.analysis?.retrieved.length ?? 0})</summary>
                <p>Được đưa vào ngữ cảnh; không có nghĩa AI đã trích dẫn những đoạn này.</p>
                <SourceList sources={detail?.analysis?.retrieved ?? []} />
              </details>
            </> : <p>{task?.errors[0] ? `${task.errors[0].message} (${task.errors[0].code})` : "Chưa có câu trả lời cho lượt này."}</p>}
          </section>;
        })}
      </div>
    </div>
    <details className="visibility-detail">
      <summary>Ngân sách và nhật ký kỹ thuật</summary>
      <p>{number.format(job.calls)}/{number.format(job.limits.max_calls)} lời gọi · {number.format(job.charged_tokens)}/{number.format(job.limits.max_tokens)} token hạch toán · {job.source_count} nguồn gốc</p>
      <p>Token theo phản hồi đã xử lý {formatMetric(job.result.usage.input_tokens)} đầu vào · {formatMetric(job.result.usage.output_tokens)} đầu ra. Chi phí tiền tệ chưa được cung cấp.</p>
      <p className="visibility-hash">Dấu vân tay kho Trước {job.config.corpora.before.content_sha256}<br />Dấu vân tay kho Sau {job.config.corpora.after.content_sha256}</p>
      <ul className="visibility-log">
        {job.attempt_log.map(item => <li key={item.attempt_id}>{item.prompt_id} · {phaseLabels[item.phase]} · lượt {item.repeat} · {item.error ?? item.status} · {item.charged_tokens} token</li>)}
      </ul>
    </details>
  </>;
}

export default function VisibilityPanel({ inputKey, profile, onPrompts }: {
  inputKey: string; profile?: { id: string; version: number }; onPrompts: () => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [history, setHistory] = useState<JobRow[]>([]);
  const [article, setArticle] = useState("");
  const [sample, setSample] = useState(false);
  const [sourceIds, setSourceIds] = useState<string[]>([]);
  const [reloadOptions, setReloadOptions] = useState(0);
  const [calls, setCalls] = useState(0);
  const [tokens, setTokens] = useState(0);
  const [confirmed, setConfirmed] = useState(false);
  const [resumeCalls, setResumeCalls] = useState(0);
  const [resumeTokens, setResumeTokens] = useState(0);
  const [jobId, setJobId] = useState("");
  const [job, setJob] = useState<Job>();
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const requestId = useRef<{ signature: string; id: string } | undefined>(undefined);
  const promptCount = options?.prompt_input?.prompts.length ?? 0;
  const availableSources = options?.sources;
  const selectedSamples = availableSources?.filter(source => source.snapshot_id &&
    sourceIds.includes(source.snapshot_id) && source.origin === "self-authored-fixture").length ?? 0;
  const total = (sample ? Math.min(2, promptCount) : promptCount) * (options?.repeats ?? 3) * 2;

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
      setSourceIds((data.sources ?? []).flatMap(source => source.snapshot_id ? [source.snapshot_id] : []));
      setConfirmed(false);
      setHistory(past);
      setJobId(current => current || (past.find(item => active(item.status))?.id ?? past[0]?.id ?? ""));
      setArticle(current => data.articles.some(item => item.revision_id === current) ? current : (data.articles[0]?.revision_id ?? ""));
    }).catch(problem => { if (!signal.aborted) setError(problem.message); });
    return () => controller.abort();
  }, [inputKey, profile?.id, profile?.version, reloadOptions]);

  useEffect(() => {
    setCalls(total ? total + Math.max(4, Math.ceil(total / 3)) : 0);
    setTokens(total ? total * 14_000 : 0);
  }, [total]);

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
    if (busy || (!resume && !options?.prompt_input)) return;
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
      const input = options!.prompt_input!;
      const args = { ...budget, run_id: input.run_id, revision_id: article, confirm_provider: confirmed,
        ...(availableSources ? { source_snapshot_ids: sourceIds } : {}),
        ...(sample ? { prompt_ids: input.prompts.slice(0, 2).map(item => item.id) } : {}) };
      const signature = JSON.stringify(args);
      if (requestId.current?.signature !== signature) requestId.current = { signature, id: crypto.randomUUID() };
      const saved = await post<{ id: string }>("/visibility/jobs", { ...args, request_id: requestId.current.id });
      requestId.current = undefined;
      setJob(undefined);
      setJobId(saved.id);
      setReload(previous => previous + 1);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Chưa thực hiện được lần đo.");
    } finally {
      setBusy(false);
    }
  }

  const sourceCount = availableSources ? sourceIds.length : options?.source_count ?? 0;
  const blocked = !options?.model || !options.prompt_input || !sourceCount || !article;
  const stopped = job?.stop_reason === "budget" || job?.stop_reason === "model_changed";

  return <section className="visibility-panel" aria-label="Đo độ hiện diện AI">
    {error && <p className="visibility-notice" role="alert">{error}</p>}
    <section className="visibility-card" aria-label="Cấu hình phép đo">
      <div className="visibility-title">
        <div><h2><ChartNoAxesColumnIncreasing size={18} aria-hidden="true" /> Thiết lập lần đo</h2>
          <p>Folia dùng cùng bộ câu hỏi và thêm bài viết vào kho Sau để đối chiếu.</p></div>
        <div className="visibility-result-actions">
          {options?.model && <span className="visibility-status">{options.model.name}</span>}
          <button type="button" className="button button-secondary" disabled={busy} onClick={() => {
            setConfirmed(false);
            setError("");
            setReloadOptions(value => value + 1);
          }}>Tải lại bài và nguồn</button>
        </div>
      </div>
      {!options ? <p role="status">Đang tải cấu hình…</p> : <>
        {options.prompt_input ? <div className="visibility-input">
          <strong>{options.prompt_input.name}</strong>
          <span>Hồ sơ v{options.prompt_input.brand.version} · {promptCount} câu đã lọc · bộ câu hỏi v{options.prompt_input.prompt_set.version}</span>
          <small>{options.prompt_input.topics.join(" · ")}</small>
        </div> : <div className="visibility-input">
          <span>Tòa soạn cần một bộ câu hỏi đã hoàn tất lọc trùng.</span>
          <button type="button" className="button button-secondary" onClick={onPrompts}>Về hồ sơ và câu hỏi <ArrowRight size={14} /></button>
        </div>}
        {!options.model && <p className="visibility-notice">Backend chưa cấu hình model trả lời.</p>}
        {!availableSources && <p className="visibility-notice" role="status">Backend hiện dùng toàn bộ nguồn nền đã lưu. Khởi động lại backend để chọn từng nguồn.</p>}
        {!(availableSources?.length ?? options.source_count) && <p className="visibility-notice">Chưa có nguồn nền. Hãy thu thập tài liệu thương hiệu hoặc chọn nguồn riêng cho bài viết.</p>}
        {!!availableSources?.length && <details className="visibility-detail">
          <summary>Nguồn nền · Đã chọn {sourceIds.length}/{availableSources.length}{selectedSamples ? " · " + selectedSamples + " nguồn minh họa" : ""}</summary>
          <p>Cả hai kho dùng các nguồn đã chọn. Bài viết chỉ được thêm vào kho Sau.</p>
          <ul className="visibility-corpus">
            {availableSources.map(source => {
              const id = source.snapshot_id;
              if (!id) return null;
              return <li key={source.id}>
                <label><input type="checkbox" checked={sourceIds.includes(id)} onChange={event => {
                  const checked = event.target.checked;
                  setSourceIds(current => checked ? [...current, id] : current.filter(item => item !== id));
                  setConfirmed(false);
                }} /> {source.title}</label>
                <small>Nguồn v{source.version} · {source.origin === "self-authored-fixture" ? "Minh họa" : source.url ?? "Kho tài liệu"}</small>
              </li>;
            })}
          </ul>
        </details>}
        <div className="visibility-fields">
          <label>Bài viết đưa vào kho Sau<select value={article} onChange={event => setArticle(event.target.value)}>
            <option value="">Chọn bài có nội dung</option>
            {options.articles.map(item => <option value={item.revision_id} key={item.id}>{item.title}</option>)}
          </select></label>
          <label>Phạm vi câu hỏi<select value={sample ? "sample" : "all"} onChange={event => setSample(event.target.value === "sample")}>
            <option value="all">Toàn bộ câu đã lọc</option><option value="sample">Chạy thử tối đa 2 câu đầu</option>
          </select></label>
        </div>
        <p className="visibility-muted">{total} tác vụ dự kiến · {options.repeats} lượt mỗi câu ở mỗi kho</p>
        <details className="visibility-detail">
          <summary>Giới hạn lượt gọi và token</summary>
          <div className="visibility-fields">
            <label>Lời gọi tối đa<input type="number" min="1" value={calls} onChange={event => setCalls(Number(event.target.value))} /></label>
            <label>Token tối đa<input type="number" min="1" value={tokens} onChange={event => setTokens(Number(event.target.value))} /></label>
          </div>
          <small>Giới hạn tính cả những lượt thử lại. Lần đo sẽ dừng trước khi gửi tác vụ tiếp theo nếu vượt trần.</small>
        </details>
        <div className="visibility-actions">
          <label><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /> Tôi đồng ý gửi câu hỏi và đoạn nguồn cần thiết đến model.</label>
          <button type="button" className="button button-primary" disabled={blocked || busy || !confirmed || calls < 1 || tokens < 1 || active(job?.result.status) || (!!jobId && !job)} onClick={() => void start()}>
            <Play size={15} aria-hidden="true" /> Bắt đầu đo
          </button>
        </div>
      </>}
    </section>
    {!!history.length && <div className="visibility-history">
      <label>Lịch sử đo<select value={jobId} onChange={event => { setJob(undefined); setJobId(event.target.value); }}>
        <option value="">Chọn lần đo đã lưu</option>
        {!history.some(item => item.id === jobId) && jobId && <option value={jobId}>Lần đo vừa tạo</option>}
        {history.map(item => <option key={item.id} value={item.id}>{item.brand_name} · {item.article_title} · {date.format(new Date(item.created_at))}</option>)}
      </select></label>
    </div>}
    {jobId && !job && <p role="status">Đang tải lần đo…</p>}
    {job && <section className="visibility-card">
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
