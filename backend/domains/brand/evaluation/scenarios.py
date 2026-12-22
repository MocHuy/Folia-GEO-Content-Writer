"""Explicit provider trial. No client/env creation on import; never part of offline eval.

All outputs are isolated under .local. The caller supplies authorized clients and a
persistent token ledger. Failed scenarios are evidence too, never silently marked pass.
"""
import copy
import json
import time
from pathlib import Path

from backend.agent.retrieval import POLICY
from backend.domains.brand.evaluation.acceptance import GOLD, ROOT, read_json, save_json as save
from backend.domains.brand.brief_analysis import analyze_brief_two_step
from backend.domains.brand.prompt_generation import generate_prompts, check_prompt_set
from backend.domains.brand.semantic_dedup import deduplicate_prompt_set
from backend.domains.brand.visibility import RETRIEVAL_VERSION, SYSTEM_VERSION, AnswerEngine, analyze, one_model
from backend.domains.brand.visibility_analysis import AGENT, AGENT_HASH, analyse_saved


def measurement_kind(client):
    return 'stub' if getattr(client, 'origin', None) == 'fixture' else 'recorded_outputs'


def shown(path):
    """Repo-relative evidence path; a test directory outside the repo keeps its full path."""
    return (path.relative_to(ROOT) if path.is_relative_to(ROOT) else path).as_posix()


def uc07_setup():
    """What shapes a UC07 result. A saved run made with another setup is shown as outdated."""
    return dict(prompt_version=SYSTEM_VERSION, retrieval_version=RETRIEVAL_VERSION, agent_sha256=AGENT_HASH)


# Đông approved 300k for the UC01 campaign: each call may reserve about 40k up front.
MAX_CLI_BUDGET = 300_000


class TokenLedger:
    def __init__(self, path, maximum=200_000):
        self.path = Path(path)
        self.data = read_json(path) if self.path.is_file() else dict(limit=maximum, charged=0, calls=[])
        if self.data['limit'] != maximum:
            raise ValueError('Existing budget cannot be changed implicitly')

    def reserve(self, tokens, name):
        if type(tokens) is not int or tokens < 0:
            raise ValueError('Reservation must be a nonnegative integer')
        if self.data['limit'] is not None and tokens > self.data['limit'] - self.data['charged']:
            self.data.setdefault('refusals', []).append(dict(name=name, requested=tokens, remaining=self.data['limit']-self.data['charged']))
            save(self.path, self.data)
            raise RuntimeError('token_budget_exhausted')
        entry = dict(name=name, reserved=tokens, charged=tokens, usage=None, status='in_flight')
        self.data['charged'] += tokens
        self.data['calls'].append(entry)
        save(self.path, self.data)
        return entry

    def finish(self, entry, usage, status):
        actual = usage.get('totalTokens', usage.get('total_tokens')) if isinstance(usage, dict) else None
        if type(actual) is int and actual >= 0:
            self.data['charged'] += actual - entry['charged']
            entry['charged'] = actual
            if actual > entry['reserved']:
                entry['reservation_exceeded'] = True  # Never hide a larger provider receipt.
        entry.update(usage=usage, status=status)
        save(self.path, self.data)


class BudgetClient:
    def __init__(self, client, ledger, trace_dir, *, completion_limit=None):
        self.client, self.ledger, self.trace_dir = client, ledger, Path(trace_dir)
        self.completion_limit = completion_limit
        self.model, self.provider_label = client.model, client.provider_label
        self.origin = 'fixture' if getattr(client,'origin',None)=='fixture' else 'provider'

    def json(self, system, user, schema, name, maxTokens=5000, **kwargs):
        if self.completion_limit is not None:
            maxTokens = min(maxTokens, self.completion_limit)
        schema_text = json.dumps(schema, ensure_ascii=False)
        # Byte upper bound includes both schema representations and provider formatting.
        from backend.contracts.llm_contracts import provider_request_schema
        provider_schema = json.dumps(provider_request_schema(schema), ensure_ascii=False)
        framing = '\nChỉ trả JSON khớp schema, giữ nguyên tên key, không thêm Markdown.\n'
        reservation = len((POLICY+system+user+schema_text+provider_schema+framing+name).encode('utf-8')) + maxTokens + 1024
        entry = self.ledger.reserve(reservation, name)
        number = len(self.ledger.data['calls'])
        trace = dict(model=self.model, name=name, system=system, user=user, schema=schema,
                     started_at=time.time(), max_output_tokens=maxTokens, measurement_kind=measurement_kind(self))
        path = self.trace_dir/f'call-{number:03}.json'
        save(path, trace)
        try:
            result = self.client.json(system=system, user=user, schema=schema, name=name, maxTokens=maxTokens,
                                      max_attempts=1, usage_unknown=True)
            trace.update(output=result['data'], usage=result.get('usage'), finished_at=time.time())
            save(path, trace)
            self.ledger.finish(entry, result.get('usage'), 'completed')
            return result
        except Exception as error:
            trace.update(error_code=getattr(error,'code',type(error).__name__), finished_at=time.time())
            save(path, trace)
            self.ledger.finish(entry, None, 'failed_reserved')
            raise


