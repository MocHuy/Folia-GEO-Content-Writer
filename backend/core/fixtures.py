"""Deterministic demo fixtures and workflow. Never calls a model provider."""
import copy
import json
from backend.paths import ROOT
from backend.agent.retrieval import retrieve
from backend.agent.content import invalidate, touch, stamp_demo, now
from backend.agent.workflow import log, word_count
from backend.agent.writer import begin_run
from backend.agent.events import begin_activity
TEMPLATE = json.loads((ROOT / 'data/runtime/demo-workspace.json').read_text(encoding='utf-8-sig'))

def ground_demo(a):
    sources = {s['id']: s for s in a.get('evidenceSources', [])}
    for c in a.get('claims', []):
        if c['verdict'] != 'supported':
            continue
        s = sources.get(c.get('sourceId'))
        chunk = next((b for b in s.get('chunks', []) if b['quote'] == c['quote'] and (not b['security']['suspicious'])), None) if s else None
        if chunk:
            c.update(evidenceIds=[chunk['id']], evidence=[chunk], checked=True)
        else:
            c.update(verdict='unverifiable', checked=False, evidenceIds=[])
    stamp_demo(a)

def start(a, brand):
    for key in ('stageBudgets', 'budgetStage', 'researchCheckpoint', 'researchAnswers', 'writerCheckpoint', 'domainRetryCheckpoint', 'repairCitationBindings', 'supervisor', 'supervisorGuidance', 'lastCitationRepairKey', 'outlineRepairRequest', 'outlineRepairedBySupervisor'):
        a.pop(key, None)
    begin_run(a)
    for key in ('outline', 'writerFeedback', 'writerValidation', 'citations', 'writerContractVersion'):
        a.pop(key, None)
    a.update(status='researching', progress=2, stageIndex=-1, score=None, claims=[], validationIssues=[], review=None, llmCalls=[], runCallCount=0, revisionCount=0, lastError=None, lastFailure=None, evidenceSources=[], researchResult=None, brandSnapshot=copy.deepcopy(brand), updatedAt=now())
    invalidate(a)
    a.pop('editorialRequest', None)
    a.pop('webResearch', None)
    a.pop('researchQueries', None)
    touch(a)
    begin_activity(a, 'Bắt đầu tạo bài.' if a.get('engine') == 'ai' else 'Bắt đầu quy trình dữ liệu mẫu.')

def demo_step(a, state):
    stage = a.get('stageIndex', -1) + 1
    a['stageIndex'] = stage
    a['updatedAt'] = now()
    if stage == 0:
        from backend.domains.knowledge.article_sources import source_is_active
        sources = list(filter(source_is_active(a), state['sources']))
        r = retrieve(sources, a['title'] + ' ' + a.get('keyword', ''), brand=a['brandSnapshot'], top_k=16)
        a.update(researchResult=r, evidenceSources=r['sources'], sourceIds=[s['id'] for s in r['sources']], status='researching', progress=20)
    elif stage == 1:
        content = copy.deepcopy(TEMPLATE['articles'][0]['content'])
        old_ids = TEMPLATE['articles'][0]['sourceIds']
        ids = a['sourceIds']

        def refs(text):
            import re

            def replace(m):
                i = int(m[1]) - 1
                sid = old_ids[i] if 0 <= i < len(old_ids) else None
                return f'[{ids.index(sid) + 1}]' if sid in ids else ''
            return re.sub('\\[(\\d+)\\]', replace, text)
        for s in content:
            s['paragraphs'] = [refs(v) for v in s['paragraphs']]
        content[0]['paragraphs'][0] = a['title'] + ': ' + content[0]['paragraphs'][0]
        a.update(content=content, excerpt=content[0]['paragraphs'][0], status='writing', progress=48, claims=[])
        for original in TEMPLATE['articles'][0]['claims']:
            source = next((s for s in a['evidenceSources'] if s['id'] == original['sourceId']), None)
            b = next((b for b in source['chunks'] if b['quote'] == original['quote']), None) if source else None
            if b:
                a['claims'].append({**copy.deepcopy(original), 'evidenceIds': [b['id']], 'evidence': [b], 'checked': True})
        a['wordCount'] = word_count(content)
        touch(a)
    elif stage == 2:
        a.update(status='checking', progress=78, score=92, aiDisclosure=True)
        ground_demo(a)
    else:
        a.update(status='review', progress=100)
    log(a, ['research', 'writer', 'fact-check', 'approval'][min(stage, 3)], 'Bước dữ liệu mẫu; không phải kết quả LLM.', 'approval' if stage >= 3 else 'info')
