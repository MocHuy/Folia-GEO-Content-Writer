"""Shared UC-04 orchestration policy.

The fact-checker runs once on the initial draft and once after Writer has
applied feedback. This module deliberately does not permit a third fact-check
pass: unresolved contradictions after the recheck require a human decision.
"""

from __future__ import annotations

from typing import Any, Iterable


MAX_FACTCHECK_ROUNDS = 2
HUMAN_DECISION_REQUIRED = "human_decision_required"


def completed_factcheck_round(article: dict[str, Any]) -> int:
    """Retain the budget even when an edit invalidates the current report."""
    history = article.get('verificationHistory', [])[article.get('factcheckHistoryStart', 0):]
    reports = [article.get('verification') or {}, *history]
    return max((r.get('round', 0) or 0 for r in reports), default=0)


def has_contradicted_claim(claims: Iterable[dict[str, Any]]) -> bool:
    """Return whether the checked revision still contains a contradiction."""
    return any(claim.get("verdict") == "contradicted" for claim in claims)


def requires_human_decision(round_number: int, claims: Iterable[dict[str, Any]]) -> bool:
    """Escalate only after the configured final fact-check pass."""
    return round_number >= MAX_FACTCHECK_ROUNDS and has_contradicted_claim(claims)
