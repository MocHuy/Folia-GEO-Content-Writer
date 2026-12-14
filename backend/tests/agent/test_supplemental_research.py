"""Offline contract checks, not measurements of a live model's accuracy."""
import copy

import pytest

from backend.agent.content import evidence_hash
from backend.agent.evidence_assessment import assess_claim
from backend.agent.supplemental_research import merge_sources, request_sources
from backend.agent.verification import validate_checking
from backend.agent.writer import write_article
from backend.agent.writer_contracts import draft_output
from backend.domains.editorial.validators import validate_article
from backend.domains.knowledge.source_retrieval import snapshot
from backend.tools.demos.n4_demo import sample
from backend.contracts.llm_contracts import ProviderError, validate


def source(name, quote='Tai nghe Alpha phát nhạc liên tục 8 giờ.', tier='B', domain=None):
    return snapshot({'id': name, 'title': 'Pin tai nghe Alpha', 'content': quote, 'origin': 'web',
                     'originalUrl': f'https://{domain or name + ".example"}/pin',
                     'domain': domain or name + '.example', 'trustTier': tier})


def output(chunks, relations=None, verdict='supported'):
    relations = relations or ['entails'] * len(chunks)
    return {'claimId': 'claim', 'verdict': verdict, 'evidenceIds': [c['id'] for c in chunks],
            'checks': dict.fromkeys(('subject', 'predicate', 'quantity', 'scope'), True),
            'explanation': 'Kết luận mẫu từ stub.',
            'assessments': [{'evidenceId': c['id'], 'relation': rel,
                             'checks': dict.fromkeys(('subject', 'predicate', 'quantity', 'scope'), True),
                             'currency': 'unknown', 'reason': 'Đoạn nguồn mẫu được xét riêng.'}
                            for c, rel in zip(chunks, relations)]}


def chunks(*sources):
    return [{**c, 'domain': s['domain'], 'trustTier': s['trustTier'], 'snapshotId': s['snapshotId']}
            for s in sources for c in s['chunks']]


CLAIM = {'id': 'claim', 'text': 'Tai nghe Alpha phát nhạc liên tục 8 giờ.', 'claimType': 'numerical',
         'location': {'path': 'content.0.paragraphs.0.sentence.0'}}


def test_two_b_sources_must_each_support_the_quantity():
    bank = chunks(source('one'), source('two', 'Tai nghe Alpha có hỗ trợ sạc nhanh.'))
    result = assess_claim(CLAIM, output(bank, ['entails', 'neutral']), bank)
    assert result['verdict'] == 'unverifiable'
    assert result['abstainReason'] == 'tier_insufficient'
    assert 'chưa có' in result['explanation']
    assert result['evidenceAssessment']['items'][1]['relation'] == 'neutral'


def test_mismatched_range_does_not_override_a_direct_supporting_source():
    bank = chunks(source('one', tier='A'), source('two', 'Tai nghe Alpha phát nhạc từ 3 đến 5 giờ.'))
    result = assess_claim(CLAIM, output(bank, ['entails', 'neutral'], verdict='contradicted'), bank)
    assert result['verdict'] == 'supported'
    assert result['modelVerdict'] == 'contradicted'
    assert 'hỗ trợ' in result['explanation']


def test_overlapping_battery_ranges_are_not_logical_refutations():
    claim = {**CLAIM, 'text': 'Tai nghe Alpha phát nhạc từ 4 đến 8 giờ.'}
    bank = chunks(source('one', 'Tai nghe Alpha phát nhạc từ 3,5 đến 4,5 giờ.'))
    result = assess_claim(claim, output(bank, ['refutes'], verdict='contradicted'), bank)
    assert result['verdict'] == 'unverifiable'
    assert result['evidenceAssessment']['items'][0]['relation'] == 'neutral'


