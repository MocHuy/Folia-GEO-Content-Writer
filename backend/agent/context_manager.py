"""Evidence-to-section mapping, safe context compaction, and token budget management."""

from __future__ import annotations

import copy
import json
import math
import re
from typing import Any

from .retrieval import normalize, tokens

_NUMERIC_RE = re.compile(r'\d+(?:[.,]\d+)?\s*(?:%|kg|g|mg|ml|lít|°\s*c|độ|phút|giờ|ngày|tháng|năm|đồng|vnd|₫)?', re.I)
_TRUST_BONUS = {'A': 0.6, 'B': 0.3, 'C': 0.0}


def estimate_tokens(value: Any) -> int:
    """Conservatively estimate token count for Vietnamese/JSON payloads."""
    if value is None:
        return 0
    if isinstance(value, str):
        text = value
    else:
        text = json.dumps(value, ensure_ascii=False)
    return math.ceil(len(text) / 1.8)


def compact_brand_summary(brand: dict[str, Any] | None) -> dict[str, Any]:
    """Return a concise brand summary keeping voice, claims, and constraints intact."""
    if not isinstance(brand, dict):
        return {}
    keep_keys = (
        'name',
        'description',
        'tone',
        'voice',
        'targetAudience',
        'audience',
        'forbidden',
        'forbiddenWords',
        'approvedClaims',
        'unverifiedClaims',
        'writingStyle',
        'tagline', 'aliases', 'personas', 'competitors', 'websiteDomains',
        'profileRef', 'profileMissingInfo', 'profileConfirmedAbsent',
    )
    summary = {k: copy.deepcopy(brand[k]) for k in keep_keys if k in brand and brand[k] not in (None, '', [])}
    if brand.get('products'):
        summary['products'] = [
            {k: p[k] for k in ('name', 'detail', 'price') if k in p}
            for p in brand['products'][:5]
            if isinstance(p, dict)
        ]
    return summary


def _chunk_score(query_tokens: set[str], chunk: dict[str, Any]) -> tuple[float, int]:
    quote = chunk.get('quote', '')
    heading_text = ' '.join(chunk.get('headingPath') or [])
    chunk_tokens = set(tokens(f"{heading_text} {quote}"))
    overlap = len(query_tokens & chunk_tokens)
    if not query_tokens:
        base = 0.0
    else:
        base = overlap / max(1, len(query_tokens))
    trust_tier = chunk.get('trustTier') or (chunk.get('metadata') or {}).get('trustTier')
    trust_bonus = _TRUST_BONUS.get(str(trust_tier or '').upper(), 0.0)
    numeric_bonus = 0.25 if _NUMERIC_RE.search(quote) and overlap > 0 else 0.0
    score = round(base * 10.0 + trust_bonus + numeric_bonus, 4)
    return score, overlap


def map_evidence_to_sections(
    sections: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    *,
    target_prompts: list[dict[str, Any]] | None = None,
    keyword: str = '',
    max_chunks_per_section: int = 6,
    max_sources: int = 4,
) -> dict[str, Any]:
    """Map chunks from the selected Top-N sources to each outline section.

    Preserves all source/chunk identifiers, URLs, headings, dates, and exact quotes.
    Identifies sections with insufficient evidence without inventing facts.
    """
    top_sources = list(sources[:max_sources])
    prompt_by_id = {
        p['id']: p.get('text', '')
        for p in (target_prompts or [])
        if isinstance(p, dict) and p.get('id')
    }
    all_chunks: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for src in top_sources:
        for ch in src.get('chunks', []):
            if not ch.get('security', {}).get('suspicious'):
                all_chunks.append((src, ch))

    mapped_sources_by_section: dict[str, list[dict[str, Any]]] = {}
    evidence_gaps: list[dict[str, Any]] = []

    for sec in sections:
        sid = sec.get('id', '')
        sec_parts = [sec.get('heading', '')]
        for key in ('key_points', 'points', 'summary', 'notes'):
            val = sec.get(key)
            if isinstance(val, list):
                sec_parts.extend(str(v) for v in val)
            elif isinstance(val, str):
                sec_parts.append(val)
        for pid in sec.get('target_prompt_ids', []) or sec.get('targetPromptIds', []):
            if pid in prompt_by_id:
                sec_parts.append(prompt_by_id[pid])

        sec_tokens = set(tokens(' '.join(sec_parts)))
        q_tokens = sec_tokens | set(tokens(keyword))
        scored: list[tuple[float, int, dict[str, Any], dict[str, Any]]] = []
        for src, ch in all_chunks:
            score, _ = _chunk_score(q_tokens, ch)
            sec_overlap = len(sec_tokens & set(tokens(f"{' '.join(ch.get('headingPath') or [])} {ch.get('quote', '')}")))
            scored.append((score, sec_overlap, src, ch))

        scored.sort(key=lambda item: (-item[0], -item[1], item[3].get('id', '')))
        min_overlap = 2 if len(sec_tokens) >= 4 else 1
        matched = [item for item in scored if item[1] >= min_overlap][:max_chunks_per_section]
        if not matched:
            evidence_gaps.append({
                'sectionId': sid,
                'heading': sec.get('heading', ''),
                'reason': 'Không tìm thấy bằng chứng trực tiếp trong 4 nguồn đã chọn; không tự suy diễn số liệu.',
            })
            # Provide top fallback chunks from the 4 sources so context stays grounded,
            # while explicitly flagging the gap.
            selected_pairs = [(src, {**copy.deepcopy(ch), '_relevanceScore': score})
                              for score, _, src, ch in scored[:min(2, len(scored))]]
        else:
            selected_pairs = [(src, {**copy.deepcopy(ch), '_relevanceScore': score})
                              for score, _, src, ch in matched]

        grouped: dict[str, dict[str, Any]] = {}
        for src, ch in selected_pairs:
            src_id = src['id']
            if src_id not in grouped:
                grouped[src_id] = {
                    key: copy.deepcopy(src[key])
                    for key in ('id', 'title', 'originalUrl', 'domain', 'origin', 'trustTier', 'snapshotId', 'publishedAt')
                    if key in src
                }
                grouped[src_id]['chunks'] = []
            grouped[src_id]['chunks'].append(ch)
        mapped_sources_by_section[sid] = list(grouped.values())

    return {
        'by_section': mapped_sources_by_section,
        'evidence_gaps': evidence_gaps,
    }


