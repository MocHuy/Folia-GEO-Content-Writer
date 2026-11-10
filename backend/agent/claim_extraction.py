"""Atomic claim extraction and numerical recall preservation for N3.3."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .content import clean, digest
from ..contracts.claim_report import ClaimLocation

NUMERICAL_REGEX = re.compile(
    r"\b\d+(?:[.,]\d+)*(?:\s*(?:%|phần trăm|kg|g|ml|l|lít|°C|độ|đồng|₫|vnđ|\$|năm|tháng|ngày|giờ|phút|giây))\b"
    r"|\b(?:20\d\d|19\d\d)\b"
    r"|\b\d+(?:[.,]\d+)+\b"
    r"|\b\d+\b",
    re.IGNORECASE,
)

COMPARATIVE_REGEX = re.compile(
    r"\b(nhất|hơn|hàng đầu|vượt trội|số một|lớn nhất|rẻ nhất|tốt nhất|duy nhất)\b",
    re.IGNORECASE,
)

QUANTITATIVE_REGEX = re.compile(
    r"\b(tăng|giảm|gấp đôi|gấp ba|phần lớn|đa số|hầu hết|toàn bộ|chiếm tỷ lệ)\b",
    re.IGNORECASE,
)


def classify_claim_type(text: str) -> str:
    """Classify the semantic nature of a statement."""
    if NUMERICAL_REGEX.search(text):
        return "numerical"
    if COMPARATIVE_REGEX.search(text):
        return "comparative"
    if QUANTITATIVE_REGEX.search(text):
        return "quantitative"
    return "qualitative"


def extract_numbers(text: str) -> List[str]:
    """Extract all normalized numeric/measurement tokens from text."""
    matches = NUMERICAL_REGEX.findall(text)
    return [clean(m) for m in matches if clean(m)]


def split_atomic_clauses(text: str) -> List[str]:
    """Split a sentence into candidate atomic factual clauses.
    
    Preserves multiple numerical facts independently if a sentence joins them
    with conjunctions or delimiters (e.g., 'và', ';', ',', 'với giá').
    """
    cleaned = clean(text)
    if not cleaned:
        return []

    # If the text has only one number or no numbers, and no semicolon, keep as one clause
    numbers = extract_numbers(cleaned)
    if len(numbers) <= 1 and ";" not in cleaned:
        return [cleaned]

    # Split by delimiters that separate factual statements: ';' or ' và ' or ', '
    # only when multiple distinct numerical or comparative statements exist.
    delimiters = [";", " và ", " · ", " - "]
    clauses = [cleaned]
    for delim in delimiters:
        new_clauses = []
        for c in clauses:
            if delim in c:
                parts = [p.strip() for p in c.split(delim) if clean(p)]
                # If splitting separates numbers into distinct statements, adopt the split
                if any(extract_numbers(p) for p in parts):
                    new_clauses.extend(parts)
                else:
                    new_clauses.append(c)
            else:
                new_clauses.append(c)
        clauses = new_clauses

    result = [clean(c) for c in clauses if clean(c)]
    # Ensure no empty or redundant sub-clauses
    return result if result else [cleaned]


def extract_article_units(article: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract structured ContentUnits with precise hierarchy and offsets."""
    units: List[Dict[str, Any]] = []
    char_cursor = 0

    def add_unit(
        path: str,
        text: str,
        category: str,
        heading: str,
        para_idx: int,
        sent_idx: int,
        context: Optional[str] = None,
    ):
        nonlocal char_cursor
        c_text = clean(text)
        if not c_text:
            return
        ctx = c_text if context is None else clean(context)
        start = char_cursor
        end = start + len(c_text)
        char_cursor = end + 1

        uid = "u:" + digest({"path": path, "text": c_text, "context": ctx})[:24]
        has_num = bool(NUMERICAL_REGEX.search(c_text))
        units.append(
            {
                "id": uid,
                "path": path,
                "text": c_text,
                "context": ctx,
                "category": category,
                "numerical": has_num,
                "location": ClaimLocation(
                    heading=heading,
                    paragraph_index=para_idx,
                    sentence_index=sent_idx,
                    path=path,
                    char_offset=[start, end],
                ),
            }
        )

    # 1. Title
    add_unit(
        path="title",
        text=article.get("title", ""),
        category="title",
        heading="title",
        para_idx=0,
        sent_idx=0,
    )

    # 2. Excerpt
    excerpt = article.get("excerpt", "")
    for s_idx, sent in enumerate(re.split(r"(?<=[.!?])\s+", excerpt)):
        add_unit(
            path=f"excerpt.sentence.{s_idx}",
            text=sent,
            category="excerpt",
            heading="excerpt",
            para_idx=0,
            sent_idx=s_idx,
            context=excerpt,
        )

    # 3. Content Sections
    for s_idx, section in enumerate(article.get("content", [])):
        h_text = section.get("heading", "")
        add_unit(
            path=f"content.{s_idx}.heading",
            text=h_text,
            category="heading",
            heading=h_text,
            para_idx=0,
            sent_idx=0,
        )

        for p_idx, para in enumerate(section.get("paragraphs", [])):
            for sent_idx, sent in enumerate(re.split(r"(?<=[.!?])\s+", para)):
                add_unit(
                    path=f"content.{s_idx}.paragraphs.{p_idx}.sentence.{sent_idx}",
                    text=sent,
                    category="paragraph",
                    heading=h_text,
                    para_idx=p_idx,
                    sent_idx=sent_idx,
                    context=para,
                )

        for l_idx, item in enumerate(section.get("list", [])):
            for sent_idx, sent in enumerate(re.split(r"(?<=[.!?])\s+", item)):
                add_unit(
                    path=f"content.{s_idx}.list.{l_idx}.sentence.{sent_idx}",
                    text=sent,
                    category="list",
                    heading=h_text,
                    para_idx=l_idx,
                    sent_idx=sent_idx,
                    context=item,
                )

        # Table rows
        table = section.get("table", [])
        if table:
            headers = table[0] if table else []
            for r_idx, row in enumerate(table):
                row_ctx = (
                    " | ".join(row)
                    if r_idx == 0
                    else "; ".join(
                        f"{headers[c] if c < len(headers) else c+1}: {val}"
                        for c, val in enumerate(row)
                    )
                )
                for c_idx, cell in enumerate(row):
                    col_header = headers[c_idx] if c_idx < len(headers) else f"Cột {c_idx+1}"
                    cell_ctx = (
                        f"{col_header}: {cell}" if r_idx > 0 else f"Tiêu đề cột: {cell}"
                    )
                    add_unit(
                        path=f"content.{s_idx}.table.{r_idx}.{c_idx}",
                        text=cell,
                        category="table",
                        heading=h_text,
                        para_idx=r_idx,
                        sent_idx=c_idx,
                        context=cell_ctx,
                    )

    return units