def test_support_and_refutation_stay_unresolved_and_do_not_mutate_article():
    bank = chunks(source('one', tier='A'), source('two', 'Tai nghe Alpha chỉ phát nhạc liên tục 4 giờ.'))
    article = {'writerContractVersion': 1, 'citations': [], 'content': [{'paragraphs': ['Giữ nguyên bản thảo.']}]}
    before = copy.deepcopy(article)
    result = assess_claim(CLAIM, output(bank, ['entails', 'refutes']), bank, article=article)
    assert result['verdict'] == 'unverifiable'
    assert result['abstainReason'] == 'evidence_conflict'
    assert result['evidenceAssessment']['metrics']['consistency'] == 'fail'
    assert article == before


def test_missing_citation_binding_cannot_pass_even_with_two_b_sources():
    bank = chunks(source('one'), source('two'))
    article = {'writerContractVersion': 1, 'citations': [
        {'location': 'content.0.paragraphs.0', 'sourceId': 'one', 'chunkId': bank[0]['id']}]}
    result = assess_claim(CLAIM, output(bank), bank, article=article)
    assert result['abstainReason'] == 'citation_mismatch'
    article['citations'].append({'location': 'content.0.paragraphs.0', 'sourceId': 'two', 'chunkId': bank[1]['id']})
    result = assess_claim(CLAIM, output(bank), bank, article=article)
    assert result['verdict'] == 'supported'
    assert result['evidenceAssessment']['metrics']['currency'] == 'unknown'

def test_qualitative_claim_passes_on_cited_chunk_when_another_supporting_chunk_is_uncited():
    claim = {**CLAIM, 'text': 'Tai nghe Alpha phát nhạc liên tục.', 'claimType': 'qualitative'}
    bank = chunks(source('one'), source('two'))
    article = {'writerContractVersion': 1, 'citations': [
        {'location': 'content.0.paragraphs.0', 'sourceId': 'one', 'chunkId': bank[0]['id']}]}
    result = assess_claim(claim, output(bank), bank, article=article)
    assert result['verdict'] == 'supported'
    assert result['abstainReason'] is None
    assert result['evidenceAssessment']['metrics']['citationBinding'] == 'partial'
    assert 'chưa được trích' in result['explanation']


def test_numerical_claim_passes_on_one_cited_tier_a_chunk_despite_an_uncited_one():
    bank = chunks(source('one', tier='A'), source('two'))
    article = {'writerContractVersion': 1, 'citations': [
        {'location': 'content.0.paragraphs.0', 'sourceId': 'one', 'chunkId': bank[0]['id']}]}
    result = assess_claim(CLAIM, output(bank), bank, article=article)
    assert result['verdict'] == 'supported'
    assert result['evidenceAssessment']['metrics']['citationBinding'] == 'partial'


def test_citing_a_chunk_the_checker_did_not_accept_still_fails():
    bank = chunks(source('one', tier='A'), source('two', 'Tai nghe Alpha có hỗ trợ sạc nhanh.'))
    article = {'writerContractVersion': 1, 'citations': [
        {'location': 'content.0.paragraphs.0', 'sourceId': 'two', 'chunkId': bank[1]['id']}]}
    result = assess_claim(CLAIM, output(bank, ['entails', 'neutral']), bank, article=article)
    assert result['verdict'] == 'unverifiable'
    assert result['abstainReason'] == 'citation_mismatch'
    assert result['evidenceAssessment']['metrics']['citationBinding'] == 'fail'




@pytest.mark.parametrize('relation', ['same_domain', 'same_snapshot'])
def test_duplicate_provenance_is_not_two_independent_b_sources(relation):
    bank = chunks(source('one'), source('two'))
    bank[1]['domain' if relation == 'same_domain' else 'snapshotId'] = bank[0]['domain' if relation == 'same_domain' else 'snapshotId']
    assert assess_claim(CLAIM, output(bank), bank)['verdict'] == 'unverifiable'


@pytest.mark.parametrize('tiers,cited_indices', [('ABB', [0]), ('BBB', [0, 1])])
def test_sufficient_citation_subset_does_not_require_every_supporting_source(tiers, cited_indices):
    bank = chunks(*(source(str(i), tier=tier) for i, tier in enumerate(tiers)))
    article = {'writerContractVersion': 1, 'citations': [
        {'location': 'content.0.paragraphs.0', 'sourceId': bank[i]['sourceId'], 'chunkId': bank[i]['id']}
        for i in cited_indices]}
    before = copy.deepcopy(article)
    result = assess_claim(CLAIM, output(bank), bank, article=article)
    assert result['verdict'] == 'supported'
    assert result['evidenceAssessment']['metrics']['citationBinding'] == 'partial'
    assert article == before


