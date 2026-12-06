import { useId, useState } from "react";
import { Pencil } from "lucide-react";
import { intentLabels } from "./types";
import type { SemanticDedupResult } from "./types";

export type ReviewChoices = Record<string, string | null>;
type Decision = "both" | "left" | "right";

/** Model reasons are shown only when they read as a sentence, never as an internal code. */
const sentence = (text?: string | null) => text && !/^[\w.:-]+$/.test(text.trim()) ? text.trim() : "";
const percent = (value: number) => `${Math.round(value * 100)}%`;

export default function PromptDedupReview({ result, busy, onCheck }: {
  result: SemanticDedupResult;
  busy: boolean;
  onCheck: (choices: ReviewChoices, distinctPairs: string[][]) => void;
}) {
  const [distinctPairs, setDistinctPairs] = useState<Record<string, string[]>>({});
  const [choices, setChoices] = useState<ReviewChoices>({});
  const editorId = useId();
  const groupId = useId();
  const [editing, setEditing] = useState<{ id: string; pair: string }>();
  const [draft, setDraft] = useState("");
  const rows = new Map((result.comparison_prompts ?? result.candidate_prompts).map(row => [row.id, row]));
  const kept = new Set(result.candidate_prompts.map(row => row.id));
  const pairs = [
    ...(result.report.final_pairs?.protected_pairs ?? []).map(pair => ({ ...pair, note: "Gần giống nhưng hỏi theo tiêu chí khác nhau." })),
    ...(result.report.final_pairs?.review_pairs ?? []).map(pair => ({ ...pair,
      note: pair.reason === "similar_purchase_request" ? "Cùng một nhu cầu mua." : "Gần tới ngưỡng bị coi là trùng." })),
    ...result.report.rounds.flatMap(round => round.removed.map(pair => ({
      left_id: pair.kept_id, right_id: pair.dropped_id, similarity: pair.similarity,
      note: [`Hệ thống đã tự bỏ ${pair.dropped_id} vì trùng ý.`, sentence(pair.explanation)].filter(Boolean).join(" "),
    }))),
    ...(result.report.final_pairs?.semantic_decisions ?? []).map(pair => ({
      ...pair, note: [pair.verdict === "same_answer" ? "AI đánh giá hai câu có cùng câu trả lời." :
        pair.verdict === "different_answers" ? "AI đánh giá mỗi câu cần câu trả lời riêng." : "AI chưa chắc chắn, cần bạn xác nhận.",
      sentence(pair.reason)].filter(Boolean).join(" "),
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

  // The selected option always mirrors what will be saved, including earlier automatic removals.
  function decisionOf(pairKey: string, left: string, right: string): Decision | undefined {
    const keepLeft = included(left), keepRight = included(right);
    if (keepLeft && keepRight) return distinctPairs[pairKey] ? "both" : undefined;
    if (keepLeft) return "left";
    if (keepRight) return "right";
    return undefined;
  }

  function decide(pairKey: string, left: string, right: string, decision: Decision) {
    setEditing(undefined);
    if (decision === "both") {
      setDistinctPairs(previous => ({ ...previous, [pairKey]: [left, right] }));
      setChoices(previous => ({ ...previous, [left]: previous[left] ?? rows.get(left)!.text,
        [right]: previous[right] ?? rows.get(right)!.text }));
      return;
    }
    const [keep, drop] = decision === "left" ? [left, right] : [right, left];
    if (!included(keep)) choose(keep, rows.get(keep)!.text);
    choose(drop, null);
  }

  if (!visiblePairs.length) return null;
  // After the set passes, pairs are a record of what B04 already decided, not a to-do list.
  const done = result.status === "passed";
  const autoOnly = visiblePairs.every(pair => droppedPairs.has(`${pair.left_id}/${pair.right_id}`));
  const decided = visiblePairs.filter(pair => decisionOf(`${pair.left_id}/${pair.right_id}`, pair.left_id, pair.right_id)).length;

  const list = <ol className="b04-pairs">
    {visiblePairs.map((pair, index) => {
      const pairKey = `${pair.left_id}/${pair.right_id}`;
      const decision = decisionOf(pairKey, pair.left_id, pair.right_id);
      const strict = pair.similarity >= 0.9;
      const name = `${groupId}-${index}`;
      return <li key={pairKey} className="b04-pair" data-decided={decision ? "yes" : "no"}>
        <div className="b04-pair-head">
          <strong>Cặp {index + 1}</strong>
          <span className="b04-pair-score" title={`Cosine ${pair.similarity.toFixed(3)}`}>Giống {percent(pair.similarity)}</span>
          <span className="b04-pair-note">{pair.note}</span>
        </div>
        <div className="b04-pair-questions">
          {[pair.left_id, pair.right_id].map(id => {
            const row = rows.get(id);
            if (!row) return null;
            const keep = included(id);
            const open = editing?.id === id && editing.pair === pairKey;
            return <section key={id} className="b04-pair-question" data-kept={keep} aria-label={`Câu ${id}`}>
              <div className="b04-pair-meta">
                <span className="b04-pair-id">{id}</span>
                <span className={`prompt-intent intent-${row.intent}`}>{intentLabels[row.intent]}</span>
                <span className={`prompt-row-state ${keep ? "is-kept" : "is-dropped"}`}>{keep ? "Giữ" : "Bỏ"}</span>
              </div>
              <p className="b04-pair-text">{choices[id] ?? row.text}</p>
              {!done && !open && <button type="button" className="b04-pair-edit" disabled={busy}
                aria-label={`Sửa ${id}`} onClick={() => { setDraft(choices[id] ?? row.text); setEditing({ id, pair: pairKey }); }}>
                <Pencil size={12} aria-hidden="true" /> Sửa câu</button>}
              {open && <div className="b04-pair-editor">
                <label htmlFor={editorId}>Nội dung thay thế cho {id}</label>
                <textarea id={editorId} rows={3} maxLength={1000} value={draft} autoFocus
                  onChange={event => setDraft(event.target.value)} />
                <div className="b04-pair-editor-actions">
                  <button type="button" className="button button-primary button-small" disabled={!draft.trim()}
                    onClick={() => { choose(id, draft.trim()); setEditing(undefined); }}>Áp dụng</button>
                  <button type="button" className="button button-secondary button-small" onClick={() => setEditing(undefined)}>Hủy</button>
                </div>
              </div>}
            </section>;
          })}
        </div>
        {!done && <div className="b04-pair-choice" role="radiogroup" aria-label={`Quyết định cho cặp ${index + 1}`}>
          {([["both", "Giữ cả hai"], ["left", `Chỉ giữ ${pair.left_id}`], ["right", `Chỉ giữ ${pair.right_id}`]] as const).map(([value, label]) =>
            <label key={value} className="b04-pair-option" data-disabled={value === "both" && strict ? "yes" : "no"}>
              <input type="radio" name={name} value={value} checked={decision === value}
                disabled={busy || (value === "both" && strict)}
                onChange={() => decide(pairKey, pair.left_id, pair.right_id, value)} />
              <span>{label}</span>
            </label>)}
          {strict && <small>Giống từ 90%: chỉ giữ một câu, hoặc sửa một câu cho khác đi.</small>}
        </div>}
      </li>;
    })}
  </ol>;

  if (done) return <details className="b04-review is-done">
    <summary>{autoOnly ? "Cặp đã tự lọc" : "Cặp đã rà"} ({visiblePairs.length})</summary>
    {list}
  </details>;

  return <section className="b04-review" aria-label="Rà soát cặp câu gần giống">
    <div className="b04-review-intro">
      <h3>Cặp câu gần giống nhau</h3>
      <p>Với mỗi cặp, chọn giữ cả hai nếu mỗi câu cần một câu trả lời riêng, hoặc chỉ giữ một câu. Có thể sửa câu cho khác đi.</p>
      {!!result.report.final_pairs?.unreviewed_pair_count && <p>
        Còn {result.report.final_pairs.unreviewed_pair_count} cặp ngoài giới hạn rà tự động 36 cặp.
      </p>}
    </div>
    {list}
    <div className="b04-review-footer">
      <p role="status">
        <strong>Đã quyết định {decided}/{visiblePairs.length} cặp</strong>
        <span>Đang giữ {count} câu{count < 30 ? `, còn thiếu ${30 - count} câu: hệ thống sẽ sinh bổ sung khi kiểm tra` : ""}</span>
      </p>
      <button type="button" className="button button-primary" disabled={busy || count === 0 ||
        !!editing || !Object.keys(choices).length} onClick={() => onCheck(choices, Object.values(distinctPairs))}>
        {count < 30 ? "Bổ sung câu thiếu và kiểm tra" : "Kiểm tra và lưu tập đã rà"}</button>
    </div>
  </section>;
}
