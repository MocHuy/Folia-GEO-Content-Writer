import { useState } from "react";
import fixture from "../../../backend/assets/contracts/n4/article.fixture.json";
import type { Article } from "../../types";
import ArticleDocument from "../articles/ArticleDocument";
import OutlinePanel from "../articles/OutlinePanel";
import EditorPanel from "../articles/EditorPanel";
import "../articles/writer.css";

const article = fixture as unknown as Article;

export default function WriterPreview() {
  const [tab, setTab] = useState("outline");
  function locate(location: string) {
    setTab("document");
    requestAnimationFrame(() => {
      const target =
        location === "article" || location === "title"
          ? document.getElementById("writer-preview-title")
          : Array.from(
              document.querySelectorAll<HTMLElement>("[data-location]"),
            ).find((element) => element.dataset.location === location);
      if (target) {
        target.tabIndex = -1;
        target.scrollIntoView({ block: "center" });
        target.focus({ preventScroll: true });
      }
    });
  }
  return (
    <section className="document-panel">
      <div className="writer-panel">
        <p className="capability-note">
          Mẫu N4 chạy offline bằng stub. Điểm và nhận xét LLM là fixture, chưa
          đo chất lượng model.
        </p>
        <h2 id="writer-preview-title">{article.title}</h2>
        <div className="document-tabs" role="group" aria-label="Xem mẫu N4">
          {[
            ["outline", "Dàn ý"],
            ["document", "Bản thảo"],
            ["editor", "Editor"],
          ].map(([id, label]) => (
            <button
              key={id}
              className={tab === id ? "active" : ""}
              aria-pressed={tab === id}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {tab === "outline" && <OutlinePanel outline={article.outline} />}
      {tab === "document" && (
        <ArticleDocument
          article={article}
          sources={article.evidenceSources || []}
          highlight={false}
          onSource={() => {}}
        />
      )}
      {tab === "editor" && (
        <EditorPanel
          article={article}
          onLocate={locate}
          onRun={() => {}}
          onValidate={() => {}}
          busy={false}
          canRun={false}
        />
      )}
    </section>
  );
}