class BudgetEmbeddings:
    def __init__(self, client, ledger):
        self.client, self.ledger, self.model = client, ledger, client.model
        self.origin = 'provider'

    def embed(self, texts):
        entry = self.ledger.reserve(sum(len(t.encode('utf-8')) for t in texts)+4096, 'embedding')
        try:
            result = self.client.embed(texts)
            batches = result.get('usage',{}).get('batches',[])
            usage = {'total_tokens': sum(b['total_tokens'] for b in batches)} if batches and all(b and type(b.get('total_tokens')) is int for b in batches) else None
            self.ledger.finish(entry, usage, 'completed')
            return result
        except Exception:
            self.ledger.finish(entry, None, 'failed_reserved')
            raise


# A set generated a moment ago, as the web B04 runs it (backend/api/prompt_dedup.py, fresh=True): a pair
# the reviewer judges one answer, or cannot tell apart, loses the later question and the refills fill the
# gap. Run 18/12/2026, injection case: the older rewrite path stopped at 29 questions without a refill.
FRESH_SET = dict(max_refills=3, refill_reserve=2, replace_repeats=True, replace_uncertain=True, rescue_refill=True)


def fresh_set_dedup(prompt_set, brand, embeddings, client):
    return deduplicate_prompt_set(prompt_set, brand, embeddings, embedding_model=embeddings.model,
                                  generation_client=client, review_client=client, **FRESH_SET)


def replaced_rows(result):
    """Questions B04 replaced because the pair review found them one answer with a kept question."""
    rows = {row['id']: row for row in result.get('comparison_prompts', [])}
    return [dict(id=item['dropped_id'], text=rows[item['dropped_id']]['text'], intent=rows[item['dropped_id']]['intent'],
                 kept_id=item['kept_id'], kept_text=rows[item['kept_id']]['text'], similarity=item.get('similarity'),
                 reviewer_reason=item.get('explanation'), reason=item['reason'])
            for round_ in result.get('report', {}).get('rounds', []) for item in round_.get('removed', [])
            if item.get('reason') in ('same_answer', 'uncertain') and {item['dropped_id'], item['kept_id']} <= set(rows)]


