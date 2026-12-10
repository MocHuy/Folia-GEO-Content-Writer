"""The article view derives approval availability from server-owned checks."""

from ..agent.content import approval_current, can_approve
from ..agent.workflow import log
from ..workflow_failures import workflow_failure_message


def revoke_stale_approval(article):
    if article["status"] != "published" or approval_current(article):
        return False
    article["status"] = "review"
    article["approval"] = None
    log(article, "approval-invalidated", "Duyệt cũ mất hiệu lực.", "warning")
    return True


def article_view(article, live_activity=None):
    revoke_stale_approval(article)
    current = approval_current(article)
    # Reword saved transport failures without rewriting article history.
    failure_message = (workflow_failure_message(article.get('lastFailure'))
                       if article['status'] == 'failed' else None)
    return {
        **{key: value for key, value in article.items()
           if key not in {'writerTrace', 'writerContext', 'writerHistory', 'editorialRequest', 'researchCheckpoint', 'writerCheckpoint', 'domainRetryCheckpoint', 'verificationCache'}},
        **{key: value for key, value in (live_activity or {}).get('researchSnapshot', {}).items()
           if key in {'articleSources', 'researchResult', 'evidenceSources', 'sourceIds'}},
        **({'lastError': failure_message} if failure_message else {}),
        **({'editorialRequest': {'kind': article['editorialRequest']['kind']}}
           if article.get('editorialRequest') else {}),
        **({'pendingOutline': article['editorialRequest']['outline']}
           if article['status'] == 'writing' and (article.get('editorialRequest') or {}).get('kind') == 'outline'
           else {}),
        "activeActivity": live_activity,
        "approvalCurrent": current,
        "approvalReasons": []
        if article["status"] == "published" and current
        else can_approve(article),
    }
