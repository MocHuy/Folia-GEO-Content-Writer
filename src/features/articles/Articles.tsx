import {
  ArrowDownWideNarrow,
  Building2,
  PanelRightClose,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import {
  ArticleTable,
  Empty,
  Modal,
  isRunning,
} from "../../components";
import { needsAttention, readyToReview, readyToSubmit, waitingForReview, waitingForRefreshReview } from "./state";
import type { Article, Brand } from "../../types";
import type { Role } from "../../auth";
import { useEffect, useRef, useState } from "react";
import { api } from "../../api";
import DateTimeFilter from './DateTimeFilter';
import { useMobileViewport } from "../dashboard/useMobileDrawer";
import ArticleInspectorPanel, { type ArticlesInspectorTab } from "./ArticleInspectorPanel";

export interface ArticleListState {
  query: string;
  filter: string;
  sort: string;
  mode: string;
  updatedAfter?: string;
  updatedBefore?: string;
}

export default function Articles({
  articles: workspaceArticles,
  onCreate,
  openArticle,
  state,
  onStateChange,
  onSample,
  role,
  newsroomName,
  brand,
  sourceCount = 0,
  initialPanelOpen = false,
  selectedArticleId,
  onSelectArticle,
  deleteFromNewsroom,
  connected = true,
}: {
  articles: Article[];
  onCreate: () => void;
  openArticle: (id: string) => void;
  state: ArticleListState;
  onStateChange: (value: Partial<ArticleListState>) => void;
  onSample: () => void;
  role: Role;
  newsroomName?: string;
  brand?: Brand;
  sourceCount?: number;
  initialPanelOpen?: boolean;
  selectedArticleId?: string;
  onSelectArticle?: (articleId: string | undefined) => void;
  deleteFromNewsroom?: { id: string; refresh: () => Promise<void>; notify: (message: string) => void };
  connected?: boolean;
}) {
  const { query, filter, sort, mode, updatedAfter = '', updatedBefore = '' } = state;
  const filtersRef = useRef<HTMLDetailsElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [deleteTarget, setDeleteTarget] = useState<Article | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [deletedIds, setDeletedIds] = useState<Set<string>>(() => new Set());
  const articles = workspaceArticles.filter(article => !deletedIds.has(article.id));
  const currentTarget = deleteTarget && articles.find(article => article.id === deleteTarget.id);

  const hasInspector = Boolean(brand || newsroomName);
  const mobile = useMobileViewport();
  const userToggledPanelRef = useRef(false);
  const [panelOpen, setPanelOpen] = useState(
    () =>
      hasInspector &&
      !window.matchMedia("(max-width: 960px)").matches &&
      Boolean(initialPanelOpen),
  );
  const [inspectorTab, setInspectorTab] = useState<ArticlesInspectorTab>("newsroom");
  const [internalSelectedId, setInternalSelectedId] = useState<string | undefined>(selectedArticleId);
  const activeSelectedId = onSelectArticle ? selectedArticleId : internalSelectedId;
  const setSelectedId = (id: string | undefined) => {
    if (onSelectArticle) onSelectArticle(id);
    else setInternalSelectedId(id);
  };
  const selectedArticle = activeSelectedId
    ? articles.find((article) => article.id === activeSelectedId)
    : undefined;

  useEffect(() => {
    if (!hasInspector) return;
    if (mobile) {
      if (!userToggledPanelRef.current) setPanelOpen(false);
      return;
    }
    if (userToggledPanelRef.current || panelOpen) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPanelOpen(true);
      return;
    }
    let frame2 = 0;
    const frame1 = window.requestAnimationFrame(() => {
      frame2 = window.requestAnimationFrame(() => {
        setPanelOpen(true);
      });
    });
    return () => {
      window.cancelAnimationFrame(frame1);
      if (frame2) window.cancelAnimationFrame(frame2);
    };
  }, [hasInspector, mobile]);

  useEffect(() => {
    if (activeSelectedId && !selectedArticle) {
      setSelectedId(undefined);
      setInspectorTab("newsroom");
    }
  }, [activeSelectedId, selectedArticle]);

  const handleSelectArticle = (article: Article) => {
    userToggledPanelRef.current = true;
    setSelectedId(article.id);
    setInspectorTab("article");
    setPanelOpen(true);
  };

  const handleTogglePanel = () => {
    userToggledPanelRef.current = true;
    setPanelOpen((current) => !current);
  };

  const handleClosePanel = () => {
    userToggledPanelRef.current = true;
    setPanelOpen(false);
  };

  async function confirmDelete() {
    if (!deleteFromNewsroom || !currentTarget || !connected || deleting || isRunning(currentTarget.status)) return;
    const { id, refresh, notify } = deleteFromNewsroom;
    setDeleting(true);
    setDeleteError("");
    try {
      await api(`/articles/${encodeURIComponent(currentTarget.id)}`, {
        method: "DELETE", headers: { "X-Folio-Newsroom": id },
      });
    } catch (error) {
      setDeleteError((error as Error).message);
      setDeleting(false);
      return;
    }
    setDeletedIds(previous => new Set(previous).add(currentTarget.id));
    if (activeSelectedId === currentTarget.id) {
      setSelectedId(undefined);
      setInspectorTab("newsroom");
    }
    setDeleteTarget(null);
    setDeleting(false);
    notify("Đã xóa bài viết khỏi tòa soạn.");
    void refresh().catch(() => { /* Workspace polling retries the refresh. */ });
  }

  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      if (
        filtersRef.current?.open &&
        !filtersRef.current.contains(event.target as Node)
      )
        filtersRef.current.open = false;
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && filtersRef.current?.open) {
        filtersRef.current.open = false;
        filtersRef.current.querySelector("summary")?.focus();
      }
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);
  const normalize = (v: string) =>
    v
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[đĐ]/g, "d")
      .toLowerCase();
  const submitted = (article: Article) => waitingForReview(article) && !waitingForRefreshReview(article);
  const submissionFilter = { id: 'submitted', label: 'Bài đã gửi duyệt', count: articles.filter(submitted).length };
  const filters = role === "reviewer" ? [
    { id: "review", label: "Chờ duyệt làm mới", count: articles.filter(waitingForRefreshReview).length },
    submissionFilter,
    { id: "attention", label: "Cần xử lý", count: articles.filter(needsAttention).length },
    { id: "ready", label: "Sẵn sàng duyệt", count: articles.filter(readyToSubmit).length },
    { id: "rejected", label: "Đã trả sửa", count: articles.filter((a) => a.status === "rejected").length },
    { id: "published", label: "Đã duyệt", count: articles.filter((a) => a.status === "published").length },
    { id: "all", label: "Tất cả", count: articles.length },
  ] : [
    { id: "all", label: "Tất cả", count: articles.length },
    ...(["owner", "writer"].includes(role) ? [{ id: "review", label: "Chờ duyệt làm mới", count: articles.filter(waitingForRefreshReview).length }, ...(submissionFilter.count ? [submissionFilter] : [])] : []),
    {
      id: "attention",
      label: "Cần xử lý",
      count: articles.filter(needsAttention).length,
    },
    {
      id: "ready",
      label: "Sẵn sàng duyệt",
      count: articles.filter(readyToSubmit).length,
    },
    {
      id: "running",
      label: "Đang xử lý",
      count: articles.filter((a) => isRunning(a.status)).length,
    },
  ];
  const filtered = articles
    .filter(
      (a) =>
        (filter === "all" ||
          (filter === "attention"
            ? needsAttention(a)
            : filter === "ready"
              ? readyToSubmit(a)
              : filter === "review"
                ? waitingForRefreshReview(a)
              : filter === 'submitted'
                ? submitted(a)
              : filter === "running"
                ? isRunning(a.status)
                : a.status === filter)) &&
        (mode === "all" ||
          (mode === "ai" ? a.engine === "ai" : a.engine !== "ai")) &&
        normalize(`${a.title} ${a.keyword}`).includes(normalize(query)) &&
        (!updatedAfter || new Date(a.updatedAt).getTime() >= new Date(updatedAfter).getTime()) &&
        (!updatedBefore || new Date(a.updatedAt).getTime() <= new Date(updatedBefore).getTime()),
    )
    .sort((a, b) =>
      sort === "oldest"
        ? a.updatedAt.localeCompare(b.updatedAt)
        : b.updatedAt.localeCompare(a.updatedAt),
    );
  const reset = () => onStateChange({ query: "", filter: "all", mode: "all", updatedAfter: '', updatedBefore: '' });
  const nextArticle = role === "reviewer"
    ? filtered.find(waitingForReview)
    : filtered.find(needsAttention) ?? filtered.find(readyToReview);
  const showNextArticle = role !== "admin" && nextArticle &&
    (!(filter === "attention" || filter === "review") || nextArticle !== filtered[0]);
  const advancedCount = Number(filter !== "all") + Number(mode !== "all") +
    Number(Boolean(updatedAfter)) + Number(Boolean(updatedBefore));
  const advancedLabel = advancedCount ? `Bộ lọc (${advancedCount})` : "Bộ lọc";

  const getNextArticleReason = (art?: Article) => {
    if (!art) return "Tham khảo quy trình đọc và đối chiếu báo cáo";
    if (waitingForReview(art)) return art.status === 'published' ? 'Đề xuất làm mới đang chờ reviewer quyết định' : 'Bài đã gửi, đang chờ reviewer quyết định';
    if (art.status === "failed") return `Lỗi xử lý: ${art.lastError || "Gián đoạn ở bước chạy"}`;
    if (art.status === "rejected") return "Được yêu cầu sửa đổi nội dung";
    if (art.status === "published" && !art.approvalCurrent) return "Cần kiểm tra lại do hồ sơ/nguồn thay đổi";
    const unresolved = art.claims.filter(c => !c.checked || c.verdict !== "supported").length;
    if (unresolved > 0) return `${unresolved} câu cần đối chiếu bằng chứng`;
    if (readyToReview(art)) return "Bản thảo đã kiểm tra đủ điều kiện, sẵn sàng duyệt";
    return "Cần xem lại báo cáo kiểm chứng";
  };

  const canCreate = role === "writer" || role === "owner";
  const showPanelToggle = hasInspector && (mobile || !panelOpen);
  const articleActions = (canCreate || showPanelToggle) && (
    <div className="article-list-actions">
      {showPanelToggle && (
        <button
          type="button"
          className={`articles-panel-toggle${panelOpen ? " is-open" : ""}`}
          aria-expanded={panelOpen}
          aria-controls="articles-inspector-drawer"
          onClick={handleTogglePanel}
        >
          {panelOpen ? (
            <PanelRightClose size={14} aria-hidden="true" />
          ) : (
            <Building2 size={14} aria-hidden="true" />
          )}
          <span>{panelOpen ? "Thu gọn" : "Hồ sơ tòa soạn"}</span>
        </button>
      )}
      {canCreate && (
        <button type="button" className="button button-primary" onClick={onCreate}>
          <Plus size={16} /> Tạo bài viết
        </button>
      )}
    </div>
  );

  const articleList = (
    <>
      {showNextArticle && (
        <section className="next-article" aria-label="Bài viết tiếp theo">
          <div>
            <span>{waitingForRefreshReview(nextArticle) ? "Chờ duyệt làm mới" : waitingForReview(nextArticle) ? "Bài đã gửi duyệt" : readyToSubmit(nextArticle) ? "Bài sẵn sàng duyệt" : "Bài cần xử lý"}</span>
            <strong>{nextArticle.title}</strong>
            <small>{getNextArticleReason(nextArticle)}</small>
          </div>
          <button className="button button-secondary" onClick={() => openArticle(nextArticle.id)}>
            {role === "reviewer" ? "Mở để duyệt" : "Mở bài"}
          </button>
        </section>
      )}

      <div className="article-library">
        {/* Row 1: Primary Toolbar (Filter Tabs on Left + Create Button on Right) */}
        <div className="list-toolbar">
          <div
            className="filter-tabs"
            role="group"
            aria-label="Lọc nhanh trạng thái"
          >
            {filters.map((item) => (
              <button
                key={item.id}
                onClick={() => onStateChange({ filter: item.id })}
                className={filter === item.id ? "active" : ""}
                aria-pressed={filter === item.id}
              >
                {item.label}
                <span className={`filter-count${item.count ? "" : " is-zero"}`}>{item.count}</span>
              </button>
            ))}
          </div>
          {articleActions}
        </div>

        {/* Row 2: Secondary Toolbar (Search + Advanced Filters + Result Count) */}
        <div className="list-subtoolbar">
          <div className="list-search-wrapper">
            <div className="list-search">
              <Search size={15} />
              <input
                aria-label="Tìm bài viết"
                placeholder="Tìm tên bài hoặc từ khóa…"
                value={query}
                onChange={(e) => onStateChange({ query: e.target.value })}
              />
              {query && (
                <button
                  type="button"
                  className="search-clear-btn"
                  onClick={() => onStateChange({ query: "" })}
                  aria-label="Xóa tìm kiếm"
                >
                  <X size={13} />
                </button>
              )}
            </div>
            <details ref={filtersRef} className="article-filter-disclosure">
              <summary data-plain aria-label={advancedLabel}>
                <SlidersHorizontal size={14} aria-hidden="true" /> <span>{advancedLabel}</span>
              </summary>
              <div className="list-advanced-filters">
                <label>
                  Trạng thái
                  <select
                    aria-label="Lọc tất cả trạng thái"
                    value={filter}
                    onChange={(e) => onStateChange({ filter: e.target.value })}
                  >
                    <option value="all">Tất cả</option>
                    <option value="attention">Cần xử lý</option>
                    <option value="ready">Sẵn sàng duyệt</option>
                    <option value="running">Đang xử lý</option>
                    <option value="draft">Chưa chạy</option>
                    <option value="review">Chờ duyệt làm mới</option>
                    <option value="submitted">Bài đã gửi duyệt</option>
                    <option value="published">Đã duyệt</option>
                    <option value="rejected">Được yêu cầu sửa</option>
                    <option value="failed">Lỗi xử lý</option>
                  </select>
                </label>
                <label>
                  Chế độ
                  <select
                    aria-label="Lọc chế độ"
                    value={mode}
                    onChange={(e) => onStateChange({ mode: e.target.value })}
                  >
                    <option value="all">Tất cả chế độ</option>
                    <option value="demo">Dữ liệu mẫu</option>
                    <option value="ai">Nội dung AI</option>
                  </select>
                </label>
                <div className="article-date-filters" aria-label="Lọc theo thời điểm cập nhật">
                  <DateTimeFilter label="Từ" value={updatedAfter} onChange={value => onStateChange({ updatedAfter: value })} />
                  <DateTimeFilter label="Đến" value={updatedBefore} onChange={value => onStateChange({ updatedBefore: value })} />
                </div>
              </div>
            </details>
          </div>

          <label className="article-sort"><ArrowDownWideNarrow size={14} /><span className="sr-only">Sắp xếp bài viết</span>
            <select aria-label="Sắp xếp bài viết" value={sort} onChange={e => onStateChange({ sort: e.target.value })}>
              <option value="newest">Cập nhật gần nhất</option><option value="oldest">Lâu chưa cập nhật</option>
            </select>
          </label>
          <span className="article-result-count">
            Hiển thị <strong>{filtered.length}</strong> bài viết
          </span>
        </div>
        {(mode !== "all" || updatedAfter || updatedBefore) && (
          <div className="article-filter-chips" aria-label="Bộ lọc đang dùng">
            {mode !== "all" && (
              <button type="button" onClick={() => onStateChange({ mode: "all" })} aria-label="Xóa lọc chế độ">
                {mode === "ai" ? "Nội dung AI" : "Dữ liệu mẫu"} <X size={12} aria-hidden="true" />
              </button>
            )}
            {updatedAfter && (
              <button type="button" onClick={() => onStateChange({ updatedAfter: "" })} aria-label="Xóa ngày bắt đầu">
                Từ {new Date(updatedAfter).toLocaleString("vi-VN")} <X size={12} aria-hidden="true" />
              </button>
            )}
            {updatedBefore && (
              <button type="button" onClick={() => onStateChange({ updatedBefore: "" })} aria-label="Xóa ngày kết thúc">
                Đến {new Date(updatedBefore).toLocaleString("vi-VN")} <X size={12} aria-hidden="true" />
              </button>
            )}
            <button className="text-link" type="button" onClick={reset}>Xóa tất cả</button>
          </div>
        )}
        {updatedAfter && updatedBefore && updatedAfter > updatedBefore && (
          <p role="alert" className="error-inline">Thời điểm kết thúc cần sau thời điểm bắt đầu.</p>
        )}
        <section className="table-panel article-list-panel">
          {filtered.length ? (
            <ArticleTable
              articles={filtered}
              openArticle={openArticle}
              selectedId={hasInspector ? activeSelectedId : undefined}
              onSelect={hasInspector ? handleSelectArticle : undefined}
              deleteDisabled={!connected || deleting}
              onDelete={deleteFromNewsroom ? (article) => {
                setDeleteError("");
                setDeleteTarget(article);
              } : undefined}
            />
          ) : articles.length ? (
            <Empty
              title="Không tìm thấy bài phù hợp"
              action={
                <button className="button button-secondary" onClick={reset}>
                  <X size={14} />
                  Xóa tìm kiếm và bộ lọc
                </button>
              }
            >
              Thử từ khóa khác hoặc bỏ bớt điều kiện lọc.
            </Empty>
          ) : (
            <Empty
              title="Chưa có bài viết"
              action={
                <>
                  {(role === "writer" || role === "owner") && (
                    <button className="button button-primary" onClick={onCreate}>
                      <Plus size={16} />
                      Tạo bài đầu tiên
                    </button>
                  )}
                  <button className="button button-secondary" onClick={onSample}>
                    Xem ví dụ
                  </button>
                </>
              }
            >
              {(role === "writer" || role === "owner") ? "Bắt đầu với một chủ đề, hoặc xem ví dụ trước khi tạo bài." : "Bài viết sẽ xuất hiện khi người viết tạo bản thảo."}
            </Empty>
          )}
        </section>
      </div>
    </>
  );

  const mainContent = hasInspector ? (
    <div className={`articles-stage${panelOpen ? " is-panel-open" : ""}`}>
      <div className="articles-stage-main">{articleList}</div>
      <ArticleInspectorPanel
        open={panelOpen}
        mobile={mobile}
        tab={inspectorTab}
        onTabChange={setInspectorTab}
        onClose={handleClosePanel}
        newsroomName={newsroomName}
        brand={brand}
        articleCount={articles.length}
        sourceCount={sourceCount}
        selectedArticle={selectedArticle}
        openArticle={openArticle}
      />
    </div>
  ) : (
    articleList
  );

  return (
    <>
      <h1 ref={headingRef} tabIndex={-1} className="sr-only">
        {newsroomName ? `Bài viết: ${newsroomName}` : "Danh sách bài viết"}
      </h1>
      {newsroomName ? <div className="newsroom-articles-list">{mainContent}</div> : mainContent}
      {deleteFromNewsroom && (
        <Modal
          open={!!deleteTarget}
          onOpenChange={(open) => { if (!open && !deleting) setDeleteTarget(null); }}
          fallbackFocus={headingRef}
          title="Xóa bài viết?"
          description={`Bài “${currentTarget?.title ?? deleteTarget?.title ?? ""}” sẽ bị xóa khỏi tòa soạn và không thể khôi phục tại đây. Bản trên WordPress, nếu có, không bị xóa.`}
        >
          {!currentTarget && <p className="error-inline" role="alert">Bài này không còn trong tòa soạn.</p>}
          {currentTarget && deleteError && <p className="error-inline" role="alert">{deleteError}</p>}
          {currentTarget && isRunning(currentTarget.status) && (
            <p className="error-inline" role="alert">Dừng hoặc chờ bài xử lý xong trước khi xóa.</p>
          )}
          <div className="modal-actions">
            <button type="button" className="button button-secondary" disabled={deleting} onClick={() => setDeleteTarget(null)}>
              Hủy
            </button>
            <button
              type="button"
              className="button button-secondary article-delete-confirm"
              disabled={!connected || !currentTarget || deleting || isRunning(currentTarget.status)}
              onClick={confirmDelete}
            >
              {deleting ? "Đang xóa…" : "Xóa bài viết"}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
