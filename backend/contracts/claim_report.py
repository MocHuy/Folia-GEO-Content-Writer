"""Python dataclass models for N3.3 ClaimReport contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ClaimLocation:
    heading: str
    paragraph_index: int
    sentence_index: int
    path: str
    char_offset: Optional[List[int]] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "heading": self.heading,
            "paragraphIndex": self.paragraph_index,
            "sentenceIndex": self.sentence_index,
            "path": self.path,
        }
        if self.char_offset:
            result["charOffset"] = list(self.char_offset)
        return result


@dataclass
class ClaimChecks:
    subject: bool = True
    predicate: bool = True
    quantity: bool = True
    scope: bool = True

    def to_dict(self) -> Dict[str, bool]:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "quantity": self.quantity,
            "scope": self.scope,
        }


@dataclass
class ClaimEvidenceItem:
    chunk_id: str
    source_id: str
    snapshot_id: str
    domain: str
    trust_tier: Optional[str]
    quote: str
    start_offset: int
    end_offset: int
    original_url: Optional[str] = None
    relevance_score: Optional[float] = None
    entailment_status: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "chunkId": self.chunk_id,
            "sourceId": self.source_id,
            "snapshotId": self.snapshot_id,
            "originalUrl": self.original_url,
            "domain": self.domain,
            "trustTier": self.trust_tier,
            "quote": self.quote,
            "startOffset": self.start_offset,
            "endOffset": self.end_offset,
        }
        if self.relevance_score is not None:
            result["relevanceScore"] = round(float(self.relevance_score), 4)
        if self.entailment_status is not None:
            result["entailmentStatus"] = self.entailment_status
        return result


@dataclass
class ClaimItem:
    id: str
    unit_id: str
    claim_type: str  # numerical | quantitative | comparative | qualitative
    text: str
    location: ClaimLocation
    verdict: str  # supported | contradicted | unverifiable
    action: str  # keep | rewrite | remove
    checks: ClaimChecks
    evidence: List[ClaimEvidenceItem] = field(default_factory=list)
    explanation: str = ""
    suggested_correction: Optional[str] = None
    abstain_reason: Optional[str] = None
    importance: str = "important"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "unitId": self.unit_id,
            "claimType": self.claim_type,
            "text": self.text,
            "importance": self.importance,
            "location": self.location.to_dict(),
            "verdict": self.verdict,
            "abstainReason": self.abstain_reason,
            "action": self.action,
            "suggestedCorrection": self.suggested_correction,
            "checks": self.checks.to_dict(),
            "evidence": [e.to_dict() for e in self.evidence],
            "explanation": self.explanation,
        }


@dataclass
class ClaimReportSummary:
    total_claims: int
    supported: int
    contradicted: int
    unverifiable: int
    numerical_claims: int
    pass_gate: bool
    score: Optional[int] = None
    issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "totalClaims": self.total_claims,
            "supported": self.supported,
            "contradicted": self.contradicted,
            "unverifiable": self.unverifiable,
            "numericalClaims": self.numerical_claims,
            "passGate": self.pass_gate,
        }
        if self.score is not None:
            result["score"] = self.score
        if self.issues:
            result["issues"] = list(self.issues)
        return result


@dataclass
class ClaimReport:
    id: str
    article_id: str
    content_version: int
    content_hash: str
    evidence_hash: str
    checked_at: str
    round: int
    summary: ClaimReportSummary
    claims: List[ClaimItem] = field(default_factory=list)
    policy_version: str = "grounding-python-v2"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "articleId": self.article_id,
            "contentVersion": self.content_version,
            "contentHash": self.content_hash,
            "evidenceHash": self.evidence_hash,
            "policyVersion": self.policy_version,
            "checkedAt": self.checked_at,
            "round": self.round,
            "summary": self.summary.to_dict(),
            "claims": [c.to_dict() for c in self.claims],
        }

