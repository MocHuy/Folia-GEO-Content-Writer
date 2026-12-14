"""Draft normalization and deterministic content validation."""
import copy
import re
from backend.contracts.llm_contracts import ProviderError, validate
from .schemas import SCHEMAS

def writer_schema(sources):
    """Constrain references to this run's evidence, without mutating shared schemas."""
    ids = list(dict.fromkeys(source['id'] for source in sources))
    if not ids:
        raise ProviderError('missing_sources', 'Chưa có nguồn tài liệu để viết bài.')
    schema = copy.deepcopy(SCHEMAS['draft'])
    section = schema['properties']['sections']['items']['properties']
    section['sourceIds']['items']['enum'] = ids
    section['paragraphs']['items']['properties']['sourceIds']['items']['enum'] = ids
    return schema

def word_count(content):
    return len(' '.join((' '.join([s['heading']] + s['paragraphs'] + s.get('list', []) + [v for row in s.get('table', []) for v in row]) for s in content)).split())

def draft_issues(a):
    body = ' '.join([a['title'], a.get('excerpt', '')] + [v for s in a['content'] for v in [s['heading']] + s['paragraphs'] + s.get('list', []) + [c for row in s.get('table', []) for c in row]])
    result = [f'Có từ bị cấm: {w.strip()}.' for w in a['brandSnapshot']['forbidden'].split(',') if w.strip() and w.strip().lower() in body.lower()]
    if any((int(n) < 1 or int(n) > len(a['sourceIds']) for n in re.findall('\\[(\\d+)\\]', body))):
        result.append('Có citation không có nguồn.')
    if not re.search('\\[\\d+\\]', body):
        result.append('Bài chưa có citation.')
    if not 800 <= a.get('wordCount', 0) <= 2000:
        result.append('Bài chưa đạt 800 đến 2.000 từ.')
    if not any((s.get('table') for s in a['content'])):
        result.append('Bài chưa có bảng.')
    return result

def materialize(raw, sources):
    validate(SCHEMAS['draft'], raw, 'Writer')
    ids = [s['id'] for s in sources]

    def refs(values):
        if any((v not in ids for v in values)):
            raise ProviderError('unknown_sources', 'AI gắn mã nguồn không nằm trong tài liệu được cung cấp; bản thảo đã bị từ chối.')
        return ' '.join((f'[{ids.index(v) + 1}]' for v in dict.fromkeys(values)))
    content = []
    for s in raw['sections']:
        ref = refs(s['sourceIds'])
        table = copy.deepcopy(s['table'])
        if table and table[0]:
            table[0][0] = (table[0][0] + ' ' + ref).strip()
        content.append({'heading': s['heading'], 'paragraphs': [(re.sub('\\[\\d+\\]', '', p['text']).strip() + ' ' + refs(p['sourceIds'])).strip() for p in s['paragraphs']], 'list': [(v + ' ' + ref).strip() for v in s['list']], 'table': table})
    return {'excerpt': raw['excerpt'], 'content': content}