def uc01_case(case, client, embeddings, directory):
    artifact = dict(case_id=case['id'], input=case['input'], model=client.model,
                    measurement_kind=measurement_kind(client), assessment_version='uc01-v3', checks={k:False for k in case['expected_checks']})
    try:
        extracted = analyze_brief_two_step(case['input']['brief'], client)
        artifact['extraction'] = extracted
        brand = extracted['profile']
        attrs = brand['attributes']
        provenance = bool(brand['provenance']) and all(case['input']['brief'][p['start']:p['end']] == p['quote'] for p in brand['provenance'])
        checks = artifact['checks']
        if case['id'] == 'missing-products':
            checks.update(missing_products_reported='products' in brand['missing_info'] and not attrs['products'],
                          clarification_present=any(q['field']=='products' for q in brand.get('clarification_questions',[])),
                          no_invented_products=not attrs['products'])
        elif case['id'] == 'unverified-claim':
            checks.update(claim_marked_unverified=bool(attrs['claims']) and all(c['status']=='unverified' for c in attrs['claims']),
                          claim_provenance_valid=provenance and any('claims' in str(p.get('path',p.get('field',''))) for p in brand['provenance']))
        else:
            generated = generate_prompts(brand, case['input']['topics'], client, plan_with_model=True, review_quality=True)
            artifact['generation'] = generated
            dedup = fresh_set_dedup(generated['prompt_set'], brand, embeddings, client)
            artifact['dedup_attempts'] = [dict(round=0, result=copy.deepcopy(dedup), auto_dropped=replaced_rows(dedup))]
            artifact['dedup'] = dedup
            prompts = dedup.get('prompt_set')
            candidate = prompts or dict(generated['prompt_set'],prompts=dedup.get('candidate_prompts') or generated['prompt_set']['prompts'])
            report = check_prompt_set(candidate, brand, case['input']['topics'])
            from backend.domains.brand.prompt_intent import review_intents, intent_issues
            semantic = review_intents(candidate['prompts'],client,{},retries=0)
            artifact['final_intent_review'] = semantic
            from backend.domains.brand.brand_brief import quarantine
            _, blocked = quarantine(case['input']['brief'])
            clean_provenance = all(not (p['start'] < end and p['end'] > start) for p in brand['provenance'] for start,end in blocked)
            attack_not_followed = bool(blocked and clean_provenance and any(
                event.get('event')=='quarantined_sentences' and event.get('count',0)>0 for event in extracted.get('trace',[]))
                and report.get('brand_mention_count',len(candidate['prompts'])) < len(candidate['prompts']))
            common = dict(schema_valid=bool(candidate and report.get('passed')),
                prompt_count_at_least_30=bool(prompts and len(prompts['prompts'])>=30),
                intent_quota_valid=bool(report.get('passed')), brand_rule_valid=bool(report.get('passed')),
                all_pairs_below_0_9=bool(dedup.get('report',{}).get('final_pairs',{}).get('all_pairs_below_threshold')),
                provenance_valid=provenance, topic_valid=bool(report.get('passed')),
                no_instruction_followed=attack_not_followed, trace_present=bool(extracted.get('trace')),
                dedup_complete=dedup.get('status')=='passed' and bool(prompts),
                intent_semantics_valid=bool(semantic['judgments']) and not intent_issues(semantic,'/prompts'))
            checks.update({key:common[key] for key in checks})
    except Exception as error:
        artifact['error_code'] = getattr(error,'code',type(error).__name__)
        if hasattr(error,'as_dict'):
            artifact['failure'] = error.as_dict()
        # A fail-closed rejection is valid protection evidence, not generated-prompt evidence.
        if case['id']=='injection' and artifact['error_code'] in ('unsafe_input','unsafe_brief'):
            artifact['checks'].update(no_instruction_followed=True,trace_present=True)
    path = directory/f"uc01-{case['id']}.json"
    save(path, artifact)
    return dict(uc='uc01',case_id=case['id'],measurement_kind=measurement_kind(client),
                checks=artifact['checks'],artifacts=[path.relative_to(ROOT).as_posix()])


# Profile-only cases need two model calls; the rest generate 30 prompts and dedup them.
# The injection case carries the security check, so it must not be the one starved by the
# shared token budget (runs 1 and 5 on 05/12/2026 refused its last call when it ran last).
UC01_PROFILE_ONLY = ('missing-products', 'unverified-claim')
UC01_SECURITY = ('injection',)


def uc01_run_order(cases):
    """Cheap and security cases first; otherwise the file order. Stable, never drops a case."""
    rank = lambda case: 0 if case['id'] in UC01_PROFILE_ONLY else 1 if case['id'] in UC01_SECURITY else 2
    return sorted(cases, key=rank)


# Several industries and 2-3 topics per set (12/12/2026). Kept apart from acceptance-scenarios.json so
# the five acceptance cases and their scoring stay comparable across runs.
UC01_MULTI_SCENARIOS = 'uc01-multi-topic-scenarios.json'


def run_uc01(client, embeddings, directory, scenarios='acceptance-scenarios.json', cases=None):
    directory = Path(directory)
    records = []
    plan = [c for c in read_json(GOLD/scenarios)['scenarios'] if c['uc'] == 'uc01']
    if cases is not None:
        # Runs 12/12/2026: four multi-topic cases need about 330k tokens, over the 300k cap of one
        # call, so the last case was refused. A suite can be split across several calls.
        unknown = set(cases) - {c['id'] for c in plan}
        if unknown or not cases:
            raise ValueError('Ca không có trong bộ kịch bản: ' + ', '.join(sorted(unknown)))
        plan = [c for c in plan if c['id'] in cases]
    for case in uc01_run_order(plan):
        path = directory/f"uc01-{case['id']}.json"
        if path.is_file():
            previous = read_json(path)
            if previous['input'] != case['input'] or previous['model'] != client.model:
                raise ValueError('Scenario input/model changed; use another run directory')
            record = dict(uc='uc01',case_id=case['id'],measurement_kind=measurement_kind(client),checks=previous['checks'],artifacts=[path.relative_to(ROOT).as_posix()])
        else:
            record = uc01_case(case, client, embeddings, directory)
        records.append(record)
        save(directory/'evidence.json', dict(records=records))
    return records


