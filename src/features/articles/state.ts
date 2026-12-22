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

export function readyToSubmit(article: Article) {
  return readyToReview(article) && !waitingForReview(article);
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
  if (article.status === "review")
    return readyToReview(article) ? "Sẵn sàng duyệt" : "Cần xử lý";
  if (article.status === "published" && !article.approvalCurrent)
    return "Cần kiểm tra lại";
  return null;
}
