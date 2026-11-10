"""Version-bound verification and approval; no oracle labels."""
import re
from datetime import datetime, timezone
from uuid import uuid4
from .retrieval import digest
POLICY_VERSION = 'grounding-python-v2'

def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')

def clean(text):
    return re.sub('\\s+', ' ', re.sub('\\[\\d+\\]', '', text)).strip()

def location_from_path(path, a):
    parts = path.split('.')
    heading = 'title'
    p_idx = 0
    s_idx = 0
    if parts[0] == 'excerpt':
        heading = 'excerpt'
        s_idx = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    elif parts[0] == 'content' and len(parts) > 1 and parts[1].isdigit():
        sec_idx = int(parts[1])
        if sec_idx < len(a.get('content', [])):
            heading = a['content'][sec_idx].get('heading', f'Phần {sec_idx + 1}')
        if len(parts) > 3 and parts[2] in ('paragraphs', 'list', 'table') and parts[3].isdigit():
            p_idx = int(parts[3])
        if len(parts) > 5 and parts[4] == 'sentence' and parts[5].isdigit():
            s_idx = int(parts[5])
        elif len(parts) > 4 and parts[4].isdigit():
            s_idx = int(parts[4])
    return {
        'heading': heading,
        'paragraphIndex': p_idx,
        'sentenceIndex': s_idx,
        'path': path,
    }

def content_hash(a):
    fields = ('title', 'excerpt', 'keyword', 'intent', 'aiDisclosure', 'content')
    return digest({**{k: a.get(k) for k in fields}, **{k: a[k] for k in ('faq', 'steps', 'metaDescription', 'secondaryKeywords', 'targetPrompts', 'citations', 'outline', 'writerMissingInfo') if k in a}})

def evidence_hash(a):
    return digest(a.get('evidenceSources', []))

def invalidate(a):
    prev = a.get('verification')
    if prev and prev.get('complete'):
        import copy
        hist = a.setdefault('verificationHistory', [])
        if not any(h.get('id') == prev.get('id') for h in hist):
            hist.append(copy.deepcopy(prev))
    a.update(verification=None, approval=None, approvedAt=None)
    for key in ('schemaResult', 'editorReview', 'writerValidation', 'n5SubmissionId', 'n5ApprovalId'):
        a.pop(key, None)

def touch(a):
    h = content_hash(a)
    if a.get('contentHash') != h:
        a['contentVersion'] = a.get('contentVersion', 0) + 1
        a['contentHash'] = h
        invalidate(a)
        a['contentModifiedAt'] = now()
    return h

def units(a):
    result = []

    def add(path, text, category, context=None):
        if clean(text):
            ctx = text if context is None else context
            result.append({'id': 'u:' + digest({'path': path, 'text': text, 'context': ctx})[:24], 'path': path, 'text': text, 'context': ctx, 'category': category, 'numerical': bool(re.search('\\d', clean(text)))})

    def sentences(path, text, category):
        for i, part in enumerate(re.split('(?<=[.!?])\\s+', text)):
            add(f'{path}.sentence.{i}', part, category, text)
    add('title', a['title'], 'title')
    sentences('excerpt', a.get('excerpt', ''), 'excerpt')
    for i, s in enumerate(a['content']):
        add(f'content.{i}.heading', s['heading'], 'heading')
        for field, cat in [('paragraphs', 'paragraph'), ('list', 'list')]:
            for j, text in enumerate(s.get(field, [])):
                sentences(f'content.{i}.{field}.{j}', text, cat)
        table = s.get('table', [])
        for r, row in enumerate(table):
            ctx = ' | '.join(row) if r == 0 else '; '.join((f'{(table[0][c] if c < len(table[0]) else c + 1)}: {v}' for c, v in enumerate(row)))
            for c, text in enumerate(row):
                add(f'content.{i}.table.{r}.{c}', text, 'table', ctx)
    return result

def claim(unit, text=None):
    text = clean(text if text is not None else unit['text'])
    has_num = bool(re.search(r'\d', text))
    c_type = 'numerical' if has_num else 'qualitative'
    return {
        'id': 'claim:' + digest({'unitId': unit['id'], 'text': text})[:24],
        'unitId': unit['id'],
        'claimType': c_type,
        'text': text,
        'importance': 'important',
        'verdict': 'unverifiable',
        'action': 'rewrite' if has_num else 'keep',
        'checked': False,
        'sourceId': None,
        'quote': '',
        'evidenceIds': [],
        'evidence': [],
    }

def begin(a, mode='ai'):
    touch(a)
    report = {'id': str(uuid4()), 'policyVersion': POLICY_VERSION, 'mode': mode, 'contentHash': content_hash(a), 'contentVersion': a['contentVersion'], 'evidenceHash': evidence_hash(a), 'complete': False, 'phase': 'extracting', 'units': units(a) if mode == 'ai' else [], 'classifications': {}, 'claims': []}
    a['verification'] = report
    a['claims'] = []
    return report

