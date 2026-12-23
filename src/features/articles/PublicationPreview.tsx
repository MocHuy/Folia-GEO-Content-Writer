import { useState, type ReactNode } from "react";
import { ArrowLeft, ChevronDown, CodeXml, Copy, Check } from "lucide-react";
import type { Article } from "../../types";

export type SchemaResult = {
  valid: boolean;
  errors: string[];
  jsonld?: unknown;
  revisionId?: string;
  id?: string;
  method?: string;
  at?: string;
  contentHash?: string;
  brandHash?: string;
  attempts?: { attempt: number; errors: string[] }[];
};

export function PublicationPreview({
  article,
  author,
  onBackToArticle,
  previewHtml,
  extra,
  afterStory,
  children,
}: {
  article: Article;
  previewHtml?: string;
  extra?: ReactNode;
  afterStory?: ReactNode;
  author?: string;
  onBackToArticle?: () => void;
  children: ReactNode;
}) {
  return (
    <section className="publication-preview" aria-label="Xem trước bài viết">
      <div className="publication-preview-head">
        <div className="publication-kicker">
          {onBackToArticle ? (
            <button
              type="button"
              className="text-link publication-back-article"
              onClick={onBackToArticle}
            >
              <ArrowLeft size={14} aria-hidden="true" /> Quay lại bài viết
            </button>
          ) : (
            <span>Xem trước bài viết</span>
          )}
          <span>Bản {article.contentVersion ?? 0}</span>
        </div>
        <h1>{article.title}</h1>
        <div className="publication-byline">
          {author && <span>{author}</span>}
          {article.wordCount > 0 && (
            <span>{article.wordCount.toLocaleString("vi-VN")} từ</span>
          )}
        </div>
      </div>
      <div className="publication-story" id="publication-story" tabIndex={0}>
        {extra}
        {previewHtml ? (
          // Only the server renderer's escaped, script-free preview, not job or remote HTML.
          <div
            dangerouslySetInnerHTML={{ __html: previewHtml }}
            onClick={(event) => {
              if (!(event.target instanceof Element)) return;
              const href = event.target.closest("a")?.getAttribute("href");
              if (!href?.startsWith("#")) return;
              // Folia routes with location.hash. Scroll inside the preview, not the app router.
              event.preventDefault();
              const target = document.getElementById(href.slice(1));
              if (!target || !event.currentTarget.contains(target)) return;
              target.tabIndex = -1;
              target.focus({ preventScroll: true });
              target.scrollIntoView({ block: "nearest" });
            }}
          />
        ) : (
          <>
            {article.excerpt && <p>{article.excerpt}</p>}
            {article.content.map((section, index) => {
              const List = section.format === "steps" ? "ol" : "ul";
              const Heading = section.level === 3 ? "h3" : "h2";
              return (
                <div key={section.id ?? index}>
                  {section.heading && <Heading>{section.heading}</Heading>}
                  {section.paragraphs.map((paragraph, i) =>
                    !index && !i && paragraph === article.excerpt ? null : (
                      <p key={i}>{paragraph}</p>
                    ),
                  )}
                  {!!section.list?.length && (
                    <List>
                      {section.list.map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </List>
                  )}
                  {!!section.table?.length && (
                    <div className="publication-table">
                      <table>
                        <thead>
                          <tr>
                            {section.table[0].map((x, i) => (
                              <th key={i}>{x}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {section.table.slice(1).map((row, i) => (
                            <tr key={i}>
                              {row.map((x, j) => (
                                <td key={j}>{x}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              );
            })}
          </>
        )}
        {afterStory}
      </div>
      <div className="publication-preview-foot">{children}</div>
    </section>
  );
}

export function PublicationTechnical({
  article,
  schema,
  revisionId,
  approvalId,
  submissionId,
  embed,
  siteId,
  open,
  onToggle,
  children,
}: {
  article: Article;
  schema: SchemaResult | null;
  revisionId?: string;
  approvalId?: string;
  submissionId?: string;
  embed?: boolean;
  siteId?: string;
  open: boolean;
  onToggle: () => void;
  children?: ReactNode;
}) {
  const [copied, setCopied] = useState("");
  const current = schema?.valid && schema.revisionId === revisionId;
  const json =
    schema?.jsonld == null
      ? ""
      : typeof schema.jsonld === "string"
        ? schema.jsonld
        : JSON.stringify(schema.jsonld, null, 2);
  const fields = [
    ["Phiên bản đang xem", revisionId],
    ["Mã bài viết", article.id],
    ["Mã nội dung", article.contentHash],
    ["Báo cáo kiểm chứng", article.verification?.id],
    ["Báo cáo biên tập", article.editorReview?.id],
    ["Điểm biên tập", article.editorReview?.score],
    ["Mã gửi duyệt", submissionId],
    ["Mã phê duyệt", approvalId],
    ["Mã website WordPress", siteId],
    ["Mã JSON-LD", schema?.id],
    ["Phiên bản tạo JSON-LD", schema?.revisionId],
    ["Phương pháp", schema?.method],
    [
      "Thời điểm kiểm tra",
      schema?.at && new Date(schema.at).toLocaleString("vi-VN"),
    ],
    ["Mã hồ sơ thương hiệu", schema?.brandHash],
    ["Mã nội dung khi tạo JSON-LD", schema?.contentHash],
  ];
  return (
    <div
      className={`publication-drawer publication-tech${open ? " is-open" : ""}`}
    >
      <button
        type="button"
        className="publication-drawer-trigger"
        aria-expanded={open}
        aria-controls="publication-tech-panel"
        onClick={onToggle}
      >
        <CodeXml size={15} aria-hidden="true" />
        <span>Thông tin kỹ thuật</span>
        <ChevronDown
          size={15}
          className="publication-drawer-chevron"
          aria-hidden="true"
        />
      </button>
      <div
        id="publication-tech-panel"
        className="publication-drawer-collapse"
        aria-hidden={!open}
      >
        <div className="publication-drawer-clip">
          <div className="publication-drawer-scroll">
            <div className="publication-stack">
              <h3>Dữ liệu có cấu trúc (JSON-LD)</h3>
              <p className={current ? "publication-valid" : "publication-note"}>
                {current
                  ? "JSON-LD hợp lệ cho bản hiện tại."
                  : schema?.revisionId && schema.revisionId !== revisionId
                    ? "Kết quả thuộc phiên bản cũ. Cần kiểm tra lại bản hiện tại."
                    : !schema
                      ? "Chưa tải được kết quả kiểm tra."
                      : schema.id
                        ? "JSON-LD chưa hợp lệ."
                        : "Chưa tạo JSON-LD cho bản này."}
              </p>
              {embed != null && (
                <p className="publication-note">
                  {embed
                    ? "Folia được cấu hình để gửi kèm JSON-LD khi đăng bài."
                    : "Folia chỉ lưu kết quả kiểm tra, không gửi kèm JSON-LD."}
                </p>
              )}
              {!!schema?.errors.length && (
                <ul className="publication-issue-list">
                  {schema.errors.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              )}
              {json && (
                <>
                  <button
                    className="text-link publication-copy"
                    type="button"
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(json);
                        setCopied(json);
                      } catch {
                        setCopied("error");
                      }
                    }}
                  >
                    {copied === json ? <Check size={14} /> : <Copy size={14} />}
                    {copied === json
                      ? "Đã sao chép JSON-LD"
                      : "Sao chép JSON-LD"}
                  </button>
                  {copied === "error" && (
                    <p role="alert">Hãy chọn và sao chép nội dung bên dưới.</p>
                  )}
                  <pre tabIndex={0} aria-label="Mã JSON-LD">
                    <code>{json}</code>
                  </pre>
                </>
              )}
              {!!schema?.attempts?.length && (
                <details>
                  <summary>Các lần kiểm tra ({schema.attempts.length})</summary>
                  {schema.attempts.map((a, i) => (
                    <p key={i}>
                      Lần {i + 1}: {a.errors?.join(" ") || "Hợp lệ"}
                    </p>
                  ))}
                </details>
              )}
              {children}
              <h3>Phiên bản và báo cáo</h3>
              <dl className="publication-data">
                {fields.map(
                  ([name, value]) =>
                    value != null &&
                    value !== "" && (
                      <div key={name}>
                        <dt>{name}</dt>
                        <dd>{value}</dd>
                      </div>
                    ),
                )}
              </dl>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
