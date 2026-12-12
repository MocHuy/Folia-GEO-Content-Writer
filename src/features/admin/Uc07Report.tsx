import { useMemo, useRef, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { PageHeading } from "../../components";
import { useAdminData } from "./useAdminData";
import type { BrandEvaluationStatus } from "./BrandModelEvaluation";
import { Badge, CaseDot, CaseTabs } from "./Uc01Report";
import { caseOf, formatNumber, formatRatio, formatSeconds, formatTime, trialLabel, type Status } from "./uc01-report-model";
import "./uc01-report.css";

export const uc07ReportHash = "admin/evaluations/UC-07/nghiem-thu";

const CASES = ["brand", "alias", "competitor-only", "negative", "restart-halfway", "retry-429"] as const;
const caseNames: Record<string, string> = {
  brand: "Nhắc thương hiệu", alias: "Bí danh, không dấu, lỗi gõ", "competitor-only": "Chỉ nhắc đối thủ",
  negative: "Sắc thái tiêu cực", "restart-halfway": "Ngắt và tiếp tục", "retry-429": "Lỗi 429 và timeout",
};
const shortCase: Record<string, string> = {
  brand: "Nhắc tên", alias: "Bí danh", "competitor-only": "Đối thủ", negative: "Tiêu cực", "restart-halfway": "Ngắt", "retry-429": "Lỗi 429",
};
const caseGoals: Record<string, string> = {
  brand: "Câu trả lời nhắc rõ thương hiệu: đếm đúng lượt nhắc và trích dẫn website.",
  alias: "Nhận tên viết tắt, không dấu và lỗi gõ nhẹ là cùng một thương hiệu.",
  "competitor-only": "Chỉ đối thủ được nhắc: lượt nhắc thương hiệu bằng 0, SoV tính đúng mẫu số.",
  negative: "Thương hiệu bị nhận xét tiêu cực: sắc thái phải là tiêu cực.",
  "restart-halfway": "Ngắt lần đo khoảng 50%, khởi động lại rồi tiếp tục; không gọi lại tác vụ đã xong.",
  "retry-429": "Gặp 429 hoặc timeout thì chờ rồi thử lại tối đa 3 lần; tác vụ khác vẫn chạy xong.",
};
const checkNames: Record<string, string> = {
  brand_count_correct: "Đếm đúng lượt nhắc", citation_correct: "Đếm đúng trích dẫn website", analysis_saved: "Lưu phân tích từng câu trả lời",
  alias_count_correct: "Nhận bí danh", no_diacritics_correct: "Nhận tên không dấu", typo_correct: "Nhận lỗi gõ",
  brand_count_zero: "Lượt nhắc thương hiệu bằng 0", sov_zero_or_undefined_correct: "SoV bằng 0 hoặc ghi không áp dụng",
  brand_sentiment_negative: "Sắc thái tiêu cực", interrupted_around_halfway: "Dừng quanh 50%", resumed_completed: "Tiếp tục đến hết",
  no_duplicate_completed_calls: "Không gọi lại tác vụ đã xong", snapshots_unchanged: "Nguồn không đổi sau khi khởi động lại",
  retries_bounded: "Thử lại tối đa 3 lần", backoff_recorded: "Có chờ tăng dần giữa các lần thử", other_tasks_completed: "Tác vụ khác vẫn xong",
};
const metricNames: Record<string, string> = {
  brand_mentions: "Lượt nhắc", citation: "Trích dẫn website", share_of_voice: "Tỷ trọng lượt nhắc (SoV)", sentiment: "Sắc thái", prominence: "Độ nổi bật",
};
const metricKeys = ["brand_mentions", "citation", "share_of_voice", "sentiment", "prominence"] as const;
const sentimentNames: Record<string, string> = { positive: "tích cực", neutral: "trung tính", negative: "tiêu cực" };
const originNames: Record<string, string> = {
  "self-authored-fixture": "nguồn tự soạn", web: "nguồn web", article_revision: "bài của tòa soạn", mini_web: "mini-web",
};
const jobStatus: Record<string, string> = {
  completed: "Hoàn tất", running: "Đang chạy", pending: "Đang chờ", paused: "Tạm dừng", failed: "Lỗi", stopped: "Đã dừng",
};

type RunCase = { case_id: string; passed: boolean; checks: Record<string, boolean>; failed_checks: string[]; formal_mini_web: boolean; controlled_faults: boolean };
type Run = {
  id: string; name: string; started_at: string; readable: boolean; cases?: RunCase[]; passed?: number; total?: number;
  formal_mini_web?: boolean; model?: string | null; tokens?: number | null; calls?: number; latency_ms_mean?: number | null;
};
type Stat = { n: number | null; missing: number | null; mean: number | null; std: number | null };
type Job = {
  id: string; newsroom: string | null; created_at: string | null; status: string; article_title: string | null; brand_name: string | null;
  topics: string[] | null; prompts: number; repeats: number; progress: { total: number; succeeded: number; failed: number; pending: number };
  model: string | null; retrieval_version: number | null; before_origins: Record<string, number>; calls: number; charged_tokens: number;
  stop_reason: string | null; repeat_metrics: Record<"before" | "after", Record<string, Stat>>; delta_metrics: Record<string, Stat>;
};
type Response = {
  repeat: number; text: string; mentions: { entity: string; start: number; end: number; quote: string; sentiment: string | null }[];
  citations: { title: string | null; url: string | null; quote: string; brand_domain: boolean }[];
  metrics: Record<string, number | null>; competitor_mentions: number | null; tokens: number | null;
};
type CaseDetail = RunCase & {
  available: boolean; question?: string; corpus_origin?: string; responses?: Response[];
  midpoint?: { total: number; succeeded: number } | null; progress?: { total: number; succeeded: number; failed: number } | null;
  attempts?: number; attempt_statuses?: Record<string, number>; provider_calls?: number | null; cache_hits?: number;
  max_attempts?: number; backoff_seconds?: number[]; errors?: string[];
};

function casesStatus(runs: Run[], ids: string[]): { latest: Status; passed: number; measured: number } {
  const rows = runs.map(run => ids.map(id => caseOf(run, id)).filter(Boolean) as RunCase[]).filter(list => list.length);
  const latest = rows[0];
  return {
    latest: !latest ? "none" : latest.every(row => row.passed) ? "pass" : "fail",
    passed: rows.filter(list => list.every(row => row.passed)).length, measured: rows.length,
  };
}
const decimal = (value: number | null | undefined, digits = 2) => value == null ? "Chưa có"
  : value.toLocaleString("vi-VN", { maximumFractionDigits: digits });
function stat(key: string, value?: Stat) {
  if (!value || value.mean == null) return "Chưa có";
  const unit = key === "share_of_voice" ? "%" : "";
  return `${decimal(value.mean)}${unit}${value.std != null ? ` ± ${decimal(value.std)}${unit}` : ""}`;
}

export function Uc07Report({ path = "", navigate }: { path?: string; navigate: (hash: string) => void }) {
  const runs = useAdminData<{ runs: Run[]; measurements: { jobs: Job[]; unreadable: number } }>("/admin/evaluations/uc07/runs");
  const status = useAdminData<BrandEvaluationStatus>("/admin/evaluations/brand-model");
  const [requestedRun, requestedCase] = path.split("/");
  const readable = useMemo(() => (runs.data?.runs || []).filter(run => run.readable), [runs.data]);
  const run = readable.find(item => item.id === requestedRun) || readable[0];
  const caseId = CASES.find(id => id === requestedCase) || run?.cases?.find(row => !row.passed)?.case_id || "brand";
  const jobs = runs.data?.measurements.jobs || [];
  const [jobId, setJobId] = useState<string>();
  const job = jobs.find(item => item.id === jobId) || jobs[0];
  const detailRef = useRef<HTMLElement>(null);
  const score = status.data?.report.uc07;
  const miniWeb = status.data?.report.mini_web;
  const mention = score?.metrics.mention?.accuracy ?? null;
  const graded = !!score && score.status === "measured" && score.submitted === score.total;
  const reviewed = score?.peer_review?.status === "approved" && !!score.peer_review.reviewer;
  const loading = runs.loading || status.loading;
  const completeJobs = jobs.filter(item => item.status === "completed" && item.repeats >= 3);
  const budgetStops = jobs.filter(item => item.stop_reason === "budget");
  const select = (runId: string, id: string, scroll = false) => {
    navigate(`${uc07ReportHash}/${runId}/${id}`);
    if (scroll) window.requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: "start", behavior: "smooth" }));
  };

  const detection = casesStatus(readable, ["brand", "alias"]);
  const metricsCases = casesStatus(readable, ["competitor-only", "negative"]);
  const restart = casesStatus(readable, ["restart-halfway"]);
  const retry = casesStatus(readable, ["retry-429"]);
  const rows: { id: string; title: string; rule: string; status: Status | "pending"; label?: string; note: string; across: string }[] = [
    { id: "engine", title: "Answer engine trên mini-web", rule: "LLM và truy hồi trên mini-web cố định; kho Trước chưa có bài, kho Sau thêm bài, cùng cấu hình.",
      status: miniWeb?.ready ? "pass" : "pending", label: miniWeb?.ready ? "Có gói mini-web" : "Chờ gói mini-web",
      note: miniWeb ? `${miniWeb.real}/40 trang thật, ${miniWeb.traps}/10 trang bẫy. Các lượt hiện có chạy trên nguồn kiểm soát.` : "Chưa đọc được trạng thái gói nguồn.",
      across: "Không áp dụng" },
    { id: "detect", title: "Nhận diện lượt nhắc", rule: "Đúng từ 90% trên 50 câu trả lời gán nhãn, gồm bí danh, không dấu, lỗi gõ nhẹ.",
      status: !graded || mention == null ? "none" : mention < 0.9 ? "fail" : reviewed ? "pass" : "pending",
      label: graded && mention != null ? `${formatRatio(mention)} trên 50 câu` : "Chưa chấm 50 câu",
      note: graded && mention != null && mention >= 0.9 && !reviewed ? "Vượt ngưỡng; nhãn chuẩn chưa được kiểm chéo độc lập." : "",
      across: detection.measured ? `Tình huống: ${detection.passed}/${detection.measured} lượt` : "Chưa có" },
    { id: "metrics", title: "Đủ 5 chỉ số Trước và Sau", rule: "Mỗi câu chạy ít nhất 3 lần mỗi kho; có trung bình và độ lệch chuẩn qua các lần.",
      status: !completeJobs.length ? (jobs.length ? "fail" : "none") : miniWeb?.ready ? "pass" : "pending",
      label: completeJobs.length ? `${completeJobs.length} lần đo đủ 3 lần chạy` : jobs.length ? "Chưa có lần đo hoàn tất" : "Chưa có lần đo",
      note: completeJobs.length && !miniWeb?.ready ? "Đo trên nguồn của tòa soạn, chưa trên mini-web." : "",
      across: metricsCases.measured ? `Tình huống: ${metricsCases.passed}/${metricsCases.measured} lượt` : "Chưa có" },
    { id: "resume", title: "Ngắt và tiếp tục", rule: "Ngắt khoảng 50% rồi chạy tiếp, 0 lời gọi trùng phần đã xong; có nhật ký cache.",
      status: restart.latest, note: "", across: restart.measured ? `${restart.passed}/${restart.measured} lượt` : "Chưa có" },
    { id: "budget", title: "Trần lời gọi và token", rule: "Chạm trần thì dừng và báo phần còn thiếu.",
      status: budgetStops.length ? "pass" : "pending", label: budgetStops.length ? `${budgetStops.length} lần đo dừng theo trần` : "Chỉ có test offline",
      note: budgetStops.length ? "" : "Test không gọi model kiểm chạm trần và tiếp tục; chưa có lần đo thật chạm trần.", across: "Không áp dụng" },
    { id: "retry", title: "Lỗi 429 và timeout", rule: "Chờ tăng dần, thử lại tối đa 3 lần; lỗi khác được ghi lại, không làm hỏng cả lô.",
      status: retry.latest, note: "Lỗi được tiêm có chủ đích, không phải provider tự phát.", across: retry.measured ? `${retry.passed}/${retry.measured} lượt` : "Chưa có" },
  ];

  return <section className="uc01-report" aria-label="Nghiệm thu UC-07">
    <PageHeading title="Nghiệm thu UC-07" />
    <div className="uc01-topline">
      <a className="editorial-reader-back" href="#admin/evaluations/UC-07"><ArrowLeft size={16} />Đánh giá UC</a>
      <p className="uc01-scope">UC-07 · Đo độ hiện diện trên AI trước và sau khi có bài. Tình huống chạy trên nguồn kiểm soát với thương hiệu hư cấu
        {run?.model ? `, model ${run.model}` : ""}; lỗi 429 được tiêm. Mở trang này không gọi model.</p>
      <div className="uc01-actions">
        <button type="button" className="icon-button" title="Tải lại" aria-label="Tải lại" disabled={loading}
          onClick={() => { runs.refresh(); status.refresh(); }}><RefreshCw size={16} /></button>
      </div>
    </div>
    {(runs.error || status.error) && <p className="error-inline" role="alert">{runs.error || status.error}</p>}
    {runs.loading && !runs.data && <p role="status" className="uc01-note">Đang tải các lượt đã lưu…</p>}

    <section className="uc01-block" aria-labelledby="uc07-criteria">
      <header className="uc01-block-head">
        <h2 id="uc07-criteria">Tiêu chí của đề bài</h2>
        <span>{run ? `Tình huống theo ${runLabel(run)}` : "Chưa có lượt tình huống"}</span>
      </header>
      <div className="table-scroll"><table className="uc01-table uc01-criteria">
        <thead><tr><th scope="col">Tiêu chí</th><th scope="col">Yêu cầu</th><th scope="col">Hiện trạng</th><th scope="col" className="num">Qua các lượt</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.id}>
          <th scope="row">{row.title}</th><td>{row.rule}</td>
          <td><Badge status={row.status}>{row.label}</Badge>{row.note && <small>{row.note}</small>}</td>
          <td className="num">{row.across}</td>
        </tr>)}</tbody>
      </table></div>
    </section>

    {!!readable.length && <section className="uc01-block" aria-labelledby="uc07-runs">
      <header className="uc01-block-head">
        <h2 id="uc07-runs">Sáu tình huống</h2>
        <span>{readable.reduce((sum, item) => sum + (item.passed || 0), 0)}/{readable.reduce((sum, item) => sum + (item.total || 0), 0)} tình huống đạt qua {readable.length} lượt</span>
      </header>
      <div className="table-scroll"><table className="uc01-table uc01-runs">
        <thead><tr>
          <th scope="col">Lượt</th>
          {CASES.map(id => <th scope="col" key={id} className="dot-col" title={caseNames[id]}>{shortCase[id]}</th>)}
          <th scope="col" className="num">Đạt</th><th scope="col" className="num">Token</th><th scope="col" className="num">Lượt gọi</th>
          <th scope="col" className="num">Độ trễ TB</th><th scope="col" className="num">Chi phí</th>
        </tr></thead>
        <tbody>{readable.map(item => <tr key={item.id} data-selected={item.id === run?.id || undefined}>
          <th scope="row"><button type="button" className="uc01-run-link" aria-pressed={item.id === run?.id}
            onClick={() => select(item.id, item.cases?.find(row => !row.passed)?.case_id || "brand")}>{runLabel(item)}</button>
            <small>{item.formal_mini_web ? "Mini-web nghiệm thu" : "Nguồn kiểm soát"}</small></th>
          {CASES.map(id => <td key={id} className="dot-col"><CaseDot row={caseOf(item, id)} label={caseNames[id]} title={caseNames[id]}
            selected={item.id === run?.id && id === caseId} onClick={() => select(item.id, id, true)} /></td>)}
          <td className="num"><strong>{item.passed}/{item.total}</strong></td>
          <td className="num">{formatNumber(item.tokens)}</td><td className="num">{formatNumber(item.calls)}</td>
          <td className="num">{formatSeconds(item.latency_ms_mean)}</td>
          <td className="num muted" title="Chưa cấu hình đơn giá model nên chưa quy đổi token ra tiền.">Chưa có</td>
        </tr>)}</tbody>
      </table></div>
      <p className="uc01-footnote">Chi phí: chưa cấu hình đơn giá model nên chưa quy đổi. Lượt chạy từ terminal bằng <code>backend.brand_scenario_trial --suite uc07</code>; trang này không có nút chạy tình huống.</p>
    </section>}

    {run && <section className="uc01-block" ref={detailRef} aria-labelledby="uc07-case">
      <header className="uc01-block-head">
        <h2 id="uc07-case">Chi tiết tình huống</h2>
        <span>{runLabel(run)}</span>
      </header>
      <CaseTabs run={run} cases={CASES} names={caseNames} selected={caseId} onSelect={id => select(run.id, id)} />
      <ScenarioCase key={`${run.id}/${caseId}`} runId={run.id} caseId={caseId} />
    </section>}

    <section className="uc01-block" aria-labelledby="uc07-measure">
      <header className="uc01-block-head">
        <h2 id="uc07-measure">Lần đo Trước và Sau</h2>
        <span>{jobs.length ? `${jobs.length} lần đo trong các tòa soạn` : "Chưa có lần đo"}</span>
      </header>
      {runs.data && !jobs.length && <p className="uc01-note">Chưa có lần đo nào trong các tòa soạn trên máy này. Lần đo chạy trong tòa soạn ở Thương hiệu và AI, mục Đo độ hiện diện; trang này chỉ đọc kết quả.</p>}
      {!!runs.data?.measurements.unreadable && <p className="uc01-note" data-tone="warning">{runs.data.measurements.unreadable} lần đo không đọc được.</p>}
      {!!jobs.length && <div className="table-scroll"><table className="uc01-table uc01-runs">
        <thead><tr><th scope="col">Lần đo</th><th scope="col">Bài và thương hiệu</th><th scope="col" className="num">Câu × lần</th>
          <th scope="col">Trạng thái</th><th scope="col">Kho Trước</th><th scope="col" className="num">Token</th></tr></thead>
        <tbody>{jobs.map(item => <tr key={item.id} data-selected={item.id === job?.id || undefined}>
          <th scope="row"><button type="button" className="uc01-run-link" aria-pressed={item.id === job?.id} onClick={() => setJobId(item.id)}>
            {item.created_at ? formatTime(item.created_at) : item.id.slice(0, 8)}</button><small>{item.newsroom || "Tòa soạn"}</small></th>
          <td>{item.article_title || "Chưa có"}<small>{item.brand_name || ""}</small></td>
          <td className="num">{item.prompts} × {item.repeats}</td>
          <td><Badge status={item.status === "completed" ? "pass" : item.status === "failed" ? "fail" : "pending"}>{jobStatus[item.status] || item.status}</Badge>
            <small>{item.progress.succeeded}/{item.progress.total} tác vụ{item.stop_reason === "budget" ? " · dừng theo trần" : ""}</small></td>
          <td>{Object.entries(item.before_origins).map(([key, count]) => `${count} ${originNames[key] || key}`).join(", ") || "Chưa có"}</td>
          <td className="num">{formatNumber(item.charged_tokens)}</td>
        </tr>)}</tbody>
      </table></div>}
      {job && <div className="table-scroll"><table className="uc01-table uc01-matrix">
        <caption>Trung bình ± độ lệch chuẩn qua các lần chạy, {job.prompts} câu × {job.repeats} lần mỗi kho. Chênh lệch là Sau trừ Trước trên cùng câu, cùng lần.</caption>
        <thead><tr><th scope="col">Chỉ số</th><th scope="col" className="num">Trước</th><th scope="col" className="num">Sau</th>
          <th scope="col" className="num">Chênh lệch</th><th scope="col" className="num">Số cặp</th></tr></thead>
        <tbody>{metricKeys.map(key => <tr key={key}>
          <th scope="row">{metricNames[key]}</th>
          <td className="num">{stat(key, job.repeat_metrics.before?.[key])}</td>
          <td className="num">{stat(key, job.repeat_metrics.after?.[key])}</td>
          <td className="num">{stat(key, job.delta_metrics[key])}</td>
          <td className="num">{job.delta_metrics[key]?.n ?? "Chưa có"}</td>
        </tr>)}</tbody>
      </table></div>}
    </section>

    {score && <section className="uc01-block" aria-labelledby="uc07-fifty">
      <header className="uc01-block-head">
        <h2 id="uc07-fifty">50 câu trả lời gán nhãn</h2>
        <span>{score.recording.recorded_at ? `Chấm ngày ${formatTime(score.recording.recorded_at)}` : "Chưa chấm"}
          {score.recording.model ? ` · ${score.recording.model}` : ""}{score.measurement_kind === "stub" ? " · client giả lập" : ""}</span>
      </header>
      <dl className="uc01-intent-figures uc07-figures">
        {(["mention", "citation", "sentiment"] as const).map(key => <div key={key}>
          <dt>{key === "mention" ? "Lượt nhắc" : key === "citation" ? "Trích dẫn" : "Sắc thái"}</dt>
          <dd className="uc01-figure">{formatRatio(score.metrics[key]?.accuracy ?? null)}</dd>
          <dd>{score.metrics[key]?.correct ?? 0}/{score.total} câu khớp{key === "mention" ? " · ngưỡng 90%" : ""}</dd>
        </div>)}
        <div><dt>Nhãn chuẩn</dt><dd>{reviewed ? <Badge status="pass">Đã kiểm chéo bởi {score.peer_review.reviewer}</Badge> : <Badge status="pending">Chưa kiểm chéo độc lập</Badge>}</dd>
          <dd>Bộ câu trả lời hư cấu, nhãn có AI hỗ trợ soạn; chưa phải câu trả lời thu từ mini-web.</dd></div>
      </dl>
      <Mismatches cases={score.cases} />
      {status.data?.outdated?.visibility && <p className="uc01-note" data-tone="warning">Lần chấm này dùng bộ phân tích cũ; chấm lại để đo bộ phân tích hiện tại.</p>}
      <p><a className="button button-secondary" href="#admin/evaluations/UC-07/doi-chieu">Chấm lại hoặc đối chiếu từng câu</a></p>
    </section>}
  </section>;
}

