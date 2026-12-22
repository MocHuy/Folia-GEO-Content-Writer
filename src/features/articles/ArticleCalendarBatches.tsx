import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  Archive,
  ArrowUpRight,
  CalendarDays,
  ChevronDown,
  Clock,
  Loader2,
  Plus,
  Settings,
  Square,
  Trash2,
} from "lucide-react";
import { api } from "../../api";
import { Empty, StatusTag, isRunning } from "../../components";
import { notifyToast } from "../../components/ToastHost";
import type { Article } from "../../types";
import {
  type Calendar,
  type CalendarItem,
  removeCachedCalendar,
  upsertCachedCalendar,
} from "./ContentCalendar";
import {
  isArticleCleanPublished,
  isArticleFailed,
  needsAttention,
  readyToSubmit,
  waitingForRefreshReview,
  waitingForReview,
} from "./state";
import "./article-calendar-batches.css";

const shortDateFmt = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "UTC",
});

const slotDayFmt = new Intl.DateTimeFormat("vi-VN", {
  weekday: "short",
  day: "2-digit",
  month: "2-digit",
  timeZone: "UTC",
});

function formatShortDate(isoDate: string): string {
  return shortDateFmt.format(new Date(`${isoDate}T00:00:00Z`)).replace(/[-.]/g, "/");
}

function formatSlotDay(isoDate: string): string {
  return slotDayFmt.format(new Date(`${isoDate}T00:00:00Z`)).replace(/[-.]/g, "/");
}

