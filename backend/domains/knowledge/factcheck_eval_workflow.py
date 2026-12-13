"""Replay frozen drafts through the production checker/Writer workflow."""
import copy

from ...agent.content import content_hash, evidence_hash
from ...agent.workflow import advance
from ...shared.crypto_utils import digest
from .factcheck_eval_metrics import final_state


def replay(article, client, *, max_calls=32, native=False, observe=None):
    # No Store, repository, credentials, gold or search tools are in this state.
    article = copy.deepcopy(article)
    if not native:
        article['verificationScope'] = 'frozen-claim-review'
    article.update(engine='ai', status='checking', stageIndex=1, revisionCount=0,
                   runCallCount=0, maxRunCalls=max_calls, verification=None,
                   verificationHistory=[], validationIssues=[], aiDisclosure=True,
                   keyword=article.get('keyword', article['title']),
                   brandSnapshot={'name': 'UC-04', 'description': 'Đối chiếu nguồn đóng băng',
                                  'audience': 'Người đọc', 'voice': 'Rõ ràng', 'forbidden': ''},
                   outline={'title': article['title'], 'sections': [
                       {'heading': s['heading'], 'points': []} for s in article['content']]})
    if native:
        prompts = [{'id': 'topic', 'text': article['title']}]
        article.update(writerContractVersion=1, targetPrompts=prompts, intent='informational',
                       citations=[], faq=[], writerMissingInfo=[], editorRevisionCount=0)
        for i, section in enumerate(article['content']):
            section.update(id=f'section-{i}', level=2, format='paragraph', targetPromptIds=['topic'])
        article['outline'] = {
            'title': article['title'], 'meta_description': article['title'],
            'primary_keyword': article['keyword'], 'secondary_keywords': [], 'target_prompts': prompts,
            'sections': [{'id': s['id'], 'heading': s['heading'], 'level': 2, 'format': 'paragraph',
                          'answer_first': next(iter(s.get('paragraphs', [])), s['heading']),
                          'points': [], 'needs_citation': True, 'target_prompt_ids': ['topic']}
                         for s in article['content']],
            'faq': [{'question': q, 'target_prompt_ids': ['topic']} for q in
                    ('Nguồn xác nhận điều gì?', 'Thông tin nào còn thiếu?', 'Phạm vi thông tin là gì?', 'Cần đối chiếu điều gì?')]}
    original_sources = digest(article['evidenceSources'], sort_keys=True)
    rounds, drafts = [], []
    error = None
    def publish(message):
        if not observe:
            return
        current = article.get('verification') or {}
        history = copy.deepcopy(article.get('verificationHistory', []))
        if current and not any(r['id'] == current['id'] for r in history):
            history.append({**copy.deepcopy(current), 'round': article['revisionCount'] + 1})
        observe({'message': message, 'claims': copy.deepcopy(article.get('claims', [])),
                 'rounds': history, 'drafts': copy.deepcopy(drafts),
                 'revisionChanges': copy.deepcopy(article.get('revisionChanges', [])),
                 'revisionRequests': copy.deepcopy(article.get('revisionRequests', [])),
                 'phase': 'editing' if article['stageIndex'] == 0 else 'checking'})

    try:
        for _ in range(max_calls * 3):
            if article['stageIndex'] == 1:
                draft_hash = content_hash(article)
                if not any(d['round'] == article['revisionCount'] + 1 for d in drafts):
                    drafts.append({'contentHash': draft_hash, 'evidenceHash': evidence_hash(article),
                                   'round': article['revisionCount'] + 1,
                                   'draft': {k: copy.deepcopy(article.get(k)) for k in ('title', 'excerpt', 'content')}})
            publish('Đang xử lý bài viết.')
            advance(article, {'sources': article['evidenceSources'], 'articles': []}, client,
                    observe=(lambda event: publish(event['message'])) if observe else None)
            publish('Đã cập nhật kết quả kiểm chứng.')
            for report in article.get('verificationHistory', []):
                if not any(r['id'] == report['id'] for r in rounds):
                    rounds.append(copy.deepcopy(report))
            if article['status'] in {'review', 'human_decision_required'} and article['stageIndex'] >= (3 if native else 2):
                break
        else:
            error = 'workflow_step_budget'
    except Exception as exc:
        # Provider error messages and raw payloads can contain credentials.
        error = getattr(exc, 'code', type(exc).__name__)
    first = rounds[0] if rounds else article.get('verification') or {}
    final = article.get('verification') or {}
    if not final.get('complete') and not error:
        error = 'incomplete_verification'
    if len(rounds) > 2:
        error = 'factcheck_round_limit'
    return {'claims': first.get('claims', []), 'rounds': rounds, 'drafts': drafts,
            'workflowPath': 'native-writer-editor' if native else 'claim-report-revision',
            'finalCheck': final_state(article, final), 'finalStatus': article['status'],
            'error': error, 'usage': copy.deepcopy(article.get('llmCalls', [])),
            'providerCalls': article['runCallCount'],
            'writerTrace': copy.deepcopy(article.get('writerTrace', [])),
            'revisionRequests': copy.deepcopy(article.get('revisionRequests', [])),
            'revisionChanges': copy.deepcopy(article.get('revisionChanges', [])),
            'workflowTrace': copy.deepcopy(article.get('trace', [])),
            'permissions': {'sourceBankUnchanged': original_sources == digest(article['evidenceSources'], sort_keys=True),
                            'persistentStoreCapability': False, 'webToolCapability': False,
                            'scope': 'frozen replay; PostgreSQL role enforcement UNRUN'}}
