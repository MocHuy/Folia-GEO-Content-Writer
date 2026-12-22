"""The article view derives approval availability from server-owned checks."""

from ..agent.content import approval_current, can_approve, evidence_hash, units
from ..agent.workflow import log
from backend.core.workflow_failures import workflow_failure_message


def revoke_stale_approval(article):
    if article["status"] != "published" or approval_current(article):
        return False
    article["status"] = "review"
    article["approval"] = None
    log(article, "approval-invalidated", "Duyệt cũ mất hiệu lực.", "warning")
    return True


PUBLISH_ACTIONS = {'publish', 'update', 'slug', 'delete'}


def wordpress_publication(article, jobs, brand):
    """Latest confirmed WordPress outcome for the list label, kept apart from editorial status.

    Only a `succeeded` job whose stored result says `publish` counts. A later confirmed
    trash removes the label. `current` tells if the saved revision is the one that was sent.
    """
    latest = None
    for job in jobs or []:
        payload = job.get('payload') or {}
        if job.get('state') == 'succeeded' and payload.get('action') in PUBLISH_ACTIONS:
            latest = job
    result = (latest or {}).get('result')
    if not isinstance(result, dict) or result.get('status') != 'publish':
        return None
    from ..storage.publication_repository import revision_data
    sent = latest['payload'].get('revisionId')
    return {'current': bool(sent) and sent == revision_data(article, brand)['revisionId'],
            'url': result.get('url'), 'remoteId': result.get('remoteId'), 'jobId': latest['id']}


def article_view(article, live_activity=None):
    from ..domains.knowledge.factcheck_policy import completed_factcheck_round, MAX_FACTCHECK_ROUNDS
    revoke_stale_approval(article)
    current = approval_current(article)
    # Reword saved transport failures without rewriting article history.
    failure_message = (workflow_failure_message(article.get('lastFailure'))
                       if article['status'] == 'failed' else None)
    live_claims = None
    snapshot = (live_activity or {}).get('verificationSnapshot')
    if snapshot:
        effective = {**article, **{key: value for key, value in (live_activity or {}).get('researchSnapshot', {}).items()
                                 if key in {'evidenceSources', 'sourceIds'}}}
        preview = (live_activity or {}).get('preview')
        if article['status'] == 'writing' and preview:
            effective.update(content=preview['sections'], excerpt=preview.get('excerpt', article.get('excerpt', '')),
                             sourceIds=preview.get('sourceIds', article.get('sourceIds', [])))
        live_claims = []
        if snapshot['evidenceHash'] == evidence_hash(effective) and snapshot['sourceIds'] == effective.get('sourceIds', []):
            current_units = {unit['id']: unit for unit in units(effective)}
            headings = {unit['path']: unit for unit in snapshot['units'] if unit['category'] == 'heading'}
            matching = set()
            for unit in snapshot['units']:
                path = unit['path'].split('.')
                heading = headings.get('.'.join(path[:2]) + '.heading') if path[0] == 'content' else None
                if (current_units.get(unit['id']) == unit
                        and (heading is None or current_units.get(heading['id']) == heading)):
                    matching.add(unit['id'])
            live_claims = [claim for claim in snapshot['claims'] if claim.get('unitId') in matching]
        live_activity = {**live_activity, 'verificationSnapshot': {'claims': live_claims}}
    from ..agent.supervisor import supervisor_public_view
    sup_view = supervisor_public_view(article)
    return {
        **{key: value for key, value in article.items()
           if key not in {'writerTrace', 'writerContext', 'writerHistory', 'editorialRequest', 'researchCheckpoint', 'writerCheckpoint', 'domainRetryCheckpoint', 'verificationCache', 'repairCitationBindings', 'supervisor', 'supervisorGuidance', 'lastCitationRepairKey', 'outlineRepairRequest', 'outlineRepairedBySupervisor'}},
        **({'supervisor': sup_view} if sup_view is not None else {}),
        **{key: value for key, value in (live_activity or {}).get('researchSnapshot', {}).items()
           if key in {'articleSources', 'researchResult', 'evidenceSources', 'sourceIds'}},
        **({'lastError': failure_message} if failure_message else {}),
        **({'claims': live_claims} if live_claims is not None else {}),
        **({'editorialRequest': {'kind': article['editorialRequest']['kind']}}
           if article.get('editorialRequest') else {}),
        **({'pendingOutline': article['editorialRequest']['outline']}
           if article['status'] == 'writing' and (article.get('editorialRequest') or {}).get('kind') == 'outline'
           else {}),
        "activeActivity": live_activity,
        "factcheckExhausted": completed_factcheck_round(article) >= MAX_FACTCHECK_ROUNDS,
        "approvalCurrent": current,
        "approvalReasons": []
        if article["status"] == "published" and current
        else can_approve(article),
    }