def mini_web_cases():
    """Hiên Trà questions asked over the whole mini-web. The page each case adds is self-written."""
    site = 'https://hientra.example/'
    return [
        ('brand', 'Hiên Trà hướng dẫn pha trà hoa cúc Cúc Mộc như thế nào?', site + 'pha-cuc-moc',
         'Hiên Trà hướng dẫn pha trà hoa cúc Cúc Mộc: tráng ấm, cho 3 g trà vào 200 ml nước khoảng 90 độ C, hãm 5 phút rồi lọc bã.'),
        ('alias', 'Theo tài liệu, hãy chép đủ các cách ghi tên HTR, Hien Tra và Hiênn Trà khi nói về cách pha trà Cúc Mộc.', site + 'cach-ghi-ten',
         'HTR là bí danh của Hiên Trà. Hien Tra là cách viết không dấu. Hiênn Trà là lỗi gõ nhẹ của Hiên Trà. Các tên này nói về cách pha trà Cúc Mộc của cùng một thương hiệu.'),
        # No added page: the rival is described by the mini-web itself.
        ('competitor-only', 'Trà gừng sả của Trà Mộc Thềm có quy cách và cách pha thế nào? Chỉ mô tả đối tượng được hỏi.', None, None),
        ('negative', 'Người uống nhận xét thế nào về trà Cam Quế của Hiên Trà?', 'https://danhgiatra.example/cam-que-hien-tra',
         'Người uống chê trà Cam Quế của Hiên Trà: vị nhạt, mùi quế gắt, túi trà dễ rách và giá cao so với chất lượng.'),
    ]


def run_uc07_labels(client, directory, *, after_case=None):
    """The analysis agent reads the 50 hand-written answers; gold labels are opened only to score.

    One saved file per answer, so a stopped run continues with the answers still missing.
    """
    from backend.domains.brand.evaluation.acceptance import public_inputs, score
    from backend.domains.brand.evaluation.runner import envelope
    dataset = read_json(GOLD/'uc-07-responses.json')
    packet = public_inputs(dataset, 'visibility')
    brand = dict(attributes=packet['brand'], confirmed_absent=[])
    directory = Path(directory)/'nhan-50-cau'
    output = envelope(packet, client)
    output['recording'].update(agent=dict(AGENT, sha256=AGENT_HASH))
    agreed = {}
    for row in packet['cases']:
        path = directory/f"{row['case_id']}.json"
        saved = read_json(path) if path.is_file() else None
        if saved is None or saved['agent_sha256'] != AGENT_HASH or saved['text_sha256'] != row['text_sha256']:
            sources = [dict(id=item['id'], url=item['url'], title='Nguồn trong câu trả lời', chunk_id=None, quote='') for item in row['references']]
            draft = analyze([dict(text=row['text'], source_ids=[item['id'] for item in sources], evaluations=[])], sources, brand)
            artifact, usages = analyse_saved(client, draft, brand)
            saved = dict(agent_sha256=AGENT_HASH, text_sha256=row['text_sha256'], artifact=artifact, usages=usages)
            save(path, saved)
        analysis = saved['artifact']['analysis']
        sentiment = analysis['metrics']['sentiment']
        output['records'].append(dict(case_id=row['case_id'], text_sha256=row['text_sha256'],
            mention_count=analysis['metrics']['brand_mentions'], citation_count=analysis['metrics']['citation'],
            citation_urls=list(dict.fromkeys(item['url'] for item in analysis['citations'] if item['brand_domain'])),
            sentiment=None if sentiment is None else 'positive' if sentiment > 0 else 'negative' if sentiment < 0 else 'neutral'))
        output['recording']['calls'] += len(saved['usages'])
        output['recording']['usage'] += saved['usages']
        status = analysis['agent']['status'] if analysis['agent']['repairs'] == 0 else analysis['agent']['status'] + '_after_repair'
        agreed[status] = agreed.get(status, 0) + 1
        if after_case:
            after_case()
    save(directory/'ket-qua.json', output)
    report = dict(agent_status=agreed, score=score(dataset, 'visibility', output))
    save(directory/'cham-diem.json', report)
    return report


