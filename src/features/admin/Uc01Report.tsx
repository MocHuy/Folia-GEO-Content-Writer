import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ChevronDown, Play, RefreshCw } from "lucide-react";
import { post } from "../../api";
import { Modal, PageHeading } from "../../components";
import { useAdminData } from "./useAdminData";
import { formatBelow, issueLabel } from "../prompt-generation/issues";
import { intentLabels } from "../prompt-generation/types";
import type { BrandEvaluationStatus, ScenarioDetail } from "./BrandModelEvaluation";
import {
  CASES, TOKEN_CAP, averageRepairs, caseGoals, caseNames, caseOf, caseStatus, checkNames, criteria, criterionStatus, failingCases,
  formatDate, formatMinutes, formatNumber, formatRatio, formatSeconds, formatTime, runLabel, tokenEstimate,
  type RunCase, type Status, type Uc01Run,
} from "./uc01-report-model";
import "./uc01-report.css";

export const uc01ReportHash = "admin/evaluations/UC-01/nghiem-thu";
const intents = ["informational", "navigational", "commercial", "transactional"] as const;
const intentNames: Record<string, string> = { ...intentLabels, ambiguous: "Chưa rõ" };
const shortCase: Record<string, string> = {
  full: "Đầy đủ", "missing-products": "Thiếu SP", "unverified-claim": "Khẳng định", "narrow-industry": "Ngành hẹp", injection: "Chèn lệnh",
};
const statusText: Record<Status | "pending", string> = { pass: "Đạt", fail: "Chưa đạt", none: "Không áp dụng", pending: "Chờ kiểm chéo" };
const phaseNames: Record<string, string> = { extraction: "Trích xuất", generation: "Sinh câu hỏi", dedup: "Lọc trùng" };
const fieldNames: Record<string, string> = {
  name: "tên thương hiệu", products: "sản phẩm", personas: "chân dung khách hàng", competitors: "đối thủ",
  audience: "khách hàng", voice: "giọng văn", website_domains: "tên miền", claims: "khẳng định", description: "giới thiệu",
  aliases: "tên khác", tagline: "khẩu hiệu", forbidden: "nội dung cần tránh",
};
const VISIBLE_RUNS = 10;

export function Badge({ status, children }: { status: Status | "pending"; children?: React.ReactNode }) {
  return <span className="uc01-badge" data-status={status}>{children ?? statusText[status]}</span>;
}

export function CaseDot({ row, selected, onClick, label, title }: { row?: { passed: boolean; failed_checks?: string[] }; selected: boolean;
  onClick: () => void; label: string; title?: string }) {
  return <button type="button" className="uc01-dot" data-status={caseStatus(row)} aria-pressed={selected} disabled={!row}
    title={title ?? `${label}: ${row ? (row.passed ? "Đạt" : `Chưa đạt (${(row.failed_checks ?? []).map(key => checkNames[key] || key).join(", ")})`) : "Chưa chạy"}`}
    aria-label={`${label}: ${row ? (row.passed ? "Đạt" : "Chưa đạt") : "Chưa chạy"}`} onClick={onClick} />;
}

/** Thanh chọn tình huống của một lượt, dùng chung cho trang UC-01 và UC-07. */
export function CaseTabs({ run, cases, names, selected, onSelect }: { run: { cases?: { case_id: string; passed: boolean }[] };
  cases: readonly string[]; names: Record<string, string>; selected: string; onSelect: (id: string) => void }) {
  return <div className="uc01-case-tabs" role="tablist" aria-label="Tình huống">
    {cases.map(id => <button key={id} type="button" role="tab" aria-selected={id === selected} className="uc01-case-tab"
      data-status={caseStatus(caseOf(run, id))} onClick={() => onSelect(id)}>{names[id]}</button>)}
  </div>;
}

