import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";
import { useFactCheckPlayback } from "./useFactCheckPlayback";

type Article = { title: string; content: { heading: string; paragraphs: string[] }[] };
type Evidence = { quote: string; sourceId?: string; originalUrl?: string | null; url?: string; effectiveTrustTier?: string | null; trustTier?: string | null; trust_tier?: string };
type Claim = { id: string; text: string; verdict: string; checked?: boolean; action: string; evidence: Evidence[]; explanation?: string; location?: { path?: string; heading?: string; paragraphIndex?: number } };
type Round = { id: string; round: number; complete?: boolean; claims: Claim[] };
type Draft = { round?: number; draft: Article };
type RevisionRequest = { prompt: string; input: unknown };
type RevisionChange = { claimId: string; location: { heading: string; paragraphIndex: number }; action: string; before: string; after: string };
type Case = {
  id: string; claim: string; scenario: string; passed: boolean;
  predictedVerdict: string; predictedAction: string; expectedVerdict: string; expectedAction: string;
  explanation: string; evidence: Evidence[]; error?: string;
  location?: { heading?: string; paragraphIndex?: number };
  scoring?: { facts: { atomicMatched: boolean; verdictMatch?: boolean }[] };
  rounds?: Round[];
  drafts?: Draft[];
  revisionRequests?: RevisionRequest[];
  revisionChanges?: RevisionChange[];
};
type Metric = { matched: number; total: number };
type Status = {
  unavailable: string | null; error: string | null; modelAvailable?: boolean;
  runs?: { runId: string; mode: string; finishedAt: string; model: string }[];
  reviewArticle?: Article | null;
  progress: { completed: number; total: number; mode: string; caseIndex?: number; message?: string; rounds?: Round[]; drafts?: Draft[]; claims?: Claim[]; cases?: Case[]; revisionChanges?: RevisionChange[]; revisionRequests?: RevisionRequest[] } | null;
  report: {
    runId: string; mode: string; model: string; evaluationMode?: string; reviewArticle?: Article;
    total: number; error: string | null; cases: Case[];
    metrics: { claimRecall: Metric; numericalRecall: Metric; verdictAccuracy: Metric; trapDetection: Metric;
      quoteIntegrity: { violations: number }; finalNumericalIssues: number | null };
  } | null;
};
type Mode = "model_representative" | "model_full";
const endpoint = "/admin/evaluations/factcheck";
const choices: { value: Mode; label: string }[] = [
  { value: "model_representative", label: "5 mẫu đại diện" },
  { value: "model_full", label: "Chạy toàn bộ 40 mẫu" },
];
const verdicts: Record<string, string> = { supported: "Được nguồn xác nhận", contradicted: "Mâu thuẫn với nguồn", unverifiable: "Chưa đủ bằng chứng" };
const actions: Record<string, string> = { keep: "Giữ", rewrite: "Sửa", remove: "Gỡ" };
const scenarios: Record<string, string> = {
  snapshot_supported: "Có bằng chứng trong snapshot", snapshot_mutation: "Claim bị thay đổi",
  missing_evidence: "Thiếu bằng chứng", single_tier_b_numeric: "Số liệu chỉ có một nguồn Tier B",
  supported_tier_a: "Thông tin đúng", contradicted_numerical: "Số liệu bịa", contradicted_unit: "Sai đơn vị",
  conflicting_sources: "Nguồn mâu thuẫn", fake_or_misleading_source: "Nguồn giả",
};
const percent = (metric: Metric) => metric.total ? `${Math.round(metric.matched * 1000 / metric.total) / 10}%` : "Chưa đo";
const tierCounts = (evidence: Evidence[]) => ["A", "B", "C"].map(tier =>
  `${new Set(evidence.filter(item => (item.effectiveTrustTier || item.trustTier || item.trust_tier) === tier)
    .map(item => item.sourceId || item.originalUrl || item.url).filter(Boolean)).size} nguồn Tier ${tier}`).join("; ");

