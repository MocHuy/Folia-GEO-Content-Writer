"""Generate reviewable edits for existing article blocks through the configured model."""
import copy
import json
import re
from uuid import uuid4

from ...agent.article_text import blocks, has_phrase
from ...agent.retrieval import POLICY
from ...agent.schemas import STR, obj
from ...agent.writer import load_skills
from ...agent.writer_contracts import REF, validate_source_limits
from backend.contracts.llm_contracts import ProviderError, repair_data, validate
from ...shared.crypto_utils import clean, evidence_hash, now
from .refresh_service import RefreshDomainError, build_refresh_proposal


# Markers stay with the sentence they cite, so an untouched sentence keeps its source.
_BOUNDARY = re.compile(r'[.!?\u2026](?:\s*\[\d+\])*(\s+)(?!\[\d+\])')
_ABBREVIATION = re.compile(r'(?<!\w)(?:TP|Q|PGS|GS|TS|ThS|BS|Dr|Mr|Mrs|Ms)\.$')


def sentence_spans(block):
    spans, start = [], 0
    for match in _BOUNDARY.finditer(block):
        if _ABBREVIATION.search(block[:match.start(1)]):
            continue
        spans.append((start, match.start(1)))
        start = match.end(1)
    spans.append((start, len(block)))
    return spans


def _plain(sentence):
    return clean(re.sub(r'\s*\[\d+\]', '', sentence))


def _splice(block, spans, replacements):
    """Swap only the edited spans; every other character of the block is copied as is."""
    out, cursor = '', 0
    for index, (start, end) in enumerate(spans):
        gap = block[cursor:start]
        if index not in replacements:
            out += gap + block[start:end]
        elif replacements[index]:
            out += gap + replacements[index]
        cursor = end
    return (out + block[cursor:]).strip()


