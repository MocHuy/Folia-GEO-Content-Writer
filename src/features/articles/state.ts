import type { Article, Claim } from "../../types";

export function isClaimResolved(claim: Claim) {
  return claim.checked === true && (claim.verdict === "supported" || Boolean(claim.supervisorAccepted));
}

export function readyToReview(article: Article) {
  const claimsOk = article.summaryOnly && article.claimSummary
    ? article.claimSummary.total > 0 &&
      article.claimSummary.supported + (article.claimSummary.accepted ?? 0) === article.claimSummary.total
    : article.claims.length > 0 && article.claims.every(isClaimResolved);
  return (
    article.status === "review" &&
    article.aiDisclosure &&
    article.verification?.complete === true &&
    article.verification.contentVersion === article.contentVersion &&
    article.verification.contentHash === article.contentHash &&
    claimsOk &&
    !article.validationIssues?.length &&
    Array.isArray(article.approvalReasons) &&
    article.approvalReasons.length === 0
  );
}

export function needsAttention(article: Article) {
  if (waitingForReview(article)) return false;
  return (
    (article.status === "review" && !readyToReview(article)) ||
    (article.status === 'published' && article.refreshProposal?.status === 'pending' && article.refreshProposal.requiresWriter) ||
    ["rejected", "failed", "paused_by_budget", "failed_budget"].includes(article.status) ||
    (article.status === "published" && !article.approvalCurrent)
  );
}

export function waitingForReview(article: Article) {
  return waitingForRefreshReview(article) || Boolean(readyToReview(article) && article.n5SubmissionId && !article.n5ApprovalId);
}

export function waitingForRefreshReview(article: Article) {
  const proposal = article.refreshProposal;
  return article.status === 'published' && proposal?.status === 'pending' && !proposal.requiresWriter;
}

export function isContentApproved(article: Article) {
  return Boolean(readyToReview(article) && article.n5ApprovalId);
}

export function readyToSubmit(article: Article) {
  return readyToReview(article) && !waitingForReview(article) && !article.n5ApprovalId;
}

export type ArticleGroup = "drafting" | "approval" | "issues" | "refresh" | "published" | "wordpress" | "calendar";

export function isArticleRunning(status: Article["status"]): boolean {
  return ["researching", "writing", "checking"].includes(status);
}

export function isArticleFailed(article: Article): boolean {
  return ["failed", "paused_by_budget", "failed_budget"].includes(article.status);
}

export function isArticleNeedsRefresh(article: Article): boolean {
  return (
    waitingForRefreshReview(article) ||
    (article.status === "published" &&
      (!article.approvalCurrent ||
        (article.refreshProposal?.status === "pending" && Boolean(article.refreshProposal.requiresWriter))))
  );
}

export function isArticleNeedsEvidence(article: Article): boolean {
  return article.status === "review" && !readyToReview(article);
}

export function isArticleCleanPublished(article: Article): boolean {
  return (article.status === "published" && !isArticleNeedsRefresh(article)) || isContentApproved(article);
}

export function isArticleArchived(article: Article): boolean {
  return Boolean(article.archivedAt);
}

export function articleGroup(article: Article): Exclude<ArticleGroup, "calendar"> {
  if (article.status === "draft" || isArticleRunning(article.status)) return "drafting";
  if (
    readyToSubmit(article) ||
    (waitingForReview(article) && !waitingForRefreshReview(article))
  ) {
    return "approval";
  }
  if (isArticleNeedsRefresh(article)) return "refresh";
  if (isArticleCleanPublished(article) && article.wordpressPublication?.current) return "wordpress";
  if (isArticleCleanPublished(article)) return "published";
  return "issues";
}

export function articleGroupForFilter(filter: string): ArticleGroup | null {
  if (filter === "group_calendar") return "calendar";
  if (["group_drafting", "running", "draft"].includes(filter)) return "drafting";
  if (["group_approval", "ready", "submitted"].includes(filter)) return "approval";
  if (["group_issues", "attention", "needs_evidence", "rejected", "failed"].includes(filter)) return "issues";
  if (filter === "review") return "refresh";
  if (filter === "published") return "published";
  if (filter === "wordpress") return "wordpress";
  return null;
}

