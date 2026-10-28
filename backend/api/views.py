"""The article view derives approval availability from server-owned checks."""

from ..agent.content import approval_current, can_approve
from ..agent.workflow import log


def revoke_stale_approval(article):
    if article["status"] != "published" or approval_current(article):
        return False
    article["status"] = "review"
    article["approval"] = None
    log(article, "approval-invalidated", "Duyệt cũ mất hiệu lực.", "warning")
    return True


def article_view(article):
    revoke_stale_approval(article)
    current = approval_current(article)
    return {
        **article,
        "approvalCurrent": current,
        "approvalReasons": []
        if article["status"] == "published" and current
        else can_approve(article),
    }