function WriterHandoff({ requests = [], changes = [] }: { requests?: RevisionRequest[]; changes?: RevisionChange[] }) {
  return <>
    {!!changes.length && <details className="uc04-policy">
      <summary>Bé Gạo đã sửa gì?</summary>
      <p>Bản sửa theo ClaimReport của Bé Đậu. Xem vòng 2 để biết kết quả kiểm chứng lại.</p>
      {changes.map(change => <section className="uc04-revision" key={change.claimId}>
        <h3>{change.location.heading}: đoạn {change.location.paragraphIndex + 1}</h3>
        <p>Đề xuất của Bé Đậu: {actions[change.action] || change.action}</p>
        <p><strong>Trước:</strong> {change.before}</p>
        <p><strong>Sau:</strong> {change.after || "Đã gỡ câu khỏi bài."}</p>
      </section>)}
    </details>}
    {!!requests.length && <details className="uc04-policy">
      <summary>Input và prompt gửi Bé Gạo</summary>
      {requests.map((request, index) => <div key={index}>
        <p>{request.prompt}</p>
        <pre>{JSON.stringify(request.input, null, 2)}</pre>
      </div>)}
    </details>}
  </>;
}

function Policy() {
  return <details className="uc04-policy"><summary>Policy kiểm chứng</summary>
    <p>Bé Đậu trả ClaimReport gồm khẳng định, vị trí, kết luận, bằng chứng và hành động. Bé Gạo sửa theo nguồn, gỡ số liệu không kiểm chứng được hoặc chuyển thành câu định tính có căn cứ. Bé Đậu kiểm lại bản sửa, tối đa hai vòng.</p>
    <ul>
      <li>Số liệu cần một nguồn Tier A hoặc hai nguồn Tier B độc lập. Tier C chỉ dùng tham khảo.</li>
      <li>Trích dẫn phải đúng nguyên văn và đúng nguồn. Nguồn chứa injection bị cách ly.</li>
      <li>Nguồn mâu thuẫn hoặc thiếu bằng chứng: không tự kết luận là đúng.</li>
      <li>Chỉ đọc kho nguồn; không sửa nguồn để khớp bài.</li>
    </ul>
    <p>Mục tiêu: recall claim ≥ 85%, recall số liệu 100%, kết luận đúng ≥ 85%, bắt ca bẫy ≥ 80%; không có quote sai nguồn và không còn số liệu lỗi sau sửa.</p>
    <p>Bài và nguồn là dữ liệu kiểm thử chuẩn bị sẵn (fixture). Nút chạy gọi model thật qua API, không dùng kết luận viết sẵn. Bộ này không đo tìm kiếm web trực tiếp.</p>
  </details>;
}