export function wordpressLabel(article: Article) {
  const published = article.wordpressPublication;
  if (!published) return null;
  return published.current ? "Đã đăng WordPress" : "Bản trước đã đăng WordPress";
}

export function articleStateLabel(article: Article) {
  if (["researching", "writing", "checking"].includes(article.status) && article.queuePosition && article.queuePosition > 0)
    return `Chờ lượt #${article.queuePosition}`;
  if (waitingForReview(article)) return article.status === 'published' ? 'Chờ duyệt làm mới' : 'Chờ duyệt';
  if (article.status === 'failed' && article.lastFailure?.code === 'user_stopped')
    return 'Đã dừng';
  if (article.status === 'failed' && article.lastFailure &&
      (article.lastFailure.code === 'connection' || article.lastFailure.code.startsWith('timeout')))
    return 'Tạm dừng, chờ thử lại';
  if (article.status === "review") {
    if (isContentApproved(article)) return "Đã duyệt";
    return readyToReview(article) ? "Sẵn sàng duyệt" : "Cần xử lý";
  }
  if (article.status === "published" && !article.approvalCurrent)
    return "Cần kiểm tra lại";
  return null;
}

export type ArticleNotificationTone = "attention" | "error" | "ready" | "review";

export interface ArticleNotificationItem {
  article: Article;
  label: string;
  reason: string;
  tone: ArticleNotificationTone;
}

export function articleNotificationLabel(article: Article): string {
  if (waitingForRefreshReview(article)) return "Chờ duyệt làm mới";
  if (waitingForReview(article)) return "Bài đã gửi duyệt";
  if (readyToSubmit(article)) return "Sẵn sàng duyệt";
  return "Bài cần xử lý";
}

export function articleNotificationTone(article: Article): ArticleNotificationTone {
  if (waitingForReview(article)) return "review";
  if (readyToSubmit(article)) return "ready";
  if (["failed", "rejected", "paused_by_budget", "failed_budget"].includes(article.status)) {
    return "error";
  }
  return "attention";
}

export function articleNotificationReason(article: Article): string {
  if (waitingForReview(article)) {
    return article.status === "published"
      ? "Đề xuất làm mới đang chờ người duyệt quyết định"
      : "Bài đã gửi, đang chờ người duyệt quyết định";
  }
  if (article.status === "failed") {
    if (article.lastFailure?.code === "user_stopped") return "Bài đã dừng theo yêu cầu";
    return `Lỗi xử lý: ${article.lastError || "Gián đoạn ở bước chạy"}`;
  }
  if (article.status === "paused_by_budget" || article.status === "failed_budget") {
    return "Tạm dừng do hết hạn mức lượt chạy";
  }
  if (article.status === "rejected") return "Được yêu cầu sửa đổi nội dung";
  if (article.status === "published" && !article.approvalCurrent) {
    return "Cần kiểm tra lại do hồ sơ hoặc nguồn thay đổi";
  }
  const unresolved = article.summaryOnly && article.claimSummary
    ? article.claimSummary.unverifiable + article.claimSummary.contradicted
    : article.claims.filter((claim) => !isClaimResolved(claim)).length;
  if (unresolved > 0) return `${unresolved} câu cần đối chiếu bằng chứng`;
  if (readyToReview(article)) return "Bản thảo đã kiểm tra đủ điều kiện, sẵn sàng duyệt";
  return "Cần xem lại báo cáo kiểm chứng";
}

export function actionableArticles(articles: Article[], role?: string): ArticleNotificationItem[] {
  const active = articles.filter((article) => !article.archivedAt);
  if (!active.length || role === "admin") return [];
  const relevant = role === "reviewer"
    ? active.filter(waitingForReview)
    : active.filter((article) => waitingForReview(article) || needsAttention(article) || readyToSubmit(article));
  const priority = (article: Article) => {
    if (waitingForReview(article)) return 0;
    if (needsAttention(article)) return 1;
    return 2;
  };
  return [...relevant]
    .sort((a, b) => priority(a) - priority(b) || b.updatedAt.localeCompare(a.updatedAt))
    .map((article) => ({
      article,
      label: articleNotificationLabel(article),
      reason: articleNotificationReason(article),
      tone: articleNotificationTone(article),
    }));
}