const runLabel = (run: Run) => trialLabel(run.name, "uc07");

function Mismatches({ cases }: { cases: BrandEvaluationStatus["report"]["uc07"]["cases"] }) {
  const wrong = cases.filter(row => row.checks && Object.values(row.checks).some(ok => !ok));
  if (!wrong.length) return null;
  const names: Record<string, string> = { mention: "lượt nhắc", citation: "trích dẫn", sentiment: "sắc thái" };
  return <div className="uc07-mismatch">
    <h3>Câu lệch nhãn · {wrong.length}</h3>
    <ul>{wrong.map(row => {
      const expected = row.expected as Record<string, unknown> | undefined;
      const predicted = row.predicted as Record<string, unknown> | undefined;
      return <li key={row.case_id}><a href={`#admin/evaluations/UC-07/doi-chieu/${row.case_id}`}>{row.case_id}</a>
        <q>{row.text}</q>
        <small>{Object.entries(row.checks || {}).filter(([, ok]) => !ok).map(([key]) => {
          const field = key === "mention" ? "mention_count" : key === "citation" ? "citation_count" : "sentiment";
          const show = (value: unknown) => value == null ? "không áp dụng" : sentimentNames[String(value)] || String(value);
          return `Lệch ${names[key] || key}: nhãn ${show(expected?.[field])}, AI ${show(predicted?.[field])}`;
        }).join("; ")}</small></li>;
    })}</ul>
  </div>;
}