export function Uc01Report({ path = "", navigate }: { path?: string; navigate: (hash: string) => void }) {
  const runs = useAdminData<{ runs: Uc01Run[] }>("/admin/evaluations/uc01/runs");
  const status = useAdminData<BrandEvaluationStatus>("/admin/evaluations/brand-model");
  const [requestedRun, requestedCase] = path.split("/");
  const readable = useMemo(() => (runs.data?.runs || []).filter(run => run.readable), [runs.data]);
  const current = useMemo(() => readable.filter(run => run.current_checks), [readable]);
  const run = readable.find(item => item.id === requestedRun) || readable[0];
  const caseId = CASES.find(id => id === requestedCase)
    || run?.cases?.find(row => !row.passed)?.case_id || "full";
  const [showAll, setShowAll] = useState(false);
  const [dialog, setDialog] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const detailRef = useRef<HTMLElement>(null);
  const progress = status.data?.progress;
  const campaign = status.data?.campaign;
  const running = !!progress || campaign?.state === "running";
  const estimate = tokenEstimate(readable);
  const refreshStatus = status.refresh;
  const refreshRuns = runs.refresh;
  const wasRunning = useRef(false);

  useEffect(() => {
    if (!running) return;
    const timer = window.setTimeout(refreshStatus, 2000);
    return () => window.clearTimeout(timer);
  }, [running, status.data, refreshStatus]);
  useEffect(() => {
    if (wasRunning.current && !running) refreshRuns();
    wasRunning.current = running;
  }, [running, refreshRuns]);

  const select = (runId: string, id: string, scroll = false) => {
    navigate(`${uc01ReportHash}/${runId}/${id}`);
    if (scroll) window.requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: "start", behavior: "smooth" }));
  };
  async function start() {
    setStarting(true); setStartError("");
    try {
      await post("/admin/evaluations/brand-model/intent", { confirm_provider: true, include_scenarios: true, token_budget: TOKEN_CAP });
      setDialog(false);
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt nghiệm thu.");
    } finally {
      setStarting(false); refreshStatus();
    }
  }

  const intent = status.data?.report.uc01;
  const accuracy = intent?.metrics.intent?.accuracy ?? null;
  const intentComplete = !!intent && intent.status === "measured" && intent.submitted === intent.total;
  const peerApproved = intent?.peer_review?.status === "approved" && !!intent.peer_review.reviewer;
  const intentStatus: Status | "pending" = !intentComplete || accuracy == null ? "none"
    : accuracy < 0.8 ? "fail" : peerApproved ? "pass" : "pending";
  const listed = showAll ? readable : readable.slice(0, VISIBLE_RUNS);
  const loading = runs.loading || status.loading;
  const model = run?.model || status.data?.model;

  return <section className="uc01-report" aria-label="Nghiệm thu UC-01">
    <PageHeading title="Nghiệm thu UC-01" />
    <div className="uc01-topline">
      <a className="editorial-reader-back" href="#admin/evaluations/UC-01"><ArrowLeft size={16} />Đánh giá UC</a>
      <p className="uc01-scope">UC-01 · Hồ sơ thương hiệu và bộ câu hỏi. 5 brief tự tạo với thương hiệu hư cấu
        {model ? `, model ${model}` : ""}. Kết quả do model sinh và kiểm bằng luật; nhãn chuẩn cần thành viên kiểm chéo.</p>
      <div className="uc01-actions">
        <button type="button" className="icon-button" title="Tải lại" aria-label="Tải lại" disabled={loading}
          onClick={() => { runs.refresh(); status.refresh(); }}><RefreshCw size={16} /></button>
        <button type="button" className="button button-primary" disabled={running || !!status.data?.unavailable || !status.data}
          onClick={() => { setStartError(""); setDialog(true); }}><Play size={15} />{running ? "Đang chạy…" : "Chạy lượt nghiệm thu"}</button>
      </div>
    </div>
    {status.data?.unavailable && <p className="uc01-note" role="status">{status.data.unavailable} Vẫn xem được các lượt đã lưu.</p>}
    {running && <RunProgress status={status.data!} />}
    {campaign?.state === "interrupted" && !running && <p className="uc01-note" data-tone="warning" role="status">
      Lượt chạy từ trang web gần nhất bị dừng ({campaign.error === "token_budget_exhausted" ? "chạm trần token" : "chưa chạy xong"}).
      Tình huống chưa chạy xong không được tính đạt hoặc trượt.</p>}
    {(runs.error || status.error) && <p className="error-inline" role="alert">{runs.error || status.error}</p>}
    {runs.loading && !runs.data && <p role="status" className="uc01-note">Đang tải các lượt đã lưu…</p>}
    {runs.data && !readable.length && <p className="uc01-note">Chưa có lượt nghiệm thu nào. Bấm Chạy lượt nghiệm thu để tạo lượt đầu tiên.</p>}

    {run && <section className="uc01-block" aria-labelledby="uc01-criteria">
      <header className="uc01-block-head">
        <h2 id="uc01-criteria">Tiêu chí của đề bài</h2>
        <span>Đang xem {runLabel(run)} · {current.length} lượt dùng bộ kiểm tra hiện hành</span>
      </header>
      <div className="table-scroll"><table className="uc01-table uc01-criteria">
        <thead><tr><th scope="col">Tiêu chí</th><th scope="col">Yêu cầu</th><th scope="col">Lượt đang xem</th><th scope="col" className="num">Qua các lượt</th></tr></thead>
        <tbody>{criteria.map(item => {
          if (item.id === "c5") {
            const scenario = criterionStatus(run, item.checks, item.id);
            return <tr key={item.id}>
              <th scope="row">{item.title}</th><td>{item.rule}</td>
              <td><Badge status={intentStatus}>{intentComplete && accuracy != null ? `${formatRatio(accuracy)} trên 40 câu` : "Chưa chấm 40 câu"}</Badge>
                <small>{intentStatus === "pending" ? "Vượt ngưỡng 80%; nhãn chuẩn chưa được kiểm chéo độc lập." : intentStatus === "fail" ? "Dưới ngưỡng 80%." : ""}
                  {" "}Bộ câu sinh ra: {scenario === "pass" ? "ý định khớp nội dung" : scenario === "fail" ? `lệch ý định ở ${failingCases(run, item.checks).map(id => caseNames[id]).join(", ")}` : "chưa có"}.</small></td>
              <td className="num"><a href="#uc01-intent">Xem mục 40 câu</a></td>
            </tr>;
          }
          const value = criterionStatus(run, item.checks, item.id);
          const measured = current.map(other => criterionStatus(other, item.checks, item.id)).filter(state => state !== "none");
          const failing = failingCases(run, item.checks);
          return <tr key={item.id}>
            <th scope="row">{item.title}</th><td>{item.rule}</td>
            <td><Badge status={value} />{!!failing.length && <small>Trượt ở {failing.map(id => caseNames[id]).join(", ")}.</small>}</td>
            <td className="num">{measured.length ? `${measured.filter(state => state === "pass").length}/${measured.length} lượt` : "Chưa có"}</td>
          </tr>;
        })}</tbody>
      </table></div>
    </section>}

    {!!readable.length && <section className="uc01-block" aria-labelledby="uc01-runs">
      <header className="uc01-block-head">
        <h2 id="uc01-runs">Các lượt chạy</h2>
        <span>{passSummary(current)}</span>
      </header>
      <div className="table-scroll"><table className="uc01-table uc01-runs">
        <thead><tr>
          <th scope="col">Lượt</th>
          {CASES.map(id => <th scope="col" key={id} className="dot-col" title={caseNames[id]}>{shortCase[id]}</th>)}
          <th scope="col" className="num">Đạt</th><th scope="col" className="num">Schema hợp lệ</th>
          <th scope="col" className="num">Sửa lỗi TB</th><th scope="col" className="num">Token</th>
          <th scope="col" className="num">Lượt gọi</th><th scope="col" className="num">Độ trễ TB</th>
          <th scope="col" className="num">Chi phí</th>
        </tr></thead>
        <tbody>{listed.map(item => <tr key={item.id} data-selected={item.id === run?.id || undefined}>
          <th scope="row"><button type="button" className="uc01-run-link" aria-pressed={item.id === run?.id}
            onClick={() => select(item.id, item.cases?.find(row => !row.passed)?.case_id || "full")}>{runLabel(item)}</button>
            <small>{item.source === "web" ? "Chạy từ trang này, gồm cả 40 câu ý định" : "Chạy từ terminal"}{item.current_checks ? "" : " · bộ kiểm tra cũ"}</small></th>
          {CASES.map(id => <td key={id} className="dot-col"><CaseDot row={caseOf(item, id)} label={caseNames[id]}
            selected={item.id === run?.id && id === caseId} onClick={() => select(item.id, id, true)} /></td>)}
          <td className="num"><strong>{item.passed}/{item.total}</strong></td>
          <td className="num">{item.schema_checked ? `${item.schema_valid}/${item.schema_checked}` : "Chưa có"}</td>
          <td className="num">{averageRepairs(item)?.toLocaleString("vi-VN", { maximumFractionDigits: 1 }) ?? "Chưa có"}</td>
          <td className="num">{formatNumber(item.tokens)}</td>
          <td className="num">{formatNumber(item.calls)}</td>
          <td className="num">{formatSeconds(item.latency_ms_mean)}</td>
          <td className="num muted" title="Chưa cấu hình đơn giá model nên chưa quy đổi token ra tiền.">Chưa có</td>
        </tr>)}</tbody>
        <tfoot><tr>
          <th scope="row">Tỷ lệ đạt</th>
          {CASES.map(id => {
            const rows = current.map(item => caseOf(item, id)).filter(Boolean) as RunCase[];
            return <td key={id} className="dot-col num">{rows.length ? `${rows.filter(row => row.passed).length}/${rows.length}` : "Chưa có"}</td>;
          })}
          <td colSpan={7} />
        </tr></tfoot>
      </table></div>
      <p className="uc01-footnote">{tokenSummary(current)}. Sửa lỗi TB: số lần sửa trung bình mỗi bước có gọi model (trích xuất, lập kế hoạch, sinh câu). Độ trễ TB: trung bình mỗi lượt gọi.
        Chi phí: chưa cấu hình đơn giá model nên chưa quy đổi. Tỷ lệ đạt chỉ tính lượt dùng bộ kiểm tra hiện hành.</p>
      {readable.length > VISIBLE_RUNS && <button type="button" className="button button-secondary uc01-more" onClick={() => setShowAll(value => !value)}>
        {showAll ? "Chỉ hiện 10 lượt gần nhất" : `Hiện thêm ${readable.length - VISIBLE_RUNS} lượt cũ hơn`}</button>}
    </section>}

    {run && <section className="uc01-block" ref={detailRef} aria-labelledby="uc01-case">
      <header className="uc01-block-head">
        <h2 id="uc01-case">Chi tiết tình huống</h2>
        <span>{runLabel(run)} · bắt đầu {formatTime(run.started_at)}</span>
      </header>
      <CaseTabs run={run} cases={CASES} names={caseNames} selected={caseId} onSelect={id => select(run.id, id)} />
      <RunCaseDetail key={`${run.id}/${caseId}`} runId={run.id} caseId={caseId} row={caseOf(run, caseId)} />
    </section>}

    <IntentSection status={status.data} />

    <RunDialog open={dialog} onOpenChange={setDialog} estimate={estimate} model={status.data?.model || null}
      busy={starting} error={startError} onConfirm={() => void start()} />
  </section>;
}