def test_final_contradiction_hands_to_human_without_more_search_or_writing(monkeypatch):
    from backend.agent.workflow import advance
    a = article()
    a.update(stageIndex=1, status='checking', writerContractVersion=1, runCallCount=0,
             verification={'complete': True, 'round': 2}, approval={'id': 'old'},
             claims=[{**CLAIM, 'checked': True, 'verdict': 'contradicted'}])
    monkeypatch.setattr('backend.agent.workflow.advance_verification', lambda *args: True)
    def unexpected(*args, **kwargs):
        raise AssertionError('Final contradiction must wait for a human')
    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', unexpected)
    class Client:
        model = 'stub'
        def for_model(self, model):
            return self
        json = unexpected
    advance(a, {'sources': []}, Client())
    assert a['stageIndex'] == 3 and a['status'] == 'review'
    assert a['approval'] is None
    assert 'chủ động kiểm chứng lại' in a['trace'][-1]['message']


def test_currency_alone_does_not_reject_supported_claim():
    bank = chunks(source('one', tier='A'))
    bank[0]['publishedAt'] = '2015-01-01'
    out = output(bank)
    out['assessments'][0]['currency'] = 'fail'
    assert assess_claim(CLAIM, out, bank)['verdict'] == 'supported'


def test_missing_date_cannot_be_reported_as_current_by_the_model():
    bank = chunks(source('one', tier='A'))
    out = output(bank)
    out['assessments'][0]['currency'] = 'pass'
    assert assess_claim(CLAIM, out, bank)['evidenceAssessment']['metrics']['currency'] == 'unknown'


def test_wrong_explicit_year_still_fails_without_currency_gate():
    bank = chunks(source('one', 'Aquafina ra mắt năm 2002.', tier='A'))
    claim = {**CLAIM, 'text': 'Aquafina ra mắt năm 2020.'}
    assert assess_claim(claim, output(bank), bank)['verdict'] == 'unverifiable'


def test_recheck_uses_current_domain_tier_and_restarts_stale_evidence_report(monkeypatch):
    from backend.agent.workflow import advance
    from backend.agent.content import begin
    a = article()
    page = source('brand', tier='C')
    a.update(stageIndex=1, status='checking', evidenceSources=[page], runCallCount=0)
    begin(a)['round'] = 2
    previous_report = a['verification']['id']

    def checking(value, call, limit):
        assert value['evidenceSources'][0]['effectiveTrustTier'] == 'A'
        assert value['verification']['evidenceHash'] == evidence_hash(value)
        assert value['verification']['id'] != previous_report
        assert value['verification']['round'] == 2
        return False

    monkeypatch.setattr('backend.agent.workflow.advance_verification', checking)
    class Client:
        model = 'stub'
        def for_model(self, model):
            return self
    advance(a, {'sources': [], 'sourceDomains': [dict(domain='brand.example',
        policyStatus='allowlist', trustTier='A')]}, Client())


def test_fast_charging_without_hours_never_counts_as_a_second_support_even_if_model_says_so():
    bank = chunks(source('one'), source('two', 'Tai nghe Alpha hỗ trợ sạc nhanh 5 phút.'))
    result = assess_claim(CLAIM, output(bank), bank)
    assert result['abstainReason'] == 'tier_insufficient'
    assert result['evidenceAssessment']['items'][1]['relation'] == 'neutral'


def test_checking_rejects_missing_duplicate_and_foreign_per_chunk_judgments():
    bank = chunks(source('one'))
    out = output(bank)
    for assessments in [[], [out['assessments'][0]] * 2, [{**out['assessments'][0], 'evidenceId': 'foreign'}]]:
        with pytest.raises(ProviderError):
            validate_checking({'results': [{**out, 'assessments': assessments}]}, [CLAIM], {'claim': bank})