function Marked({ text, mentions }: { text: string; mentions: Response["mentions"] }) {
  const pieces: React.ReactNode[] = [];
  let offset = 0;
  for (const span of [...mentions].sort((a, b) => a.start - b.start)) {
    if (span.start < offset || span.end > text.length) continue;
    pieces.push(text.slice(offset, span.start));
    pieces.push(<mark key={span.start} data-entity={span.entity === "brand" ? "brand" : "competitor"}
      title={`${span.entity === "brand" ? "Thương hiệu" : "Đối thủ"}${span.sentiment ? `, ${sentimentNames[span.sentiment] || span.sentiment}` : ""}`}>{text.slice(span.start, span.end)}</mark>);
    offset = span.end;
  }
  pieces.push(text.slice(offset));
  return <>{pieces}</>;
}

function ScenarioCase({ runId, caseId }: { runId: string; caseId: string }) {
  const { data, error, loading } = useAdminData<{ cases: CaseDetail[] }>(`/admin/evaluations/uc07/runs/${encodeURIComponent(runId)}`);
  const detail = data?.cases.find(item => item.case_id === caseId);
  if (error) return <p className="error-inline" role="alert">{error}</p>;
  if (loading && !data) return <p className="uc01-note" role="status">Đang tải chi tiết…</p>;
  if (!detail?.available) return <p className="uc01-note">Lượt này chưa có kết quả cho {caseNames[caseId]}.</p>;
  const checks = <ul className="uc01-checks">{Object.entries(detail.checks).map(([key, ok]) => <li key={key}>
    <Badge status={ok ? "pass" : "fail"}>{checkNames[key] || key}</Badge></li>)}</ul>;
  return <div className="uc01-case">
    <div className="uc01-case-summary">
      <Badge status={detail.passed ? "pass" : "fail"} />
      <p>{caseGoals[caseId]}{detail.formal_mini_web ? "" : " Chạy trên nguồn kiểm soát, không phải mini-web nghiệm thu."}</p>
    </div>
    {detail.responses ? <div className="uc01-case-grid">
      <div><h3>Kiểm tra</h3>{checks}
        <h3>Câu hỏi</h3><p className="uc07-question">{detail.question}</p></div>
      <div><h3>Câu trả lời · {detail.responses.length} lần chạy</h3>
        <p className="brand-case-legend"><span><i data-entity="brand" />Thương hiệu</span><span><i data-entity="competitor" />Đối thủ</span></p>
        <ol className="uc07-responses">{detail.responses.map(row => <li key={row.repeat}>
          <p className="uc07-answer brand-case-text"><Marked text={row.text} mentions={row.mentions} /></p>
          <dl className="uc01-case-metrics">
            <div><dt>Lượt nhắc</dt><dd>{decimal(row.metrics.brand_mentions)}</dd></div>
            <div><dt>Đối thủ</dt><dd>{row.competitor_mentions ?? "Chưa có"}</dd></div>
            <div><dt>Trích dẫn</dt><dd>{decimal(row.metrics.citation)}</dd></div>
            <div><dt>SoV</dt><dd>{row.metrics.share_of_voice == null ? "Không áp dụng" : `${decimal(row.metrics.share_of_voice)}%`}</dd></div>
            <div><dt>Sắc thái</dt><dd>{row.metrics.sentiment == null ? "Không áp dụng" : decimal(row.metrics.sentiment)}</dd></div>
            <div><dt>Nổi bật</dt><dd>{decimal(row.metrics.prominence)}</dd></div>
          </dl>
          {!!row.citations.length && <p className="uc07-citations">Nguồn được trích: {row.citations.map(c => `${c.title || "Không tên"}${c.brand_domain ? " (website thương hiệu)" : ""}`).join("; ")}</p>}
        </li>)}</ol>
      </div>
    </div> : <div className="uc01-case-grid">
      <div><h3>Kiểm tra</h3>{checks}</div>
      <div><h3>Diễn biến</h3>
        <dl className="uc01-profile">
          {detail.midpoint && <div><dt>Lúc ngắt</dt><dd>{detail.midpoint.succeeded}/{detail.midpoint.total} tác vụ đã xong</dd></div>}
          {detail.progress && <div><dt>Kết thúc</dt><dd>{detail.progress.succeeded}/{detail.progress.total} tác vụ thành công, {detail.progress.failed} lỗi</dd></div>}
          <div><dt>Lần gọi</dt><dd>{detail.attempts ?? 0} lần gọi model{detail.attempt_statuses?.failed ? `, ${detail.attempt_statuses.failed} lần lỗi` : ""}; {detail.cache_hits ?? 0} lần dùng cache</dd></div>
          {!!detail.max_attempts && <div><dt>Nhiều lần thử nhất</dt><dd>{detail.max_attempts} lần cho một tác vụ</dd></div>}
          {!!detail.backoff_seconds?.length && <div><dt>Chờ giữa các lần</dt><dd>{detail.backoff_seconds.map(value => `${decimal(value, 1)} giây`).join(", ")}</dd></div>}
          {!!detail.errors?.length && <div><dt>Lỗi gặp phải</dt><dd>{detail.errors.map(code => code === "rate_limit" ? "429 quá giới hạn" : code === "timeout_read" ? "hết thời gian chờ" : code).join(", ")}</dd></div>}
          {detail.controlled_faults && <div><dt>Nguồn lỗi</dt><dd>Lỗi được tiêm có chủ đích để kiểm thử</dd></div>}
        </dl>
      </div>
    </div>}
  </div>;
}

