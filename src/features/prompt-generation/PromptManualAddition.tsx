import { useId, useState } from "react";
import { intentLabels } from "./types";
import { formatScore } from "./issues";
import type { Intent, SavedPromptInput, SemanticDedupResult } from "./types";

export type ManualAddition = { text: string; topic: string; intent: Intent; persona: string };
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

export default function PromptManualAddition({ input, result, busy, consent, onCheck }: {
  input: SavedPromptInput; result: SemanticDedupResult; busy: boolean; consent: boolean;
  onCheck: (addition: ManualAddition) => void;
}) {
  const id = useId();
  const rows = result.candidate_prompts;
  const topics = [...input.prompt_set.topics].sort((a, b) =>
    rows.filter(row => row.topic === a).length - rows.filter(row => row.topic === b).length);
  const intents = (Object.keys(intentLabels) as Intent[]).sort((a, b) =>
    rows.filter(row => row.intent === a).length - rows.filter(row => row.intent === b).length);
  const [text, setText] = useState("");
  const [topic, setTopic] = useState(topics[0]);
  const [intent, setIntent] = useState<Intent>(intents[0]);
  const [persona, setPersona] = useState(input.brand.attributes.personas[0]?.id ?? "");
  const terms = new Set(text.toLocaleLowerCase("vi").match(/[\p{L}\p{N}]+/gu) ?? []);
  const related = rows.filter(row => row.topic === topic).map(row => ({ row,
    score: (row.text.toLocaleLowerCase("vi").match(/[\p{L}\p{N}]+/gu) ?? [])
      .filter(word => terms.has(word)).length,
  })).sort((a, b) => b.score - a.score).slice(0, 3);
  const check = result.report.manual_check;
  return <section className="prompt-dedup-card b04-manual-card" aria-label="Nhập thêm câu hỏi">
    <div className="b04-manual-heading">
      <h3>Bổ sung câu hỏi</h3><span className="b04-manual-count">{rows.length}/30 câu</span>
    </div>
    <p className="b04-manual-intro">{rows.length < 30 ? `Thêm ${30 - rows.length} câu để hoàn tất bộ câu hỏi.` : "Thêm một câu hỏi cho bộ hiện tại."}</p>
    {check && <div role="status">
      <strong>{check.accepted ? "Câu vừa nhập được giữ lại." : "Câu vừa nhập chưa được chấp nhận."}</strong>
      {check.error && <p>Chưa hoàn tất kiểm tra bằng model. Bạn có thể thử lại.</p>}
      {check.judgments.map(judgment => <ul key={judgment.id}>
        {Object.entries(criteria).filter(([key]) => judgment[key] && judgment[key] !== "pass").map(([key, label]) =>
          <li key={key}>{label} · {judgment[key] === "fail" ? "Chưa đạt" : "Cần làm rõ"}</li>)}
      </ul>)}
      {check.nearest.some(row => row.similarity >= 0.8) && <details><summary>Câu gần nghĩa cần đối chiếu</summary>
        <ul>{check.nearest.filter(row => row.similarity >= 0.8).map(row => <li key={row.id}>{row.text} · cosine {formatScore(row.similarity)}</li>)}</ul>
        <p>Điểm gần nghĩa là gợi ý đối chiếu. Xem kết luận và lý do của các cặp câu trong phần rà soát phía trên.</p>
      </details>}
    </div>}
    <fieldset className="b04-manual-fields" disabled={busy}>
      <div className="b04-manual-grid">
        <div className="prompt-dedup-field b04-manual-topic"><label htmlFor={`${id}-topic`}>Chủ đề</label>
          <select id={`${id}-topic`} value={topic} onChange={event => setTopic(event.target.value)}>
            {topics.map(value => <option key={value}>{value}</option>)}
          </select></div>
        <div className="prompt-dedup-field"><label htmlFor={`${id}-intent`}>Ý định</label>
          <select id={`${id}-intent`} value={intent} onChange={event => setIntent(event.target.value as Intent)}>
            {intents.map(value => <option key={value} value={value}>{intentLabels[value]}</option>)}
          </select><small className="b04-manual-hint">{intentHints[intent]}</small></div>
        <div className="prompt-dedup-field"><label htmlFor={`${id}-persona`}>Chân dung khách hàng</label>
          <select id={`${id}-persona`} value={persona} onChange={event => setPersona(event.target.value)}>
            {input.brand.attributes.personas.map(value => <option key={value.id} value={value.id}>{value.name}</option>)}
          </select></div>
      </div>
      <div className="prompt-dedup-field"><div className="b04-manual-text-label">
        <label htmlFor={`${id}-text`}>Câu hỏi mới</label><span>{text.length}/1.000</span></div>
        <textarea id={`${id}-text`} rows={4} placeholder="Viết một câu hỏi cụ thể từ góc nhìn của khách hàng…" maxLength={1000} value={text} onChange={event => setText(event.target.value)} />
      </div>
      <details className="b04-manual-related"><summary>Xem câu đã có trong chủ đề này</summary>
        <ul>{related.map(({ row }) => <li key={row.id}>{row.text}</li>)}</ul>
      </details>
      <div className="b04-manual-footer"><div>
        <p>Câu mới sẽ được kiểm tra trước khi thêm vào bộ.</p>
        {!consent && <small>Xác nhận gửi dữ liệu ở phần lọc trùng phía trên để tiếp tục.</small>}
      </div>
      <button type="button" className="button button-primary" disabled={!consent || !text.trim() || !persona}
        onClick={() => onCheck({ text: text.trim(), topic, intent, persona })}>Kiểm tra câu vừa nhập</button></div>
    </fieldset>
  </section>;
}