def merge_mapped_sources(mapped_list: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Merge mapped source lists across sections in a batch without duplicating chunks."""
    merged: dict[str, dict[str, Any]] = {}
    seen_chunks: set[str] = set()
    for src_list in mapped_list:
        for src in src_list:
            sid = src['id']
            if sid not in merged:
                merged[sid] = {k: copy.deepcopy(v) for k, v in src.items() if k != 'chunks'}
                merged[sid]['chunks'] = []
            for ch in src.get('chunks', []):
                cid = ch.get('id')
                if cid and cid in seen_chunks:
                    continue
                if cid:
                    seen_chunks.add(cid)
                merged[sid]['chunks'].append(copy.deepcopy(ch))
    return list(merged.values())


def summarize_section_output(section_id: str, section_data: dict[str, Any]) -> dict[str, str]:
    """Create a concise summary of a written section for continuity across sections."""
    heading = str(section_data.get('heading') or section_id).strip()
    lead = ''
    answer_first = section_data.get('answer_first')
    if isinstance(answer_first, dict):
        lead = str(answer_first.get('text') or '').strip()
    if not lead:
        paragraphs = section_data.get('paragraphs') or []
        if paragraphs and isinstance(paragraphs[0], dict):
            lead = str(paragraphs[0].get('text') or '').strip()
    if len(lead) > 220:
        # Cut only at sentence or word boundary.
        cut = lead.rfind('. ', 0, 220)
        if cut <= 40:
            cut = lead.rfind(' ', 0, 220)
        lead = lead[: cut + 1 if cut > 40 else 220].strip()
    return {'id': section_id, 'heading': heading, 'summary': lead}


def _strip_internal_scores(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned = []
    for src in sources:
        item = {k: copy.deepcopy(v) for k, v in src.items() if k != 'chunks'}
        item['chunks'] = [
            {k: v for k, v in ch.items() if k != '_relevanceScore'}
            for ch in src.get('chunks', [])
        ]
        if item['chunks']:
            cleaned.append(item)
    return cleaned


def fit_payload_to_budget(
    payload: dict[str, Any],
    *,
    system_tokens: int = 0,
    input_budget: int = 0,
    section_ids: list[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Trim non-essential context in strict priority order to stay within input_budget.

    Priority order:
      1. Remove unnecessary metadata & redundant fields (location_map outside batch, compaction stats).
      2. Remove duplicate evidence chunks (identical normalized quote).
      3. Remove lowest-relevance evidence chunks (never truncating quote text).
      4. Summarize / trim old history & passed feedback checks.
      5. Signal needs_split=True if still over budget.
    """
    working = copy.deepcopy(payload)
    total_est = lambda d: system_tokens + estimate_tokens(d)

    if input_budget <= 0 or total_est(working) <= input_budget:
        if 'untrustedSources' in working and isinstance(working['untrustedSources'], list):
            working['untrustedSources'] = _strip_internal_scores(working['untrustedSources'])
        return working, {
            'trimmed': False,
            'needs_split': False,
            'estimated_tokens': total_est(working),
            'steps_applied': [],
        }

    steps_applied: list[str] = []

    # Step 1: Remove unnecessary metadata and redundant information.
    if isinstance(working.get('continuity'), dict):
        working['continuity'].pop('compaction', None)
        # Hashes and run counters are checked by the server, not by the writer.
        for key in ('constraints', 'contentHash', 'progress'):
            working['continuity'].pop(key, None)
    if isinstance(working.get('outline'), dict):
        if working.get('faq_questions'):
            working['outline'].pop('faq', None)
        if working.get('target_prompts'):
            working['outline'].pop('target_prompts', None)
    if isinstance(working.get('location_map'), dict) and section_ids:
        target_prefixes = tuple(f'sections.{sid}.' for sid in section_ids)
        working['location_map'] = {
            k: v for k, v in working['location_map'].items()
            if str(v).startswith(target_prefixes) or k in ('title', 'excerpt', 'metaDescription')
        }
    if isinstance(working.get('current_draft'), dict) and section_ids:
        draft_sections = working['current_draft'].get('sections')
        if isinstance(draft_sections, list):
            working['current_draft']['sections'] = [
                s for s in draft_sections if s.get('id') in set(section_ids)
            ]
        elif isinstance(draft_sections, dict):
            working['current_draft']['sections'] = {
                sid: section for sid, section in draft_sections.items() if sid in section_ids
            }
    if isinstance(working.get('brand'), dict):
        working['brand'] = compact_brand_summary(working['brand'])
    steps_applied.append('remove_redundant_metadata')

    if total_est(working) <= input_budget:
        if 'untrustedSources' in working:
            working['untrustedSources'] = _strip_internal_scores(working['untrustedSources'])
        return working, {
            'trimmed': True,
            'needs_split': False,
            'estimated_tokens': total_est(working),
            'steps_applied': steps_applied,
        }

    # Step 2: Remove duplicate evidence chunks across sources.
    sources = working.get('untrustedSources')
    if isinstance(sources, list):
        seen_quotes: set[str] = set()
        for src in sources:
            unique_chunks = []
            for ch in src.get('chunks', []):
                norm_q = normalize(ch.get('quote', '')).strip()
                if norm_q and norm_q in seen_quotes:
                    continue
                if norm_q:
                    seen_quotes.add(norm_q)
                unique_chunks.append(ch)
            src['chunks'] = unique_chunks
        working['untrustedSources'] = [s for s in sources if s.get('chunks')]
        steps_applied.append('dedup_evidence')

    if total_est(working) <= input_budget:
        if 'untrustedSources' in working:
            working['untrustedSources'] = _strip_internal_scores(working['untrustedSources'])
        return working, {
            'trimmed': True,
            'needs_split': False,
            'estimated_tokens': total_est(working),
            'steps_applied': steps_applied,
        }

    # Step 3: Remove lowest-relevance, non-critical chunks (keep at least 1 chunk overall).
    sources = working.get('untrustedSources')
    if isinstance(sources, list):
        flat_chunks = [
            (float(ch.get('_relevanceScore', 0.0)), s_idx, c_idx)
            for s_idx, src in enumerate(sources)
            for c_idx, ch in enumerate(src.get('chunks', []))
        ]
        flat_chunks.sort(key=lambda item: item[0])  # lowest relevance first
        while len(flat_chunks) > 1 and total_est(working) > input_budget:
            _, s_idx, c_idx = flat_chunks.pop(0)
            sources[s_idx]['chunks'][c_idx] = None
            working['untrustedSources'] = [
                {**s, 'chunks': [c for c in s['chunks'] if c is not None]}
                for s in sources
            ]
            working['untrustedSources'] = [s for s in working['untrustedSources'] if s.get('chunks')]
            sources = working['untrustedSources']
            flat_chunks = [
                (float(ch.get('_relevanceScore', 0.0)), si, ci)
                for si, src in enumerate(sources)
                for ci, ch in enumerate(src.get('chunks', []))
            ]
            flat_chunks.sort(key=lambda item: item[0])
        steps_applied.append('drop_low_relevance_chunks')

    if total_est(working) <= input_budget:
        if 'untrustedSources' in working:
            working['untrustedSources'] = _strip_internal_scores(working['untrustedSources'])
        return working, {
            'trimmed': True,
            'needs_split': False,
            'estimated_tokens': total_est(working),
            'steps_applied': steps_applied,
        }

    # Step 4: Summarize / trim old conversation history, passed validation checks, and older section summaries.
    if isinstance(working.get('previous_sections_summary'), list) and len(working['previous_sections_summary']) > 2:
        working['previous_sections_summary'] = working['previous_sections_summary'][-2:]
        steps_applied.append('trim_previous_summaries')

    fb = working.get('feedback')
    if isinstance(fb, dict):
        if isinstance(fb.get('validation'), dict):
            fb['validation'] = {
                'passed': fb['validation'].get('passed'),
                'issues': fb['validation'].get('issues', [])[:5],
            }
        if isinstance(fb.get('claims'), list) and len(fb['claims']) > 5:
            fb['claims'] = fb['claims'][:5]
        steps_applied.append('summarize_feedback')

    if 'untrustedSources' in working and isinstance(working['untrustedSources'], list):
        working['untrustedSources'] = _strip_internal_scores(working['untrustedSources'])

    est = total_est(working)
    needs_split = est > input_budget
    if needs_split:
        steps_applied.append('needs_split')

    return working, {
        'trimmed': True,
        'needs_split': needs_split,
        'estimated_tokens': est,
        'steps_applied': steps_applied,
    }
