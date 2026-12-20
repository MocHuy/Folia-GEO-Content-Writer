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