def stamp_demo(a):
    claims = a.get('claims', [])
    report = begin(a, 'demo-fixture')
    report.update(claims=claims, complete=True, phase='complete', checkedAt=now())
    a['claims'] = claims

def reasons(a):
    r = a.get('verification')
    if not r:
        return ['Chưa có kiểm chứng cho phiên bản hiện tại.']
    errors = []
    if r.get('policyVersion') not in (POLICY_VERSION, 'grounding-python-v1'):
        errors.append('Chính sách kiểm chứng đã đổi; cần kiểm lại.')
    if r.get('contentHash') != content_hash(a) or r.get('contentVersion') != a.get('contentVersion'):
        errors.append('Nội dung đã đổi sau khi kiểm chứng.')
    if r.get('evidenceHash') != evidence_hash(a):
        errors.append('Bằng chứng đã đổi sau khi kiểm chứng.')
    if not r.get('complete') or r.get('phase') != 'complete':
        errors.append(r.get('uncheckedReason', 'Chưa kiểm đủ tất cả batch.'))
    if a.get('engine') == 'ai':
        expected = units(a)
        if r.get('mode') != 'ai' or expected != r.get('units'):
            errors.append('Kế hoạch kiểm chứng không khớp nội dung.')
        if any((u['id'] not in r.get('classifications', {}) for u in expected)):
            errors.append('Còn đơn vị nội dung chưa được xét.')
        planned = [cid for v in r.get('classifications', {}).values() for cid in v['claimIds']]
        if any((not any((c['id'] == cid and c.get('checked') for c in r['claims'])) for cid in planned)):
            errors.append('Còn claim chưa kiểm.')
    if not r['claims'] or any((not c.get('checked') or c['verdict'] != 'supported' for c in r['claims'])):
        errors.append('Còn khẳng định chưa đủ nguồn, mâu thuẫn hoặc chưa kiểm.')
    if r['claims'] != a.get('claims'):
        errors.append('Claim hiển thị không khớp báo cáo.')
    bank = {c['id']: c for s in a.get('evidenceSources', []) for c in s.get('chunks', [])}
    for c in r['claims']:
        if c['verdict'] != 'supported':
            continue
        ids = c.get('evidenceIds', [])
        if not ids or any((i not in bank or bank[i]['security']['suspicious'] for i in ids)):
            errors.append('Thiếu đoạn bằng chứng hợp lệ.')
            break
        if c['quote'] != '\n'.join((bank[i]['quote'] for i in ids)) or c.get('sourceId') != bank[ids[0]]['sourceId']:
            errors.append('Quote/source không khớp snapshot.')
            break
    return list(dict.fromkeys(errors))

def can_approve(a):
    errors = []
    if a['status'] != 'review':
        errors.append('Bài chưa ở trạng thái chờ duyệt.')
    if not a.get('aiDisclosure'):
        errors.append('Thiếu nhãn nội dung có AI hỗ trợ.')
    if not a.get('content'):
        errors.append('Bài chưa có nội dung.')
    if a.get('engine') == 'ai':
        errors += a.get('validationIssues', [])
        if a.get('writerContractVersion'):
            editor = a.get('editorReview')
            if not editor or editor['contentHash'] != content_hash(a) or editor['verdict'] != 'pass':
                errors.append('Editor toàn bài chưa đạt cho phiên bản hiện tại.')
        unresolved_nums = [
            c['text'] for c in a.get('claims', [])
            if (c.get('claimType') == 'numerical' or bool(re.search(r'\d', c.get('text', ''))))
            and c.get('verdict') != 'supported'
        ]
        if unresolved_nums:
            errors.append('Còn khẳng định số liệu chưa đủ nguồn hoặc mâu thuẫn sau vòng sửa. Cần người biên tập quyết định.')
    return errors + reasons(a)

def approve(a, actor='local-editor'):
    if reasons(a):
        raise ValueError(' '.join(reasons(a)))
    r = a['verification']
    a['approval'] = {'contentHash': content_hash(a), 'contentVersion': a['contentVersion'], 'verificationId': r['id'], 'evidenceHash': r['evidenceHash'], 'at': now(), 'actor': actor}
    a['approvedAt'] = a['approval']['at']

def approval_current(a):
    p = a.get('approval')
    r = a.get('verification')
    return bool(p and r and (p['contentHash'] == content_hash(a)) and (p['contentVersion'] == a.get('contentVersion')) and (p['verificationId'] == r['id']) and (p['evidenceHash'] == evidence_hash(a)) and (not reasons(a)))
