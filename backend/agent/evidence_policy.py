"""Evidence policy engine, source independence, and strict grounding checks for N3.3."""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .content import clean, digest
from .retrieval import inspect_text, normalize, tokens

DEFAULT_DOMAIN_TIERS: Dict[str, str] = {
    "www.fda.gov": "A",
    "fda.gov": "A",
    "www.who.int": "A",
    "who.int": "A",
    "www.nhs.uk": "A",
    "nhs.uk": "A",
    "sca.coffee": "B",
    "www.ncausa.org": "B",
    "ncausa.org": "B",
    "www.aboutcoffee.org": "B",
    "aboutcoffee.org": "B",
    "coffeeassoc.com": "B",
    "vi.wikipedia.org": "C",
    "en.wikipedia.org": "C",
    "wikipedia.org": "C",
}


def resolve_trust_tier(source: Dict[str, Any], env_tiers: Optional[Dict[str, str]] = None) -> Tuple[str, str]:
    """Resolve trust tier through 4-tier precedence.
    
    Returns: (tier, origin)
    origin is one of: 'manual', 'env', 'default', 'fallback'.
    """
    meta = source.get("metadata", {})
    if not isinstance(meta, dict):
        meta = {}

    effective = source.get('effectiveTrustTier', meta.get('effectiveTrustTier'))
    if effective in {'A', 'B', 'C'}:
        return effective, 'tenant_policy'

    # 1. Manual / Explicit tag in metadata or top-level
    if meta.get("trustTier") in {"A", "B", "C"}:
        return meta["trustTier"], "manual"
    if source.get("trustTier") in {"A", "B", "C"}:
        return source["trustTier"], "manual"

    # Internal official fixtures (brand catalog & profile) serve as authoritative Tier A for internal specs
    domain = (source.get("domain") or meta.get("domain") or "").lower().strip()
    origin = source.get("origin") or meta.get("origin")
    source_id = source.get("sourceId") or source.get("id") or ""

    if origin == "self-authored-fixture" or source_id in {"product-catalog", "brand-profile"} or domain in {"local", "catalog.internal"}:
        return "A", "internal_fixture"

    if not env_tiers:
        raw_env = os.environ.get("RESEARCH_DOMAIN_TIERS", "")
        env_tiers = {}
        for part in raw_env.split(","):
            if ":" in part:
                d, t = part.split(":", 1)
                env_tiers[d.strip().lower()] = t.strip().upper()

    if domain in env_tiers and env_tiers[domain] in {"A", "B", "C"}:
        return env_tiers[domain], "env"

    # 3. Default allowlist mapping
    if domain in DEFAULT_DOMAIN_TIERS:
        return DEFAULT_DOMAIN_TIERS[domain], "default"

    # 4. Fallback for unclassified domains
    return "C", "fallback"


def verify_quote_offsets(chunk: Dict[str, Any], snapshot_content: str) -> Tuple[bool, str]:
    """Verify that chunk quote matches exact byte/character offsets in snapshot content."""
    quote = chunk.get("quote", "")
    start = chunk.get("startOffset", chunk.get("start", -1))
    end = chunk.get("endOffset", chunk.get("end", -1))

    if not quote or start < 0 or end < start:
        return False, "Invalid quote offsets"

    if end > len(snapshot_content):
        return False, "Offsets exceed snapshot content length"

    extracted = snapshot_content[start:end]
    if extracted != quote:
        return False, f"Quote mismatch: offset content does not equal quote text"

    return True, "Valid"


def are_sources_independent(chunks: List[Dict[str, Any]]) -> bool:
    """Check if a collection of chunks represents at least 2 independent sources.
    
    Criteria:
    - Different source IDs
    - Different domains
    - Different snapshot IDs (content hashes)
    """
    seen_domains: Set[str] = set()
    seen_snapshots: Set[str] = set()

    for c in chunks:
        meta = c.get("metadata", {}) if isinstance(c.get("metadata"), dict) else {}
        dom = (c.get("domain") or meta.get("domain") or c.get("sourceId") or "").lower()
        snap = c.get("snapshotId") or c.get("sourceId") or ""
        seen_domains.add(dom)
        seen_snapshots.add(snap)

    return len(seen_domains) >= 2 and len(seen_snapshots) >= 2


def numerical_tier_sufficient(chunks):
    """Only call with passages providing support for this quantity."""
    from itertools import combinations
    tiers = [(c, resolve_trust_tier(c)[0]) for c in chunks]
    return (any(t == 'A' for _, t in tiers) or
            any(left['sourceId'] != right['sourceId'] and are_sources_independent([left, right])
                for left, right in combinations([c for c, t in tiers if t == 'B'], 2)))