function passSummary(runs: Uc01Run[]) {
  const total = runs.reduce((sum, run) => sum + (run.total || 0), 0);
  const passed = runs.reduce((sum, run) => sum + (run.passed || 0), 0);
  if (!total) return "Chưa có lượt";
  const full = runs.filter(run => run.total === 5 && run.passed === 5).length;
  return `${passed}/${total} tình huống đạt (${formatRatio(passed / total)}) · ${full}/${runs.length} lượt đạt đủ 5`;
}

function tokenSummary(runs: Uc01Run[]) {
  const values = runs.map(run => run.tokens).filter((value): value is number => value != null);
  if (!values.length) return "";
  const mean = Math.round(values.reduce((a, b) => a + b, 0) / values.length);
  return `Token trung bình ${formatNumber(mean)} mỗi lượt, cao nhất ${formatNumber(Math.max(...values))}; trần ${formatNumber(TOKEN_CAP)}`;
}

function RunProgress({ status }: { status: BrandEvaluationStatus }) {
  const progress = status.progress;
  const campaign = status.campaign;
  const phase = progress?.phase === "scenarios" ? "scenarios" : campaign?.phase;
  const text = phase === "scenarios"
    ? `Đang chạy tình huống ${(campaign?.scenarios_completed ?? 0) + 1}/5`
    : `Đang chấm 40 câu ý định · ${progress?.completed ?? campaign?.intent_completed ?? 0}/40`;
  const done = phase === "scenarios" ? 40 + (campaign?.scenarios_completed ?? 0) * 8 : progress?.completed ?? 0;
  return <div className="uc01-progress" role="status">
    <progress max={80} value={done} />
    <span>{text} · {formatNumber(campaign?.charged_tokens ?? 0)}/{formatNumber(campaign?.token_budget ?? TOKEN_CAP)} token</span>
  </div>;
}