def test_source_merge_preserves_cited_snapshots_and_existing_marker_order():
    first, second = source('one'), source('two')
    article = {'id': 'merge-test', 'evidenceSources': [first], 'sourceIds': ['one'], 'citations': [], 'content': []}
    held = article['evidenceSources']
    old_quote = first['chunks'][0]['quote']
    newer = source('one', 'Tai nghe Alpha phát nhạc 20 giờ.')
    assert merge_sources(article, [newer, second]) == ['two']
    assert article['sourceIds'] == ['one', 'two']
    assert held is not article['evidenceSources']
    assert [s['id'] for s in held] == ['one']
    assert first['chunks'][0]['quote'] == old_quote


class Service:
    def __init__(self, selected):
        self.selected, self.calls = selected, []

    def search_topic(self, *args, **kwargs):
        self.calls.append(kwargs)
        return {'sources': self.selected, 'allSources': self.selected,
                'retrieval': {'sources': self.selected, 'coverage': 'sufficient'}, 'budget': {'searches': 1}}

    def retrieve(self, *args, **kwargs):
        self.calls.append(kwargs)
        return {'sources': self.selected, 'coverage': 'sufficient' if self.selected else 'insufficient'}


def article():
    data = sample()
    return {'id': 'supplement-test', 'title': data['outline']['title'], 'requestedTopic': 'Pha trà', 'outline': data['outline'],
            'targetPrompts': data['outline']['target_prompts'], 'brandSnapshot': data['brand'],
            'evidenceSources': data['sources'], 'sourceIds': [s['id'] for s in data['sources']],
            'researchMode': 'web', 'trace': [], 'content': [], 'contentVersion': 0}


def scope_call(accepted=True):
    def call(node, system, data, schema, name, *args, **kwargs):
        assert name == 'geo_research_request_scope'
        result = {'accepted': [accepted] * len(data['requests']), 'reason': 'Phạm vi mẫu.'}
        validate(schema, result)
        return result
    return call


REQUEST = {'text': 'Pha trà dùng dụng cụ gì?', 'reason': 'Cần căn cứ cho mục dụng cụ.', 'section_id': 'prepare'}


def test_writer_handoff_finds_sources_and_shared_round_limit_stops_search():
    a = article()
    service = Service([source('new')])
    first = request_sources(a, {}, scope_call(), service, [REQUEST], requester='writer')
    assert first['status'] == 'found' and a['sourceIds'][-1] == 'new'
    request_sources(a, {}, scope_call(), service, [{**REQUEST, 'text': 'Pha trà chọn cốc thế nào?'}], requester='writer')
    blocked = request_sources(a, {}, scope_call(), service, [{**REQUEST, 'text': 'Pha trà chọn bình thế nào?'}], requester='check')
    assert blocked['status'] == 'limit'
    assert len(service.calls) == 2
    assert all(c['max_searches'] <= 3 for c in service.calls)
    assert any(t.get('recipient') == 'research' for t in a['trace'])


def test_supplemental_research_does_not_use_rediscovered_removed_url():
    from backend.domains.knowledge.article_sources import attach, remove_attachment

    a = article()
    removed = source('removed')
    remove_attachment(a, attach(a, removed))
    rediscovered = {**removed, 'id': 'different-id'}
    service = Service([rediscovered])
    result = request_sources(a, {}, scope_call(), service, [REQUEST], requester='check')
    assert result['status'] == 'no_evidence'
    assert not service.calls[0]['source_filter'](rediscovered)
    assert [s['id'] for s in a['evidenceSources']] == ['tea-guide']
    assert a['sourceIds'] == ['tea-guide', 'removed']


@pytest.mark.parametrize('case,expected', [('none', 'no_evidence'), ('scope', 'out_of_scope'),
                                          ('budget', 'budget_exhausted'), ('unavailable', 'unavailable')])
def test_search_failures_have_explicit_stop_results(case, expected):
    a = article()
    service = Service([])
    if case == 'budget':
        a['webResearch'] = {'budget': {'searches': 20, 'maxSearches': 20}}
    result = request_sources(a, {}, scope_call(case != 'scope'), None if case == 'unavailable' else service,
                             [REQUEST], requester='writer')
    assert result['status'] == expected
    assert a['sourceIds'] == ['tea-guide']
    if case != 'none':
        assert not service.calls


