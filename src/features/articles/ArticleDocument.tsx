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
  readyToReview = false,
  waitingForReview = false,
  pendingSections,
  reviewItems = [],
  claims = [],
  onClaim,
  newsroomId,
  calendarRelatedArticles = [],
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
  readyToReview?: boolean;
  waitingForReview?: boolean;
  pendingSections?: Set<string>;
  reviewItems?: EditorItem[];
  claims?: Claim[];
  onClaim?: (id: string) => void;
  newsroomId?: string;
  calendarRelatedArticles?: Article["calendarRelatedArticles"];
}) {
  function text(value: string, location: string) {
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
      const matches = highlight ? claims.filter(c => c.text &&
        c.location?.path.replace(/\.sentence\.\d+$/, '') === location && part.includes(c.text)) : [];
      if (matches.length) {
        const pieces = [];
        let offset = 0;
        const spans = matches.map(c => ({ c, start: part.indexOf(c.text) })).sort((a, b) => a.start - b.start);
        for (const { c, start } of spans) {
          if (start < offset) continue;
          pieces.push(part.slice(offset, start));
          const checking = running && activity?.claimIds?.includes(c.id);
          const state = checking ? 'checking' : c.checked ? (c.supervisorAccepted ? 'supported' : c.verdict) : 'pending';
          const label = checking ? 'Đang đối chiếu lại với nguồn' : !c.checked ? 'Chờ kiểm chứng' :
            (c.verdict === 'supported' ? 'Có bằng chứng hỗ trợ' : c.supervisorAccepted ? 'Chấp nhận (hiển nhiên)' : c.verdict === 'contradicted' ? 'Mâu thuẫn với bằng chứng' : 'Chưa đủ bằng chứng') +
            (c.reused ? '. Giữ kết quả còn hiệu lực, không gọi kiểm lại' : '. Đã đối chiếu trong lượt này');
          pieces.push(<mark key={c.id} className={`claim-verdict claim-verdict-${state}`} title={label}
            data-active-claim={activeClaim?.id === c.id ? 'true' : undefined}>
            {c.text}<button type="button" className="claim-detail-button" aria-label={`${label}. Xem kiểm chứng: ${c.text}`} onClick={() => onClaim?.(c.id)}>{checking ? '◌' : c.reused ? '↺' : 'ⓘ'}</button>
          </mark>);
          offset = start + c.text.length;
        }
        pieces.push(part.slice(offset));
        return <span key={index}>{pieces}</span>;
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
          {text(value, location)}
        </AgentDocumentMark>
        <AgentReviewNotes notes={notes} />
      </>
    );
  }

  const documentLabel = preview
    ? "Bản thảo đang soạn"
    : saved ? "Bản đã lưu"
      : status === "published" ? (approvalCurrent ? "Bản đã duyệt" : "Bản cần kiểm tra lại")
        : status === "review"
          ? (waitingForReview ? "Bản chờ duyệt"
            : readyToReview ? "Bản sẵn sàng duyệt"
              : "Bản thảo cần xử lý")
          : "Bản thảo";
  return (
    <>
      <div className="document-topline">
        <span>{documentLabel}</span>
      </div>
      {highlight && claims.length > 0 && <p className="claim-color-legend" aria-label="Chú giải kiểm chứng">
        <span data-state="supported">Xanh: có bằng chứng</span><span data-state="contradicted">Đỏ: mâu thuẫn</span>
        <span data-state="unverifiable">Vàng: chưa đủ căn cứ</span><span>Viền chấm: đang kiểm; ↺: giữ kết quả còn hiệu lực</span>
      </p>}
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
                …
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
        {!preview && newsroomId && calendarRelatedArticles.length > 0 && (
          <section aria-label="Bài liên quan trong lịch">
            <h2>Đọc thêm trong cùng lịch nội dung</h2>
            <ul>
              {calendarRelatedArticles.map(({ articleId, title }) => (
                <li key={articleId}>
                  <a href={`#newsrooms/${encodeURIComponent(newsroomId)}/articles/${encodeURIComponent(articleId)}`}>
                    {title}
                  </a>
                </li>
              ))}
            </ul>
          </section>
        )}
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