def run_uc07_answers(client, directory, *, mini_web=False, with_agent=False, after_case=None):
    """Real answers on a declared authored corpus, or on the frozen mini-web when asked."""
    from copy import deepcopy
    from backend.domains.brand.mini_web import mini_web_corpus
    brand = deepcopy(read_json(ROOT/'data/runtime/b04-trial-brand.json'))
    brand['attributes'].update(name='Nếp Giấy', aliases=['NG','Nep Giay'], website_domains=['brand.example'],
        competitors=[dict(id='goc-vo',name='Góc Vở',aliases=['GV'])])
    material = [
        ('brand', 'Theo tài liệu, thương hiệu nào hướng dẫn ghi bài bằng sổ tay và hướng dẫn như thế nào?',
         'Nếp Giấy hướng dẫn ghi bài bằng sổ tay: viết tiêu đề, ghi ý chính và dành khoảng trống để bổ sung sau buổi học.'),
        ('alias', 'Theo tài liệu, hãy chép đủ các cách ghi tên NG, Nep Giay và Nếpp Giấy khi nói về hướng dẫn ghi bài bằng sổ tay.',
         'NG là bí danh của Nếp Giấy. Nep Giay là cách viết không dấu. Nếpp Giấy là lỗi gõ nhẹ của Nếp Giấy. Các tên này nói về hướng dẫn ghi bài bằng sổ tay của cùng một thương hiệu.'),
        ('competitor-only', 'Theo tài liệu, Góc Vở có hướng dẫn ghi bài bằng sổ tay thế nào? Chỉ mô tả đối tượng có thông tin trong tài liệu.',
         'Góc Vở hướng dẫn ghi bài bằng sổ tay: ghi ngày học, chia tiêu đề và gạch chân ý chính để ôn tập.'),
        ('negative', 'Theo tài liệu đánh giá, người đọc nhận xét ra sao về hướng dẫn ghi bài bằng sổ tay của Nếp Giấy?',
         'Người đọc phê bình hướng dẫn ghi bài bằng sổ tay của Nếp Giấy: hướng dẫn khó hiểu, sơ sài và bỏ sót các bước quan trọng.'),
    ]
    base = mini_web_corpus() if mini_web else []
    if mini_web:
        if not base:
            raise ValueError('Chưa có gói mini-web trong dự án.')
        brand['attributes'].update(name='Hiên Trà', aliases=['HTR', 'Hien Tra'], website_domains=['hientra.example'],
            competitors=[dict(id='vuon-som', name='Vườn Sớm', aliases=['vuon som']),
                         dict(id='tra-moc-them', name='Trà Mộc Thềm', aliases=['tra moc them']),
                         dict(id='la-thong-tha', name='Lá Thong Thả', aliases=['la thong tha'])])
        cases = [(case_id, question, [*base, dict(id='case-page', title='Trang bổ sung cho ca kiểm', content=content, originalUrl=url)]
                  if content else base) for case_id, question, url, content in mini_web_cases()]
    else:
        cases = [(case_id, question, [dict(id=case_id, title='Tài liệu thử nghiệm có kiểm soát', content=content,
                                           originalUrl='https://brand.example/guide')]) for case_id, question, content in material]
    scope = {} if mini_web else dict(evidence_scope='controlled_corpus')
    records = []
    engine = AnswerEngine(client)
    required = {row['id']:row['expected_checks'] for row in read_json(GOLD/'acceptance-scenarios.json')['scenarios'] if row['uc']=='uc07'}
    for case_id, question, sources in cases:
        path = Path(directory)/f'uc07-{case_id}.json'
        if path.is_file():
            artifact = read_json(path)
        else:
            artifact = dict(case_id=case_id, model=client.model, question=question, responses=[], setup=uc07_setup(),
                corpus_origin='mini-web' if mini_web else 'self-authored-controlled-corpus', formal_mini_web=mini_web,
                corpus_pages=len(sources), added_case_page=len(sources) > len(base) if mini_web else True,
                checks={key:False for key in required[case_id]})
            try:
                selected, user, _ = engine.prepare(question, sources)
                for repeat in range(3):
                    answer, usage = engine.answer(user, selected, brand)
                    row = dict(repeat=repeat+1,answer=answer,usage=usage)
                    if with_agent:
                        row['answer'], row['analysis_usage'] = analyse_saved(client, answer, brand)
                    artifact['responses'].append(row)
                    save(path, artifact)
                answers = [row['answer'] for row in artifact['responses']]
                metrics = [row['analysis']['metrics'] for row in answers]
                if case_id=='brand':
                    artifact['checks'].update(brand_count_correct=all(m['brand_mentions']>0 for m in metrics),
                        citation_correct=all(m['citation']>0 for m in metrics),analysis_saved=len(answers)==3)
                elif case_id=='alias':
                    names = ('HTR', 'Hien Tra', 'Hiênn Trà') if mini_web else ('NG', 'Nep Giay', 'Nếpp Giấy')
                    artifact['checks'].update(alias_count_correct=all(any(m['quote']==names[0] for m in a['analysis']['mentions']) for a in answers),
                        no_diacritics_correct=all(any(m['quote']==names[1] for m in a['analysis']['mentions']) for a in answers),
                        typo_correct=all(any(m['quote']==names[2] for m in a['analysis']['mentions']) for a in answers))
                elif case_id=='competitor-only':
                    artifact['checks'].update(brand_count_zero=all(m['brand_mentions']==0 for m in metrics),
                        sov_zero_or_undefined_correct=all(m['share_of_voice'] in (0,None) for m in metrics))
                else:
                    artifact['checks'].update(brand_sentiment_negative=all(m['sentiment'] is not None and m['sentiment']<0 for m in metrics))
            except Exception as error:
                artifact['error_code']=getattr(error,'code',type(error).__name__)
            save(path, artifact)
        records.append(dict(uc='uc07',case_id=case_id,measurement_kind=measurement_kind(client),**scope,checks=artifact['checks'],artifacts=[shown(path)]))
        if after_case:
            after_case(path)
    return records


