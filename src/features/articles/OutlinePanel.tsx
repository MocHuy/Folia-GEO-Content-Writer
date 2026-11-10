import type { OutlinePlan } from "../../types";

export default function OutlinePanel({ outline }: { outline?: OutlinePlan }) {
  if (!outline)
    return <p>Chưa có dàn ý. Dàn ý xuất hiện sau bước lập kế hoạch.</p>;
  return (
    <div className="writer-panel">
      <dl className="writer-metadata">
        <div>
          <dt>Tiêu đề dự kiến</dt>
          <dd>{outline.title}</dd>
        </div>
        <div>
          <dt>Meta description</dt>
          <dd>{outline.meta_description}</dd>
        </div>
        <div>
          <dt>Từ khóa</dt>
          <dd>
            {[outline.primary_keyword, ...outline.secondary_keywords].join(
              ", ",
            )}
          </dd>
        </div>
      </dl>
      <details open>
        <summary>Prompt mục tiêu ({outline.target_prompts.length})</summary>
        <ul>
          {outline.target_prompts.map((prompt) => (
            <li key={prompt.id}>{prompt.text}</li>
          ))}
        </ul>
      </details>
      {outline.sections.map((section) => (
        <section className="writer-finding" key={section.id}>
          <div className="writer-rule-label">
            H{section.level} · {section.format} ·{" "}
            {section.needs_citation ? "Cần nguồn" : "Theo ngữ cảnh"}
          </div>
          <h3>{section.heading}</h3>
          <p>{section.answer_first}</p>
          <ul>
            {section.points.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
          {!!section.target_prompt_ids.length && (
            <small>Prompt: {section.target_prompt_ids.join(", ")}</small>
          )}
        </section>
      ))}
      <details>
        <summary>FAQ ({outline.faq.length})</summary>
        <ul>
          {outline.faq.map((item, index) => (
            <li key={index}>{item.question}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}
