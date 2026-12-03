import { ChevronDown, ChevronUp, PencilLine, Play } from "lucide-react";
import { useId, useState } from "react";
import type { OutlinePlan } from "../../types";

type Props = {
  outline: OutlinePlan;
  activeSection?: string;
  canEdit: boolean;
  hidden?: boolean;
  onDirty: (dirty: boolean) => void;
  onRun: (outline: OutlinePlan) => Promise<void>;
};

export default function OutlineEditor({
  outline,
  activeSection,
  canEdit,
  hidden,
  onDirty,
  onRun,
}: Props) {
  const [expanded, setExpanded] = useState(true);
  const panelId = useId();
  const [draft, setDraft] = useState<OutlinePlan | null>(null);
  const [busy, setBusy] = useState(false);
  const plan = draft ?? outline;
  const changed =
    draft !== null && JSON.stringify(draft) !== JSON.stringify(outline);

  function update(next: OutlinePlan | null) {
    setDraft(next);
    onDirty(next !== null && JSON.stringify(next) !== JSON.stringify(outline));
  }

  return (
    <section
      className="article-outline"
      hidden={hidden}
      aria-labelledby="article-outline-title"
    >
      <div className="article-outline-heading">
        <h2 id="article-outline-title">
          <button
            type="button"
            className="outline-disclosure"
            aria-expanded={expanded}
            aria-controls={panelId}
            onClick={() => setExpanded(!expanded)}
          >
            <ChevronDown size={15} /> Dàn ý
          </button>
        </h2>
        {!draft && canEdit && (
          <button
            className="text-link"
            onClick={() => {
              setExpanded(true);
              update(structuredClone(outline));
            }}
          >
            <PencilLine size={14} /> Sửa dàn ý
          </button>
        )}
      </div>
      <div
        id={panelId}
        className="outline-sliding"
        data-expanded={expanded}
        inert={!expanded}
      >
        <div>
          {draft ? (
            <form
              className="form-stack outline-fields"
              onSubmit={async (event) => {
                event.preventDefault();
                setBusy(true);
                try {
                  await onRun(draft);
                  update(null);
                } catch {
                  // The page displays the server error and the form keeps the edited outline.
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                Tiêu đề dự kiến
                <input
                  required
                  minLength={8}
                  maxLength={180}
                  value={draft.title}
                  disabled={busy}
                  onChange={(event) =>
                    update({ ...draft, title: event.target.value })
                  }
                />
              </label>
              <label>
                Mô tả bài (50 đến 160 ký tự)
                <textarea
                  required
                  minLength={50}
                  maxLength={160}
                  rows={2}
                  value={draft.meta_description}
                  disabled={busy}
                  onChange={(event) =>
                    update({ ...draft, meta_description: event.target.value })
                  }
                />
              </label>
              {draft.sections.map((section, index) => {
                function setSection(changes: Partial<typeof section>) {
                  update({
                    ...draft!,
                    sections: draft!.sections.map((item) =>
                      item.id === section.id ? { ...item, ...changes } : item,
                    ),
                  });
                }
                function move(offset: number) {
                  const sections = [...draft!.sections];
                  const other = index + offset;
                  [sections[index], sections[other]] = [
                    sections[other],
                    sections[index],
                  ];
                  update({ ...draft!, sections });
                }
                return (
                  <details key={section.id} className="outline-edit-section">
                    <summary>{section.heading || `Mục ${index + 1}`}</summary>
                    <div className="form-stack">
                      <label>
                        Tên đề mục
                        <input
                          required
                          maxLength={180}
                          value={section.heading}
                          disabled={busy}
                          onChange={(event) =>
                            setSection({ heading: event.target.value })
                          }
                        />
                      </label>
                      <label>
                        Câu trả lời mở đầu
                        <textarea
                          rows={2}
                          value={section.answer_first}
                          disabled={busy}
                          onChange={(event) =>
                            setSection({ answer_first: event.target.value })
                          }
                        />
                      </label>
                      <label>
                        Ý chính, mỗi dòng một ý
                        <textarea
                          rows={3}
                          value={section.points.join("\n")}
                          disabled={busy}
                          onChange={(event) =>
                            setSection({
                              points: event.target.value.split("\n"),
                            })
                          }
                        />
                      </label>
                      <div className="outline-move">
                        <button
                          type="button"
                          className="button button-secondary"
                          aria-label="Đưa mục lên"
                          disabled={
                            busy ||
                            index === 0 ||
                            (index === 1 && section.level !== 2)
                          }
                          onClick={() => move(-1)}
                        >
                          <ChevronUp size={15} />
                        </button>
                        <button
                          type="button"
                          className="button button-secondary"
                          aria-label="Đưa mục xuống"
                          disabled={
                            busy ||
                            index === draft.sections.length - 1 ||
                            (index === 0 && draft.sections[1]?.level !== 2)
                          }
                          onClick={() => move(1)}
                        >
                          <ChevronDown size={15} />
                        </button>
                      </div>
                    </div>
                  </details>
                );
              })}
              <details className="outline-edit-section">
                <summary>Câu hỏi thường gặp ({draft.faq.length})</summary>
                <div className="form-stack">
                  {draft.faq.map((item, index) => (
                    <label key={index}>
                      Câu hỏi {index + 1}
                      <input
                        required
                        maxLength={180}
                        value={item.question}
                        disabled={busy}
                        onChange={(event) =>
                          update({
                            ...draft,
                            faq: draft.faq.map((question, at) =>
                              at === index
                                ? { ...question, question: event.target.value }
                                : question,
                            ),
                          })
                        }
                      />
                    </label>
                  ))}
                </div>
              </details>
              <button
                className="button button-primary"
                disabled={!changed || busy || !canEdit}
              >
                <Play size={15} /> Lưu dàn ý và viết lại
              </button>
              <button
                className="text-link"
                type="button"
                disabled={busy}
                onClick={() => {
                  if (!changed || window.confirm("Bỏ thay đổi dàn ý chưa lưu?"))
                    update(null);
                }}
              >
                Hủy sửa
              </button>
            </form>
          ) : (
            <>
              <ol className="outline-links">
                {plan.sections.map((section) => (
                  <li
                    key={section.id}
                    className={section.level === 3 ? "outline-child" : ""}
                    data-current={section.id === activeSection}
                  >
                    <button
                      onClick={() =>
                        document
                          .getElementById(`draft-section-${section.id}`)
                          ?.scrollIntoView({
                            block: "start",
                            behavior: matchMedia(
                              "(prefers-reduced-motion: reduce)",
                            ).matches
                              ? "instant"
                              : "smooth",
                          })
                      }
                    >
                      {section.heading}
                    </button>
                  </li>
                ))}
              </ol>
              <details className="outline-edit-section">
                <summary>Ý chính và câu hỏi</summary>
                {plan.sections.map((section) => (
                  <div key={section.id}>
                    <strong>{section.heading}</strong>
                    <p>{section.answer_first}</p>
                    <ul>
                      {section.points.map((point, i) => (
                        <li key={i}>{point}</li>
                      ))}
                    </ul>
                  </div>
                ))}
                <ul>
                  {plan.faq.map((item, i) => (
                    <li key={i}>{item.question}</li>
                  ))}
                </ul>
              </details>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