_HEADING_ORDINAL_RE = re.compile(
    r"(?m)^\s*(?:#{1,6}\s*|\-\s*|\•\s*|\*\s*)?\d+(?:\.\d+)*\s*[.)]\s+"
)
_LABEL_ORDINAL_RE = re.compile(
    r"(?i)\b(?:yếu\s+tố|bước|phần|mục|điểm|cách|nguyên\s+tắc|lưu\s+ý)\s+\d+(?:\.\d+)*\s*[:.]"
)
_UNIT_ALIASES = {
    "°c": "°c", "độ c": "°c", "độ": "°c",
    "%": "%", "phần trăm": "%",
    "l": "l", "lít": "l",
    "đồng": "đồng", "₫": "đồng", "vnđ": "đồng",
}
_RANGE_SEP_RE = re.compile(r"^\s*(?:[-–—~]|đến|tới|to)\s*$", re.IGNORECASE)


def extract_quantities_and_units(text: str) -> List[Dict[str, Any]]:
    """Extract numbers, years, percentages, and units for semantic comparison."""
    cleaned = _HEADING_ORDINAL_RE.sub(" ", text or "")
    cleaned = _LABEL_ORDINAL_RE.sub(" ", cleaned)
    results = []
    # Match numbers with optional units
    pattern = re.compile(
        r"(\d+(?:[.,]\d+)*)\s*(%|phần trăm|kg|g|ml|lít|l(?=\b)|°C|độ\s*C|độ|đồng|₫|vnđ|\$|năm|tháng|ngày|giờ|phút|giây)?",
        re.IGNORECASE,
    )
    for m in pattern.finditer(cleaned):
        val_str = m.group(1).replace(".", "").replace(",", ".")
        try:
            val = float(val_str)
        except ValueError:
            continue
        raw_unit = " ".join((m.group(2) or "").lower().split())
        unit = _UNIT_ALIASES.get(raw_unit, raw_unit)
        results.append({"raw": m.group(0), "value": val, "unit": unit, "pos": m.start(), "end": m.end()})
    # Propagate shared unit across numeric ranges (e.g. "90-95°C" -> both 90 and 95 carry unit "°c").
    for idx in range(len(results) - 1):
        left, right = results[idx], results[idx + 1]
        if not left["unit"] and right["unit"]:
            between = cleaned[left["end"]:right["pos"]]
            if _RANGE_SEP_RE.match(between):
                left["unit"] = right["unit"]
    return results


