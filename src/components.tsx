import * as Dialog from "@radix-ui/react-dialog";
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  Archive,
  ArchiveRestore,
  ArrowDownToLine,
  ArrowRight,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  Loader2,
  Settings,
  Trash2,
  X,
} from "lucide-react";
import type { Article, Status } from "./types";
import type { Calendar } from "./features/articles/ContentCalendar";
import { articleStateLabel, isClaimResolved, wordpressLabel } from "./features/articles/state";

export const statusLabels: Record<Status, string> = {
  draft: "Bản nháp",
  researching: "Nghiên cứu",
  writing: "Đang viết",
  checking: "Kiểm chứng",
  review: "Chờ duyệt",
  published: "Đã duyệt",
  rejected: "Cần chỉnh sửa",
  failed: "Lỗi xử lý",
  paused_by_budget: "Tạm dừng vì ngân sách",
  failed_budget: "Hết ngân sách",
};
export const isRunning = (status: Status) =>
  ["researching", "writing", "checking"].includes(status);
export const dateLabel = (value: string) =>
  new Date(value).toLocaleDateString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
  }).replace(/[-.]/g, '/');
export const timeLabel = (value: string) =>
  new Date(value).toLocaleTimeString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
  });

export function StatusTag({
  status,
  article,
}: {
  status: Status;
  article?: Article;
}) {
  const label = article
    ? articleStateLabel(article) || statusLabels[status]
    : statusLabels[status];
  const semanticState =
    article?.status === "review" && label === "Sẵn sàng duyệt"
      ? "status-ready"
      : (article?.status === "review" && label === "Cần xử lý") ||
          (article?.status === "published" && !article.approvalCurrent) ||
          ["rejected", "failed"].includes(status)
        ? "status-attention"
        : "";
  return (
    <span className={`status-tag status-${status} ${semanticState}`}>
      {isRunning(status) ? (
        <Loader2 size={11} className="spin" />
      ) : (
        <span className="status-dot" />
      )}
      {label}
    </span>
  );
}
export function WordPressTag({ article }: { article: Article }) {
  const label = wordpressLabel(article);
  if (!label) return null;
  return (
    <span
      className={`status-tag status-wordpress ${article.wordpressPublication?.current ? "is-current" : "is-previous"}`}
    >
      <span className="status-dot" />
      {label}
    </span>
  );
}
export function Score({ value }: { value: number | null }) {
  return value === null ? (
    <span className="muted">,</span>
  ) : (
    <span className={`score ${value < 80 ? "score-low" : ""}`}>
      <span className="score-tick" />
      {value}
      <span className="score-denominator">/100</span>
    </span>
  );
}
export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <FileText size={28} strokeWidth={1.2} />
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  );
}
export function PageHeading({ title }: { title: string }) {
  return <h1 className="sr-only">{title}</h1>;
}
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  wide = false,
  className = "",
  onCloseAutoFocus,
  fallbackFocus,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  wide?: boolean;
  className?: string;
  onCloseAutoFocus?: (event: Event) => void;
  fallbackFocus?: { readonly current: HTMLElement | null };
}) {
  const wasOpen = useRef(false);
  const previousFocus = useRef<HTMLElement | null>(null);
  const content = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!open) return;
    const pickerEscape = (event: KeyboardEvent) => {
      const select = event.target instanceof HTMLElement ? event.target.closest('select') : null;
      if (event.key === 'Escape' && select instanceof HTMLSelectElement &&
          select.closest('[role="dialog"]') === content.current &&
          CSS.supports('selector(select:open)') && select.matches(':open')) {
        // Let the browser close its picker before Radix's document capture listener.
        // Preventing default here would leave the native picker open.
        event.stopPropagation();
      }
    };
    window.addEventListener('keydown', pickerEscape, true);
    return () => window.removeEventListener('keydown', pickerEscape, true);
  }, [open]);
  if (open && !wasOpen.current) {
    previousFocus.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
  }
  wasOpen.current = open;
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="modal-overlay" />
        <Dialog.Content
          ref={content}
          className={`modal-content ${wide ? "modal-wide" : ""} ${className}`}
          {...(description === "" ? { "aria-describedby": undefined } : {})}
          onEscapeKeyDown={(event) => {
            // Keep a dialog's Escape from also activating page-level shortcuts.
            event.stopPropagation();
            if (event.defaultPrevented) return;
            const target = event.target;
            const disclosure = target instanceof HTMLElement ? target.closest('details[open]') : null;
            const summary = disclosure?.querySelector<HTMLElement>(':scope > summary');
            if (disclosure instanceof HTMLDetailsElement && summary?.getClientRects().length) {
              event.preventDefault();
              disclosure.open = false;
              summary.focus({ preventScroll: true });
            }
          }}
          onCloseAutoFocus={(event) => {
            if (onCloseAutoFocus) {
              onCloseAutoFocus(event);
              return;
            }
            const target = previousFocus.current?.isConnected ? previousFocus.current : fallbackFocus?.current;
            if (target) {
              event.preventDefault();
              target.focus({ preventScroll: true });
            }
          }}
        >
          <div className="modal-heading">
            <div>
              <Dialog.Title>{title}</Dialog.Title>
              {description !== "" && (
                <Dialog.Description>
                  {description || "Thông tin trong không gian làm việc của bạn."}
                </Dialog.Description>
              )}
            </div>
            <Dialog.Close className="icon-button" aria-label="Đóng" title="Đóng (Esc)">
              <X size={19} />
            </Dialog.Close>
          </div>
          <div className="modal-body" tabIndex={0} role="region" aria-label={`Nội dung ${title}`}>
            {children}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function verificationLabel(article: Article) {
  if (article.status === "failed") return "Lỗi xử lý, xem chi tiết lỗi";
  if (article.status === "rejected") return "Cần sửa theo góp ý";
  if (!article.verification) return "Chưa có báo cáo";
  if (!article.verification.complete) return "Chưa kiểm đủ";
  const totalClaims = article.summaryOnly && article.claimSummary
    ? article.claimSummary.total
    : article.claims.length;
  const unresolved = article.summaryOnly && article.claimSummary
    ? article.claimSummary.unverifiable + article.claimSummary.contradicted
    : article.claims.filter((claim) => !isClaimResolved(claim)).length;
  if (unresolved) return `${unresolved} câu cần đối chiếu bằng chứng`;
  if (article.approvalReasons?.length) return "Cần kiểm tra lại điều kiện duyệt";
  if (!totalClaims) return "Chưa có khẳng định";
  return article.engine === "ai" ? "Đã kiểm, sẵn sàng xem báo cáo" : "Báo cáo mẫu hợp lệ";
}

