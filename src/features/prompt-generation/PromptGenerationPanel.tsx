import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { ArrowRight, CheckCircle2, CircleAlert, Sparkles } from "lucide-react";
import type { BrandProfile } from "../brand-brief/types";
import type { Intent, PromptFailure, PromptGenerator, PromptHandoff, PromptResult, RuleIssue, SemanticDeduplicator, SemanticDedupResult } from "./types";
import { intentLabels } from "./types";
import { formatPercent, formatScore, issueLabel, issueSummary, issueWhere } from "./issues";
import "./prompt-generation.css";

const intents = Object.keys(intentLabels) as Intent[];

/** Injected service boundary: no fetch, secret, API writes or shared persistence. */
/** Personas are stored as "Minh, nhân viên văn phòng..."; the table shows the name, the title keeps the rest. */
function shortPersona(full: string) {
  const name = full.split(",")[0].trim();
  return name.length > 24 ? `${name.slice(0, 23).trimEnd()}…` : name || full;
}

export default function PromptGenerationPanel({ brand, generate, mode, sampleTopics = [], deduplicate, suppliedResult, suppliedDedup, pairReview, handoff, initialResult }: {
  brand: BrandProfile; generate: PromptGenerator; mode: "fixture" | "provider"; sampleTopics?: string[];
  deduplicate?: SemanticDeduplicator;
  handoff?: PromptHandoff;
  initialResult?: PromptResult;
  suppliedResult?: PromptResult; suppliedDedup?: SemanticDedupResult | null; pairReview?: ReactNode;
}) {
  const id = useId();
  const [topicsText, setTopicsText] = useState(() => initialResult?.prompt_set.topics.join("\n") ?? "");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PromptResult | null>(initialResult ?? null);
  const [failure, setFailure] = useState<PromptFailure | null>(null);
  const [error, setError] = useState("");
  const [dedupResult, setDedupResult] = useState<SemanticDedupResult | null>(null);
  const [dedupBusy, setDedupBusy] = useState(false);
  const [intentFilter, setIntentFilter] = useState("");
  const [topicFilter, setTopicFilter] = useState("");
  const [showCompared, setShowCompared] = useState(false);
  const ticket = useRef(0);
  useEffect(() => {
    ticket.current += 1;
    setResult(initialResult ?? null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
    return () => { ticket.current += 1; };
  }, [brand, generate, mode, initialResult]);
  useEffect(() => {
    ticket.current += 1; setDedupResult(null); setDedupBusy(false); setBusy(false);
    return () => { ticket.current += 1; };
  }, [deduplicate]);
  useEffect(() => { if (suppliedResult) setResult(suppliedResult); setDedupResult(suppliedDedup ?? null); }, [suppliedResult, suppliedDedup]);

  const onResultChange = handoff?.onResultChange;
  useEffect(() => {
    onResultChange?.(result?.report.passed ? result : undefined);
  }, [onResultChange, result]);
  const locked = busy || Boolean(handoff?.pending);
  const saved = !!result && (!!result.savedInputKey || result.prompt_set === handoff?.savedSet);
  // Once Lọc trùng shows the saved set, this panel is only the topic line unless the user reopens it.
  const compact = !!handoff?.collapsed && !busy && !error && !handoff.error;
  // In the merged questions page the topic entry is one quiet block: title, field, count and action.
  const integratedForm = !!handoff?.integrated && !suppliedResult && !compact && mode !== "fixture";
  const topicCount = topicsText.split("\n").map(t => t.trim()).filter(Boolean).length;

  function edit(text: string) {
    // While a saved set stands, typing new topics does not reset its progress until Tạo bộ câu hỏi.
    if (!handoff?.collapsed) handoff?.onProgress?.("idle");
    ticket.current += 1;
    setTopicsText(text); setResult(null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (locked) return;
    setError(""); setResult(null); setFailure(null); setIntentFilter(""); setTopicFilter(""); setDedupResult(null);
    const topics = topicsText.split("\n").map(t => t.trim()).filter(Boolean);
    if (topics.length < 1 || topics.length > 3 || topics.some(t => Array.from(t).length > 160)) {
      setError("Nhập 1-3 chủ đề, mỗi dòng một chủ đề, tối đa 160 ký tự/chủ đề."); return;
    }
    const current = ++ticket.current;
    setBusy(true);
    handoff?.onProgress?.("generating");
    try {
      const value = await generate(brand, topics);
      if (current !== ticket.current) return;
      if ("error" in value) { setFailure(value); setError(value.error.message); handoff?.onProgress?.("failed"); return; }
      if (value.origin !== mode) throw new Error("Nguồn kết quả không khớp chế độ sinh prompt.");
      if (value.prompt_set.brand_profile.id !== brand.id || value.prompt_set.brand_profile.version !== brand.version)
        throw new Error("Kết quả thuộc phiên bản thương hiệu khác.");
      setResult(value);
      if (value.report.passed) {
        await handoff?.onGenerated?.(value);
      }
      else handoff?.onProgress?.("failed");
    } catch (cause) {
      if (current === ticket.current) setError(cause instanceof Error ? cause.message : "Chưa sinh được bộ câu hỏi.");
      handoff?.onProgress?.("failed");
    } finally {
      if (current === ticket.current) setBusy(false);
    }
  }

  async function runDedup() {
    if (busy || !result || !deduplicate) return;
    const current = ++ticket.current;
    setBusy(true); setDedupBusy(true); setError(""); setDedupResult(null);
    try {
      const value = await deduplicate(brand, structuredClone(result.prompt_set));
      if (current !== ticket.current) return;
      if (value.status === "passed" && (!value.prompt_set || value.prompt_set.id !== result.prompt_set.id ||
          value.prompt_set.version !== result.prompt_set.version + 1))
        throw new Error("Kết quả B04 không khớp phiên bản đầu vào.");
      setDedupResult(value);
    } catch (cause) {
      if (current === ticket.current) setError(cause instanceof Error ? cause.message : "Chưa hoàn tất B04.");
    } finally {
      if (current === ticket.current) { setBusy(false); setDedupBusy(false); }
    }
  }

  const report = dedupResult?.report.rules || result?.report || failure?.report;
  const issues: RuleIssue[] = dedupResult?.report.issues || report?.issues || failure?.error.issues || [];
  const removed = dedupResult?.report.rounds.flatMap(r => r.removed) || [];
  const originalRows = result?.prompt_set.prompts || [];
  const rows = dedupResult ? dedupResult.comparison_prompts ?? [...dedupResult.candidate_prompts, ...originalRows.filter(p =>
    removed.some(r => r.dropped_id === p.id) && !dedupResult.report.kept_ids.includes(p.id))] : originalRows;
  const finalOnly = dedupResult?.status === "passed" && !showCompared;
  const shownRows = finalOnly ? rows.filter(p => dedupResult!.report.kept_ids.includes(p.id)) : rows;
  const filtered = shownRows.filter(p => (!intentFilter || p.intent === intentFilter) && (!topicFilter || p.topic === topicFilter));
  const visibleKept = filtered.filter(p => dedupResult?.report.kept_ids.includes(p.id)).length;
  const visibleDropped = filtered.filter(p => removed.some(r => r.dropped_id === p.id)).length;
  // Refill reserves are compared but never needed once the set passes.
  const spare = dedupResult?.status === "passed" ? filtered.length - visibleKept - visibleDropped : 0;
  // While pairs wait for a decision, the pair list is the page; counts, codes and the full table fold away.
  const reviewing = !!dedupResult && dedupResult.status !== "passed" && !!pairReview;
  const b04Details = dedupResult && <details className="prompt-tech">
        <summary>Chi tiết kiểm tra B04</summary>
        {reviewing && issues.length > 0 && <p>Vi phạm hiện tại: {issues.map(i => issueLabel(i.code)).join("; ")}.</p>}
        {dedupResult.report.reviews?.filter(review => review.accepted_ids).map(review => <p key={review.round}>
          Bổ sung lượt {review.round} · {review.accepted_ids?.length} câu đạt · {review.rejected_ids?.length ?? 0} câu bị loại · {review.uncertain_ids?.length ?? 0} câu chưa rõ.
        </p>)}
        <p>Ngưỡng cosine {formatScore(dedupResult.report.threshold)} · {dedupResult.report.embedding_calls} lượt gọi embedding.</p>
        {dedupResult.report.final_pairs && <p>Đã kiểm {dedupResult.report.final_pairs.checked_pairs} cặp · Cosine lớn nhất {formatScore(dedupResult.report.final_pairs.max_similarity)}.</p>}
        <p>{dedupResult.report.embedding_origin === "fixture" ? "Dùng vector giả lập." : "Vector từ client embedding đã cấu hình."} Kiểm tra tự động chưa đánh giá toàn bộ chất lượng ngữ nghĩa.</p>
        {!!dedupResult.report.reviews?.length && <details className="prompt-tech-raw">
          <summary>Chi tiết kỹ thuật</summary><pre>{JSON.stringify(dedupResult.report.reviews, null, 2)}</pre>
        </details>}
      </details>;
  return <section className="prompt-generation" aria-label="Sinh và kiểm tra bộ câu hỏi" aria-busy={locked}>
    {/* A supplied set is shown under the brand line already on the page; fixtures keep their label. */}
    {(!suppliedResult || mode === "fixture") && !integratedForm && <div className="prompt-toolbar">
      <span className="prompt-profile-name">{brand.attributes.name || "Chưa có tên thương hiệu"} · Hồ sơ v{brand.version}</span>
      {mode === "fixture" && <span className="prompt-mode">{suppliedResult ? "Bộ câu hỏi mẫu" : "Mẫu offline · Không gọi AI"}</span>}
      {mode === "fixture" && sampleTopics.length > 0 && <button className="button" type="button" disabled={busy}
        onClick={() => edit(sampleTopics.join("\n"))}>Điền chủ đề mẫu</button>}
    </div>}
    {!suppliedResult && compact && <div className="prompt-topic-summary">
      <span className="prompt-topic-summary-label">Chủ đề</span>
      <ul aria-label="Chủ đề đã dùng">{topicsText.split("\n").map(t => t.trim()).filter(Boolean).map(topic => <li key={topic}>{topic}</li>)}</ul>
    </div>}
    {integratedForm && <form className="prompt-topic-new" onSubmit={submit} noValidate>
      <div className="prompt-topic-new-head">
        <label htmlFor={`${id}-topics`}>Chủ đề được chọn</label>
        <span className="prompt-profile-name">{brand.attributes.name || "Chưa có tên thương hiệu"} · Hồ sơ v{brand.version}</span>
      </div>
      <p className="prompt-topic-new-lead" id={`${id}-hint`}>Khách hàng thường hỏi AI về điều gì? Nhập 1 đến 3 chủ đề, mỗi dòng một chủ đề.</p>
      <textarea id={`${id}-topics`} rows={4} value={topicsText} disabled={locked}
        aria-describedby={`${id}-hint ${id}-count`} onChange={e => edit(e.target.value)}
        placeholder={`Ví dụ:
Cách pha cà phê phin tại nhà
Chọn hạt cà phê theo mức rang`} />
      <div className="prompt-topic-new-foot">
        <span id={`${id}-count`} className="prompt-topic-count" data-state={topicCount > 3 ? "over" : topicCount ? "ok" : "empty"}>
          {topicCount > 3 ? `${topicCount} chủ đề, tối đa 3` : `${topicCount}/3 chủ đề`}</span>
        <small>AI sinh 30 câu hỏi, tự kiểm tra quy tắc, lọc câu trùng nghĩa và bổ sung nếu thiếu. Thường mất vài phút.</small>
        <button className="button button-primary" disabled={locked || !topicCount}><Sparkles size={16} aria-hidden="true" />{busy ? "Đang tạo…" : "Tạo bộ câu hỏi"}</button>
      </div>
    </form>}
    {!suppliedResult && !compact && !integratedForm && <form className="prompt-topic-form" onSubmit={submit} noValidate>
      <label htmlFor={`${id}-topics`}>Chủ đề được chọn</label>
      <textarea id={`${id}-topics`} rows={3} value={topicsText} disabled={locked}
        aria-describedby={`${id}-hint`} onChange={e => edit(e.target.value)} placeholder="Mỗi dòng một chủ đề" />
      <div className="prompt-toolbar"><small id={`${id}-hint`}>Nhập từ 1 đến 3 chủ đề, mỗi dòng một chủ đề.</small>
        <button className="button button-primary" disabled={locked}><Sparkles size={16} aria-hidden="true" />{busy ? "Đang xử lý…" : mode === "fixture" ? "Xem bộ câu hỏi mẫu" : handoff?.integrated ? "Tạo bộ câu hỏi" : "Sinh bộ câu hỏi"}</button>
      </div>
    </form>}
    <div role="status" aria-live="polite">
      {handoff?.pending ? <p>Đang lưu bộ câu hỏi và bắt đầu lọc trùng…</p> : busy ? <p>{dedupBusy ? "Đang kiểm embedding và loại trùng…" : "Đang sinh và kiểm tra quy tắc…"}</p> : !result && !error && !compact && !integratedForm && <p className="muted">Chưa có câu hỏi. Nhập chủ đề để bắt đầu.</p>}
    </div>
    {(error || handoff?.error) && <p role="alert" className="error-inline">{error || handoff?.error}</p>}
    {result?.saveError && !saved && !handoff?.error && !handoff?.pending && <p role="alert" className="error-inline">
      Chưa lưu bộ câu hỏi. {result.saveError} Bấm Chuyển sang lọc trùng để thử lưu lại.
    </p>}
    {failure && report?.total != null && report.brand_mention_count != null &&
      issues.some(issue => issue.code === "brand_ratio_exceeded") &&
      <p>{report.brand_mention_count}/{report.total} câu nhắc thương hiệu, tối đa {Math.floor(report.total / 10)}.</p>}
    {failure && <p>{failure.attempts} lượt sinh · {failure.repairs} lần sửa.</p>}
    {failure?.error.clarification_questions.length ? <ul>{failure.error.clarification_questions.map((q, i) => <li key={i}>{q.question}</li>)}</ul> : null}
    {report && !compact && !dedupResult && <div className="prompt-report" aria-label="Báo cáo kiểm tra quy tắc">
      <div className={`prompt-report-title ${report.passed ? "is-passed" : "is-warning"}`}>
        {report.passed ? <CheckCircle2 size={17} aria-hidden="true" /> : <CircleAlert size={17} aria-hidden="true" />}
        <strong>{report.passed ? "Đạt kiểm tra quy tắc B03" : "Còn vi phạm quy tắc"}</strong>
        {saved && result && <span className="prompt-mode">Đã lưu bộ câu hỏi v{result.prompt_set.version} · Trước lọc trùng</span>}
      </div>
      {dedupResult ? <p className="prompt-report-line">{[
        report.total != null ? `${report.total} câu` : "",
        report.intent_counts ? intents.map(intent => `${intentLabels[intent]} ${report.intent_counts?.[intent] ?? 0}`).join(", ") : "",
        report.brand_mention_count != null ? `${report.brand_mention_count} câu nhắc thương hiệu` : "",
      ].filter(Boolean).join(" · ")}</p> : <div className="prompt-metrics">
        {report.total != null && <div><strong>{report.total}</strong><span>Câu hỏi</span></div>}
        {report.brand_mention_count != null && <div><strong>{report.brand_mention_count}</strong><span>Câu nhắc thương hiệu</span></div>}
        {report.intent_counts && intents.map(intent => <div key={intent}><strong>{report.intent_counts?.[intent] ?? 0}</strong><span>{intentLabels[intent]}</span></div>)}
      </div>}
      <details className="prompt-tech">
        <summary>Phạm vi kiểm tra B03</summary>
        <p>{report.semantic_quality === "model_assisted_intent_review" ? "Ý định đã được model đối chiếu theo nội dung. Độ tự nhiên và hữu ích vẫn cần rà soát." : "Chưa đánh giá độ đúng của intent, độ tự nhiên hoặc độ hữu ích của câu hỏi."}</p>
        {!suppliedResult && !!result?.attempts && <p>{result.attempts} lượt sinh · {result.repairs} lượt sửa.</p>}
        {!!result?.planning?.calls && <p>{result.planning.calls} lượt lập kế hoạch khía cạnh theo chủ đề · {result.planning.review_calls ?? 0} lượt rà ý định kế hoạch.</p>}
        {report.brand_mention_ratio != null && <p>Tỷ lệ câu nhắc thương hiệu {formatPercent(report.brand_mention_ratio)}.</p>}
      </details>
    </div>}
    {result?.report.passed && handoff && !handoff.integrated && <button className="button button-primary prompt-next" type="button"
      disabled={locked} onClick={handoff.open}>Chuyển sang lọc trùng <ArrowRight size={16} aria-hidden="true" /></button>}
    {result && deduplicate && <button className="button" type="button" disabled={busy} onClick={runDedup}>
      {dedupBusy ? "Đang kiểm B04…" : "Kiểm tra trùng ngữ nghĩa B04"}
    </button>}
    {dedupResult && <div className="prompt-report" aria-label="Báo cáo B04">
      <div className={`prompt-report-title ${dedupResult.status === "passed" ? "is-passed" : "is-warning"}`}>
        {dedupResult.status === "passed" ? <CheckCircle2 size={17} aria-hidden="true" /> : <CircleAlert size={17} aria-hidden="true" />}
        <strong>{dedupResult.status === "passed" ? `Đạt lọc trùng · Bộ câu hỏi v${dedupResult.prompt_set?.version}`
          : dedupResult.status === "needs_review" ? "Cần rà soát trước khi lưu" : "Chưa đạt kiểm tra lọc trùng"}</strong>
      </div>
      {!reviewing && dedupResult.report.issues.some(issue => issue.code === "semantic_pairs_need_review") &&
        <p role="status">Có cặp cần bạn quyết định. Chọn giữ cả hai, bỏ một câu hoặc sửa nội dung ở phần bên dưới.</p>}
      <div className="prompt-metrics">
        <div><strong>{dedupResult.report.compared_count ?? rows.length}</strong><span>Câu đã đối chiếu</span></div>
        <div><strong>{dedupResult.report.kept_ids.length}</strong><span>Câu giữ lại</span></div>
        <div><strong>{removed.length}</strong><span>Câu bị loại</span></div>
        <div><strong>{dedupResult.report.generator_calls}</strong><span>Lượt bổ sung</span></div>
      </div>
      {!reviewing && b04Details}
      {!pairReview && !!dedupResult.report.final_pairs?.protected_pairs?.length && <details open>
        <summary>Vượt ngưỡng cosine nhưng khác tiêu chí so sánh</summary>
        <p>B04 giữ cả hai câu trong kết quả tạm để rà trước khi lưu phiên bản mới.</p>
        <ul>{dedupResult.report.final_pairs.protected_pairs.map(pair => <li key={`${pair.left_id}/${pair.right_id}`}>
          <strong>{pair.left_id} ↔ {pair.right_id}</strong> · cosine {formatScore(pair.similarity)}
          <div>{rows.find(row => row.id === pair.left_id)?.text}</div>
          <div>{rows.find(row => row.id === pair.right_id)?.text}</div>
        </li>)}</ul>
      </details>}
      {!pairReview && !!dedupResult.report.final_pairs?.review_pairs?.length && <details open>
        <summary>Cặp gần trùng cần rà ({dedupResult.report.final_pairs.review_pair_count})</summary>
        <p>Các câu này vẫn được giữ. Danh sách hiển thị tối đa 12 cặp để đối chiếu.</p>
        <ul>{dedupResult.report.final_pairs.review_pairs.map(pair => <li key={`${pair.left_id}/${pair.right_id}`}>
          <strong>{pair.left_id} ↔ {pair.right_id}</strong> · cosine {formatScore(pair.similarity)} ·
          {pair.reason === "similar_purchase_request" ? " Nhu cầu mua tương tự" : " Sát ngưỡng lọc"}
          <div>{rows.find(row => row.id === pair.left_id)?.text}</div>
          <div>{rows.find(row => row.id === pair.right_id)?.text}</div>
        </li>)}</ul>
      </details>}
      {dedupResult.report.pair_reviews?.filter(review => review.status === 'failed').map((review, index) => <details key={index} open>
        <summary>Rà cặp chưa hoàn tất</summary>
        <p>Đã có {review.judgments.length} kết luận; còn {review.missing_pairs?.length ?? 'một số'} cặp chưa rà xong.</p>
        {review.error && <details className="prompt-tech-raw"><summary>Chi tiết kỹ thuật</summary>
          <p><code>{review.error.code}</code>{review.error.http_status != null && ` · HTTP ${review.error.http_status}`}</p>
          {!!review.error.schema_issues?.length && <ul>{review.error.schema_issues.map((issue, i) =>
            <li key={i}><code>{issue.path}</code> · {issue.keyword}</li>)}</ul>}
        </details>}
      </details>)}
      {pairReview}
      {!dedupResult.prompt_set && !reviewing && <p>Bảng dưới là dữ liệu tạm và câu bị loại để đối chiếu, chưa phải tập đạt yêu cầu.</p>}
      {!pairReview && removed.length > 0 && <details open><summary>Cặp giữ/bỏ theo từng vòng</summary><ul>{removed.map((r, i) =>
        <li key={i}>Giữ {r.kept_id} · Bỏ {r.dropped_id} · cosine {formatScore(r.similarity)}</li>)}</ul></details>}
    </div>}
    {issues.length > 0 && !compact && !reviewing && <details className="prompt-issues" open><summary>Vi phạm ({issues.length})</summary>
      <ul>{issues.map((i, index) => <li key={index}>
        {issueWhere(i) && <strong>{issueWhere(i)}: </strong>}
        {i.code === 'intent_semantic_mismatch' && typeof i.expected === 'string' && typeof i.actual === 'string'
          ? `Nội dung đang thuộc ${intentLabels[i.actual as Intent] ?? 'ý định chưa rõ'}, cần viết lại đúng ${intentLabels[i.expected as Intent] ?? i.expected}.`
          : issueLabel(i.code)}
        {i.code === 'intent_semantic_mismatch' && report?.intent_diagnostics?.filter(row => i.path === `/prompts/${row.index}/intent`).map(row =>
          <div key={row.prompt_id}><p>{row.text}</p><small>{row.reason}</small></div>)}
      </li>)}</ul>
      <details className="prompt-tech-raw"><summary>Chi tiết kỹ thuật</summary>
        <ul>{issues.map((i, index) => <li key={index}><code>{i.code}</code> · <code>{i.path}</code>{i.prompt_id && ` · ${i.prompt_id}`}</li>)}</ul>
      </details>
    </details>}
    {result && !compact && (() => { const table = <>
      <div className="prompt-filters">
        <label>Ý định<select value={intentFilter} onChange={e => setIntentFilter(e.target.value)}>
          <option value="">Tất cả ý định</option>{intents.map(i => <option key={i} value={i}>{intentLabels[i]}</option>)}
        </select></label>
        <label>Chủ đề<select value={topicFilter} onChange={e => setTopicFilter(e.target.value)}>
          <option value="">Tất cả chủ đề</option>{result.prompt_set.topics.map(t => <option key={t}>{t}</option>)}
        </select></label>
        {dedupResult?.status === "passed" && <label>Hiển thị<select value={showCompared ? "all" : "final"} onChange={e => setShowCompared(e.target.value === "all")}>
          <option value="final">Bộ câu hỏi cuối</option><option value="all">Tất cả câu đã đối chiếu</option>
        </select></label>}
        <span>{finalOnly ? `${filtered.length}/${shownRows.length} câu`
          : dedupResult
          ? `Đang xem ${filtered.length}/${rows.length} câu đã đối chiếu · Giữ ${visibleKept} · Loại ${visibleDropped}${spare > 0 ? ` · Dự phòng chưa dùng ${spare}` : ""}`
          : `${filtered.length}/${rows.length} câu`}</span>
      </div>
      <div className="prompt-table-scroll" role="region" aria-label="Bảng câu hỏi" tabIndex={0}><table>
        <caption className="sr-only">Bộ câu hỏi và vi phạm theo từng câu</caption>
        <colgroup><col className="col-id" /><col className="col-question" /><col className="col-persona" /><col className="col-intent" />
          <col className="col-topic" /><col className="col-brand" />{dedupResult && !finalOnly && <col className="col-state" />}<col className="col-issues" /></colgroup>
        <thead><tr><th>ID</th><th>Câu hỏi</th><th>Chân dung</th><th>Ý định</th><th>Chủ đề</th><th>Nhắc tên</th>{dedupResult && !finalOnly && <th>Lọc trùng</th>}<th>Vi phạm</th></tr></thead>
        <tbody>{filtered.map((p, index) => <tr key={`${p.id}-${index}`}>
          <td className="prompt-row-id">{p.id}</td><td className="prompt-row-question">{p.text}</td>
          <td>{(() => {
            const full = brand.attributes.personas.find(x => x.id === p.persona)?.name || p.persona;
            return <span className="prompt-row-persona" title={full}>{shortPersona(full)}</span>;
          })()}</td>
          <td><span className={`prompt-intent intent-${p.intent}`}>{intentLabels[p.intent]}</span></td><td className="prompt-row-topic">{p.topic}</td><td>{(report?.detected_mentions?.find(x => x.prompt_id === p.id)?.mentions_brand ?? p.mentions_brand) ? "Có" : "Không"}</td>
          {dedupResult && !finalOnly && <td>{dedupResult.report.kept_ids.includes(p.id) ? <span className="prompt-row-state is-kept">Giữ</span>
            : removed.some(r => r.dropped_id === p.id) ? <span className="prompt-row-state is-dropped">Loại vì trùng</span>
            : <span className="prompt-row-state">{dedupResult.status === "passed" ? "Dự phòng chưa dùng" : "Chưa kết luận"}</span>}</td>}
          <td>{issueSummary(issues.filter(i => i.prompt_id === p.id)) || <span className="prompt-row-ok">{report ? "Đạt" : "Chưa kiểm tra"}</span>}</td>
        </tr>)}</tbody>
      </table></div>
      {!filtered.length && <p>Không có câu hỏi khớp bộ lọc.</p>}
    </>;
      return reviewing ? <details className="prompt-review-table">
        <summary>Xem toàn bộ {rows.length} câu đã đối chiếu</summary>
        <p className="prompt-review-table-note">Dữ liệu tạm gồm cả câu bị loại, chưa phải bộ câu hỏi đạt yêu cầu.</p>
        {table}
      </details> : table; })()}
    {reviewing && b04Details}
  </section>;
}
