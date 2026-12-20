"""Comprehensive offline tests for Bé Lứt (Supervisor Agent) covering all 23 scenarios.

Uses deterministic stub clients and offline fixtures only; never reads .env or
calls external model/search providers.
"""
import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.agent.content import begin, can_approve, content_hash, evidence_hash, touch
from backend.agent.supervisor import (
    MAX_AUTO_REVISIONS,
    MAX_SUPERVISOR_LLM_CALLS,
    build_grouped_research_requests,
    classify_editor_findings,
    consult_supervisor_llm,
    decide_after_editor,
    decide_after_verification,
    editor_report_status,
    ensure_supervisor,
    find_real_internal_links,
    format_research_stop_summary,
    group_unresolved_claims,
    summarize_evidence_progress,
    supervisor_public_view,
)
from backend.agent.workflow import advance
from backend.contracts.llm_contracts import ProviderError
from backend.core.runtime import _tick_article
from backend.tools.demos.n4_demo import FixtureClient, run_demo
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.source_retrieval import snapshot


def _make_source(sid='src-tea-1', url='https://example.org/tra-xanh', title='Hướng dẫn pha trà xanh',
                 quote='Nhiệt độ nước 80 độ C giúp giữ hương vị trà xanh tự nhiên.', tier='A'):
    raw = {
        'id': sid,
        'title': title,
        'collection': 'Test',
        'domain': 'example.org',
        'originalUrl': url,
        'origin': 'web',
        'trustTier': tier,
        'effectiveTrustTier': tier,
        'updatedAt': '2026-12-01T00:00:00Z',
        'content': quote,
    }
    return snapshot(raw)


class StubClient(FixtureClient):
    def for_model(self, model):
        return self


def _demo_article_ready_for_stage(stage_index=2, **overrides):
    article = run_demo()
    defaults = {
        'id': 'art-sup-1',
        'engine': 'ai',
        'model': 'fixture',
        'stageIndex': stage_index,
        'status': 'checking' if stage_index in {1, 2} else 'writing',
        'runCallCount': 0,
        'maxRunCalls': 100,
        'editorRevisionCount': 0,
        'revisionCount': 0,
    }
    defaults.update(overrides)
    article.update(defaults)
    return article


def _make_supported_verification(article):
    src = article['evidenceSources'][0]
    src['origin'] = 'web'
    src['originalUrl'] = src.get('originalUrl') or 'https://example.org/tra'
    src['effectiveTrustTier'] = 'A'
    src['trustTier'] = 'A'
    chunk = src['chunks'][0]
    chunk['effectiveTrustTier'] = 'A'
    chunk['trustTier'] = 'A'
    # Bind citation cleanly with visible [1] marker so both compliance-citation and grounding checks pass.
    if '[1]' not in article['content'][0]['paragraphs'][0]:
        article['content'][0]['paragraphs'][0] = article['content'][0]['paragraphs'][0].rstrip() + ' [1]'
    article['citations'] = [{'location': 'content.0.paragraphs.0', 'sourceId': src['id'], 'chunkId': chunk['id']}]
    touch(article)
    report = begin(article)
    unit = next(u for u in report['units'] if u['path'].startswith('content.0.paragraphs.0'))
    claim = {
        'id': 'clm-1',
        'unitId': unit['id'],
        'text': unit['text'],
        'claimType': 'qualitative',
        'verdict': 'supported',
        'checked': True,
        'sourceId': src['id'],
        'quote': chunk['quote'],
        'evidenceIds': [chunk['id']],
        'evidence': [chunk],
        'evidenceAssessment': {
            'method': 'claim-evidence-rubric-v1',
            'metrics': {
                'directSupport': 'pass', 'scope': 'pass', 'independence': 'pass',
                'tierSufficiency': 'pass', 'currency': 'unknown', 'consistency': 'pass', 'citationBinding': 'pass',
            },
            'items': [{
                'evidenceId': chunk['id'], 'sourceId': src['id'], 'quote': chunk['quote'],
                'relation': 'entails', 'tier': 'A',
                'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                'reason': 'Nguồn hỗ trợ trực tiếp.', 'currency': 'unknown',
            }],
        },
        'importance': 'important',
        'location': {'heading': 'Mở bài', 'paragraphIndex': 0, 'sentenceIndex': 0, 'path': unit['path']},
    }
    for u in report['units']:
        report['classifications'][u['id']] = {
            'kind': 'claim' if u['id'] == unit['id'] else 'non_claim',
            'claimIds': [claim['id']] if u['id'] == unit['id'] else [],
        }
    report['claims'] = [claim]
    report['complete'] = True
    report['phase'] = 'complete'
    report['round'] = 1
    article['claims'] = copy.deepcopy(report['claims'])
    return report


# ---------------------------------------------------------------------------
# Scenario 1: Article succeeds immediately -> 0 LLM calls from Bé Lứt
# ---------------------------------------------------------------------------
def test_01_clean_article_uses_zero_supervisor_llm_calls():
    article = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article)

    calls = []

    class TrackingClient(FixtureClient):
        def for_model(self, model):
            return self

        def json(self, **request):
            calls.append(request['name'])
            return super().json(**request)

    advance(article, {'sources': article['evidenceSources'], 'articles': []}, TrackingClient())
    assert 'geo_supervisor_decision' not in calls
    assert article['supervisor']['llmCalls'] == 0
    assert article['supervisor']['state'] == 'ready'
    assert article['status'] == 'review'
    assert article.get('approval') is None
    assert can_approve(article) == []
    assert any(
        e.get('node') == 'supervisor' and 'đủ điều kiện gửi duyệt' in e.get('message', '')
        for e in article['trace']
    )