def test_run_budget_exhaustion_is_not_a_negative_factual_finding():
    a = article()
    def exhausted(*args, **kwargs):
        raise ProviderError('run_budget', 'Hết lượt.')
    result = request_sources(a, {}, exhausted, Service([]), [REQUEST], requester='writer')
    assert result['status'] == 'budget_exhausted'
    assert not result['added']


def test_failed_search_does_not_refund_reserved_search_budget():
    a = article()
    a['webResearch'] = {'budget': {'searches': 18, 'maxSearches': 20}}
    service = Service([])
    def interrupted(*args, **kwargs):
        service.calls.append(kwargs)
        raise ProviderError('search_timeout', 'Hết thời gian tìm.')
    service.search_topic = interrupted
    first = request_sources(a, {}, scope_call(), service, [REQUEST], requester='writer')
    second = request_sources(a, {}, scope_call(), service,
        [{**REQUEST, 'text': 'Pha trà chọn bình thế nào?'}], requester='writer')
    assert first['status'] == 'error' and second['status'] == 'budget_exhausted'
    assert len(service.calls) == 1 and service.calls[0]['max_searches'] == 2


def test_writer_resumes_current_batch_with_new_sources_and_stable_markers():
    a = article()
    data = sample()
    addition = source('new', 'Bạn chọn dụng cụ phù hợp.', tier='A')
    calls = []
    def call(node, system, payload, schema, name, *args, **kwargs):
        calls.append(payload)
        result = draft_output(data['draft'])
        if len(calls) == 1:
            result['research_requests'] = [REQUEST]
        else:
            assert payload['research_feedback'][0]['status'] == 'found'
            assert payload['untrustedSources'][-1]['id'] == 'new'
            result['excerpt']['citations'] = [{'sourceId': 'new', 'chunkId': addition['chunks'][0]['id']}]
        validate(schema, result)
        kwargs['validate_output'](result)
        return result
    def research(requests):
        merge_sources(a, [addition])
        return {'status': 'found', 'summary': 'Nguồn mẫu.', 'added': ['new']}
    write_article(a, call, request_research=research)
    assert len(calls) == 2
    assert a['sourceIds'] == ['tea-guide', 'new']
    assert a['excerpt'].endswith('[2]')


def test_duplicate_paragraph_list_finding_is_actionable_and_keeps_the_draft():
    a = article()
    text = 'Tai nghe có thể được lựa chọn theo nhu cầu nghe nhạc của từng người trong văn phòng.'
    a['content'] = [{'id': 'main', 'heading': 'Lựa chọn', 'paragraphs': [text], 'list': [text], 'table': []}]
    a['id'] = 'duplicate'
    before = copy.deepcopy(a)
    findings = [i for i in validate_article(a)['issues'] if i['rule_id'] == 'geo-duplicate-passages']
    assert findings[0]['location'] == 'content.0.list.0'
    assert 'content.0.paragraphs.0' in findings[0]['message']
    assert a == before


def test_checker_handoff_preserves_refuting_evidence_and_never_rewrites_content():
    a = article()
    a['content'] = [{'heading': 'Pin', 'paragraphs': [CLAIM['text']]}]
    body = copy.deepcopy(a['content'])
    original_hash = evidence_hash(a)
    service = Service([source('refuting', 'Tai nghe Alpha chỉ phát nhạc liên tục 4 giờ.', tier='A')])
    def call(node, system, payload, schema, name, *args, **kwargs):
        assert name == 'geo_supplement_evidence'
        c = payload['untrustedClaims'][0]
        row = output(c['evidence'], ['refutes'] * len(c['evidence']), verdict='contradicted')
        row['claimId'] = c['claimId']
        result = {'results': [row], 'review': {'score': 0, 'summary': 'Nguồn bác bỏ mẫu.', 'issues': []}}
        validate(schema, result)
        kwargs['validate_output'](result)
        return result
    result = request_sources(a, {}, call, service,
        [{'text': CLAIM['text'], 'reason': 'Cần đối chiếu.', 'section_id': 'content.0'}], requester='check')
    assert result['assessments'][0]['verdict'] == 'contradicted'
    assert a['content'] == body and evidence_hash(a) != original_hash
    assert a['verification'] is None


