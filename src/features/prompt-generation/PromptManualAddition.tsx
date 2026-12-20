import { useId, useState } from "react";
import type { CSSProperties } from "react";
import { CheckCircle2, CircleAlert } from "lucide-react";
import { intentLabels } from "./types";
import { formatScore } from "./issues";
import type { Intent, SavedPromptInput, SemanticDedupResult } from "./types";

export type ManualAddition = { text: string; topic: string; intent: Intent; persona: string };
const TARGET = 30;
// Each intent needs at least 15% of the set: 5 of 30.
const INTENT_MINIMUM = Math.ceil(TARGET * 0.15);
const intentHints: Record<Intent, string> = {
  informational: "Hỏi để hiểu một đặc điểm hoặc biết cách sử dụng.",
  navigational: "Hỏi nơi tìm trang, tài liệu hoặc thông tin cụ thể.",
  commercial: "Hỏi để so sánh và lựa chọn trước khi mua.",
  transactional: "Hỏi cách đặt mua, thanh toán hoặc xử lý đơn hàng.",
};
const criteria: Record<string, string> = {
  intent: "Ý định", natural_clear: "Diễn đạt rõ ràng", useful_on_topic: "Phù hợp chủ đề và chân dung",
  grounded_presuppositions: "Thông tin có căn cứ", distinct_meaning: "Khác ý nghĩa các câu đã có",
};
const words = (text: string) => text.toLocaleLowerCase("vi").match(/[\p{L}\p{N}]+/gu) ?? [];