def generate_refresh(article, sources, brand, client, *, scope, selected, instruction):
    original = dict(blocks(article))
    if scope not in ('all', 'selected'):
        raise RefreshDomainError('Chọn làm mới toàn bài hoặc phần được chọn.')
    paths = list(original) if scope == 'all' else selected
    if (not isinstance(paths, list) or not paths
            or any(not isinstance(path, str) or path not in original for path in paths)
            or len(paths) != len(set(paths))):
        raise RefreshDomainError('Chọn ít nhất một phần hợp lệ trong bài.')
    bank = {(s['id'], c['id']): c for s in sources for c in s.get('chunks', [])
            if not c.get('security', {}).get('suspicious')}
    if not bank:
        raise RefreshDomainError('Cần bổ sung nguồn có đoạn bằng chứng an toàn trước khi AI làm mới.')
    source_ids = list(dict.fromkeys(article.get('sourceIds', []) + [s['id'] for s in sources]))
    safe_sources = []
    for source in sources:
        safe_sources.append({
            'id': source['id'], 'title': source['title'],
            'originalUrl': source.get('originalUrl'),
            'chunks': [{'id': c['id'], 'quote': c['quote']} for c in source.get('chunks', [])
                       if not c.get('security', {}).get('suspicious')],
        })
    source_map = {s['id']: s for s in sources}
    changes = []
    calls = 0
    skills = load_skills()
    for offset in range(0, len(paths), 4):
        batch = paths[offset:offset + 4]
        spans = {path: sentence_spans(original[path]) for path in batch}
        edit = obj({'sentence': {'type': 'integer', 'minimum': 1}, 'text': STR, 'reason': STR,
                    'citations': {'type': 'array', 'maxItems': 3, 'uniqueItems': True, 'items': REF}})
        schema = obj({path: obj({'edits': {'type': 'array', 'maxItems': len(spans[path]), 'items': edit}})
                      for path in batch})
        numbered = {path: [{'sentence': i + 1, 'text': _plain(original[path][start:end])}
                           for i, (start, end) in enumerate(spans[path])] for path in batch}
        payload = dict(instruction=instruction, brand=brand, scope=scope,
                       article=dict(blocks(article)), selected=numbered,
                       untrustedSources=safe_sources)
        for attempt in range(3):
            try:
                response = client.json(
                    system=POLICY + '\nLàm mới bài đã đăng theo yêu cầu người dùng, giữ cấu trúc. '
                    'Mỗi vị trí được chọn đã được đánh số từng câu. Chỉ trả trong edits những câu đã lỗi thời, '
                    'bị nguồn bác bỏ hoặc người dùng yêu cầu đổi; câu còn đúng thì không đưa vào edits. '
                    'text là câu thay thế cho đúng một câu, không gộp câu bên cạnh. Trả text rỗng để bỏ câu. '
                    'Mỗi câu sửa cần lý do; chỉ dùng sourceId/chunkId thực sự hỗ trợ câu đó. '
                    'Không gõ marker [n]; server gắn citation. Không bịa số liệu hay dữ kiện còn thiếu. '
                    'Nêu nguồn mâu thuẫn trong lý do và bỏ khẳng định chưa đủ căn cứ.\n' + skills,
                    user=json.dumps(payload, ensure_ascii=False), schema=schema,
                    name='article_refresh', maxTokens=4000)
                calls += 1
                data = response['data']
                validate(schema, data)
                validate_source_limits(data, sources)
                forbidden = brand.get('forbiddenTerms', brand.get('forbidden', []))
                if isinstance(forbidden, str):
                    forbidden = re.split('[,;\n]', forbidden)
                results = {}
                for path, item in data.items():
                    block, replacements, applied, seen = original[path], {}, [], set()
                    for change in item['edits']:
                        index = change['sentence'] - 1
                        if index >= len(spans[path]) or index in seen:
                            raise ValueError('Số thứ tự câu không hợp lệ hoặc bị lặp.')
                        seen.add(index)
                        refs = [(r['sourceId'], r['chunkId']) for r in change['citations']]
                        if any(pair not in bank for pair in refs):
                            raise ValueError('Citation phải trỏ source/chunk có thật và an toàn.')
                        sentence = block[slice(*spans[path][index])]
                        replacement = _plain(change['text'])
                        if replacement == _plain(sentence):
                            continue
                        if any(has_phrase(replacement, term) for term in forbidden if term.strip()):
                            raise ValueError('Nội dung còn từ cấm theo hồ sơ thương hiệu.')
                        numbers = re.findall(r'\d+(?:[.,]\d+)*', replacement)
                        evidence_numbers = re.findall(r'\d+(?:[.,]\d+)*', ' '.join(bank[p]['quote'] for p in refs))
                        if any(n not in evidence_numbers for n in numbers):
                            raise ValueError('Số liệu mới phải có trong các đoạn nguồn được trích dẫn.')
                        markers = ' '.join(f'[{source_ids.index(sid) + 1}]' for sid in dict.fromkeys(r[0] for r in refs))
                        replacements[index] = (replacement + ' ' + markers).strip() if replacement else ''
                        applied.append(dict(sentence=index + 1, before=sentence, after=replacements[index],
                                            reason=change['reason'], citations=copy.deepcopy(change['citations'])))
                    if not replacements:
                        continue
                    after = _splice(block, spans[path], replacements)
                    if not after:
                        raise ValueError('Không được xóa trống cả đoạn.')
                    results[path] = (after, applied, len(replacements) < len(spans[path]))
                break
            except (ValueError, KeyError, TypeError) as error:
                if isinstance(error, ProviderError) and error.code != 'invalid_output':
                    raise
                if attempt == 2:
                    raise ProviderError('invalid_output', 'AI chưa tạo được bản làm mới hợp lệ sau ba lần thử.') from None
                payload = repair_data(payload, error)
        for path, (after, applied, keeps_sentences) in results.items():
            refs = list({(r['sourceId'], r['chunkId']): r for e in applied for r in e['citations']}.values())
            changes.append(dict(id=uuid4().hex, location=path, before=original[path], after=after,
                                reason=' '.join(dict.fromkeys(e['reason'] for e in applied)),
                                edits=applied, keepsSentences=keeps_sentences,
                                categories=['ai_refresh'], citations=copy.deepcopy(refs),
                                evidence=[dict(sourceId=r['sourceId'], chunkId=r['chunkId'],
                                               quote=bank[(r['sourceId'], r['chunkId'])]['quote'],
                                               title=source_map[r['sourceId']]['title']) for r in refs]))
    proposal = build_refresh_proposal(article, sources, brand)
    paragraphs = {p for p in original if '.paragraphs.' in p}
    ratio = len(paragraphs & {c['location'] for c in changes}) / max(len(paragraphs), 1)
    decision = 'keep' if not changes else ('rewrite' if scope == 'all' or ratio > .3 else 'patch')
    proposal.update(changes=changes, decision=decision, changedBlockRatio=ratio, requiresWriter=False,
                    origin='ai', model=client.model, scope=scope, instruction=instruction,
                    selectedLocations=paths, generatedAt=now(), modelCalls=calls, sourceIds=source_ids,
                    baseEvidenceHash=evidence_hash(article))
    return proposal