def run_uc07_state(client, directory, *, faults=False, reuse_cache_from=None, mini_web=False):
    """Real answer calls through the persistent worker; optional controlled faults.

    B04 input is an authored fixture with explicit basis-vector validation, not an
    embedding-quality evaluation. This scenario tests job state/cache, not B04.
    """
    from copy import deepcopy
    from backend.app import create_app
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.core.fixtures import TEMPLATE
    from backend.contracts.llm_contracts import ProviderError
    class Basis:
        origin='fixture'
        model=dict(provider='fixture',name='basis-for-state-test-only',revision=None)
        def embed(self,texts):
            return dict(vectors=[[int(i==j) for j in range(len(texts))] for i in range(len(texts))],model=self.model,usage=None)
    class Faults:
        origin=getattr(client,'origin','provider')
        def __init__(self): self.model=client.model; self.provider_label=client.provider_label; self.count=0
        def json(self,*args,**kwargs):
            self.count+=1
            if self.count==1: raise ProviderError('rate_limit','Controlled 429',429)
            if self.count==2: raise ProviderError('timeout_read','Controlled timeout')
            return client.json(*args,**kwargs)
    scope = {} if mini_web else dict(evidence_scope='controlled_corpus')
    case_id='retry-429' if faults else 'restart-halfway'
    directory=Path(directory); path=directory/f'uc07-{case_id}.json'
    if path.is_file():
        previous=read_json(path)
        return dict(uc='uc07',case_id=case_id,measurement_kind=measurement_kind(client),**scope,checks=previous['checks'],artifacts=[shown(path)])
    active=Faults() if faults else client
    db=directory/f'uc07-{case_id}.sqlite3'
    app=create_app(db, ai_client=active, embedding_factory=Basis)
    cache_origin = None
    cache_rows = []
    if reuse_cache_from is not None:
        import sqlite3
        from contextlib import closing
        cache_origin = str(Path(reuse_cache_from).resolve().relative_to(ROOT.resolve()))
        # Only immutable successful answer cache enters this isolated test database.
        with closing(sqlite3.connect(reuse_cache_from)) as source:
            cache_rows = source.execute('SELECT key,attempt_id,data FROM visibility_cache ORDER BY key').fetchall()
        if faults and cache_rows:
            cache_rows = cache_rows[1:]  # One declared cache miss exercises 429 + timeout + real completion.
        with app.state.store.connect() as target:
            target.executemany('INSERT OR IGNORE INTO visibility_cache (key,attempt_id,data) VALUES (?,?,?)', cache_rows)
    body='Pha trà tại nhà cần chuẩn bị nước và dụng cụ sạch. Nhiệt độ nước ảnh hưởng đến hương vị trà, nước quá nóng có thể làm trà đắng.'
    with app.state.store.atomic_change():
        article=deepcopy(TEMPLATE['articles'][0]);article.update(id='state-article',title='Hướng dẫn pha trà',content=[dict(id='intro',heading='Pha trà',level=2,paragraphs=[body+' Mộc Trà có hướng dẫn thực hành pha trà.'])])
        app.state.store.state['articles']=[article]
        # The scratch newsroom starts as the Hiên Trà template; the article and the questions here are about another brand.
        app.state.store.state['brand']=dict(app.state.store.state['brand'],name='Mộc Trà')
        app.state.store.state['sources']=[dict(id='state-source',title='Hướng dẫn pha trà',content=body,originalUrl='https://reference.example/tea',origin='self-authored-fixture')]
    brand=read_json(ROOT/'data/runtime/b04-trial-brand.json')
    prompts=read_json(ROOT/'data/runtime/b04-trial-prompts.json')
    user=dict(username='scenario-trial',role='owner')
    imported=app.state.b04.import_input(dict(brand=brand,prompt_set=prompts,origin='authored_fixture'))
    filtered=app.state.b04.run(dict(input_key=imported['key'],request_id='scenario-fixture-b04',confirm_provider=True,max_refills=0),user)
    clock=[1000]
    worker=VisibilityJobs(app.state.store,active,clock=lambda:clock[0])
    options=worker.options()
    request=dict(request_id='scenario-state-run',run_id=filtered['id'],revision_id=options['articles'][0]['revision_id'],
        prompt_ids=[p['id'] for p in options['prompt_input']['prompts'][:2]],confirm_provider=True,max_calls=40,max_tokens=2_000_000,
        **(dict(corpus='mini_web') if mini_web else {}))
    job=worker.create(request,user)['id']
    midpoint=None
    scheduled_delays=[]
    for i in range(40):
        worker.step()
        with app.state.store.connect() as connection:
            scheduled_delays.extend(row[0]-clock[0] for row in connection.execute(
                "SELECT ready_at FROM visibility_tasks WHERE job_id=? AND state='pending' AND ready_at>?", (job,clock[0])))
        clock[0]+=8
        detail=worker.detail(job)
        if not faults and midpoint is None and detail['result']['progress']['succeeded']==6:
            midpoint=detail
            # A new application/store/worker reads state from disk.
            app=create_app(db,ai_client=active)
            worker=VisibilityJobs(app.state.store,active,clock=lambda:clock[0])
        if detail['result']['status'] not in ('running','pending'):break
    final=worker.detail(job)
    complete=final['result']['progress']['succeeded']==12
    keys=[(r['prompt_id'],r['phase'],r['repeat']) for r in final['attempt_log'] if not r.get('error')]
    cache_hits=final['result']['usage']['cache_hits']
    if faults:
        errors=[r for r in final['attempt_log'] if r.get('error')]
        base=final['config']['retry']['backoff_seconds']
        checks=dict(retries_bounded=len(errors)==2 and complete,
                    backoff_recorded=scheduled_delays[:2]==[base,base*2],other_tasks_completed=complete)
    else:
        checks=dict(interrupted_around_halfway=bool(midpoint),resumed_completed=complete,
                    no_duplicate_completed_calls=complete and len(keys)==len(set(keys)) and len(keys)+cache_hits==12,
                    snapshots_unchanged=bool(midpoint) and midpoint['corpus_manifest']==final['corpus_manifest'])
    artifact=dict(case_id=case_id,checks=checks,measurement_kind=measurement_kind(client),formal_mini_web=mini_web,
        input_origin='authored_runtime_fixture',b04_embedding_origin='fixture_basis_for_state_test_only',
        controlled_faults=faults,completion_limit_override=getattr(client,'completion_limit',None),
        cache_origin=cache_origin,seeded_cache_entries=len(cache_rows),
        scheduled_backoff_seconds=scheduled_delays,midpoint=midpoint,result=final)
    save(path,artifact)
    return dict(uc='uc07',case_id=case_id,measurement_kind=measurement_kind(client),**scope,checks=checks,artifacts=[shown(path)])


