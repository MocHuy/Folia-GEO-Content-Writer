import type {
  ActiveArticleActivity,
  Article,
  Claim,
  EditorItem,
  Source,
} from "../../types";
import { AgentDocumentMark, AgentReviewNotes } from "./AgentDocumentMark";
import { agentByNode } from "./articleAgents";

export default function ArticleDocument({
  article,
  sources = [],
  activeClaim,
  highlight,
  onSource,
  saved = false,
  running = false,
  activity,
  preview = false,
  status,
  approvalCurrent,
  pendingSections,
  reviewItems = [],
}: {
  article: Pick<
    Article,
    | "contentVersion"
    | "excerpt"
    | "metaDescription"
    | "outline"
    | "content"
    | "sourceIds"
    | "engine"
  >;
  sources?: Source[];
  activeClaim?: Claim;
  highlight: boolean;
  onSource?: (source: Source) => void;
  saved?: boolean;
  running?: boolean;
  activity?: ActiveArticleActivity | null;
  preview?: boolean;
  status?: Article["status"];
  approvalCurrent?: boolean;
  pendingSections?: Set<string>;
  reviewItems?: EditorItem[];
}) {
  function text(value: string) {
    return value.split(/(\[\d+\])/g).map((part, index) => {
      if (/^\[\d+\]$/.test(part)) {
        const source = sources.find(
          (item) =>
            item.id === article.sourceIds[Number(part.slice(1, -1)) - 1],
        );
        return source && onSource ? (
          <button
            key={index}
            className="citation-ref"
            aria-label={`Mở nguồn ${part}: ${source.title}`}
            onClick={() => onSource(source)}
          >
            {part}
          </button>
        ) : (
          part
        );
      }
      if (!highlight || !activeClaim?.text || !part.includes(activeClaim.text))
        return part;
      return (
        <span key={index}>
          {part.split(activeClaim.text).map((piece, at) => (
            <span key={at}>
              {at > 0 && (
                <mark data-active-claim="true" tabIndex={-1}>
                  {activeClaim.text}
                </mark>
              )}
              {piece}
            </span>
          ))}
        </span>
      );
    });
  }
  const activeAgent = activity ? agentByNode[activity.node] : undefined;
  const activeLocation =
    activity?.location ||
    (activeAgent === "editor"
      ? article.excerpt
        ? "excerpt"
        : "content.0.heading"
      : "");
  const firstWritingSection =
    activity?.sectionIds?.[0] ||
    (activeAgent === "writer" && !activeLocation && !activity?.preview
      ? article.content[0]?.id
      : undefined);

  function block(value: string, location: string, writingSection = false) {
    const agent =
      running &&
      (location === activeLocation || (writingSection && !activeLocation))
        ? activeAgent
        : undefined;
    const notes = reviewItems.filter((item) => item.location === location);
    return (
      <>
        <AgentDocumentMark
          text={value}
          track={running}
          agent={agent}
          revising={activity?.revising}
        >
          {text(value)}
        </AgentDocumentMark>
        <AgentReviewNotes notes={notes} />
      </>
    );
  }

  const documentLabel = preview
    ? "Bản thảo đang soạn"
    : saved ? "Bản đã lưu"
      : status === "published" ? (approvalCurrent ? "Bản đã duyệt" : "Bản cần kiểm tra lại")
        : status === "review" ? "Bản chờ duyệt"
          : "Bản thảo";
  return (
    <>
      <div className="document-topline">
        <span>{documentLabel}</span>
      </div>
      <article className="prose">
        {article.excerpt && (
          <p className="document-lede" data-location="excerpt">
            {block(article.excerpt, "excerpt")}
          </p>
        )}
        {!saved && (
          <AgentReviewNotes
            notes={reviewItems.filter(
              (item) =>
                item.location === "title" || item.location === "article",
            )}
          />
        )}
        {!preview && (article.outline || article.metaDescription) && (
          <details className="article-seo-details">
            <summary>Mô tả SEO</summary>
            <p data-location="metaDescription">
              {block(
                article.metaDescription || "Chưa có mô tả SEO.",
                "metaDescription",
              )}
            </p>
          </details>
        )}
        {article.content.map((section, index) => (
          <section
            key={section.id ?? index}
            id={
              !saved && section.id ? `draft-section-${section.id}` : undefined
            }
          >
            {section.level === 3 ? (
              <h3 data-location={`content.${index}.heading`}>
                {block(
                  section.heading,
                  `content.${index}.heading`,
                  !!section.id && section.id === firstWritingSection,
                )}
              </h3>
            ) : (
              <h2 data-location={`content.${index}.heading`}>
                {block(
                  section.heading,
                  `content.${index}.heading`,
                  !!section.id && section.id === firstWritingSection,
                )}
              </h2>
            )}
            {section.id && pendingSections?.has(section.id) && (
              <p className="draft-section-pending" aria-label="Chờ nội dung">
                ···
              </p>
            )}
            {section.paragraphs.map((paragraph, p) =>
              index === 0 && p === 0 && paragraph === article.excerpt ? null : (
                <p key={p} data-location={`content.${index}.paragraphs.${p}`}>
                  {block(paragraph, `content.${index}.paragraphs.${p}`)}
                </p>
              ),
            )}
            {!!section.table?.length && (
              <div
                className="prose-table-scroll"
                role="region"
                aria-label={`Bảng trong mục ${section.heading}`}
                tabIndex={0}
              >
                <table>
                  <thead>
                    <tr>
                      {section.table[0].map((cell, i) => (
                        <th
                          key={i}
                          data-location={`content.${index}.table.0.${i}`}
                        >
                          {block(cell, `content.${index}.table.0.${i}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {section.table.slice(1).map((row, i) => (
                      <tr key={i}>
                        {row.map((cell, j) => (
                          <td
                            key={j}
                            data-location={`content.${index}.table.${i + 1}.${j}`}
                          >
                            {block(
                              cell,
                              `content.${index}.table.${i + 1}.${j}`,
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!!section.list?.length && (
              <ol>
                {section.list.map((item, i) => (
                  <li key={i} data-location={`content.${index}.list.${i}`}>
                    {block(item, `content.${index}.list.${i}`)}
                  </li>
                ))}
              </ol>
            )}
          </section>
        ))}
        {!saved && !preview && (
          <p className="ai-disclosure">
            {article.engine === "ai"
              ? "Nội dung có AI hỗ trợ. Chỉ được đăng thử nghiệm sau khi người dùng duyệt."
              : "Bài và báo cáo dữ liệu mẫu dùng để minh họa. Không phải nội dung hoặc fact-check do AI tạo."}
          </p>
        )}
      </article>
    </>
  );
}
