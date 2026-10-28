import type { Article, Claim, Source } from "../../types";

export default function ArticleDocument({
  article,
  sources,
  activeClaim,
  highlight,
  onSource,
}: {
  article: Article;
  sources: Source[];
  activeClaim?: Claim;
  highlight: boolean;
  onSource: (source: Source) => void;
}) {
  function text(value: string) {
    return value.split(/(\[\d+\])/g).map((part, index) => {
      if (/^\[\d+\]$/.test(part)) {
        const source = sources.find(
          (item) =>
            item.id === article.sourceIds[Number(part.slice(1, -1)) - 1],
        );
        return source ? (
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
  return (
    <>
      <div className="document-topline">
        <span>Bản thảo · Phiên bản {article.contentVersion ?? 0}</span>
      </div>
      <article className="prose">
        <p className="document-lede">{text(article.excerpt)}</p>
        {article.content.map((section, index) => (
          <section key={index}>
            <h2>{text(section.heading)}</h2>
            {section.paragraphs.map((paragraph, p) =>
              index === 0 && p === 0 && paragraph === article.excerpt ? null : (
                <p key={p}>{text(paragraph)}</p>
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
                        <th key={i}>{text(cell)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {section.table.slice(1).map((row, i) => (
                      <tr key={i}>
                        {row.map((cell, j) => (
                          <td key={j}>{text(cell)}</td>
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
                  <li key={i}>{text(item)}</li>
                ))}
              </ol>
            )}
          </section>
        ))}
        <p className="ai-disclosure">
          {article.engine === "ai"
            ? "Nội dung có AI hỗ trợ. Chỉ được đăng thử nghiệm sau khi người dùng duyệt."
            : "Bài và báo cáo dữ liệu mẫu dùng để minh họa. Không phải nội dung hoặc fact-check do AI tạo."}
        </p>
      </article>
    </>
  );
}