function RunDialog({ open, onOpenChange, estimate, model, busy, error, onConfirm }: {
  open: boolean; onOpenChange: (open: boolean) => void; estimate: ReturnType<typeof tokenEstimate>; model: string | null;
  busy: boolean; error: string; onConfirm: () => void;
}) {
  return <Modal open={open} onOpenChange={onOpenChange} title="Chạy lượt nghiệm thu UC-01"
    description="Gửi dữ liệu đánh giá tới model đã cấu hình. Lượt mới không ghi đè lượt cũ và không tự công bố minh chứng.">
    <dl className="uc01-confirm">
      <div><dt>Nội dung</dt><dd>40 câu có nhãn ý định, rồi 5 brief tự tạo qua trích xuất, sinh câu và lọc trùng</dd></div>
      <div><dt>Model</dt><dd>{model || "Chưa cấu hình"}</dd></div>
      <div><dt>Ước tính</dt><dd>{estimate
        ? `Khoảng ${formatNumber(estimate.mean)} token, cao nhất ${formatNumber(estimate.max)} (theo ${estimate.count} lượt ${estimate.fromWeb ? "chạy từ trang này" : "chạy từ terminal, chưa gồm 40 câu ý định"})`
        : "Chưa có lượt cũ để ước tính"}</dd></div>
      <div><dt>Trần token</dt><dd>{formatNumber(TOKEN_CAP)}. Chạm trần thì dừng; tình huống dở dang không được tính.</dd></div>
      {estimate && <div><dt>Thời gian</dt><dd>Khoảng {formatMinutes(estimate.latency)} gọi model</dd></div>}
    </dl>
    {error && <p className="error-inline" role="alert">{error}</p>}
    <div className="modal-actions">
      <button type="button" className="button button-secondary" onClick={() => onOpenChange(false)}>Hủy</button>
      <button type="button" className="button button-primary" disabled={busy} onClick={onConfirm}>{busy ? "Đang bắt đầu…" : "Chạy"}</button>
    </div>
  </Modal>;
}