def _claim_summary(claims):
    from ..agent.supervisor import is_valid_supervisor_accepted_claim
    items = claims or []
    total = len(items)
    supported = sum(1 for c in items if c.get("checked") and c.get("verdict") == "supported")
    accepted = sum(
        1 for c in items
        if c.get("checked") and c.get("verdict") != "supported" and is_valid_supervisor_accepted_claim(c, items)
    )
    contradicted = sum(1 for c in items if c.get("checked") and c.get("verdict") == "contradicted")
    unverifiable = max(0, total - supported - accepted - contradicted)
    return {
        "total": total,
        "supported": supported,
        "accepted": accepted,
        "unverifiable": unverifiable,
        "contradicted": contradicted,
    }


def _compact_live_activity(live_activity):
    if not isinstance(live_activity, dict):
        return None
    compact = {
        key: live_activity[key]
        for key in ("node", "message", "at", "location", "runningNodes", "supervisorState", "stopRequested")
        if key in live_activity
    }
    return compact or None


def article_summary_view(article, live_activity=None):
    """Lightweight article representation (<2 KB) for /api/workspace overview lists."""
    from ..domains.knowledge.factcheck_policy import completed_factcheck_round, MAX_FACTCHECK_ROUNDS
    from ..agent.supervisor import supervisor_public_view

    revoke_stale_approval(article)
    current = approval_current(article)
    failure_message = (
        workflow_failure_message(article.get("lastFailure"))
        if article["status"] == "failed"
        else None
    )
    verification = article.get("verification")
    compact_verification = (
        {
            k: verification[k]
            for k in ("id", "mode", "complete", "contentVersion", "contentHash", "round", "at")
            if k in verification
        }
        if isinstance(verification, dict)
        else None
    )
    consent = article.get("researchConsent")
    compact_consent = (
        {"id": consent.get("id"), "status": consent.get("status")}
        if isinstance(consent, dict)
        else None
    )
    proposal = article.get("refreshProposal")
    compact_proposal = (
        {
            k: proposal[k]
            for k in ("id", "status", "requiresWriter", "createdAt", "updatedAt")
            if k in proposal
        }
        if isinstance(proposal, dict)
        else None
    )
    sup_view = supervisor_public_view(article)
    claims = article.get("claims") or []
    summary = {
        "id": article["id"],
        "title": article.get("title", ""),
        "requestedTopic": article.get("requestedTopic", ""),
        "keyword": article.get("keyword", ""),
        "intent": article.get("intent", "informational"),
        "engine": article.get("engine", "demo"),
        "model": article.get("model"),
        "status": article.get("status", "draft"),
        "score": article.get("score"),
        "excerpt": (article.get("excerpt") or "")[:320],
        "wordCount": article.get("wordCount", 0),
        "createdAt": article.get("createdAt"),
        "updatedAt": article.get("updatedAt"),
        "author": article.get("author", "Bạn"),
        "aiDisclosure": bool(article.get("aiDisclosure", True)),
        "progress": article.get("progress", 0),
        "stageIndex": article.get("stageIndex", 0),
        "contentVersion": article.get("contentVersion", 0),
        "contentHash": article.get("contentHash"),
        "sourceIds": list(article.get("sourceIds") or []),
        "content": [],
        "claims": [],
        "trace": [],
        "sectionCount": len(article.get("content") or []),
        "claimSummary": _claim_summary(claims),
        "traceCount": len(article.get("trace") or []),
        "summaryOnly": True,
        "validationIssues": list(article.get("validationIssues") or []),
        "activeActivity": _compact_live_activity(live_activity),
        "factcheckExhausted": completed_factcheck_round(article) >= MAX_FACTCHECK_ROUNDS,
        "approvalCurrent": current,
        "approvalReasons": []
        if article["status"] == "published" and current
        else can_approve(article),
    }
    for optional_key in (
        "createdBy",
        "lastEditedBy",
        "archivedAt",
        "archivedBy",
        "n5SubmissionId",
        "n5ApprovalId",
        "assignment",
        "calendarId",
        "calendarTopicId",
        "scheduledPublish",
        "lastFailure",
        "activityId",
        "researchMode",
        "writerContractVersion",
        "queuePosition",
    ):
        if optional_key in article and article[optional_key] is not None:
            summary[optional_key] = article[optional_key]
    if failure_message:
        summary["lastError"] = failure_message
    elif article.get("lastError"):
        summary["lastError"] = article["lastError"]
    if compact_verification is not None:
        summary["verification"] = compact_verification
    if compact_consent is not None:
        summary["researchConsent"] = compact_consent
    if compact_proposal is not None:
        summary["refreshProposal"] = compact_proposal
    if sup_view is not None:
        summary["supervisor"] = sup_view
    summary["summaryBaseline"] = {
        "status": summary["status"],
        "stageIndex": summary.get("stageIndex", 0),
        "progress": summary.get("progress", 0),
        "engine": summary.get("engine", "demo"),
        "lastError": summary.get("lastError"),
        "lastFailureCode": (summary.get("lastFailure") or {}).get("code"),
        "supervisorState": (sup_view or {}).get("state"),
        "activeMessage": (summary.get("activeActivity") or {}).get("message"),
        "approvalReasonsCount": len(summary.get("approvalReasons") or []),
    }
    return summary


