import type { Article } from "../../types";

export function readyToReview(article: Article) {
  return (
    article.status === "review" &&
    article.aiDisclosure &&
    article.verification?.complete === true &&
    article.verification.contentVersion === article.contentVersion &&
    article.verification.contentHash === article.contentHash &&
    article.claims.length > 0 &&
    article.claims.every(
      (claim) => claim.checked && claim.verdict === "supported",
    ) &&
    !article.validationIssues?.length &&
    Array.isArray(article.approvalReasons) &&
    article.approvalReasons.length === 0
  );
}

export function needsAttention(article: Article) {
  return (
    (article.status === "review" && !readyToReview(article)) ||
    ["rejected", "failed", "paused_by_budget", "failed_budget"].includes(article.status) ||
    (article.status === "published" && !article.approvalCurrent)
  );
}

export function articleStateLabel(article: Article) {
  if (article.status === 'failed' && article.lastFailure?.code === 'user_stopped')
    return 'Đã dừng nghiên cứu';
  if (article.status === 'failed' && article.lastFailure &&
      (article.lastFailure.code === 'connection' || article.lastFailure.code.startsWith('timeout')))
    return 'Tạm dừng, chờ thử lại';
  if (article.status === "review")
    return readyToReview(article) ? "Sẵn sàng duyệt" : "Cần xử lý";
  if (article.status === "published" && !article.approvalCurrent)
    return "Cần kiểm tra lại";
  return null;
}