def extract_atomic_claims(
    article: Dict[str, Any],
    llm_extractions: Optional[Dict[str, List[Dict[str, Any]]]] = None,
) -> List[Dict[str, Any]]:
    """Extract all atomic claims from an article with 100% numerical recall safeguard."""
    units = extract_article_units(article)
    claims: List[Dict[str, Any]] = []
    seen_claim_ids = set()

    for unit in units:
        unit_id = unit["id"]
        loc: ClaimLocation = unit["location"]
        unit_text = unit["text"]
        unit_context = unit["context"]
        is_num = unit["numerical"]

        extracted_texts = []
        if llm_extractions and unit_id in llm_extractions:
            for item in llm_extractions[unit_id]:
                t = clean(item.get("text", ""))
                # Must be anchored in text or context
                if t and (t in clean(unit_text) or t in clean(unit_context)):
                    extracted_texts.append(t)

        # Numerical Safeguard: Never lose numbers due to empty/missing LLM claims
        if is_num and not extracted_texts:
            clauses = split_atomic_clauses(
                unit_context if unit["category"] == "table" else unit_text
            )
            extracted_texts.extend(clauses)
        elif not extracted_texts:
            # If not numerical and no LLM claims, check if unit is meaningful
            # Skip short generic fragments
            if len(unit_text) >= 15 and unit["category"] in {"paragraph", "list", "excerpt"}:
                extracted_texts.append(unit_text)

        # Assemble atomic claims
        for clause in extracted_texts:
            claim_id = "claim:" + digest({"unitId": unit_id, "text": clause})[:24]
            if claim_id in seen_claim_ids:
                continue
            seen_claim_ids.add(claim_id)

            c_type = classify_claim_type(clause)
            claims.append(
                {
                    "id": claim_id,
                    "unitId": unit_id,
                    "claimType": c_type,
                    "text": clause,
                    "location": loc.to_dict(),
                    "importance": "important" if (c_type == "numerical" or loc.paragraph_index == 0) else "minor",
                    "verdict": "unverifiable",
                    "action": "rewrite" if c_type == "numerical" else "keep",
                    "checks": {"subject": False, "predicate": False, "quantity": False, "scope": False},
                    "evidence": [],
                    "explanation": "",
                }
            )

    return claims