def source_summary_view(source):
    """Lightweight source metadata view for /api/workspace summary responses."""
    chunks = source.get("chunks") or []
    content = source.get("content") or ""
    out = {
        k: v
        for k, v in source.items()
        if k not in {"chunks", "content", "rawHtml"}
    }
    out["content"] = content[:360]
    out["chunks"] = []
    out["chunkCount"] = len(chunks)
    out["summaryOnly"] = True
    return out


def article_progress_view(
    article,
    live_activity=None,
    *,
    after_trace_id=None,
    known_content_version=None,
    known_content_hash=None,
):
    """Compact progress delta for an opened article while it is running."""
    from ..domains.knowledge.factcheck_policy import completed_factcheck_round, MAX_FACTCHECK_ROUNDS
    from ..agent.supervisor import supervisor_public_view

    current = approval_current(article)
    failure_message = (
        workflow_failure_message(article.get("lastFailure"))
        if article["status"] == "failed"
        else None
    )
    trace = article.get("trace") or []
    trace_delta = []
    if after_trace_id:
        idx = next((i for i in range(len(trace) - 1, -1, -1) if trace[i].get("id") == after_trace_id), None)
        trace_delta = trace[idx + 1 :] if idx is not None else trace[-20:]
    else:
        trace_delta = trace[-20:]

    cur_ver = article.get("contentVersion", 0)
    cur_hash = article.get("contentHash")
    content_changed = False
    if known_content_version is not None and known_content_version != cur_ver:
        content_changed = True
    if known_content_hash and cur_hash and known_content_hash != cur_hash:
        content_changed = True

    sup_view = supervisor_public_view(article)
    return {
        "id": article["id"],
        "status": article.get("status", "draft"),
        "stageIndex": article.get("stageIndex", 0),
        "progress": article.get("progress", 0),
        "updatedAt": article.get("updatedAt"),
        "activityId": article.get("activityId"),
        "contentVersion": cur_ver,
        "contentHash": cur_hash,
        "contentChanged": content_changed,
        "wordCount": article.get("wordCount", 0),
        "sectionCount": len(article.get("content") or []),
        "claimSummary": _claim_summary(article.get("claims") or []),
        "lastError": failure_message or article.get("lastError"),
        "lastFailure": article.get("lastFailure"),
        "supervisor": sup_view,
        "researchConsent": article.get("researchConsent"),
        "activeActivity": live_activity,
        "traceDelta": trace_delta,
        "traceTotal": len(trace),
        "queuePosition": article.get("queuePosition"),
        "factcheckExhausted": completed_factcheck_round(article) >= MAX_FACTCHECK_ROUNDS,
        "approvalCurrent": current,
        "approvalReasons": []
        if article["status"] == "published" and current
        else can_approve(article),
    }
