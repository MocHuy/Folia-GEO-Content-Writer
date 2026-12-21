import { ArrowUpRight, FileText, Globe2, PanelRightClose, X } from "lucide-react";
import {
  StatusTag,
  WordPressTag,
  dateLabel,
  timeLabel,
  verificationLabel,
} from "../../components";
import type { Article, Brand } from "../../types";
import { newsroomDisplayName, newsroomWebsite } from "../../app/newsroomIdentity";
import { useMobileDrawerFocus } from "../dashboard/useMobileDrawer";
import ArticleWorkflow from "./ArticleWorkflow";
import "./articles-inspector.css";

export type ArticlesInspectorTab = "newsroom" | "article";

export default function ArticleInspectorPanel({
  open,
  mobile,
  tab,
  onTabChange,
  onClose,
  newsroomName,
  brand,
  articleCount,
  sourceCount,
  selectedArticle,
  openArticle,
}: {
  open: boolean;
  mobile: boolean;
  tab: ArticlesInspectorTab;
  onTabChange: (tab: ArticlesInspectorTab) => void;
  onClose: () => void;
  newsroomName?: string;
  brand?: Brand;
  articleCount: number;
  sourceCount: number;
  selectedArticle?: Article;
  openArticle: (id: string) => void;
}) {
  const mobileFocus = useMobileDrawerFocus(mobile && open, onClose);
  const title = newsroomDisplayName(newsroomName || brand?.name || "", brand?.name);
  const website = newsroomWebsite(brand?.website || newsroomName || "");
  const showBrandSubtitle =
    Boolean(brand?.name) && brand?.name !== title && !newsroomWebsite(brand?.name || "");
  const hasProfileDetails = Boolean(brand?.audience?.trim() || brand?.voice?.trim());
  const hasAnyProfileText = Boolean(
    brand?.tagline?.trim() || brand?.description?.trim() || hasProfileDetails,
  );

  const showKeyword =
    selectedArticle?.keyword?.trim() &&
    selectedArticle.keyword.trim().toLocaleLowerCase("vi-VN").normalize() !==
      selectedArticle.title.trim().toLocaleLowerCase("vi-VN").normalize();
  const isFailed = selectedArticle?.status === "failed";
  const unresolvedCount = selectedArticle
    ? selectedArticle.summaryOnly && selectedArticle.claimSummary
      ? selectedArticle.claimSummary.unverifiable + selectedArticle.claimSummary.contradicted
      : selectedArticle.claims.filter(
          (claim) => !claim.checked || claim.verdict !== "supported",
        ).length
    : 0;
  const hasIssues = unresolvedCount > 0;
  const hasDraft = Boolean(
    selectedArticle && (selectedArticle.sectionCount ?? selectedArticle.content.length),
  );

  return (
    <>
      <div
        className={`articles-inspector-backdrop${open ? " is-open" : ""}`}
        aria-hidden="true"
        onMouseDown={(event) => event.preventDefault()}
        onClick={onClose}
      />
      <aside
        ref={(element) => {
          mobileFocus.panel.current = element;
        }}
        id="articles-inspector-drawer"
        className={`articles-inspector-drawer${open ? " is-open" : ""}`}
        role={mobile ? "dialog" : "complementary"}
        aria-modal={mobile && open ? true : undefined}
        aria-label={tab === "article" ? "Thông tin bài viết" : "Hồ sơ tòa soạn"}
        onKeyDown={mobileFocus.onKeyDown}
        inert={!open}
      >
        <div className="articles-inspector-inner">
          <div className="articles-inspector-head">
            <div
              className="home-activity-scope articles-inspector-tabs"
              role="tablist"
              aria-label="Chuyển đổi giữa hồ sơ tòa soạn và thông tin bài viết"
            >
              <button
                type="button"
                role="tab"
                aria-selected={tab === "newsroom"}
                className={tab === "newsroom" ? "is-active" : undefined}
                onClick={() => onTabChange("newsroom")}
              >
                Tòa soạn
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "article"}
                className={tab === "article" ? "is-active" : undefined}
                onClick={() => onTabChange("article")}
              >
                Bài viết
              </button>
            </div>
            <button
              type="button"
              className="articles-inspector-close"
              data-drawer-close
              aria-label={mobile ? "Đóng bảng bên phải" : "Thu gọn bảng bên phải"}
              title={mobile ? "Đóng" : "Thu gọn"}
              onClick={onClose}
            >
              {mobile ? (
                <X size={18} aria-hidden="true" />
              ) : (
                <PanelRightClose size={15} aria-hidden="true" />
              )}
            </button>
          </div>

          <div className="articles-inspector-body">
            {tab === "newsroom" ? (
              <section
                className="articles-inspector-profile"
                role="tabpanel"
                aria-label="Hồ sơ tòa soạn"
              >
                <h2>{title || "Tòa soạn"}</h2>
                <div className="workspace-home-brand">
                  {showBrandSubtitle && <span>{brand?.name}</span>}
                  {website && (
                    <a
                      href={website.href}
                      target="_blank"
                      rel="noreferrer"
                      tabIndex={open ? 0 : -1}
                    >
                      <Globe2 size={13} aria-hidden="true" /> {website.hostname}{" "}
                      <ArrowUpRight size={12} aria-hidden="true" />
                    </a>
                  )}
                  <span className="workspace-home-counts">
                    {articleCount} bài viết, {sourceCount} nguồn
                  </span>
                </div>

                {brand?.tagline?.trim() && (
                  <p className="workspace-home-tagline">{brand.tagline}</p>
                )}
                {brand?.description?.trim() && (
                  <p className="workspace-home-description">{brand.description}</p>
                )}

                {hasProfileDetails && (
                  <dl className="newsroom-profile-meta">
                    {brand?.audience?.trim() && (
                      <div>
                        <dt>Khách hàng mục tiêu</dt>
                        <dd>{brand.audience}</dd>
                      </div>
                    )}
                    {brand?.voice?.trim() && (
                      <div>
                        <dt>Giọng văn</dt>
                        <dd>{brand.voice}</dd>
                      </div>
                    )}
                  </dl>
                )}

                {!hasAnyProfileText && (
                  <p className="workspace-home-description">
                    Chưa cập nhật mô tả chi tiết cho tòa soạn.
                  </p>
                )}
              </section>
            ) : (
              <section
                className="articles-inspector-article"
                role="tabpanel"
                aria-label="Thông tin bài viết"
              >
                {selectedArticle ? (
                  <>
                    <div className="articles-inspector-article-summary">
                      <div className="articles-inspector-status-row">
                        <StatusTag status={selectedArticle.status} article={selectedArticle} />
                        <WordPressTag article={selectedArticle} />
                      </div>
                      <h2 className="articles-inspector-article-title">{selectedArticle.title}</h2>
                      <div className="articles-inspector-article-meta">
                        <div className="articles-inspector-meta-line">
                          <span>
                            {selectedArticle.engine === "ai" ? "Nội dung AI" : "Dữ liệu mẫu"},{" "}
                            {hasDraft ? `${selectedArticle.wordCount} từ` : "chưa có bản thảo"}
                          </span>
                        </div>
                        {showKeyword && (
                          <span>Từ khóa: {selectedArticle.keyword}</span>
                        )}
                        <time
                          dateTime={selectedArticle.updatedAt}
                          title={new Date(selectedArticle.updatedAt).toLocaleString("vi-VN")}
                        >
                          Cập nhật: {dateLabel(selectedArticle.updatedAt)},{" "}
                          {timeLabel(selectedArticle.updatedAt)}
                        </time>
                        <span
                          className={`articles-inspector-verification ${
                            isFailed ? "text-error" : hasIssues ? "text-attention" : ""
                          }`}
                        >
                          Kiểm chứng: {verificationLabel(selectedArticle)}
                        </span>
                      </div>
                      {selectedArticle.excerpt?.trim() && (
                        <p className="articles-inspector-excerpt">{selectedArticle.excerpt}</p>
                      )}
                      <button
                        type="button"
                        className="button button-primary articles-inspector-open-btn"
                        onClick={() => openArticle(selectedArticle.id)}
                      >
                        <span>Mở bài viết</span>
                        <ArrowUpRight size={15} aria-hidden="true" />
                      </button>
                    </div>

                    <div className="articles-inspector-workflow">
                      <ArticleWorkflow article={selectedArticle} />
                    </div>
                  </>
                ) : (
                  <div className="articles-inspector-empty">
                    <span className="articles-inspector-empty-icon" aria-hidden="true">
                      <FileText size={18} />
                    </span>
                    <strong>Chưa chọn bài viết</strong>
                    <p>
                      Chọn một bài viết trong danh sách để xem nhanh trạng thái và tiến độ tạo bài.
                    </p>
                  </div>
                )}
              </section>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
