"""Regression tests for Bé Mè's pre-research brief (prompt expansion + keywords handoff)."""
import json
import sqlite3
from pathlib import Path

from backend.agent import workflow
from backend.agent.research_brief import load_customer_prompts, prepare_research_brief
from backend.agent.run_budget import budget_stage
from backend.contracts.llm_contracts import ProviderError
from backend.domains.knowledge.research import ResearchService


def _make_store_with_b04(tmp_path: Path):
    db_path = tmp_path / 'newsroom.sqlite'

    class MiniStore:
        newsroom_id = 'test-room'
        state = {'sourceDomains': [], 'brand': {'name': 'Hiên Trà'}}

        def connect(self):
            return sqlite3.connect(db_path)

    store = MiniStore()
    with store.connect() as db:
        db.executescript('''
            CREATE TABLE IF NOT EXISTS b04_inputs (
                key TEXT PRIMARY KEY, set_id TEXT NOT NULL, version INTEGER NOT NULL,
                data TEXT NOT NULL, UNIQUE(set_id,version));
            CREATE TABLE IF NOT EXISTS b04_runs (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, token TEXT NOT NULL,
                fingerprint TEXT NOT NULL UNIQUE, input_key TEXT NOT NULL,
                status TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(owner,token));
            CREATE TABLE IF NOT EXISTS b04_set_meta (
                set_id TEXT PRIMARY KEY, name TEXT, deleted INTEGER NOT NULL DEFAULT 0);
        ''')
        active_set = {
            'origin': 'user_supplied',
            'brand': {'name': 'Hiên Trà'},
            'prompt_set': {
                'id': 'set-tea',
                'version': 1,
                'topics': ['Chọn trà hoa nhẹ cho sinh viên thư giãn'],
                'prompts': [
                    {
                        'id': 'p1',
                        'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
                        'keywords': ['trà cúc khô', 'nước nóng vừa', 'mùi thơm nhẹ'],
                        'topic': 'Chọn trà hoa nhẹ cho sinh viên thư giãn',
                        'intent': 'informational',
                    },
                    {
                        'id': 'p2',
                        'text': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?',
                        'keywords': ['trà hoa nhẹ', 'màu nước pha', 'đạt chuẩn'],
                        'topic': 'Chọn trà hoa nhẹ cho sinh viên thư giãn',
                        'intent': 'informational',
                    },
                    {
                        'id': 'p3',
                        'text': 'Nhiệt độ nước và thời gian ngâm trà hoa để không bị đắng là bao nhiêu?',
                        'keywords': ['nhiệt độ nước', 'thời gian ngâm', 'trà hoa không đắng'],
                        'topic': 'Chọn trà hoa nhẹ cho sinh viên thư giãn',
                        'intent': 'informational',
                    },
                    {
                        'id': 'p4',
                        'text': 'Tại sao trà lá khô bị mất hương nhanh khi để trong phòng có ánh nắng?',
                        'keywords': ['bảo quản trà', 'ánh nắng'],
                        'topic': 'Bảo quản trà lá khô trong phòng nhỏ',
                        'intent': 'informational',
                    },
                ],
            },
        }
        deleted_set = {
            'origin': 'user_supplied',
            'brand': {'name': 'Hiên Trà'},
            'prompt_set': {
                'id': 'set-deleted',
                'version': 1,
                'topics': ['Chủ đề đã xóa'],
                'prompts': [{'id': 'p-del', 'text': 'Câu hỏi đã bị xóa khỏi bộ đề?'}],
            },
        }
        fixture_set = {
            'origin': 'fixture',
            'brand': {'name': 'Hiên Trà'},
            'prompt_set': {
                'id': 'set-fixture',
                'version': 1,
                'topics': ['Mẫu'],
                'prompts': [{'id': 'p-fix', 'text': 'Câu hỏi fixture không nên dùng?'}],
            },
        }
        db.execute(
            'INSERT INTO b04_inputs (key, set_id, version, data) VALUES (?, ?, 1, ?)',
            ('k1', 'set-tea', json.dumps(active_set, ensure_ascii=False)),
        )
        db.execute(
            'INSERT INTO b04_inputs (key, set_id, version, data) VALUES (?, ?, 1, ?)',
            ('k2', 'set-deleted', json.dumps(deleted_set, ensure_ascii=False)),
        )
        db.execute(
            'INSERT INTO b04_inputs (key, set_id, version, data) VALUES (?, ?, 1, ?)',
            ('k3', 'set-fixture', json.dumps(fixture_set, ensure_ascii=False)),
        )
        db.execute(
            'INSERT INTO b04_set_meta (set_id, name, deleted) VALUES (?, ?, 1)',
            ('set-deleted', 'Đã xóa'),
        )
        db.commit()
    return store


def test_load_customer_prompts_filters_deleted_and_fixture(tmp_path):
    store = _make_store_with_b04(tmp_path)
    prompts = load_customer_prompts(store, brand_name='Hiên Trà')
    ids = [p['id'] for p in prompts]
    assert ids == ['p1', 'p2', 'p3', 'p4']
    assert prompts[0]['keywords'] == ['trà cúc khô', 'nước nóng vừa', 'mùi thơm nhẹ']


def test_budget_stage_maps_research_brief_to_research():
    assert budget_stage('outline', 'geo_research_brief') == 'research'


