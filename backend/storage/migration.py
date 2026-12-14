"""Upgrade old workspace data without reusing approvals from old hashes."""

import copy

from ..agent.content import approve, invalidate, touch
from ..agent.retrieval import corpus, snapshot, source_data, inspect_text
from ..agent.workflow import log
from backend.core.fixtures import TEMPLATE, ground_demo


def migrate_workspace(state, existing):
    version = state.get("schemaVersion")
    if version == 1:
        if "đồi mây" in state["brand"]["name"].lower():
            state["brand"] = copy.deepcopy(TEMPLATE["brand"])
        template_ids = {source["id"] for source in TEMPLATE["sources"]}
        state["sources"] = copy.deepcopy(TEMPLATE["sources"]) + [
            source for source in state.get("sources", [])
            if source["id"] not in template_ids
        ]
    state["sources"] = corpus(state["sources"], state["brand"])
    for article in state["articles"]:
        article.setdefault("trace", [])
        article.setdefault("claims", [])
        article["evidenceSources"] = [
            # A retrieved web source contains selected chunks from an immutable
            # page snapshot. Rechunking its excerpt would change IDs on restart.
            {**source_data(source), 'snapshotId': source['snapshotId'],
             'chunks': copy.deepcopy(source['chunks']), 'security': inspect_text(source['content'])}
            if version == 3 and source.get('origin') == 'web' and source.get('snapshotId') and isinstance(source.get('chunks'), list)
            else snapshot(source) for source in article.get("evidenceSources", [])
        ]
        if version == 3:
            continue
        published = article["status"] == "published"
        invalidate(article)
        touch(article)
        if not existing and article.get("engine") != "ai":
            ground_demo(article)
            if published:
                approve(article, "seed-demo-fixture")
        else:
            for claim in article["claims"]:
                claim.update(
                    checked=False,
                    verdict="unverifiable",
                    sourceId=None,
                    quote="",
                    evidenceIds=[],
                    evidence=[],
                )
            if published:
                article["status"] = "review"
            log(
                article,
                "migration",
                "Backend Python: báo cáo/duyệt cũ mất hiệu lực; kiểm lại trước khi duyệt.",
                "warning",
            )
    state["schemaVersion"] = 3
    return state
