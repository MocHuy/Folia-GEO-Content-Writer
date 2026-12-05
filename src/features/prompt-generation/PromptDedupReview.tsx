import { useId, useState } from "react";
import { intentLabels } from "./types";
import { formatScore } from "./issues";
import type { SemanticDedupResult } from "./types";

export type ReviewChoices = Record<string, string | null>;

export default function PromptDedupReview({ result, busy, consent, onCheck }: {
  result: SemanticDedupResult;
  busy: boolean;
  consent: boolean;
  onCheck: (choices: ReviewChoices, distinctPairs: string[][]) => void;
}) {
  const [distinctPairs, setDistinctPairs] = useState<Record<string, string[]>>({});
  const [choices, setChoices] = useState<ReviewChoices>({});
  const editorId = useId();
  const [editing, setEditing] = useState<{ id: string; pair: string }>();
  const [draft, setDraft] = useState("");
  const rows = new Map((result.comparison_prompts ?? result.candidate_prompts).map(row => [row.id, row]));
  const kept = new Set(result.candidate_prompts.map(row => row.id));
  const pairs = [
    ...(result.report.final_pairs?.protected_pairs ?? []).map(pair => ({ ...pair, note: "Vượt ngưỡng nhưng khác tiêu chí so sánh" })),
    ...(result.report.final_pairs?.review_pairs ?? []).map(pair => ({ ...pair, note: pair.reason === "similar_purchase_request" ? "Nhu cầu mua tương tự" : "Sát ngưỡng lọc" })),
    ...result.report.rounds.flatMap(round => round.removed.map(pair => ({
      left_id: pair.kept_id, right_id: pair.dropped_id, similarity: pair.similarity,
      note: pair.reason === "same_answer" ? "Cùng nội dung trả lời · " + pair.explanation : "Đã lọc tự động",
    }))),
    ...(result.report.final_pairs?.semantic_decisions ?? []).map(pair => ({
      ...pair, note: (pair.verdict === "same_answer" ? "Cùng nội dung trả lời" :
        pair.verdict === "different_answers" ? "Cần câu trả lời riêng" : "Cần xác nhận thêm") + " · " + pair.reason,
    })),
  ];
  const decisions = new Map((result.report.final_pairs?.semantic_decisions ?? []).map(pair =>
    [`${pair.left_id}/${pair.right_id}`, pair.verdict]));
  const droppedPairs = new Set(result.report.rounds.flatMap(round => round.removed.map(pair => `${pair.kept_id}/${pair.dropped_id}`)));
  const visiblePairs = [...new Map(pairs.map(pair => [`${pair.left_id}/${pair.right_id}`, pair])).values()]
    .filter(pair => pair.similarity >= 0.8 && (droppedPairs.has(`${pair.left_id}/${pair.right_id}`) ||
      decisions.get(`${pair.left_id}/${pair.right_id}`) !== 'different_answers'));
  const included = (id: string) => Object.hasOwn(choices, id) ? choices[id] !== null : kept.has(id);
  const count = [...rows.keys()].filter(included).length;

  function choose(id: string, text: string | null) {
    setDistinctPairs(previous => Object.fromEntries(Object.entries(previous).filter(([, pair]) => !pair.includes(id))));
    setChoices(previous => {
      const next = { ...previous };
      if ((text === null && !kept.has(id)) || (kept.has(id) && text === rows.get(id)?.text)) delete next[id];
      else next[id] = text;
      return next;
    });
  }

  if (!visiblePairs.length) return null;
  // After the set passes, pairs are a record of what B04 already decided, not a to-do list.
  const done = result.status === "passed";
  const autoOnly = visiblePairs.every(pair => droppedPairs.has(`${pair.left_id}/${pair.right_id}`));
  return <details open={!done}>
    <summary>{done ? `${autoOnly ? "Cặp đã tự lọc" : "Cặp đã rà"} (${visiblePairs.length})` : `Cặp câu cần rà (${visiblePairs.length})`}</summary>
    <p>{done ? "Bộ câu hỏi đã đạt. Các cặp dưới đây chỉ để xem lại câu nào được giữ, câu nào bị bỏ."
      : "Giữ cả hai nếu mỗi câu cần một câu trả lời khác nhau. Bạn có thể sửa nội dung hoặc chọn lại câu được giữ."}</p>
    {!!result.report.final_pairs?.unreviewed_pair_count && <p>
      Vòng này còn {result.report.final_pairs.unreviewed_pair_count} cặp ngoài giới hạn rà tự động 36 cặp.
    </p>}
    {visiblePairs.map(pair => {
      const pairKey = `${pair.left_id}/${pair.right_id}`;
      return <fieldset key={pairKey} className="b04-review-pair" disabled={busy || done}>
        <legend>{pair.left_id} ↔ {pair.right_id} · cosine {formatScore(pair.similarity)}</legend>
        <p className="b04-review-reason">{pair.note}</p>
        {done ? null : pair.similarity < 0.9 ? <button type="button" className="button button-secondary" aria-pressed={!!distinctPairs[pairKey]}
          onClick={() => {
            setDistinctPairs(previous => ({ ...previous, [pairKey]: [pair.left_id, pair.right_id] }));
            setChoices(previous => ({ ...previous, [pair.left_id]: rows.get(pair.left_id)!.text,
              [pair.right_id]: rows.get(pair.right_id)!.text }));
          }}> {distinctPairs[pairKey] ? "Đã xác nhận giữ cả hai" : "Giữ cả hai, khác mục tiêu"}</button> : <p className="b04-review-reason">Cosine từ 0,90: bỏ một câu hoặc sửa nội dung rồi kiểm tra lại.</p>}
        <div className="b04-review-questions">
          {[pair.left_id, pair.right_id].map(id => {
            const row = rows.get(id);
            if (!row) return null;
            const keep = included(id);
            return <section key={id} className="b04-review-question" data-kept={keep} aria-label={`Câu ${id}`}>
              <div className="b04-review-meta">
                <strong>{id}</strong>
                <span className={`prompt-row-state ${keep ? "is-kept" : "is-dropped"}`}>{keep ? "Giữ" : "Bỏ"}</span>
                <span className={`prompt-intent intent-${row.intent}`}>{intentLabels[row.intent]}</span>
              </div>
              <p className="b04-review-text">{choices[id] ?? row.text}</p>
              <p className="b04-review-topic">{row.topic}</p>
              {!done && <div className="b04-review-buttons">
                <button type="button" className="button button-secondary" onClick={() => choose(id, keep ? null : row.text)}>
                  {keep ? `Bỏ ${id}` : `Giữ ${id}`}
                </button>
                <button type="button" className="button button-secondary" onClick={() => {
                  setDraft(choices[id] ?? row.text);
                  setEditing({ id, pair: pairKey });
                }}>Sửa {id}</button>
              </div>}
              {editing?.id === id && editing.pair === pairKey && <div className="b04-review-editor">
                <label htmlFor={editorId}>Nội dung thay thế cho {id}</label>
                <textarea id={editorId} rows={3} maxLength={1000} value={draft}
                  onChange={event => setDraft(event.target.value)} />
                <div className="b04-review-buttons">
                  <button type="button" className="button button-primary" disabled={!draft.trim()}
                    onClick={() => { choose(id, draft.trim()); setEditing(undefined); }}>Áp dụng nội dung</button>
                  <button type="button" className="button button-secondary" onClick={() => setEditing(undefined)}>Hủy sửa</button>
                </div>
              </div>}
            </section>;
          })}
        </div>
      </fieldset>;
    })}
    {!done && <div className="b04-review-footer">
      <div>
        <p role="status"><strong>Đang giữ {count} câu</strong>{count < 30 && ` · Cần thêm ít nhất ${30 - count} câu`}</p>
        {!consent && <small>Tích xác nhận gửi dữ liệu tới model ở phần lọc trùng phía trên.</small>}
      </div>
      <button type="button" className="button button-primary" disabled={busy || !consent || count === 0 ||
        !!editing || !Object.keys(choices).length} onClick={() => onCheck(choices, Object.values(distinctPairs))}>{count < 30 ? "Bổ sung câu còn thiếu và kiểm tra" : "Kiểm tra và lưu tập đã rà"}</button>
    </div>}
  </details>;
}