# ---------------------------------------------------------------------------
# Scenario 2: Bé Mè missing primary keyword -> targeted field repair only
# ---------------------------------------------------------------------------
def test_02_outline_missing_keyword_repaired_at_field_level_without_redoing_research():
    article = _demo_article_ready_for_stage(stage_index=-2, status='researching')
    article.pop('outline', None)
    seen_ops = []

    class OutlineKeywordClient(FixtureClient):
        def for_model(self, model):
            return self

        def json(self, **request):
            seen_ops.append(request['name'])
            if request['name'] == 'geo_outline':
                res = super().json(**request)
                # Strip keyword from title and meta_description while keeping sections/FAQ valid
                kw = res['data']['primary_keyword']
                res['data']['title'] = 'Hướng dẫn pha chế chuẩn vị tại nhà'
                res['data']['meta_description'] = 'Tìm hiểu cách pha đồ uống ngon đúng chuẩn và bảo quản hương vị lâu dài mỗi ngày.'
                assert kw.casefold() not in res['data']['title'].casefold()
                return res
            if request['name'] == 'geo_outline_field_repair':
                payload = json.loads(request['user'])
                kw = payload['primary_keyword']
                assert set(payload['fields_to_repair']) == {'title', 'meta_description'}
                return {
                    'data': {
                        'title': f'Cách pha {kw} đúng chuẩn tại nhà',
                        'meta_description': f'Hướng dẫn {kw} đúng kỹ thuật giúp giữ trọn hương vị tự nhiên, dễ áp dụng tại nhà mỗi ngày.',
                    },
                    'model': 'fixture',
                    'usage': {'promptTokens': 50, 'completionTokens': 40, 'totalTokens': 90},
                }
            return super().json(**request)

    advance(article, {'sources': article['evidenceSources']}, OutlineKeywordClient())
    assert article['stageIndex'] == 0
    assert article['status'] == 'writing'
    assert seen_ops.count('geo_outline') == 1
    assert seen_ops.count('geo_outline_field_repair') == 1
    assert article['supervisor']['outlineRepairs'] == 1
    assert article['supervisor']['llmCalls'] == 0
    assert any(e.get('node') == 'supervisor' and e.get('recipient') == 'outline' for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 3: Bé Tiêu encounters timeout during research -> recovery & accurate timing
# ---------------------------------------------------------------------------
def test_03_research_timeout_recovery_and_accurate_timing_diagnostics():
    src = _make_source()
    article = _demo_article_ready_for_stage(
        stage_index=-1,
        status='researching',
        researchMode='web',
        categories=['đồ_uống'],
        evidenceSources=[],
        sourceIds=[],
    )
    article.pop('outline', None)
    search_calls = []

    class StubResearchService(ResearchService):
        def __init__(self):
            self.store = None
            self.key = 'stub'

        @property
        def policy(self):
            return {}

        @property
        def domains(self):
            return ('example.org',)

        def eligible_sources(self, sources):
            return list(sources), []

        def search_topic(self, topic, prompts=(), **kwargs):
            search_calls.append(kwargs.get('queries'))
            if len(search_calls) == 1:
                raise ProviderError('timeout_read', 'Hết thời gian chờ kết nối tìm kiếm.')
            return {
                'query': topic,
                'queries': kwargs.get('queries', [topic]),
                'sources': [src],
                'allSources': [src],
                'retrieval': {'sources': [src], 'coverage': 'sufficient', 'missingQuestions': [], 'method': 'bm25', 'excludedChunks': 0},
                'coverage': 'sufficient',
                'stopReason': 'sufficient_evidence',
                'phaseTimings': {'discoveryMs': 1200, 'searchFetchMs': 800, 'retrievalMs': 300, 'followupMs': 0},
                'budget': {'maxSearches': 20, 'searches': 1, 'discoverySearches': 2, 'urlsFound': 1, 'maxUrls': 20},
                'skipped': [],
                'trace': [],
            }

        def retrieve(self, sources, query, **kwargs):
            return {'sources': list(sources), 'coverage': 'sufficient', 'missingQuestions': [], 'method': 'bm25', 'excludedChunks': 0}

    class RecoveryClient(FixtureClient):
        def for_model(self, model):
            return self

        def json(self, **request):
            if request['name'] == 'geo_research_recovery_queries':
                return {
                    'data': {'vietnameseQueries': ['nhiệt độ pha trà xanh chuẩn'], 'englishQuery': 'green tea brewing temperature'},
                    'model': 'fixture',
                    'usage': {},
                }
            if 'queries' in request.get('schema', {}).get('properties', {}):
                return {'data': {'queries': ['pha trà xanh']}, 'model': 'fixture', 'usage': {}}
            return super().json(**request)

    advance(article, {'sources': []}, RecoveryClient(), research_client=StubResearchService())
    assert len(search_calls) == 2
    assert article['stageIndex'] == 0
    assert article['supervisor']['researchRecoveries'] == 1
    assert any(e.get('node') == 'supervisor' and e.get('recipient') == 'research' for e in article['trace'])

    # Also verify accurate diagnostic wording when discovery consumed time (never misleading 0/20 alone).
    summary = format_research_stop_summary({
        'stopReason': 'time_budget_exhausted',
        'phaseTimings': {'discoveryMs': 12400, 'searchFetchMs': 100, 'retrievalMs': 50, 'followupMs': 0},
        'budget': {'searches': 0, 'discoverySearches': 4, 'maxSearches': 20},
    })
    assert '4 lượt khám phá nguồn' in summary
    assert 'khám phá và đánh giá tên miền' in summary


# ---------------------------------------------------------------------------
# Scenario 4: Source supports claim but citation binding is missing -> auto-repaired
# ---------------------------------------------------------------------------
def test_04_citation_mismatch_automatically_repaired_by_supervisor():
    article = _demo_article_ready_for_stage(stage_index=1)
    src = article['evidenceSources'][0]
    src['origin'] = 'web'
    chunk = src['chunks'][0]
    report = begin(article)
    target_unit = next(u for u in report['units'] if u['path'].startswith('content.0.paragraphs.'))
    claim = {
        'id': 'clm-cite-1',
        'unitId': target_unit['id'],
        'text': target_unit['text'],
        'verdict': 'unverifiable',
        'abstainReason': 'citation_mismatch',
        'checked': True,
        'evidenceAssessment': {
            'method': 'claim-evidence-rubric-v1',
            'metrics': {'citationBinding': 'fail'},
            'items': [{
                'evidenceId': chunk['id'],
                'sourceId': src['id'],
                'quote': chunk['quote'],
                'relation': 'entails',
                'tier': 'A',
                'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                'reason': 'Nguồn hỗ trợ trực tiếp.',
                'currency': 'unknown',
            }],
        },
        'location': {'heading': 'Mục 1', 'paragraphIndex': 0, 'sentenceIndex': 0, 'path': target_unit['path']},
    }
    report['claims'] = [claim]
    report['complete'] = True
    report['phase'] = 'complete'
    report['round'] = 1
    article['claims'] = copy.deepcopy(report['claims'])
    article['citations'] = []

    handled = decide_after_verification(
        article,
        {'sources': article['evidenceSources']},
        lambda *a, **kw: {},
        None,
        limit=100,
        non_stage_calls_fn=lambda a: a.get('runCallCount', 0),
    )
    assert handled is True
    assert article['stageIndex'] == 1
    assert article['status'] == 'checking'
    assert len(article['citations']) >= 1
    assert article['supervisor']['llmCalls'] == 0
    assert any(e.get('node') == 'supervisor' and 'trích dẫn' in e.get('message', '') for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 5: Many unresolved claims (21) grouped into one batch (not 21 LLM calls)
# ---------------------------------------------------------------------------
def test_05_many_unverified_claims_grouped_into_single_batch():
    article = _demo_article_ready_for_stage(stage_index=1)
    claims = []
    for i in range(56):
        claims.append({'id': f'sup-{i}', 'text': f'Khẳng định đúng {i}.', 'verdict': 'supported', 'checked': True})
    for i in range(21):
        claims.append({
            'id': f'unv-{i}',
            'text': f'Độ ẩm đất nên giữ mức {i + 10}% trong chậu.',
            'verdict': 'unverifiable',
            'abstainReason': 'no_relevant_sources',
            'importance': 'important' if i < 5 else 'minor',
            'checked': True,
            'explanation': 'Chưa có nguồn xác nhận con số này.',
            'location': {'heading': f'Mục {i % 4}', 'path': f'content.{i % 4}.paragraphs.0'},
        })
    article['claims'] = claims
    grouped = group_unresolved_claims(article)
    assert len(grouped['byCause']['missing_source']) == 21
    requests = build_grouped_research_requests(grouped['byCause']['missing_source'], max_items=3)
    assert len(requests) == 3  # Bounded batch, NOT 21 separate calls!


# ---------------------------------------------------------------------------
# Scenario 6: Supplemental research succeeds -> new sources added & re-verified
# ---------------------------------------------------------------------------
def test_06_supplemental_research_succeeds_and_triggers_reverification(monkeypatch):
    article = _demo_article_ready_for_stage(stage_index=1)
    article['claims'] = [{
        'id': 'c-gap-1',
        'text': 'Nhiệt độ pha trà ô long phù hợp là 90 độ C.',
        'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources',
        'importance': 'important',
        'checked': True,
        'explanation': 'Chưa có nguồn xác nhận 90 độ C.',
        'location': {'heading': 'Cách pha', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    called_requests = []

    def fake_request_sources(art, state, call, service, requests, **kwargs):
        called_requests.append(requests)
        art.setdefault('supplementalResearch', {'rounds': [], 'seen': []})['rounds'].append({'requester': 'check', 'status': 'found'})
        return {'status': 'found', 'summary': 'Đã bổ sung 1 nguồn mới.', 'added': ['src-new-1']}

    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', fake_request_sources)
    handled = decide_after_verification(
        article, {'sources': []}, lambda *a, **kw: {}, None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert len(called_requests) == 1
    assert article['stageIndex'] == 1 and article['status'] == 'checking'
    assert any(e.get('node') == 'supervisor' and 'bổ sung 1 nguồn' in e.get('message', '') for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 7: No supplemental source found -> narrow claim to supported scope
# ---------------------------------------------------------------------------
def test_07_no_source_found_routes_writer_to_narrow_content(monkeypatch):
    article = _demo_article_ready_for_stage(stage_index=1)
    article['claims'] = [{
        'id': 'c-soil-1',
        'text': 'Khi lớp đất bề mặt khô, bạn nên kiểm tra độ ẩm ở độ sâu 3 đến 5 cm.',
        'verdict': 'unverifiable',
        'abstainReason': 'tier_insufficient',
        'importance': 'important',
        'checked': True,
        'explanation': 'Nguồn hỗ trợ kiểm tra độ ẩm bên dưới nhưng không xác nhận con số 3 đến 5 cm.',
        'location': {'heading': 'Cách tưới', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    article['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': []}
    article['editorRevisionCount'] = 1

    def stub_call(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        assert node == 'supervisor' and name == 'geo_supervisor_decision'
        out = {
            'action': 'revise_content',
            'target_agent': 'writer',
            'reason': 'Không tìm được nguồn xác nhận độ sâu 3 đến 5 cm nhưng nguồn hỗ trợ kiểm tra độ ẩm bên dưới.',
            'affected_claim_ids': ['c-soil-1'],
            'affected_sections': [article['outline']['sections'][0]['id']],
            'instructions': 'Bỏ con số 3 đến 5 cm và viết định tính theo nguồn: kiểm tra thêm độ ẩm bên dưới trước khi tưới.',
            'expected_improvement': 'Khẳng định mới khớp đúng phạm vi nguồn hỗ trợ.',
        }
        if validate_output:
            validate_output(out)
        return out

    handled = decide_after_verification(
        article, {'sources': []}, stub_call, None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert article['stageIndex'] == 0 and article['status'] == 'writing'
    assert 'saveAfterRevision' not in article
    assert article['supervisor']['llmCalls'] == 1
    assert '3 đến 5 cm' in article['supervisorGuidance']['summary']


# ---------------------------------------------------------------------------
# Scenario 8: Important claim cannot be verified -> escalates to human
# ---------------------------------------------------------------------------
def test_08_unverifiable_important_claim_escalates_to_human():
    article = _demo_article_ready_for_stage(stage_index=1)
    article['claims'] = [{
        'id': 'c-core-1',
        'text': 'Sản phẩm đạt chứng nhận lâm sàng ISO-99999 giảm 85% triệu chứng.',
        'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources',
        'importance': 'important',
        'checked': True,
        'explanation': 'Không có nguồn kiểm chứng chứng nhận lâm sàng này.',
        'location': {'heading': 'Hiệu quả', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    article['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': []}

    def stub_call(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        out = {
            'action': 'request_human_decision',
            'target_agent': 'human',
            'reason': 'Khẳng định cốt lõi về chứng nhận lâm sàng chưa có nguồn hợp lệ.',
            'affected_claim_ids': ['c-core-1'],
            'affected_sections': [],
            'instructions': 'Nhờ biên tập viên cung cấp tài liệu chính thức hoặc quyết định loại bỏ.',
            'expected_improvement': 'Bảo đảm không xuất bản thông tin chưa được kiểm chứng.',
        }
        if validate_output:
            validate_output(out)
        return out

    handled = decide_after_verification(
        article, {'sources': []}, stub_call, None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert article['status'] == 'review'
    assert article['stageIndex'] == 3
    assert article.get('approval') is None
    assert article['supervisor']['state'] == 'escalated'


# ---------------------------------------------------------------------------
# Scenario 9: Contradicted claim after max rounds -> requires human decision
# ---------------------------------------------------------------------------
def test_09_contradicted_claim_after_round_2_requires_human_decision():
    article = _demo_article_ready_for_stage(stage_index=1)
    article['claims'] = [{
        'id': 'c-contra-1',
        'text': 'Pin tai nghe hoạt động liên tục 40 giờ.',
        'verdict': 'contradicted',
        'checked': True,
        'explanation': 'Nguồn chính thức ghi thời lượng pin là 20 giờ.',
        'location': {'heading': 'Pin', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 2}

    handled = decide_after_verification(
        article, {'sources': []}, lambda *a, **kw: pytest.fail('Must not call LLM'), None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert article['status'] == 'review'
    assert article['stageIndex'] == 3
    assert article.get('approval') is None
    assert article['supervisor']['state'] == 'escalated'
    assert article['supervisor']['llmCalls'] == 0


# ---------------------------------------------------------------------------
# Scenario 10: High editor score (94.72/100) yet mandatory failure vs warnings only
# ---------------------------------------------------------------------------
def test_10_editor_high_score_with_mandatory_failure_and_warning_distinction():
    article = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article)
    # Put an empty cell in a table and add a real related article in the newsroom
    for section in article['content']:
        if section.get('table'):
            section['table'][1][1] = ''
            break
    related = [{'id': 'art-related-1', 'title': 'Cách bảo quản trà xanh thơm lâu'}]

    report = {
        'score': 94.72,
        'verdict': 'revise',
        'items': [
            {'rule_id': 'seo-internal-link', 'group': 'seo', 'passed': False, 'method': 'rule',
             'location': 'article', 'message': 'Chưa có liên kết nội bộ.', 'suggestion': 'Thêm liên kết tới bài liên quan.'},
            {'rule_id': 'geo-prompt-quality', 'group': 'geo', 'passed': False, 'method': 'llm',
             'location': 'content.0.paragraphs.0', 'message': 'Chưa trả lời đầy đủ câu hỏi người dùng.', 'suggestion': 'Bổ sung mô tả ngắn từ nguồn hiện có.'},
        ],
    }
    validation = {
        'passed': True,
        'issues': [
            {'rule_id': 'seo-internal-link', 'severity': 'warning', 'group': 'seo', 'location': 'article', 'message': 'Chưa có liên kết nội bộ.', 'suggestion': ''},
        ],
    }

    findings = classify_editor_findings(article, report, validation)
    assert len(findings['mandatory']) == 1
    assert len(findings['warnings']) == 1
    assert len(findings['emptyTableLocations']) >= 1
    links = find_real_internal_links(article, related)
    assert links and links[0]['path'] == '/articles/art-related-1'

    decide_after_editor(
        article, {'sources': article['evidenceSources'], 'articles': related},
        lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
        report=report, validation=validation,
    )
    assert article['stageIndex'] == 0 and article['status'] == 'writing'
    assert article['supervisorGuidance']['real_internal_links'][0]['id'] == 'art-related-1'

    # Now test: when verdict == 'pass' with ONLY non-blocking warning (seo-internal-link), do NOT loop!
    article2 = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article2)
    pass_report = {**report, 'verdict': 'pass', 'items': [report['items'][0]]}
    decide_after_editor(
        article2, {'sources': article2['evidenceSources'], 'articles': []},
        lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
        report=pass_report, validation=validation,
    )
    assert article2['status'] == 'review' and article2['stageIndex'] == 3


# ---------------------------------------------------------------------------
# Scenario 11: Writer revision invalidates old reports & auto-continues to Đậu + Cám
# ---------------------------------------------------------------------------
def test_11_supervisor_revision_clears_saveAfterRevision_and_rechecks():
    article = _demo_article_ready_for_stage(stage_index=2, saveAfterRevision=True)
    _make_supported_verification(article)
    report = {
        'score': 78,
        'verdict': 'revise',
        'items': [
            {'rule_id': 'geo-duplicate-passages', 'group': 'geo', 'passed': False, 'method': 'rule',
             'location': 'content.0.paragraphs.1', 'message': 'Câu lặp với content.0.paragraphs.0.', 'suggestion': 'Bỏ câu lặp.'},
        ],
    }
    validation = {
        'passed': False,
        'issues': [{'rule_id': 'geo-duplicate-passages', 'severity': 'error', 'group': 'geo',
                    'location': 'content.0.paragraphs.1', 'message': 'Câu lặp với content.0.paragraphs.0.', 'suggestion': 'Bỏ câu lặp.'}],
    }
    decide_after_editor(
        article, {'sources': article['evidenceSources'], 'articles': []},
        lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
        report=report, validation=validation,
    )
    assert 'saveAfterRevision' not in article
    assert article['stageIndex'] == 0 and article['status'] == 'writing'

    # Now advance stage 0 (writer runs), verify old verification/editorReview invalidated & stage advances to 1 (checking)
    advance(article, {'sources': article['evidenceSources'], 'articles': []}, StubClient())
    assert article['stageIndex'] == 1
    assert article['status'] == 'checking'
    # Verify manual saveAfterRevision=True still stops at review without auto-recheck
    manual = _demo_article_ready_for_stage(stage_index=0, status='writing', saveAfterRevision=True)
    advance(manual, {'sources': manual['evidenceSources'], 'articles': []}, StubClient())
    assert manual['stageIndex'] == 3 and manual['status'] == 'review' and 'saveAfterRevision' not in manual


# ---------------------------------------------------------------------------
# Scenario 12: Missing, stale, or malformed EditorReview (never fabricated!)
# ---------------------------------------------------------------------------
def test_12_editor_review_missing_stale_and_invalid_schema_distinguished():
    article = _demo_article_ready_for_stage(stage_index=3, status='review')
    _make_supported_verification(article)

    article.pop('editorReview', None)
    status, msg = editor_report_status(article)
    assert status == 'missing' and 'Chưa có' in msg
    assert any('Chưa có' in err for err in can_approve(article))

    # Stale hash
    article['editorReview'] = {'contentHash': 'old-stale-hash', 'verdict': 'pass'}
    status, msg = editor_report_status(article)
    assert status == 'stale' and 'hết hiệu lực' in msg

    # Malformed schema (missing items / < 15 items)
    article['editorReview'] = {
        'contractVersion': 2,
        'id': 'ed-bad',
        'revisionId': 'rev-1',
        'contentHash': content_hash(article),
        'score': 95,
        'verdict': 'pass',
        'rubricVersion': 'v6',
        'items': [],
    }
    status, msg = editor_report_status(article)
    assert status == 'invalid_schema' and 'sai cấu trúc' in msg
    assert len(can_approve(article)) >= 1
    # Never padded/fabricated!
    assert article['editorReview']['items'] == []


# ---------------------------------------------------------------------------
# Scenario 13: No-progress loop detected -> stops instead of looping blindly
# ---------------------------------------------------------------------------
def test_13_stagnation_loop_detected_and_stopped():
    article = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article)
    report = {
        'score': 75,
        'verdict': 'revise',
        'items': [
            {'rule_id': 'geo-direct-answer', 'group': 'geo', 'passed': False, 'method': 'llm',
             'location': 'content.0.paragraphs.0', 'message': 'Chưa trả lời trực tiếp.', 'suggestion': 'Đưa câu trả lời lên đầu.'},
        ],
    }
    validation = {'passed': True, 'issues': []}

    # Round 1: allowed
    decide_after_editor(
        article, {'sources': article['evidenceSources'], 'articles': []},
        lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
        report=report, validation=validation,
    )
    assert article['stageIndex'] == 0 and article['supervisor']['autoRevisions'] == 1

    # Round 2 with ZERO change in content or errors -> stagnation detected -> stops!
    article['stageIndex'] = 2
    decide_after_editor(
        article, {'sources': article['evidenceSources'], 'articles': []},
        lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
        report=report, validation=validation,
    )
    assert article['stageIndex'] == 3 and article['status'] == 'review'
    assert article['supervisor']['autoRevisions'] == 1
    assert any('tránh lặp vô ích' in e.get('message', '') for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 14: Exceeding budget -> stops cleanly without resetting counters
# ---------------------------------------------------------------------------
def test_14_budget_exhaustion_stops_cleanly_without_resetting_counters():
    article = _demo_article_ready_for_stage(stage_index=2, runCallCount=23, maxRunCalls=24)
    _make_supported_verification(article)
    report = {
        'score': 75,
        'verdict': 'revise',
        'items': [{'rule_id': 'geo-direct-answer', 'group': 'geo', 'passed': False, 'method': 'llm',
                   'location': 'content.0.paragraphs.0', 'message': 'Thiếu ý.', 'suggestion': 'Sửa lại.'}],
    }
    decide_after_editor(
        article, {'sources': article['evidenceSources'], 'articles': []},
        lambda *a, **kw: {}, None, limit=24, non_stage_calls_fn=lambda a: a.get('runCallCount', 0),
        report=report, validation={'passed': True, 'issues': []},
    )
    assert article['status'] == 'review'
    assert article['runCallCount'] == 23  # Never reset!
    assert any('Ngân sách' in e.get('message', '') for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 15: User stops run -> immediate non-retryable halt
# ---------------------------------------------------------------------------
def test_15_user_stop_immediately_halts_without_retries():
    article = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article)
    call_count = 0

    def stop_observe(event):
        raise ProviderError('user_stopped', 'Đã dừng theo yêu cầu.')

    class CountingClient(FixtureClient):
        def for_model(self, model):
            return self

        def json(self, **request):
            nonlocal call_count
            call_count += 1
            return super().json(**request)

    with pytest.raises(ProviderError) as exc:
        advance(article, {'sources': article['evidenceSources'], 'articles': []}, CountingClient(), observe=stop_observe)
    assert exc.value.code == 'user_stopped'
    assert call_count == 0
    assert article['supervisor']['technicalRetries'] == 0


# ---------------------------------------------------------------------------
# Scenario 16: Bé Lứt LLM returns invalid JSON or forbidden action -> safe fallback
# ---------------------------------------------------------------------------
def test_16_supervisor_invalid_json_or_disallowed_action_falls_back_safely():
    article = _demo_article_ready_for_stage(stage_index=1)
    _make_supported_verification(article)

    def bad_action_call(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        bad = {
            'action': 'approve_and_publish',  # Invalid enum!
            'target_agent': 'none',
            'reason': 'Tự duyệt',
            'affected_claim_ids': [],
            'affected_sections': [],
            'instructions': '',
            'expected_improvement': '',
        }
        if validate_output:
            validate_output(bad)
        return bad

    res = consult_supervisor_llm(
        article, bad_action_call,
        trigger='test_invalid', summary_payload={}, allowed_actions={'revise_content', 'request_human_decision'},
    )
    assert res is None
    assert article['supervisor']['llmCalls'] == 1
    assert article['supervisor']['state'] == 'watching'
    assert article.get('approval') is None
    assert any(e.get('node') == 'supervisor' and e.get('kind') == 'warning' for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 17: Bé Lứt's LLM provider fails/unresponsive -> safe rule fallback
# ---------------------------------------------------------------------------
def test_17_supervisor_provider_failure_falls_back_safely():
    article = _demo_article_ready_for_stage(stage_index=1)
    article['claims'] = [{
        'id': 'c-1', 'text': 'Khẳng định chưa có nguồn.', 'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources', 'importance': 'important', 'checked': True,
        'location': {'heading': 'Mục 1', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    article['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': []}

    def failing_call(*args, **kwargs):
        raise ProviderError('provider_http', 'Dịch vụ AI tạm thời không phản hồi.', http_status=503)

    handled = decide_after_verification(
        article, {'sources': []}, failing_call, None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    # Must not raise, must not leave article stuck!
    assert handled is False
    assert article['supervisor']['llmCalls'] == 1
    assert any(e.get('node') == 'supervisor' and e.get('code') == 'provider_http' for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 18: Multiple articles running concurrently -> isolated state, no lock held
# ---------------------------------------------------------------------------
def test_18_concurrent_articles_isolated_supervisor_state():
    a1 = _demo_article_ready_for_stage(stage_index=2, id='art-conc-1')
    a2 = _demo_article_ready_for_stage(stage_index=2, id='art-conc-2', title='Cách pha trà tại nhà chuẩn hương vị tự nhiên')
    _make_supported_verification(a1)
    _make_supported_verification(a2)
    # Give a2 an unresolved claim so a1 (clean) and a2 (coordinating) diverge concurrently.
    a2['claims'][0]['verdict'] = 'unverifiable'
    a2['verification']['claims'][0]['verdict'] = 'unverifiable'

    class DummyStore:
        def __init__(self, articles):
            self.lock = threading.RLock()
            self.live_activity = {}
            self.state = {'articles': articles, 'sources': copy.deepcopy(a1['evidenceSources']), 'brand': copy.deepcopy(a1['brandSnapshot'])}
            self.saved = 0

        def save(self):
            self.saved += 1

    # Use two isolated newsroom stores (or empty sibling similarity) so a1 is strictly clean while a2 coordinates.
    store1 = DummyStore([a1])
    store2 = DummyStore([a2])
    client = StubClient()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_tick_article, store1, client, 'art-conc-1', on_failure=None, newsroom_id=None, membership=None)
        f2 = pool.submit(_tick_article, store2, client, 'art-conc-2', on_failure=None, newsroom_id=None, membership=None)
        f1.result()
        f2.result()

    assert a1['status'] == 'review' and a1['supervisor']['state'] == 'ready' and a1['supervisor']['interventions'] == 0
    assert a2['status'] == 'writing' and a2['supervisor']['state'] == 'coordinating' and a2['supervisor']['interventions'] == 1
    assert a1['supervisor'] is not a2['supervisor']
    assert store1.live_activity == {} and store2.live_activity == {}


# ---------------------------------------------------------------------------
# Scenario 19: User edits content while Bé Lứt is processing -> stale decision discarded
# ---------------------------------------------------------------------------
def test_19_content_changed_during_supervisor_analysis_discards_stale_decision():
    article = _demo_article_ready_for_stage(stage_index=1)
    _make_supported_verification(article)

    def mutating_call(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        # Simulate user editing the article while Bé Lứt's LLM is in flight
        article['title'] = 'Tiêu đề mới do người dùng vừa chỉnh sửa thủ công'
        touch(article)
        out = {
            'action': 'revise_content',
            'target_agent': 'writer',
            'reason': 'Sửa bản cũ',
            'affected_claim_ids': [],
            'affected_sections': [],
            'instructions': 'Viết lại',
            'expected_improvement': 'Tốt hơn',
        }
        if validate_output:
            validate_output(out)
        return out

    decision = consult_supervisor_llm(
        article, mutating_call,
        trigger='stale_check', summary_payload={}, allowed_actions={'revise_content'},
    )
    assert decision is None
    assert any(e.get('node') == 'supervisor' and e.get('code') == 'stale_decision' for e in article['trace'])


# ---------------------------------------------------------------------------
# Scenario 20: Completed article is NEVER auto-approved or auto-published
# ---------------------------------------------------------------------------
def test_20_completed_article_never_auto_approved_or_published():
    article = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article)
    advance(article, {'sources': article['evidenceSources'], 'articles': []}, StubClient())
    assert can_approve(article) == []
    assert article['status'] == 'review'
    assert article.get('approval') is None
    assert article.get('approvedAt') is None
    assert article.get('wordpress') is None
    pub = supervisor_public_view(article)
    assert pub['state'] == 'ready' and pub['llmCalls'] == 0


# ---------------------------------------------------------------------------
# Scenario 21: User declines web search expansion -> respected strictly
# ---------------------------------------------------------------------------
def test_21_user_declined_web_research_consent_is_strictly_respected(monkeypatch):
    article = _demo_article_ready_for_stage(stage_index=1)
    article['claims'] = [{
        'id': 'c-dec-1', 'text': 'Khẳng định cần tìm thêm nguồn.', 'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources', 'importance': 'minor', 'checked': True,
        'location': {'heading': 'Mục 1', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    article['researchConsent'] = {
        'id': 'consent-1',
        'status': 'declined',
        'contentHash': content_hash(article),
        'evidenceHash': evidence_hash(article),
        'requests': [],
    }

    def forbidden_search(*args, **kwargs):
        raise AssertionError('Must NOT run web search after user declined consent!')

    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', forbidden_search)
    handled = decide_after_verification(
        article, {'sources': []}, lambda *a, **kw: {}, object(),
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is False
    assert article['researchConsent']['status'] == 'declined'
    assert article.get('supervisorGuidance') is not None


# ---------------------------------------------------------------------------
# Scenario 22: Reload / checkpoint recovery does not duplicate execution
# ---------------------------------------------------------------------------
def test_22_reload_or_resume_does_not_duplicate_citation_repair_or_live_tick():
    article = _demo_article_ready_for_stage(stage_index=1)
    src = article['evidenceSources'][0]
    src['origin'] = 'web'
    chunk = src['chunks'][0]
    report = begin(article)
    target_unit = next(u for u in report['units'] if u['path'].startswith('content.0.paragraphs.'))
    report['claims'] = [{
        'id': 'clm-dup-1',
        'unitId': target_unit['id'],
        'text': target_unit['text'],
        'verdict': 'unverifiable',
        'abstainReason': 'citation_mismatch',
        'checked': True,
        'evidenceAssessment': {
            'method': 'claim-evidence-rubric-v1',
            'metrics': {'citationBinding': 'fail'},
            'items': [{'evidenceId': chunk['id'], 'sourceId': src['id'], 'quote': chunk['quote'],
                       'relation': 'entails', 'tier': 'A',
                       'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                       'reason': 'Hỗ trợ.', 'currency': 'unknown'}],
        },
        'location': {'heading': 'Mục 1', 'paragraphIndex': 0, 'sentenceIndex': 0, 'path': target_unit['path']},
    }]
    report['complete'] = True
    report['phase'] = 'complete'
    report['round'] = 1
    article['claims'] = copy.deepcopy(report['claims'])
    article['lastCitationRepairKey'] = f"{content_hash(article)}:{evidence_hash(article)}"

    # Because this exact (contentHash, evidenceHash) was already repaired, must not loop-repair again!
    handled = decide_after_verification(
        article, {'sources': article['evidenceSources']}, lambda *a, **kw: {}, None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is False


# ---------------------------------------------------------------------------
# Scenario 23: Claim count decreases after narrowing while core prompts remain intact
# ---------------------------------------------------------------------------
def test_23_claim_count_decreases_while_core_prompts_and_summary_preserved():
    article = _demo_article_ready_for_stage(stage_index=2)
    article['verificationHistory'] = [
        {'id': 'v1', 'contentHash': 'prev-hash', 'claims': [{'id': f'old-{i}', 'verdict': 'unverifiable'} for i in range(10)]},
    ]
    report = _make_supported_verification(article)
    report['claims'][0]['statusChange'] = 'resolved'
    article['claims'] = copy.deepcopy(report['claims'])
    article['verificationHistory'].append(copy.deepcopy(report))

    summary = summarize_evidence_progress(article)
    assert summary['total'] == 1
    assert summary['supported'] == 1
    assert summary['resolvedFromPrevious'] == 1
    assert summary['removedDelta'] == 9

    # Core target prompts are still fully mapped and approval passes!
    advance(article, {'sources': article['evidenceSources'], 'articles': []}, StubClient())
    assert can_approve(article) == []
    assert article['writerValidation']['passed'] is True
    assert all(
        item['passed'] for item in article['editorReview']['items']
        if item['rule_id'] == 'geo-coverage'
    )


# ---------------------------------------------------------------------------
# Bonus: Controlled multi-round revision (up to 3) when making real progress
# ---------------------------------------------------------------------------
def test_controlled_auto_revision_grants_up_to_three_rounds_on_real_progress():
    article = _demo_article_ready_for_stage(stage_index=2)
    _make_supported_verification(article)

    def make_report(fail_count):
        return {
            'score': 75 + (3 - fail_count) * 5,
            'verdict': 'revise',
            'items': [
                {'rule_id': f'rule-{i}', 'group': 'geo', 'passed': False, 'method': 'llm',
                 'location': 'content.0.paragraphs.0', 'message': f'Lỗi {i}.', 'suggestion': f'Sửa {i}.'}
                for i in range(fail_count)
            ],
        }

    # Allow 0 LLM calls so rule-based controlled extension is tested deterministically
    article['supervisorConfig'] = {'maxLlmCalls': 0, 'maxAutoRevisions': MAX_AUTO_REVISIONS}
    for round_idx, fails in enumerate([3, 2, 1], start=1):
        article['stageIndex'] = 2
        article['title'] = f'Tiêu đề tiến triển vòng {round_idx} đủ độ dài hợp lệ'
        touch(article)
        _make_supported_verification(article)
        decide_after_editor(
            article, {'sources': article['evidenceSources'], 'articles': []},
            lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
            report=make_report(fails), validation={'passed': True, 'issues': []},
        )
        assert article['stageIndex'] == 0
        assert article['supervisor']['autoRevisions'] == round_idx

    # 4th round must stop because MAX_AUTO_REVISIONS (3) is reached!
    article['stageIndex'] = 2
    article['title'] = 'Tiêu đề vòng 4 đã chạm trần sửa tự động hợp lệ'
    touch(article)
    _make_supported_verification(article)
    decide_after_editor(
        article, {'sources': article['evidenceSources'], 'articles': []},
        lambda *a, **kw: {}, None, limit=100, non_stage_calls_fn=lambda a: 0,
        report=make_report(1), validation={'passed': True, 'issues': []},
    )
    assert article['stageIndex'] == 3 and article['status'] == 'review'
    assert article['supervisor']['autoRevisions'] == MAX_AUTO_REVISIONS