def _matching_evidence_segment(claim_text: str, evidence_quote: str) -> tuple[str, float]:
    """Select the sentence in a multi-sentence chunk that actually corresponds to the claim."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", evidence_quote or "") if s.strip()]
    if len(sentences) <= 1:
        q_tokens = set(tokens(claim_text))
        e_tokens = set(tokens(evidence_quote))
        overlap = len(q_tokens & e_tokens) / max(len(q_tokens), 1) if q_tokens else 0.0
        return evidence_quote, overlap
    q_tokens = set(tokens(claim_text))
    if not q_tokens:
        return evidence_quote, 0.0
    scored = []
    for sent in sentences:
        s_tokens = set(tokens(sent))
        overlap = len(q_tokens & s_tokens) / max(len(q_tokens), 1)
        scored.append((overlap, sent))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1], scored[0][0]


def negation_conflict(claim_text: str, evidence_quote: str) -> bool:
    """Require the same predicate, rather than a negative word elsewhere in a review."""
    segment, overlap = _matching_evidence_segment(claim_text, evidence_quote)
    if overlap < 0.65:
        return False

    def clauses(text):
        text = normalize(clean(text))
        # These negate a denial/objection, not the product property being checked.
        text = re.sub(r'\bkhong (?:the phu nhan|(?:co (?:bat ky )?)?phan doi|chi|ngo)\b', '', text)
        return [part.strip() for part in re.split(r'[,;.!?]|\b(?:nhung|tuy nhien|ma)\b', text) if part.strip()]

    negative = re.compile(r'\b(?:khong|chua|chang|never|not|no)\s+(?:(?:he|bao gio|phai)\s+)?')
    a, b = clauses(claim_text), clauses(segment)
    for left, right in ((a, b), (b, a)):
        for clause in left:
            for match in negative.finditer(clause):
                predicate = re.findall(r'\w+', clause[match.end():])[:2]
                if len(predicate) < 2:
                    continue
                phrase = r'\b' + r'\s+'.join(map(re.escape, predicate)) + r'\b'
                for other in right:
                    for positive in re.finditer(phrase, other):
                        if not negative.search(other[:positive.start()]):
                            return True
    return False


def detect_scope_mismatch(claim_text: str, evidence_quote: str) -> Dict[str, Any]:
    """Detect mismatched years, units, numbers, or negation polarity."""
    # 2. Year check (4-digit years 19xx, 20xx)
    years_c = re.findall(r"\b(19\d\d|20\d\d)\b", claim_text)
    years_e = re.findall(r"\b(19\d\d|20\d\d)\b", evidence_quote)
    if years_c and years_e:
        if not set(years_c).intersection(set(years_e)):
            return {
                "mismatch": True,
                "reason": f"Khác biệt mốc thời gian: bài viết ghi năm {years_c}, nhưng bằng chứng ghi năm {years_e}.",
                "type": "year",
            }

    # 3. Numeric & unit values
    c_nums = extract_quantities_and_units(claim_text)
    e_nums = extract_quantities_and_units(evidence_quote)

    if c_nums and e_nums:
        # Check if numbers mentioned in claim exist in evidence
        e_values = {item["value"] for item in e_nums}
        for item in c_nums:
            if item["value"] not in e_values:
                # Find closest number in evidence for explanation
                diff_candidates = [x for x in e_nums if x["unit"] == item["unit"]]
                if diff_candidates:
                    closest = diff_candidates[0]["value"]
                    return {
                        "mismatch": True,
                        "reason": f"Sai khác số lượng: bài viết ghi {item['raw']}, nhưng bằng chứng ghi {diff_candidates[0]['raw']}.",
                        "type": "quantity",
                    }

    if negation_conflict(claim_text, evidence_quote):
        return {"mismatch": True, "reason": "Mâu thuẫn phủ định trên cùng vị ngữ.", "type": "negation"}
    return {"mismatch": False, "reason": "No obvious scope mismatch", "type": "none"}


def adjudicate_evidence(
    claim: Dict[str, Any],
    candidate_chunks: List[Dict[str, Any]],
    snapshots: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Execute complete deterministic verification rules and evidence policy."""
    claim_text = claim["text"]
    claim_type = claim.get("claimType", "qualitative")

    # 1. Filter safe chunks (exclude injection)
    safe_chunks = [c for c in candidate_chunks if not c.get("security", {}).get("suspicious")]
    if not safe_chunks:
        return {
            "verdict": "unverifiable",
            "abstainReason": "untrusted_evidence" if candidate_chunks else "no_relevant_sources",
            "action": "rewrite" if claim_type == "numerical" else "remove",
            "checks": {"subject": False, "predicate": False, "quantity": False, "scope": False},
            "evidence": [],
            "explanation": "Không tìm thấy đoạn bằng chứng an toàn nào trong kho tri thức đã lưu.",
        }

    # 2. Validate quote offsets against snapshots if provided
    valid_chunks = []
    for c in safe_chunks:
        sid = c.get("snapshotId")
        if snapshots is not None:
            if sid not in snapshots:
                continue
            valid, msg = verify_quote_offsets(c, snapshots[sid])
            if not valid:
                continue
        # Attach resolved trust tier
        tier, _ = resolve_trust_tier(c)
        c_copy = dict(c)
        c_copy["trustTier"] = tier
        valid_chunks.append(c_copy)

    if not valid_chunks:
        return {
            "verdict": "unverifiable",
            "abstainReason": "untrusted_evidence",
            "action": "remove",
            "checks": {"subject": False, "predicate": False, "quantity": False, "scope": False},
            "evidence": [],
            "explanation": "Trích đoạn bằng chứng bị sai lệch offset hoặc không tồn tại trong snapshot lưu trữ.",
        }

    # 3. Check scope, unit, and negation mismatch across candidates
    contradiction_chunk = None
    scope_check = None
    for c in valid_chunks:
        sc = detect_scope_mismatch(claim_text, c["quote"])
        if sc["mismatch"]:
            contradiction_chunk = c
            scope_check = sc
            break

    if contradiction_chunk and scope_check:
        contradiction_chunk["entailmentStatus"] = "refutes"
        return {
            "verdict": "contradicted",
            "abstainReason": None,
            "action": "rewrite",
            "suggestedCorrection": f"Đối chiếu lại với trích dẫn: '{contradiction_chunk['quote']}'",
            "checks": {
                "subject": True,
                "predicate": scope_check["type"] != "negation",
                "quantity": scope_check["type"] != "quantity",
                "scope": scope_check["type"] != "year",
            },
            "evidence": [contradiction_chunk],
            "explanation": f"Bằng chứng mâu thuẫn: {scope_check['reason']}",
        }

    best_chunk = valid_chunks[0]

    # 4. Lexical overlap and alignment
    q_tokens = set(tokens(claim_text))
    b_tokens = set(tokens(best_chunk["quote"]))
    overlap = len(q_tokens.intersection(b_tokens)) / max(len(q_tokens), 1)

    # If overlap is very weak (< 0.25), abstain
    if overlap < 0.25:
        return {
            "verdict": "unverifiable",
            "abstainReason": "low_retrieval_confidence",
            "action": "rewrite" if claim_type == "numerical" else "keep",
            "checks": {"subject": False, "predicate": False, "quantity": False, "scope": False},
            "evidence": [],
            "explanation": "Độ tương đồng giữa khẳng định và các tài liệu tìm thấy quá thấp; hệ thống từ chối đưa ra phán quyết.",
        }

    # 5. Numerical Claims Policy (1A or 2B independent)
    if claim_type == "numerical":
        claim_quants = extract_quantities_and_units(claim_text)

        def chunk_supports_numerical(chunk: Dict[str, Any]) -> bool:
            if not claim_quants:
                return True
            chunk_quants = extract_quantities_and_units(chunk["quote"])
            chunk_vals = {q["value"] for q in chunk_quants}
            return any(cq["value"] in chunk_vals for cq in claim_quants)

        tier_a_chunks = [c for c in valid_chunks if c.get("trustTier") == "A" and chunk_supports_numerical(c)]
        tier_b_chunks = [c for c in valid_chunks if c.get("trustTier") == "B" and chunk_supports_numerical(c)]
        tier_c_chunks = [c for c in valid_chunks if c.get("trustTier") == "C"]

        if tier_a_chunks:
            # 1 Tier A source is sufficient
            best_chunk = tier_a_chunks[0]
            best_chunk["entailmentStatus"] = "entails"
            return {
                "verdict": "supported",
                "abstainReason": None,
                "action": "keep",
                "checks": {"subject": True, "predicate": True, "quantity": True, "scope": True},
                "evidence": [best_chunk],
                "explanation": f"Khẳng định số liệu được bảo chứng bởi nguồn Tier A ({best_chunk.get('domain', 'authoritative')}).",
            }
        elif len(tier_b_chunks) >= 2 and are_sources_independent(tier_b_chunks):
            # 2 Independent Tier B sources
            selected = tier_b_chunks[:2]
            for c in selected:
                c["entailmentStatus"] = "entails"
            return {
                "verdict": "supported",
                "abstainReason": None,
                "action": "keep",
                "checks": {"subject": True, "predicate": True, "quantity": True, "scope": True},
                "evidence": selected,
                "explanation": f"Khẳng định số liệu được bảo chứng bởi 2 nguồn Tier B độc lập ({selected[0].get('domain')} và {selected[1].get('domain')}).",
            }
        elif tier_b_chunks:
            # Only 1 Tier B source
            best_chunk = tier_b_chunks[0]
            best_chunk["entailmentStatus"] = "neutral"
            return {
                "verdict": "unverifiable",
                "abstainReason": "tier_insufficient",
                "action": "rewrite",
                "suggestedCorrection": "Bổ sung nguồn Tier B thứ hai độc lập hoặc chuyển thành phát biểu định tính.",
                "checks": {"subject": True, "predicate": True, "quantity": True, "scope": False},
                "evidence": [best_chunk],
                "explanation": "Khẳng định số liệu chỉ có 1 nguồn Tier B; quy tắc bằng chứng yêu cầu ít nhất 2 nguồn Tier B độc lập.",
            }
        else:
            # Only Tier C
            best_chunk = tier_c_chunks[0] if tier_c_chunks else best_chunk
            best_chunk["entailmentStatus"] = "neutral"
            return {
                "verdict": "unverifiable",
                "abstainReason": "tier_insufficient",
                "action": "rewrite",
                "suggestedCorrection": "Loại bỏ số liệu cụ thể, chuyển sang câu nhận định định tính.",
                "checks": {"subject": True, "predicate": True, "quantity": False, "scope": False},
                "evidence": [best_chunk],
                "explanation": "Khẳng định số liệu chỉ có nguồn tham khảo Tier C (Wikipedia/blog/UGC); không đủ điều kiện công nhận.",
            }

    # 6. Qualitative / Comparative claims
    if overlap >= 0.50:
        best_chunk["entailmentStatus"] = "entails"
        return {
            "verdict": "supported",
            "abstainReason": None,
            "action": "keep",
            "checks": {"subject": True, "predicate": True, "quantity": True, "scope": True},
            "evidence": [best_chunk],
            "explanation": "Nội dung khẳng định phù hợp với thông tin trong tài liệu nguồn tham khảo.",
        }

    return {
        "verdict": "unverifiable",
        "abstainReason": "insufficient_evidence_density",
        "action": "rewrite",
        "checks": {"subject": True, "predicate": False, "quantity": False, "scope": False},
        "evidence": [best_chunk],
        "explanation": "Chưa có đủ bằng chứng trực tiếp xác nhận mối quan hệ thực tế của khẳng định.",
    }

