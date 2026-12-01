import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import type { BrandProfile } from "../brand-brief/types";
import type { Intent, PromptFailure, PromptGenerator, PromptResult, RuleIssue, SemanticDeduplicator, SemanticDedupResult } from "./types";
import "./prompt-generation.css";

const intents: Intent[] = ["informational", "navigational", "commercial", "transactional"];

/** Injected service boundary: no fetch, secret, API writes or shared persistence. */
export default function PromptGenerationPanel({ brand, generate, mode, sampleTopics = [], deduplicate, suppliedResult, suppliedDedup }: {
  brand: BrandProfile; generate: PromptGenerator; mode: "fixture" | "provider"; sampleTopics?: string[];
  deduplicate?: SemanticDeduplicator;
  suppliedResult?: PromptResult; suppliedDedup?: SemanticDedupResult | null;
}) {
  const id = useId();
  const [topicsText, setTopicsText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PromptResult | null>(null);
  const [failure, setFailure] = useState<PromptFailure | null>(null);
  const [error, setError] = useState("");
  const [dedupResult, setDedupResult] = useState<SemanticDedupResult | null>(null);
  const [dedupBusy, setDedupBusy] = useState(false);
  const [intentFilter, setIntentFilter] = useState("");
  const [topicFilter, setTopicFilter] = useState("");
  const ticket = useRef(0);
  useEffect(() => {
    ticket.current += 1;
    setResult(null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
    return () => { ticket.current += 1; };
  }, [brand, generate, mode]);
  useEffect(() => {
    ticket.current += 1; setDedupResult(null); setDedupBusy(false); setBusy(false);
    return () => { ticket.current += 1; };
  }, [deduplicate]);
  useEffect(() => { if (suppliedResult) setResult(suppliedResult); setDedupResult(suppliedDedup ?? null); }, [suppliedResult, suppliedDedup]);

  function edit(text: string) {
    ticket.current += 1;
    setTopicsText(text); setResult(null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError(""); setResult(null); setFailure(null); setIntentFilter(""); setTopicFilter(""); setDedupResult(null);
    const topics = topicsText.split("\n").map(t => t.trim()).filter(Boolean);
    if (topics.length < 1 || topics.length > 3 || topics.some(t => Array.from(t).length > 160)) {
      setError("Nhập 1-3 chủ đề, mỗi dòng một chủ đề, tối đa 160 ký tự/chủ đề."); return;
    }
    const current = ++ticket.current;
    setBusy(true);
    try {
      const value = await generate(brand, topics);
      if (current !== ticket.current) return;
      if ("error" in value) { setFailure(value); setError(value.error.message); return; }
      if (value.origin !== mode) throw new Error("Nguồn kết quả không khớp chế độ sinh prompt.");
      if (value.prompt_set.brand_profile.id !== brand.id || value.prompt_set.brand_profile.version !== brand.version)
        throw new Error("Kết quả thuộc phiên bản thương hiệu khác.");
      setResult(value);
    } catch (cause) {
      if (current === ticket.current) setError(cause instanceof Error ? cause.message : "Chưa sinh được tập prompt.");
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
  return <section className="prompt-generation" aria-label="Sinh và kiểm tra tập prompt" aria-busy={busy}>
    <div className="prompt-toolbar">
      <span className="prompt-mode">{suppliedResult ? "Tập JSON đã lưu · nguồn theo khai báo khi nhập" : mode === "fixture" ? "Fixture offline · Không gọi AI" : "Sinh qua client AI"}</span>
      <span>{brand.attributes.name || "Chưa có tên brand"} · v{brand.version}</span>
      {mode === "fixture" && sampleTopics.length > 0 && <button className="button" type="button" disabled={busy}
        onClick={() => edit(sampleTopics.join("\n"))}>Điền chủ đề mẫu</button>}
    </div>
    {!suppliedResult && <form onSubmit={submit} noValidate>
      <label htmlFor={`${id}-topics`}>Chủ đề được chọn</label>
      <textarea id={`${id}-topics`} rows={3} value={topicsText} disabled={busy}
        aria-describedby={`${id}-hint`} onChange={e => edit(e.target.value)} placeholder="Mỗi dòng một chủ đề" />
      <div className="prompt-toolbar"><small id={`${id}-hint`}>1-3 chủ đề · Không tự thêm persona hay sản phẩm</small>
        <button className="button button-primary" disabled={busy}>{busy ? "Đang xử lý…" : mode === "fixture" ? "Xem tập mẫu" : "Sinh tập prompt"}</button>
      </div>
    </form>}
    <div role="status" aria-live="polite">
      {busy ? <p>{dedupBusy ? "Đang kiểm embedding và loại trùng…" : "Đang sinh và kiểm tra quy tắc…"}</p> : result ? <p>
        {suppliedResult ? "Đang xem tập đã lưu" : result.origin === "fixture" ? "Đã nạp fixture" : "Đã nhận kết quả client"} · {result.attempts} lượt, {result.repairs} lần sửa.
      </p> : !error && <p className="muted">Chưa có tập prompt. Chọn chủ đề để bắt đầu.</p>}
    </div>
    {error && <p role="alert" className="error-inline">{error}</p>}
    {failure && <p>{failure.attempts} lượt · {failure.repairs} lần sửa · {failure.error.code}</p>}
    {failure?.error.clarification_questions.length ? <ul>{failure.error.clarification_questions.map((q, i) => <li key={i}>{q.question}</li>)}</ul> : null}
    {report && <div className="prompt-report" aria-label="Báo cáo kiểm tra quy tắc">
      <strong>{report.passed ? "Đạt kiểm tra quy tắc B03" : "Còn vi phạm quy tắc"}</strong>
      {report.total != null && <p>{report.total} prompt · Nhắc brand: {report.brand_mention_count ?? "Chưa có"}
        {report.brand_mention_ratio != null && ` (${(report.brand_mention_ratio * 100).toLocaleString("vi-VN", { maximumFractionDigits: 2 })}%)`}</p>}
      {report.intent_counts && <p>{Object.entries(report.intent_counts).map(([key, count]) => `${key}: ${count}`).join(" · ")}</p>}
      <p>Chưa đánh giá intent/ngôn ngữ/độ hữu ích. {dedupResult ? "Xem trạng thái B04 riêng bên dưới." : "Semantic dedup B04 chưa chạy."} Chưa đủ nghiệm thu UC-01.</p>
    </div>}
    {result && deduplicate && <button className="button" type="button" disabled={busy} onClick={runDedup}>
      {dedupBusy ? "Đang kiểm B04…" : "Kiểm tra trùng ngữ nghĩa B04"}
    </button>}
    {dedupResult && <div className="prompt-report" aria-label="Báo cáo B04">
      <strong>{dedupResult.status === "passed" ? `Đạt kiểm cơ chế B04 · phiên bản ${dedupResult.prompt_set?.version}` : dedupResult.status === "needs_review" ? "Cần người review · không công bố tập mới" : "B04 chưa đạt · không công bố PromptSet mới"}</strong>
      {dedupResult.report.reviews && <details><summary>Review câu bổ sung · tự động, không chứng nhận chất lượng</summary><pre>{JSON.stringify(dedupResult.report.reviews,null,2)}</pre></details>}
      <p>{dedupResult.report.embedding_origin === "fixture" ? "Vector fixture tổng hợp · không chứng minh chất lượng ngữ nghĩa" : "Vector từ client inject · cần kiểm chứng model/ngữ nghĩa"}</p>
      <p>Ngưỡng loại ≥ {dedupResult.report.threshold} · Tổng đã đối chiếu {dedupResult.report.compared_count ?? rows.length}
        {" · "}Giữ {dedupResult.report.kept_ids.length} · Loại {removed.length}
        {" · "}{dedupResult.report.embedding_calls} embedding calls · {dedupResult.report.generator_calls} lượt bổ sung</p>
      {dedupResult.report.embedding_model && <p>Embedding: {dedupResult.report.embedding_model.provider}/{dedupResult.report.embedding_model.name}/{dedupResult.report.embedding_model.revision}</p>}
      {dedupResult.report.final_pairs && <p>Đã kiểm {dedupResult.report.final_pairs.checked_pairs} cặp trong tập giữ; cosine lớn nhất: {dedupResult.report.final_pairs.max_similarity ?? "không có cặp"}.</p>}
      {!dedupResult.prompt_set && <p>Bảng dưới là dữ liệu tạm và câu bị loại để đối chiếu, chưa phải tập đạt yêu cầu.</p>}
      {removed.length > 0 && <details open><summary>Cặp giữ/bỏ theo từng vòng</summary><ul>{removed.map((r, i) =>
        <li key={i}>Giữ {r.kept_id} · Bỏ {r.dropped_id} · cosine {r.similarity.toPrecision(6)}</li>)}</ul></details>}
    </div>}
    {issues.length > 0 && <details className="prompt-issues" open><summary>Vi phạm ({issues.length})</summary>
      <ul>{issues.map((i, index) => <li key={index}><code>{i.code}</code> · {i.path}{i.prompt_id && ` · ${i.prompt_id}`}</li>)}</ul>
    </details>}
    {result && <>
      <div className="prompt-filters">
        <label>Intent<select value={intentFilter} onChange={e => setIntentFilter(e.target.value)}>
          <option value="">Tất cả intent</option>{intents.map(i => <option key={i}>{i}</option>)}
        </select></label>
        <label>Chủ đề<select value={topicFilter} onChange={e => setTopicFilter(e.target.value)}>
          <option value="">Tất cả chủ đề</option>{result.prompt_set.topics.map(t => <option key={t}>{t}</option>)}
        </select></label>
        <span>{dedupResult
          ? `Bộ lọc: ${filtered.length}/${rows.length} câu đối chiếu · Giữ ${visibleKept} · Loại ${visibleDropped}`
          : `${filtered.length}/${rows.length} prompt`}</span>
      </div>
      <div className="prompt-table-scroll"><table>
        <caption className="sr-only">Tập prompt và vi phạm theo từng câu</caption>
        <thead><tr><th>ID</th><th>Câu hỏi</th><th>Persona</th><th>Intent</th><th>Chủ đề</th><th>Nhắc brand</th>{dedupResult && <th>B04</th>}<th>Vi phạm</th></tr></thead>
        <tbody>{filtered.map((p, index) => <tr key={`${p.id}-${index}`}>
          <td>{p.id}</td><td>{p.text}</td>
          <td>{brand.attributes.personas.find(x => x.id === p.persona)?.name || p.persona}</td>
          <td>{p.intent}</td><td>{p.topic}</td><td>{report?.detected_mentions?.some(x => x.prompt_id === p.id)
            ? report.detected_mentions.find(x => x.prompt_id === p.id)?.mentions_brand ? "Có" : "Không"
            : "Chưa kiểm"}</td>
          {dedupResult && <td>{dedupResult.report.kept_ids.includes(p.id) ? "Giữ"
            : removed.some(r => r.dropped_id === p.id) ? "Loại · trùng" : "Chưa kết luận"}</td>}
          <td>{issues.filter(i => i.prompt_id === p.id).map(i => i.code).join(", ") || "Chưa có"}</td>
        </tr>)}</tbody>
      </table></div>
      {!filtered.length && <p>Không có prompt khớp bộ lọc.</p>}
    </>}
  </section>;
}