/** Tóm tắt trong khung bên của danh sách UC; số liệu đầy đủ nằm ở trang nghiệm thu. */
export function Uc07Summary({ mentionAccuracy, submitted }: { mentionAccuracy: number | null; submitted: number }) {
  const { data, error, loading } = useAdminData<{ runs: Run[]; measurements: { jobs: Job[] } }>("/admin/evaluations/uc07/runs");
  const latest = (data?.runs || []).find(run => run.readable);
  return <div className="uc01-summary">
    {error && <p className="error-inline" role="alert">{error}</p>}
    {loading && !data && <p className="uc01-note" role="status">Đang tải…</p>}
    <dl>
      <div><dt>Sáu tình huống</dt><dd>{latest ? <><strong>{latest.passed}/{latest.total}</strong> đạt · {runLabel(latest)} · nguồn kiểm soát</> : "Chưa có lượt"}</dd></div>
      <div><dt>Lần đo Trước và Sau</dt><dd>{data ? `${data.measurements.jobs.length} lần đo` : "Chưa có"}</dd></div>
      <div><dt>50 câu trả lời</dt><dd>{submitted ? `Lượt nhắc ${formatRatio(mentionAccuracy)} · ngưỡng 90%` : "Chưa chấm"}</dd></div>
    </dl>
    <p><a className="button button-primary" href={`#${uc07ReportHash}`}>Mở trang nghiệm thu</a></p>
  </div>;
}
