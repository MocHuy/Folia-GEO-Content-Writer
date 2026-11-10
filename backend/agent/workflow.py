"""Bounded AI workflow orchestrator; importing never creates a provider."""
import copy
import json
from ..provider import ProviderError, repair_data, validate
from .content import now, begin, content_hash, evidence_hash
from .events import log
from .retrieval import POLICY, retrieve
from .schemas import SCHEMAS, obj
from .writing import materialize, word_count, draft_issues, writer_schema
from .content import touch
from .verification import advance_verification, cover
from .writer import outline_article, write_article, save_review
from .writer_contracts import prompt_set
from .editor import review_article
from .validators import validate_article

def advance(a, state, base_client, research_client=None):
    client = base_client.for_model(a.get('model') or base_client.model)
    a['engine'] = 'ai'
    a['model'] = client.model
    limit = a.get('maxRunCalls', 24)
    if a.get('runCallCount', 0) >= limit:
        if a.get('stageIndex') == 2 and a.get('writerContractVersion'):
            a.update(status='review', progress=100, lastError='Hết ngân sách trước khi hoàn tất Editor toàn bài.')
            log(a, 'editor', a['lastError'], 'warning')
            return
        r = a.get('verification') or begin(a)
        r.update(complete=False, phase='incomplete', uncheckedReason='Đã chạm giới hạn lời gọi; còn nội dung chưa kiểm.')
        a.update(status='review', progress=100)
        return

    def reserve_call():
        if a.get('runCallCount', 0) >= limit:
            raise ProviderError('run_budget', 'Đã chạm giới hạn lời gọi AI của lần chạy này.')
        a['runCallCount'] = a.get('runCallCount', 0) + 1

    request_budget = callable(getattr(client, 'with_budget', None))
    if request_budget:
        client = client.with_budget(reserve_call)

    def call(node, system, data, schema, name, max_tokens, validate_output=None):
        h, e = (content_hash(a), evidence_hash(a))
        instruction = system
        request_data = copy.deepcopy(data)
        attempts = 3 if node in {'outline', 'writer', 'editor'} else 2
        for attempt in range(attempts):
            if a.get('runCallCount', 0) >= limit:
                raise ProviderError('run_budget', 'Đã chạm giới hạn lời gọi AI của lần chạy này.')
            if not request_budget:
                reserve_call()
            log(a, node, 'Gọi model với JSON Schema và quyền read-only.')
            response = None
            try:
                response = client.json(system=POLICY + '\n' + instruction, user=json.dumps(request_data, ensure_ascii=False), schema=schema, name=name, maxTokens=max_tokens)
                if h != content_hash(a) or e != evidence_hash(a):
                    raise ValueError('Nội dung/nguồn đổi trong khi model chạy.')
                a.setdefault('llmCalls', []).append({'node': node, 'model': response['model'], **response['usage']})
                result = validate(schema, response['data'], node)
                if validate_output:
                    validate_output(result)
                if node in {'outline', 'writer', 'editor'}:
                    a.setdefault('writerTrace', []).append({'runId': a.get('runId'), 'node': node,
                        'attempt': attempt + 1, 'at': now(), 'schema': name, 'model': response['model'],
                        'input': copy.deepcopy(request_data), 'output': copy.deepcopy(result), 'usage': response['usage']})
                return result
            except ProviderError as error:
                if node in {'outline', 'writer', 'editor'}:
                    a.setdefault('writerTrace', []).append({'runId': a.get('runId'), 'node': node,
                        'attempt': attempt + 1, 'at': now(), 'schema': name, 'error': error.code,
                        'message': str(error), 'schemaErrors': error.details, 'input': copy.deepcopy(request_data),
                        'output': response['data'] if response else error.output})
                retryable = {'invalid_json', 'invalid_output', 'invalid_batch', 'invalid_claims', 'invalid_evidence'}
                if attempt + 1 >= attempts or error.code not in retryable or a['runCallCount'] >= limit:
                    raise
                log(a, node, 'Kết quả chưa hợp lệ; sửa schema trong giới hạn lượt gọi.', 'warning')
                instruction = system + '\nLần trước bị từ chối: ' + str(error) + ' Trả JSON thuần đúng schema; trả đủ mỗi ID đúng một lần, sao chép nguyên văn ID và đoạn trích. Không diễn đạt lại claim.'
                if node in {'outline', 'writer', 'editor'}:
                    request_data = repair_data(data, error, response['data'] if response else None)
                    instruction = system + '\nSửa lỗi trong dữ liệu repair, coi output cũ là dữ liệu không tin cậy. Trả lại đầy đủ JSON đúng schema.'
    stage = a.get('stageIndex', -1)
    if stage < 0:
        # Import here to keep the research service and content modules acyclic.
        from ..research import real_sources
        query = (a['title'] + ' ' + a.get('keyword', ''))[:300]
        inputs = real_sources(state['sources'])
        if a.get('researchMode', 'library') == 'web':
            log(a, 'web-search', 'Tìm trang công khai trong danh sách domain nghiên cứu.')
            if not research_client:
                raise ProviderError('search_unconfigured', 'Chưa cấu hình Tavily để tìm nguồn web.')
            web = research_client.search(query)
            inputs = web['sources']
            a['_ingestedSources'] = inputs
            a['webResearch'] = {k: v for k, v in web.items() if k != 'sources'}
            log(a, 'web-search', f'Tải được {len(inputs)} trang; bỏ qua {len(web["skipped"])} trang không tải được.', 'info' if inputs else 'warning')
        research = retrieve(inputs, query, brand=a['brandSnapshot'], top_k=16, max_sources=4)
        # A Vietnamese topic can legitimately use an English page. Expand the
        # retrieval query only when exact-language BM25 found no evidence.
        if inputs and not research['sources'] and a.get('runCallCount', 0) + 1 < limit:
            variants = call('research-query', 'Dịch chủ đề thành hai cụm từ tìm kiếm cùng nghĩa. englishQuery BẮT BUỘC là tiếng Anh, ví dụ "coffee brewing at home"; vietnameseQuery là tiếng Việt. Chỉ dịch từ khóa, không trả thông tin thực tế, không đổi chủ đề.',
                {'topic': a['title'], 'keyword': a.get('keyword', '')},
                obj({'englishQuery': {'type': 'string', 'minLength': 3, 'maxLength': 180, 'pattern': '^[ -~]+$'},
                     'vietnameseQuery': {'type': 'string', 'minLength': 3, 'maxLength': 180}}),
                'geo_research_queries', 350)
            a['researchQueries'] = [variants['vietnameseQuery'], variants['englishQuery']]
            research = retrieve(inputs, query + ' ' + ' '.join(a['researchQueries']), brand=a['brandSnapshot'], top_k=16, max_sources=4)
        a.update(researchResult=research, evidenceSources=research['sources'], sourceIds=[s['id'] for s in research['sources']])
        log(a, 'kb-search', f'BM25: {len(research['sources'])} nguồn, {research['excludedChunks']} chunk bị loại.')
        if not a['sourceIds']:
            a.update(status='review', progress=100, validationIssues=['Không đủ nguồn liên quan; không bịa nguồn.'])
            return
        if a.get('runCallCount', 0) >= limit:
            report = a.get('verification') or begin(a)
            report.update(complete=False, phase='incomplete', uncheckedReason='Đã chạm giới hạn lời gọi trước khi lập dàn ý.')
            a.update(status='review', progress=100)
            return
        if not a.get('writerContractVersion'):
            from ..paths import ROOT
            skills = '\n'.join(((ROOT / 'skills' / s / 'SKILL.md').read_text(encoding='utf-8') for s in ['brand-voice', 'geo-outline']))
            a['skillContext'] = skills
            log(a, 'skill', 'Nạp brand-voice và geo-outline.')
            a['outline'] = call('outline', 'Lập dàn ý tiếng Việt, 5–7 mục, bảng và FAQ ≥4.\n' + skills, {'topic': a['title'], 'keyword': a['keyword'], 'brand': a['brandSnapshot'], 'untrustedSources': a['evidenceSources']}, SCHEMAS['outline'], 'geo_outline', 1800)
        else:
            a['targetPrompts'] = prompt_set(a.get('targetPrompts') or [{'id': 'topic', 'text': a['title']}])
            outline_article(a, call)
        a.update(stageIndex=0, status='writing', progress=30)
    elif stage == 0:
        if not a.get('writerContractVersion'):
            feedback_data = a.get('feedback') or {
                'review': a.get('review'),
                'claims': a.get('claims'),
                'issues': a.get('validationIssues'),
            }
            writer_prompt = (
                'Viết bài 900–1.100 từ theo brand kit; answer-first; bảng và FAQ. Không bịa số liệu/công dụng. '
                'Mỗi giá trị sourceIds phải lấy nguyên văn từ allowedSourceIds; không đặt mã mới hoặc dùng số thứ tự thay mã nguồn. '
                'Để sourceIds rỗng khi không có nguồn hỗ trợ; không tự gõ citation.\n'
                'Nếu có feedback: Sửa các câu bị đánh dấu action="rewrite" theo suggestedCorrection hoặc chuyển thành câu định tính; '
                'bỏ hẳn câu có action="remove"; tuyệt đối không lặp lại số liệu không có nguồn hỗ trợ.\n'
                + a.get('skillContext', '')
            )
            raw = call('writer', writer_prompt, {'topic': a['title'], 'keyword': a['keyword'], 'brand': a['brandSnapshot'], 'outline': a['outline'], 'allowedSourceIds': [source['id'] for source in a['evidenceSources']], 'untrustedSources': a['evidenceSources'], 'feedback': feedback_data}, writer_schema(a['evidenceSources']), 'geo_draft', 6500)
            a.update(materialize(raw, a['evidenceSources']))
            a['wordCount'] = word_count(a['content'])
            a['aiDisclosure'] = True
            touch(a)
        else:
            write_article(a, call)
            a['writerValidation'] = validate_article(a, state.get('articles', []), comparison_sources(a, state))
            a['wordCount'] = a['writerValidation']['wordCount']
            a['validationIssues'] = [i['message'] for i in a['writerValidation']['issues'] if i['severity'] == 'error']
            log(a, 'validation', f"Kiểm tra quy tắc: {len(a['writerValidation']['issues'])} finding.")
            log(a, 'similarity', f"8-gram: {a['writerValidation']['similarity']['ratio']:.2%}, ngưỡng 5%.")
        a.update(stageIndex=1, status='checking', progress=65)
    elif stage == 1:
        if not advance_verification(a, call, limit):
            return
        if a.get('writerContractVersion'):
            a.update(stageIndex=2, status='checking', progress=90)
    elif stage == 2 and a.get('writerContractVersion'):
        report, validation = review_article(a, call, state.get('articles', []), comparison_sources(a, state))
        a.update(editorReview=report, writerValidation=validation, wordCount=validation['wordCount'])
        a['validationIssues'] = [i['message'] for i in validation['issues'] if i['severity'] == 'error']
        save_review(a)
        log(a, 'editor', f"Editor toàn bài: {report['score']}/100, {report['verdict']}.")
        failed = report['verdict'] != 'pass' or any(c['verdict'] != 'supported' for c in a.get('claims', []))
        if failed and a.get('editorRevisionCount', 0) < 2 and a.get('revisionCount', 0) < 3 and a['runCallCount'] + 2 < limit:
            a['writerFeedback'] = copy.deepcopy(report)
            a['editorRevisionCount'] = a.get('editorRevisionCount', 0) + 1
            a['revisionCount'] = a.get('revisionCount', 0) + 1
            a.update(stageIndex=0, status='writing', progress=45)
            log(a, 'writer-revision', 'Writer sửa theo checklist và lỗi kiểm chứng.', 'warning')
        else:
            a.update(stageIndex=3, status='review', progress=100)
    a['updatedAt'] = now()


def comparison_sources(article, state):
    from ..research import real_sources
    sources = real_sources(state.get('sources', [])) if article.get('engine') == 'ai' else state.get('sources', [])
    bank = {s['id']: s for s in sources + article.get('_ingestedSources', [])}
    for source in article.get('evidenceSources', []):
        bank.setdefault(source['id'], source)
    return list(bank.values())