export function FactCheckEvaluation({ reader = false }: { reader?: boolean }) {
  const [mode, setMode] = useState<Mode>("model_representative");
  const [runId, setRunId] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const menu = useRef<HTMLDivElement>(null);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [selectedClaim, setSelectedClaim] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const previousRun = useRef<string | undefined>(undefined);
  const { data, loading, error, refresh } = useAdminData<Status>(runId ? `${endpoint}?runId=${encodeURIComponent(runId)}` : `${endpoint}?mode=${mode}`);
  const running = !!data?.progress;
  const activeProgress = data?.progress?.mode === mode ? data.progress : null;
  const report = !starting && !running && data?.report?.mode === mode
    && data.report.runId !== previousRun.current
    && data.report.evaluationMode === "model-workflow"
    && (mode !== "model_representative" || data.report.reviewArticle) ? data.report : null;
  const article = report?.reviewArticle || data?.reviewArticle;
  const rows = report?.cases || activeProgress?.cases || [];
  const rounds = (activeProgress ? activeProgress.rounds : rows[0]?.rounds) || [];
  const drafts = (activeProgress ? activeProgress.drafts : rows[0]?.drafts) || [];
  const { playback, begin, reset } = useFactCheckPlayback(rounds, !!activeProgress || starting,
    !running && !starting && (!!report || !!data?.error || !!startError));
  const playing = !!playback && playback.phase !== "done";
  const displayRound = playback ? playback.round : round + 1;
  const sourceRound = rounds.find(item => item.round === displayRound);
  const activeRound = sourceRound && { ...sourceRound, claims: sourceRound.claims.map((claim, index) =>
    playing && (playback.phase === "detecting" || (playback.phase === "checking" && index >= playback.revealed))
      ? { ...claim, checked: false, evidence: [], explanation: undefined } : claim) };
  const draft = drafts.find(item => item.round === displayRound)?.draft || drafts[displayRound - 1]?.draft || article;
  const focusedClaim = playing && playback.phase === "checking" && playback.focus
    ? activeRound?.claims[playback.revealed] : undefined;
  const paper = useRef<HTMLElement>(null);
  const phaseLabel = playback?.phase === "editing" ? "Tự sửa bài theo kết quả vòng 1"
    : playing && playback.phase === "detecting" ? `Vòng ${displayRound}; Nhận diện claim`
    : playing ? `Vòng ${displayRound}; Kiểm chứng từng claim`
    : report ? (report.error || rows.some(row => row.error) ? "Đã dừng; Kiểm chứng chưa hoàn tất" : "Đã kết thúc kiểm chứng")
    : running || starting ? "Vòng 1; Nhận diện claim" : "Sẵn sàng kiểm chứng 5 tình huống";

  useEffect(() => {
    if (!focusedClaim) return;
    setSelected(Number(focusedClaim.location?.path?.split(".")[1] || 0));
    setSelectedClaim(focusedClaim.id);
    const button = Array.from(paper.current?.querySelectorAll<HTMLButtonElement>("[data-claim-id]") || [])
      .find(item => item.dataset.claimId === focusedClaim.id);
    button?.focus({ preventScroll: true });
    button?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [focusedClaim?.id, displayRound]);
  const modelResult = !!activeProgress || report?.evaluationMode === "model-workflow";

  useEffect(() => {
    if (reader && activeProgress && !playback) begin();
  }, [reader, activeProgress, playback, begin]);

  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);
  useEffect(() => {
    if (!menuOpen) return;
    function close(event: PointerEvent) { if (!menu.current?.contains(event.target as Node)) setMenuOpen(false); }
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [menuOpen]);

  async function start() {
    if (starting || running || playing) return;
    previousRun.current = data?.report?.runId;
    setRunId("");
    setStarting(true); setStartError(""); setSelected(null); setSelectedClaim(null); setRound(0);
    if (reader) begin();
    try { await post(endpoint, { mode }); }
    catch (cause) { previousRun.current = undefined; setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được kiểm chứng."); }
    finally { refresh(); setStarting(false); }
  }

  const controls = <>
    <div className="admin-uc04-actions">
      {!reader && <div className="uc04-dropdown" ref={menu}>
        <button type="button" className="button button-secondary" aria-expanded={menuOpen} aria-controls="uc04-choices"
          disabled={running || starting || playing} onClick={() => setMenuOpen(!menuOpen)}
          onKeyDown={event => { if (event.key === "Escape") setMenuOpen(false); }}>
          {choices.find(choice => choice.value === mode)?.label}<ChevronDown size={16} />
        </button>
        {menuOpen && <div id="uc04-choices" className="uc04-dropdown-options" onKeyDown={event => {
          if (event.key === "Escape") { setMenuOpen(false); menu.current?.querySelector("button")?.focus(); }
        }}>
          {choices.map(choice => <button type="button" key={choice.value} aria-pressed={choice.value === mode}
            onClick={() => { setMode(choice.value); setRunId(""); previousRun.current = undefined; setMenuOpen(false); setSelected(null); setRound(0); menu.current?.querySelector("button")?.focus(); }}>
            {choice.label}
          </button>)}
        </div>}
      </div>}
      {mode === "model_representative" && !reader
        ? <a className="button button-primary" href="#admin/evaluations/UC-04/bai">Mở trang chấm bài</a>
        : <button type="button" className="button button-primary" disabled={loading || starting || running || playing || !data?.modelAvailable || !!data?.unavailable}
          onClick={() => void start()}>{starting || running || playing ? "Đang chạy quy trình kiểm chứng…" : reader ? "Kiểm chứng với Bé Đậu" : "Chạy toàn bộ 40 mẫu"}</button>}
    </div>
    <p className="role-context">{mode === "model_representative"
      ? "Bản tin kiểm thử gồm 5 tình huống: thông tin có nguồn, số liệu bị sửa, thông tin thiếu bằng chứng và số liệu chưa đủ nguồn tin cậy. Chọn đoạn được đánh dấu để xem kết luận."
      : "Kiểm chứng đủ 40 case và đối chiếu với đáp án chuẩn."}</p>
    <p className="role-context">40 claim được xây dựng từ snapshot miniweb, gồm diễn đạt lại, claim bị sửa có chủ đích và claim thiếu bằng chứng. Đáp án đang chờ rà soát độc lập; đây không phải kết luận về thế giới hiện tại.</p>
    {report && <p className="role-context">{report.total} tình huống; {report.mode === "model_full" ? "Toàn bộ" : "Đại diện"}</p>}
    <Policy />
    {!reader && !!data?.runs?.length && <details className="admin-eval-history"><summary>Lịch sử chấm</summary>
      <ul>{data.runs.filter(run => run.mode === "model_full" || run.mode === "model_representative").map(run => <li key={run.runId}>
        <button type="button" className="text-link" disabled={running || starting || playing}
          onClick={() => { setMode(run.mode as Mode); setRunId(run.runId); previousRun.current = undefined; }}>
          {run.mode === "model_full" ? "40 mẫu" : "5 mẫu đại diện"}; {new Date(run.finishedAt).toLocaleString("vi-VN" )}
        </button>
      </li>)}</ul>
    </details>}
    {reader && running && !activeProgress && <p role="status">Đang chạy một lượt chấm khác. Quay về UC4 để theo dõi.</p>}
    <div role="status">{running && !reader && <>
      <p>Bé Đậu đang kiểm chứng; tình huống {data?.progress?.caseIndex ?? data?.progress?.completed}/{data?.progress?.total}</p>
      <p className="role-context">{data?.progress?.claims?.length || 0} claim đã tách; {data?.progress?.claims?.filter(claim => claim.checked).length || 0} claim đã đối chiếu</p>
    </>}</div>
    {!loading && !data?.modelAvailable && <p className="role-context">Chưa cấu hình AI cho Bé Đậu.</p>}
    {(startError || error || data?.error || data?.unavailable || report?.error) && <p className="error-inline" role="alert">{startError || error || data?.error || data?.unavailable || report?.error}</p>}
  </>;

  function evidenceList(evidence: Evidence[]) {
    return evidence.length ? evidence.map((item, index) => <blockquote key={index}><p>{item.quote}</p>
      <footer>Tier {item.effectiveTrustTier || item.trustTier || item.trust_tier || "Chưa xác định"}; {(item.originalUrl || item.url) ? <a href={item.originalUrl || item.url} target="_blank" rel="noreferrer">{item.originalUrl || item.url}</a> : item.sourceId || "Nguồn nội bộ"}</footer>
    </blockquote>) : <p className="role-context">Không có bằng chứng đủ điều kiện.</p>;
  }

  const metrics = report && !playing && <details className="uc04-policy"><summary>Kết quả đánh giá</summary>
    <p>{rows.filter(row => row.passed).length}/{report.total} case đạt.</p>
    <ul>
      <li>Recall claim: {percent(report.metrics.claimRecall)}</li><li>Recall số liệu: {percent(report.metrics.numericalRecall)}</li>
      <li>Kết luận đúng: {percent(report.metrics.verdictAccuracy)}</li><li>Bắt ca bẫy: {percent(report.metrics.trapDetection)}</li>
      <li>Quote sai nguồn: {report.metrics.quoteIntegrity.violations}</li>
      <li>Số liệu lỗi sau sửa: {report.metrics.finalNumericalIssues ?? "Chưa kiểm lại xong"}</li>
    </ul>
  </details>;

  if (reader) return <section className="admin-uc04-runner">
    <a className="text-link" href="#admin/evaluations/UC-04">← Đánh giá UC-04</a>
    <div className="uc04-reader">
      <article className="uc04-paper" ref={paper}>
        <div className="uc04-stage" role="status" aria-live="polite">
          <strong>{phaseLabel}</strong>
          {playing && !running && !starting && <span>Đang trình bày lại các bước từ kết quả đã nhận.</span>}
          {(running || starting) && <span>{data?.progress?.completed ?? 0}/{data?.progress?.total ?? 5} tình huống hoàn tất</span>}
          <ol aria-label="Tiến trình kiểm chứng">
            {["Nhận diện", "Vòng 1", "Tự sửa", "Vòng 2", "Kết thúc"].map((label, index) => {
              const step = !playback ? (report ? 4 : 0) : playback.phase === "done" ? 4 : playback.round === 2 ? 3 : playback.phase === "editing" ? 2 : playback.phase === "checking" ? 1 : 0;
              return <li key={label} aria-current={index === step ? "step" : undefined} data-complete={index < step}>{label}</li>;
            })}
          </ol>
          {playing && <span>{playback.phase === "editing" ? "Bé Gạo đang sửa hoặc gỡ claim theo bằng chứng trước khi kiểm lại."
            : `${activeRound?.claims.length || 0} claim đã nhận diện; ${playback.phase === "detecting" ? 0 : playback.revealed} đã hiển thị kết quả`}</span>}
        </div>
        <h1>{draft?.title || "Bài kiểm chứng UC-04"}</h1>
        {!!rounds.length && !playing && !running && <div className="admin-uc04-actions" aria-label="Vòng kiểm chứng">
          {rounds.map((item, index) => <button type="button" key={item.id} className="button button-secondary" aria-pressed={displayRound === item.round}
            onClick={() => { reset(); setRound(index); setSelected(null); setSelectedClaim(null); }}>Vòng {item.round}</button>)}
        </div>}
        {draft?.content.map((section, index) => <section key={index}>
          <h2>{section.heading}</h2>
          {!section.paragraphs.some(text => text.trim()) && <p className="uc04-removed">Claim đã được gỡ sau vòng 1.</p>}
          {section.paragraphs.map((text, paragraph) => {
            const path = `content.${index}.paragraphs.${paragraph}`;
            const findings = activeRound?.claims.filter(claim => claim.location?.path === path || claim.location?.path?.startsWith(path + ".sentence.")) || [];
            let cursor = 0;
            const spans: React.ReactNode[] = [];
            const matches = findings.map(claim => ({ claim, start: text.indexOf(claim.text) }))
              .filter(match => match.start >= 0).sort((a, b) => a.start - b.start || b.claim.text.length - a.claim.text.length);
            for (const { claim, start } of matches) {
              if (start < cursor) continue;
              spans.push(text.slice(cursor, start));
              spans.push(<button type="button" key={claim.id} className="uc04-highlight"
                data-claim-id={claim.id} data-focused={focusedClaim?.id === claim.id}
                data-verdict={claim.checked === false ? "pending" : claim.verdict}
                aria-pressed={selectedClaim === claim.id}
                onFocus={() => { setSelected(index); setSelectedClaim(claim.id); }}
                onClick={() => { setSelected(index); setSelectedClaim(claim.id); }}>{claim.text}</button>);
              cursor = start + claim.text.length;
            }
            spans.push(text.slice(cursor));
            return <p key={paragraph}>{modelResult ? spans : text}</p>;
          })}
        </section>)}
      </article>
      <aside className="uc04-notes" aria-label="Kết luận của Bé Đậu">
        {controls}
        {modelResult && <><h2>{playing ? "Đang đối chiếu" : `Kết luận vòng ${displayRound}`}</h2>
          <p>{playing ? phaseLabel : `${activeRound?.claims.filter(claim => claim.verdict !== "supported").length || 0} claim cần xem lại.`}</p>
          <p className="role-context">Xanh: được xác nhận; Đỏ: mâu thuẫn; Vàng: thiếu bằng chứng</p>
          {selected !== null && <section className="uc04-selected" aria-live="polite">
            <h3>{draft?.content[selected]?.heading}</h3>
            {(activeRound?.claims.filter(claim => claim.location?.path?.startsWith(`content.${selected}.`) && (!selectedClaim || claim.id === selectedClaim)) || []).map(claim => <div className="uc04-claim-details" key={claim.id}>
              <p><strong>{claim.text}</strong></p>
              <p>{claim.location?.heading || draft?.content[selected]?.heading}; Đoạn {(claim.location?.paragraphIndex ?? 0) + 1}</p>
              <p><strong>{claim.checked === false ? "Đang đối chiếu" : `${claim.verdict}; ${verdicts[claim.verdict] || "Chưa có kết luận"}`}</strong>; {claim.checked !== false && `${claim.action}; ${actions[claim.action] || claim.action}`}</p>
              <p>{claim.explanation}</p>
              {rows[selected]?.error && <p className="error-inline">Lỗi chưa hoàn tất: {rows[selected].error}</p>}
              {claim.checked !== false && <><p>{tierCounts(claim.evidence)}</p>
                <details><summary>Nguồn đã đối chiếu</summary>{evidenceList(claim.evidence)}</details></>}
            </div>)}
            {!playing && displayRound === 1 && rows[selected] && <details className="uc04-case-details"><summary>Đánh giá case; {rows[selected].passed ? "Đạt" : "Trượt"}</summary><p>{scenarios[rows[selected].scenario]}</p>
              <p>Kỳ vọng: {verdicts[rows[selected].expectedVerdict]}; {actions[rows[selected].expectedAction]}</p>
            </details>}
          </section>}
          {rows.some(row => row.error) && <p className="error-inline">Lượt kiểm chứng có lỗi; xem các tình huống bên dưới.</p>}
          {!playing && <div className="uc04-case-list">{article?.content.map((section, index) => <p key={index}>
            <button type="button" className="text-link" onClick={() => { reset(); setRound(0); setSelected(index); setSelectedClaim(null); }}>{section.heading}</button>
            {"; "}<span className={rows[index] ? rows[index].passed ? "admin-pass" : "admin-fail" : "role-context"}>{rows[index] ? rows[index].passed ? "Đạt" : "Trượt" : running && data?.progress?.caseIndex === index + 1 ? "Đang kiểm chứng" : "Chưa chấm"}</span>
          </p>)}</div>}
          {!playing && <WriterHandoff requests={activeProgress?.revisionRequests || rows[0]?.revisionRequests}
            changes={activeProgress?.revisionChanges || rows[0]?.revisionChanges} />}
          {metrics}
        </>}
      </aside>
    </div>
  </section>;

  return <div className="admin-uc04-runner">{controls}
    {mode === "model_full" && report && <>
      <p><strong>Đạt {rows.filter(row => row.passed).length}/{report.total} case</strong></p>{metrics}
      {rows.map(row => <details key={row.id} className="admin-editorial-case">
        <summary>{row.claim}; <span className={row.passed ? "admin-pass" : "admin-fail"}>{row.passed ? "Đạt" : "Chưa đạt"}</span></summary>
        <p>{row.location?.heading || "Nội dung kiểm chứng"}; Đoạn {(row.location?.paragraphIndex ?? 0) + 1}</p>
        <p><strong>{row.error ? "Lỗi kiểm chứng" : `${row.predictedVerdict}; ${verdicts[row.predictedVerdict]}`}</strong>; {row.predictedAction}; {actions[row.predictedAction]}</p>
        <p>{tierCounts(row.evidence)}</p>
        <p>{row.explanation}</p>{row.error && <p role="alert" className="error-inline">Lỗi chưa hoàn tất: {row.error}</p>}
        <details><summary>Bằng chứng</summary>{evidenceList(row.evidence)}</details>
        <WriterHandoff requests={row.revisionRequests} changes={row.revisionChanges} />
        <details><summary>Đối chiếu đáp án</summary><p>{verdicts[row.expectedVerdict]}; {actions[row.expectedAction]}</p></details>
      </details>)}
    </>}
  </div>;
}
