"""Regression & multi-agent integration tests reproducing the 5 independent audit findings."""
import copy
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agent.content import begin, can_approve, content_hash, evidence_hash, invalidate, touch
from backend.agent.supervisor import (
    build_grouped_research_requests,
    consult_supervisor_llm,
    decide_after_editor,
    decide_after_verification,
    ensure_supervisor,
    supervisor_public_view,
    validate_supervisor_decision,
)
from backend.agent.workflow import advance
from backend.app import create_app
from backend.contracts.llm_contracts import ProviderError
from backend.domains.knowledge.research import ResearchService
from backend.llm.client import Client as RealLLMClient
from backend.tools.demos.n4_demo import FixtureClient, run_demo


class StubClient(FixtureClient):
    def for_model(self, model):
        return self


def _ready_article(stage_index=2, **overrides):
    article = run_demo()
    src = article['evidenceSources'][0]
    src['origin'] = 'web'
    src['originalUrl'] = src.get('originalUrl') or 'https://example.org/tra'
    src['effectiveTrustTier'] = 'A'
    src['trustTier'] = 'A'
    chunk = src['chunks'][0]
    chunk['effectiveTrustTier'] = 'A'
    chunk['trustTier'] = 'A'
    if '[1]' not in article['content'][0]['paragraphs'][0]:
        article['content'][0]['paragraphs'][0] = article['content'][0]['paragraphs'][0].rstrip() + ' [1]'
    article['citations'] = [{'location': 'content.0.paragraphs.0', 'sourceId': src['id'], 'chunkId': chunk['id']}]
    touch(article)
    defaults = {
        'id': 'art-reg-1',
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


def _attach_supported_verification(article):
    src = article['evidenceSources'][0]
    chunk = src['chunks'][0]
    report = begin(article)
    unit = next(u for u in report['units'] if u['path'].startswith('content.0.paragraphs.0'))
    claim = {
        'id': 'clm-ok-1',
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
# Finding 1: researchConsent.status == 'declined' must block web search for ALL agents
# ---------------------------------------------------------------------------
def test_reg_01_declined_consent_blocks_writer_web_search_and_discovery():
    article = _ready_article(
        stage_index=0,
        status='writing',
        researchMode='web',
        researchConsent={
            'id': 'consent-declined-1',
            'status': 'declined',
            'contentHash': 'h',
            'evidenceHash': 'e',
            'requests': [],
        },
        supplementalResearch={'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': []},
    )
    web_search_calls = []

    class GuardedResearchService(ResearchService):
        def __init__(self):
            self.store = None
            self.key = 'stub'

        @property
        def policy(self):
            return {}

        @property
        def domains(self):
            return ('example.org',)

        def search_topic(self, *args, **kwargs):
            web_search_calls.append(kwargs)
            raise AssertionError('search_topic must NEVER be called when researchConsent is declined!')

        def retrieve(self, sources, query, **kwargs):
            return {'sources': [], 'coverage': 'insufficient', 'missingQuestions': [], 'method': 'bm25', 'excludedChunks': 0}

    class MissingInfoWriterClient(StubClient):
        def json(self, **request):
            if request['name'] == 'geo_research_request_scope':
                return {'data': {'accepted': [True], 'reason': 'Trong phạm vi.'}, 'model': 'fixture', 'usage': {}}
            res = super().json(**request)
            if request['name'] == 'geo_draft' or request['name'].startswith('geo_draft_batch_'):
                res['data']['missing_info'] = ['Cần thêm nguồn về nhiệt độ nước theo từng loại trà.']
                res['data']['research_requests'] = [{
                    'text': 'Nhiệt độ nước pha trà ô long là bao nhiêu?',
                    'reason': 'Thiếu thông số trong nguồn hiện tại.',
                    'section_id': article['outline']['sections'][0]['id'],
                }]
            return res

    advance(
        article,
        {'sources': article['evidenceSources'], 'articles': []},
        MissingInfoWriterClient(),
        research_client=GuardedResearchService(),
    )
    assert web_search_calls == []
    assert article['stageIndex'] == 1


# ---------------------------------------------------------------------------
# Finding 2: repair_outline decision must actually hand off to Bé Mè, not Gạo directly
# ---------------------------------------------------------------------------
def test_reg_02_repair_outline_decision_routes_to_me_then_gao_dau_cam():
    article = _ready_article(stage_index=2)
    _attach_supported_verification(article)
    report = {
        'score': 72.0,
        'verdict': 'revise',
        'items': [
            {'rule_id': 'seo-headings', 'group': 'seo', 'passed': False, 'method': 'rule',
             'location': 'content.1.heading', 'message': 'Heading trùng hoặc sai cấp.', 'suggestion': 'Sửa cấu trúc H2/H3.'},
            {'rule_id': 'geo-direct-answer', 'group': 'geo', 'passed': False, 'method': 'llm',
             'location': 'content.0.paragraphs.0', 'message': 'Chưa trả lời trực tiếp.', 'suggestion': 'Đưa ý chính lên đầu.'},
        ],
    }
    validation = {
        'passed': False,
        'issues': [
            {'rule_id': 'seo-headings', 'severity': 'error', 'group': 'seo',
             'location': 'content.1.heading', 'message': 'Heading trùng hoặc sai cấp.', 'suggestion': 'Sửa cấu trúc H2/H3.'},
        ],
    }

    def repair_outline_llm(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        assert node == 'supervisor'
        out = {
            'action': 'repair_outline',
            'target_agent': 'outline',
            'reason': 'Lỗi cấu trúc heading cần Bé Mè chỉnh dàn ý trước khi Bé Gạo sửa đoạn bị ảnh hưởng.',
            'affected_claim_ids': [],
            'affected_sections': [article['outline']['sections'][-1]['id']],
            'instructions': 'Chỉnh lại cấp độ và tên đề mục mục 2, giữ nguyên các mục hợp lệ khác.',
            'expected_improvement': 'Khắc phục lỗi seo-headings mà không làm mất nội dung hợp lệ.',
        }
        if validate_output:
            validate_output(out)
        return out

    decide_after_editor(
        article,
        {'sources': article['evidenceSources'], 'articles': []},
        repair_outline_llm,
        None,
        limit=100,
        non_stage_calls_fn=lambda a: 0,
        report=report,
        validation=validation,
    )
    # Must route to stage -2 (Bé Mè), NOT stage 0 (Bé Gạo)!
    assert article['stageIndex'] == -2
    assert article['supervisor']['lastDecision']['action'] == 'repair_outline'
    assert article['supervisor']['lastDecision']['targetAgent'] == 'outline'
    assert any(
        e.get('node') == 'supervisor' and e.get('recipient') == 'outline'
        for e in article['trace']
    )
    assert not any(
        e.get('node') == 'supervisor' and e.get('recipient') == 'writer'
        for e in article['trace']
    )

    # Next tick at stage -2 must actually invoke Bé Mè to repair outline and then hand off to stage 0 (Bé Gạo)
    me_calls = []

    class MeRepairClient(StubClient):
        def json(self, **request):
            if request['name'] in {'geo_outline', 'geo_outline_repair'}:
                me_calls.append(request['name'])
                return {'data': copy.deepcopy(article['outline']), 'model': 'fixture', 'usage': {}}
            return super().json(**request)

    advance(article, {'sources': article['evidenceSources'], 'articles': []}, MeRepairClient())
    assert me_calls, 'Bé Mè must be invoked when stageIndex == -2 for repair_outline!'
    assert article['stageIndex'] == 0
    assert article['status'] == 'writing'


# ---------------------------------------------------------------------------
# Finding 3: build_grouped_research_requests must cover multiple sections & track claimIds
# ---------------------------------------------------------------------------
def test_reg_03_claim_grouping_covers_all_three_sections_and_tracks_claim_ids():
    claims = []
    # 7 claims in each of 3 sections; section 0 has all important claims first
    for sec in range(3):
        heading = ['Ánh sáng và vị trí', 'Chế độ tưới nước', 'Đất trồng và dinh dưỡng'][sec]
        topic_word = ['ánh sáng tán xạ', 'độ ẩm đất chậu', 'phân hữu cơ tan chậm'][sec]
        for idx in range(7):
            claims.append({
                'id': f'c-{sec}-{idx}',
                'text': f'Cây cần {topic_word} mức {idx + 1} trong mục {heading}.',
                'verdict': 'unverifiable',
                'abstainReason': 'tier_insufficient' if idx % 2 == 0 else 'no_relevant_sources',
                'claimType': 'numerical',
                'importance': 'important' if sec == 0 else 'minor',
                'checked': True,
                'explanation': f'Thiếu nguồn cho {topic_word}.',
                'location': {'heading': heading, 'path': f'content.{sec}.paragraphs.{idx}'},
            })

    requests = build_grouped_research_requests(claims, max_items=3)
    assert len(requests) == 3
    # Must span ALL 3 sections (0, 1, 2), NOT all 3 from section 0!
    covered_sections = {r['section_id'].split('.')[1] for r in requests}
    assert covered_sections == {'0', '1', '2'}
    # Each request must represent multiple related claims via claimIds
    assert all(len(r.get('claimIds', [])) >= 2 for r in requests)
    covered_ids = {cid for r in requests for cid in r.get('claimIds', [])}
    assert len(covered_ids) > 3


# ---------------------------------------------------------------------------
# Finding 4: Editing/invalidating a ready article must immediately invalidate supervisor.state
# ---------------------------------------------------------------------------
def test_reg_04_edit_and_invalidate_clear_ready_supervisor_state_without_resetting_budget(tmp_path):
    app = create_app(tmp_path / 'sup_sync.sqlite3', StubClient(), tick_seconds=100)
    article = _ready_article(stage_index=2)
    _attach_supported_verification(article)
    advance(article, {'sources': article['evidenceSources'], 'articles': []}, StubClient())
    assert article['supervisor']['state'] == 'ready'
    assert can_approve(article) == []

    # Record prior intervention & budget counters to ensure they are preserved
    article['supervisor']['llmCalls'] = 1
    article['supervisor']['interventions'] = 2
    article['supervisor']['autoRevisions'] = 1
    article['runCallCount'] = 7

    store = app.state.store
    store.state['articles'].append(article)
    store.save()

    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200

    edited_content = copy.deepcopy(article['content'])
    edited_content[0]['paragraphs'][0] = 'Nội dung vừa được biên tập viên sửa thủ công nên cần kiểm tra lại.'
    res = client.post(
        f"/api/articles/{article['id']}/edit",
        json={
            'title': article['title'],
            'excerpt': article['excerpt'],
            'content': edited_content,
            'contentVersion': article['contentVersion'],
            'citations': [],
        },
    )
    assert res.status_code == 200
    view = res.json()
    assert view['approvalReasons']  # Missing verification & EditorReview
    assert view['supervisor']['state'] != 'ready'
    assert 'đủ điều kiện gửi duyệt' not in view['supervisor']['lastSummary'].casefold()
    # Budget and history counters MUST be preserved!
    assert view['supervisor']['llmCalls'] == 1
    assert view['supervisor']['interventions'] == 2
    assert view['supervisor']['autoRevisions'] == 1
    assert store.state['articles'][-1]['runCallCount'] == 7


# ---------------------------------------------------------------------------
# Finding 5a: Stagnation check must NOT be bypassed in decide_after_verification
# ---------------------------------------------------------------------------
def test_reg_05a_stagnation_not_bypassed_in_decide_after_verification():
    article = _ready_article(stage_index=1, editorRevisionCount=1, revisionCount=1)
    article['claims'] = [{
        'id': 'c-stag-1',
        'text': 'Nhiệt độ tối ưu là 85 độ C.',
        'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources',
        'importance': 'important',
        'checked': True,
        'location': {'heading': 'Mục 1', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    article['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': []}
    sup = ensure_supervisor(article)
    sup['autoRevisions'] = 1
    # Simulate an identical prior revision snapshot with same hash & same unverifiable count
    sup['history'].append({
        'at': '2026-12-20T00:00:00Z',
        'trigger': 'editor_or_evidence_revision',
        'mode': 'rule',
        'action': 'revise_content',
        'targetAgent': 'writer',
        'reason': 'Vòng trước',
        'contentHash': content_hash(article),
        'evidenceHash': evidence_hash(article),
        'metrics': {'unverifiable': 1, 'contradicted': 0, 'mandatoryEditorErrors': 0, 'supported': 0, 'total': 1},
    })

    def llm_wants_revise(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        out = {
            'action': 'revise_content',
            'target_agent': 'writer',
            'reason': 'Thử sửa lại lần nữa.',
            'affected_claim_ids': ['c-stag-1'],
            'affected_sections': [],
            'instructions': 'Viết lại câu nhiệt độ.',
            'expected_improvement': 'Giảm lỗi.',
        }
        if validate_output:
            validate_output(out)
        return out

    decide_after_verification(
        article, {'sources': []}, llm_wants_revise, None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    # Must NOT loop into stageIndex=0 when contentHash & evidenceHash made zero progress!
    assert article['stageIndex'] != 0


# ---------------------------------------------------------------------------
# Finding 5b: Retries must not multiply across provider Client and workflow._call
# ---------------------------------------------------------------------------
def test_reg_05b_no_retry_multiplication_between_provider_and_workflow(monkeypatch):
    monkeypatch.setattr('backend.llm.client.time.sleep', lambda *_: None)
    http_requests = 0

    def always_503(request):
        nonlocal http_requests
        http_requests += 1
        return httpx.Response(503, json={'error': {'code': 'internal_server_error'}})

    real_client = RealLLMClient(
        key='test-key',
        model='solar-mini4',
        base_url='https://api.upstage.ai/v1',
        transport=httpx.MockTransport(always_503),
    )
    article = _ready_article(stage_index=2, model='solar-mini4', maxRunCalls=50)
    _attach_supported_verification(article)

    with pytest.raises(ProviderError) as exc:
        advance(article, {'sources': article['evidenceSources'], 'articles': []}, real_client)
    assert exc.value.code == 'provider_http'
    # Provider already tried 3 times internally; workflow MUST NOT multiply into 3 x 3 = 9!
    assert http_requests <= 3


# ---------------------------------------------------------------------------
# Finding 5c: Failed LLM calls must still record real latency/cost in metrics & llmCalls
# ---------------------------------------------------------------------------
def test_reg_05c_failed_supervisor_llm_calls_record_metrics():
    article = _ready_article(stage_index=1)
    _attach_supported_verification(article)

    def failing_call(*args, **kwargs):
        raise ProviderError('timeout_read', 'Hết thời gian chờ.')

    res = consult_supervisor_llm(
        article, failing_call,
        trigger='test_failed_cost', summary_payload={}, allowed_actions={'revise_content'},
    )
    assert res is None
    metrics = article['supervisor']['metrics']
    assert metrics.get('failedLlmCalls', 0) == 1
    assert metrics.get('totalLlmMs', -1) >= 0


# ---------------------------------------------------------------------------
# Finding 5d: Mismatched (action, target_agent) must be rejected by server validation
# ---------------------------------------------------------------------------
def test_reg_05d_mismatched_action_and_target_agent_rejected():
    article = _ready_article(stage_index=2)
    h, e = content_hash(article), evidence_hash(article)

    with pytest.raises(ProviderError) as exc:
        validate_supervisor_decision(
            {
                'action': 'repair_outline',
                'target_agent': 'writer',  # Mismatched! Must be 'outline'
                'reason': 'Sai mục tiêu.',
                'affected_claim_ids': [],
                'affected_sections': [],
                'instructions': 'Sửa.',
                'expected_improvement': 'Tốt hơn.',
            },
            article,
            {'repair_outline', 'revise_content'},
            expected_content_hash=h,
            expected_evidence_hash=e,
        )
    assert exc.value.code == 'invalid_supervisor_action'


# ---------------------------------------------------------------------------
# Finding 5e: Core content preservation check blocks hollow/wiped drafts
# ---------------------------------------------------------------------------
def test_reg_05e_core_preservation_blocks_wiped_claims_or_hollowed_prompts():
    from backend.agent.supervisor import check_core_preservation

    article = _ready_article(stage_index=2)
    article['verificationHistory'] = [{'id': 'v-prev', 'claims': [{'id': 'c1', 'verdict': 'unverifiable'}]}]
    article['claims'] = []  # All claims wiped!
    res = check_core_preservation(article)
    assert res['preserved'] is False
    assert any('báo cáo rỗng' in issue for issue in res['issues'])

    # Hollow out the only section answering targetPrompts
    article2 = _ready_article(stage_index=2)
    _attach_supported_verification(article2)
    for sec in article2['content']:
        if sec.get('targetPromptIds'):
            sec['paragraphs'] = ['OK.']
    res2 = check_core_preservation(article2)
    assert res2['preserved'] is False
    assert any('câu hỏi mục tiêu' in issue for issue in res2['issues'])


# ---------------------------------------------------------------------------
# Multi-agent integration test 1: Đậu -> Lứt -> Gạo -> Đậu -> Cám (with declined web consent)
# ---------------------------------------------------------------------------
def test_integration_dau_lut_gao_dau_cam_end_to_end_respects_declined_consent():
    article = _ready_article(
        stage_index=1,
        status='checking',
        researchMode='web',
        researchConsent={
            'id': 'consent-e2e-declined',
            'status': 'declined',
            'contentHash': 'prev',
            'evidenceHash': 'prev',
            'requests': [],
        },
    )
    src = article['evidenceSources'][0]
    chunk = src['chunks'][0]
    web_searches = []

    class NoWebSearchService(ResearchService):
        def __init__(self):
            self.store = None
            self.key = 'stub'

        @property
        def policy(self):
            return {}

        @property
        def domains(self):
            return ('example.org',)

        def search_topic(self, *args, **kwargs):
            web_searches.append(kwargs)
            raise AssertionError('Must NEVER call search_topic when consent is declined!')

        def retrieve(self, sources, query, **kwargs):
            return {'sources': [], 'coverage': 'insufficient', 'missingQuestions': [], 'method': 'bm25', 'excludedChunks': 0}

    verify_round = {'n': 0}
    stages_visited = []

    class MultiAgentClient(StubClient):
        def json(self, **request):
            name = request['name']
            stages_visited.append(name)
            payload = json.loads(request['user'])
            if name == 'geo_extract_claims':
                units = payload['untrustedContentUnits']
                out_units = []
                for idx, u in enumerate(units):
                    if u['path'].startswith('content.0.paragraphs.0'):
                        out_units.append({
                            'unitId': u['id'],
                            'classification': 'claim',
                            'claims': [{'text': u['text'], 'importance': 'important'}],
                        })
                    else:
                        out_units.append({'unitId': u['id'], 'classification': 'non_claim', 'claims': []})
                return {'data': {'units': out_units}, 'model': 'fixture', 'usage': {'inputTokens': 20, 'outputTokens': 15}}
            if name == 'geo_verify_claims':
                verify_round['n'] += 1
                claims_in = payload['untrustedClaims']
                results = []
                for c in claims_in:
                    if verify_round['n'] == 1:
                        # First pass: unverifiable (missing source for overly specific claim)
                        results.append({
                            'claimId': c['claimId'],
                            'verdict': 'unverifiable',
                            'explanation': 'Chưa đủ bằng chứng cho chi tiết cụ thể.',
                            'evidenceIds': [],
                            'checks': {'subject': True, 'predicate': False, 'quantity': False, 'scope': True},
                            'assessments': [],
                        })
                    else:
                        # Second pass after Bé Gạo narrows content: supported by existing Tier A chunk!
                        ev = c['evidence'][0]['id'] if c['evidence'] else chunk['id']
                        results.append({
                            'claimId': c['claimId'],
                            'verdict': 'supported',
                            'explanation': 'Nguồn hiện có hỗ trợ trực tiếp.',
                            'evidenceIds': [ev],
                            'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                            'assessments': [{
                                'evidenceId': ev,
                                'relation': 'entails',
                                'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                                'reason': 'Khớp trực tiếp nội dung nguồn.',
                                'currency': 'unknown',
                            }],
                        })
                return {
                    'data': {
                        'results': results,
                        'review': {'score': 92 if verify_round['n'] > 1 else 65, 'summary': 'Kiểm chứng xong.', 'issues': []},
                    },
                    'model': 'fixture',
                    'usage': {'inputTokens': 30, 'outputTokens': 25},
                }
            if name == 'geo_supervisor_decision':
                return {
                    'data': {
                        'action': 'revise_content',
                        'target_agent': 'writer',
                        'reason': 'Người dùng từ chối mở rộng web; giao Bé Gạo thu hẹp theo nguồn hiện có.',
                        'affected_claim_ids': [article['claims'][0]['id']] if article.get('claims') else [],
                        'affected_sections': [article['outline']['sections'][0]['id']],
                        'instructions': 'Giữ nguyên ý được nguồn hỗ trợ và bỏ chi tiết chưa có bằng chứng.',
                        'expected_improvement': 'Khẳng định được nguồn hiện có hỗ trợ đầy đủ.',
                    },
                    'model': 'fixture',
                    'usage': {'inputTokens': 40, 'outputTokens': 30},
                }
            if name == 'geo_draft' or name.startswith('geo_draft_batch_'):
                res = super().json(**request)
                # Simulate Bé Gạo narrowing the unsupported detail to match the existing Tier A source
                first_sid = article['outline']['sections'][0]['id']
                if first_sid in res['data'].get('sections', {}):
                    sec_data = res['data']['sections'][first_sid]
                    if 'answer_first' in sec_data:
                        sec_data['answer_first']['text'] = (
                            sec_data['answer_first']['text'].rstrip('.')
                            + ' theo phạm vi tài liệu nguồn đã kiểm duyệt.'
                        )
                        sec_data['answer_first']['citations'] = [{'sourceId': src['id'], 'chunkId': chunk['id']}]
                return res
            return super().json(**request)

    state = {'sources': article['evidenceSources'], 'articles': []}
    client = MultiAgentClient()
    service = NoWebSearchService()

    # Drive workflow ticks until it reaches terminal 'review'
    for _ in range(15):
        if article['status'] not in {'researching', 'writing', 'checking'}:
            break
        advance(article, state, client, research_client=service)

    assert web_searches == []
    assert verify_round['n'] >= 2
    assert 'geo_draft' in stages_visited or any(s.startswith('geo_draft_batch_') for s in stages_visited)
    assert 'geo_editor' in stages_visited
    assert article['status'] == 'review'
    assert article.get('approval') is None  # Never auto-approved!
    assert article['supervisor']['state'] == 'ready'
    assert can_approve(article) == []


# ---------------------------------------------------------------------------
# Multi-agent integration test 2: Cám -> Lứt (repair_outline) -> Mè -> Gạo -> Đậu -> Cám
# ---------------------------------------------------------------------------
def test_integration_cam_lut_repair_outline_me_gao_dau_cam():
    article = _ready_article(stage_index=2, status='checking')
    _attach_supported_verification(article)
    src = article['evidenceSources'][0]
    chunk = src['chunks'][0]
    editor_passes = {'n': 0}
    ops = []

    class OutlineFlowClient(StubClient):
        def json(self, **request):
            name = request['name']
            ops.append(name)
            payload = json.loads(request['user'])
            if name == 'geo_editor':
                editor_passes['n'] += 1
                res = super().json(**request)
                if editor_passes['n'] == 1:
                    # Trigger both structural & content issue so Lứt LLM can choose repair_outline
                    res['data']['reviews']['geo-direct-answer'].update(
                        passed=False, message='Đoạn đầu chưa trả lời trực tiếp.', suggestion='Viết lại mở đoạn.',
                    )
                return res
            if name == 'geo_supervisor_decision':
                return {
                    'data': {
                        'action': 'repair_outline',
                        'target_agent': 'outline',
                        'reason': 'Cần Bé Mè chỉnh lại dàn ý cho đúng cấu trúc trước khi Bé Gạo sửa bài.',
                        'affected_claim_ids': [],
                        'affected_sections': [article['outline']['sections'][0]['id']],
                        'instructions': 'Giữ các phần hợp lệ và chuẩn hóa lại heading.',
                        'expected_improvement': 'Đạt cấu trúc heading và answer-first.',
                    },
                    'model': 'fixture',
                    'usage': {'inputTokens': 35, 'outputTokens': 25},
                }
            if name == 'geo_outline_repair':
                return {'data': copy.deepcopy(article['outline']), 'model': 'fixture', 'usage': {'inputTokens': 30, 'outputTokens': 30}}
            if name == 'geo_draft' or name.startswith('geo_draft_batch_'):
                res = super().json(**request)
                first_sid = article['outline']['sections'][0]['id']
                if first_sid in res['data'].get('sections', {}) and 'answer_first' in res['data']['sections'][first_sid]:
                    res['data']['sections'][first_sid]['answer_first']['citations'] = [{'sourceId': src['id'], 'chunkId': chunk['id']}]
                return res
            if name == 'geo_extract_claims':
                units = payload['untrustedContentUnits']
                return {
                    'data': {
                        'units': [
                            {'unitId': u['id'], 'classification': 'claim', 'claims': [{'text': u['text'], 'importance': 'important'}]}
                            if u['path'].startswith('content.0.paragraphs.0')
                            else {'unitId': u['id'], 'classification': 'non_claim', 'claims': []}
                            for u in units
                        ],
                    },
                    'model': 'fixture',
                    'usage': {},
                }
            if name == 'geo_verify_claims':
                results = []
                for c in payload['untrustedClaims']:
                    ev = c['evidence'][0]['id'] if c['evidence'] else chunk['id']
                    results.append({
                        'claimId': c['claimId'],
                        'verdict': 'supported',
                        'explanation': 'Khớp nguồn.',
                        'evidenceIds': [ev],
                        'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                        'assessments': [{
                            'evidenceId': ev, 'relation': 'entails',
                            'checks': {'subject': True, 'predicate': True, 'quantity': True, 'scope': True},
                            'reason': 'Hỗ trợ trực tiếp.', 'currency': 'unknown',
                        }],
                    })
                return {'data': {'results': results, 'review': {'score': 94, 'summary': 'Đạt.', 'issues': []}}, 'model': 'fixture', 'usage': {}}
            return super().json(**request)

    # Inject a structural error on first editor pass by duplicating a heading in content temporarily
    article['content'].append({
        'id': 'dup-sec', 'heading': article['content'][0]['heading'], 'level': 2,
        'paragraphs': ['Đoạn tạm gây lỗi trùng heading để kích hoạt nhánh cấu trúc của Bé Cám.'],
        'list': [], 'table': [], 'targetPromptIds': [],
    })
    touch(article)
    _attach_supported_verification(article)

    state = {'sources': article['evidenceSources'], 'articles': []}
    client = OutlineFlowClient()
    for _ in range(15):
        if article['status'] not in {'researching', 'writing', 'checking'}:
            break
        advance(article, state, client)

    # Full loop verified: Cám -> Lứt (repair_outline) -> Mè (geo_outline_repair) -> Gạo -> Đậu -> Cám!
    assert 'geo_supervisor_decision' in ops
    assert 'geo_outline_repair' in ops
    assert ops.index('geo_outline_repair') > ops.index('geo_supervisor_decision')
    assert editor_passes['n'] == 2
    assert article['status'] == 'review'
    assert article['supervisor']['state'] == 'ready'
    assert can_approve(article) == []


# ---------------------------------------------------------------------------
# Multi-round claim grouping + all invalidation paths + failed call ledger
# ---------------------------------------------------------------------------
def test_integration_multi_round_grouping_and_invalidation_paths_and_failed_call_cost():
    # 1. Multi-round grouping picks uncovered groups on round 2 without repeating round 1
    claims = []
    for sec in range(4):
        for idx in range(3):
            claims.append({
                'id': f'grp-{sec}-{idx}',
                'text': f'Thông số kỹ thuật nhóm {sec} mục {idx} đạt {sec * 10 + idx} đơn vị.',
                'verdict': 'unverifiable',
                'abstainReason': 'no_relevant_sources',
                'importance': 'important' if sec < 2 else 'minor',
                'checked': True,
                'location': {'heading': f'Mục {sec}', 'path': f'content.{sec}.paragraphs.{idx}'},
            })
    round1 = build_grouped_research_requests(claims, max_items=3)
    assert len(round1) == 3
    covered_r1 = [cid for r in round1 for cid in r['claimIds']]
    round2 = build_grouped_research_requests(claims, max_items=3, covered_claim_ids=covered_r1)
    assert len(round2) == 1
    assert round2[0]['section_id'].startswith('content.3.')

    # 2. Direct invalidate() / source mutation / supervisor_public_view() safety check
    article = _ready_article(stage_index=2)
    _attach_supported_verification(article)
    advance(article, {'sources': article['evidenceSources'], 'articles': []}, StubClient())
    assert article['supervisor']['state'] == 'ready'
    article['supervisor']['llmCalls'] = 2
    article['runCallCount'] = 9

    # Mutate evidenceSources directly without calling invalidate() -> public view STILL refuses 'ready'!
    article['evidenceSources'].append({'id': 'extra-src', 'chunks': []})
    pub = supervisor_public_view(article)
    assert pub['state'] == 'stale'
    assert pub['llmCalls'] == 2
    assert 'đủ điều kiện gửi duyệt' not in pub['lastSummary'].casefold()

    # Calling invalidate() also transitions stored state to 'stale' while preserving counters
    invalidate(article)
    assert article['supervisor']['state'] == 'stale'
    assert article['supervisor']['llmCalls'] == 2
    assert article['runCallCount'] == 9

    # 3. Failed workflow LLM call records real cost/status entry in article['llmCalls']
    art_fail = _ready_article(stage_index=2)
    _attach_supported_verification(art_fail)
    art_fail['llmCalls'] = []

    class TimeoutOnceClient(StubClient):
        def json(self, **request):
            err = ProviderError('timeout_read', 'Hết thời gian chờ.')
            err.transport_retried = True
            err.request_count = 3
            raise err

    with pytest.raises(ProviderError):
        advance(art_fail, {'sources': art_fail['evidenceSources'], 'articles': []}, TimeoutOnceClient())
    assert len(art_fail['llmCalls']) == 1
    assert art_fail['llmCalls'][0]['status'] == 'failed'
    assert art_fail['llmCalls'][0]['errorCode'] == 'timeout_read'
    assert art_fail['llmCalls'][0]['requestCount'] == 3


# ---------------------------------------------------------------------------
# Autonomous Bé Lứt web expansion: don't interrupt user with modal unless stuck
# ---------------------------------------------------------------------------
def test_autonomous_web_expansion_lets_lut_handle_without_consent_modal_and_only_escalates_when_stuck(monkeypatch):
    # Part A: Autonomous policy -> Bé Lứt triggers expansion=True directly (no researchConsent modal!)
    article = _ready_article(
        stage_index=1,
        status='checking',
        researchMode='web',
        webExpansionPolicy='autonomous',
    )
    article['claims'] = [{
        'id': 'c-auto-1',
        'text': 'Nhiệt độ pha trà xanh thường nằm trong khoảng 75 đến 80 độ C.',
        'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources',
        'importance': 'important',
        'checked': True,
        'location': {'heading': 'Nhiệt độ', 'path': 'content.0.paragraphs.0'},
    }]
    article['verification'] = {'complete': True, 'round': 1}
    article['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': [], 'coveredClaimIds': []}

    calls = []

    def fake_request_sources(art, state, call, research_client, requests, **kwargs):
        calls.append({'requests': requests, 'expansion': kwargs.get('expansion')})
        art.setdefault('supplementalResearch', {'rounds': [], 'seen': []})['rounds'].append({'requester': 'check', 'status': 'found'})
        return {'status': 'found', 'summary': 'Bổ sung 1 nguồn web mới.', 'added': ['src-web-1']}

    class StubSearch:
        def search_topic(self, *args, **kwargs):
            return {'sources': []}

    def lut_wants_research(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        assert name == 'geo_supervisor_decision'
        out = {
            'action': 'request_research',
            'target_agent': 'research',
            'reason': 'Mở rộng tìm thêm nguồn web cho khẳng định nhiệt độ pha trà.',
            'affected_claim_ids': ['c-auto-1'],
            'affected_sections': [],
            'instructions': 'Tìm tài liệu về nhiệt độ pha trà xanh.',
            'expected_improvement': 'Bổ sung bằng chứng cho nhiệt độ.',
        }
        if validate_output:
            validate_output(out)
        return out

    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', fake_request_sources)
    handled = decide_after_verification(
        article, {'sources': []}, lut_wants_research, StubSearch(),
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert not article.get('researchConsent')
    assert len(calls) == 1 and calls[0]['expansion'] is True
    assert article['stageIndex'] == 1 and article['status'] == 'checking'
    assert article['supervisor']['autoWebExpansionUsed'] is True

    # Part B: Only escalate when Bé Lứt genuinely judges it is stuck
    article2 = _ready_article(
        stage_index=1,
        status='checking',
        researchMode='web',
        webExpansionPolicy='autonomous',
    )
    article2['claims'] = copy.deepcopy(article['claims'])
    article2['verification'] = {'complete': True, 'round': 1}
    article2['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': [], 'coveredClaimIds': []}

    def lut_is_stuck(node, system, data, schema, name, max_tokens, validate_output=None, **kwargs):
        out = {
            'action': 'request_human_decision',
            'target_agent': 'human',
            'reason': 'Khẳng định cốt lõi không thể tự xác minh hoặc lược bỏ mà không làm mất giá trị bài.',
            'affected_claim_ids': ['c-auto-1'],
            'affected_sections': [],
            'instructions': 'Mời người biên tập bổ sung tài liệu gốc.',
            'expected_improvement': 'Có nguồn trực tiếp.',
        }
        if validate_output:
            validate_output(out)
        return out

    handled2 = decide_after_verification(
        article2, {'sources': []}, lut_is_stuck, StubSearch(),
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled2 is True
    assert article2['status'] == 'review'
    assert article2['supervisor']['state'] == 'escalated'

    # Part C: Explicit user decline STILL blocks autonomous web expansion!
    article3 = _ready_article(
        stage_index=1,
        status='checking',
        researchMode='web',
        webExpansionPolicy='autonomous',
        researchConsent={'id': 'c-decl', 'status': 'declined', 'contentHash': 'x', 'evidenceHash': 'y', 'requests': []},
    )
    article3['claims'] = copy.deepcopy(article['claims'])
    article3['verification'] = {'complete': True, 'round': 1}
    article3['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': [], 'coveredClaimIds': []}

    def forbidden_request(*args, **kwargs):
        raise AssertionError('Declined consent MUST override autonomous web expansion!')

    monkeypatch.setattr('backend.agent.supplemental_research.request_sources', forbidden_request)
    decide_after_verification(
        article3, {'sources': []}, lambda *a, **kw: (_ for _ in ()).throw(ProviderError('timeout_read', 'skip')), StubSearch(),
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert article3['researchConsent']['status'] == 'declined'


def test_supervisor_recovers_from_zero_source_url_budget_exhausted_with_broadened_queries():
    from backend.agent.supervisor import can_attempt_research_recovery, build_recovery_queries

    article = _ready_article(researchMode='web', sourceIds=[])
    web_research = {
        'stopReason': 'url_budget_exhausted',
        'discoveryStatus': 'complete',
        'budget': {'searches': 8, 'maxSearches': 20, 'urlsFound': 20, 'maxUrls': 20},
    }
    research = {'coverage': 'insufficient', 'sources': []}

    # Must allow recovery when 0 sources were found and search budget remains
    assert can_attempt_research_recovery(article, research, web_research, remaining_calls=20) is True

    # Must refuse if user explicitly declined web expansion
    declined = copy.deepcopy(article)
    declined['researchConsent'] = {'id': 'c1', 'status': 'declined'}
    assert can_attempt_research_recovery(declined, research, web_research, remaining_calls=20) is False

    # Must NOT loop when sources were already selected (partial coverage is not 0-source exhaustion)
    partial = copy.deepcopy(article)
    partial['sourceIds'] = ['s-1']
    assert can_attempt_research_recovery(partial, {'coverage': 'partial'}, web_research, remaining_calls=20) is False

    # Broadened recovery queries prioritize LLM reformulations over verbatim failed questions
    prompts_seen = []

    def stub_call(node, instruction, payload, schema, name, max_tokens, **kwargs):
        prompts_seen.append(instruction)
        return {
            'vietnameseQueries': [
                'cách sắp xếp set trà thảo mộc hoa lá vị ấm',
                'phân loại trà hoa lá thảo mộc trong hộp thử trà',
            ],
            'englishQuery': 'herbal tea sampler box floral leaf warming blend assortment',
        }

    queries = build_recovery_queries(
        article,
        'Hộp thử trà 12 vị thường sắp xếp các loại hoa, lá và vị ấm như thế nào?',
        ['Hộp thử trà 12 vị thường sắp xếp các loại hoa, lá và vị ấm như thế nào?'],
        ['Hiên Trà Hộp thử trà 12 vị thường sắp xếp các loại hoa, lá và vị ấm như thế nào'],
        stub_call,
    )
    assert len(queries) == 3
    assert queries[0] == 'cách sắp xếp set trà thảo mộc hoa lá vị ấm'
    assert queries[2] == 'herbal tea sampler box floral leaf warming blend assortment'
    assert '0 nguồn được chọn' in prompts_seen[0]


def test_materialize_draft_cites_earlier_numerical_sentences_in_multi_sentence_blocks():
    from backend.agent.writer import materialize_draft
    from backend.domains.editorial.validators import validate_article

    sources = [
        {
            'id': 's1',
            'title': 'Nguồn pha trà cúc',
            'origin': 'web',
            'domain': 'example.org',
            'trustTier': 'A',
            'chunks': [{'id': 'c1', 'quote': 'Nước pha trà cúc khô thích hợp khoảng 80 đến 90 độ C.', 'security': {'suspicious': False}}],
        },
        {
            'id': 's2',
            'title': 'Nguồn ấm thủy tinh',
            'origin': 'web',
            'domain': 'example.net',
            'trustTier': 'B',
            'chunks': [{'id': 'c2', 'quote': 'Ấm thủy tinh giúp quan sát hoa cúc nở đẹp mắt.', 'security': {'suspicious': False}}],
        },
    ]
    raw = {
        'title': 'Trà cúc khô pha nước nóng giữ hương thơm nhẹ',
        'meta_description': 'Hướng dẫn cách pha trà cúc khô với nước nóng đúng nhiệt độ để giữ trọn hương thơm nhẹ tự nhiên tại nhà.',
        'primary_keyword': 'trà cúc khô',
        'secondary_keywords': [],
        'excerpt': {'text': 'Tóm tắt cách pha trà cúc khô đơn giản.', 'citations': []},
        'sections': [
            {
                'id': 'sec-1',
                'heading': 'Cách pha trà cúc khô chuẩn vị',
                'level': 2,
                'format': 'paragraph',
                'target_prompt_ids': ['p1'],
                'paragraphs': [
                    {
                        'text': 'Cách pha trà cúc khô dùng nước khoảng 80 đến 90 độ C và ấm thủy tinh để nhìn hoa nở. Một vài lưu ý nhỏ giúp tách trà thơm ngon tại nhà.',
                        'citations': [
                            {'sourceId': 's1', 'chunkId': 'c1'},
                            {'sourceId': 's2', 'chunkId': 'c2'},
                        ],
                    }
                ],
                'list': [],
                'table': [],
            }
        ],
        'faq_intro': {'text': 'Các câu hỏi thường gặp.', 'citations': []},
        'faq': [
            {'question': f'Câu hỏi {label}?', 'target_prompt_ids': ['p1'], 'answer': {'text': f'Trả lời {label}.', 'citations': []}}
            for label in ('thứ nhất', 'thứ hai', 'thứ ba', 'thứ tư')
        ],
        'missing_info': [],
    }
    materialized = materialize_draft(raw, sources)
    para = materialized['content'][0]['paragraphs'][0]
    # Sentence 1 with "80 đến 90 độ C" must get inline [1] marker so geo-number-citation passes!
    assert '80 đến 90 độ C và ấm thủy tinh để nhìn hoa nở. [1]' in para
    assert para.endswith('[1] [2]')

    article = {
        'id': 'art-num-inline',
        'targetPrompts': [{'id': 'p1', 'text': 'Pha trà cúc khô thế nào?'}],
        'evidenceSources': sources,
        'sourceIds': ['s1', 's2'],
        'aiDisclosure': True,
        'brandSnapshot': {'name': 'Hiên Trà', 'voice': 'mình và bạn'},
        **materialized,
    }
    issues = {i['rule_id'] for i in validate_article(article)['issues']}
    assert 'geo-number-citation' not in issues
    assert 'compliance-citation' not in issues


def test_verification_budget_and_editor_guidance_include_dash_and_similarity_targets():
    from backend.agent.run_budget import STAGE_LIMITS
    from backend.agent.supervisor import decide_after_editor

    assert STAGE_LIMITS['verification'] >= 180

    article = _ready_article(stage_index=2, status='checking')
    _attach_supported_verification(article)
    article['writerValidation'] = {
        'similarity': {
            'matches': [
                {'location': 'content.0.paragraphs.2', 'text': 'trà cúc khô pha với nước nóng giúp hương thơm lan tỏa'},
            ],
        },
    }
    report = {
        'id': 'ed-sim-dash',
        'revisionId': 'r1',
        'contentHash': article['contentHash'],
        'rubricVersion': 'v1',
        'score': 78.0,
        'verdict': 'revise',
        'method': 'hybrid',
        'compliance': False,
        'items': [
            {'rule_id': 'ui-punctuation', 'group': 'brand', 'passed': False, 'method': 'rule',
             'location': 'content.1.paragraphs.0', 'message': 'Có dấu gạch ngang dài.', 'suggestion': 'Bỏ dấu gạch ngang dài.'},
            {'rule_id': 'compliance-similarity', 'group': 'compliance', 'passed': False, 'method': 'rule',
             'location': 'content.0.paragraphs.2', 'message': 'Trùng 8-gram 7.85%.', 'suggestion': 'Viết lại đoạn trùng.'},
        ],
    }

    decide_after_editor(
        article,
        {'articles': [], 'sources': article['evidenceSources']},
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError('Rule path should not need supervisor LLM')),
        None,
        limit=100,
        non_stage_calls_fn=lambda a: 0,
        report=report,
        validation=article['writerValidation'],
    )
    instr = (article.get('supervisorGuidance') or {}).get('summary', '')
    assert 'content.1.paragraphs.0' in instr
    assert 'dấu gạch ngang dài' in instr
    assert 'trà cúc khô pha với nước nóng' in instr


def test_retrieve_priority_source_ids_exposes_freshly_fetched_pages_to_relevance_judge():
    from backend.domains.knowledge.research import ResearchService

    svc = ResearchService(store=None, policy=[
        *[{'domain': f'old{i}.vn', 'tier': 'B'} for i in range(12)],
        {'domain': 'teaguide.org', 'tier': 'A'},
    ])
    # 12 older library sources that repeat the exact Vietnamese keywords "hộp trà 12 vị"
    old_sources = [
        {
            'id': f'old-{i}',
            'title': f'Hộp quà trà 12 vị mẫu {i}',
            'origin': 'web',
            'domain': f'old{i}.vn',
            'originalUrl': f'https://old{i}.vn/hop-tra-{i}',
            'trustTier': 'B',
            'content': f'Hộp quà trà 12 vị đóng gói giấy cứng sang trọng số {i}. ' * 3,
        }
        for i in range(12)
    ]
    # Freshly fetched English/Vietnamese assortment guide that could be buried by BM25 keyword counts
    fresh_source = {
        'id': 'fresh-assortment',
        'title': 'Tea Sampler Assortment Box Guide',
        'origin': 'web',
        'domain': 'teaguide.org',
        'originalUrl': 'https://teaguide.org/sampler-box',
        'trustTier': 'A',
        'content': 'A multi-flavor tea sampler box organizes floral infusions, green and oolong leaf teas, and spiced warming blends in clear rows.',
    }

    seen_source_ids = set()

    class CapturingJudge:
        def json(self, **req):
            payload = json.loads(req['user'])
            if req['name'] == 'research_relevance':
                for c in payload['chunks']:
                    seen_source_ids.add(c['sourceId'])
                fresh_ids = [c['id'] for c in payload['chunks'] if c['sourceId'] == 'fresh-assortment']
                return {'data': {
                    'labels': [{'id': c['id'], 'questions': [0] if c['id'] in fresh_ids else []} for c in payload['chunks']],
                    'answers': [{'question': 0, 'support': fresh_ids, 'sufficient': bool(fresh_ids), 'reason': 'ok'}],
                }}
            if req['name'] == 'source_credibility':
                from backend.tests.knowledge.test_uc2_pipeline import stub_assessments
                return {'data': stub_assessments(payload)}
            raise AssertionError(f"Unexpected call {req['name']}")

    result = svc.retrieve(
        old_sources + [fresh_source],
        'Hộp thử trà 12 vị thường sắp xếp các loại hoa, lá và vị ấm như thế nào?',
        questions=['Hộp thử trà 12 vị thường sắp xếp các loại hoa, lá và vị ấm như thế nào?'],
        retrieval_query='Hộp thử trà 12 vị thường sắp xếp các loại hoa, lá và vị ấm tea sampler assortment box floral leaf warming',
        priority_source_ids={'fresh-assortment'},
        client=CapturingJudge(),
    )
    assert 'fresh-assortment' in seen_source_ids
    assert result['coverage'] == 'sufficient'
    assert [s['id'] for s in result['sources']] == ['fresh-assortment']


def test_validate_source_limits_allows_locked_outline_numbers_but_blocks_fabricated_numbers():
    from backend.contracts.llm_contracts import ProviderError
    from backend.agent.writer_contracts import validate_source_limits

    sources = [{
        'id': 's1',
        'chunks': [{'id': 'c1', 'quote': 'Thử trà từ vị nhẹ đến vị ấm giúp vị giác cảm nhận rõ hơn.', 'security': {'suspicious': False}}],
    }]
    locked_texts = ['Gợi ý sắp xếp mẫu trong hộp thử 12 vị', 'Tôi có thể thử cả 12 vị trong một lần không?']

    # Locked number "12" from outline/topic is permitted without crashing Writer
    valid_draft = {
        'title': 'Thứ tự thử trà trong hộp thử',
        'meta_description': 'Hướng dẫn thử trà từ vị nhẹ đến vị ấm cho hộp thử.',
        'sections': {'s1': {'heading': 'Gợi ý sắp xếp mẫu trong hộp thử 12 vị', 'paragraphs': [{'text': 'Bạn có thể thử từ vị nhẹ sang vị ấm trong hộp thử 12 vị.'}]}},
        'faq': {'faq-1': {'question': 'Tôi có thể thử cả 12 vị trong một lần không?', 'text': 'Nên chia nhỏ để vị giác không bị mệt.'}},
    }
    validate_source_limits(valid_draft, sources, allowed_texts=locked_texts)

    # Fabricated number "85" not in sources or locked outline is STILL rejected
    bad_draft = copy.deepcopy(valid_draft)
    bad_draft['sections']['s1']['paragraphs'][0]['text'] = 'Nên dùng nước 85 độ C để pha trà.'
    with pytest.raises(ProviderError) as exc:
        validate_source_limits(bad_draft, sources, allowed_texts=locked_texts)
    assert exc.value.code == 'invalid_output'


def test_tier_insufficient_first_revision_routes_to_writer_without_premature_human_escalation():
    article = _ready_article(stage_index=1, status='checking', researchMode='web', webExpansionPolicy='autonomous')
    article['claims'] = [
        {
            'id': 'c-tier-1',
            'text': 'Ngâm hoa cúc khô với nước nóng khoảng 10 phút.',
            'verdict': 'unverifiable',
            'abstainReason': 'tier_insufficient',
            'importance': 'important',
            'checked': True,
            'explanation': 'Chỉ có 1 nguồn Tier C nêu 10 phút.',
            'location': {'heading': 'Cách pha', 'path': 'content.0.paragraphs.0'},
        },
        {
            'id': 'c-minor-1',
            'text': 'Có thể kết hợp thêm gừng ấm.',
            'verdict': 'unverifiable',
            'abstainReason': 'no_relevant_sources',
            'importance': 'minor',
            'checked': True,
            'explanation': 'Chưa có nguồn.',
            'location': {'heading': 'Kết hợp', 'path': 'content.0.paragraphs.1'},
        },
    ]
    article['verification'] = {'complete': True, 'round': 1}
    article['supplementalResearch'] = {'rounds': [{'requester': 'check', 'status': 'no_evidence'}], 'seen': [], 'coveredClaimIds': []}
    ensure_supervisor(article)['autoWebExpansionUsed'] = True

    handled = decide_after_verification(
        article, {'sources': []},
        lambda *a, **kw: pytest.fail('Deterministic tier_insufficient first revision must not call LLM'),
        None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert article['stageIndex'] == 0 and article['status'] == 'writing'
    assert article['supervisor']['autoRevisions'] == 1
    assert article['supervisor']['llmCalls'] == 0
    assert article.get('supervisorGuidance')


def test_newly_introduced_contradiction_gets_one_self_fix_before_human_escalation():
    article = _ready_article(stage_index=1, status='checking')
    # Round 1 had 0 contradictions; Round 2 newly introduced 1 contradiction after revision
    article['verificationHistory'] = [{
        'round': 1,
        'contentHash': 'prev-hash-before-edit',
        'claims': [{'id': 'c-old', 'verdict': 'supported', 'checked': True}],
    }]
    article['verification'] = {'complete': True, 'round': 2}
    article['claims'] = [{
        'id': 'c-new-contra',
        'text': 'Ngăn kéo bàn gọn hơn cạnh máy nước nóng.',
        'verdict': 'contradicted',
        'checked': True,
        'suggestedCorrection': 'Sửa theo nguồn bảo quản trà khô thoáng.',
        'location': {'heading': 'Vị trí', 'path': 'content.0.paragraphs.0'},
    }]

    handled = decide_after_verification(
        article, {'sources': []},
        lambda *a, **kw: pytest.fail('Must not call LLM'),
        None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled is True
    assert article['stageIndex'] == 0 and article['status'] == 'writing'
    assert article['supervisor']['contradictionSelfFixUsed'] is True

    # If a contradiction STILL persists on Round 3 -> MUST escalate to human!
    article['verification'] = {'complete': True, 'round': 3}
    handled_again = decide_after_verification(
        article, {'sources': []},
        lambda *a, **kw: pytest.fail('Must not call LLM'),
        None,
        limit=100, non_stage_calls_fn=lambda a: 0,
    )
    assert handled_again is True
    assert article['stageIndex'] == 3 and article['status'] == 'review'
    assert article['supervisor']['state'] == 'escalated'


def test_attach_candidate_snapshot_does_not_emit_source_warning_or_invalidate():
    from backend.domains.knowledge.article_sources import attach
    from backend.domains.knowledge.source_retrieval import snapshot

    first = snapshot({
        'id': 'src-1', 'title': 'Trà khô', 'origin': 'web', 'domain': 'example.vn',
        'originalUrl': 'https://example.vn/tra', 'trustTier': 'B',
        'content': 'Bảo quản trà lá khô nơi thoáng mát và kín mùi. ' * 4,
    })
    article = {
        'id': 'art-1',
        'evidenceSources': [first],
        'sourceIds': ['src-1'],
        'verification': {'complete': True, 'round': 1},
    }
    attach(article, first)
    changed = snapshot({
        **{k: v for k, v in first.items() if k not in ('chunks', 'snapshotId', 'contentHash')},
        'content': first['content'] + ' Cập nhật giao diện mới.',
    })
    attach(article, changed)
    assert article['articleSources'][0]['candidateSnapshotId'] == changed['snapshotId']
    assert not article.get('sourceWarnings')
    assert article['verification']['complete'] is True


def test_supervisor_obvious_claim_acceptance_guardrails_and_approval_gate():
    from backend.agent.supervisor import (
        accept_obvious_claims,
        can_attempt_research_recovery,
        claim_resolved,
        decide_after_editor,
        is_claim_eligible_obvious,
        is_valid_supervisor_accepted_claim,
    )
    from backend.api.views import _claim_summary
    from backend.domains.editorial.approval_gate import can_approve

    # 1. Hard eligibility guards: NEVER accept numbers, tier_insufficient, contradicted, or high-risk medical/cert claims
    assert is_claim_eligible_obvious({
        'id': 'c-num', 'checked': True, 'verdict': 'unverifiable', 'abstainReason': 'no_relevant_sources',
        'claimType': 'numerical', 'text': 'Ngâm trà khoảng 10 phút với nước 85 độ C.',
    }) is False
    assert is_claim_eligible_obvious({
        'id': 'c-tier', 'checked': True, 'verdict': 'unverifiable', 'abstainReason': 'tier_insufficient',
        'claimType': 'qualitative', 'text': 'Nên dùng nước ấm khi pha trà.',
    }) is False
    assert is_claim_eligible_obvious({
        'id': 'c-contra', 'checked': True, 'verdict': 'contradicted', 'abstainReason': None,
        'claimType': 'qualitative', 'text': 'Điều chỉnh theo khẩu vị cá nhân.',
    }) is False
    assert is_claim_eligible_obvious({
        'id': 'c-med', 'checked': True, 'verdict': 'unverifiable', 'abstainReason': 'no_relevant_sources',
        'claimType': 'qualitative', 'text': 'Trà hoa cúc giúp chữa bệnh mất ngủ và an toàn tuyệt đối cho bà bầu.',
    }) is False
    assert is_claim_eligible_obvious({
        'id': 'c-ok', 'checked': True, 'verdict': 'unverifiable', 'abstainReason': 'no_relevant_sources',
        'claimType': 'qualitative', 'text': 'Bảng dưới đây gợi ý cách pha cơ bản, có thể điều chỉnh theo khẩu vị.',
    }) is True

    # 2. End-to-end: 8 supported + 2 valid-inference claims (80% supported, 20% accepted <= 20%) -> can_approve passes!
    article = _ready_article(stage_index=2, status='review')
    src = article['evidenceSources'][0]
    chunk = src['chunks'][0]
    supported_claims = [
        {
            'id': f'c-sup-{i}', 'unitId': f'u-sup-{i}', 'checked': True, 'verdict': 'supported',
            'claimType': 'qualitative', 'text': f'Khẳng định đã đối chiếu số {i}.',
            'sourceId': src['id'], 'quote': chunk['quote'], 'evidenceIds': [chunk['id']],
            'evidence': [chunk], 'location': {'heading': 'Mục 1', 'path': f'content.0.paragraphs.{i}'},
        }
        for i in range(8)
    ]
    obvious_claims = [
        {
            'id': 'c-obv-1', 'unitId': 'u-obv-1', 'checked': True, 'verdict': 'unverifiable',
            'abstainReason': 'no_relevant_sources', 'claimType': 'qualitative', 'importance': 'minor',
            'text': 'Bạn có thể điều chỉnh theo khẩu vị để chọn độ đậm nhẹ phù hợp.',
            'sourceId': None, 'quote': '', 'evidenceIds': [], 'evidence': [],
            'location': {'heading': 'Lưu ý', 'path': 'content.0.paragraphs.8'},
        },
        {
            'id': 'c-obv-2', 'unitId': 'u-obv-2', 'checked': True, 'verdict': 'unverifiable',
            'abstainReason': 'no_relevant_sources', 'claimType': 'qualitative', 'importance': 'minor',
            'text': 'Tỷ lệ pha có thể linh hoạt theo sở thích hàng ngày.',
            'sourceId': None, 'quote': '', 'evidenceIds': [], 'evidence': [],
            'location': {'heading': 'Lưu ý', 'path': 'content.0.paragraphs.9'},
        },
    ]
    all_claims = supported_claims + obvious_claims
    article['claims'] = copy.deepcopy(all_claims)
    article['engine'] = 'demo'  # keeps unit check simple while testing server approval_gate reasons()
    article['verification'] = {
        'id': 'ver-obv-1',
        'policyVersion': 'grounding-python-v2',
        'contentHash': content_hash(article),
        'contentVersion': article.get('contentVersion'),
        'evidenceHash': evidence_hash(article),
        'mode': 'demo',
        'complete': True,
        'phase': 'complete',
        'round': 1,
        'claims': copy.deepcopy(all_claims),
    }

    accepted_n = accept_obvious_claims(article, call=None)
    assert accepted_n == 2
    c = next(x for x in article['claims'] if x['id'] == 'c-obv-1')
    assert c['verdict'] == 'unverifiable'  # NEVER mutated to supported!
    assert c['supervisorAccepted'] is True
    assert c['acceptedBy'] == 'check'
    assert c['supervisorAcceptReason']
    assert claim_resolved(c, article['claims']) is True
    assert _claim_summary(article['claims']) == {
        'total': 10, 'supported': 8, 'accepted': 2, 'unverifiable': 0, 'contradicted': 0,
    }
    assert can_approve(article) == []

    # 3. Server ratio guardrail: if accepted > 20% (e.g. tampered 3/10 = 30%, supported 70% < 80%), server gate MUST reject!
    tampered = copy.deepcopy(article)
    tampered['claims'][7] = {
        'id': 'c-obv-3', 'unitId': 'u-obv-3', 'checked': True, 'verdict': 'unverifiable',
        'abstainReason': 'no_relevant_sources', 'claimType': 'qualitative',
        'text': 'Bảng dưới đây gợi ý cách pha cơ bản.', 'supervisorAccepted': True,
        'supervisorAcceptReason': 'Thử vượt trần 20%.', 'sourceId': None, 'quote': '', 'evidenceIds': [], 'evidence': [],
    }
    tampered['verification']['claims'] = copy.deepcopy(tampered['claims'])
    assert is_valid_supervisor_accepted_claim(tampered['claims'][7], tampered['claims']) is False
    assert can_approve(tampered)

    # 4. Partial coverage with explicit missingQuestions triggers 1 bounded recovery pass
    partial_art = _ready_article(researchMode='web', sourceIds=['s-1'])
    web_res = {'stopReason': 'url_budget_exhausted', 'discoveryStatus': 'complete',
               'budget': {'searches': 7, 'maxSearches': 20, 'urlsFound': 20, 'maxUrls': 20}}
    assert can_attempt_research_recovery(
        partial_art,
        {'coverage': 'partial', 'missingQuestions': ['Hộp thử trà 12 vị sắp xếp như thế nào?']},
        web_res,
        remaining_calls=20,
    ) is True


def test_be_dau_valid_inference_with_premise_evidence_and_suggested_correction():
    from backend.agent.supervisor import accept_obvious_claims, build_claim_guidance

    article = _ready_article(stage_index=1, status='checking')
    article['engine'] = 'ai'
    article['writerContractVersion'] = 1
    src = article['evidenceSources'][0]
    chunk = src['chunks'][0]
    chunk['quote'] = 'Lá trà khô nở đều khi ngâm trong nước nóng trên 80 độ C.'

    claims = [
        {
            'id': f'c-sup-{i}', 'unitId': f'u-sup-{i}', 'checked': True, 'verdict': 'supported',
            'claimType': 'qualitative', 'text': f'Khẳng định có nguồn số {i}.',
            'sourceId': src['id'], 'quote': chunk['quote'], 'evidenceIds': [chunk['id']],
            'evidence': [chunk], 'location': {'heading': 'Mục 1', 'path': f'content.0.paragraphs.{i}'},
        }
        for i in range(8)
    ] + [
        {
            'id': 'c-infer-1', 'unitId': 'u-infer-1', 'checked': True, 'verdict': 'unverifiable',
            'abstainReason': 'no_relevant_sources', 'claimType': 'qualitative', 'importance': 'minor',
            'text': 'Nước sôi có thể làm lá trà khô nở ra khi pha.',
            'sourceId': None, 'quote': '', 'evidenceIds': [], 'evidence': [],
            'location': {'heading': 'Cách pha', 'path': 'content.0.paragraphs.8'},
        },
        {
            'id': 'c-sug-1', 'unitId': 'u-sug-1', 'checked': True, 'verdict': 'unverifiable',
            'abstainReason': 'no_relevant_sources', 'claimType': 'qualitative', 'importance': 'important',
            'text': 'Trà hoa cúc giữ trọn hương thơm suốt cả ngày dài dù để ngoài nắng.',
            'sourceId': None, 'quote': '', 'evidenceIds': [], 'evidence': [],
            'location': {'heading': 'Bảo quản', 'path': 'content.0.paragraphs.9'},
        },
    ]
    article['claims'] = copy.deepcopy(claims)
    article['verification'] = {
        'id': 'ver-infer', 'policyVersion': 'grounding-python-v2',
        'contentHash': content_hash(article), 'contentVersion': article.get('contentVersion'),
        'evidenceHash': evidence_hash(article), 'mode': 'ai', 'complete': True, 'phase': 'complete',
        'round': 1, 'claims': copy.deepcopy(claims),
    }
    # Even when Bé Lứt already used 2/2 strategic LLM calls, Bé Đậu's reasoning pass still runs once!
    article['supervisor'] = {'llmCalls': 2, 'maxLlmCalls': 2, 'autoRevisions': 0}

    seen_calls = []

    def stub_call(node, system, payload, schema, name, max_tokens, **kwargs):
        seen_calls.append((node, name, payload))
        return {
            'decisions': [
                {
                    'id': 'c-infer-1',
                    'acceptable': True,
                    'reason': 'Nguồn nêu lá trà nở khi gặp nước nóng trên 80 độ; nước sôi đạt ngưỡng nhiệt cao nên suy luận hợp lý.',
                    'premiseEvidenceIds': [chunk['id'], 'non-existent-id'],
                    'suggestedCorrection': '',
                },
                {
                    'id': 'c-sug-1',
                    'acceptable': False,
                    'reason': 'Nguồn không hỗ trợ việc trà giữ hương suốt cả ngày ngoài nắng.',
                    'premiseEvidenceIds': [],
                    'suggestedCorrection': 'Nên bảo quản trà hoa cúc nơi khô ráo, tránh ánh nắng trực tiếp để giữ hương thơm lâu hơn.',
                },
            ],
        }

    accepted_n = accept_obvious_claims(article, call=stub_call)
    assert accepted_n == 1
    assert len(seen_calls) == 1
    assert seen_calls[0][0] == 'fact-check'
    assert seen_calls[0][1] == 'geo_verify_reasoning'
    assert article['supervisor']['llmCalls'] == 2  # Bé Lứt's strategic LLM cap not consumed

    inferred = next(c for c in article['claims'] if c['id'] == 'c-infer-1')
    assert inferred['verdict'] == 'unverifiable'
    assert inferred['supervisorAccepted'] is True
    assert inferred['acceptedBy'] == 'check'
    assert inferred['evidenceIds'] == [chunk['id']]  # invalid ID filtered out!
    assert inferred['evidence'][0]['quote'] == chunk['quote']

    suggested = next(c for c in article['claims'] if c['id'] == 'c-sug-1')
    assert not suggested.get('supervisorAccepted')
    assert suggested['action'] == 'rewrite'
    assert 'tránh ánh nắng trực tiếp' in suggested['suggestedCorrection']

    guidance = build_claim_guidance(article)
    missing_entries = guidance['groups']['missing_source_claims']
    assert any(item['id'] == 'c-sug-1' and 'tránh ánh nắng trực tiếp' in item.get('suggestion', '') for item in missing_entries)

    # Logs are attributed to Bé Đậu (fact-check), not Bé Lứt
    fc_logs = [e for e in article.get('trace', []) if e.get('node') == 'fact-check']
    assert any('Suy luận hợp lệ' in e.get('message', '') for e in fc_logs)
    assert any('đề xuất chỉnh lại câu chữ' in e.get('message', '') for e in fc_logs)


def test_p0_p1_outline_title_dedup_dashes_heading_numbers_brand_and_verify_resilience():
    from backend.agent.brand_evidence import brand_chunks, matches_profile
    from backend.agent.supervisor import classify_outline_repair
    from backend.agent.verification import validate_checking
    from backend.agent.writer import materialize_draft
    from backend.agent.writer_contracts import expand_sections, validate_outline
    from backend.domains.editorial.validators import validate_article

    # 1. validate_outline enforces <= 70 chars title and classify_outline_repair repairs it with maxLength=70
    long_title = 'Dùng hộp kín nhỏ giữ trà lá khô khứu giác trong phòng nhiều người qua lại'
    assert len(long_title) > 70
    prompts = [{'id': 'p1', 'text': 'Giữ trà lá khô'}]
    bad_outline = {
        'title': long_title,
        'meta_description': 'Hướng dẫn dùng hộp kín nhỏ giữ trà lá khô thơm lâu trong phòng nhiều người qua lại mỗi ngày.',
        'primary_keyword': 'hộp kín nhỏ',
        'secondary_keywords': [],
        'target_prompts': prompts,
        'sections': [{
            'id': 's1', 'heading': 'Cách dùng hộp kín nhỏ cho trà', 'level': 2,
            'answer_first': 'Dùng hộp kín nhỏ giúp trà giữ mùi.', 'points': ['Điểm 1'],
            'format': 'list', 'needs_citation': True, 'target_prompt_ids': ['p1'],
        }],
        'faq': [{'question': f'Câu hỏi {i}?', 'target_prompt_ids': ['p1']} for i in range(4)],
    }
    with pytest.raises(ProviderError) as err:
        validate_outline(bad_outline, prompts)
    spec = classify_outline_repair(err.value)
    assert spec is not None and 'title' in spec['fields']
    assert spec['schema']['properties']['title']['maxLength'] == 70

    # 2. expand_sections deduplicates verbatim paragraphs vs list overlap
    dup_sentence = 'Trà khô dễ hút ẩm và hút mùi từ không khí, ánh sáng và nhiệt, khiến hương vị giảm dần khi pha.'
    sec_payload = {
        'sections': {
            's1': {
                'heading': 'Cách dùng hộp kín nhỏ cho trà',
                'answer_first': {'text': 'Hộp kín nhỏ bảo vệ hương trà khô tốt hơn.', 'citations': []},
                'paragraphs': [{'text': dup_sentence, 'citations': []}],
                'list': [
                    {'text': dup_sentence, 'citations': []},
                    {'text': 'Đặt hộp trà xa gia vị nặng mùi và khu vực bếp nấu có hơi nước nóng.', 'citations': []},
                ],
                'table': [],
            }
        }
    }
    expanded = expand_sections(sec_payload, bad_outline['sections'])
    # Duplicate paragraph dropped in favor of rich list, zero verbatim duplicates remain!
    assert len(expanded[0]['paragraphs']) == 1
    assert len(expanded[0]['list']) == 2

    # 3. materialize_draft sanitizes em/en dashes AND geo-number-citation skips title/H2 headings
    sources = [{
        'id': 's1', 'title': 'Nguồn pha trà', 'origin': 'web', 'domain': 'example.org', 'trustTier': 'A',
        'chunks': [{'id': 'c1', 'quote': 'Ngâm trà 1 đến 2 phút để có vị thanh.', 'security': {'suspicious': False}}],
    }]
    mat = materialize_draft({
        'title': 'Hộp thử trà 12 vị, sắp xếp hoa và lá',
        'meta_description': 'Cách sắp xếp hộp thử trà 12 vị hoa và lá đơn giản cho người mới bắt đầu tại nhà.',
        'primary_keyword': 'hộp thử trà 12 vị',
        'secondary_keywords': [],
        'excerpt': {'text': 'Tóm tắt cách sắp xếp trà trong hộp thử.', 'citations': []},
        'sections': [{
            'id': 's1', 'heading': 'Hộp thử trà 12 vị thường xếp ra sao', 'level': 2, 'format': 'paragraph',
            'target_prompt_ids': ['p1'],
            'paragraphs': [{'text': 'Pha trà 1–2 phút — vị thanh dịu tự nhiên.', 'citations': [{'sourceId': 's1', 'chunkId': 'c1'}]}],
            'list': [], 'table': [],
        }],
        'faq_intro': {'text': 'Giải đáp ngắn.', 'citations': []},
        'faq': [{'question': f'Hỏi {lbl}?', 'target_prompt_ids': ['p1'], 'answer': {'text': f'Đáp {lbl}.', 'citations': []}}
                for lbl in ('thứ nhất', 'thứ hai', 'thứ ba', 'thứ tư')],
        'missing_info': [],
    }, sources)
    assert '–' not in mat['content'][0]['paragraphs'][0] and '—' not in mat['content'][0]['paragraphs'][0]
    assert '1-2 phút, vị thanh dịu tự nhiên.' in mat['content'][0]['paragraphs'][0]
    art_check = {
        'id': 'art-p0', 'targetPrompts': prompts, 'evidenceSources': sources, 'sourceIds': ['s1'],
        'aiDisclosure': True, 'brandSnapshot': {'name': 'Hiên Trà', 'voice': 'mình và bạn'}, **mat,
    }
    issue_ids = {i['rule_id'] for i in validate_article(art_check)['issues']}
    assert 'ui-punctuation' not in issue_ids
    assert 'geo-number-citation' not in issue_ids  # "12" in title & H2 heading NOT falsely flagged!

    # 4. brand_evidence matches faithful brand description without allowing numbers/benefits
    brand_art = {
        'brandSnapshot': {
            'name': 'Hiên Trà',
            'description': 'Hiên Trà là góc nhỏ để tìm hiểu nguyên liệu và kể về những tách trà tự pha tại nhà. Từ hương cúc nhẹ đến vị gừng ấm.',
            'products': [],
        }
    }
    b_chunk = brand_chunks(brand_art)[0]
    assert matches_profile(
        {'text': 'Hiên Trà là góc nhỏ để tìm hiểu nguyên liệu và kể về những tách trà tự pha tại nhà, từ hương cúc nhẹ đến vị gừng ấm.'},
        brand_art,
        b_chunk,
    ) is True
    assert matches_profile(
        {'text': 'Hiên Trà giúp chữa mất ngủ hiệu quả hơn.'},
        brand_art,
        b_chunk,
    ) is False

    # 5. advance_verification gracefully degrades a stubborn 1-claim invalid_batch instead of crashing all claims
    from backend.agent.verification import advance_verification
    v_art = _ready_article(stage_index=1, status='checking')
    v_art['engine'] = 'ai'
    v_art['runCallCount'] = 0
    v_art['claims'] = [
        {'id': 'cl-1', 'unitId': 'u1', 'checked': False, 'text': 'Câu kiểm chứng một.'},
        {'id': 'cl-2', 'unitId': 'u2', 'checked': False, 'text': 'Câu kiểm chứng hai.'},
    ]
    v_art['verification'] = {
        'id': 'ver-res', 'policyVersion': 'grounding-python-v2',
        'contentHash': content_hash(v_art), 'contentVersion': v_art.get('contentVersion'),
        'evidenceHash': evidence_hash(v_art), 'mode': 'ai', 'complete': False, 'phase': 'checking',
        'units': [{'id': 'u1', 'category': 'paragraph', 'path': 'content.0.paragraphs.0', 'text': 'Câu kiểm chứng một.', 'context': ''},
                  {'id': 'u2', 'category': 'paragraph', 'path': 'content.0.paragraphs.1', 'text': 'Câu kiểm chứng hai.', 'context': ''}],
        'classifications': {'u1': {'kind': 'claim', 'claimIds': ['cl-1']}, 'u2': {'kind': 'claim', 'claimIds': ['cl-2']}},
        'claims': copy.deepcopy(v_art['claims']),
    }

    def broken_single_check(_node, _prompt, _data, _schema, _name, _limit, *, validate_output):
        raise ProviderError('invalid_batch', 'AI chưa trả đủ mỗi mã nội dung đúng một lần; kết quả chưa được chấp nhận.')

    assert advance_verification(v_art, broken_single_check, 20) is False
    # Claim 1 degraded safely to checked unverifiable; claim 2 remains pending rather than crashing the whole article!
    assert v_art['claims'][0]['checked'] is True and v_art['claims'][0]['verdict'] == 'unverifiable'
    assert v_art['claims'][1]['checked'] is False