function RunCaseDetail({ runId, caseId, row }: { runId: string; caseId: string; row?: RunCase }) {
  const { data, error, loading } = useAdminData<{ cases: ScenarioDetail[] }>(`/admin/evaluations/uc01/runs/${encodeURIComponent(runId)}`);
  const detail = data?.cases.find(item => item.id === caseId);
  const [intent, setIntent] = useState("all");
  if (error) return <p className="error-inline" role="alert">{error}</p>;
  if (loading && !data) return <p className="uc01-note" role="status">Đang tải chi tiết…</p>;
  if (!detail?.available || !row) return <p className="uc01-note">Lượt này chưa có kết quả cho {caseNames[caseId]}.</p>;
  const prompts = detail.prompts.filter(item => intent === "all" || item.intent === intent);
  const counts = Object.fromEntries(intents.map(key => [key, detail.prompts.filter(item => item.intent === key).length]));
  const profile = detail.profile;
  const claims = Array.isArray(profile.attributes.claims) ? profile.attributes.claims as { text: string; status: string }[] : [];
  const matched = profile.provenance.filter(item => item.matched).length;
  const profileOnly = caseId === "missing-products" || caseId === "unverified-claim";
  return <div className="uc01-case">
    <div className="uc01-case-summary">
      <Badge status={row.passed ? "pass" : "fail"} />
      <p>{caseGoals[caseId]} {profileOnly ? "Ca này chỉ kiểm bước trích xuất hồ sơ." : "Ca này chạy trích xuất, sinh câu hỏi và lọc trùng."}</p>
      <dl className="uc01-case-metrics">
        <div><dt>Sửa lỗi</dt><dd>trích xuất {row.extraction_repairs ?? "Chưa có"}{!profileOnly && <> · kế hoạch {row.planning_repairs ?? "Chưa có"} · sinh câu {row.generation_repairs ?? "Chưa có"}</>}</dd></div>
        {!profileOnly && <div><dt>Vòng lọc trùng</dt><dd>{row.dedup_rounds ?? 0}</dd></div>}
        {!profileOnly && <div><dt>Cosine lớn nhất</dt><dd>{detail.summary.max_similarity == null ? "Chưa có" : formatBelow(detail.summary.max_similarity)}
          {detail.summary.checked_pairs != null && ` trên ${formatNumber(detail.summary.checked_pairs)} cặp`}</dd></div>}
      </dl>
    </div>

    <div className="uc01-case-grid">
      <div>
        <h3>Kiểm tra</h3>
        <ul className="uc01-checks">{detail.checks.map(check => <li key={check.id}>
          <Badge status={check.passed == null ? "none" : check.passed ? "pass" : "fail"}>{check.title}</Badge>
          <span>{check.evidence || check.expected}</span>
        </li>)}</ul>
        {!!detail.reasons.length && <>
          <h3>Lý do dừng</h3>
          <ul className="uc01-reasons">{detail.reasons.map((reason, index) => {
            const match = /^\/prompts\/(\d+)/.exec(reason.path);
            const prompt = match ? detail.prompts[Number(match[1])] : undefined;
            return <li key={index}>{reason.message && reason.message !== reason.code ? reason.message : issueLabel(reason.code)}
              {prompt && <q>{prompt.id}: {prompt.text}</q>}</li>;
          })}</ul>
        </>}
        {!!detail.auto_dropped?.length && <>
          <h3>Câu tự bỏ do cùng câu trả lời</h3>
          <ul className="uc01-reasons" data-tone="notice">{detail.auto_dropped.map(item => <li key={item.id}>
            Bỏ {item.id}, giữ {item.kept_id}{item.similarity != null && <>, cosine {formatBelow(item.similarity)}</>}.
            {item.reviewer_reason && <> Bộ rà cặp: {item.reviewer_reason}</>}
            <q>{item.id}: {item.text}</q><q>{item.kept_id}: {item.kept_text}</q>
          </li>)}</ul>
        </>}
        {!!detail.warnings.length && <>
          <h3>Cần rà</h3>
          <ul className="uc01-reasons">{detail.warnings.map(text => <li key={text}>{text}</li>)}</ul>
        </>}
      </div>
      <div>
        <h3>Brief đầu vào</h3>
        <blockquote className="uc01-brief">{detail.input.brief}</blockquote>
        <p className="uc01-topics">Chủ đề: {detail.input.topics.join(", ") || "Chưa có"}</p>
        <h3>Hồ sơ trích xuất</h3>
        <dl className="uc01-profile">
          <div><dt>Thiếu thông tin</dt><dd>{profile.missing_info.length ? profile.missing_info.map(key => fieldNames[key] || key).join(", ") : "Không"}</dd></div>
          <div><dt>Câu hỏi làm rõ</dt><dd>{profile.clarification_questions.length
            ? <ul>{profile.clarification_questions.map(item => <li key={item.field}>{item.question}</li>)}</ul> : "Không"}</dd></div>
          {!!claims.length && <div><dt>Khẳng định</dt><dd><ul>{claims.map(claim => <li key={claim.text}>{claim.text} · {claim.status === "unverified" ? "chưa kiểm chứng" : claim.status}</li>)}</ul></dd></div>}
          <div><dt>Trích đoạn nguồn</dt><dd>{matched}/{profile.provenance.length} khớp vị trí trong brief</dd></div>
        </dl>
      </div>
    </div>

    {!profileOnly && <div className="uc01-prompts">
      <div className="uc01-prompts-head">
        <h3>Bộ câu hỏi · {detail.prompts.length} câu{detail.final_available ? "" : " ứng viên"}</h3>
        <div className="uc01-filter" role="group" aria-label="Lọc theo ý định">
          <button type="button" aria-pressed={intent === "all"} onClick={() => setIntent("all")}>Tất cả {detail.prompts.length}</button>
          {intents.map(key => <button key={key} type="button" aria-pressed={intent === key} onClick={() => setIntent(key)}>
            {intentNames[key]} {counts[key]}</button>)}
        </div>
      </div>
      {!detail.final_available && <p className="uc01-note" data-tone="warning">Lọc trùng chưa xong nên chưa có bộ cuối; danh sách dưới là bộ ứng viên.</p>}
      <div className="table-scroll"><table className="uc01-table uc01-prompt-table">
        <thead><tr><th scope="col">Mã</th><th scope="col">Câu hỏi</th><th scope="col">Ý định</th><th scope="col">Chân dung</th><th scope="col">Chủ đề</th></tr></thead>
        <tbody>{prompts.map(item => <tr key={item.id}>
          <td className="mono">{item.id}</td><td className="uc01-prompt-text">{item.text}</td>
          <td>{intentNames[item.intent] || item.intent}</td><td>{item.persona || "Chưa có"}</td><td>{item.topic || "Chưa có"}</td>
        </tr>)}</tbody>
      </table></div>
    </div>}

    {!!detail.trace.length && <details className="uc01-trace">
      <summary><ChevronDown size={15} aria-hidden="true" />Dấu vết xử lý · {detail.trace.length} bước</summary>
      <ol>{detail.trace.map((step, index) => <li key={index}>
        <span>{phaseNames[step.phase || "extraction"] || step.phase}</span><code>{step.event}</code>
        {step.attempt != null && <span>lần {step.attempt}</span>}
      </li>)}</ol>
    </details>}
  </div>;
}

