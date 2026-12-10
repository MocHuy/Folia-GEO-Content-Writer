"""Version-bound verification and approval; no oracle labels."""
import re
import copy
from uuid import uuid4
from ..shared.crypto_utils import clean, content_hash, digest, evidence_hash, now
from ..domains.editorial import (
    units,
    claim,
    touch,
    invalidate,
    reasons,
    can_approve,
    approve,
    approval_current,
)

POLICY_VERSION = 'grounding-python-v2'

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


def begin(a, mode='ai'):
    from ..domains.editorial.verification_cache import remember, seed
    remember(a)
    touch(a)
    report = {'id': str(uuid4()), 'policyVersion': POLICY_VERSION, 'mode': mode, 'contentHash': content_hash(a), 'contentVersion': a['contentVersion'], 'evidenceHash': evidence_hash(a), 'complete': False, 'phase': 'extracting', 'units': units(a) if mode == 'ai' else [], 'classifications': {}, 'claims': []}
    a['verification'] = report
    if mode == 'ai':
        seed(a, report)
    a['claims'] = copy.deepcopy(report['claims'])
    return report

def stamp_demo(a):
    claims = a.get('claims', [])
    report = begin(a, 'demo-fixture')
    report.update(claims=claims, complete=True, phase='complete', checkedAt=now())
    a['claims'] = claims