def test_repeated_request_does_not_search_again():
    a = article()
    service = Service([])
    request_sources(a, {}, scope_call(), service, [REQUEST], requester='writer')
    result = request_sources(a, {}, scope_call(), service, [REQUEST], requester='check')
    assert result['status'] == 'duplicate'
    assert len(service.calls) == 1


def test_workflow_restarts_verification_after_adopting_supplemental_evidence(monkeypatch):
    from backend.agent.workflow import advance
    a = article()
    a.update(stageIndex=1, status='checking', writerContractVersion=1, runCallCount=0,
             claims=[{**CLAIM, 'verdict': 'unverifiable', 'explanation': 'Cần nguồn.'}])
    a['content'] = [{'heading': 'Pin', 'paragraphs': [CLAIM['text']]}]
    body = copy.deepcopy(a['content'])
    monkeypatch.setattr('backend.agent.workflow.advance_verification', lambda *args: True)
    def research(article, *args, **kwargs):
        assert kwargs['requester'] == 'check'
        merge_sources(article, [source('extra')])
        article['verification'] = None
        return {'added': ['extra']}
    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', research)
    class Client:
        model = 'stub'
        def for_model(self, model):
            return self
    advance(a, {'sources': []}, Client())
    assert a['stageIndex'] == 1 and a['status'] == 'checking'
    assert a['verification'] is None and a['content'] == body


def test_writer_gets_negative_search_result_and_omits_pending_idea():
    a = article()
    data = sample()
    calls = []
    def call(node, system, payload, schema, name, *args, **kwargs):
        calls.append(payload)
        result = draft_output(data['draft'])
        if len(calls) == 1:
            result['research_requests'] = [REQUEST]
        else:
            assert payload['research_feedback'][0]['status'] == 'no_evidence'
        return result
    write_article(a, call, request_research=lambda requests: {'status': 'no_evidence', 'summary': 'Không có nguồn.', 'added': []})
    assert len(calls) == 2 and a['sourceIds'] == ['tea-guide']


def test_writer_missing_info_requests_evidence_even_when_explicit_requests_are_empty():
    a, data, payloads, requests = article(), sample(), [], []
    def call(node, system, payload, schema, name, *args, **kwargs):
        payloads.append(payload)
        result = draft_output(data['draft'])
        result['missing_info'] = ['Chưa có nguồn trực tiếp về cách chọn dụng cụ.']
        return result
    def research(items):
        requests.extend(items)
        return {'status': 'no_evidence', 'summary': 'Chưa đủ nguồn.', 'added': []}
    write_article(a, call, request_research=research)
    assert len(requests) == 1 and requests[0]['section_id'] == 'prepare'
    assert 'Chưa có nguồn trực tiếp' in requests[0]['reason']
    assert len(payloads) == 2


def test_supplemental_handoffs_and_page_events_are_published_before_search_returns():
    a, observed = article(), []
    service = Service([])
    def search(*args, **kwargs):
        assert observed[0]['researchEventEntry']['recipient'] == 'research'
        for phase in ('plan', 'query'):
            kwargs['on_event']({'researchStage': 'allowlist', 'phase': phase, 'status': 'complete', 'message': 'Đang tìm bổ sung.'})
        assert len(observed) >= 4
        return {'sources': [], 'retrieval': {'sources': [], 'coverage': 'insufficient'}, 'budget': {'searches': 1}}
    service.search_topic = search
    request_sources(a, {}, scope_call(), service, [REQUEST], requester='writer', observe=observed.append)
    assert observed[-1]['researchEventEntry']['recipient'] == 'writer'
    assert all(e['researchEventEntry']['supplementalRound'] == 1 for e in observed)
    assert all(e['researchEventEntry']['id'] in {t['id'] for t in a['trace']} for e in observed)