function IntentSection({ status }: { status?: BrandEvaluationStatus }) {
  const score = status?.report.uc01;
  if (!score) return null;
  const accuracy = score.metrics.intent?.accuracy ?? null;
  const matrix = score.confusion_matrix;
  const reviewer = score.peer_review?.status === "approved" ? score.peer_review.reviewer : null;
  return <section className="uc01-block" id="uc01-intent" aria-labelledby="uc01-intent-title">
    <header className="uc01-block-head">
      <h2 id="uc01-intent-title">40 câu ý định</h2>
      <span>{score.recording.recorded_at ? `Chấm ngày ${formatDate(score.recording.recorded_at)}` : "Chưa chấm"}
        {score.recording.model ? ` · ${score.recording.model}` : ""}{score.measurement_kind === "stub" ? " · client giả lập" : ""}</span>
    </header>
    <div className="uc01-intent">
      <dl className="uc01-intent-figures">
        <div><dt>Độ chính xác</dt><dd className="uc01-figure">{formatRatio(accuracy)}</dd>
          <dd>{score.metrics.intent?.correct ?? 0}/{score.total} câu đúng · {score.submitted}/{score.total} đã chấm</dd></div>
        <div><dt>Ngưỡng</dt><dd className="uc01-figure">80%</dd>
          <dd>{score.threshold_met == null ? "Chưa đủ dữ liệu" : score.threshold_met ? "Đạt ngưỡng" : "Dưới ngưỡng"}</dd></div>
        <div><dt>Nhãn chuẩn</dt><dd>{reviewer ? <Badge status="pass">Đã kiểm chéo bởi {reviewer}</Badge> : <Badge status="pending">Chưa kiểm chéo độc lập</Badge>}</dd>
          <dd>Nhóm tự soạn 40 câu và nhãn; cần một thành viên khác rà trước khi dùng làm số nghiệm thu.</dd></div>
      </dl>
      {matrix && <div className="table-scroll"><table className="uc01-table uc01-matrix">
        <caption>Ma trận nhầm lẫn: hàng là nhãn chuẩn, cột là model dự đoán</caption>
        <thead><tr><th scope="col">Nhãn chuẩn</th>{[...intents, "ambiguous"].map(key => <th scope="col" key={key} className="num">{intentNames[key]}</th>)}</tr></thead>
        <tbody>{intents.map(expected => <tr key={expected}>
          <th scope="row">{intentNames[expected]}</th>
          {[...intents, "ambiguous"].map(key => {
            const value = matrix[expected]?.[key] ?? 0;
            return <td key={key} className="num" data-diagonal={key === expected || undefined} data-miss={(key !== expected && value > 0) || undefined}>{value}</td>;
          })}
        </tr>)}</tbody>
      </table></div>}
    </div>
    <p><a className="button button-secondary" href="#admin/evaluations/UC-01/doi-chieu">Đối chiếu từng câu</a></p>
  </section>;
}

