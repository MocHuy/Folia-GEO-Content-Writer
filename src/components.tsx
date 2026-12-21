import * as Dialog from "@radix-ui/react-dialog";
import { useEffect, useRef, type ReactNode } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  Check,
  ChevronRight,
  FileText,
  Loader2,
  Trash2,
  X,
} from "lucide-react";
import type { Article, Status } from "./types";
import { articleStateLabel, wordpressLabel } from "./features/articles/state";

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
    : article.claims.filter(
        (claim) => !claim.checked || claim.verdict !== "supported",
      ).length;
  if (unresolved) return `${unresolved} câu cần đối chiếu bằng chứng`;
  if (article.approvalReasons?.length) return "Cần kiểm tra lại điều kiện duyệt";
  if (!totalClaims) return "Chưa có khẳng định";
  return article.engine === "ai" ? "Đã kiểm, sẵn sàng xem báo cáo" : "Báo cáo mẫu hợp lệ";
}

export function ArticleTable({
  articles,
  openArticle,
  selectedId,
  onSelect,
  onDelete,
  deleteDisabled = false,
  compact = false,
}: {
  articles: Article[];
  openArticle: (id: string) => void;
  selectedId?: string;
  onSelect?: (article: Article) => void;
  onDelete?: (article: Article) => void;
  deleteDisabled?: boolean;
  compact?: boolean;
}) {
  if (!articles.length)
    return (
      <Empty title="Chưa có bài viết phù hợp">
        Thử từ khóa khác hoặc tạo bài viết.
      </Empty>
    );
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
            <th className={onDelete ? "article-delete-cell" : undefined}>
              <span className="sr-only">{onDelete ? "Thao tác" : "Mở bài"}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {articles.map((article) => {
            const showKeyword = article.keyword?.trim() &&
              article.keyword.trim().toLocaleLowerCase("vi-VN").normalize() !== article.title.trim().toLocaleLowerCase("vi-VN").normalize();
            const isFailed = article.status === "failed";
            const unresolvedCount = article.summaryOnly && article.claimSummary
              ? article.claimSummary.unverifiable + article.claimSummary.contradicted
              : article.claims.filter(
                  (claim) => !claim.checked || claim.verdict !== "supported",
                ).length;
            const hasIssues = unresolvedCount > 0;
            const isSelected = Boolean(onSelect && selectedId === article.id);
            return (
              <tr
                key={article.id}
                className={isSelected ? "is-selected" : undefined}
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
                        <span className="row-mode-badge">
                          {article.engine === "ai"
                            ? "Nội dung AI"
                            : "Dữ liệu mẫu"}
                        </span>
                        {showKeyword && <><span className="metadata-dot">,</span>{article.keyword}</>}
                        <span className="metadata-dot">,</span>
                        {(article.sectionCount ?? article.content.length)
                          ? `${article.wordCount} từ`
                          : "Chưa có bản thảo"}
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
                {onDelete ? (
                  <td className="article-delete-cell" onClick={(event) => event.stopPropagation()}>
                    <button
                      type="button"
                      className="icon-button article-delete-trigger"
                      aria-label={`Xóa bài viết: ${article.title}`}
                      title={isRunning(article.status) ? "Bài đang xử lý" : "Xóa bài viết"}
                      disabled={deleteDisabled || isRunning(article.status)}
                      onClick={() => onDelete(article)}
                    >
                      <Trash2 size={16} aria-hidden="true" />
                    </button>
                  </td>
                ) : (
                  <td><ChevronRight size={15} className="row-arrow" /></td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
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
