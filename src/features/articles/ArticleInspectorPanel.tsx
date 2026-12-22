import { useEffect, useRef, useState } from "react";
import { Archive, ArchiveRestore, ArrowUpRight, Clock, FileText, Globe2, Loader2, X } from "lucide-react";
import {
  StatusTag,
  WordPressTag,
  dateLabel,
  isRunning,
  timeLabel,
  verificationLabel,
} from "../../components";
import type { Article, Brand } from "../../types";
import { isClaimResolved } from "./state";
import { newsroomDisplayName, newsroomWebsite } from "../../app/newsroomIdentity";
import { useMobileDrawerFocus } from "../dashboard/useMobileDrawer";
import { useSlidingIndicator } from "../../components/useSlidingIndicator";
import ArticleWorkflow, { computeTotalElapsedMs, formatElapsed } from "./ArticleWorkflow";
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
  archiveView = false,
  archivedCount = 0,
  onToggleArchiveView,
  onUnarchiveArticle,
  unarchivingId,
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
  archiveView?: boolean;
  archivedCount?: number;
  onToggleArchiveView?: () => void;
  onUnarchiveArticle?: (article: Article) => Promise<void>;
  unarchivingId?: string | null;
}) {
  const mobileFocus = useMobileDrawerFocus(mobile && open, onClose);
  const drawerRef = useRef<HTMLElement | null>(null);
  const tabIndicator = useSlidingIndicator<HTMLDivElement>(
    "button.is-active",
    [tab, open, mobile],
  );

  useEffect(() => {
    const node = drawerRef.current;
    if (!node || mobile || !open) return;
    const target = node.parentElement ?? node;
    let raf = 0;
    const syncTop = () => {
      raf = 0;
      const top = Math.max(16, Math.round(node.getBoundingClientRect().top));
      target.style.setProperty("--articles-drawer-top", `${top}px`);
    };
    const schedule = () => {
      if (!raf) raf = window.requestAnimationFrame(syncTop);
    };
    syncTop();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule, { passive: true });
    return () => {
      if (raf) window.cancelAnimationFrame(raf);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, [mobile, open]);
  const title = newsroomDisplayName(newsroomName || brand?.name || "", brand?.name);
  const website = newsroomWebsite(brand?.website || newsroomName || "");
  const showBrandSubtitle =
    Boolean(brand?.name) && brand?.name !== title && !newsroomWebsite(brand?.name || "");
  const products = (brand?.products ?? []).filter((item) => item.name?.trim());
  const visibleProducts = products.slice(0, 4);
  const extraProductCount = Math.max(0, products.length - visibleProducts.length);
  const hasProfileDetails = Boolean(
    brand?.audience?.trim() || brand?.voice?.trim() || brand?.forbidden?.trim(),
  );
  const hasAnyProfileText = Boolean(
    brand?.tagline?.trim() || brand?.description?.trim() || hasProfileDetails || products.length > 0,
  );

  const showKeyword =
    selectedArticle?.keyword?.trim() &&
    selectedArticle.keyword.trim().toLocaleLowerCase("vi-VN").normalize() !==
      selectedArticle.title.trim().toLocaleLowerCase("vi-VN").normalize();
  const isFailed = selectedArticle?.status === "failed";
  const unresolvedCount = selectedArticle
    ? selectedArticle.summaryOnly && selectedArticle.claimSummary
      ? selectedArticle.claimSummary.unverifiable + selectedArticle.claimSummary.contradicted
      : selectedArticle.claims.filter((claim) => !isClaimResolved(claim)).length
    : 0;
  const hasIssues = unresolvedCount > 0;
  const hasDraft = Boolean(
    selectedArticle && (selectedArticle.sectionCount ?? selectedArticle.content.length),
  );
  const articleRunning = Boolean(selectedArticle && isRunning(selectedArticle.status));
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!articleRunning) return;
    setNowMs(Date.now());
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [articleRunning, selectedArticle?.id, selectedArticle?.activityId]);
  const totalElapsedMs = computeTotalElapsedMs(selectedArticle, articleRunning, nowMs);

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
          drawerRef.current = element;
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
              ref={tabIndicator.containerRef}
              className={`home-activity-scope articles-inspector-tabs${tabIndicator.visible ? " has-sliding-indicator" : ""}`}
              role="tablist"
              aria-label="Chuyển đổi giữa hồ sơ tòa soạn và thông tin bài viết"
            >
              {tabIndicator.visible && (
                <span
                  className="sliding-indicator"
                  data-animated={tabIndicator.animated ? "true" : "false"}
                  style={tabIndicator.style}
                  aria-hidden="true"
                />
              )}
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
                disabled={!selectedArticle}
                title={!selectedArticle ? "Chọn một bài viết trong danh sách để xem" : undefined}
                className={tab === "article" ? "is-active" : undefined}
                onClick={() => {
                  if (selectedArticle) onTabChange("article");
                }}
              >
                Bài viết
              </button>
            </div>
            <div className="articles-inspector-head-actions">
              {onToggleArchiveView && (
                <button
                  type="button"
                  className={`articles-inspector-archive-btn${archiveView ? " is-active" : ""}`}
                  aria-pressed={archiveView}
                  aria-label={archiveView ? "Đóng kho lưu trữ" : "Mở kho lưu trữ"}
                  title={archiveView ? "Quay lại danh sách bài viết" : "Kho lưu trữ bài viết"}
                  onClick={onToggleArchiveView}
                >
                  <Archive size={15} aria-hidden="true" />
                  {archivedCount > 0 && (
                    <span className="articles-inspector-archive-badge" aria-hidden="true">
                      {archivedCount}
                    </span>
                  )}
                </button>
              )}
              {mobile && (
                <button
                  type="button"
                  className="articles-inspector-close"
                  data-drawer-close
                  aria-label="Đóng bảng bên phải"
                  title="Đóng"
                  onClick={onClose}
                >
                  <X size={18} aria-hidden="true" />
                </button>
              )}
            </div>
          </div>

          <div className="articles-inspector-body">
            {tab === "newsroom" ? (
              <section
                className="articles-inspector-profile"
                role="tabpanel"
                aria-label="Hồ sơ tòa soạn"
              >
                <div className="newsroom-profile-hero">
                  <h2>{title || "Tòa soạn"}</h2>
                  {(showBrandSubtitle || website) && (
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
                    </div>
                  )}
                </div>

                <div className="newsroom-profile-stats" aria-label="Tổng quan tòa soạn">
                  <div>
                    <strong>{articleCount}</strong>
                    <span>Bài viết</span>
                  </div>
                  <div>
                    <strong>{sourceCount}</strong>
                    <span>Nguồn tri thức</span>
                  </div>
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
                    {brand?.forbidden?.trim() && (
                      <div>
                        <dt>Nguyên tắc cần tránh</dt>
                        <dd>{brand.forbidden}</dd>
                      </div>
                    )}
                  </dl>
                )}

                {visibleProducts.length > 0 && (
                  <div className="newsroom-profile-products">
                    <h3>Sản phẩm và dịch vụ</h3>
                    <ul>
                      {visibleProducts.map((product, index) => (
                        <li key={`${product.name}-${index}`}>
                          <span className="newsroom-profile-product-name">{product.name}</span>
                          {product.price?.trim() && (
                            <span className="newsroom-profile-product-price">{product.price}</span>
                          )}
                        </li>
                      ))}
                    </ul>
                    {extraProductCount > 0 && (
                      <p className="newsroom-profile-products-more">
                        Và {extraProductCount} mục khác trong hồ sơ thương hiệu.
                      </p>
                    )}
                  </div>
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
                        <div className="articles-inspector-status-tags">
                          {selectedArticle.archivedAt && (
                            <span className="articles-inspector-archived-pill">
                              <Archive size={11} aria-hidden="true" />
                              Đã lưu trữ
                            </span>
                          )}
                          <StatusTag status={selectedArticle.status} article={selectedArticle} />
                          <WordPressTag article={selectedArticle} />
                        </div>
                        {totalElapsedMs !== null && (
                          <span
                            className={`agent-workflow-timer articles-inspector-total-timer${articleRunning ? " is-running" : ""}`}
                            title="Tổng thời gian viết và kiểm chứng bài qua tất cả các lượt chạy (không đặt lại khi chạy tiếp)"
                            aria-label={`Tổng thời gian viết bài ${formatElapsed(totalElapsedMs)}`}
                          >
                            <Clock size={12} aria-hidden="true" />
                            <span>Tổng {formatElapsed(totalElapsedMs)}</span>
                          </span>
                        )}
                      </div>
                      <h2 className="articles-inspector-article-title">{selectedArticle.title}</h2>
                      <div className="articles-inspector-article-meta">
                        <div className="articles-inspector-meta-line">
                          <span>
                            {selectedArticle.engine !== "ai" ? "Dữ liệu mẫu, " : ""}
                            {hasDraft ? `${selectedArticle.wordCount} từ` : "Chưa có bản thảo"}
                          </span>
                        </div>
                        {showKeyword && (
                          <span>Từ khóa: {selectedArticle.keyword}</span>
                        )}
                        {selectedArticle.archivedAt && (
                          <time
                            dateTime={selectedArticle.archivedAt}
                            title={new Date(selectedArticle.archivedAt).toLocaleString("vi-VN")}
                          >
                            Lưu trữ: {dateLabel(selectedArticle.archivedAt)},{" "}
                            {timeLabel(selectedArticle.archivedAt)}
                          </time>
                        )}
                        {selectedArticle.scheduledPublish && (
                          <span>
                            Lịch đăng: {dateLabel(`${selectedArticle.scheduledPublish.plannedFor}T00:00:00Z`)},{" "}
                            {selectedArticle.scheduledPublish.plannedTime || "00:00"}
                          </span>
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
                      <div className="articles-inspector-article-actions">
                        <button
                          type="button"
                          className="button button-primary articles-inspector-open-btn"
                          onClick={() => openArticle(selectedArticle.id)}
                        >
                          <span>{selectedArticle.archivedAt ? "Xem bài viết" : "Mở bài viết"}</span>
                          <ArrowUpRight size={15} aria-hidden="true" />
                        </button>
                        {selectedArticle.archivedAt && onUnarchiveArticle && (
                          <button
                            type="button"
                            className="button button-secondary articles-inspector-restore-btn"
                            disabled={unarchivingId === selectedArticle.id}
                            onClick={() => void onUnarchiveArticle(selectedArticle)}
                          >
                            {unarchivingId === selectedArticle.id ? (
                              <Loader2 size={14} className="spin" aria-hidden="true" />
                            ) : (
                              <ArchiveRestore size={14} aria-hidden="true" />
                            )}
                            <span>{unarchivingId === selectedArticle.id ? "Đang khôi phục…" : "Bỏ lưu trữ"}</span>
                          </button>
                        )}
                      </div>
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