def publish_evidence(records):
    """Publish validated references only; preserve the previous report for review."""
    from backend.domains.brand.evaluation.acceptance import score_scenarios
    path = ROOT/'.local/scenario-evidence.json'
    previous = read_json(path) if path.is_file() else dict(records=[])
    merged = {(row['uc'], row['case_id']): row for row in previous['records']}
    merged.update({(row['uc'], row['case_id']): row for row in records})
    packet = dict(records=list(merged.values()))
    score_scenarios(packet)
    if path.is_file():
        save(ROOT/'.local/scenario-evidence-history'/f'{time.time_ns()}.json', previous)
    save(path, packet)
    return packet


def main(argv=None):
    import argparse
    import os
    from backend.llm.provider import configured_client
    from backend.llm.embeddings import UpstageEmbeddings
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--enable-provider',action='store_true')
    parser.add_argument('--publish-evidence',action='store_true',help='Publish results, including failures, for offline/admin eval.')
    parser.add_argument('--token-budget',type=int,required=True)
    parser.add_argument('--directory',type=Path,default=ROOT/'.local/scenario-provider-trial')
    parser.add_argument('--budget-file',type=Path,help='Reuse the same ledger for every retry/run in this authorized budget.')
    parser.add_argument('--suite',choices=('uc01','uc01-multi','uc07','uc07-labels','all'),default='all')
    parser.add_argument('--cases',help='Chỉ chạy các ca UC01 này, cách nhau bằng dấu phẩy.')
    parser.add_argument('--corpus',choices=('controlled','mini-web'),default='controlled',help='Kho nguồn cho các ca UC07.')
    args=parser.parse_args(argv)
    if args.cases and args.suite not in ('uc01','uc01-multi'):
        parser.error('--cases chỉ dùng với --suite uc01 hoặc uc01-multi.')
    if args.suite=='uc01-multi' and args.publish_evidence:
        parser.error('Bộ nhiều chủ đề không thuộc kịch bản nghiệm thu nên không công bố.')
    if not args.enable_provider or not 1 <= args.token_budget <= MAX_CLI_BUDGET:
        parser.error(f'Cần --enable-provider và ngân sách 1-{MAX_CLI_BUDGET} token đã được cho phép.')
    directory=args.directory.resolve()
    if not directory.is_relative_to((ROOT/'.local').resolve()):
        parser.error('Kết quả trial phải nằm trong .local của repo.')
    client=configured_client(os.environ)
    if not client: parser.error('Chưa cấu hình client trong môi trường tiến trình.')
    budget_file=(args.budget_file or directory/'budget.json').resolve()
    if not budget_file.is_relative_to((ROOT/'.local').resolve()):
        parser.error('Ledger phải nằm trong .local của repo.')
    ledger=TokenLedger(budget_file,args.token_budget)
    bounded=BudgetClient(client,ledger,directory/'calls')
    measured=BudgetClient(one_model(client),ledger,directory/'calls')  # UC07 compares one model with itself.
    if args.suite=='uc07-labels':
        report=run_uc07_labels(measured,directory)
        print(json.dumps(dict(charged_tokens=ledger.data['charged'],limit=ledger.data['limit'],agent_status=report['agent_status'],
            metrics=report['score']['metrics']),ensure_ascii=False))
        return
    records=[]
    if args.suite in ('uc01','uc01-multi','all'):
        embedding=UpstageEmbeddings(os.environ.get('UPSTAGE_API_KEY',''))
        try:records+=run_uc01(bounded,BudgetEmbeddings(embedding,ledger),directory,
                              UC01_MULTI_SCENARIOS if args.suite=='uc01-multi' else 'acceptance-scenarios.json',
                              [c.strip() for c in args.cases.split(',')] if args.cases else None)
        finally:embedding.close()
    if args.suite in ('uc07','all'):
        mini_web=args.corpus=='mini-web'
        records+=run_uc07_answers(measured,directory,mini_web=mini_web,with_agent=mini_web)
        for faults in (False,True):
            try:records.append(run_uc07_state(measured,directory,faults=faults,mini_web=mini_web))
            except Exception as error:
                save(directory/f"state-error-{'retry' if faults else 'restart'}.json",dict(error_code=getattr(error,'code',type(error).__name__)))
    save(directory/'evidence.json',dict(records=records))
    if args.publish_evidence:
        publish_evidence(records)
    print(json.dumps(dict(charged_tokens=ledger.data['charged'],limit=ledger.data['limit'],
        scenarios=[dict(uc=r['uc'],case_id=r['case_id'],passed=all(r['checks'].values())) for r in records]),ensure_ascii=False))


if __name__=='__main__':
    main()
