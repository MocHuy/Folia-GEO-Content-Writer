"""Deterministic, human-in-the-loop refresh pipeline for published articles.

The refresh domain deliberately does not call a model or the network.  It
analyses the source and brand metadata already present in the workspace and
returns a proposal.  A caller must explicitly approve that proposal before
the article is changed.  This keeps the approval boundary in the API while
making UC-08 testable with offline fixtures.
"""

import copy
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from uuid import uuid4

from ...agent.article_text import blocks
from ...shared.crypto_utils import clean, content_hash, evidence_hash, now


class RefreshDomainError(Exception):
    def __init__(self, message: str, code: str = "refresh_error"):
        super().__init__(message)
        self.message = message
        self.code = code


_CITATION_RE = re.compile(r"\s*\[\d+\]")
_NUMBER_RE = re.compile(r"\b\d[\d.,%°Cđ-]*\b")
_FORBIDDEN_REPLACEMENTS = (
    (re.compile(r"\btôi\b", re.IGNORECASE), "mình"),
    (re.compile(r"\bchúng tôi\b", re.IGNORECASE), "mình"),
    (re.compile(r"\bquý khách\b", re.IGNORECASE), "bạn"),
    (re.compile(r"\bquý vị\b", re.IGNORECASE), "bạn"),
)