/** Tóm tắt trong khung bên của danh sách UC; số liệu đầy đủ nằm ở trang nghiệm thu. */
export function Uc01Summary({ intentAccuracy, intentSubmitted }: { intentAccuracy: number | null; intentSubmitted: number }) {
  const { data, error, loading } = useAdminData<{ runs: Uc01Run[] }>("/admin/evaluations/uc01/runs");
  const current = (data?.runs || []).filter(run => run.readable && run.current_checks);
  const latest = current[0];
  return <div className="uc01-summary">
    {error && <p className="error-inline" role="alert">{error}</p>}
    {loading && !data && <p className="uc01-note" role="status">Đang tải…</p>}
    <dl>
      <div><dt>Lượt gần nhất</dt><dd>{latest ? <><strong>{latest.passed}/{latest.total}</strong> tình huống đạt · {runLabel(latest)}</> : "Chưa có lượt"}</dd></div>
      <div><dt>Qua các lượt</dt><dd>{current.length ? passSummary(current) : "Chưa có"}</dd></div>
      <div><dt>40 câu ý định</dt><dd>{intentSubmitted ? `${formatRatio(intentAccuracy)} đúng · ngưỡng 80%` : "Chưa chấm"}</dd></div>
    </dl>
    <p><a className="button button-primary" href={`#${uc01ReportHash}`}>Mở trang nghiệm thu</a></p>
  </div>;
}
