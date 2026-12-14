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
        schema = obj({path: obj({'text': STR, 'reason': STR,
                                'citations': {'type': 'array', 'maxItems': 3, 'uniqueItems': True, 'items': REF}})
                      for path in batch})
        payload = dict(instruction=instruction, brand=brand, scope=scope,
                       article=dict(blocks(article)), selected={path: original[path] for path in batch},
                       untrustedSources=safe_sources)
        for attempt in range(3):
            try:
                response = client.json(
                    system=POLICY + '\nLàm mới bài đã đăng theo yêu cầu người dùng, giữ cấu trúc. '
                    'Chỉ trả các vị trí được chọn. Giữ nguyên văn nếu chưa cần đổi. '
                    'Mỗi phần sửa cần lý do; chỉ dùng sourceId/chunkId thực sự hỗ trợ nội dung. '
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
                for path, item in data.items():
                    refs = [(r['sourceId'], r['chunkId']) for r in item['citations']]
                    if any(pair not in bank for pair in refs):
                        raise ValueError('Citation phải trỏ source/chunk có thật và an toàn.')
                    if any(has_phrase(item['text'], term) for term in forbidden if term.strip()):
                        raise ValueError('Nội dung còn từ cấm theo hồ sơ thương hiệu.')
                    if clean(item['text']) != clean(original[path]):
                        numbers = re.findall(r'\d+(?:[.,]\d+)*', clean(item['text']))
                        evidence_numbers = re.findall(r'\d+(?:[.,]\d+)*', ' '.join(bank[p]['quote'] for p in refs))
                        if any(n not in evidence_numbers for n in numbers):
                            raise ValueError('Số liệu mới phải có trong các đoạn nguồn được trích dẫn.')
                break
            except (ValueError, KeyError, TypeError) as error:
                if isinstance(error, ProviderError) and error.code != 'invalid_output':
                    raise
                if attempt == 2:
                    raise ProviderError('invalid_output', 'AI chưa tạo được bản làm mới hợp lệ sau ba lần thử.') from None
                payload = repair_data(payload, error)
        for path, item in data.items():
            if clean(item['text']) == clean(original[path]):
                continue
            refs = item['citations']
            markers = ' '.join(f'[{source_ids.index(sid) + 1}]' for sid in dict.fromkeys(r['sourceId'] for r in refs))
            changes.append(dict(id=uuid4().hex, location=path, before=original[path],
                                after=(clean(item['text']) + ' ' + markers).strip(), reason=item['reason'],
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