def _parse_date(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _source_date(source):
    values = [source.get("publishedAt"), source.get("updatedAt"), source.get("fetchedAt")]
    for chunk in source.get("chunks", []):
        values.extend((chunk.get("publishedAt"), chunk.get("updatedAt"), chunk.get("fetchedAt")))
    dates = [date for value in values if (date := _parse_date(value))]
    return max(dates) if dates else None


def _source_is_broken(source):
    if source.get("fetchError") or source.get("error"):
        return True
    for key in ("linkStatus", "fetchStatus", "httpStatus"):
        value = source.get(key)
        if isinstance(value, int) and value >= 400:
            return True
        if isinstance(value, str) and value.lower() in {
            "broken", "dead", "error", "failed", "unreachable", "invalid", "404", "410",
        }:
            return True
    parsed = urlparse(source.get("originalUrl", ""))
    return bool(source.get("originalUrl")) and parsed.scheme not in {"http", "https"}


def _location_source_ids(article, location):
    ids = []
    for citation in article.get("citations", []):
        if citation.get("location") == location and citation.get("sourceId"):
            ids.append(citation["sourceId"])
    if not ids:
        ids.extend(article.get("sourceIds", []))
    return list(dict.fromkeys(ids))


def _evidence(sources, source_ids):
    result = []
    by_id = {source.get("id"): source for source in sources}
    for source_id in source_ids:
        source = by_id.get(source_id)
        if not source:
            continue
        for chunk in source.get("chunks", []):
            if chunk.get("security", {}).get("suspicious"):
                continue
            result.append({
                "sourceId": source_id,
                "chunkId": chunk.get("id"),
                "quote": clean(chunk.get("quote", ""))[:800],
                "title": source.get("title", ""),
                "url": source.get("originalUrl", ""),
            })
            break
    return result


def _prompt_texts(requested_prompts):
    if not isinstance(requested_prompts, list):
        return []
    return [p.get("text", "").strip() for p in requested_prompts
            if isinstance(p, dict) and isinstance(p.get("text"), str) and p["text"].strip()]


def _contains(text, phrase):
    return bool(phrase) and phrase.casefold() in text.casefold()


def _replace_voice(text, forbidden):
    result = text
    for phrase in forbidden:
        if not phrase:
            continue
        result = re.sub(re.escape(phrase), "", result, flags=re.IGNORECASE)
    for pattern, replacement in _FORBIDDEN_REPLACEMENTS:
        result = pattern.sub(replacement, result)
    return re.sub(r"\s{2,}", " ", result).strip()


def _changed_blocks(changes):
    return {change["location"] for change in changes if change.get("location") not in {None, "article"}}


def _patch_for_findings(text, findings):
    categories = {finding["category"] for finding in findings}
    if "prompt_gap" in categories:
        return None
    result = text
    if "brand_voice" in categories:
        result = _replace_voice(result, [f.get("term", "") for f in findings])
    if "stale_claim" in categories:
        # Never invent a replacement number.  A patch removes the unsupported
        # claim and leaves an explicit sentence for the writer to replace.
        result = _NUMBER_RE.sub("thông tin định lượng cần cập nhật", result)
    if "broken_link" in categories:
        result = _CITATION_RE.sub("", result)
    return result.strip() or "Đoạn này cần được cập nhật trước khi xuất bản lại."


def _finding(category, location, before, reason, source_ids, sources, **extra):
    return {
        "id": f"finding-{uuid4().hex[:10]}",
        "category": category,
        "location": location,
        "before": before,
        "reason": reason,
        "evidence": _evidence(sources, source_ids),
        **extra,
    }


def build_refresh_proposal(article, sources, brand, *, requested_prompts=None,
                           max_age_months=12, as_of=None):
    """Analyse a published article and return an immutable refresh proposal."""
    if article.get("status") != "published":
        raise RefreshDomainError("Chỉ có thể làm mới bài đã xuất bản.", "not_published")

    as_of_date = _parse_date(as_of) if isinstance(as_of, str) else as_of
    as_of_date = as_of_date or datetime.now(timezone.utc)
    cutoff = as_of_date - timedelta(days=max_age_months * 30)
    source_by_id = {source.get("id"): source for source in sources}
    article_blocks = dict(blocks(article))
    full_text = "\n".join(article_blocks.values())
    findings = []

    if not sources:
        findings.append(_finding(
            "source_gap", "article", "",
            "Chưa có nguồn web an toàn để kiểm chứng dữ liệu mới; cần bổ sung nguồn trước khi rewrite.",
            [], sources,
        ))

    for location, value in article_blocks.items():
        source_ids = _location_source_ids(article, location)
        related = [source_by_id[source_id] for source_id in source_ids if source_id in source_by_id]
        stale_sources = [source for source in related if (date := _source_date(source)) and date < cutoff]
        if _NUMBER_RE.search(clean(value)) and stale_sources:
            findings.append(_finding(
                "stale_claim", location, value,
                f"Số liệu trong đoạn đã cũ hơn {max_age_months} tháng; không tự bịa số mới.",
                [source.get("id") for source in stale_sources], sources,
            ))
        broken_sources = [source for source in related if _source_is_broken(source)]
        if broken_sources:
            findings.append(_finding(
                "broken_link", location, value,
                "Nguồn được trích dẫn có trạng thái liên kết lỗi; cần thay nguồn trước khi xuất bản.",
                [source.get("id") for source in broken_sources], sources,
            ))

    prompts = _prompt_texts(requested_prompts)
    for prompt in prompts:
        if not _contains(full_text, prompt):
            findings.append(_finding(
                "prompt_gap", "article", "", f"Bản hiện tại chưa bao phủ prompt mới: {prompt}.",
                [], sources, prompt=prompt,
            ))

    forbidden = []
    raw_forbidden = brand.get("forbidden", "") if isinstance(brand, dict) else ""
    if isinstance(raw_forbidden, str):
        forbidden = [item.strip() for item in re.split(r"[,;\n|]", raw_forbidden) if item.strip()]
    for location, value in article_blocks.items():
        terms = [term for term in forbidden if _contains(value, term)]
        if terms:
            findings.append(_finding(
                "brand_voice", location, value,
                "Đoạn chứa từ/cụm từ bị cấm trong hồ sơ thương hiệu.",
                [], sources, terms=terms, term=terms[0],
            ))

    changes = []
    by_location = {}
    for item in findings:
        if item["location"] == "article":
            continue
        by_location.setdefault(item["location"], []).append(item)
    for location, location_findings in by_location.items():
        before = article_blocks.get(location, "")
        after = _patch_for_findings(before, location_findings)
        if after is not None and after != before:
            changes.append({
                "id": f"change-{uuid4().hex[:10]}",
                "location": location,
                "before": before,
                "after": after,
                "reason": " ".join(dict.fromkeys(item["reason"] for item in location_findings)),
                "categories": list(dict.fromkeys(item["category"] for item in location_findings)),
                "evidence": [evidence for item in location_findings for evidence in item["evidence"]],
            })

    locations_changed = _changed_blocks(changes)
    paragraphs = {path for path in article_blocks if ".paragraphs." in path}
    ratio = len(paragraphs & locations_changed) / max(len(paragraphs), 1)
    has_unpatchable = any(item["location"] not in locations_changed for item in findings)
    if not findings:
        decision = "keep"
    elif not has_unpatchable and ratio <= 0.30 and changes:
        decision = "patch"
    else:
        decision = "rewrite"

    proposal = {
        "id": f"refresh-{uuid4().hex}",
        "policyVersion": 2,
        "status": "pending",
        "decision": decision,
        "createdAt": now(),
        "maxAgeMonths": max_age_months,
        "baseContentVersion": article.get("contentVersion"),
        "baseContentHash": content_hash(article),
        "baseRevisionId": article.get("id"),
        "findings": findings,
        "changes": changes,
        "changedBlockRatio": round(ratio, 4),
        "requiresWriter": decision == "rewrite",
        "retrievedSourceIds": [source.get("id") for source in sources if source.get("id")],
        "retrievedSources": copy.deepcopy(sources),
    }
    return proposal


def _set_location(article, location, value):
    if location in {"title", "excerpt"}:
        article[location] = value
        return
    parts = location.split(".")
    if len(parts) >= 3 and parts[0] == "content":
        section = article["content"][int(parts[1])]
        field = parts[2]
        if field == "heading" and len(parts) == 3:
            section[field] = value
            return
        if field in {"paragraphs", "list"} and len(parts) == 4:
            section[field][int(parts[3])] = value
            return
        if field == "table" and len(parts) == 5:
            section[field][int(parts[3])][int(parts[4])] = value
            return
    raise RefreshDomainError(f"Không thể áp dụng thay đổi tại {location}.", "invalid_location")


def _snapshot(article):
    return {
        **copy.deepcopy({key: article.get(key) for key in (
            "title", "excerpt", "content", "claims", "contentHash", "contentVersion",
            "verification", "approval", "evidenceSources", "sourceIds", "citations", "articleSources", "evidenceHistory",
        ) if key not in ('articleSources', 'evidenceHistory') or key in article}),
        "at": now(),
    }


def _check_current(article, proposal):
    from .refresh_sources import membership_hash
    if proposal.get('baseMembershipHash') and proposal['baseMembershipHash'] != membership_hash(article):
        raise RefreshDomainError('Nguồn gắn với bài đã thay đổi; hãy tạo lại đề xuất.', 'stale_proposal')
    if proposal.get("status") != "pending":
        raise RefreshDomainError("Đề xuất làm mới không còn ở trạng thái chờ duyệt.", "proposal_closed")
    if article.get("status") != "published":
        raise RefreshDomainError("Bài đã thay đổi trạng thái; không thể áp dụng đề xuất.", "not_published")
    if proposal.get("baseContentVersion") != article.get("contentVersion"):
        raise RefreshDomainError("Phiên bản bài đã thay đổi; hãy phân tích lại.", "stale_proposal")
    if proposal.get("policyVersion") != 2 or proposal.get("baseContentHash") != content_hash(article):
        raise RefreshDomainError("Nội dung bài đã thay đổi; hãy phân tích lại.", "stale_proposal")
    if proposal.get('baseEvidenceHash') and proposal['baseEvidenceHash'] != evidence_hash(article):
        raise RefreshDomainError('Nguồn của bài đã thay đổi; hãy tạo lại đề xuất.', 'stale_proposal')


def prepare_rewrite(article, proposal, edits, reason):
    """Stage writer edits against named blocks; a new ID binds the review to these edits."""
    _check_current(article, proposal)
    if proposal["decision"] != "rewrite":
        raise RefreshDomainError("Chỉ gửi bản viết lại cho đề xuất rewrite.")
    original = dict(blocks(article))
    if not isinstance(edits, dict) or not edits or any(
        path not in original or not isinstance(value, str) or not value.strip()
        for path, value in edits.items()
    ):
        raise RefreshDomainError("Cần nội dung mới tại vị trí hợp lệ.")
    findings = proposal["findings"]
    changes = []
    for path, value in edits.items():
        if original[path] == value:
            continue
        related = [f for f in findings if f["location"] in (path, "article")]
        changes.append(dict(id=uuid4().hex, location=path, before=original[path], after=value,
                            reason=reason, categories=[f["category"] for f in related],
                            evidence=[e for f in related for e in f["evidence"]]))
    if not changes:
        raise RefreshDomainError("Bản viết lại chưa có thay đổi.")
    proposal.update(id=f"refresh-{uuid4().hex}", changes=changes, requiresWriter=False)


def _untouched_citations(previous, proposal):
    """Citations still needed by sentences that a sentence-level edit left alone."""
    source_ids = previous.get('sourceIds') or []
    kept = []
    for change in proposal.get('changes', []):
        if not change.get('keepsSentences'):
            continue
        for citation in previous.get('citations') or []:
            if citation.get('location') != change['location']:
                continue
            sid = citation.get('sourceId')
            marker = f'[{source_ids.index(sid) + 1}]' if sid in source_ids else None
            # A citation without an inline marker covers the whole block, so it stays.
            if marker is None or marker not in change['before'] or marker in change['after']:
                kept.append(citation)
    return kept


def apply_refresh_proposal(article, proposal, *, actor="local-editor"):
    """Only apply the server-stored diff the reviewer identified."""
    _check_current(article, proposal)
    if proposal.get("decision") == "keep":
        proposal["status"] = "approved"
        proposal["approvedAt"] = now()
        proposal["approvedBy"] = actor
        return None
    if proposal.get("requiresWriter"):
        raise RefreshDomainError("Đề xuất rewrite cần gửi bản nội dung đã được biên tập.", "rewrite_required")

    previous = _snapshot(article)
    # Build on a copy so a failed location update cannot leave a partially edited article.
    candidate = copy.deepcopy(article)
    for change in proposal["changes"]:
        _set_location(candidate, change["location"], change["after"])
    if proposal.get('additionalSources'):
        from .refresh_sources import apply_sources
        apply_sources(candidate, proposal['additionalSources'])
    article.update(title=candidate.get('title'), excerpt=candidate.get('excerpt'), content=candidate['content'])
    if proposal.get('additionalSources'):
        article.update({key: candidate[key] for key in ('articleSources', 'evidenceHistory')})

    invalidated_locations = {
        change["location"] for change in proposal.get("changes", [])
        if set(change.get("categories", [])) & {"stale_claim", "broken_link", "ai_refresh"}
    }
    if invalidated_locations:
        kept = _untouched_citations(previous, proposal)
        article["citations"] = [
            citation for citation in article.get("citations", [])
            if citation.get("location") not in invalidated_locations or citation in kept
        ]

    if proposal.get("retrievedSources"):
        article["evidenceSources"] = copy.deepcopy(proposal["retrievedSources"])
        article["sourceIds"] = proposal.get('sourceIds', [source.get("id") for source in proposal["retrievedSources"] if source.get("id")])
    for change in proposal['changes']:
        for ref in change.get('citations', []):
            citation = {**ref, 'location': change['location']}
            if citation not in article.setdefault('citations', []):
                article['citations'].append(citation)
    if proposal.get('brandSnapshot'):
        article['brandSnapshot'] = copy.deepcopy(proposal['brandSnapshot'])
    faq = {item['question']: item for item in article.get('faq', [])}
    for old, updated in zip(previous['content'], article['content']):
        if old['heading'] in faq and updated.get('paragraphs'):
            faq[old['heading']].update(question=updated['heading'], answer=updated['paragraphs'][0])
    if 'steps' in article:
        from ...agent.writer import article_steps
        article['steps'] = article_steps(article['content'])

    article.setdefault("versions", []).append(previous)
    article["contentVersion"] = int(article.get("contentVersion", 0)) + 1
    article["contentHash"] = content_hash(article)
    article["contentModifiedAt"] = now()
    article["updatedAt"] = now()
    article["lastEditedBy"] = actor
    article["status"] = "review"
    article["refreshState"] = "applied_pending_review"
    proposal["status"] = "approved"
    proposal["approvedAt"] = now()
    proposal["approvedBy"] = actor
    return previous


def reject_refresh_proposal(proposal, *, actor="local-editor", reason=""):
    if proposal.get("status") != "pending":
        raise RefreshDomainError("Đề xuất làm mới không còn ở trạng thái chờ duyệt.", "proposal_closed")
    proposal["status"] = "rejected"
    proposal["rejectedAt"] = now()
    proposal["rejectedBy"] = actor
    proposal["rejectionReason"] = reason


def restore_revision(article, revision, *, actor="local-editor"):
    """Restore a stored N5 revision as a new reviewable article version."""
    if revision.get("id") != article.get("id"):
        raise RefreshDomainError("Phiên bản không thuộc bài viết này.", "wrong_article")
    if not revision.get("content"):
        raise RefreshDomainError("Phiên bản cũ không có nội dung để khôi phục.", "invalid_revision")
    previous = _snapshot(article)
    for key in (
        "title", "excerpt", "keyword", "intent", "content", "aiDisclosure", "faq", "steps", "metaDescription",
        "secondaryKeywords", "targetPrompts", "citations", "outline", "writerMissingInfo",
        "evidenceSources", "sourceIds", "articleSources", "evidenceHistory",
    ):
        if key in revision:
            article[key] = copy.deepcopy(revision[key])
        elif key in ('articleSources', 'evidenceHistory') and 'evidenceSources' in revision:
            article.pop(key, None)
        elif key in ("faq", "steps", "metaDescription", "secondaryKeywords", "targetPrompts", "citations", "outline", "writerMissingInfo"):
            article.pop(key, None)
    article.setdefault("versions", []).append(previous)
    article["contentVersion"] = int(article.get("contentVersion", 0)) + 1
    article["contentHash"] = content_hash(article)
    article["contentModifiedAt"] = now()
    article["updatedAt"] = now()
    article["lastEditedBy"] = actor
    article["status"] = "review"
    article["refreshState"] = "restored_pending_review"
    return previous
