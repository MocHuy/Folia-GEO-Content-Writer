import { useEffect, useMemo, useRef, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";
import { formatBelow, issueLabel } from "../prompt-generation/issues";
import { intentLabels } from "../prompt-generation/types";
import { Acceptance, CaseDot, Fold, OpenRow, Progress, Row, Rows, RunDialog, RunPicker, type RowContent, type RowStatus } from "./Acceptance";
import type { BrandEvaluationStatus, ScenarioDetail } from "./BrandModelEvaluation";
import {
  CASES, TOKEN_CAP, averageRepairs, caseGoals, caseNames, caseOf, caseStatus, checkNames, criteria, criterionStatus, failedNote, failingCases,
  formatDate, formatNumber, formatRatio, formatSeconds, formatTime, joinHalves, runLabel, runOption, tokenEstimate, type RunCase, type Uc01Run,
} from "./uc01-report-model";

export const uc01ReportHash = "admin/evaluations/UC-01/nghiem-thu";
const intents = ["informational", "navigational", "commercial", "transactional"] as const;
const intentNames: Record<string, string> = { ...intentLabels, ambiguous: "Chưa rõ" };
const shortCase: Record<string, string> = {
  full: "Đầy đủ", "missing-products": "Thiếu SP", "unverified-claim": "Khẳng định", "narrow-industry": "Ngành hẹp", injection: "Chèn lệnh",
};
const phaseNames: Record<string, string> = { extraction: "Trích xuất", generation: "Sinh câu hỏi", dedup: "Lọc trùng" };
const fieldNames: Record<string, string> = {
  name: "tên thương hiệu", products: "sản phẩm", personas: "chân dung khách hàng", competitors: "đối thủ",
  audience: "khách hàng", voice: "giọng văn", website_domains: "tên miền", claims: "khẳng định", description: "giới thiệu",
  aliases: "tên khác", tagline: "khẩu hiệu", forbidden: "nội dung cần tránh",
};
const VISIBLE_RUNS = 6;
const namesOf = (ids: string[]) => `eval case ${ids.map(id => CASES.findIndex(item => item === id) + 1).join(", ")}`;

export function Uc01Report({ path = "", navigate }: { path?: string; navigate: (hash: string) => void }) {
  const runs = useAdminData<{ runs: Uc01Run[] }>("/admin/evaluations/uc01/runs");
  const status = useAdminData<BrandEvaluationStatus>("/admin/evaluations/brand-model");
  const [requestedRun, requestedCase] = path.split("/");
  const readable = useMemo(() => joinHalves((runs.data?.runs || []).filter(run => run.readable)), [runs.data]);
  const current = useMemo(() => readable.filter(run => run.current_checks), [readable]);
  const run = readable.find(item => item.id === requestedRun || item.cases?.some(row => row.run_id === requestedRun)) || readable[0];
  const caseId = CASES.find(id => id === requestedCase);
  const [tab, setTab] = useState("cases");
  const [dialog, setDialog] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const campaign = status.data?.campaign;
  const busy = !!status.data?.progress;
  const running = status.data?.progress?.suite === "intent" || campaign?.state === "running";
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

  const open = (runId: string, id?: string) => navigate(`${uc01ReportHash}/${runId}${id ? `/${id}` : ""}`);
  async function start() {
    setStarting(true);
    setStartError("");
    try {
      await post("/admin/evaluations/brand-model/intent", { confirm_provider: true, include_scenarios: true, token_budget: TOKEN_CAP });
      setDialog(false);
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt nghiệm thu.");
    } finally {
      setStarting(false);
      refreshStatus();
    }
  }

  const intent = status.data?.report.uc01;
  const accuracy = intent?.metrics.intent?.accuracy ?? null;
  const graded = !!intent && intent.status === "measured" && intent.submitted === intent.total && accuracy != null;
  const reviewed = intent?.peer_review?.status === "approved" && !!intent.peer_review.reviewer;
  const loadingRuns = !runs.data && !runs.error;
  const loadingStatus = !status.data && !status.error;
  const rows: RowContent[] = criteria.map((item, position) => {
    const index = position + 1;
    const failing = run ? failingCases(run, item.checks) : [];
    if (item.id === "c5") {
      const value: RowStatus = loadingStatus ? "loading" : !graded ? "none" : accuracy < 0.8 ? "fail" : reviewed ? "pass" : "pending";
      const correct = intent?.metrics.intent?.correct ?? 0;
      return { index, title: item.title, detail: item.rule, status: value, label: value === "pending" ? "Chờ kiểm chéo" : undefined, bar: graded ? [correct, intent.total] : null, count: graded ? `${correct}/${intent.total}` : undefined, unit: "câu",
        note: value === "pending" ? "Vượt ngưỡng, nhãn chuẩn chưa được kiểm chéo." : status.data?.outdated?.intent ? "Lần chấm này dùng lời dặn AI cũ, nên chạy lại." : failing.length ? `Bộ câu sinh ra lệch ý định ở ${namesOf(failing)}.` : undefined };
    }
    const measured = current.map(other => criterionStatus(other, item.checks, item.id)).filter(state => state !== "none");
    const passed = measured.filter(state => state === "pass").length;
    return { index, title: item.title, detail: item.rule, status: run ? criterionStatus(run, item.checks, item.id) : loadingRuns ? "loading" : "none", bar: measured.length ? [passed, measured.length] : null,
      count: measured.length ? `${passed}/${measured.length}` : undefined, unit: "lượt", note: failing.length ? `Trượt ở ${namesOf(failing)}.` : undefined };
  });

  const cases: RowContent[] = CASES.map((id, position) => {
    const row = run && caseOf(run, id);
    const seen = current.map(item => caseOf(item, id)).filter(Boolean) as RunCase[];
    const passed = seen.filter(item => item.passed).length;
    return { index: position + 1, title: caseNames[id], detail: caseGoals[id], status: loadingRuns ? "loading" : caseStatus(row), bar: seen.length ? [passed, seen.length] : null,
      count: seen.length ? `${passed}/${seen.length}` : undefined, unit: "lượt", note: failedNote(row, checkNames) };
  });

  const tabs = [
    { id: "cases", name: "Eval case", content: run ? <div className="acc-part">
      <Cases run={run} rows={cases} caseId={caseId} onOpen={id => open(run.id, id)} />
      <p className="acc-part-foot">Bấm một dòng để xem brief, kết quả và từng kiểm tra. Nhãn bên phải là của lượt đang xem, số đếm tính trên {current.length} lượt, gồm cả các lượt trước khi cải tiến.</p>
    </div> : <p className="acc-note">{loadingRuns ? "Đang tải các lượt đã lưu…" : "Chưa có lượt nào."}</p> },
    { id: "criteria", name: "Tiêu chí chấp nhận", content: <div className="acc-part">
      <Rows label="Tiêu chí của đề bài">{rows.map(row => <Row key={row.title} {...row} />)}</Rows>
      <p className="acc-part-foot">Nhãn bên phải là của lượt đang xem. Thanh và số đếm tính trên {current.length} lượt, gồm cả các lượt trước khi cải tiến.</p>
    </div> },
    { id: "runs", name: "Các lượt", content: <Runs runs={readable} current={current} selected={run?.id} onRun={id => open(id)}
      onCase={(id, name) => { open(id, name); setTab("cases"); }} /> },
    { id: "labels", name: "40 câu ý định", content: <IntentPart status={status.data} /> },
  ];
  return <Acceptance uc="UC-01" cases={cases} criteria={rows} tabs={tabs} tab={tab} onTab={setTab} loading={runs.loading || status.loading}
    onRefresh={() => { runs.refresh(); status.refresh(); }} onRun={() => { setStartError(""); setDialog(true); }}
    running={running || busy} canRun={!!status.data && !status.data.unavailable}
    meta={run ? <><span>5 brief tự tạo, thương hiệu hư cấu</span><span>{formatNumber(run.tokens)} token</span></> : !loadingRuns && <span>Chưa có lượt nghiệm thu</span>}
    picker={run && <RunPicker value={run.id} options={readable.map(item => ({ id: item.id, label: runOption(readable, item) }))} onChange={id => open(id)} />}
    notices={<>
      {status.data?.unavailable && <p className="acc-note" role="status">{status.data.unavailable} Vẫn xem được các lượt đã lưu.</p>}
      {running && <RunProgress status={status.data!} />}
      {campaign?.state === "interrupted" && !running && <p className="acc-note" data-tone="warning" role="status">
        Lượt chạy gần nhất từ trang này bị dừng vì {campaign.error === "token_budget_exhausted" ? "chạm trần token" : "gặp lỗi giữa chừng"}. Phần chưa xong không tính đạt hoặc trượt.</p>}
      {(runs.error || status.error) && <p className="error-inline" role="alert">{runs.error || status.error}</p>}
    </>}>
    <RunDialog open={dialog} onOpenChange={setDialog} uc="UC-01" content="40 câu có nhãn ý định, rồi 5 brief qua trích xuất, sinh câu và lọc trùng"
      missing="Các lượt cũ chưa gồm 40 câu ý định" estimate={tokenEstimate(readable)} cap={TOKEN_CAP} model={status.data?.model || null}
      busy={starting} error={startError} onConfirm={() => void start()} />
  </Acceptance>;
}

function RunProgress({ status }: { status: BrandEvaluationStatus }) {
  const { progress, campaign } = status;
  const scenarios = progress?.phase === "scenarios" || campaign?.phase === "scenarios";
  const done = scenarios ? campaign?.scenarios_completed ?? 0 : progress?.completed ?? campaign?.intent_completed ?? 0;
  return <Progress text={scenarios ? `Đang chạy eval case ${Math.min(done + 1, 5)}/5` : `Đang chấm 40 câu ý định, xong ${done}/40`}
    value={scenarios ? 40 + done * 8 : done} max={80} charged={campaign?.charged_tokens ?? 0} cap={campaign?.token_budget ?? TOKEN_CAP} />;
}

function passSummary(runs: Uc01Run[]) {
  const total = runs.reduce((sum, run) => sum + (run.total || 0), 0);
  if (!total) return "Chưa có lượt";
  const full = runs.filter(run => run.total === 5 && run.passed === 5).length;
  return `${runs.reduce((sum, run) => sum + (run.passed || 0), 0)}/${total} eval case đạt, ${full}/${runs.length} lượt đạt đủ 5`;
}

function Cases({ run, rows, caseId, onOpen }: { run: Uc01Run; rows: RowContent[]; caseId?: string; onOpen: (id?: string) => void }) {
  return <Rows label="Eval case của đề bài">{CASES.map((id, position) => <OpenRow key={id} {...rows[position]}
    open={caseId === id} onToggle={() => onOpen(caseId === id ? undefined : id)}>
    <CaseDetail key={`${run.id}/${id}`} runId={caseOf(run, id)?.run_id || run.id} caseId={id} row={caseOf(run, id)} />
  </OpenRow>)}</Rows>;
}

function Runs({ runs, current, selected, onRun, onCase }: {
  runs: Uc01Run[]; current: Uc01Run[]; selected?: string; onRun: (id: string) => void; onCase: (id: string, name: string) => void;
}) {
  const [all, setAll] = useState(false);
  if (!runs.length) return <p className="acc-note">Chưa có lượt nghiệm thu nào.</p>;
  return <div className="acc-part">
    <p className="acc-part-head"><strong>{passSummary(current)}</strong></p>
    <div className="table-scroll"><table className="acc-table">
      <thead><tr><th scope="col">Lượt</th>{CASES.map((id, position) => <th scope="col" key={id} className="dot">{position + 1}. {shortCase[id]}</th>)}
        <th scope="col" className="num">Đạt</th><th scope="col" className="num">Hợp lệ schema</th><th scope="col" className="num">Sửa lỗi mỗi bước</th>
        <th scope="col" className="num">Token</th><th scope="col" className="num">Mỗi lượt gọi</th></tr></thead>
      <tbody>{(all ? runs : runs.slice(0, VISIBLE_RUNS)).map(item => <tr key={item.id} data-selected={item.id === selected || undefined}>
        <th scope="row"><button type="button" className="acc-run-link" aria-pressed={item.id === selected} onClick={() => onRun(item.id)}>{runLabel(runs, item)}</button></th>
        {CASES.map(id => <td key={id} className="dot"><CaseDot name={caseNames[id]} passed={caseOf(item, id)?.passed} onClick={() => onCase(item.id, id)} /></td>)}
        <td className="num"><strong>{item.passed}/{item.total}</strong></td>
        <td className="num">{item.schema_checked ? `${item.schema_valid}/${item.schema_checked}` : "Chưa có"}</td>
        <td className="num">{averageRepairs(item)?.toLocaleString("vi-VN", { maximumFractionDigits: 1 }) ?? "Chưa có"}</td>
        <td className="num">{formatNumber(item.tokens)}</td><td className="num">{formatSeconds(item.latency_ms_mean)}</td>
      </tr>)}</tbody>
    </table></div>
    <p className="acc-part-foot">{runs.length > VISIBLE_RUNS && <button type="button" className="button button-secondary button-small" onClick={() => setAll(value => !value)}>
      {all ? "Thu gọn" : `Hiện thêm ${runs.length - VISIBLE_RUNS} lượt cũ`}</button>}
      <span>Bấm một chấm để mở eval case.</span></p>
  </div>;
}

function CaseDetail({ runId, caseId, row }: { runId: string; caseId: string; row?: RunCase }) {
  const { data, error } = useAdminData<{ cases: ScenarioDetail[] }>(`/admin/evaluations/uc01/runs/${encodeURIComponent(runId)}`);
  const detail = data?.cases.find(item => item.id === caseId);
  const [intent, setIntent] = useState("all");
  if (error) return <p className="error-inline" role="alert">{error}</p>;
  if (!data) return <p className="acc-note" role="status">Đang tải chi tiết…</p>;
  if (!detail?.available || !row) return <p className="acc-note">Lượt này chưa có kết quả cho eval case này.</p>;
  const profile = detail.profile;
  const claims = Array.isArray(profile.attributes.claims) ? profile.attributes.claims as { text: string; status: string }[] : [];
  const matched = profile.provenance.filter(item => item.matched).length;
  const profileOnly = caseId === "missing-products" || caseId === "unverified-claim";
  return <>
    <dl className="acc-facts">
      <div><dt>Số lần sửa</dt><dd>trích xuất {row.extraction_repairs ?? "chưa có"}{!profileOnly && `, kế hoạch ${row.planning_repairs ?? "chưa có"}, sinh câu ${row.generation_repairs ?? "chưa có"}`}</dd></div>
      {!profileOnly && <div><dt>Vòng lọc trùng</dt><dd>{row.dedup_rounds ?? 0}</dd></div>}
      {!profileOnly && <div><dt>Cosine lớn nhất</dt><dd>{detail.summary.max_similarity == null ? "Chưa có" : formatBelow(detail.summary.max_similarity)}</dd></div>}
    </dl>
    <ul className="acc-checks" aria-label="Kiểm tra">{detail.checks.map(check => <li key={check.id} data-status={check.passed == null ? "none" : check.passed ? "pass" : "fail"}>
      <span>{check.title}<span className="sr-only">: {check.passed == null ? "không áp dụng" : check.passed ? "đạt" : "chưa đạt"}</span></span><small>{check.evidence || check.expected}</small></li>)}</ul>
    <div>
      {!!detail.reasons.length && <Fold title="Lý do dừng" open><ul>{detail.reasons.map((reason, index) => {
        const match = /^\/prompts\/(\d+)/.exec(reason.path);
        const prompt = match ? detail.prompts[Number(match[1])] : undefined;
        return <li key={index}>{reason.message && reason.message !== reason.code ? reason.message : issueLabel(reason.code)}{prompt && <q>{prompt.id}: {prompt.text}</q>}</li>;
      })}</ul></Fold>}
      {!!detail.warnings.length && <Fold title="Cần rà" count={`${detail.warnings.length} điểm`}><ul>{detail.warnings.map(text => <li key={text}>{text}</li>)}</ul></Fold>}
      {!!detail.auto_dropped?.length && <Fold title="Câu tự bỏ vì trùng câu trả lời" count={`${detail.auto_dropped.length} câu`}><ul>{detail.auto_dropped.map(item => <li key={item.id}>
        Bỏ {item.id}, giữ {item.kept_id}{item.similarity != null && <>, cosine {formatBelow(item.similarity)}</>}{item.reason === "uncertain" && <>, bộ rà cặp chưa phân biệt được</>}.{item.reviewer_reason && <> Bộ rà cặp: {item.reviewer_reason}</>}
        <q>{item.id}: {item.text}</q><q>{item.kept_id}: {item.kept_text}</q></li>)}</ul></Fold>}
      <Fold title="Brief và hồ sơ trích xuất" count={`${matched}/${profile.provenance.length} trích đoạn khớp`}>
        <blockquote className="acc-brief">{detail.input.brief}</blockquote>
        <dl className="acc-list">
          <div><dt>Chủ đề</dt><dd>{detail.input.topics.join(", ") || "Chưa có"}</dd></div>
          <div><dt>Thiếu thông tin</dt><dd>{profile.missing_info.length ? profile.missing_info.map(key => fieldNames[key] || key).join(", ") : "Không"}</dd></div>
          {!!profile.clarification_questions.length && <div><dt>Câu hỏi làm rõ</dt><dd>{profile.clarification_questions.map(item => <p key={item.field}>{item.question}</p>)}</dd></div>}
          {!!claims.length && <div><dt>Khẳng định</dt><dd>{claims.map(claim => <p key={claim.text}>{claim.text}, {claim.status === "unverified" ? "chưa kiểm chứng" : claim.status}</p>)}</dd></div>}
        </dl>
      </Fold>
      {!profileOnly && <Fold title={detail.final_available ? "Bộ câu hỏi" : "Bộ câu hỏi ứng viên, lọc trùng chưa xong"} count={`${detail.prompts.length} câu`}>
        <div className="acc-filter" role="group" aria-label="Lọc theo ý định">
          {["all", ...intents].map(key => <button key={key} type="button" aria-pressed={intent === key} onClick={() => setIntent(key)}>
            {key === "all" ? "Tất cả" : intentNames[key]} {detail.prompts.filter(item => key === "all" || item.intent === key).length}</button>)}
        </div>
        <div className="acc-prompts" tabIndex={0} role="group" aria-label="Danh sách câu hỏi"><table className="acc-table">
          <thead><tr><th scope="col">Câu hỏi</th><th scope="col">Ý định</th></tr></thead>
          <tbody>{detail.prompts.filter(item => intent === "all" || item.intent === intent).map(item => <tr key={item.id}><td>{item.text}</td><td>{intentNames[item.intent] || item.intent}</td></tr>)}</tbody>
        </table></div>
      </Fold>}
      {!!detail.trace.length && <Fold title="Dấu vết xử lý" count={`${detail.trace.length} bước`}><ol>{detail.trace.map((step, index) => <li key={index}>
        {phaseNames[step.phase || "extraction"] || step.phase}: <code>{step.event}</code>{step.attempt != null && `, lần ${step.attempt}`}</li>)}</ol></Fold>}
    </div>
  </>;
}

function IntentPart({ status }: { status?: BrandEvaluationStatus }) {
  const score = status?.report.uc01;
  if (!score?.submitted) return <p className="acc-note">Chưa chấm 40 câu ý định.</p>;
  const matrix = score.confusion_matrix;
  const reviewer = score.peer_review?.status === "approved" ? score.peer_review.reviewer : null;
  return <div className="acc-part">
    <p className="acc-part-head"><span><strong>{formatRatio(score.metrics.intent?.accuracy ?? null)} đúng</strong>, ngưỡng 80%.{" "}
      {reviewer ? `Nhãn chuẩn đã được ${reviewer} kiểm chéo.` : "Nhãn chuẩn do nhóm soạn, chưa kiểm chéo."}</span>
      <a className="button button-secondary button-small" href="#admin/evaluations/UC-01/doi-chieu">Đối chiếu từng câu</a></p>
    {matrix && <Rows label="Độ chính xác theo ý định">{intents.map(expected => {
      const line = matrix[expected] ?? {};
      const total = Object.values(line).reduce((sum, value) => sum + value, 0);
      const missed = [...intents, "ambiguous"].filter(key => key !== expected && line[key]).map(key => `${line[key]} câu thành ${intentNames[key].toLowerCase()}`);
      return <Row key={expected} title={intentNames[expected]} detail={missed.length ? `Nhầm ${missed.join(", ")}` : "Không nhầm câu nào"}
        bar={[line[expected] ?? 0, total]} count={`${line[expected] ?? 0}/${total}`} unit="câu" />;
    })}</Rows>}
    <p className="acc-part-foot">{score.recording.recorded_at && `Chấm ngày ${formatDate(score.recording.recorded_at)}`}{score.measurement_kind === "stub" && ", client giả lập"}{status?.outdated?.intent && ". Lần chấm này dùng lời dặn AI cũ, nên chạy lại"}</p>
  </div>;
}

/** Ô kết quả ở danh sách UC: lượt gần nhất đã chạy đủ 5 eval case. */
export function Uc01Result() {
  const { data, error } = useAdminData<{ runs: Uc01Run[] }>("/admin/evaluations/uc01/runs");
  const latest = joinHalves((data?.runs || []).filter(run => run.readable)).find(run => run.total === CASES.length);
  return <>{latest ? `${latest.passed}/${latest.total} đạt` : error ? "Không tải được" : data ? "Chưa có lượt đủ 5 ca" : "Đang tải…"}</>;
}

/** Tóm tắt trong khung bên của danh sách UC; số liệu đầy đủ nằm ở trang nghiệm thu. */
export function Uc01Summary({ intentAccuracy, intentSubmitted }: { intentAccuracy: number | null; intentSubmitted: number }) {
  const { data, error, loading } = useAdminData<{ runs: Uc01Run[] }>("/admin/evaluations/uc01/runs");
  const current = joinHalves((data?.runs || []).filter(run => run.readable && run.current_checks));
  const latest = current[0];
  return <div className="acc-summary">
    {error && <p className="error-inline" role="alert">{error}</p>}
    {loading && !data && <p className="acc-note" role="status">Đang tải…</p>}
    <dl>
      <div><dt>Lượt gần nhất</dt><dd>{latest ? <><strong>{latest.passed}/{latest.total}</strong> eval case đạt, {formatTime(latest.started_at)}</> : "Chưa có lượt"}</dd></div>
      <div><dt>Qua các lượt</dt><dd>{passSummary(current)}</dd></div>
      <div><dt>40 câu ý định</dt><dd>{intentSubmitted ? `${formatRatio(intentAccuracy)} đúng, ngưỡng 80%` : "Chưa chấm"}</dd></div>
    </dl>
    <p><a className="button button-primary" href={`#${uc01ReportHash}`}>Mở trang nghiệm thu</a></p>
  </div>;
}
