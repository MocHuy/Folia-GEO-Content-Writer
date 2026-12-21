import { useEffect, useMemo, useRef, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";
import type { BrandEvaluationStatus } from "./BrandModelEvaluation";
import { Acceptance, Badge, CaseDot, Fold, OpenRow, Progress, Row, Rows, RunDialog, RunPicker, type RowContent } from "./Acceptance";
import { caseOf, caseStatus, failedNote, formatNumber, formatRatio, formatSeconds, formatTime, tokenEstimate, type Status } from "./uc01-report-model";

export const uc07ReportHash = "admin/evaluations/UC-07/nghiem-thu";
const TOKEN_CAP = 400000;

const CASES = ["brand", "alias", "competitor-only", "negative", "restart-halfway", "retry-429"] as const;
const caseNames: Record<string, string> = {
  brand: "Câu trả lời nhắc rõ thương hiệu", alias: "Nhắc bằng alias hoặc viết không dấu", "competitor-only": "Chỉ nhắc đối thủ",
  negative: "Nhắc thương hiệu với sắc thái tiêu cực", "restart-halfway": "Batch bị ngắt giữa chừng rồi resume", "retry-429": "API trả lỗi 429",
};
const shortCase: Record<string, string> = {
  brand: "Nhắc tên", alias: "Bí danh", "competitor-only": "Đối thủ", negative: "Tiêu cực", "restart-halfway": "Ngắt", "retry-429": "Lỗi 429",
};
const caseGoals: Record<string, string> = {
  brand: "Đếm đúng lượt nhắc và trích dẫn website",
  alias: "Nhận tên viết tắt, không dấu và lỗi gõ nhẹ là cùng một thương hiệu",
  "competitor-only": "Lượt nhắc thương hiệu bằng 0, tỷ trọng tính đúng",
  negative: "Thương hiệu bị chê thì sắc thái phải là tiêu cực",
  "restart-halfway": "Dừng quanh 50%, chạy tiếp không gọi lại phần đã xong",
  "retry-429": "Chờ rồi thử lại tối đa 3 lần, phần khác vẫn chạy xong",
};
const checkNames: Record<string, string> = {
  brand_count_correct: "Đếm đúng lượt nhắc", citation_correct: "Đếm đúng trích dẫn website", analysis_saved: "Lưu phân tích từng câu trả lời",
  alias_count_correct: "Nhận bí danh", no_diacritics_correct: "Nhận tên không dấu", typo_correct: "Nhận lỗi gõ",
  brand_count_zero: "Lượt nhắc thương hiệu bằng 0", sov_zero_or_undefined_correct: "Tỷ trọng bằng 0 hoặc không áp dụng",
  brand_sentiment_negative: "Sắc thái tiêu cực", interrupted_around_halfway: "Dừng quanh 50%", resumed_completed: "Tiếp tục đến hết",
  no_duplicate_completed_calls: "Không gọi lại phần đã xong", snapshots_unchanged: "Nguồn không đổi sau khi khởi động lại",
  retries_bounded: "Thử lại tối đa 3 lần", backoff_recorded: "Chờ tăng dần giữa các lần thử", other_tasks_completed: "Phần khác vẫn xong",
};
const metricNames: Record<string, string> = {
  brand_mentions: "Lượt nhắc thương hiệu", citation: "Trích dẫn website", share_of_voice: "Tỷ trọng lượt nhắc (SoV)", sentiment: "Sắc thái", prominence: "Độ nổi bật",
};
const metricKeys = ["brand_mentions", "citation", "share_of_voice", "sentiment", "prominence"] as const;
const sentimentNames: Record<string, string> = { positive: "tích cực", neutral: "trung tính", negative: "tiêu cực" };
const originNames: Record<string, string> = {
  "self-authored-fixture": "trang tự soạn", web: "trang web", article_revision: "bài của tòa soạn", mini_web: "trang mini-web",
};
const jobStatus: Record<string, string> = { completed: "hoàn tất", running: "đang chạy", pending: "đang chờ", partial: "chưa xong", failed: "lỗi" };

type RunCase = { case_id: string; passed: boolean; checks: Record<string, boolean>; failed_checks: string[]; formal_mini_web: boolean; controlled_faults: boolean };
type Run = {
  id: string; source: "trial" | "web"; name: string; started_at: string; readable: boolean; cases?: RunCase[]; passed?: number; total?: number;
  formal_mini_web?: boolean; model?: string | null; tokens?: number | null; calls?: number; latency_ms_mean?: number | null; latency_ms_total?: number;
  /** Chạy bằng đúng bản lời dặn và cách tìm nguồn đang dùng. */
  current_setup?: boolean;
};
type Stat = { n: number | null; missing: number | null; mean: number | null; std: number | null };
type Job = {
  id: string; newsroom: string | null; created_at: string | null; status: string; article_title: string | null; brand_name: string | null;
  prompts: number; repeats: number; progress: { total: number; succeeded: number; failed: number; pending: number };
  before_origins: Record<string, number>; charged_tokens: number;
  stop_reason: string | null; repeat_metrics: Record<"before" | "after", Record<string, Stat>>; delta_metrics: Record<string, Stat>;
};
type Measured = { jobs: Job[]; unreadable: number };
type Response = {
  repeat: number; text: string; mentions: { entity: string; start: number; end: number; quote: string; sentiment: string | null }[];
  citations: { title: string | null; url: string | null; quote: string; brand_domain: boolean }[];
  metrics: Record<string, number | null>; competitor_mentions: number | null; tokens: number | null;
};
type CaseDetail = RunCase & {
  available: boolean; question?: string; corpus_origin?: string; responses?: Response[];
  midpoint?: { total: number; succeeded: number } | null; progress?: { total: number; succeeded: number; failed: number } | null;
  attempts?: number; attempt_statuses?: Record<string, number>; cache_hits?: number; max_attempts?: number; backoff_seconds?: number[]; errors?: string[];
};

/** Các tình huống của một tiêu chí: kết quả ở lượt đang xem và số lượt đạt đủ. */
function across(runs: Run[], run: Run | undefined, ids: string[]): Pick<RowContent, "status" | "bar" | "count" | "unit"> {
  const sets = runs.map(item => ids.map(id => caseOf(item, id)).filter(Boolean) as RunCase[]).filter(list => list.length);
  const passed = sets.filter(list => list.every(row => row.passed)).length;
  const shown = run ? ids.map(id => caseOf(run, id)).filter(Boolean) as RunCase[] : [];
  const status: Status = !shown.length ? "none" : shown.every(row => row.passed) ? "pass" : "fail";
  return { status, bar: sets.length ? [passed, sets.length] : null, count: sets.length ? `${passed}/${sets.length}` : undefined, unit: "lượt" };
}
const decimal = (value: number | null | undefined, digits = 2) => value == null ? "Chưa có"
  : value.toLocaleString("vi-VN", { maximumFractionDigits: digits }).replace(/^-0$/, "0");
const runLabel = (run: Run) => `${formatTime(run.started_at)}${run.formal_mini_web ? "" : ", nguồn kiểm soát"}`;

export function Uc07Report({ path = "", navigate }: { path?: string; navigate: (hash: string) => void }) {
  const runs = useAdminData<{ runs: Run[] }>("/admin/evaluations/uc07/runs");
  const measurements = useAdminData<Measured>("/admin/evaluations/uc07/measurements");
  const status = useAdminData<BrandEvaluationStatus>("/admin/evaluations/brand-model");
  const [requestedRun, requestedCase] = path.split("/");
  const readable = useMemo(() => (runs.data?.runs || []).filter(run => run.readable), [runs.data]);
  const run = readable.find(item => item.id === requestedRun) || readable[0];
  const caseId = CASES.find(id => id === requestedCase);
  const [tab, setTab] = useState("cases");
  const [dialog, setDialog] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const campaign = status.data?.uc07_campaign;
  const busy = !!status.data?.progress;
  const running = status.data?.progress?.suite === "uc07" || campaign?.state === "running";
  const refreshStatus = status.refresh;
  const refreshRuns = runs.refresh;
  const loadingRuns = !runs.data && !runs.error;
  const loadingJobs = !measurements.data && !measurements.error;
  const loadingStatus = !status.data && !status.error;
  const wasRunning = useRef(false);

  useEffect(() => {
    if (!running) return;
    const timer = window.setTimeout(refreshStatus, 3000);
    return () => window.clearTimeout(timer);
  }, [running, status.data, refreshStatus]);
  useEffect(() => {
    if (wasRunning.current && !running) refreshRuns();
    wasRunning.current = running;
  }, [running, refreshRuns]);

  const open = (runId: string, id?: string) => navigate(`${uc07ReportHash}/${runId}${id ? `/${id}` : ""}`);
  async function start() {
    setStarting(true);
    setStartError("");
    try {
      await post("/admin/evaluations/brand-model/uc07", { confirm_provider: true, token_budget: TOKEN_CAP });
      setDialog(false);
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt nghiệm thu.");
    } finally {
      setStarting(false);
      refreshStatus();
    }
  }

  const jobs = measurements.data?.jobs || [];
  const score = status.data?.report.uc07;
  const miniWeb = status.data?.report.mini_web;
  const mention = score?.metrics.mention;
  const graded = !!score && score.status === "measured" && score.submitted === score.total && mention?.accuracy != null;
  const reviewed = score?.peer_review?.status === "approved" && !!score.peer_review.reviewer;
  const complete = jobs.filter(item => item.status === "completed" && item.repeats >= 3);
  const onMiniWeb = complete.filter(item => (item.before_origins.mini_web ?? 0) > 0);
  const stopped = jobs.filter(item => item.stop_reason === "budget").length;
  const scenario = (ids: string[]) => loadingRuns ? { status: "loading" as const } : across(readable, run, ids);
  const rows: RowContent[] = [
    { index: 1, title: "Nhận diện lượt nhắc", detail: "Đúng từ 90% so với nhãn tay trên 50 câu, kể cả viết tắt, không dấu, sai chính tả nhẹ", status: loadingStatus ? "loading" : !graded ? "none" : mention!.accuracy! < 0.9 ? "fail" : reviewed ? "pass" : "pending", label: graded && mention!.accuracy! >= 0.9 && !reviewed ? "Chờ kiểm chéo" : undefined,
      bar: graded ? [mention!.correct, score.total] : null, count: graded ? `${mention!.correct}/${score.total}` : undefined, unit: "câu",
      note: graded && mention!.accuracy! >= 0.9 && !reviewed ? "Vượt ngưỡng, nhãn chuẩn chưa được kiểm chéo." : undefined },
    { index: 2, title: "Báo cáo Trước và Sau đủ 5 chỉ số", detail: "Có trung bình và độ lệch chuẩn, mỗi câu từ 3 lượt, đo trên mini-web", status: loadingJobs || loadingStatus ? "loading" : miniWeb?.ready && onMiniWeb.length ? "pass" : complete.length ? "pending" : jobs.length ? "fail" : "none",
      count: complete.length ? String(complete.length) : undefined, unit: "lần đo",
      note: miniWeb && !miniWeb.ready ? `Gói mini-web có ${miniWeb.real} trang thật, ${miniWeb.traps} trang bẫy, cần 40 và 10.` : complete.length && !onMiniWeb.length ? "Mới đo trên nguồn của tòa soạn." : undefined },
    { index: 3, title: "Resume", detail: "Ngắt ở khoảng 50%, chạy lại thì 0 lời gọi trùng với phần đã xong", ...scenario(["restart-halfway"]) },
    { index: 4, title: "Trần ngân sách", detail: "Chạm trần lời gọi hoặc token thì dừng và báo phần còn thiếu", status: loadingJobs ? "loading" : stopped ? "pass" : "pending",
      count: stopped ? String(stopped) : undefined, unit: "lần dừng", note: stopped || loadingJobs ? undefined : "Mới kiểm bằng test, chưa có lần đo thật chạm trần." },
    { index: 5, title: "Lỗi API 429, timeout", detail: "Thử lại có chờ tăng dần, tối đa 3 lần, không hỏng cả batch. Lỗi được tiêm có chủ đích", ...scenario(["retry-429"]) },
  ];

  const cases: RowContent[] = CASES.map((id, position) => ({ index: position + 1, title: caseNames[id], detail: caseGoals[id],
    ...scenario([id]), note: failedNote(run && caseOf(run, id), checkNames) }));

  const tabs = [
    { id: "cases", name: "Eval case", content: run ? <div className="acc-part">
      <Cases run={run} rows={cases} caseId={caseId} onOpen={id => open(run.id, id)} />
      <p className="acc-part-foot">Bấm một dòng để xem câu hỏi, câu trả lời và từng kiểm tra. Nhãn bên phải là của lượt đang xem, số đếm tính trên {readable.length} lượt đã lưu.</p>
    </div> : <p className="acc-note">{loadingRuns ? "Đang tải các lượt đã lưu…" : "Chưa có lượt nào."}</p> },
    { id: "criteria", name: "Tiêu chí chấp nhận", content: <Rows label="Tiêu chí của đề bài">{rows.map(row => <Row key={row.title} {...row} />)}</Rows> },
    { id: "runs", name: "Các lượt", content: loadingRuns ? <p className="acc-note">Đang tải các lượt đã lưu…</p> : <Runs runs={readable} selected={run?.id} onRun={id => open(id)} onCase={(id, name) => { open(id, name); setTab("cases"); }} /> },
    { id: "measure", name: "Trước và Sau", content: loadingJobs ? <p className="acc-note">Đang tải các lần đo…</p> : <Measurements jobs={jobs} preferred={onMiniWeb[0] || complete[0] || jobs[0]} unreadable={measurements.data?.unreadable || 0} /> },
    { id: "labels", name: "50 câu có nhãn", content: <LabelPart status={status.data} /> },
  ];
  return <Acceptance uc="UC-07" cases={cases} criteria={rows} tabs={tabs} tab={tab} onTab={setTab} loading={runs.loading || measurements.loading || status.loading}
    onRefresh={() => { runs.refresh(); measurements.refresh(); status.refresh(); }} onRun={() => { setStartError(""); setDialog(true); }}
    running={running || busy} canRun={!!status.data && !status.data.unavailable}
    meta={run ? <><span>Thương hiệu hư cấu trên {run.formal_mini_web ? "mini-web nghiệm thu" : "nguồn kiểm soát"}</span><span>{formatNumber(run.tokens)} token</span></>
      : !loadingRuns && <span>Chưa có lượt nghiệm thu</span>}
    picker={run && <RunPicker value={run.id} options={readable.map(item => ({ id: item.id, label: runLabel(item) }))} onChange={id => open(id)} />}
    notices={<>
      {status.data?.unavailable && <p className="acc-note" role="status">{status.data.unavailable} Vẫn xem được các lượt đã lưu.</p>}
      {running && campaign && <Progress text={campaign.phase === "labels" ? `Đang chấm 50 câu có nhãn, xong ${campaign.labels_completed}/50` : `Đang chạy eval case ${Math.min(campaign.scenarios_completed + 1, 6)}/6`}
        value={campaign.scenarios_completed * 10 + campaign.labels_completed} max={110} charged={campaign.charged_tokens} cap={campaign.token_budget} />}
      {campaign?.state === "interrupted" && !running && <p className="acc-note" data-tone="warning" role="status">
        Lượt chạy gần nhất từ trang này bị dừng vì {campaign.error === "token_budget_exhausted" ? "chạm trần token" : "gặp lỗi giữa chừng"}. Phần chưa xong không tính đạt hoặc trượt.</p>}
      {run && run.current_setup === false && !running && <p className="acc-note" data-tone="warning">Lượt đang xem chạy trước khi đổi lời dặn AI hoặc cách tìm nguồn. {readable.some(item => item.current_setup) ? "Chọn lượt mới hơn để xem bản hiện tại." : "Chạy lượt mới để kiểm bản hiện tại."}</p>}
      {(runs.error || measurements.error || status.error) && <p className="error-inline" role="alert">{runs.error || measurements.error || status.error}</p>}
    </>}>
    <RunDialog open={dialog} onOpenChange={setDialog} uc="UC-07" content="Sáu eval case trên mini-web, rồi 50 câu trả lời có nhãn qua agent phân tích. Không chạy lại lần đo Trước và Sau của tòa soạn"
      missing="Các lượt cũ chưa gồm 50 câu có nhãn" estimate={tokenEstimate(readable.filter(item => item.formal_mini_web), CASES.length)} cap={TOKEN_CAP} model={status.data?.model || null}
      busy={starting} error={startError} onConfirm={() => void start()} />
  </Acceptance>;
}

function Cases({ run, rows, caseId, onOpen }: { run: Run; rows: RowContent[]; caseId?: string; onOpen: (id?: string) => void }) {
  return <Rows label="Eval case của đề bài">{CASES.map((id, position) => <OpenRow key={id} {...rows[position]}
    open={caseId === id} onToggle={() => onOpen(caseId === id ? undefined : id)}>
    <ScenarioCase key={`${run.id}/${id}`} runId={run.id} caseId={id} />
  </OpenRow>)}</Rows>;
}

function Runs({ runs, selected, onRun, onCase }: { runs: Run[]; selected?: string; onRun: (id: string) => void; onCase: (id: string, name: string) => void }) {
  if (!runs.length) return <p className="acc-note">Chưa có lượt nghiệm thu nào.</p>;
  return <div className="acc-part">
    <div className="table-scroll"><table className="acc-table">
      <thead><tr><th scope="col">Lượt</th>{CASES.map((id, position) => <th scope="col" key={id} className="dot">{position + 1}. {shortCase[id]}</th>)}
        <th scope="col" className="num">Đạt</th><th scope="col" className="num">Token</th><th scope="col" className="num">Lượt gọi</th><th scope="col" className="num">Mỗi lượt gọi</th></tr></thead>
      <tbody>{runs.map(item => <tr key={item.id} data-selected={item.id === selected || undefined}>
        <th scope="row"><button type="button" className="acc-run-link" aria-pressed={item.id === selected} onClick={() => onRun(item.id)}>{runLabel(item)}</button></th>
        {CASES.map(id => <td key={id} className="dot"><CaseDot name={caseNames[id]} passed={caseOf(item, id)?.passed} onClick={() => onCase(item.id, id)} /></td>)}
        <td className="num"><strong>{item.passed}/{item.total}</strong></td><td className="num">{formatNumber(item.tokens)}</td>
        <td className="num">{formatNumber(item.calls)}</td><td className="num">{formatSeconds(item.latency_ms_mean)}</td>
      </tr>)}</tbody>
    </table></div>
    <p className="acc-part-foot">Bấm một chấm để mở eval case. Chưa nhập đơn giá model nên chưa đổi token ra tiền.</p>
  </div>;
}

/** Cùng cách vẽ với trang đo của tòa soạn: số đếm so với bên lớn hơn, chỉ số còn lại theo thang cố định. */
function share(key: string, value: number | null, peak: number) {
  if (value == null) return 0;
  const part = key === "share_of_voice" ? value / 100 : key === "sentiment" ? (value + 1) / 2 : key === "prominence" ? value : peak ? value / peak : 0;
  return 100 * Math.max(0, Math.min(1, part));
}

function Measurements({ jobs, preferred, unreadable }: { jobs: Job[]; preferred?: Job; unreadable: number }) {
  const [jobId, setJobId] = useState<string>();
  const job = jobs.find(item => item.id === jobId) || preferred;
  if (!job) return <p className="acc-note">Chưa có lần đo. Mở một tòa soạn, vào mục Đo độ hiện diện để đo.</p>;
  const origins = Object.entries(job.before_origins).map(([key, count]) => `${count} ${originNames[key] || key}`).join(", ");
  return <div className="acc-part">
    <div className="acc-part-head">
      <label><span>Lần đo</span><select value={job.id} onChange={event => setJobId(event.target.value)}>
        {jobs.map(item => <option key={item.id} value={item.id}>{item.created_at ? formatTime(item.created_at) : item.id.slice(0, 8)}, {item.prompts} câu, {jobStatus[item.status] || item.status}</option>)}
      </select></label>
      <span>{job.newsroom || "Không gian chung"}</span>
    </div>
    <p className="acc-note"><strong>{job.article_title || "Chưa có tên bài"}</strong>. {job.prompts} câu, {job.repeats} lượt mỗi câu, xong {job.progress.succeeded}/{job.progress.total}. Kho Trước: {origins || "chưa có"}.</p>
    <Rows label="Chỉ số Trước và Sau">{metricKeys.map(key => {
      const before = job.repeat_metrics.before?.[key], after = job.repeat_metrics.after?.[key];
      const unit = key === "share_of_voice" ? "%" : "";
      const value = (item?: Stat) => item?.mean == null ? "Chưa có" : decimal(item.mean) + unit;
      const spread = before?.std != null && after?.std != null ? `Độ lệch chuẩn ${decimal(before.std)}${unit} và ${decimal(after.std)}${unit}` : "Chưa đủ lượt để tính độ lệch chuẩn";
      const delta = job.delta_metrics[key]?.mean;
      const peak = Math.max(before?.mean ?? 0, after?.mean ?? 0);
      return <li className="acc-row" key={key}>
        <span className="acc-name"><strong>{metricNames[key]}</strong><span>{spread}</span></span>
        <span className="acc-track" data-pair aria-hidden="true">{[before, after].map((item, index) => <span key={index}><i style={{ inlineSize: `${share(key, item?.mean ?? null, peak)}%` }} /></span>)}</span>
        <span className="acc-count"><span className="sr-only">Trước </span>{value(before)} <span aria-hidden="true">→</span><span className="sr-only">, Sau </span> <strong>{value(after)}</strong></span>
        <span className="acc-state"><Badge status="none">{delta == null ? "Chưa so được" : `${delta > 0 ? "+" : ""}${decimal(delta)}${unit && " điểm %"}`}</Badge></span>
      </li>;
    })}</Rows>
    <p className="acc-part-foot">Thanh xám là kho Trước, thanh đất nung là kho Sau. Chênh lệch tính trên các cặp có đủ hai bên nên có thể khác phép trừ hai số.{unreadable > 0 && ` ${unreadable} lần đo không đọc được.`}</p>
  </div>;
}

function LabelPart({ status }: { status?: BrandEvaluationStatus }) {
  const score = status?.report.uc07;
  if (!score) return <p className="acc-note">Chưa chấm 50 câu.</p>;
  const reviewer = score.peer_review?.status === "approved" ? score.peer_review.reviewer : null;
  return <div className="acc-part">
    <p className="acc-part-head"><span>{reviewer ? `Nhãn chuẩn đã được ${reviewer} kiểm chéo.` : "Nhãn chuẩn chưa kiểm chéo độc lập."} Bộ câu trả lời hư cấu, có AI hỗ trợ soạn.</span>
      <a className="button button-secondary button-small" href="#admin/evaluations/UC-07/doi-chieu">Đối chiếu từng câu</a></p>
    <Rows label="Độ chính xác theo nhãn">{([["mention", "Lượt nhắc", "Ngưỡng đề bài 90%"], ["citation", "Trích dẫn", "Đúng số trích dẫn website thương hiệu"], ["sentiment", "Sắc thái", "Tích cực, trung tính hoặc tiêu cực"]] as const).map(([key, title, detail]) => {
      const metric = score.metrics[key];
      return <Row key={key} title={title} detail={detail} bar={[metric?.correct ?? 0, score.total]} count={`${metric?.correct ?? 0}/${score.total}`} unit="câu" />;
    })}</Rows>
    <Mismatches cases={score.cases} />
    <p className="acc-part-foot">{score.recording.recorded_at ? `Chấm lúc ${formatTime(score.recording.recorded_at)}` : "Chưa chấm"}{score.measurement_kind === "stub" && ", client giả lập"}
      {status?.outdated?.visibility && ". Lần chấm này dùng bộ phân tích cũ, nên chạy lại"}</p>
  </div>;
}

function Mismatches({ cases }: { cases: BrandEvaluationStatus["report"]["uc07"]["cases"] }) {
  const wrong = cases.filter(row => row.checks && Object.values(row.checks).some(ok => !ok));
  if (!wrong.length) return null;
  const names: Record<string, string> = { mention: "lượt nhắc", citation: "trích dẫn", sentiment: "sắc thái" };
  return <Fold title="Câu lệch nhãn" count={`${wrong.length} câu`}><ul>{wrong.map(row => {
    const expected = row.expected as Record<string, unknown> | undefined;
    const predicted = row.predicted as Record<string, unknown> | undefined;
    return <li key={row.case_id}><a href={`#admin/evaluations/UC-07/doi-chieu/${row.case_id}`}>{row.case_id}</a>: {Object.entries(row.checks || {}).filter(([, ok]) => !ok).map(([key]) => {
      const field = key === "mention" ? "mention_count" : key === "citation" ? "citation_count" : "sentiment";
      const show = (value: unknown) => value == null ? "không áp dụng" : sentimentNames[String(value)] || String(value);
      return `${names[key] || key} nhãn ${show(expected?.[field])}, AI ${show(predicted?.[field])}`;
    }).join("; ")}<q>{row.text}</q></li>;
  })}</ul></Fold>;
}

function Marked({ text, mentions }: { text: string; mentions: Response["mentions"] }) {
  const pieces: React.ReactNode[] = [];
  let offset = 0;
  for (const span of [...mentions].sort((a, b) => a.start - b.start)) {
    if (span.start < offset || span.end > text.length) continue;
    pieces.push(text.slice(offset, span.start));
    pieces.push(<mark key={span.start} data-entity={span.entity === "brand" ? "brand" : "competitor"}>{text.slice(span.start, span.end)}</mark>);
    offset = span.end;
  }
  pieces.push(text.slice(offset));
  return <>{pieces}</>;
}

function ScenarioCase({ runId, caseId }: { runId: string; caseId: string }) {
  const { data, error } = useAdminData<{ cases: CaseDetail[] }>(`/admin/evaluations/uc07/runs/${encodeURIComponent(runId)}`);
  const detail = data?.cases.find(item => item.case_id === caseId);
  if (error) return <p className="error-inline" role="alert">{error}</p>;
  if (!data) return <p className="acc-note" role="status">Đang tải chi tiết…</p>;
  if (!detail?.available) return <p className="acc-note">Lượt này chưa có kết quả cho eval case này.</p>;
  return <>
    <ul className="acc-checks" aria-label="Kiểm tra">{Object.entries(detail.checks).map(([key, ok]) => <li key={key} data-status={caseStatus({ passed: ok })}>
      <span>{checkNames[key] || key}<span className="sr-only">: {ok ? "đạt" : "chưa đạt"}</span></span></li>)}</ul>
    {detail.responses ? <div>
      <p className="acc-note">Câu hỏi: {detail.question}</p>
      {detail.responses.map(row => <Fold key={row.repeat} title={`Câu trả lời lượt ${row.repeat}`} open={row.repeat === 1}
        count={`${decimal(row.metrics.brand_mentions)} lượt nhắc, ${decimal(row.metrics.citation)} trích dẫn, ${row.competitor_mentions ?? 0} lượt đối thủ`}>
        <p className="acc-answer brand-case-text"><Marked text={row.text} mentions={row.mentions} /></p>
        <dl className="acc-facts">
          <div><dt>Tỷ trọng</dt><dd>{row.metrics.share_of_voice == null ? "Không áp dụng" : `${decimal(row.metrics.share_of_voice)}%`}</dd></div>
          <div><dt>Sắc thái</dt><dd>{row.metrics.sentiment == null ? "Không áp dụng" : decimal(row.metrics.sentiment)}</dd></div>
          <div><dt>Độ nổi bật</dt><dd>{decimal(row.metrics.prominence)}</dd></div>
          {!!row.citations.length && <div><dt>Nguồn</dt><dd>{[...new Set(row.citations.map(item => `${item.title || "Không tên"}${item.brand_domain ? " (website thương hiệu)" : ""}`))].join(", ")}</dd></div>}
        </dl>
      </Fold>)}
    </div> : <dl className="acc-list">
      {detail.midpoint && <div><dt>Lúc ngắt</dt><dd>{detail.midpoint.succeeded}/{detail.midpoint.total} phần đã xong</dd></div>}
      {detail.progress && <div><dt>Kết thúc</dt><dd>{detail.progress.succeeded}/{detail.progress.total} thành công, {detail.progress.failed} lỗi</dd></div>}
      <div><dt>Gọi model</dt><dd>{detail.attempts ?? 0} lần{detail.attempt_statuses?.failed ? `, ${detail.attempt_statuses.failed} lần lỗi` : ""}, {detail.cache_hits ?? 0} lần dùng lại kết quả</dd></div>
      {!!detail.backoff_seconds?.length && <div><dt>Chờ giữa các lần</dt><dd>{detail.backoff_seconds.map(value => `${decimal(value, 1)} giây`).join(", ")}</dd></div>}
      {!!detail.errors?.length && <div><dt>Lỗi gặp phải</dt><dd>{detail.errors.map(code => code === "rate_limit" ? "429 quá giới hạn" : code === "timeout_read" ? "hết thời gian chờ" : code).join(", ")}</dd></div>}
    </dl>}
  </>;
}

/** Ô kết quả ở danh sách UC: lượt gần nhất đã chạy đủ 6 eval case. */
export function Uc07Result() {
  const { data, error } = useAdminData<{ runs: Run[] }>("/admin/evaluations/uc07/runs");
  const latest = (data?.runs || []).find(run => run.readable && run.total === 6);
  return <>{latest ? `${latest.passed}/${latest.total} đạt` : error ? "Không tải được" : data ? "Chưa có lượt đủ 6 ca" : "Đang tải…"}</>;
}

/** Tóm tắt trong khung bên của danh sách UC; số liệu đầy đủ nằm ở trang nghiệm thu. */
export function Uc07Summary({ mentionAccuracy, submitted }: { mentionAccuracy: number | null; submitted: number }) {
  const { data, error, loading } = useAdminData<{ runs: Run[] }>("/admin/evaluations/uc07/runs");
  const measurements = useAdminData<Measured>("/admin/evaluations/uc07/measurements");
  const latest = (data?.runs || []).find(run => run.readable);
  return <div className="acc-summary">
    {error && <p className="error-inline" role="alert">{error}</p>}
    {loading && !data && <p className="acc-note" role="status">Đang tải…</p>}
    <dl>
      <div><dt>Sáu eval case</dt><dd>{latest ? <><strong>{latest.passed}/{latest.total}</strong> đạt, {runLabel(latest)}</> : "Chưa có lượt"}</dd></div>
      <div><dt>Lần đo Trước và Sau</dt><dd>{measurements.data ? `${measurements.data.jobs.length} lần đo` : measurements.error ? "Chưa đọc được" : "Đang tải…"}</dd></div>
      <div><dt>50 câu có nhãn</dt><dd>{submitted ? `Lượt nhắc đúng ${formatRatio(mentionAccuracy)}, ngưỡng 90%` : "Chưa chấm"}</dd></div>
    </dl>
    <p><a className="button button-primary" href={`#${uc07ReportHash}`}>Mở trang nghiệm thu</a></p>
  </div>;
}
