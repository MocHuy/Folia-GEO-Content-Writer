"""Bind missing citations using a completed, current server-owned report."""
import copy
import re
from itertools import combinations

from ...agent.article_text import blocks
from ...agent.evidence_policy import numerical_tier_sufficient
from ...agent.writer import article_steps
from ...shared.crypto_utils import clean, content_hash, evidence_hash, now
from .approval_gate import touch


BLOCK_PATH = re.compile(r'excerpt|content\.\d+\.(?:(?:paragraphs|list)\.\d+|table\.\d+\.\d+)')
CHECKS = ('subject', 'predicate', 'quantity', 'scope')


def citation_span(original, unit):
    if '.sentence.' not in unit['path']:
        return 0, len(original)
    index = int(unit['path'].rsplit('.', 1)[1]) * 2
    parts = re.split(r'(?<=[.!?])(\s+)', original)
    start = sum(map(len, parts[:index]))
    end = start + len(parts[index])
    # units() keeps trailing markers at the start of the next sentence. For
    # display, keep them with the sentence they follow, like the validator does.
    leading = re.match(r'(?:\[\d+\]\s+)+', parts[index]) if index else None
    trailing = re.match(r'(?:\s+\[\d+\])+', original[end:])
    return start + (leading.end() if leading else 0), end + (trailing.end() if trailing else 0)


def repair_citation_bindings(article):
    """Change only markers and reference metadata, never claims or their verdicts."""
    report = article.get('verification') or {}
    if (not article.get('writerContractVersion') or article.get('engine') != 'ai'
            or report.get('mode') != 'ai' or not report.get('complete') or report.get('phase') != 'complete'
            or report.get('contentHash') != content_hash(article)
            or report.get('contentVersion') != article.get('contentVersion')
            or report.get('evidenceHash') != evidence_hash(article)
            or report.get('claims') != article.get('claims')):
        return 0

    ids = article.get('sourceIds', [])
    bank = {(s['id'], c['id']): {**c, **{k: s[k] for k in ('domain', 'snapshotId', 'effectiveTrustTier', 'trustTier') if k in s}}
            for s in article.get('evidenceSources', []) if s['id'] in ids and s.get('origin') == 'web'
            for c in s['chunks'] if not c['security']['suspicious']}
    refs = article.get('citations', [])
    existing = {}
    for ref in refs:
        existing.setdefault(ref['location'], set()).add((ref['sourceId'], ref['chunkId']))
    text_blocks = dict(blocks(article))
    units = {u['id']: u for u in report['units']}
    insertions = {}
    additions = {}
    for claim in report['claims']:
        if (not claim.get('checked') or claim.get('verdict') != 'unverifiable'
                or claim.get('abstainReason') != 'citation_mismatch'):
            continue
        unit = units.get(claim.get('unitId'))
        if not unit or unit['path'] != (claim.get('location') or {}).get('path'):
            continue
        path = unit['path'].split('.sentence.')[0]
        if not BLOCK_PATH.fullmatch(path) or path not in text_blocks:
            continue
        if not claim.get('text') or claim['text'] not in clean(unit['text']):
            continue
        start, end = citation_span(text_blocks[path], unit)
        visible_markers = set(re.findall(r'\[\d+\]', text_blocks[path][start:end]))
        items = (claim.get('evidenceAssessment') or {}).get('items', [])
        if any(row.get('relation') == 'refutes' for row in items):
            continue
        supports = {}
        for item in items:
            pair = (item.get('sourceId'), item.get('evidenceId'))
            chunk = bank.get(pair)
            if (chunk and item.get('relation') == 'entails' and item.get('quote') == chunk['quote']
                    and all((item.get('checks') or {}).get(key) is True for key in CHECKS)):
                supports[pair] = chunk
        bound = existing.get(path, set())
        unbound = [pair for pair in supports if pair not in bound]
        numerical = claim.get('claimType') in {'numerical', 'quantitative'} or bool(re.search(r'\d', claim['text']))
        if numerical:
            cited = [supports[pair] for pair in supports if pair in bound]
            if numerical_tier_sufficient(cited):
                continue
            selected = next((group for size in (1, 2) for group in combinations(unbound, size)
                             if numerical_tier_sufficient(cited + [supports[pair] for pair in group])), ())
        else:
            selected = unbound[:1] if not bound.intersection(supports) else []
        for sid, cid in selected:
            additions[(path, sid, cid)] = {'location': path, 'sourceId': sid, 'chunkId': cid}
            marker = f'[{ids.index(sid) + 1}]'
            if marker not in visible_markers:
                insertions.setdefault(path, {}).setdefault(end, set()).add(marker)

    if not additions or len(refs) + len(additions) > 500:
        return 0
    article.setdefault('versions', []).append({**copy.deepcopy({k: article.get(k) for k in (
        'title', 'excerpt', 'content', 'citations', 'faq', 'steps', 'claims', 'contentHash', 'contentVersion',
        'verification', 'approval')}), 'at': now()})
    for path, offsets in insertions.items():
        before = after = text_blocks[path]
        for end, markers in sorted(offsets.items(), reverse=True):
            ordered = sorted(markers, key=lambda marker: int(marker[1:-1]))
            after = after[:end] + ' ' + ' '.join(ordered) + after[end:]
        if path == 'excerpt':
            article['excerpt'] = after
            continue
        _, i, field, *indexes = path.split('.')
        section = article['content'][int(i)]
        first, *rest = map(int, indexes)
        if rest:
            section[field][first][rest[0]] = after
        else:
            section[field][first] = after
        if field == 'paragraphs':
            for faq in article.get('faq', []):
                if faq['question'] == section['heading'] and faq['answer'] == before:
                    faq['answer'] = after

    article['citations'] = [*refs, *additions.values()]
    if any('.list.' in path for path in insertions) and article.get('steps'):
        article['steps'] = article_steps(article['content'])
    touch(article)
    return len(additions)