function normalizeSearch(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

type ItemBucket = "done" | "running" | "attention" | "failed" | "todo" | "inactive";

function classifyCalendarItem(item: CalendarItem, live?: Article): ItemBucket {
  if (item.status === "deleted") return "inactive";
  if (live) {
    if (isRunning(live.status)) return "running";
    if (isArticleFailed(live)) return "failed";
    if (
      isArticleCleanPublished(live) ||
      readyToSubmit(live) ||
      (waitingForReview(live) && !waitingForRefreshReview(live))
    ) {
      return "done";
    }
    if (needsAttention(live)) return "attention";
    if (live.status === "draft") return "todo";
    return "done";
  }
  if (item.status === "researching" || item.status === "drafting") return "running";
  if (item.status === "review" || item.status === "approved") return "done";
  if (item.status === "failed") return "failed";
  if (item.status === "cancelled") return "inactive";
  return "todo";
}

function planStatusMeta(
  plan: Calendar,
  counts: { runningCount: number; todoCount: number; issuesTotal: number },
): { label: string; className: string; spinning?: boolean } {
  if (plan.status === "running" || counts.runningCount > 0) {
    return { label: "Đang chạy", className: "is-running", spinning: true };
  }
  if (plan.status === "completed") {
    return { label: "Đã hoàn tất", className: "is-done" };
  }
  if (plan.status === "completed_with_errors") {
    return { label: "Có bài cần xử lý", className: "is-attention" };
  }
  if (plan.status === "cancelled") {
    return { label: "Đã dừng", className: "is-muted" };
  }
  if (counts.todoCount > 0) {
    return { label: "Đang chờ", className: "is-muted" };
  }
  if (counts.issuesTotal > 0) {
    return { label: "Có bài cần xử lý", className: "is-attention" };
  }
  return { label: "Đã dừng", className: "is-muted" };
}

function FallbackItemStatusTag({ status }: { status: string }) {
  if (status === "todo") {
    return (
      <span className="status-tag calendar-batch-status is-todo">
        <Clock size={11} aria-hidden="true" />
        Chưa chạy
      </span>
    );
  }
  if (status === "researching") {
    return (
      <span className="status-tag calendar-batch-status is-running">
        <Loader2 size={11} className="spin" aria-hidden="true" />
        Đang tìm nguồn
      </span>
    );
  }
  if (status === "drafting") {
    return (
      <span className="status-tag calendar-batch-status is-running">
        <Loader2 size={11} className="spin" aria-hidden="true" />
        Đang viết
      </span>
    );
  }
  if (status === "review") {
    return (
      <span className="status-tag status-review">
        <span className="status-dot" />
        Chờ duyệt
      </span>
    );
  }
  if (status === "approved") {
    return (
      <span className="status-tag calendar-batch-status is-done">
        <span className="status-dot" />
        Đã duyệt
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className="status-tag status-failed">
        <span className="status-dot" />
        Lỗi xử lý
      </span>
    );
  }
  return (
    <span className="status-tag calendar-batch-status is-muted">
      <span className="status-dot" />
      Đã dừng
    </span>
  );
}

export default function ArticleCalendarBatches({
  calendars,
  articles,
  query,
  selectedArticleId,
  onSelectArticle,
  openArticle,
  onOpenNewCalendar,
  newsroomId,
  connected = true,
  canManage = false,
  onRefresh,
  loading = false,
}: {
  calendars: Calendar[];
  articles: Article[];
  query: string;
  selectedArticleId?: string;
  onSelectArticle?: (article: Article) => void;
  openArticle: (id: string) => void;
  onOpenNewCalendar?: () => void;
  newsroomId?: string;
  connected?: boolean;
  canManage?: boolean;
  onRefresh?: () => Promise<void> | void;
  loading?: boolean;
}) {
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() =>
    calendars[0] ? new Set([calendars[0].id]) : new Set(),
  );
  const [seenIds, setSeenIds] = useState<Set<string>>(
    () => new Set(calendars.map((plan) => plan.id)),
  );
  const [busyPlanId, setBusyPlanId] = useState<string | null>(null);
  const [openMenu, setOpenMenu] = useState<{
    planId: string;
    top: number;
    left: number;
    openUp: boolean;
  } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!openMenu) return;
    const close = () => setOpenMenu(null);
    const onPointerDown = (event: PointerEvent) => {
      if (menuRef.current?.contains(event.target as Node)) return;
      if ((event.target as HTMLElement | null)?.closest(".calendar-batch-settings-btn")) return;
      close();
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [openMenu]);

  // Auto-expand newly started schedules (or the first schedule when data finishes loading).
  useEffect(() => {
    if (!calendars.length) return;
    const incomingNew = calendars.filter((plan) => !seenIds.has(plan.id));
    if (!incomingNew.length) return;
    setSeenIds((prev) => {
      const next = new Set(prev);
      for (const plan of incomingNew) next.add(plan.id);
      return next;
    });
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (prev.size === 0 && calendars[0]) {
        next.add(calendars[0].id);
      }
      for (const plan of incomingNew) {
        if (plan.status === "running") next.add(plan.id);
      }
      return next;
    });
  }, [calendars, seenIds]);

  const articleById = useMemo(
    () => new Map(articles.map((article) => [article.id, article])),
    [articles],
  );

  const searchNorm = normalizeSearch(query.trim());

  const toggleExpanded = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleGearMenu = (planId: string, trigger: HTMLButtonElement) => {
    if (openMenu?.planId === planId) {
      setOpenMenu(null);
      return;
    }
    const rect = trigger.getBoundingClientRect();
    const menuWidth = 224;
    const menuHeight = 112;
    const spaceBelow = window.innerHeight - rect.bottom - 12;
    const openUp = spaceBelow < menuHeight && rect.top > menuHeight;
    const left = Math.max(12, Math.min(rect.right - menuWidth, window.innerWidth - menuWidth - 12));
    const top = openUp ? Math.max(12, rect.top - 6) : Math.min(window.innerHeight - 12, rect.bottom + 6);
    setOpenMenu({ planId, top, left, openUp });
  };

  async function handleStopAll(planId: string) {
    if (!connected || busyPlanId) return;
    setBusyPlanId(planId);
    setOpenMenu(null);
    try {
      const updated = await api<Calendar>(`/content-calendars/${encodeURIComponent(planId)}/stop`, {
        method: "POST",
        headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined,
        body: JSON.stringify({}),
      });
      upsertCachedCalendar(newsroomId, updated);
      window.dispatchEvent(new CustomEvent("folio:workspace-changed"));
      window.dispatchEvent(
        new CustomEvent("folio:calendars-updated", { detail: { roomId: newsroomId, planId, action: "stopped" } }),
      );
      notifyToast({ message: "Đã dừng toàn bộ bài trong lịch nội dung.", tone: "ok" });
      await onRefresh?.();
    } catch (cause) {
      notifyToast({ message: (cause as Error).message, tone: "error" });
    } finally {
      setBusyPlanId(null);
    }
  }

  async function handleDeleteCalendar(planId: string) {
    if (!connected || busyPlanId) return;
    setBusyPlanId(planId);
    setOpenMenu(null);
    try {
      await api<{ ok: boolean }>(`/content-calendars/${encodeURIComponent(planId)}`, {
        method: "DELETE",
        headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined,
      });
      removeCachedCalendar(newsroomId, planId);
      window.dispatchEvent(new CustomEvent("folio:workspace-changed"));
      window.dispatchEvent(
        new CustomEvent("folio:calendars-updated", { detail: { roomId: newsroomId, planId, action: "deleted" } }),
      );
      notifyToast({ message: "Đã xóa lịch nội dung.", tone: "ok" });
      await onRefresh?.();
    } catch (cause) {
      notifyToast({ message: (cause as Error).message, tone: "error" });
    } finally {
      setBusyPlanId(null);
    }
  }

  const cards = useMemo(() => {
    return calendars
      .map((plan) => {
        // Deleted articles are stripped directly from the schedule list; empty schedules disappear.
        const activeItems = [...plan.items]
          .filter((item) => item.status !== "deleted")
          .sort((a, b) => a.plannedFor.localeCompare(b.plannedFor));
        const enriched = activeItems.map((item, idx) => {
          const live = articleById.get(item.articleId);
          const bucket = classifyCalendarItem(item, live);
          return { item, index: idx + 1, live, bucket };
        });
        const visibleItems = searchNorm
          ? enriched.filter(({ item, live }) =>
              normalizeSearch(`${live?.title || item.title} ${live?.keyword || item.keyword}`).includes(searchNorm),
            )
          : enriched;

        let doneCount = 0;
        let runningCount = 0;
        let attentionCount = 0;
        let failedCount = 0;
        let todoCount = 0;
        let inactiveCount = 0;
        for (const entry of enriched) {
          if (entry.bucket === "done") doneCount += 1;
          else if (entry.bucket === "running") runningCount += 1;
          else if (entry.bucket === "attention") attentionCount += 1;
          else if (entry.bucket === "failed") failedCount += 1;
          else if (entry.bucket === "todo") todoCount += 1;
          else inactiveCount += 1;
        }

        const hasActiveWork =
          plan.status === "running" ||
          runningCount > 0 ||
          todoCount > 0 ||
          activeItems.some((item) => ["todo", "researching", "drafting"].includes(item.status));

        return {
          plan,
          total: enriched.length,
          visibleItems,
          doneCount,
          runningCount,
          attentionCount,
          failedCount,
          todoCount,
          inactiveCount,
          hasActiveWork,
        };
      })
      .filter((card) => card.total > 0 && (!searchNorm || card.visibleItems.length > 0));
  }, [calendars, articleById, searchNorm]);

  if (loading && !calendars.length) {
    return (
      <div className="calendar-batches-loading" role="status">
        <Loader2 size={18} className="spin" aria-hidden="true" />
        <span>Đang tải lịch nội dung…</span>
      </div>
    );
  }

  if (!calendars.length || (!searchNorm && !cards.length)) {
    return (
      <Empty
        title="Chưa có lịch nội dung nào đang chạy"
        action={
          onOpenNewCalendar ? (
            <button type="button" className="button button-primary" onClick={onOpenNewCalendar}>
              <Plus size={15} aria-hidden="true" />
              Lập lịch nội dung
            </button>
          ) : undefined
        }
      >
        Khi bạn tạo và bắt đầu một lịch 8 bài, toàn bộ tiến độ và danh sách bài sẽ hiện gọn tại đây.
      </Empty>
    );
  }

  if (!cards.length) {
    return (
      <Empty title="Không tìm thấy bài phù hợp trong lịch">
        Thử từ khóa khác để tìm trong các bài viết theo lịch nội dung.
      </Empty>
    );
  }

  const activeMenuCard = openMenu ? cards.find((card) => card.plan.id === openMenu.planId) : undefined;

  return (
    <div className="calendar-batches-list" aria-label="Danh sách lịch nội dung">
      {cards.map((card) => {
        const {
          plan,
          total,
          visibleItems,
          doneCount,
          runningCount,
          attentionCount,
          failedCount,
          todoCount,
          hasActiveWork,
        } = card;
        const isOpen = searchNorm ? true : expandedIds.has(plan.id);
        const issuesTotal = attentionCount + failedCount;
        const statusMeta = planStatusMeta(plan, { runningCount, todoCount, issuesTotal });
        const processed = doneCount + attentionCount + failedCount;
        const safeTotal = total || 1;
        const donePct = (doneCount / safeTotal) * 100;
        const attentionPct = (attentionCount / safeTotal) * 100;
        const runningPct = (runningCount / safeTotal) * 100;
        const failedPct = (failedCount / safeTotal) * 100;
        const isMenuOpen = openMenu?.planId === plan.id;
        const isBusy = busyPlanId === plan.id;

        return (
          <section
            key={plan.id}
            className={`calendar-batch-card${isOpen ? " is-open" : ""}${hasActiveWork ? " is-running" : ""}`}
            aria-label={`Lịch ${formatShortDate(plan.startDate)} đến ${formatShortDate(plan.endDate)}`}
          >
            <div className="calendar-batch-head">
              <div className="calendar-batch-head-top">
                <button
                  type="button"
                  className="calendar-batch-head-trigger"
                  aria-expanded={isOpen}
                  aria-controls={`calendar-batch-panel-${plan.id}`}
                  onClick={() => toggleExpanded(plan.id)}
                >
                  <div className="calendar-batch-title-wrap">
                    <span className="calendar-batch-icon" aria-hidden="true">
                      <CalendarDays size={15} />
                    </span>
                    <strong className="calendar-batch-title">
                      Lịch {formatShortDate(plan.startDate)} đến {formatShortDate(plan.endDate)}
                    </strong>
                    <span className={`calendar-batch-state ${statusMeta.className}`}>
                      {statusMeta.spinning ? (
                        <Loader2 size={11} className="spin" aria-hidden="true" />
                      ) : (
                        <span className="status-dot" aria-hidden="true" />
                      )}
                      <span>{statusMeta.label}</span>
                    </span>
                  </div>
                  <div className="calendar-batch-head-right">
                    <span className="calendar-batch-ratio">
                      <strong>{processed}/{total}</strong> bài
                    </span>
                    <ChevronDown
                      size={16}
                      className="calendar-batch-chevron"
                      aria-hidden="true"
                    />
                  </div>
                </button>
                {canManage && (
                  <button
                    type="button"
                    className={`icon-button calendar-batch-settings-btn${isMenuOpen ? " is-open" : ""}`}
                    aria-label={`Cài đặt lịch ${formatShortDate(plan.startDate)} đến ${formatShortDate(plan.endDate)}`}
                    aria-haspopup="menu"
                    aria-expanded={isMenuOpen}
                    disabled={isBusy}
                    title="Cài đặt lịch nội dung"
                    onClick={(event) => {
                      event.stopPropagation();
                      toggleGearMenu(plan.id, event.currentTarget);
                    }}
                  >
                    {isBusy ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                    ) : (
                      <Settings size={14} aria-hidden="true" />
                    )}
                  </button>
                )}
              </div>

              <button
                type="button"
                className="calendar-batch-progress-btn"
                aria-expanded={isOpen}
                aria-controls={`calendar-batch-panel-${plan.id}`}
                tabIndex={-1}
                onClick={() => toggleExpanded(plan.id)}
              >
                <div
                  className="calendar-batch-progress-track"
                  role="progressbar"
                  aria-label={`Tiến độ lịch ${processed}/${total} bài`}
                  aria-valuenow={processed}
                  aria-valuemin={0}
                  aria-valuemax={total}
                >
                  {donePct > 0 && (
                    <span
                      className="calendar-batch-progress-seg is-done"
                      style={{ width: `${donePct}%` }}
                    />
                  )}
                  {attentionPct > 0 && (
                    <span
                      className="calendar-batch-progress-seg is-attention"
                      style={{ width: `${attentionPct}%` }}
                    />
                  )}
                  {runningPct > 0 && (
                    <span
                      className="calendar-batch-progress-seg is-running"
                      style={{ width: `${runningPct}%` }}
                    />
                  )}
                  {failedPct > 0 && (
                    <span
                      className="calendar-batch-progress-seg is-failed"
                      style={{ width: `${failedPct}%` }}
                    />
                  )}
                </div>

                <div className="calendar-batch-legend">
                  {doneCount > 0 && (
                    <span className="calendar-batch-legend-item is-done">
                      <span className="calendar-batch-dot" aria-hidden="true" />
                      Hoàn thành {doneCount}
                    </span>
                  )}
                  {runningCount > 0 && (
                    <span className="calendar-batch-legend-item is-running">
                      <span className="calendar-batch-dot" aria-hidden="true" />
                      Đang chạy {runningCount}
                    </span>
                  )}
                  {todoCount > 0 && (
                    <span className="calendar-batch-legend-item is-todo">
                      <span className="calendar-batch-dot" aria-hidden="true" />
                      Chưa chạy {todoCount}
                    </span>
                  )}
                  {issuesTotal > 0 && (
                    <span className="calendar-batch-legend-item is-issues">
                      <span className="calendar-batch-dot" aria-hidden="true" />
                      Cần xử lý {issuesTotal}
                    </span>
                  )}
                </div>
              </button>
            </div>

            <div
              id={`calendar-batch-panel-${plan.id}`}
              className="calendar-batch-collapse"
              inert={!isOpen}
            >
              <div className="calendar-batch-collapse-inner">
                <ul className="calendar-batch-items">
                  {visibleItems.map(({ item, index, live }) => {
                    const displayTitle = live?.title || item.title;
                    const displayKeyword = live?.keyword || item.keyword;
                    const showKeyword =
                      Boolean(displayKeyword?.trim()) &&
                      displayKeyword.trim().toLocaleLowerCase("vi-VN").normalize() !==
                        displayTitle.trim().toLocaleLowerCase("vi-VN").normalize();
                    const isSelected = Boolean(live && selectedArticleId === live.id);
                    const clickable = Boolean(live);

                    return (
                      <li
                        key={item.articleId}
                        className={`calendar-batch-item${clickable ? " is-clickable" : " is-pending"}${isSelected ? " is-selected" : ""}`}
                        onClick={
                          live
                            ? () => {
                                if (onSelectArticle) onSelectArticle(live);
                                else openArticle(live.id);
                              }
                            : undefined
                        }
                        onDoubleClick={live ? () => openArticle(live.id) : undefined}
                      >
                        <div className="calendar-batch-item-slot">
                          <span className="calendar-batch-item-num">
                            {String(index).padStart(2, "0")}
                          </span>
                          <div className="calendar-batch-item-date">
                            <time dateTime={item.plannedFor}>{formatSlotDay(item.plannedFor)}</time>
                            <span>Tuần {item.week}, {item.plannedTime || "00:00"}</span>
                          </div>
                        </div>

                        <div className="calendar-batch-item-main">
                          {live ? (
                            <button
                              type="button"
                              className="calendar-batch-item-title-btn"
                              aria-pressed={onSelectArticle ? isSelected : undefined}
                              onClick={(event) => {
                                event.stopPropagation();
                                if (onSelectArticle) onSelectArticle(live);
                                else openArticle(live.id);
                              }}
                              onDoubleClick={(event) => {
                                event.stopPropagation();
                                openArticle(live.id);
                              }}
                            >
                              <strong>{displayTitle}</strong>
                            </button>
                          ) : (
                            <strong className="calendar-batch-item-title-static">{displayTitle}</strong>
                          )}
                          {showKeyword && (
                            <small className="calendar-batch-item-keyword">{displayKeyword}</small>
                          )}
                          {!live && item.checkpoint?.error && (
                            <small className="calendar-batch-item-error">{item.checkpoint.error}</small>
                          )}
                        </div>

                        <div className="calendar-batch-item-status">
                          {live ? (
                            <>
                              {live.archivedAt && (
                                <span className="calendar-batch-archived-tag">
                                  <Archive size={11} aria-hidden="true" />
                                  Lưu trữ
                                </span>
                              )}
                              <StatusTag status={live.status} article={live} />
                            </>
                          ) : (
                            <FallbackItemStatusTag status={item.status} />
                          )}
                        </div>

                        <div className="calendar-batch-item-action">
                          {live ? (
                            <button
                              type="button"
                              className="calendar-batch-open-btn"
                              aria-label={`Mở bài ${displayTitle}`}
                              title="Mở chi tiết bài viết"
                              onClick={(event) => {
                                event.stopPropagation();
                                openArticle(live.id);
                              }}
                            >
                              <ArrowUpRight size={14} aria-hidden="true" />
                            </button>
                          ) : (
                            <span className="calendar-batch-action-placeholder" aria-hidden="true" />
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </div>
          </section>
        );
      })}

      {openMenu && activeMenuCard && createPortal(
        <div
          ref={menuRef}
          role="menu"
          aria-label="Cài đặt lịch nội dung"
          className={`article-row-menu calendar-batch-menu${openMenu.openUp ? " is-up" : ""}`}
          style={{ top: `${openMenu.top}px`, left: `${openMenu.left}px` }}
        >
          <button
            type="button"
            role="menuitem"
            className="article-row-menu-item"
            disabled={!connected || !activeMenuCard.hasActiveWork || Boolean(busyPlanId)}
            title={
              !activeMenuCard.hasActiveWork
                ? "Tất cả bài trong lịch đã dừng hoặc hoàn tất"
                : "Dừng toàn bộ bài đang chạy và chờ chạy trong lịch"
            }
            onClick={() => void handleStopAll(activeMenuCard.plan.id)}
          >
            <Square size={13} aria-hidden="true" />
            <span className="article-row-menu-label">Dừng toàn bộ bài</span>
          </button>
          <div className="article-row-menu-sep" role="separator" />
          <button
            type="button"
            role="menuitem"
            className="article-row-menu-item is-danger"
            disabled={!connected || activeMenuCard.hasActiveWork || Boolean(busyPlanId)}
            title={
              activeMenuCard.hasActiveWork
                ? "Hãy dừng toàn bộ bài trước khi xóa lịch"
                : "Xóa lịch nội dung này"
            }
            onClick={() => void handleDeleteCalendar(activeMenuCard.plan.id)}
          >
            <Trash2 size={14} aria-hidden="true" />
            <span className="article-row-menu-label">Xóa lịch</span>
            {activeMenuCard.hasActiveWork && (
              <small className="calendar-batch-menu-lock">Dừng hết trước</small>
            )}
          </button>
        </div>,
        document.body,
      )}
    </div>
  );
}