export default function PromptManualAddition({ input, result, busy, onCheck, notice = "" }: {
  input: SavedPromptInput; result: SemanticDedupResult; busy: boolean;
  onCheck: (addition: ManualAddition) => void; notice?: string;
}) {
  const id = useId();
  const rows = result.candidate_prompts;
  const intentOrder = Object.keys(intentLabels) as Intent[];
  const intentCount = (value: Intent) => rows.filter(row => row.intent === value).length;
  const topicCount = (value: string) => rows.filter(row => row.topic === value).length;
  const topics = input.prompt_set.topics;
  // Start on the thinnest topic and intent: that is where the set is short.
  const [text, setText] = useState("");
  const [topic, setTopic] = useState(() => [...topics].sort((a, b) => topicCount(a) - topicCount(b))[0]);
  const [intent, setIntent] = useState<Intent>(() => [...intentOrder].sort((a, b) => intentCount(a) - intentCount(b))[0]);
  const [persona, setPersona] = useState(input.brand.attributes.personas[0]?.id ?? "");
  const intentDeficit = intentOrder.reduce((sum, kind) => sum + Math.max(0, INTENT_MINIMUM - intentCount(kind)), 0);
  const missing = Math.max(TARGET - rows.length, intentDeficit);
  const refillSpent = result.report.issues.some(issue => issue.code === "refill_limit_exhausted");
  const terms = new Set(words(text));
  // The questions a new one is most likely to repeat: same topic and intent, closest wording first.
  const same = rows.filter(row => row.topic === topic && row.intent === intent)
    .map(row => ({ row, score: words(row.text).filter(word => terms.has(word)).length }))
    .sort((a, b) => b.score - a.score).slice(0, 6);
  const check = result.report.manual_check;
  // The review error repeats what the heading already says; other errors (a failed save) are shown.
  const extraNotice = notice && !notice.startsWith("Tập sau rà soát chưa đạt") ? notice : "";
  return <section className="prompt-dedup-card b04-manual-card" aria-label="Nhập thêm câu hỏi">
    <header className="b04-manual-head">
      <div>
        <h3>Bổ sung câu hỏi</h3>
        <p className="b04-manual-intro">{missing ? `Thêm ${missing} câu để hoàn tất bộ câu hỏi.` : "Thêm một câu hỏi cho bộ hiện tại."}</p>
        {refillSpent && missing > 0 && <p className="b04-manual-reason">Sinh bù tự động đã dùng hết lượt mà bộ vẫn thiếu câu.</p>}
      </div>
      <div className="b04-manual-meter" style={{ "--share": `${Math.min(rows.length, TARGET) / TARGET * 100}%` } as CSSProperties}>
        <p><strong>{rows.length}</strong><span>/{TARGET} câu</span></p>
        <span className="b04-manual-bar" aria-hidden="true" />
      </div>
    </header>
    {extraNotice && <p role="alert" className="error-inline">{extraNotice}</p>}
    {check && <div role="status" className={`b04-manual-check ${check.accepted ? "is-pass" : "is-fail"}`}>
      <p className="b04-manual-check-title">
        {check.accepted ? <CheckCircle2 size={16} aria-hidden="true" /> : <CircleAlert size={16} aria-hidden="true" />}
        <strong>{check.accepted ? "Câu vừa nhập được giữ lại." : "Câu vừa nhập chưa được chấp nhận."}</strong>
      </p>
      {check.error && <p>Chưa hoàn tất kiểm tra bằng model. Bạn có thể thử lại.</p>}
      {check.judgments.map(judgment => <ul key={judgment.id}>
        {Object.entries(criteria).filter(([key]) => judgment[key] && judgment[key] !== "pass").map(([key, label]) =>
          <li key={key}>{label}: {judgment[key] === "fail" ? "Chưa đạt" : "Cần làm rõ"}</li>)}
      </ul>)}
      {check.nearest.some(row => row.similarity >= 0.8) && <details><summary>Câu gần nghĩa cần đối chiếu</summary>
        <ul>{check.nearest.filter(row => row.similarity >= 0.8).map(row => <li key={row.id}>{row.text}, cosine {formatScore(row.similarity)}</li>)}</ul>
        <p>Điểm gần nghĩa là gợi ý đối chiếu. Xem kết luận và lý do của các cặp câu trong phần rà soát phía trên.</p>
      </details>}
    </div>}
    <fieldset className="b04-manual-fields" disabled={busy}>
      <div className="b04-manual-body">
        <div className="b04-manual-form">
          <fieldset className="b04-choice">
            <legend>Ý định</legend>
            <div className="b04-choice-row">{intentOrder.map(value => {
              const count = intentCount(value);
              return <label key={value} className="b04-choice-chip" data-short={count < INTENT_MINIMUM || undefined}>
                <input type="radio" name={`${id}-intent`} value={value} checked={intent === value}
                  onChange={() => setIntent(value)} />
                <span>{intentLabels[value]}</span><small aria-label={`${count} câu`}>{count}</small>
              </label>; })}</div>
            <p className="b04-manual-hint">{intentHints[intent]}{intentCount(intent) < INTENT_MINIMUM
              ? ` Ý định này đang có ${intentCount(intent)} câu, cần ít nhất ${INTENT_MINIMUM}.` : ""}</p>
          </fieldset>
          {topics.length > 1 && <fieldset className="b04-choice">
            <legend>Chủ đề</legend>
            <div className="b04-choice-row">{topics.map(value => <label key={value} className="b04-choice-chip">
              <input type="radio" name={`${id}-topic`} value={value} checked={topic === value} onChange={() => setTopic(value)} />
              <span>{value}</span><small aria-label={`${topicCount(value)} câu`}>{topicCount(value)}</small>
            </label>)}</div>
          </fieldset>}
          <div className="prompt-dedup-field b04-manual-persona"><label htmlFor={`${id}-persona`}>Chân dung khách hàng</label>
            <select id={`${id}-persona`} value={persona} onChange={event => setPersona(event.target.value)}>
              {input.brand.attributes.personas.map(value => <option key={value.id} value={value.id}>{value.name}</option>)}
            </select></div>
          <div className="prompt-dedup-field"><div className="b04-manual-text-label">
            <label htmlFor={`${id}-text`}>Câu hỏi mới</label><span>{text.length}/1.000</span></div>
            <textarea id={`${id}-text`} rows={3} placeholder="Viết một câu hỏi cụ thể từ góc nhìn của khách hàng…" maxLength={1000}
              value={text} onChange={event => setText(event.target.value)} />
          </div>
        </div>
        <aside className="b04-manual-related" aria-label="Câu đã có cùng chủ đề và ý định">
          <p className="b04-manual-related-title">Câu đã có</p>
          <p className="b04-manual-related-meta">{intentLabels[intent]}, {topic}</p>
          {same.length ? <ol>{same.map(({ row, score }) => <li key={row.id} data-close={text.trim() && score >= 3 || undefined}>
            {row.text}</li>)}</ol>
            : <p className="b04-manual-related-empty">Chưa có câu nào cùng chủ đề và ý định.</p>}
          <p className="b04-manual-related-note">Viết câu khác ý các câu trên để không bị lọc trùng.</p>
        </aside>
      </div>
      <div className="b04-manual-footer">
        <p>Câu mới sẽ được kiểm tra ý định, chất lượng và độ trùng trước khi thêm vào bộ.</p>
        <button type="button" className="button button-primary" disabled={!text.trim() || !persona}
          onClick={() => onCheck({ text: text.trim(), topic, intent, persona })}>Kiểm tra câu vừa nhập</button>
      </div>
    </fieldset>
  </section>;
}