def test_prepare_research_brief_expands_up_to_two_and_preserves_core_topic(tmp_path):
    store = _make_store_with_b04(tmp_path)
    article = {
        'id': 'art-1',
        'title': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'requestedTopic': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'keyword': 'trà cúc khô',
        'intent': 'informational',
        'brandSnapshot': {'name': 'Hiên Trà', 'description': 'Trà thảo mộc nhẹ dịu.'},
        'targetPrompts': [
            {'id': 'p1', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'},
        ],
        'targetPromptsOrigin': 'selected',
        'contentVersion': 0,
        'trace': [],
    }
    calls = []

    def fake_call(node, system, data, schema, name, max_tokens, **kwargs):
        calls.append((node, name, data))
        assert node == 'outline'
        assert name == 'geo_research_brief'
        assert data['max_secondary_to_add'] == 2
        assert all(c['id'] != 'p1' for c in data['candidate_customer_prompts'])
        return {
            'selected_secondary_ids': ['p2', 'p3'],
            'working_title': 'Cách pha trà cúc khô thơm nhẹ, chuẩn màu và không đắng',
            'primary_keyword': 'pha trà cúc khô thơm nhẹ',
            'search_keywords': ['trà cúc khô', 'nhiệt độ pha trà hoa cúc', 'màu nước trà hoa cúc'],
            'search_queries': [
                'nhiệt độ nước pha trà cúc khô thơm nhẹ không đắng',
                'cách nhận biết trà hoa cúc đạt chuẩn mùi thơm và màu nước',
            ],
            'rationale': 'Hai câu hỏi phụ bổ trợ trực tiếp về nhiệt độ pha và cách nhận biết trà hoa đạt chuẩn.',
        }

    brief = prepare_research_brief(article, fake_call, store=store)
    assert brief['status'] == 'applied'
    assert len(calls) == 1
    assert article['requestedTopic'] == 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'
    assert article['title'] == 'Cách pha trà cúc khô thơm nhẹ, chuẩn màu và không đắng'
    assert article['keyword'] == 'pha trà cúc khô thơm nhẹ'
    assert [p['id'] for p in article['targetPrompts']] == ['p1', 'p2', 'p3']
    assert article['trace'][-1]['node'] == 'outline'
    assert article['trace'][-1]['kind'] == 'handoff'
    assert article['trace'][-1]['recipient'] == 'research'
    assert any('Câu hỏi phụ 1:' in pt for pt in article['trace'][-1]['points'])
    assert any('Từ khóa tìm nguồn:' in pt for pt in article['trace'][-1]['points'])

    # Idempotent on resume/retry: second call makes zero LLM calls.
    brief2 = prepare_research_brief(article, fake_call, store=store)
    assert brief2 is brief
    assert len(calls) == 1


def test_prepare_research_brief_rejects_offtopic_title_and_keeps_topic_prompt(tmp_path):
    store = _make_store_with_b04(tmp_path)
    article = {
        'id': 'art-2',
        'title': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'requestedTopic': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'keyword': 'trà cúc khô',
        'intent': 'informational',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [
            {'id': 'topic', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'},
        ],
        'targetPromptsOrigin': 'topic',
        'contentVersion': 0,
        'trace': [],
    }

    def fake_call(node, system, data, schema, name, max_tokens, **kwargs):
        return {
            'selected_secondary_ids': ['p2'],
            'working_title': 'Hướng dẫn uống cà phê buổi sáng tỉnh táo',  # completely off-topic
            'primary_keyword': 'pha trà cúc khô',
            'search_keywords': ['trà cúc khô', 'màu nước trà hoa'],
            'search_queries': ['trà cúc khô pha nước nóng mùi thơm nhẹ', 'dấu hiệu trà hoa đạt chuẩn'],
            'rationale': 'Mở rộng sang dấu hiệu trà hoa đạt chuẩn.',
        }

    brief = prepare_research_brief(article, fake_call, store=store)
    assert brief['titleUpdated'] is False
    assert article['title'] == 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'
    # 'topic' id promoted so primary question stays in research objectives alongside p2
    assert article['targetPrompts'][0]['id'] == 'primary-topic'
    assert article['targetPrompts'][1]['id'] == 'p2'
    assert article['targetPromptsOrigin'] == 'selected'


def test_prepare_research_brief_respects_existing_three_prompts_and_fallback(tmp_path):
    store = _make_store_with_b04(tmp_path)
    article = {
        'id': 'art-3',
        'title': 'Chọn và pha trà hoa nhẹ',
        'requestedTopic': 'Chọn và pha trà hoa nhẹ',
        'keyword': 'trà hoa nhẹ',
        'intent': 'informational',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [
            {'id': 'p1', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'},
            {'id': 'p2', 'text': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?'},
            {'id': 'p3', 'text': 'Nhiệt độ nước và thời gian ngâm trà hoa để không bị đắng là bao nhiêu?'},
        ],
        'targetPromptsOrigin': 'selected',
        'contentVersion': 0,
        'trace': [],
    }

    def fake_call(node, system, data, schema, name, max_tokens, **kwargs):
        assert data['max_secondary_to_add'] == 0
        assert data['candidate_customer_prompts'] == []
        return {
            'selected_secondary_ids': [],
            'working_title': 'Chọn và pha trà hoa nhẹ thơm ngon',
            'primary_keyword': 'pha trà hoa nhẹ',
            'search_keywords': ['trà hoa nhẹ', 'trà cúc khô'],
            'search_queries': ['cách pha trà hoa nhẹ không đắng', 'dấu hiệu trà hoa cúc đạt chuẩn'],
            'rationale': 'Đã đủ 3 câu hỏi mục tiêu, chỉ chốt bộ từ khóa tìm nguồn.',
        }

    brief = prepare_research_brief(article, fake_call, store=store)
    assert brief['addedPrompts'] == []
    assert len(article['targetPrompts']) == 3

    # Graceful fallback on provider failure
    failing_article = {
        'id': 'art-4',
        'title': 'Trà cúc khô pha nước nóng',
        'requestedTopic': 'Trà cúc khô pha nước nóng',
        'keyword': 'trà cúc khô',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [{'id': 'p1', 'text': 'Trà cúc khô pha nước nóng có thơm không?'}],
        'contentVersion': 0,
        'trace': [],
    }

    def broken_call(*args, **kwargs):
        raise ProviderError('invalid_json', 'Malformed JSON')

    fallback = prepare_research_brief(failing_article, broken_call, store=store)
    assert fallback['status'] == 'fallback'
    assert failing_article['trace'][-1]['kind'] == 'warning'


def test_workflow_runs_be_me_brief_before_tieu_and_bap(tmp_path):
    store = _make_store_with_b04(tmp_path)
    events_order = []
    captured_search = {}
    captured_bap_payload = {}

    class StubResearch(ResearchService):
        def __init__(self):
            self.store = store

        @property
        def domains(self):
            return ('example.vn',)

        @property
        def policy(self):
            return {}

        def eligible_sources(self, sources):
            return list(sources), []

        def search_topic(self, topic, prompts=(), **kwargs):
            events_order.append('tieu:search_topic')
            captured_search['topic'] = topic
            captured_search['prompts'] = [p['id'] for p in prompts]
            captured_search['queries'] = list(kwargs.get('queries') or [])
            captured_search['keywords'] = list(kwargs.get('keywords') or [])
            # Simulate Bé Bắp calling client.json for relevance
            client = kwargs['client']
            client.json(
                name='research_relevance',
                system='Judge relevance.',
                user=json.dumps({'questions': [p['text'] for p in prompts], 'chunks': []}, ensure_ascii=False),
                schema={'type': 'object'},
                maxTokens=800,
            )
            source = {
                'id': 'web:tea-guide',
                'snapshotId': 'snap-1',
                'title': 'Hướng dẫn pha trà hoa cúc thơm nhẹ',
                'originalUrl': 'https://example.vn/tra-hoa-cuc',
                'domain': 'example.vn',
                'origin': 'web',
                'trustTier': 'B',
                'content': 'Trà hoa cúc nên pha với nước nóng khoảng 85 đến 90 độ C để giữ hương thơm nhẹ và không bị đắng.',
                'chunks': [{
                    'id': 'chk-1',
                    'sourceId': 'web:tea-guide',
                    'quote': 'Trà hoa cúc nên pha với nước nóng khoảng 85 đến 90 độ C để giữ hương thơm nhẹ và không bị đắng.',
                    'security': {'suspicious': False},
                    'trustTier': 'B',
                }],
            }
            return {
                'query': topic,
                'queries': captured_search['queries'],
                'sources': [source],
                'allSources': [source],
                'retrieval': {
                    'sources': [source],
                    'chunks': source['chunks'],
                    'coverage': 'sufficient',
                    'method': 'hybrid-rrf',
                    'rerankPolicy': {'version': 'v1'},
                    'excludedChunks': 0,
                },
                'coverage': 'sufficient',
                'missingQuestions': [],
                'skipped': [],
                'trace': [],
                'budget': {'searches': 1, 'maxSearches': 20},
            }

        def retrieve(self, sources, query, **kwargs):
            return {
                'sources': list(sources),
                'chunks': [c for s in sources for c in s.get('chunks', [])],
                'coverage': 'sufficient',
                'method': 'hybrid-rrf',
                'excludedChunks': 0,
            }

    class StubClient:
        model = 'solar-pro-test'
        models = ('solar-pro-test',)

        def for_model(self, m):
            return self

        def json(self, *, system, user, schema, name, maxTokens, **kwargs):
            data = json.loads(user)
            if name == 'article_categories':
                return {'data': {'categories': ['ẩm_thực']}, 'model': self.model, 'usage': {}}
            if name == 'geo_research_brief':
                events_order.append('me:geo_research_brief')
                return {
                    'data': {
                        'selected_secondary_ids': ['p2', 'p3'],
                        'working_title': 'Cách pha trà cúc khô thơm nhẹ, chuẩn màu và không đắng',
                        'primary_keyword': 'pha trà cúc khô',
                        'search_keywords': ['trà cúc khô', 'nhiệt độ pha trà hoa', 'màu nước trà hoa'],
                        'search_queries': [
                            'nhiệt độ pha trà cúc khô thơm nhẹ không đắng',
                            'dấu hiệu trà hoa cúc đạt chuẩn mùi thơm màu nước',
                        ],
                        'rationale': 'Mở rộng sang cách nhận biết màu nước và nhiệt độ pha.',
                    },
                    'model': self.model,
                    'usage': {},
                }
            if name == 'research_relevance':
                events_order.append('bap:research_relevance')
                captured_bap_payload.update(data)
                assert 'researchBriefKeywords' in data
                assert 'researchBriefKeywords' in system
                return {'data': {'labels': [], 'answers': []}, 'model': self.model, 'usage': {}}
            if name == 'geo_outline':
                events_order.append('me:geo_outline')
                assert [p['id'] for p in data['target_prompts']] == ['p1', 'p2', 'p3']
                assert data['research_brief']['primary_keyword'] == 'pha trà cúc khô'
                return {
                    'data': {
                        'title': 'Cách pha trà cúc khô thơm nhẹ và không đắng',
                        'meta_description': 'Hướng dẫn cách pha trà cúc khô thơm nhẹ, giữ màu nước đẹp và không bị đắng tại nhà.',
                        'primary_keyword': 'pha trà cúc khô',
                        'secondary_keywords': ['nhiệt độ pha trà hoa', 'màu nước trà hoa'],
                        'target_prompts': data['target_prompts'],
                        'sections': [
                            {
                                'id': 'sec-1',
                                'level': 2,
                                'heading': 'Cách pha trà cúc khô thơm nhẹ với nước nóng vừa',
                                'answer_first': 'Pha trà cúc khô với nước nóng vừa giúp giữ hương thơm nhẹ dịu.',
                                'points': ['Nhiệt độ nước khoảng 85-90 độ C'],
                                'format': 'paragraph',
                                'needs_citation': True,
                                'target_prompt_ids': ['p1', 'p3'],
                            },
                            {
                                'id': 'sec-2',
                                'level': 2,
                                'heading': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước',
                                'answer_first': 'Trà hoa đạt chuẩn có hương thơm dịu tự nhiên và nước trong sáng.',
                                'points': ['Màu nước vàng sáng trong'],
                                'format': 'table',
                                'needs_citation': True,
                                'target_prompt_ids': ['p2'],
                            },
                        ],
                        'faq': [
                            {'question': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?', 'target_prompt_ids': ['p1']},
                            {'question': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?', 'target_prompt_ids': ['p2']},
                            {'question': 'Nhiệt độ nước và thời gian ngâm trà hoa để không bị đắng là bao nhiêu?', 'target_prompt_ids': ['p3']},
                            {'question': 'Nên pha trà hoa cúc bằng ấm gì?', 'target_prompt_ids': ['p1']},
                        ],
                    },
                    'model': self.model,
                    'usage': {},
                }
            raise AssertionError(f'Unexpected LLM call: {name}')

    article = {
        'id': 'art-wf-1',
        'title': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'requestedTopic': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'keyword': 'trà cúc khô',
        'intent': 'informational',
        'engine': 'ai',
        'model': 'solar-pro-test',
        'researchMode': 'web',
        'stageIndex': -1,
        'status': 'researching',
        'brandSnapshot': {'name': 'Hiên Trà', 'description': 'Góc nhỏ về trà thảo mộc tự pha tại nhà.'},
        'targetPrompts': [
            {'id': 'p1', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'},
        ],
        'targetPromptsOrigin': 'selected',
        'content': [],
        'contentVersion': 1,  # Real articles start at contentVersion=1 after prepare() -> touch(a)
        'claims': [],
        'sourceIds': [],
        'trace': [],
    }
    observed = []

    workflow.advance(article, {'sources': []}, StubClient(), research_client=StubResearch(), observe=observed.append)

    assert any(ev.get('researchEventEntry', {}).get('node') == 'outline' and ev.get('researchEventEntry', {}).get('recipient') == 'research' for ev in observed)

    assert events_order == ['me:geo_research_brief', 'tieu:search_topic', 'bap:research_relevance', 'me:geo_outline']
    assert captured_search['prompts'] == ['p1', 'p2', 'p3']
    assert 'nhiệt độ pha trà cúc khô thơm nhẹ không đắng' in captured_search['queries']
    assert 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?' in captured_search['queries']
    assert captured_search['keywords'] == ['trà cúc khô', 'nhiệt độ pha trà hoa', 'màu nước trà hoa']
    assert captured_bap_payload['researchBriefKeywords'] == ['trà cúc khô', 'nhiệt độ pha trà hoa', 'màu nước trà hoa']
    assert article['stageIndex'] == 0
    assert article['outline']['primary_keyword'] == 'pha trà cúc khô'
    assert article['requestedTopic'] == 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'


def test_workflow_prunes_unsupported_auto_added_secondary_prompt(tmp_path):
    store = _make_store_with_b04(tmp_path)

    class PartialSecondaryResearch(ResearchService):
        def __init__(self):
            self.store = store

        @property
        def domains(self):
            return ('example.vn',)

        @property
        def policy(self):
            return {}

        def eligible_sources(self, sources):
            return list(sources), []

        def search_topic(self, topic, prompts=(), **kwargs):
            source = {
                'id': 'web:tea-guide',
                'snapshotId': 'snap-1',
                'title': 'Hướng dẫn pha trà hoa cúc thơm nhẹ',
                'originalUrl': 'https://example.vn/tra-hoa-cuc',
                'domain': 'example.vn',
                'origin': 'web',
                'trustTier': 'B',
                'content': 'Trà cúc khô pha nước nóng vừa giữ hương thơm dịu tự nhiên.',
                'chunks': [{
                    'id': 'chk-1',
                    'sourceId': 'web:tea-guide',
                    'quote': 'Trà cúc khô pha nước nóng vừa giữ hương thơm dịu tự nhiên.',
                    'security': {'suspicious': False},
                    'trustTier': 'B',
                }],
            }
            # Primary p1 and secondary p2 are supported; only auto-added p3 is missing!
            missing = ['Nhiệt độ nước và thời gian ngâm trà hoa để không bị đắng là bao nhiêu?']
            return {
                'query': topic,
                'queries': list(kwargs.get('queries') or []),
                'sources': [source],
                'allSources': [source],
                'retrieval': {
                    'sources': [source],
                    'chunks': source['chunks'],
                    'coverage': 'partial',
                    'missingQuestions': missing,
                    'method': 'hybrid-rrf',
                    'rerankPolicy': {'version': 'v1'},
                    'excludedChunks': 0,
                },
                'coverage': 'partial',
                'missingQuestions': missing,
                'skipped': [],
                'trace': [],
                'budget': {'searches': 2, 'maxSearches': 20},
            }

        def retrieve(self, sources, query, **kwargs):
            return {
                'sources': list(sources),
                'chunks': [c for s in sources for c in s.get('chunks', [])],
                'coverage': 'partial',
                'missingQuestions': ['Nhiệt độ nước và thời gian ngâm trà hoa để không bị đắng là bao nhiêu?'],
                'method': 'hybrid-rrf',
                'excludedChunks': 0,
            }

    class StubClient:
        model = 'solar-pro-test'
        models = ('solar-pro-test',)

        def for_model(self, m):
            return self

        def json(self, *, system, user, schema, name, maxTokens, **kwargs):
            data = json.loads(user)
            if name == 'article_categories':
                return {'data': {'categories': ['ẩm_thực']}, 'model': self.model, 'usage': {}}
            if name == 'geo_research_brief':
                return {
                    'data': {
                        'selected_secondary_ids': ['p2', 'p3'],
                        'working_title': 'Cách pha trà cúc khô thơm nhẹ và đạt chuẩn',
                        'primary_keyword': 'pha trà cúc khô',
                        'search_keywords': ['trà cúc khô', 'trà hoa nhẹ đạt chuẩn'],
                        'search_queries': ['trà cúc khô pha nước nóng vừa', 'dấu hiệu trà hoa nhẹ đạt chuẩn'],
                        'rationale': 'Mở rộng câu hỏi liên quan trực tiếp.',
                    },
                    'model': self.model,
                    'usage': {},
                }
            if name == 'geo_outline':
                # Auto-pruned p3 must NOT be in outline target_prompts!
                assert [p['id'] for p in data['target_prompts']] == ['p1', 'p2']
                return {
                    'data': {
                        'title': 'Cách pha trà cúc khô thơm nhẹ và đạt chuẩn',
                        'meta_description': 'Hướng dẫn cách pha trà cúc khô thơm nhẹ và nhận biết trà hoa nhẹ đạt chuẩn tại nhà.',
                        'primary_keyword': 'pha trà cúc khô',
                        'secondary_keywords': ['trà hoa nhẹ đạt chuẩn'],
                        'target_prompts': data['target_prompts'],
                        'sections': [
                            {
                                'id': 'sec-1',
                                'level': 2,
                                'heading': 'Cách pha trà cúc khô thơm nhẹ với nước nóng vừa',
                                'answer_first': 'Pha trà cúc khô với nước nóng vừa giúp giữ mùi thơm dịu nhẹ.',
                                'points': ['Giữ hương thơm nhẹ'],
                                'format': 'paragraph',
                                'needs_citation': True,
                                'target_prompt_ids': ['p1'],
                            },
                            {
                                'id': 'sec-2',
                                'level': 2,
                                'heading': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước',
                                'answer_first': 'Trà hoa đạt chuẩn có mùi dịu và nước trong sáng.',
                                'points': ['Màu nước trong'],
                                'format': 'table',
                                'needs_citation': True,
                                'target_prompt_ids': ['p2'],
                            },
                        ],
                        'faq': [
                            {'question': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?', 'target_prompt_ids': ['p1']},
                            {'question': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?', 'target_prompt_ids': ['p2']},
                            {'question': 'Cách nhận biết trà cúc còn thơm?', 'target_prompt_ids': ['p1']},
                            {'question': 'Nên nhìn màu nước trà hoa như thế nào?', 'target_prompt_ids': ['p2']},
                        ],
                    },
                    'model': self.model,
                    'usage': {},
                }
            raise AssertionError(f'Unexpected LLM call: {name}')

    article = {
        'id': 'art-prune-1',
        'title': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'requestedTopic': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?',
        'keyword': 'trà cúc khô',
        'intent': 'informational',
        'engine': 'ai',
        'model': 'solar-pro-test',
        'researchMode': 'web',
        'stageIndex': -1,
        'status': 'researching',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [{'id': 'p1', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'}],
        'targetPromptsOrigin': 'selected',
        'content': [],
        'contentVersion': 1,
        'claims': [],
        'sourceIds': [],
        'trace': [],
    }

    workflow.advance(article, {'sources': []}, StubClient(), research_client=PartialSecondaryResearch())
    assert article['stageIndex'] == 0
    assert article['status'] == 'writing'
    assert [p['id'] for p in article['targetPrompts']] == ['p1', 'p2']
    assert [p['id'] for p in article['researchBrief']['prunedPrompts']] == ['p3']


def test_verification_cache_reuses_extraction_when_only_evidence_changes():
    from backend.agent.content import begin
    from backend.agent.supervisor import build_claim_guidance

    article = {
        'id': 'art-cache-1',
        'title': 'Trà cúc khô thơm nhẹ',
        'model': 'solar-pro4',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [{'id': 'p1', 'text': 'Trà cúc khô thơm nhẹ thế nào?'}],
        'excerpt': 'Trà cúc khô có hương dịu nhẹ.',
        'content': [{'id': 'sec-1', 'heading': 'Hương trà cúc', 'level': 2, 'paragraphs': ['Trà cúc khô pha với nước nóng vừa giữ hương thơm tự nhiên.']}],
        'evidenceSources': [{'id': 's1', 'snapshotId': 'snap1', 'chunks': [{'id': 'c1', 'sourceId': 's1', 'quote': 'Trà cúc khô thơm nhẹ.', 'security': {'suspicious': False}}]}],
        'citations': [],
        'claims': [],
        'contentVersion': 1,
        'trace': [],
    }
    r1 = begin(article)
    u0 = r1['units'][0]
    claim_obj = {'id': 'cl-1', 'unitId': u0['id'], 'text': u0['text'], 'checked': True, 'verdict': 'supported',
                 'evidenceIds': ['c1'], 'evidence': [{'id': 'c1'}], 'explanation': 'Khớp nguồn.'}
    r1['classifications'][u0['id']] = {'kind': 'claim', 'claimIds': ['cl-1']}
    r1['claims'] = [claim_obj]
    article['claims'] = [claim_obj]
    from backend.domains.editorial.verification_cache import remember
    remember(article, r1)

    # 1. Add an unrelated source s2 (evidenceHash changes, article text & claim's candidates unchanged)
    article['evidenceSources'].append({
        'id': 's2', 'snapshotId': 'snap2',
        'chunks': [{'id': 'c2', 'sourceId': 's2', 'quote': 'Bảo quản hộp thiếc tránh ẩm mốc.', 'security': {'suspicious': False}}],
    })
    r2 = begin(article)
    assert r2['reuse']['units'] == 0
    assert r2['reuse']['extractions'] == 1
    assert r2['reuse']['checkedClaims'] == 1
    assert u0['id'] in r2['classifications']
    assert len(r2['claims']) == 1
    assert r2['claims'][0]['checked'] is True
    assert r2['claims'][0]['verdict'] == 'supported'
    assert r2['claims'][0]['reused'] is True

    # 2. Add a relevant source s3 that enters the claim's candidate pool -> MUST reset and re-verify!
    article['evidenceSources'].append({
        'id': 's3', 'snapshotId': 'snap3',
        'chunks': [{'id': 'c3', 'sourceId': 's3', 'quote': 'Trà cúc khô pha với nước nóng vừa có hương dịu.', 'security': {'suspicious': False}}],
    })
    r3 = begin(article)
    assert r3['reuse']['units'] == 0
    assert r3['reuse']['extractions'] == 1
    assert r3['reuse']['checkedClaims'] == 0
    assert r3['claims'][0]['checked'] is False
    assert r3['claims'][0]['verdict'] == 'unverifiable'
    assert r3['claims'][0]['evidence'] == []
    from backend.domains.editorial import can_approve
    article['status'] = 'checking'
    assert isinstance(can_approve(article), list)

    # Check tier_insufficient guidance forces qualitative rewrite
    article['claims'] = [{
        'id': 'cl-num',
        'text': 'Nhiệt độ nước khoảng 95 độ C và ngâm 15 phút.',
        'verdict': 'unverifiable',
        'abstainReason': 'tier_insufficient',
        'explanation': 'Chỉ có 1 nguồn Tier B.',
        'location': {'path': 'content.0.paragraphs.0'},
    }]
    guidance = build_claim_guidance(article)
    assert 'BỎ HẲN' in guidance['groups']['narrow_or_qualify'][0]['action']
    assert any('tier_insufficient' in r for r in guidance['rules'])


def test_long_working_title_trimmed_without_schema_failure(tmp_path):
    store = _make_store_with_b04(tmp_path)
    article = {
        'id': 'art-long-1',
        'title': 'Dùng hộp kín nhỏ để giữ trà lá khô khứu giác trong phòng có nhiều người qua lại thế nào?',
        'requestedTopic': 'Dùng hộp kín nhỏ để giữ trà lá khô khứu giác trong phòng có nhiều người qua lại thế nào?',
        'keyword': 'hộp kín nhỏ',
        'intent': 'informational',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [{'id': 'p1', 'text': 'Dùng hộp kín nhỏ để giữ trà lá khô khứu giác trong phòng có nhiều người qua lại thế nào?'}],
        'contentVersion': 1,
        'trace': [],
    }

    def fake_call(node, system, data, schema, name, max_tokens, **kwargs):
        # Model echoes an 85-char title; schema accepts up to 180 and Python trims cleanly <= 70
        return {
            'selected_secondary_ids': ['p4'],
            'working_title': 'Dùng hộp kín nhỏ để giữ trà lá khô không ám mùi trong phòng có nhiều người qua lại',
            'primary_keyword': 'hộp kín nhỏ giữ trà lá khô',
            'search_keywords': ['hộp kín nhỏ giữ trà lá khô', 'bảo quản trà tránh ám mùi'],
            'search_queries': ['cách dùng hộp kín nhỏ giữ hương trà lá khô', 'bảo quản trà lá khô trong phòng nhỏ'],
            'rationale': 'Bổ sung câu hỏi về bảo quản trà lá khô.',
        }

    brief = prepare_research_brief(article, fake_call, store=store)
    assert brief['status'] == 'applied'
    assert 8 <= len(article['title']) <= 70
    assert 'hộp kín nhỏ' in article['title'].casefold()


def test_prepare_research_brief_excludes_prompts_owned_by_sibling_articles_and_calendar():
    seen_payloads = []

    def fake_call(node, system, payload, schema, name, max_tokens, **kwargs):
        seen_payloads.append(payload)
        allowed = schema['properties']['selected_secondary_ids']['items'].get('enum', [])
        return {
            'selected_secondary_ids': allowed[:1],
            'working_title': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi pha',
            'primary_keyword': 'trà hoa nhẹ đạt chuẩn',
            'search_keywords': ['trà hoa nhẹ đạt chuẩn', 'màu nước trà hoa'],
            'search_queries': ['dấu hiệu trà hoa nhẹ đạt chuẩn', 'nhìn màu nước trà hoa'],
            'rationale': 'Chỉ chọn câu hỏi phụ chưa thuộc bài khác.',
        }

    article = {
        'id': 'art-3',
        'title': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?',
        'requestedTopic': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?',
        'intent': 'informational',
        'brandSnapshot': {'name': 'Hiên Trà'},
        'targetPrompts': [{'id': 'p3', 'text': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?'}],
        'trace': [],
    }
    candidates = [
        {'id': 'p1', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?', 'topic': 'Trà hoa', 'keywords': ['trà cúc khô']},
        {'id': 'p2', 'text': 'Pha trà trái cây khô chỉ với nước sôi thế nào?', 'topic': 'Trà hoa', 'keywords': ['trà trái cây']},
        {'id': 'p3', 'text': 'Dấu hiệu trà hoa nhẹ đạt chuẩn khi ngửi và nhìn màu nước pha là gì?', 'topic': 'Trà hoa', 'keywords': ['trà hoa nhẹ']},
        {'id': 'p4', 'text': 'Làm sao nhận biết trà hoa không bị hương liệu gắt?', 'topic': 'Trà hoa', 'keywords': ['trà hoa nhẹ']},
    ]
    siblings = [
        {'id': 'art-1', 'title': 'Trà cúc khô pha nước nóng', 'targetPrompts': [{'id': 'p1', 'text': 'Trà cúc khô pha với nước nóng vừa có mùi thơm nhẹ thế nào?'}]},
    ]
    calendar_prompts = [
        {'id': 'p2', 'text': 'Pha trà trái cây khô chỉ với nước sôi thế nào?'},
    ]
    brief = prepare_research_brief(
        article, fake_call,
        candidate_prompts=candidates,
        sibling_articles=siblings,
        calendar_prompts=calendar_prompts,
    )
    assert brief is not None
    offered_ids = [c['id'] for c in seen_payloads[0]['candidate_customer_prompts']]
    assert 'p1' not in offered_ids
    assert 'p2' not in offered_ids
    assert offered_ids == ['p4']
    assert [p['id'] for p in brief['addedPrompts']] == ['p4']


def test_validate_outline_rejects_duplicate_h2_and_faq_heading():
    import pytest
    from backend.agent.writer_contracts import validate_outline
    from backend.contracts.llm_contracts import ProviderError

    prompts = [{'id': 'p1', 'text': 'Độ ẩm ảnh hưởng thế nào đến trà lá khô?'}]
    outline = {
        'title': 'Độ ẩm ảnh hưởng thế nào đến trà lá khô',
        'meta_description': 'Giải thích độ ẩm ảnh hưởng thế nào đến trà lá khô và cách giữ hương thơm lâu trong phòng nhỏ.',
        'primary_keyword': 'trà lá khô',
        'secondary_keywords': ['độ ẩm không khí'],
        'target_prompts': prompts,
        'sections': [
            {
                'id': 'sec-1',
                'heading': 'Độ ẩm ảnh hưởng thế nào đến trà lá khô',
                'level': 2,
                'answer_first': 'Trà lá khô hút ẩm nhanh và dễ mất hương.',
                'points': ['Cấu trúc tơi xốp'],
                'format': 'paragraph',
                'needs_citation': True,
                'target_prompt_ids': ['p1'],
            }
        ],
        'faq': [
            {'question': 'Độ ẩm ảnh hưởng thế nào đến trà lá khô?', 'target_prompt_ids': ['p1']},
            {'question': 'Cách bảo quản trà trong phòng nhỏ?', 'target_prompt_ids': []},
            {'question': 'Dấu hiệu trà bị ẩm là gì?', 'target_prompt_ids': []},
            {'question': 'Có nên để trà gần cửa sổ không?', 'target_prompt_ids': []},
        ],
    }
    with pytest.raises(ProviderError) as exc:
        validate_outline(outline, prompts)
    assert any(d.get('rule') == 'duplicate_heading' for d in (exc.value.details or []))


def test_repair_sections_includes_all_failing_similarity_match_locations():
    from backend.agent.writer import repair_sections

    article = {
        'outline': {
            'sections': [
                {'id': 'sec-1', 'heading': 'H1', 'level': 2},
                {'id': 'sec-2', 'heading': 'H2', 'level': 2},
                {'id': 'sec-3', 'heading': 'H3', 'level': 2},
            ]
        },
        'content': [
            {'id': 'sec-1', 'heading': 'H1', 'level': 2},
            {'id': 'sec-2', 'heading': 'H2', 'level': 2},
            {'id': 'sec-3', 'heading': 'H3', 'level': 2},
            {'id': 'faq-1', 'heading': 'Q1', 'level': 3},
        ],
        'writerFeedback': {'items': []},
        'claims': [],
        'writerValidation': {
            'issues': [
                {'rule_id': 'compliance-similarity', 'severity': 'error', 'location': 'content.0.paragraphs.0',
                 'message': 'Tỷ lệ 8-gram trùng với nguồn [1]: 12.00%, giới hạn 5%.'}
            ],
            'similarity': {
                'passed': False,
                'comparisons': [{'kind': 'source', 'id': 's1', 'ratio': 0.12, 'passed': False}],
                'matches': [
                    {'kind': 'source', 'id': 's1', 'location': 'content.0.paragraphs.0', 'endLocation': 'content.0.paragraphs.0', 'text': 'a b c d e f g h'},
                    {'kind': 'source', 'id': 's1', 'location': 'content.2.paragraphs.1', 'endLocation': 'content.2.paragraphs.1', 'text': 'i j k l m n o p'},
                    {'kind': 'source', 'id': 's1', 'location': 'content.3.paragraphs.0', 'endLocation': 'content.3.paragraphs.0', 'text': 'q r s t u v w x'},
                ],
            },
        },
    }
    dirty = repair_sections(article)
    assert dirty == {'sec-1', 'sec-3'}


def test_verification_cache_survives_unrelated_brand_metadata_changes():
    from backend.agent.content import begin
    from backend.domains.editorial.verification_cache import remember

    article = {
        'id': 'art-recheck-fast',
        'title': 'Pha cà phê phin buổi sáng',
        'model': 'solar-pro4',
        'brandSnapshot': {'name': 'Cà Phê', 'voice': 'Nhẹ nhàng', 'description': 'Cà phê phin rang mộc.', 'products': []},
        'targetPrompts': [{'id': 'p1', 'text': 'Pha cà phê phin thế nào?'}],
        'excerpt': 'Pha cà phê phin bằng nước nóng.',
        'content': [{'id': 'sec-1', 'heading': 'Cách pha', 'level': 2, 'paragraphs': ['Tráng phin bằng nước nóng trước khi pha.']}],
        'evidenceSources': [{'id': 's1', 'snapshotId': 'snap1', 'chunks': [{'id': 'c1', 'sourceId': 's1', 'quote': 'Tráng phin bằng nước nóng.', 'security': {'suspicious': False}}]}],
        'citations': [],
        'claims': [],
        'contentVersion': 1,
        'trace': [],
    }
    r1 = begin(article)
    u0 = r1['units'][0]
    c0 = {'id': 'cl-0', 'unitId': u0['id'], 'text': u0['text'], 'checked': True, 'verdict': 'supported',
          'evidenceIds': ['c1'], 'evidence': [{'id': 'c1'}], 'explanation': 'OK'}
    r1['classifications'][u0['id']] = {'kind': 'claim', 'claimIds': ['cl-0']}
    r1['claims'] = [c0]
    article['claims'] = [c0]
    remember(article, r1)

    # Updating unrelated brand metadata (voice, schemaProfile) must NOT bust cache on recheck
    article['brandSnapshot']['voice'] = 'Thân thiện hơn'
    article['brandSnapshot']['schemaProfile'] = {'author': {'@type': 'Person', 'name': 'Biên tập'}}
    r2 = begin(article)
    assert r2['reuse']['units'] == 1
    assert r2['reuse']['checkedClaims'] == 1

    # Changing actual brand description MUST invalidate
    article['brandSnapshot']['description'] = 'Mô tả thương hiệu mới.'
    r3 = begin(article)
    assert r3['reuse']['units'] == 0


def test_expand_sections_swaps_inverted_two_row_table():
    from backend.agent.writer_contracts import expand_sections

    sections = [{'id': 'sec-t', 'level': 2, 'format': 'table', 'target_prompt_ids': ['p1']}]
    value = {
        'sections': {
            'sec-t': {
                'heading': 'Bảng gợi ý',
                'answer_first': {'text': 'Bảng tóm tắt các gợi ý pha cà phê phin.', 'citations': []},
                'paragraphs': [],
                'list': [],
                'table': [
                    [
                        {'text': 'Thời điểm giữa buổi sáng thường được gợi ý sau bữa ăn.', 'citations': [{'sourceId': 's1', 'chunkId': 'c1'}]},
                        {'text': 'Tráng phin bằng nước nóng trước khi pha để giữ nhiệt.', 'citations': [{'sourceId': 's1', 'chunkId': 'c1'}]},
                    ],
                    [
                        {'text': 'Gợi ý thời điểm', 'citations': []},
                        {'text': 'Cách giữ ấm', 'citations': []},
                    ],
                ],
            }
        }
    }
    expanded = expand_sections(value, sections)
    assert [cell['text'] for cell in expanded[0]['table'][0]] == ['Gợi ý thời điểm', 'Cách giữ ấm']
    assert 'giữa buổi sáng' in expanded[0]['table'][1][0]['text']
