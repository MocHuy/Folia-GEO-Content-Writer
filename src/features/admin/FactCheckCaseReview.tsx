import { useState } from "react";
import type { Case, Evidence } from "./FactCheckEvaluation";
import "./factcheck-case-review.css";

type ReviewCase = { id: string; text: string; scenario: string; expectedVerdict: string; expectedAction: string; referenceEvidence: Evidence[] };
const verdict: Record<string, string> = { supported: "Được nguồn xác nhận", contradicted: "Mâu thuẫn với nguồn", unverifiable: "Chưa đủ bằng chứng" };
const action: Record<string, string> = { keep: "Giữ", rewrite: "Sửa", remove: "Gỡ" };
function EvidenceList({ items }: { items: Evidence[] }) {
  const unique = items.filter((item, index) => items.findIndex(other =>
    (other.originalUrl || other.url || other.sourceId) === (item.originalUrl || item.url || item.sourceId)
    && other.quote === item.quote) === index);
  return unique.length ? unique.map((item, index) => <div className="fc-evidence" key={index}>
    <span className="fc-label">Tier {item.effectiveTrustTier || item.trustTier || item.trust_tier || "chưa xác định"}</span>
    <blockquote>{item.quote}</blockquote>
    {item.originalUrl || item.url ? <a href={item.originalUrl || item.url} target="_blank" rel="noreferrer">{item.originalUrl || item.url}</a> : <p>{item.sourceId || "Nguồn nội bộ"}</p>}
  </div>) : <p className="role-context">Chưa có bằng chứng.</p>;
}
export function FactCheckCaseReview({ cases, rows }: { cases: ReviewCase[]; rows: Case[] }) {
  const [selected, setSelected] = useState("");
  const [query, setQuery] = useState("");
  const [stage, setStage] = useState(0);
  const [filter, setFilter] = useState("all");
  const catalog = cases.length ? cases : rows.map(row => ({ ...row, text: row.claim, referenceEvidence: [] }));
  const caseLabel = (id: string) => `uc4_${catalog.findIndex(item => item.id === id) + 1}`;
  const resultKey = (item?: Case) => !item ? "pending" : item.error || !item.passed ? "fail" : "pass";
  const filtered = catalog.filter(item => (filter === "all" || resultKey(rows.find(row => row.id === item.id)) === filter)
    && `${caseLabel(item.id)} ${item.id} ${item.text}`.toLocaleLowerCase("vi").includes(query.toLocaleLowerCase("vi")));
  const current = filtered.find(item => item.id === selected) || filtered[0];
  const row = rows.find(item => item.id === current?.id);
  const result = (item?: Case) => !item ? "Chưa chấm" : item.error || !item.passed ? "Không đạt" : "Đạt";
  const round = row?.rounds?.find(item => item.round === (stage === 2 ? 2 : 1));
  const runEvidence = stage === 2 ? round?.claims.flatMap(claim => claim.evidence) || []
    : row?.evidence.length ? row.evidence : round?.claims.flatMap(claim => claim.evidence) || [];
  const firstRound = row?.rounds?.find(item => item.round === 1);
  const stages = ["1. Bé Đậu kiểm chứng", "2. Bé Gạo xử lý", "3. Kiểm lại"];
  const report = <section className="fc-section"><h3>{stage === 1 ? "Báo cáo từ Bé Đậu" : "Bé Đậu kiểm chứng vòng 1"}</h3>
    <dl className="fc-finding"><dt>Kết luận vòng 1</dt><dd>{row ? verdict[row.predictedVerdict] || "Chưa có kết luận" : "Chưa có kết quả"}</dd>
      <dt>Đề xuất xử lý</dt><dd>{row ? action[row.predictedAction] || "Chưa có đề xuất" : "Chưa có đề xuất"}</dd>
      <dt>Lý do</dt><dd>{row?.explanation || "Chưa có giải thích."}</dd></dl>
  </section>;
  return <div className="fc-workspace">
    <div className="fc-stages" role="group" aria-label="Bước xử lý">{stages.map((label, index) => <button type="button" className="button button-secondary" key={label} aria-pressed={stage === index} onClick={() => setStage(index)}>{label}</button>)}</div>
    <div className="fc-review">
    <aside className="fc-queue" aria-label="Danh sách ca kiểm chứng">
      <div className="fc-queue-head"><div><strong>Ca kiểm chứng</strong><span>{filtered.length}/{catalog.length}</span></div>
        <input type="search" aria-label="Tìm ca kiểm chứng" placeholder="Tìm ca…" value={query} onChange={event => setQuery(event.target.value)} />
        <div className="fc-filters" role="group" aria-label="Lọc kết quả kiểm thử">{[["all", "Tất cả"], ["pass", "Đạt"], ["fail", "Không đạt"], ["pending", "Chưa chấm"]].map(([key, label]) => <button type="button" key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>{label} ({catalog.filter(item => key === "all" || resultKey(rows.find(row => row.id === item.id)) === key).length})</button>)}</div>
      </div>
      <div className="fc-list">{filtered.map(item => { const match = rows.find(row => row.id === item.id); return <button type="button" key={item.id} aria-pressed={current?.id === item.id} onClick={() => setSelected(item.id)}>
        <span className="fc-case-meta"><span>{caseLabel(item.id)}</span><span className={match ? match.error || !match.passed ? "admin-fail" : "admin-pass" : "role-context"}>{result(match)}</span></span>
        <span className="fc-case-text">{item.text}</span>
      </button>; })}</div>
      {!filtered.length && <p className="fc-empty">Không tìm thấy ca phù hợp.</p>}
    </aside>
    <article className="fc-detail" aria-label="Chi tiết ca kiểm chứng">
      {current ? <><div className="fc-detail-top"><span className="fc-label">{caseLabel(current.id)}</span><span className={`fc-result fc-result-${resultKey(row)}`}>{result(row)}</span></div>
        {row?.error && <p role="alert" className="error-inline">Lỗi xử lý: {row.error}</p>}
        {stage !== 2 && report}
        <section className="fc-stage" aria-label={stages[stage]}>
          {stage === 1 ? <><h3>Bé Gạo xử lý báo cáo</h3>{row?.revisionChanges?.length ? row.revisionChanges.map((change, index) => <section className="fc-revision" key={index}>
            <p className="fc-label">{change.location.heading === "title" ? "Tiêu đề bài" : `${change.location.heading || "Nội dung bài"}, đoạn ${change.location.paragraphIndex + 1}`}</p>
            <p>Cách đã thực hiện: <strong>{change.after === "" ? "Gỡ nội dung" : change.after === change.before ? "Giữ nguyên" : action[change.action] || change.action}</strong></p>
            <div className="fc-diff"><div><p className="fc-label">Trước</p><p>{change.before}</p></div><div><p className="fc-label">Sau xử lý</p><p className={!change.after ? "fc-no-text" : undefined}>{change.after === "" ? "Đã gỡ câu khỏi bản thảo. Không có câu thay thế." : change.after ?? "Chưa có bản sửa."}</p></div></div>
          </section>) : <p className="role-context">{row?.predictedAction === "keep" ? "Bé Đậu đề xuất giữ nguyên. Không có thay đổi được ghi nhận." : "Chưa có thay đổi được ghi nhận cho ca này."}</p>}</> : stage === 2 ? <><h3>Bé Đậu kiểm lại vòng 2</h3>
            {!round ? <p className="role-context">Chưa có kết quả vòng 2.</p> : <>
              <p className="role-context">{round.complete === false ? "Vòng kiểm chứng chưa hoàn tất." : `${round.claims.length} khẳng định trong báo cáo vòng 2.`}</p>
              {round.claims.map(claim => <section className="fc-revision" key={claim.id}><p className="fc-round-claim">{claim.text}</p><dl className="fc-finding"><dt>Kết luận</dt><dd>{claim.checked === false ? "Chưa kiểm chứng" : verdict[claim.verdict] || "Chưa có kết luận"}</dd><dt>Đề xuất</dt><dd>{claim.checked === false ? "Chưa có" : action[claim.action] || "Chưa có"}</dd><dt>Lý do</dt><dd>{claim.explanation || "Chưa có giải thích."}</dd></dl></section>)}
              {!round.claims.length && <p className="role-context">Không có khẳng định trong báo cáo. Không suy ra khẳng định ban đầu là đúng.</p>}
            </>}
          </> : <><h3>Bằng chứng</h3><p className="role-context">{firstRound?.claims.length ? `${firstRound.claims.length} khẳng định được nhận diện trong vòng 1.` : "Nguồn của lượt chạy được hiển thị khi có kết quả."}</p></>}
          <details><summary>Bằng chứng của lượt chạy{stage === 2 ? " vòng 2" : " vòng 1"}</summary><EvidenceList items={runEvidence} /></details>
        </section>
        <details className="fc-evaluation"><summary>Đối chiếu đáp án: {result(row)}</summary><dl className="fc-finding"><dt>Kỳ vọng</dt><dd>{verdict[current.expectedVerdict] || "Chưa có"}; {action[current.expectedAction] || "Chưa có"}</dd><dt>Kết quả vòng 1</dt><dd>{row ? `${verdict[row.predictedVerdict] || "Chưa có kết luận"}; ${action[row.predictedAction] || "Chưa có"}` : "Chưa có kết quả"}</dd></dl><details><summary>Bằng chứng chuẩn</summary><EvidenceList items={current.referenceEvidence || []} /></details></details>
        <div className="fc-next"><span className="fc-label">{filtered.findIndex(item => item.id === current.id) + 1}/{filtered.length} ca đang hiển thị</span><button type="button" className="button button-secondary" disabled={filtered.length < 2} onClick={() => setSelected(filtered[(filtered.findIndex(item => item.id === current.id) + 1) % filtered.length].id)}>Ca tiếp theo →</button></div>
      </> : <p className="role-context">{catalog.length ? "Không có ca phù hợp với bộ lọc." : "Chưa tải được danh sách ca kiểm chứng."}</p>}
    </article>
  </div></div>;
}