def test_curator_checks_each_requested_claim_in_a_separate_bounded_response():
    a, batches = article(), []
    service = Service([source('support', tier='A')])
    def call(node, system, payload, schema, name, *args, **kwargs):
        assert name == 'geo_supplement_evidence'
        batches.append(payload['untrustedClaims'])
        assert len(payload['untrustedClaims']) == 1
        item = payload['untrustedClaims'][0]
        row = output(item['evidence'])
        row['claimId'] = item['claimId']
        result = {'results': [row], 'review': {'score': 100, 'summary': 'Kiểm thử riêng từng ý.', 'issues': []}}
        validate(schema, result)
        kwargs['validate_output'](result)
        return result
    result = request_sources(a, {}, call, service,
        [{'text': CLAIM['text'] + suffix, 'reason': 'Cần nguồn.', 'section_id': 'content.0'}
         for suffix in (' Một lần sạc.', ' Khi nghe nhạc.', ' Ở chế độ mặc định.')], requester='check')
    assert result['status'] == 'found'
    assert len(batches) == len(result['assessments']) == 3


def test_checker_consent_decline_continues_editor_without_search(monkeypatch):
    from backend.agent.workflow import advance
    a = article()
    a.update(stageIndex=1, status='checking', writerContractVersion=1, runCallCount=0,
             researchConsent={'status': 'declined'},
             claims=[{**CLAIM, 'verdict': 'unverifiable', 'explanation': 'Missing'}])
    monkeypatch.setattr('backend.agent.workflow.advance_verification', lambda *args: True)
    def unexpected(*args, **kwargs):
        raise AssertionError('Declined search must not execute')
    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', unexpected)
    class Client:
        model = 'stub'
        def for_model(self, model):
            return self
    advance(a, {'sources': []}, Client())
    assert a['stageIndex'] == 2 and a['status'] == 'checking'


def test_checker_waits_for_consent_after_allowlist_search(monkeypatch):
    from backend.agent.workflow import advance
    a = article()
    a.update(stageIndex=1, status='checking', writerContractVersion=1, runCallCount=0,
             claims=[{**CLAIM, 'verdict': 'unverifiable', 'explanation': 'Missing'}])
    monkeypatch.setattr('backend.agent.workflow.advance_verification', lambda *args: True)
    calls = []
    def research(article, *args, **kwargs):
        calls.append(kwargs)
        article['supplementalResearch'] = {'rounds': [{'requester': 'check'}], 'seen': [CLAIM['text'].casefold()]}
        return {'added': []}
    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', research)
    class Client:
        model = 'stub'
        def for_model(self, model):
            return self
    class Research:
        def search_topic(self, *args, **kwargs):
            raise AssertionError('No expansion before consent')
    advance(a, {'sources': []}, Client(), research_client=Research())
    assert a['researchConsent']['status'] == 'pending'
    assert a['status'] == 'review'
    assert len(calls) == 1 and not calls[0].get('expansion')


def test_checker_expansion_requires_current_consent(monkeypatch):
    from backend.agent.workflow import advance
    from backend.agent.content import content_hash, evidence_hash
    a = article()
    a.update(stageIndex=1, status='checking', writerContractVersion=1, runCallCount=0,
             claims=[{**CLAIM, 'verdict': 'unverifiable', 'explanation': 'Missing'}])
    a['researchConsent'] = {'status': 'accepted', 'requests': [REQUEST],
                            'contentHash': content_hash(a), 'evidenceHash': evidence_hash(a)}
    monkeypatch.setattr('backend.agent.workflow.advance_verification', lambda *args: True)
    calls = []
    def research(*args, **kwargs):
        calls.append(kwargs)
        return {'added': []}
    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', research)
    class Client:
        model = 'stub'
        def for_model(self, model):
            return self
    advance(a, {'sources': []}, Client())
    assert len(calls) == 1 and calls[0]['expansion'] is True
    assert a['researchConsent']['status'] == 'consumed'
    a.update(stageIndex=1, status='checking')
    advance(a, {'sources': []}, Client())
    assert len(calls) == 1