const shortCalendarDateFmt = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "UTC",
});

function formatCalendarShortDate(isoDate: string): string {
  return shortCalendarDateFmt.format(new Date(`${isoDate}T00:00:00Z`)).replace(/[-.]/g, "/");
}

export function ArticleTable({
  articles,
  openArticle,
  selectedId,
  onSelect,
  onDelete,
  onSchedule,
  onArchive,
  onUnarchive,
  deleteDisabled = false,
  actionDisabled = false,
  compact = false,
  calendars,
  onOpenCalendarTab,
}: {
  articles: Article[];
  openArticle: (id: string) => void;
  selectedId?: string;
  onSelect?: (article: Article) => void;
  onDelete?: (article: Article) => void;
  onSchedule?: (article: Article) => void;
  onArchive?: (article: Article) => void;
  onUnarchive?: (article: Article) => void;
  deleteDisabled?: boolean;
  actionDisabled?: boolean;
  compact?: boolean;
  calendars?: Calendar[];
  onOpenCalendarTab?: () => void;
}) {
  const [collapsedCalendars, setCollapsedCalendars] = useState<Set<string>>(() => new Set());
  const [openMenu, setOpenMenu] = useState<{
    article: Article;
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
      if ((event.target as HTMLElement | null)?.closest(".article-settings-trigger")) return;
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

  const { calendarById, calendarByArticleId, slotByArticleId, dateRangeCounts } = useMemo(() => {
    const byId = new Map<string, Calendar>();
    const byArticle = new Map<string, Calendar>();
    const slotByArticle = new Map<string, { plannedFor: string; plannedTime: string }>();
    const rangeCounts = new Map<string, number>();
    for (const plan of calendars ?? []) {
      byId.set(plan.id, plan);
      const rk = `${plan.startDate}:${plan.endDate}`;
      rangeCounts.set(rk, (rangeCounts.get(rk) ?? 0) + 1);
      for (const item of plan.items) {
        if (item.status === "deleted") continue;
        byArticle.set(item.articleId, plan);
        slotByArticle.set(item.articleId, {
          plannedFor: item.plannedFor,
          plannedTime: item.plannedTime || "00:00",
        });
      }
    }
    return {
      calendarById: byId,
      calendarByArticleId: byArticle,
      slotByArticleId: slotByArticle,
      dateRangeCounts: rangeCounts,
    };
  }, [calendars]);

  const rows = useMemo(() => {
    type RowBlock =
      | { kind: "article"; article: Article }
      | { kind: "calendar"; calendarId: string; plan?: Calendar; articles: Article[]; rangeSeq: number };
    const blocks: RowBlock[] = [];
    const seenGroups = new Map<string, Extract<RowBlock, { kind: "calendar" }>>();
    const rangeSeen = new Map<string, number>();
    for (const article of articles) {
      const matchedPlan =
        (article.calendarId ? calendarById.get(article.calendarId) : undefined) ??
        calendarByArticleId.get(article.id);
      const groupId = matchedPlan?.id ?? article.calendarId;
      if (!groupId) {
        blocks.push({ kind: "article", article });
        continue;
      }
      const existing = seenGroups.get(groupId);
      if (existing) {
        existing.articles.push(article);
      } else {
        const rk = matchedPlan ? `${matchedPlan.startDate}:${matchedPlan.endDate}` : "";
        const seq = rk ? (rangeSeen.get(rk) ?? 0) + 1 : 0;
        if (rk) rangeSeen.set(rk, seq);
        const block: Extract<RowBlock, { kind: "calendar" }> = {
          kind: "calendar",
          calendarId: groupId,
          plan: matchedPlan,
          articles: [article],
          rangeSeq: seq,
        };
        seenGroups.set(groupId, block);
        blocks.push(block);
      }
    }
    return blocks;
  }, [articles, calendarById, calendarByArticleId]);

  const toggleCalendarGroup = (calendarId: string) => {
    setCollapsedCalendars((prev) => {
      const next = new Set(prev);
      if (next.has(calendarId)) next.delete(calendarId);
      else next.add(calendarId);
      return next;
    });
  };

  if (!articles.length)
    return (
      <Empty title="Chưa có bài viết phù hợp">
        Thử từ khóa khác hoặc tạo bài viết.
      </Empty>
    );

  const hasRowMenu = Boolean(onSchedule || onArchive || onUnarchive || onDelete);
  const colSpan = compact ? 4 : 5;

  const scheduleInfoFor = (article: Article) => {
    if (article.scheduledPublish?.plannedFor) {
      return {
        plannedFor: article.scheduledPublish.plannedFor,
        plannedTime: article.scheduledPublish.plannedTime || "00:00",
      };
    }
    return slotByArticleId.get(article.id);
  };

  const toggleRowMenu = (article: Article, trigger: HTMLButtonElement) => {
    if (openMenu?.article.id === article.id) {
      setOpenMenu(null);
      return;
    }
    const rect = trigger.getBoundingClientRect();
    const menuWidth = 204;
    const menuHeight = 160;
    const spaceBelow = window.innerHeight - rect.bottom - 12;
    const openUp = spaceBelow < menuHeight && rect.top > menuHeight;
    const left = Math.max(12, Math.min(rect.right - menuWidth, window.innerWidth - menuWidth - 12));
    const top = openUp ? Math.max(12, rect.top - 6) : Math.min(window.innerHeight - 12, rect.bottom + 6);
    setOpenMenu({ article, top, left, openUp });
  };

  const renderArticleRow = (article: Article, memberClass?: string) => {
    const showKeyword = article.keyword?.trim() &&
      article.keyword.trim().toLocaleLowerCase("vi-VN").normalize() !== article.title.trim().toLocaleLowerCase("vi-VN").normalize();
    const isFailed = article.status === "failed";
    const unresolvedCount = article.summaryOnly && article.claimSummary
      ? article.claimSummary.unverifiable + article.claimSummary.contradicted
      : article.claims.filter((claim) => !isClaimResolved(claim)).length;
    const hasIssues = unresolvedCount > 0;
    const isSelected = Boolean(onSelect && selectedId === article.id);
    const isMenuOpen = openMenu?.article.id === article.id;
    const sched = scheduleInfoFor(article);
    const rowClasses = [isSelected ? "is-selected" : "", memberClass || ""].filter(Boolean).join(" ");
    return (
      <tr
        key={article.id}
        className={rowClasses || undefined}
        data-selected={isSelected ? "true" : undefined}
        onClick={() => (onSelect ? onSelect(article) : openArticle(article.id))}
        onDoubleClick={onSelect ? () => openArticle(article.id) : undefined}
      >
        <td>
          <button
            type="button"
            className="article-title-button"
            aria-pressed={onSelect ? isSelected : undefined}
            onClick={(e) => {
              e.stopPropagation();
              if (onSelect) onSelect(article);
              else openArticle(article.id);
            }}
            onDoubleClick={
              onSelect
                ? (e) => {
                    e.stopPropagation();
                    openArticle(article.id);
                  }
                : undefined
            }
          >
            <span
              className={`document-icon ${article.status === "published" ? "document-published" : ""}`}
            >
              <FileText size={17} strokeWidth={1.5} />
            </span>
            <span>
              <strong>{article.title}</strong>
              <small>
                {article.engine !== "ai" && (
                  <>
                    <span className="row-mode-badge">Dữ liệu mẫu</span>
                    <span className="metadata-dot">,</span>
                  </>
                )}
                {showKeyword && (
                  <>
                    {article.keyword}
                    <span className="metadata-dot">,</span>
                  </>
                )}
                {(article.sectionCount ?? article.content.length)
                  ? `${article.wordCount} từ`
                  : "Chưa có bản thảo"}
                {sched && (
                  <>
                    <span className="metadata-dot">,</span>
                    <span className="article-row-schedule-tag">
                      Lịch {formatCalendarShortDate(sched.plannedFor)} {sched.plannedTime}
                    </span>
                  </>
                )}
              </small>
            </span>
          </button>
        </td>
        <td data-label="Trạng thái">
          <span className="status-stack">
            <StatusTag status={article.status} article={article} />
            <WordPressTag article={article} />
          </span>
        </td>
        <td data-label="Việc cần làm">
          <span
            className={`verification-summary ${isFailed ? "text-error" : hasIssues ? "text-attention" : ""}`}
          >
            {verificationLabel(article)}
          </span>
        </td>
        {!compact && (
          <td className="date-cell" data-label="Cập nhật">
            <time dateTime={article.updatedAt} title={new Date(article.updatedAt).toLocaleString("vi-VN")}>
              {dateLabel(article.updatedAt)}, {timeLabel(article.updatedAt)}
            </time>
          </td>
        )}
        {hasRowMenu ? (
          <td className="article-delete-cell" onClick={(event) => event.stopPropagation()}>
            <button
              type="button"
              className={`icon-button article-settings-trigger${isMenuOpen ? " is-open" : ""}`}
              aria-label={`Tùy chọn bài viết: ${article.title}`}
              aria-haspopup="menu"
              aria-expanded={isMenuOpen}
              title="Cài đặt bài viết"
              onClick={(event) => toggleRowMenu(article, event.currentTarget)}
            >
              <Settings size={15} aria-hidden="true" />
            </button>
          </td>
        ) : (
          <td><ChevronRight size={15} className="row-arrow" /></td>
        )}
      </tr>
    );
  };

  const activeMenuArticle = openMenu?.article;
  const activeMenuRunning = activeMenuArticle ? isRunning(activeMenuArticle.status) : false;
  const activeMenuSchedule = activeMenuArticle ? scheduleInfoFor(activeMenuArticle) : undefined;

  return (
    <div
      className={`table-scroll article-list-table ${compact ? "article-list-table-compact" : ""}`}
    >
      <table className={`article-table ${compact ? "table-compact" : ""}`}>
        <thead>
          <tr>
            <th>Bài viết</th>
            <th>Trạng thái</th>
            <th>Kiểm chứng</th>
            {!compact && <th>Cập nhật</th>}
            <th className={hasRowMenu ? "article-delete-cell" : undefined}>
              <span className="sr-only">{hasRowMenu ? "Thao tác" : "Mở bài"}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((block) => {
            if (block.kind === "article") {
              return renderArticleRow(block.article);
            }
            const isCollapsed = collapsedCalendars.has(block.calendarId);
            const plan = block.plan;
            const activeSlots = plan
              ? plan.items.filter((item) => item.status !== "deleted")
              : [];
            const totalSlots = activeSlots.length || block.articles.length;
            const processedSlots = activeSlots.filter((item) =>
              ["review", "approved", "failed"].includes(item.status),
            ).length;
            const progressPct = totalSlots > 0 ? Math.round((processedSlots / totalSlots) * 100) : 0;
            const rangeKey = plan ? `${plan.startDate}:${plan.endDate}` : "";
            const hasDupRange = Boolean(rangeKey && (dateRangeCounts.get(rangeKey) ?? 0) > 1);
            const baseTitle = plan
              ? `Lịch ${formatCalendarShortDate(plan.startDate)} đến ${formatCalendarShortDate(plan.endDate)}`
              : "Bộ lịch nội dung";
            const title = hasDupRange ? `${baseTitle} (#${block.rangeSeq})` : baseTitle;
            const countLabel = plan
              ? `${block.articles.length}/${totalSlots}`
              : `${block.articles.length}`;

            return (
              <Fragment key={`cal-${block.calendarId}`}>
                <tr className={`article-calendar-group-row${isCollapsed ? " is-collapsed" : ""}`}>
                  <td colSpan={colSpan}>
                    <div className="article-calendar-group-bar">
                      <button
                        type="button"
                        className="article-calendar-group-toggle"
                        aria-expanded={!isCollapsed}
                        onClick={() => toggleCalendarGroup(block.calendarId)}
                      >
                        <ChevronDown
                          size={13}
                          className="article-calendar-group-chevron"
                          aria-hidden="true"
                        />
                        <CalendarDays
                          size={12}
                          className="article-calendar-group-icon"
                          aria-hidden="true"
                        />
                        <span className="article-calendar-group-title">{title}</span>
                        <span className="article-calendar-group-count">{countLabel}</span>
                        {plan?.status === "running" && (
                          <span className="article-calendar-group-running">
                            <Loader2 size={10} className="spin" aria-hidden="true" />
                            <span>Đang chạy</span>
                          </span>
                        )}
                      </button>
                      <div className="article-calendar-group-right">
                        {plan && (
                          <span
                            className="article-calendar-group-meter"
                            title={`Tiến độ lịch ${processedSlots}/${totalSlots} bài`}
                            aria-hidden="true"
                          >
                            <span style={{ width: `${progressPct}%` }} />
                          </span>
                        )}
                        {onOpenCalendarTab && (
                          <button
                            type="button"
                            className="article-calendar-group-link"
                            onClick={onOpenCalendarTab}
                          >
                            Xem lịch
                          </button>
                        )}
                      </div>
                    </div>
                  </td>
                </tr>
                {!isCollapsed &&
                  block.articles.map((article, idx) =>
                    renderArticleRow(
                      article,
                      idx === block.articles.length - 1
                        ? "is-calendar-member is-calendar-member-last"
                        : "is-calendar-member",
                    ),
                  )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
      {openMenu && activeMenuArticle && createPortal(
        <div
          ref={menuRef}
          role="menu"
          aria-label={`Tùy chọn cho ${activeMenuArticle.title}`}
          className={`article-row-menu${openMenu.openUp ? " is-up" : ""}`}
          style={{ top: `${openMenu.top}px`, left: `${openMenu.left}px` }}
        >
          {onSchedule && !activeMenuArticle.archivedAt && (
            <button
              type="button"
              role="menuitem"
              className="article-row-menu-item"
              disabled={actionDisabled}
              onClick={() => {
                const target = activeMenuArticle;
                setOpenMenu(null);
                onSchedule(target);
              }}
            >
              <CalendarDays size={14} aria-hidden="true" />
              <span className="article-row-menu-label">Lịch đăng bài</span>
              {activeMenuSchedule && (
                <small className="article-row-menu-meta">
                  {formatCalendarShortDate(activeMenuSchedule.plannedFor)} {activeMenuSchedule.plannedTime}
                </small>
              )}
            </button>
          )}
          {!activeMenuArticle.archivedAt && onArchive && (
            <button
              type="button"
              role="menuitem"
              className="article-row-menu-item"
              disabled={actionDisabled || activeMenuRunning}
              title={activeMenuRunning ? "Chờ bài xử lý xong trước khi lưu trữ" : undefined}
              onClick={() => {
                const target = activeMenuArticle;
                setOpenMenu(null);
                onArchive(target);
              }}
            >
              <Archive size={14} aria-hidden="true" />
              <span className="article-row-menu-label">Lưu trữ</span>
            </button>
          )}
          {activeMenuArticle.archivedAt && onUnarchive && (
            <button
              type="button"
              role="menuitem"
              className="article-row-menu-item"
              disabled={actionDisabled}
              onClick={() => {
                const target = activeMenuArticle;
                setOpenMenu(null);
                onUnarchive(target);
              }}
            >
              <ArchiveRestore size={14} aria-hidden="true" />
              <span className="article-row-menu-label">Bỏ lưu trữ</span>
            </button>
          )}
          {onDelete && (
            <>
              {(onSchedule || onArchive || onUnarchive) && (
                <div className="article-row-menu-sep" role="separator" />
              )}
              <button
                type="button"
                role="menuitem"
                className="article-row-menu-item is-danger"
                disabled={deleteDisabled || activeMenuRunning}
                title={activeMenuRunning ? "Chờ bài xử lý xong trước khi xóa" : undefined}
                onClick={() => {
                  const target = activeMenuArticle;
                  setOpenMenu(null);
                  onDelete(target);
                }}
              >
                <Trash2 size={14} aria-hidden="true" />
                <span className="article-row-menu-label">Xóa bài viết</span>
              </button>
            </>
          )}
        </div>,
        document.body,
      )}
    </div>
  );
}
export function DownloadButton({ article }: { article: Article }) {
  return (
    <a
      className="button button-secondary download-button"
      aria-label="Xuất Markdown"
      title="Xuất Markdown"
      href={`/api/articles/${article.id}/export`}
      download
    >
      <ArrowDownToLine size={15} />
      <span>Xuất Markdown</span>
    </a>
  );
}
export function DoneLabel({ children }: { children: ReactNode }) {
  return (
    <span className="done-label">
      <Check size={13} />
      {children}
    </span>
  );
}
export function TextLink({
  children,
  onClick,
}: {
  children: ReactNode;
  onClick: () => void;
}) {
  return (
    <button className="text-link" onClick={onClick}>
      {children}
      <ArrowRight size={14} />
    </button>
  );
}
