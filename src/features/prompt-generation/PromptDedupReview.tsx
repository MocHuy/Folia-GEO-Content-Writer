import { useId, useState } from "react";
import { Pencil } from "lucide-react";
import { intentLabels } from "./types";
import { manualOrder, promptIdLabel } from "./issues";
import type { SemanticDedupResult } from "./types";

export type ReviewChoices = Record<string, string | null>;
type Decision = "both" | "left" | "right";

/** Model reasons are shown only when they read as a sentence, never as an internal code. */
const sentence = (text?: string | null) => text && !/^[\w.:-]+$/.test(text.trim()) ? text.trim() : "";
// Rounded down: 0.897 rounded to "90%" while "Giữ cả hai" stayed open, because the hard limit is 0.9
// (web B04 10/12/2026). The small epsilon keeps 0.29 * 100 (just under 29) at 29.
const percent = (value: number) => `${Math.floor(value * 100 + 1e-9)}%`;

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
  const manualIds = manualOrder([...rows.keys()]);
  const kept = new Set(result.candidate_prompts.map(row => row.id));
  const pairs = [
    ...(result.report.final_pairs?.protected_pairs ?? []).map(pair => ({ ...pair, note: "Gần giống nhưng hỏi theo tiêu chí khác nhau." })),
    ...(result.report.final_pairs?.review_pairs ?? []).map(pair => ({ ...pair,
      note: pair.reason === "similar_purchase_request" ? "Cùng một nhu cầu mua." : "Gần tới ngưỡng bị coi là trùng." })),
    ...result.report.rounds.flatMap(round => round.removed.map(pair => ({
      left_id: pair.kept_id, right_id: pair.dropped_id, similarity: pair.similarity,
      note: [`Hệ thống đã tự bỏ ${promptIdLabel(pair.dropped_id, manualIds)} vì trùng ý.`, sentence(pair.explanation)].filter(Boolean).join(" "),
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
  const decided = visiblePairs.filter(pair => (!included(pair.left_id) && !included(pair.right_id)) ||
    decisionOf(`${pair.left_id}/${pair.right_id}`, pair.left_id, pair.right_id)).length;
  // A question in several open pairs (web B04 10/12/2026: p-11 in three, p-03 and p-09 in two):
  // dropping it settles all of them at once, which was hard to see pair by pair.
  const shared = [...new Set(visiblePairs.flatMap(pair => [pair.left_id, pair.right_id]))].map(id => ({
    id, numbers: visiblePairs.flatMap((pair, index) => (pair.left_id === id || pair.right_id === id) &&
      !droppedPairs.has(`${pair.left_id}/${pair.right_id}`) &&
      !decisionOf(`${pair.left_id}/${pair.right_id}`, pair.left_id, pair.right_id) ? [index + 1] : []),
  })).filter(item => item.numbers.length > 1 && included(item.id) && rows.has(item.id));

  const list = (history?: boolean) => <ol className="b04-pairs">
    {visiblePairs.map((pair, index) => {
      const pairKey = `${pair.left_id}/${pair.right_id}`;
      if (history !== undefined && droppedPairs.has(pairKey) !== history) return null;
      const decision = decisionOf(pairKey, pair.left_id, pair.right_id);
      const strict = pair.similarity >= 0.9;
      const name = `${groupId}-${index}`;
      return <li key={pairKey} className="b04-pair" data-decided={decision ? "yes" : "no"}>
        <div className="b04-pair-head">
          <strong>Cặp {index + 1}</strong>
          <span className="b04-pair-score" title={`Cosine ${pair.similarity.toFixed(3)}`}>giống {percent(pair.similarity)}</span>
          {!done && <span className="b04-pair-state">{decision ? "Đã chọn" : "Chưa chọn"}</span>}
        </div>
        {pair.note && <p className="b04-pair-note">{pair.note}</p>}
        <div className="b04-pair-options" role={done ? undefined : "radiogroup"}
          aria-label={done ? undefined : `Quyết định cho cặp ${index + 1}`}>
          {([[pair.left_id, "left"], [pair.right_id, "right"]] as const).map(([id, side]) => {
            const row = rows.get(id);
            if (!row) return null;
            const keep = included(id);
            const open = editing?.id === id && editing.pair === pairKey;
            const body = <>
              <span className="b04-option-meta">{promptIdLabel(id, manualIds)}, {intentLabels[row.intent]}{!keep && ", bỏ"}</span>
              <span className="b04-option-text">{choices[id] ?? row.text}</span>
            </>;
            return <div key={id} className="b04-option" data-kept={keep} data-selected={decision === side || decision === "both"}>
              {done ? <div className="b04-option-body">{body}</div> :
                <label className="b04-option-body">
                  <input type="radio" name={name} value={side} checked={decision === side} disabled={busy}
                    aria-label={`Chỉ giữ ${id}`} onChange={() => decide(pairKey, pair.left_id, pair.right_id, side)} />
                  {body}
                </label>}
              {!done && !open && <button type="button" className="b04-option-edit" disabled={busy}
                aria-label={`Sửa ${id}`} title="Sửa câu" onClick={() => { setDraft(choices[id] ?? row.text); setEditing({ id, pair: pairKey }); }}>
                <Pencil size={13} aria-hidden="true" /></button>}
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
            </div>;
          })}
          {!done && <label className="b04-both" data-disabled={strict ? "yes" : "no"}>
            <input type="radio" name={name} value="both" checked={decision === "both"} disabled={busy || strict}
              onChange={() => decide(pairKey, pair.left_id, pair.right_id, "both")} />
            <span>Giữ cả hai</span>
            <small>{strict ? "Giống từ 90%: chỉ giữ một câu, hoặc sửa một câu cho khác đi." : "khi mỗi câu cần một câu trả lời riêng"}</small>
          </label>}
        </div>
      </li>;
    })}
  </ol>;

  if (done) return <details className="b04-review is-done">
    <summary>{autoOnly ? "Cặp đã tự lọc" : "Cặp đã rà"} ({visiblePairs.length})</summary>
    {list()}
  </details>;

  const includedRows = [...rows.values()].filter(row => included(row.id));
  const intentDeficit = Object.keys(intentLabels).reduce((sum, kind) => sum +
    Math.max(0, 5 - includedRows.filter(row => row.intent === kind).length), 0);
  const missing = Math.max(30 - count, intentDeficit);
  return <section className="b04-review" aria-label="Rà soát cặp câu gần giống">
    <p className="b04-review-hint">Bấm vào câu muốn giữ, hoặc chọn giữ cả hai. Có thể sửa câu cho khác đi.
      {!!result.report.final_pairs?.unreviewed_pair_count &&
        ` Còn ${result.report.final_pairs.unreviewed_pair_count} cặp ngoài giới hạn rà tự động 36 cặp.`}</p>
    {!!shared.length && <ul className="b04-shared" aria-label="Câu nằm trong nhiều cặp">
      {shared.map(item => <li key={item.id}>
        <span><strong>{promptIdLabel(item.id, manualIds)}</strong> có trong {item.numbers.length} cặp ({item.numbers.map(n => `cặp ${n}`).join(", ")}).
          Bỏ {promptIdLabel(item.id, manualIds)} sẽ xử lý cả {item.numbers.length} cặp.</span>
        <button type="button" className="button button-secondary button-small" disabled={busy}
          onClick={() => { setEditing(undefined); choose(item.id, null); }}>Bỏ {promptIdLabel(item.id, manualIds)}</button>
      </li>)}
    </ul>}
    {!autoOnly && list(false)}
    {droppedPairs.size > 0 && <details>
      <summary>Cặp đã tự lọc ({visiblePairs.filter(pair => droppedPairs.has(`${pair.left_id}/${pair.right_id}`)).length})</summary>
      {list(true)}
    </details>}
    <div className="b04-review-footer">
      <p role="status">
        <strong>Đã chọn {decided}/{visiblePairs.length} cặp</strong>
        <span>Đang giữ {count} câu</span>
        {missing > 0 && <span>sẽ sinh thêm {missing} câu khi kiểm tra</span>}
      </p>
      <button type="button" className="button button-primary" disabled={busy || count === 0 ||
        !!editing || !Object.keys(choices).length} onClick={() => onCheck(choices, Object.values(distinctPairs))}>
        {missing > 0 ? `Sinh thêm ${missing} câu và kiểm tra` : "Kiểm tra và lưu tập đã rà"}</button>
    </div>
  </section>;
}
