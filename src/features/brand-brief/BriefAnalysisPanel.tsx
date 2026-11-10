import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import type { BriefAnalyzer, BriefAnalysisResult } from "./types";
import { fieldLabels } from "./types";
import "./brief-analysis.css";

const MAX_CHARS = 12_000;

/** Stateless integration boundary: no fetch, storage, or automatic profile save. */
export default function BriefAnalysisPanel({ analyze, mode, sampleBrief }: {
  analyze: BriefAnalyzer;
  mode: "fixture" | "provider";
  sampleBrief?: string;
}) {
  const id = useId();
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BriefAnalysisResult | null>(null);
  const [error, setError] = useState("");
  const request = useRef(0);
  useEffect(() => () => { request.current += 1; }, []);
  const count = Array.from(brief).length; // Unicode code points, matching Python.

  function edit(value: string) {
    request.current += 1;
    setBrief(value);
    setResult(null);
    setError("");
    setBusy(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setResult(null);
    setError("");
    if (!brief.trim() || count > MAX_CHARS) {
      setError(!brief.trim() ? "Vui lòng nhập nội dung brief." : "Brief tối đa 12.000 ký tự Unicode.");
      return;
    }
    const ticket = ++request.current;
    setBusy(true);
    try {
      const value = await analyze(brief);
      if (ticket !== request.current) return;
      if (value.origin !== mode) throw new Error("Nguồn kết quả không khớp chế độ phân tích.");
      setResult(value);
    } catch (cause) {
      if (ticket === request.current) {
        setError(cause instanceof Error ? cause.message : "Chưa phân tích được brief. Vui lòng thử lại.");
      }
    } finally {
      if (ticket === request.current) setBusy(false);
    }
  }

  const profile = result?.profile;
  return (
    <section className="brief-analysis" aria-label="Phân tích brief thương hiệu" aria-busy={busy}>
      <div className="brief-toolbar">
        <span className="brief-mode">{mode === "fixture" ? "Mẫu offline · Không gọi AI" : "Phân tích qua client AI"}</span>
        {mode === "fixture" && sampleBrief && <button type="button" className="button" disabled={busy}
          onClick={() => edit(sampleBrief)}>Điền brief mẫu</button>}
      </div>
      <form onSubmit={submit} noValidate>
        <label htmlFor={`${id}-brief`}>Brief thương hiệu</label>
        <textarea id={`${id}-brief`} rows={7} value={brief} disabled={busy}
          aria-describedby={`${id}-hint`} aria-invalid={!!error}
          onChange={(event) => edit(event.target.value)}
          placeholder="Nhập những thông tin bạn đã biết về thương hiệu…" />
        <div className="brief-actions">
          <small id={`${id}-hint`}>{count.toLocaleString("vi-VN")} / 12.000 ký tự
            {mode === "fixture" && " · Chỉ hỗ trợ brief mẫu có sẵn"}</small>
          <button className="button button-primary" disabled={busy}>
            {busy ? "Đang xử lý…" : mode === "fixture" ? "Xem kết quả mẫu" : "Phân tích brief"}
          </button>
        </div>
      </form>
      <div role="status" aria-live="polite">
        {busy && <p>Đang xử lý brief…</p>}
        {!busy && !profile && !error && <p className="muted">Chưa có hồ sơ. Nhập brief để bắt đầu.</p>}
        {profile && <p>{result.origin === "fixture" ? "Đã nạp kết quả fixture" : "Đã phân tích brief"}
          {" · "}{result.attempts} lượt, {result.repairs} lần sửa. Hồ sơ chưa được lưu vào workspace.</p>}
      </div>
      {error && <p className="error-inline" role="alert">{error}</p>}
      {profile && <>
        <p className="brief-notice">Thông tin dưới đây do người dùng cung cấp, chưa được kiểm chứng độc lập.</p>
        <div className="brief-columns">
          <section aria-label="Hồ sơ trích xuất">
            <h2>Hồ sơ trích xuất</h2>
            <dl className="brief-fields">
              {Object.entries(profile.attributes).map(([key, value]) => (
                <div key={key}>
                  <dt>{fieldLabels[key] || key}</dt>
                  <dd>{value === null || (Array.isArray(value) && !value.length)
                    ? profile.confirmed_absent.includes(key) ? "Đã xác nhận không có" : "Chưa biết"
                    : typeof value === "string" ? value
                    : <ul>{value.map((item, index) => <li key={index}>
                      {typeof item === "string" ? item
                        : "text" in item ? <>{item.text} <span className="brief-unverified">Chưa xác minh</span></>
                        : "need" in item ? `${item.name} — ${item.need}`
                        : `${item.name}${item.aliases.length ? ` (${item.aliases.join(", ")})` : ""}`}
                    </li>)}</ul>}</dd>
                </div>
              ))}
            </dl>
          </section>
          <section aria-label="Thông tin thiếu và câu hỏi làm rõ">
            <h2>Cần làm rõ <span className="count">{profile.missing_info.length}</span></h2>
            {profile.clarification_questions.length === 0 ? <p>Không có trường thiếu được ghi nhận.</p>
              : <ul className="brief-questions">{profile.clarification_questions.map((q, index) => <li key={`${q.field}-${index}`}>
                <strong>{fieldLabels[q.field] || q.field}</strong><p>{q.question}</p>
              </li>)}</ul>}
            {result.suggestions.length > 0 && <aside className="brief-suggestions">
              <h3>Gợi ý hệ thống · Chưa xác nhận</h3>
              <p>Gợi ý chưa được đưa vào hồ sơ.</p>
              <ul>{result.suggestions.map((s, i) => <li key={i}>{s.text}</li>)}</ul>
            </aside>}
          </section>
        </div>
        <details className="brief-evidence">
          <summary>Nguồn và đoạn trích ({profile.provenance.length})</summary>
          {profile.sources.map((source) => <div key={source.id}>
            <h3>{source.id} · {source.kind}</h3><pre>{source.text}</pre>
          </div>)}
          <div className="brief-table-scroll"><table>
            <caption>Offset theo Unicode code point, dạng [start, end)</caption>
            <thead><tr><th>Thuộc tính</th><th>Đoạn trích</th><th>Nguồn / vị trí</th></tr></thead>
            <tbody>{profile.provenance.map((p, index) => <tr key={index}>
              <td><code>{p.path}</code></td><td>{p.quote}</td>
              <td>{p.source_id} [{p.start}, {p.end})</td>
            </tr>)}</tbody>
          </table></div>
        </details>
      </>}
    </section>
  );
}
