"""Unified Fact-Checker service for N3.3 Milestone 1."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional
from uuid import uuid4

from backend.domains.knowledge.claim_extraction import extract_atomic_claims
from backend.agent.content import content_hash, evidence_hash, now
from backend.domains.knowledge.evidence_policy import adjudicate_evidence, resolve_trust_tier
from backend.domains.knowledge.claim_report import (
    ClaimChecks,
    ClaimEvidenceItem,
    ClaimItem,
    ClaimLocation,
    ClaimReport,
    ClaimReportSummary,
)
from backend.domains.knowledge.retrieval import (
    AbstainPolicy,
    RetrievalOptions,
    RetrievalScope,
    RetrievalService,
)
from backend.domains.knowledge.retrieval_service import filter_safe_sources


class FactCheckerService:
    """Independent Fact-checker service.

    Coordinates:
    - Atomic claim extraction with 100% numerical recall guarantee
    - Hybrid retrieval via N3.2 RetrievalService (BM25 + Vector + RRF)
    - Multi-layer evidence policy & abstain mechanisms
    - Assembly of structured ClaimReport
    """

    def __init__(
        self,
        retrieval_service: Optional[RetrievalService] = None,
        *,
        retrieval_method: str = "hybrid",
    ) -> None:
        from .checker_retrieval import checker_retriever
        self.retrieval_service = retrieval_service or checker_retriever()
        if retrieval_service is None:
            retrieval_method = getattr(self.retrieval_service, 'checker_method', 'bm25')
        if retrieval_method not in {"hybrid", "bm25", "vector"}:
            raise ValueError("Unsupported fact-check retrieval method")
        self.retrieval_method = retrieval_method

    def retrieve_claim(self, claim_text: str, source_ids: Optional[List[str]] = None):
        """Use the one retrieval configuration shared by report and workflow adapters."""
        return self.retrieval_service.retrieve(
            query=claim_text,
            top_k=6,
            options=RetrievalOptions(
                method=self.retrieval_method,
                include_suspicious=False,
                abstain_policy=AbstainPolicy(enabled=True, min_rrf_score=0.001),
            ),
            scope=RetrievalScope(source_ids=source_ids, exclude_duplicates=True),
        )

    @staticmethod
    def advance_workflow(article: Dict[str, Any], call, run_call_limit: int, *, discover=None) -> bool:
        """Run the workflow's single authoritative Writer→Fact-checker pass.

        The workflow path needs its provider callback and persisted batching
        state, while ``check_article`` is the synchronous report API. Both are
        exposed by this service so orchestration cannot accidentally select a
        second checker implementation.
        """
        from backend.domains.knowledge.workflow_verification import advance_verification

        return advance_verification(article, call, run_call_limit, discover=discover)

    def check_and_attach(self, store, article_id: str):
        """Compute outside workspace lock, then validate against the current revision."""
        import copy
        from backend.claim_report_boundary import attach_claim_report
        from backend.api.errors import ApiError
        with store.lock:
            article = next((a for a in store.state['articles'] if a['id'] == article_id), None)
            if article is None:
                raise ApiError(404, 'Không tìm thấy bài.')
            snapshot = copy.deepcopy(article)
        from .factcheck_policy import completed_factcheck_round, MAX_FACTCHECK_ROUNDS
        previous = completed_factcheck_round(snapshot)
        if previous >= MAX_FACTCHECK_ROUNDS:
            raise ApiError(409, 'Đã hết hai lượt kiểm chứng; cần người quyết định.')
        # This helper is an orchestration entry point. Tool ingestion and
        # attaching the expanded article context happen outside check_article.
        if snapshot.get('engine') == 'ai':
            from .evidence_discovery import discovery_for_store
            before_content, before_evidence = content_hash(snapshot), evidence_hash(snapshot)
            discovery_for_store(store)(snapshot, extract_atomic_claims(snapshot))
            with store.lock:
                current = next(a for a in store.state['articles'] if a['id'] == article_id)
                if content_hash(current) != before_content or evidence_hash(current) != before_evidence:
                    raise ApiError(409, 'Bài hoặc bằng chứng đã đổi trong lúc tìm nguồn.')
                from .research import upsert_sources
                ingested = snapshot.pop('_ingestedSources', [])
                if ingested:
                    upsert_sources(store.state, ingested)
                for key in ('evidenceSources', 'sourceIds', 'evidenceDiscovery'):
                    current[key] = copy.deepcopy(snapshot[key])
                current['approval'] = None
                store.save()
        report = self.check_article(snapshot, round_num=previous + 1)
        return attach_claim_report(store, article_id, report)

    def check_article(
        self,
        article: Dict[str, Any],
        sources: Optional[List[Dict[str, Any]]] = None,
        round_num: int = 1,
        snapshots: Optional[Dict[str, str]] = None,
        llm_extractions: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    ) -> ClaimReport:
        """Run complete extraction, retrieval, and verification for an article."""
        from .factcheck_policy import MAX_FACTCHECK_ROUNDS
        if not 1 <= round_num <= MAX_FACTCHECK_ROUNDS:
            raise ValueError('Fact-check round must be 1 or 2.')
        article_id = article.get("id", str(uuid4()))
        c_ver = article.get("contentVersion", 1)
        c_hash = content_hash(article)
        if not c_hash.startswith("sha256:"):
            c_hash = f"sha256:{c_hash}"
        e_hash = evidence_hash(article)
        if not e_hash.startswith("sha256:"):
            e_hash = f"sha256:{e_hash}"

        # 1. Ensure sources are indexed if provided
        # Quarantined snapshots remain stored for audit, but they are never
        # indexed or supplied as fact-check evidence.
        supplied_sources = sources if sources is not None else article.get("evidenceSources", [])
        if any(s.get('newsroomId', 'default') != article.get('newsroomId', 'default') for s in supplied_sources):
            raise ValueError('Checker evidence belongs to another newsroom.')
        from .source_retrieval import snapshot
        srcs = [snapshot(source) for source in filter_safe_sources(supplied_sources)]
        quarantined_only = bool(supplied_sources) and not srcs
        # Clear the previous article's index even when every new source is rejected.
        self.retrieval_service.index_sources(srcs, embed_vectors=self.retrieval_method != "bm25" and getattr(self.retrieval_service.vector_store, "transient", False))

        # 2. Extract atomic claims
        raw_claims = extract_atomic_claims(article, llm_extractions=llm_extractions)

        # Build snapshot content map if not provided
        snap_map = dict(snapshots or {})
        for s in srcs:
            sid = s.get("snapshotId")
            if sid and "content" in s:
                snap_map[sid] = s["content"]

        verified_claims: List[ClaimItem] = []
        issues: List[str] = []

        supported_count = 0
        contradicted_count = 0
        unverifiable_count = 0
        numerical_count = 0

        # 3. Retrieve and adjudicate each claim
        for rc in raw_claims:
            is_num = rc["claimType"] == "numerical"
            if is_num:
                numerical_count += 1

            # Query retrieval service
            ret_res = self.retrieve_claim(rc["text"], article.get("sourceIds"))

            # Convert result items to dictionary form
            candidate_chunks = [item.to_dict() for item in ret_res.results]

            # If retrieval abstained
            if ret_res.abstained:
                adj = {
                    "verdict": "unverifiable",
                    "abstainReason": "untrusted_evidence" if quarantined_only else "no_relevant_sources",
                    "action": "remove" if quarantined_only else "rewrite" if is_num else "remove",
                    "checks": {"subject": False, "predicate": False, "quantity": False, "scope": False},
                    "evidence": [],
                    "explanation": "Toàn bộ nguồn được cấp đã bị cách ly do chứa chỉ dẫn đáng ngờ; không dùng làm bằng chứng."
                    if quarantined_only else f"Hệ thống từ chối phán quyết do không tìm thấy tài liệu phù hợp trong kho tri thức ({ret_res.abstain_reason}).",
                }
            else:
                adj = adjudicate_evidence(rc, candidate_chunks, snapshots=snap_map)

            verdict = adj["verdict"]
            if verdict == "supported":
                supported_count += 1
            elif verdict == "contradicted":
                contradicted_count += 1
                if is_num:
                    issues.append(f"Mâu thuẫn số liệu: '{rc['text']}'")
            else:
                unverifiable_count += 1
                if is_num:
                    issues.append(f"Chưa đủ nguồn số liệu: '{rc['text']}'")

            loc_dict = rc["location"]
            loc = ClaimLocation(
                heading=loc_dict["heading"],
                paragraph_index=loc_dict["paragraphIndex"],
                sentence_index=loc_dict["sentenceIndex"],
                path=loc_dict["path"],
                char_offset=loc_dict.get("charOffset"),
            )

            evidence_items = []
            for ev in adj.get("evidence", []):
                resolved_tier = resolve_trust_tier(ev)[0]
                evidence_items.append(
                    ClaimEvidenceItem(
                        chunk_id=ev["chunkId"] if "chunkId" in ev else ev.get("id", ""),
                        source_id=ev["sourceId"],
                        snapshot_id=ev["snapshotId"],
                        original_url=ev.get("originalUrl"),
                        domain=ev.get("domain") or "unknown",
                        trust_tier=resolved_tier,
                        quote=ev["quote"],
                        start_offset=ev.get("startOffset", ev.get("start", 0)),
                        end_offset=ev.get("endOffset", ev.get("end", 0)),
                        relevance_score=ev.get("relevanceScore", ev.get("score")),
                        entailment_status=ev.get("entailmentStatus"),
                    )
                )

            item = ClaimItem(
                id=rc["id"],
                unit_id=rc["unitId"],
                claim_type=rc["claimType"],
                text=rc["text"],
                importance=rc.get("importance", "important"),
                location=loc,
                verdict=verdict,
                abstain_reason=adj.get("abstainReason"),
                action=adj.get("action", "rewrite"),
                suggested_correction=adj.get("suggestedCorrection"),
                checks=ClaimChecks(**adj.get("checks", {})),
                evidence=evidence_items,
                explanation=adj.get("explanation", ""),
            )
            verified_claims.append(item)

        total = len(verified_claims)
        pass_gate = total > 0 and (supported_count == total)
        score = int((supported_count / max(total, 1)) * 100)

        summary = ClaimReportSummary(
            total_claims=total,
            supported=supported_count,
            contradicted=contradicted_count,
            unverifiable=unverifiable_count,
            numerical_claims=numerical_count,
            pass_gate=pass_gate,
            score=score,
            issues=list(dict.fromkeys(issues)),
        )

        return ClaimReport(
            id=str(uuid4()),
            article_id=article_id,
            content_version=c_ver,
            content_hash=c_hash,
            evidence_hash=e_hash,
            checked_at=now(),
            round=round_num,
            summary=summary,
            claims=verified_claims,
        )
