import {
  Archive,
  ArrowDownWideNarrow,
  ArrowLeft,
  Building2,
  ChevronLeft,
  ChevronRight,
  PanelRightClose,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import {
  ArticleTable,
  Empty,
  isRunning,
} from "../../components";
import DeleteConfirmDialog from "../../components/DeleteConfirmDialog";
import {
  articleGroup,
  articleGroupForFilter,
  isArticleCleanPublished,
  isArticleFailed,
  isArticleNeedsEvidence,
  isArticleNeedsRefresh,
  needsAttention,
  readyToSubmit,
  waitingForReview,
  waitingForRefreshReview,
} from "./state";
import type { Article, Brand } from "../../types";
import type { Role } from "../../auth";
import { useEffect, useRef, useState } from "react";
import { api } from "../../api";
import DateTimeFilter from './DateTimeFilter';
import { useMobileViewport } from "../dashboard/useMobileDrawer";
import ArticleInspectorPanel, { type ArticlesInspectorTab } from "./ArticleInspectorPanel";
import ArticleCalendarBatches from "./ArticleCalendarBatches";
import ArticleScheduleModal from "./ArticleScheduleModal";
import type { Calendar } from "./ContentCalendar";
import { notifyToast } from "../../components/ToastHost";

const PAGE_SIZE = 15;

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
  newsroomId,
  onWorkspaceRefresh,
  connected = true,
  calendars = [],
  allCalendars,
  calendarsLoading = false,
  onOpenCalendar,
  navResetKey = 0,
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
  newsroomId?: string;
  onWorkspaceRefresh?: () => Promise<void>;
  connected?: boolean;
  calendars?: Calendar[];
  allCalendars?: Calendar[];
  calendarsLoading?: boolean;
  onOpenCalendar?: () => void;
  navResetKey?: number;
}) {
  const { query, filter, sort, mode, updatedAfter = '', updatedBefore = '' } = state;
  const filtersRef = useRef<HTMLDetailsElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [deleteTarget, setDeleteTarget] = useState<Article | null>(null);
  const [scheduleTarget, setScheduleTarget] = useState<Article | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [deletedIds, setDeletedIds] = useState<Set<string>>(() => new Set());
  const [archiveView, setArchiveView] = useState(false);
  const [archivedOverrides, setArchivedOverrides] = useState<Record<string, string | null>>({});
  const [unarchivingId, setUnarchivingId] = useState<string | null>(null);
  const [archivingId, setArchivingId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const effectiveNewsroomId = deleteFromNewsroom?.id ?? newsroomId;
  const refreshWorkspace = deleteFromNewsroom?.refresh ?? onWorkspaceRefresh;

  const visibleArticles = workspaceArticles
    .filter((article) => !deletedIds.has(article.id))
    .map((article) =>
      article.id in archivedOverrides
        ? { ...article, archivedAt: archivedOverrides[article.id] }
        : article,
    );
  const activeArticles = visibleArticles.filter((article) => !article.archivedAt);
  const archivedArticles = visibleArticles.filter((article) => Boolean(article.archivedAt));
  const calendarView = filter === "group_calendar" && !archiveView;
  const articles = archiveView ? archivedArticles : activeArticles;
  const currentTarget = deleteTarget && visibleArticles.find((article) => article.id === deleteTarget.id);

  useEffect(() => {
    setArchivedOverrides((prev) => {
      const entries = Object.entries(prev);
      if (!entries.length) return prev;
      let changed = false;
      const next: Record<string, string | null> = {};
      for (const [id, override] of entries) {
        const remote = workspaceArticles.find((item) => item.id === id);
        if (!remote || Boolean(remote.archivedAt) === Boolean(override)) {
          changed = true;
        } else {
          next[id] = override;
        }
      }
      return changed ? next : prev;
    });
  }, [workspaceArticles]);

  const prevFilterRef = useRef(filter);
  const prevResetKeyRef = useRef(navResetKey);
  useEffect(() => {
    if (prevFilterRef.current !== filter || prevResetKeyRef.current !== navResetKey) {
      prevFilterRef.current = filter;
      prevResetKeyRef.current = navResetKey;
      setArchiveView(false);
    }
  }, [filter, navResetKey]);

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
  const selectedArticlePool = calendarView ? visibleArticles : articles;
  const selectedArticle = activeSelectedId
    ? selectedArticlePool.find((article) => article.id === activeSelectedId)
    : undefined;

  useEffect(() => {
    if (!hasInspector) return;
    if (mobile) {
      if (!userToggledPanelRef.current) setPanelOpen(false);
      return;
    }
    if (panelOpen) return;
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
  }, [hasInspector, mobile, panelOpen]);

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

  async function performDelete(): Promise<boolean> {
    if (!deleteFromNewsroom || !currentTarget || !connected || deleting || isRunning(currentTarget.status)) {
      return false;
    }
    const { id } = deleteFromNewsroom;
    setDeleting(true);
    setDeleteError("");
    try {
      await api(`/articles/${encodeURIComponent(currentTarget.id)}`, {
        method: "DELETE", headers: { "X-Folio-Newsroom": id },
      });
      return true;
    } catch (error) {
      setDeleteError((error as Error).message);
      setDeleting(false);
      return false;
    }
  }

  function finishDelete() {
    if (!deleteFromNewsroom || !deleteTarget) return;
    const { refresh, notify } = deleteFromNewsroom;
    const deletedId = deleteTarget.id;
    setDeletedIds(previous => new Set(previous).add(deletedId));
    if (activeSelectedId === deletedId) {
      setSelectedId(undefined);
      setInspectorTab("newsroom");
    }
    setDeleteTarget(null);
    setDeleting(false);
    notify("Đã xóa bài viết khỏi tòa soạn.");
    window.dispatchEvent(
      new CustomEvent("folio:calendars-updated", { detail: { roomId: deleteFromNewsroom.id, action: "article_deleted" } }),
    );
    void refresh().catch(() => { /* Workspace polling retries the refresh. */ });
  }

  async function performArchive(): Promise<boolean> {
    if (!deleteFromNewsroom || !currentTarget || !connected || deleting || isRunning(currentTarget.status)) {
      return false;
    }
    const { id } = deleteFromNewsroom;
    setDeleting(true);
    setDeleteError("");
    try {
      await api(`/articles/${encodeURIComponent(currentTarget.id)}/archive`, {
        method: "POST",
        headers: { "X-Folio-Newsroom": id },
        body: JSON.stringify({}),
      });
      return true;
    } catch (error) {
      setDeleteError((error as Error).message);
      setDeleting(false);
      return false;
    }
  }

  function finishArchive() {
    if (!deleteFromNewsroom || !deleteTarget) return;
    const { refresh, notify } = deleteFromNewsroom;
    const archivedId = deleteTarget.id;
    setArchivedOverrides((previous) => ({ ...previous, [archivedId]: new Date().toISOString() }));
    if (activeSelectedId === archivedId) {
      setSelectedId(undefined);
      setInspectorTab("newsroom");
    }
    setDeleteTarget(null);
    setDeleting(false);
    notify("Đã chuyển bài viết vào kho lưu trữ.");
    void refresh().catch(() => { /* Workspace polling retries the refresh. */ });
  }

  async function handleQuickArchiveArticle(target: Article): Promise<void> {
    if (!connected || archivingId || isRunning(target.status)) return;
    setArchivingId(target.id);
    try {
      await api(`/articles/${encodeURIComponent(target.id)}/archive`, {
        method: "POST",
        headers: effectiveNewsroomId ? { "X-Folio-Newsroom": effectiveNewsroomId } : undefined,
        body: JSON.stringify({}),
      });
      setArchivedOverrides((previous) => ({ ...previous, [target.id]: new Date().toISOString() }));
      if (!archiveView && activeSelectedId === target.id) {
        setSelectedId(undefined);
        setInspectorTab("newsroom");
      }
      notifyToast({
        message: "Đã chuyển bài viết vào kho lưu trữ.",
        tone: "ok",
        undoLabel: "Hoàn tác",
        undoneMessage: "Đã bỏ lưu trữ bài viết.",
        onUndo: () => {
          void handleUnarchiveArticle(target);
        },
      });
      void refreshWorkspace?.().catch(() => {});
    } catch (error) {
      notifyToast({ message: (error as Error).message, tone: "error" });
    } finally {
      setArchivingId(null);
    }
  }

  async function handleUnarchiveArticle(target: Article): Promise<void> {
    if (!connected || unarchivingId) return;
    setUnarchivingId(target.id);
    try {
      await api(`/articles/${encodeURIComponent(target.id)}/unarchive`, {
        method: "POST",
        headers: effectiveNewsroomId ? { "X-Folio-Newsroom": effectiveNewsroomId } : undefined,
        body: JSON.stringify({}),
      });
      setArchivedOverrides((previous) => ({ ...previous, [target.id]: null }));
      if (archiveView && activeSelectedId === target.id) {
        setSelectedId(undefined);
        setInspectorTab("newsroom");
      }
      deleteFromNewsroom?.notify("Đã bỏ lưu trữ bài viết.");
      if (!deleteFromNewsroom) notifyToast({ message: "Đã bỏ lưu trữ bài viết.", tone: "ok" });
      void refreshWorkspace?.().catch(() => {});
    } catch (error) {
      notifyToast({ message: (error as Error).message, tone: "error" });
    } finally {
      setUnarchivingId(null);
    }
  }

  const handleToggleArchiveView = () => {
    setArchiveView((current) => {
      const next = !current;
      setPage(1);
      setSelectedId(undefined);
      setInspectorTab("newsroom");
      return next;
    });
  };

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
  const activeGroup = articleGroupForFilter(filter);

  const groupDraftingCount = articles.filter((a) => articleGroup(a) === "drafting").length;
  const groupApprovalCount = articles.filter((a) => articleGroup(a) === "approval").length;
  const groupIssuesCount = articles.filter((a) => articleGroup(a) === "issues").length;

  const statusOptions =
    activeGroup === "drafting"
      ? [
          { id: "group_drafting", label: "Tất cả đang soạn", count: groupDraftingCount },
          { id: "running", label: "Đang xử lý AI", count: articles.filter((a) => isRunning(a.status)).length },
          { id: "draft", label: "Chưa chạy", count: articles.filter((a) => a.status === "draft").length },
        ]
      : activeGroup === "approval"
        ? [
            { id: "group_approval", label: "Tất cả mục duyệt", count: groupApprovalCount },
            { id: "ready", label: "Sẵn sàng duyệt", count: articles.filter(readyToSubmit).length },
            { id: "submitted", label: "Đã gửi duyệt", count: articles.filter(submitted).length },
            { id: "published", label: "Đã duyệt", count: articles.filter(isArticleCleanPublished).length },
          ]
        : activeGroup === "issues"
          ? [
              { id: "group_issues", label: "Tất cả cần xử lý", count: groupIssuesCount },
              { id: "needs_evidence", label: "Thiếu bằng chứng", count: articles.filter(isArticleNeedsEvidence).length },
              { id: "failed", label: "Lỗi xử lý", count: articles.filter(isArticleFailed).length },
              { id: "rejected", label: "Được yêu cầu sửa", count: articles.filter((a) => a.status === "rejected").length },
              { id: "review", label: "Chờ làm mới", count: articles.filter(isArticleNeedsRefresh).length },
            ]
          : [
              { id: "all", label: "Tất cả bài viết", count: articles.length },
              { id: "group_drafting", label: "Đang soạn", count: groupDraftingCount },
              { id: "group_approval", label: "Duyệt", count: groupApprovalCount },
              { id: "group_issues", label: "Xử lý", count: groupIssuesCount },
              { id: "running", label: "Đang xử lý AI", count: articles.filter((a) => isRunning(a.status)).length },
              { id: "draft", label: "Chưa chạy", count: articles.filter((a) => a.status === "draft").length },
              { id: "ready", label: "Sẵn sàng duyệt", count: articles.filter(readyToSubmit).length },
              { id: "submitted", label: "Đã gửi duyệt", count: articles.filter(submitted).length },
              { id: "published", label: "Đã duyệt", count: articles.filter(isArticleCleanPublished).length },
              { id: "needs_evidence", label: "Thiếu bằng chứng", count: articles.filter(isArticleNeedsEvidence).length },
              { id: "failed", label: "Lỗi xử lý", count: articles.filter(isArticleFailed).length },
              { id: "rejected", label: "Được yêu cầu sửa", count: articles.filter((a) => a.status === "rejected").length },
              { id: "review", label: "Chờ làm mới", count: articles.filter(isArticleNeedsRefresh).length },
            ];

  const matchesFilter = (a: Article) => {
    if (archiveView) return true;
    if (filter === "all") return true;
    if (filter === "group_drafting") return articleGroup(a) === "drafting";
    if (filter === "group_approval") return articleGroup(a) === "approval";
    if (filter === "group_issues") return articleGroup(a) === "issues";
    if (filter === "attention") return needsAttention(a);
    if (filter === "needs_evidence") return isArticleNeedsEvidence(a);
    if (filter === "failed") return isArticleFailed(a);
    if (filter === "ready") return readyToSubmit(a);
    if (filter === "review") return isArticleNeedsRefresh(a);
    if (filter === "submitted") return submitted(a);
    if (filter === "published") return isArticleCleanPublished(a);
    if (filter === "running") return isRunning(a.status);
    return a.status === filter;
  };

  const filtered = articles
    .filter(
      (a) =>
        matchesFilter(a) &&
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
  const advancedCount = Number(mode !== "all") +
    Number(Boolean(updatedAfter)) + Number(Boolean(updatedBefore));
  const advancedLabel = advancedCount ? `Bộ lọc (${advancedCount})` : "Bộ lọc";

  useEffect(() => {
    setPage(1);
  }, [query, filter, sort, mode, updatedAfter, updatedBefore]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageStart = (currentPage - 1) * PAGE_SIZE;
  const pagedArticles = filtered.slice(pageStart, pageStart + PAGE_SIZE);
  const goToPage = (nextPage: number) => {
    setPage(Math.max(1, Math.min(totalPages, nextPage)));
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const selectValue = statusOptions.some((opt) => opt.id === filter)
    ? filter
    : statusOptions[0].id;

  const canCreate = role === "writer" || role === "owner";
  const showPanelToggle = hasInspector && mobile;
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

  const articleBody = (
    <>
      {archiveView && (
        <div className="articles-archive-bar" role="status">
          <div className="articles-archive-bar-copy">
            <Archive size={15} aria-hidden="true" />
            <strong>Kho lưu trữ</strong>
            <span>{archivedArticles.length} bài viết (chế độ chỉ xem, bỏ lưu trữ để tiếp tục chỉnh sửa hoặc gọi AI)</span>
          </div>
          <button
            type="button"
            className="button button-secondary articles-archive-back-btn"
            onClick={handleToggleArchiveView}
          >
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Quay lại bài viết</span>
          </button>
        </div>
      )}
      {!calendarView && (mode !== "all" || updatedAfter || updatedBefore) && (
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
      {!calendarView && updatedAfter && updatedBefore && updatedAfter > updatedBefore && (
        <p role="alert" className="error-inline">Thời điểm kết thúc cần sau thời điểm bắt đầu.</p>
      )}
      <section className="table-panel article-list-panel">
        {calendarView ? (
          <ArticleCalendarBatches
            calendars={calendars}
            articles={visibleArticles}
            query={query}
            selectedArticleId={hasInspector ? activeSelectedId : undefined}
            onSelectArticle={hasInspector ? handleSelectArticle : undefined}
            openArticle={openArticle}
            onOpenNewCalendar={canCreate ? onOpenCalendar : undefined}
            newsroomId={effectiveNewsroomId}
            connected={connected}
            canManage={canCreate}
            onRefresh={refreshWorkspace}
            loading={calendarsLoading}
          />
        ) : filtered.length ? (
          <>
            <ArticleTable
              articles={pagedArticles}
              openArticle={openArticle}
              selectedId={hasInspector ? activeSelectedId : undefined}
              onSelect={hasInspector ? handleSelectArticle : undefined}
              deleteDisabled={!connected || deleting}
              actionDisabled={!connected || deleting || Boolean(archivingId) || Boolean(unarchivingId)}
              onSchedule={
                canCreate
                  ? (article) => {
                      setScheduleTarget(article);
                    }
                  : undefined
              }
              onArchive={canCreate ? (article) => void handleQuickArchiveArticle(article) : undefined}
              onUnarchive={canCreate ? (article) => void handleUnarchiveArticle(article) : undefined}
              onDelete={deleteFromNewsroom ? (article) => {
                setDeleteError("");
                setDeleteTarget(article);
              } : undefined}
              calendars={!archiveView ? calendars : undefined}
              onOpenCalendarTab={
                !archiveView && calendars.length > 0
                  ? () => onStateChange({ filter: "group_calendar" })
                  : undefined
              }
            />
            {totalPages > 1 && (
              <nav className="articles-pagination" aria-label="Phân trang bài viết">
                <span className="articles-pagination-info">
                  Hiển thị {pageStart + 1} đến {Math.min(pageStart + PAGE_SIZE, filtered.length)} trong {filtered.length} bài viết
                </span>
                <div className="articles-pagination-actions">
                  <button
                    type="button"
                    className="button button-secondary articles-page-btn"
                    disabled={currentPage <= 1}
                    onClick={() => goToPage(currentPage - 1)}
                  >
                    <ChevronLeft size={14} aria-hidden="true" />
                    <span>Trước</span>
                  </button>
                  <span className="articles-pagination-page">
                    Trang {currentPage}/{totalPages}
                  </span>
                  <button
                    type="button"
                    className="button button-secondary articles-page-btn"
                    disabled={currentPage >= totalPages}
                    onClick={() => goToPage(currentPage + 1)}
                  >
                    <span>Sau</span>
                    <ChevronRight size={14} aria-hidden="true" />
                  </button>
                </div>
              </nav>
            )}
          </>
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
        ) : archiveView ? (
          <Empty
            title="Kho lưu trữ đang trống"
            action={
              <button className="button button-secondary" onClick={handleToggleArchiveView}>
                <ArrowLeft size={14} aria-hidden="true" />
                Quay lại danh sách bài viết
              </button>
            }
          >
            Các bài viết bạn chuyển vào lưu trữ sẽ nằm gọn ở đây ở chế độ chỉ xem.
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
    </>
  );

  const mainContent = (
    <div className="article-library">
      {/* Unified Sticky Top Toolbar (Search + Status Dropdown + Filters + Sort + Count + Create) */}
      <div className="list-toolbar articles-sticky-toolbar">
        <div className="articles-toolbar-controls">
          <div className="list-search">
            <Search size={15} />
            <input
              aria-label="Tìm bài viết"
              placeholder={calendarView ? "Tìm bài trong lịch…" : "Tìm tên bài hoặc từ khóa…"}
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

          {!archiveView && !calendarView && (
            <label className="article-status-filter">
              <span className="sr-only">Lọc nhanh trạng thái</span>
              <select
                aria-label="Lọc nhanh trạng thái"
                value={selectValue}
                onChange={(e) => onStateChange({ filter: e.target.value })}
              >
                {statusOptions.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label} ({item.count})
                  </option>
                ))}
              </select>
            </label>
          )}

          {!calendarView && (
            <>
              <details ref={filtersRef} className="article-filter-disclosure">
                <summary data-plain aria-label={advancedLabel}>
                  <SlidersHorizontal size={14} aria-hidden="true" /> <span>{advancedLabel}</span>
                </summary>
                <div className="list-advanced-filters">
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

              <label className="article-sort">
                <ArrowDownWideNarrow size={14} aria-hidden="true" />
                <span className="sr-only">Sắp xếp bài viết</span>
                <select aria-label="Sắp xếp bài viết" value={sort} onChange={e => onStateChange({ sort: e.target.value })}>
                  <option value="newest">Cập nhật gần nhất</option>
                  <option value="oldest">Lâu chưa cập nhật</option>
                </select>
              </label>
            </>
          )}

          <span className="article-result-count">
            {calendarView ? (
              <>
                <strong>{calendars.length}</strong> lịch nội dung
              </>
            ) : (
              <>
                <strong>{filtered.length}</strong> bài viết
              </>
            )}
          </span>
        </div>
        {articleActions}
      </div>

      {hasInspector ? (
        <div className={`articles-stage${panelOpen ? " is-panel-open" : ""}`}>
          <div className="articles-stage-main article-library">{articleBody}</div>
          <ArticleInspectorPanel
            open={mobile ? panelOpen : true}
            mobile={mobile}
            tab={inspectorTab}
            onTabChange={setInspectorTab}
            onClose={handleClosePanel}
            newsroomName={newsroomName}
            brand={brand}
            articleCount={activeArticles.length}
            sourceCount={sourceCount}
            selectedArticle={selectedArticle}
            openArticle={openArticle}
            archiveView={archiveView}
            archivedCount={archivedArticles.length}
            onToggleArchiveView={handleToggleArchiveView}
            onUnarchiveArticle={role === "writer" || role === "owner" ? handleUnarchiveArticle : undefined}
            unarchivingId={unarchivingId}
          />
        </div>
      ) : (
        articleBody
      )}
    </div>
  );

  return (
    <>
      <h1 ref={headingRef} tabIndex={-1} className="sr-only">
        {newsroomName ? `Bài viết: ${newsroomName}` : "Danh sách bài viết"}
      </h1>
      {newsroomName ? <div className="newsroom-articles-list">{mainContent}</div> : mainContent}
      {canCreate && (
        <ArticleScheduleModal
          open={Boolean(scheduleTarget)}
          article={scheduleTarget}
          calendars={allCalendars ?? calendars}
          newsroomId={effectiveNewsroomId}
          connected={connected}
          onOpenChange={(open) => {
            if (!open) setScheduleTarget(null);
          }}
          onSaved={async () => {
            await refreshWorkspace?.();
          }}
        />
      )}
      {deleteFromNewsroom && (
        <DeleteConfirmDialog
          open={!!deleteTarget}
          title="Xóa bài viết?"
          description={
            currentTarget && !currentTarget.archivedAt
              ? `Bài “${currentTarget.title}” có thể chuyển vào kho lưu trữ để xem lại sau, hoặc xóa vĩnh viễn khỏi tòa soạn. Bản trên WordPress, nếu có, không bị xóa.`
              : `Bài “${currentTarget?.title ?? deleteTarget?.title ?? ""}” sẽ bị xóa khỏi tòa soạn và không thể khôi phục tại đây. Bản trên WordPress, nếu có, không bị xóa.`
          }
          confirmLabel="Xóa bài viết"
          confirmingLabel="Đang xóa…"
          archiveLabel="Lưu trữ"
          archivingLabel="Đang lưu trữ…"
          cancelLabel="Hủy"
          confirmDisabled={!connected || !currentTarget || deleting || isRunning(currentTarget.status)}
          archiveDisabled={!connected || !currentTarget || deleting || isRunning(currentTarget.status)}
          noticeMessage={
            !currentTarget
              ? "Bài này không còn trong tòa soạn."
              : isRunning(currentTarget.status)
                ? "Dừng hoặc chờ bài xử lý xong trước khi xóa hoặc lưu trữ."
                : undefined
          }
          errorMessage={currentTarget ? deleteError || undefined : undefined}
          fallbackFocus={headingRef}
          onCancel={() => {
            if (!deleting) setDeleteTarget(null);
          }}
          onConfirm={performDelete}
          onDeleted={finishDelete}
          onArchive={currentTarget && !currentTarget.archivedAt ? performArchive : undefined}
          onArchived={currentTarget && !currentTarget.archivedAt ? finishArchive : undefined}
        />
      )}
    </>
  );
}
