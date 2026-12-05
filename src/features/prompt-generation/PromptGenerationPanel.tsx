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

  function edit(text: string) {
    handoff?.onProgress?.("idle");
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
      if (value.report.passed) await handoff?.onGenerated?.(value);
      else handoff?.onProgress?.("failed");
    } catch (cause) {
      if (current === ticket.current) setError(cause instanceof Error ? cause.message : "Chưa sinh được tập prompt.");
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
  const filtered = rows.filter(p => (!intentFilter || p.intent === intentFilter) && (!topicFilter || p.topic === topicFilter));
  const visibleKept = filtered.filter(p => dedupResult?.report.kept_ids.includes(p.id)).length;
  const visibleDropped = filtered.filter(p => removed.some(r => r.dropped_id === p.id)).length;
  // Refill reserves are compared but never needed once the set passes.
  const spare = dedupResult?.status === "passed" ? filtered.length - visibleKept - visibleDropped : 0;
  return <section className="prompt-generation" aria-label="Sinh và kiểm tra tập prompt" aria-busy={locked}>
    <div className="prompt-toolbar">
      <span className="prompt-profile-name">{brand.attributes.name || "Chưa có tên thương hiệu"} · Hồ sơ v{brand.version}</span>
      {mode === "fixture" && <span className="prompt-mode">{suppliedResult ? "Tập câu hỏi mẫu" : "Mẫu offline · Không gọi AI"}</span>}
      {mode === "fixture" && sampleTopics.length > 0 && <button className="button" type="button" disabled={busy}
        onClick={() => edit(sampleTopics.join("\n"))}>Điền chủ đề mẫu</button>}
    </div>
    {!suppliedResult && <form className="prompt-topic-form" onSubmit={submit} noValidate>
      <label htmlFor={`${id}-topics`}>Chủ đề được chọn</label>
      <textarea id={`${id}-topics`} rows={3} value={topicsText} disabled={locked}
        aria-describedby={`${id}-hint`} onChange={e => edit(e.target.value)} placeholder="Mỗi dòng một chủ đề" />
      <div className="prompt-toolbar"><small id={`${id}-hint`}>Nhập từ 1 đến 3 chủ đề, mỗi dòng một chủ đề.</small>
        <button className="button button-primary" disabled={locked}><Sparkles size={16} aria-hidden="true" />{busy ? "Đang xử lý…" : mode === "fixture" ? "Xem tập mẫu" : handoff?.integrated ? "Tạo bộ câu hỏi" : "Sinh tập prompt"}</button>
      </div>
    </form>}
    {handoff?.integrated && !suppliedResult && <p className="brief-notice">Bấm Tạo bộ câu hỏi để gửi hồ sơ và chủ đề đến AI, tự kiểm tra và lọc trùng. Hệ thống có thể bổ sung tối đa 3 lượt nếu thiếu câu.</p>}
    <div role="status" aria-live="polite">
      {handoff?.pending ? <p>Đang chuyển bộ câu hỏi sang Lọc trùng…</p> : busy ? <p>{dedupBusy ? "Đang kiểm embedding và loại trùng…" : "Đang sinh và kiểm tra quy tắc…"}</p> : !result && !error && <p className="muted">Chưa có câu hỏi. Nhập chủ đề để bắt đầu.</p>}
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
    {report && <div className="prompt-report" aria-label="Báo cáo kiểm tra quy tắc">
      <div className={`prompt-report-title ${report.passed ? "is-passed" : "is-warning"}`}>
        {report.passed ? <CheckCircle2 size={17} aria-hidden="true" /> : <CircleAlert size={17} aria-hidden="true" />}
        <strong>{report.passed ? "Đạt kiểm tra quy tắc B03" : "Còn vi phạm quy tắc"}</strong>
        {saved && result && <span className="prompt-mode">Đã lưu bộ câu hỏi v{result.prompt_set.version} · Trước lọc trùng</span>}
      </div>
      <div className="prompt-metrics">
        {report.total != null && <div><strong>{report.total}</strong><span>Câu hỏi</span></div>}
        {report.brand_mention_count != null && <div><strong>{report.brand_mention_count}</strong><span>Câu nhắc thương hiệu</span></div>}
        {report.intent_counts && intents.map(intent => <div key={intent}><strong>{report.intent_counts?.[intent] ?? 0}</strong><span>{intentLabels[intent]}</span></div>)}
      </div>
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
      {dedupResult.report.issues.some(issue => issue.code === "semantic_pairs_need_review") &&
        <p role="status">Có cặp cần bạn quyết định. Chọn giữ cả hai, bỏ một câu hoặc sửa nội dung ở phần bên dưới.</p>}
      <div className="prompt-metrics">
        <div><strong>{dedupResult.report.compared_count ?? rows.length}</strong><span>Câu đã đối chiếu</span></div>
        <div><strong>{dedupResult.report.kept_ids.length}</strong><span>Câu giữ lại</span></div>
        <div><strong>{removed.length}</strong><span>Câu bị loại</span></div>
        <div><strong>{dedupResult.report.generator_calls}</strong><span>Lượt bổ sung</span></div>
      </div>
      <details className="prompt-tech">
        <summary>Chi tiết kiểm tra B04</summary>
        {dedupResult.report.reviews?.filter(review => review.accepted_ids).map(review => <p key={review.round}>
          Bổ sung lượt {review.round} · {review.accepted_ids?.length} câu đạt · {review.rejected_ids?.length ?? 0} câu bị loại · {review.uncertain_ids?.length ?? 0} câu chưa rõ.
        </p>)}
        <p>Ngưỡng cosine {formatScore(dedupResult.report.threshold)} · {dedupResult.report.embedding_calls} lượt gọi embedding.</p>
        {dedupResult.report.final_pairs && <p>Đã kiểm {dedupResult.report.final_pairs.checked_pairs} cặp · Cosine lớn nhất {formatScore(dedupResult.report.final_pairs.max_similarity)}.</p>}
        {dedupResult.report.embedding_model && <p>Embedding {dedupResult.report.embedding_model.provider}/{dedupResult.report.embedding_model.name}{dedupResult.report.embedding_model.revision && ` / ${dedupResult.report.embedding_model.revision}`}.</p>}
        <p>{dedupResult.report.embedding_origin === "fixture" ? "Dùng vector giả lập." : "Vector từ client embedding đã cấu hình."} Kiểm tra tự động chưa đánh giá toàn bộ chất lượng ngữ nghĩa.</p>
        {!!dedupResult.report.reviews?.length && <details className="prompt-tech-raw">
          <summary>Chi tiết kỹ thuật</summary><pre>{JSON.stringify(dedupResult.report.reviews, null, 2)}</pre>
        </details>}
      </details>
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
      {!dedupResult.prompt_set && <p>Bảng dưới là dữ liệu tạm và câu bị loại để đối chiếu, chưa phải tập đạt yêu cầu.</p>}
      {!pairReview && removed.length > 0 && <details open><summary>Cặp giữ/bỏ theo từng vòng</summary><ul>{removed.map((r, i) =>
        <li key={i}>Giữ {r.kept_id} · Bỏ {r.dropped_id} · cosine {formatScore(r.similarity)}</li>)}</ul></details>}
    </div>}
    {issues.length > 0 && <details className="prompt-issues" open><summary>Vi phạm ({issues.length})</summary>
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
    {result && <>
      <div className="prompt-filters">
        <label>Ý định<select value={intentFilter} onChange={e => setIntentFilter(e.target.value)}>
          <option value="">Tất cả ý định</option>{intents.map(i => <option key={i} value={i}>{intentLabels[i]}</option>)}
        </select></label>
        <label>Chủ đề<select value={topicFilter} onChange={e => setTopicFilter(e.target.value)}>
          <option value="">Tất cả chủ đề</option>{result.prompt_set.topics.map(t => <option key={t}>{t}</option>)}
        </select></label>
        <span>{dedupResult
          ? `Đang xem ${filtered.length}/${rows.length} câu đã đối chiếu · Giữ ${visibleKept} · Loại ${visibleDropped}${spare > 0 ? ` · Dự phòng chưa dùng ${spare}` : ""}`
          : `${filtered.length}/${rows.length} câu`}</span>
      </div>
      <div className="prompt-table-scroll" role="region" aria-label="Bảng câu hỏi" tabIndex={0}><table>
        <caption className="sr-only">Tập prompt và vi phạm theo từng câu</caption>
        <thead><tr><th>ID</th><th>Câu hỏi</th><th>Chân dung</th><th>Ý định</th><th>Chủ đề</th><th>Nhắc thương hiệu</th>{dedupResult && <th>B04</th>}<th>Vi phạm</th></tr></thead>
        <tbody>{filtered.map((p, index) => <tr key={`${p.id}-${index}`}>
          <td className="prompt-row-id">{p.id}</td><td className="prompt-row-question">{p.text}</td>
          <td>{brand.attributes.personas.find(x => x.id === p.persona)?.name || p.persona}</td>
          <td><span className={`prompt-intent intent-${p.intent}`}>{intentLabels[p.intent]}</span></td><td className="prompt-row-topic">{p.topic}</td><td>{report?.detected_mentions?.some(x => x.prompt_id === p.id)
            ? report.detected_mentions.find(x => x.prompt_id === p.id)?.mentions_brand ? "Có" : "Không"
            : "Chưa kiểm tra"}</td>
          {dedupResult && <td>{dedupResult.report.kept_ids.includes(p.id) ? "Giữ"
            : removed.some(r => r.dropped_id === p.id) ? "Loại vì trùng" : dedupResult.status === "passed" ? "Dự phòng chưa dùng" : "Chưa kết luận"}</td>}
          <td>{issueSummary(issues.filter(i => i.prompt_id === p.id)) || (report ? "Không vi phạm" : "Chưa kiểm tra")}</td>
        </tr>)}</tbody>
      </table></div>
      {!filtered.length && <p>Không có câu hỏi khớp bộ lọc.</p>}
    </>}
  </section>;
}
