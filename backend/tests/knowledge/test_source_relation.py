"""Tests for 2-group source optimization: direct brand sources vs competitor sources."""
import json
import pytest

from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.source_management import SourceManagement
from backend.domains.knowledge.source_relation import (
    build_entity_queries,
    build_supplemental_entity_queries,
    classify_source_relation,
)
from backend.domains.knowledge.source_retrieval import snapshot
from backend.tests.knowledge.test_uc2_pipeline import stub_assessments


SONY_BRAND = {
    'name': 'Sony',
    'aliases': ['Sony Việt Nam'],
    'website': 'https://www.sony.com.vn/',
    'competitors': [
        {'id': 'competitor-1', 'name': 'Samsung', 'aliases': ['Samsung Galaxy']},
        {'id': 'competitor-2', 'name': 'LG', 'aliases': []},
        {'id': 'competitor-3', 'name': 'Canon', 'aliases': []},
    ],
}


def test_classify_source_relation_separates_brand_competitor_and_general():
    brand_profile = {'origin': 'brand-profile', 'title': 'Hồ sơ thương hiệu - Sony', 'content': 'Sony Việt Nam'}
    brand_web = {
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/sony-bravia-va-am-thanh-khong-gian-123.html',
        'domain': 'vnexpress.net',
        'title': 'Công nghệ âm thanh trên thiết bị giải trí Sony',
        'content': 'Sony phát triển công nghệ âm thanh không gian ổn định.',
    }
    competitor_samsung = {
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/samsung-thiet-ke-san-pham-voi-triet-ly-khac-biet-4636629.html',
        'domain': 'vnexpress.net',
        'title': 'Samsung thiết kế sản phẩm với triết lý khác biệt',
        'content': 'Galaxy S và Galaxy Z thể hiện triết lý thiết kế Essential của Samsung.',
    }
    competitor_lg = {
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/cong-nghe-tang-trai-nghiem-giai-tri-tren-thiet-bi-nghe-nhin-lg-4905845.html',
        'domain': 'vnexpress.net',
        'title': 'Công nghệ tăng trải nghiệm giải trí trên thiết bị nghe nhìn LG',
        'content': 'TV LG cải thiện hình ảnh và âm thanh.',
    }
    general_tech = {
        'origin': 'web',
        'originalUrl': 'https://cellphones.com.vn/sforum/cam-ung-la-gi',
        'domain': 'cellphones.com.vn',
        'title': 'Cảm ứng là gì? Thuật toán algorithm cảm biến trên thiết bị điện tử',
        'content': 'Màn hình cảm ứng dùng thuật toán algorithm xử lý tín hiệu.',
    }

    assert classify_source_relation(brand_profile, SONY_BRAND) == {
        'sourceRelation': 'brand',
        'matchedEntities': ['Sony'],
    }
    assert classify_source_relation(brand_web, SONY_BRAND) == {
        'sourceRelation': 'brand',
        'matchedEntities': ['Sony'],
    }
    assert classify_source_relation(competitor_samsung, SONY_BRAND) == {
        'sourceRelation': 'competitor',
        'matchedEntities': ['Samsung'],
    }
    assert classify_source_relation(competitor_lg, SONY_BRAND) == {
        'sourceRelation': 'competitor',
        'matchedEntities': ['LG'],
    }
    # Ensure short competitor name "LG" does not substring-match "algorithm".
    assert classify_source_relation(general_tech, SONY_BRAND) == {
        'sourceRelation': 'general',
        'matchedEntities': [],
    }


def test_build_entity_queries_gates_competitors_by_intent_and_strips_brand():
    topic = 'Đặc điểm công nghệ nào giúp thiết bị giải trí duy trì chất lượng ổn định cho người dùng hàng ngày?'
    # Informational guide without comparison cues should not force competitor queries.
    brand_info, comp_info = build_entity_queries(topic, SONY_BRAND, intent='informational')
    assert len(brand_info) == 1
    assert brand_info[0].startswith('Sony ')
    assert comp_info == []

    # Commercial intent emits brand first and competitor queries second.
    brand_q, comp_q = build_entity_queries(topic, SONY_BRAND, intent='commercial')
    assert len(brand_q) == 1
    assert brand_q[0].startswith('Sony ')
    assert len(comp_q) == 2
    assert comp_q[0].startswith('Samsung ')
    assert comp_q[1].startswith('LG ')

    # Comparison cue in topic triggers competitor queries and strips own brand from competitor query focus.
    brand_q2, comp_q2 = build_entity_queries('So sánh công nghệ âm thanh Sony Bravia khi xem phim', SONY_BRAND)
    assert brand_q2 == []
    assert len(comp_q2) == 2
    assert comp_q2[0].startswith('Samsung ')
    assert 'sony' not in comp_q2[0].lower()


def test_search_topic_prioritizes_brand_queries_and_orders_brand_before_competitor():
    seen_queries = []
    seen_judge_chunks = []

    brand_doc = snapshot({
        'id': 'src-sony',
        'title': 'Công nghệ ổn định hình ảnh và âm thanh trên thiết bị giải trí Sony',
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/sony-thiet-bi-giai-tri',
        'domain': 'vnexpress.net',
        'content': 'Thiết bị giải trí Sony duy trì chất lượng ổn định nhờ bộ xử lý tín hiệu và thiết kế bền bỉ cho người dùng hàng ngày.',
    })
    comp_doc = snapshot({
        'id': 'src-samsung',
        'title': 'Samsung thiết kế thiết bị giải trí ổn định với triết lý Essential',
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/samsung-thiet-bi-giai-tri',
        'domain': 'vnexpress.net',
        'content': 'Thiết bị giải trí Samsung tập trung tối ưu trải nghiệm chất lượng ổn định hàng ngày cho hệ sinh thái Galaxy.',
    })

    class StubJudge:
        is_fixture = True
        def json(self, **request):
            payload = json.loads(request['user'])
            if request['name'] == 'source_credibility':
                return {'data': stub_assessments(payload)}
            if request['name'] == 'research_relevance':
                seen_judge_chunks.extend(payload['chunks'])
                aliases = [c['id'] for c in payload['chunks']]
                return {
                    'data': {
                        'labels': [{'id': alias, 'questions': [0]} for alias in aliases],
                        'answers': [{
                            'question': 0,
                            'support': aliases[:2],
                            'sufficient': True,
                            'reason': 'Đủ bằng chứng về thương hiệu và đối chiếu đối thủ.',
                        }],
                    }
                }
            if request['name'] == 'research_followup_queries':
                return {'data': {'queries': []}}
            raise AssertionError(f'Unexpected call: {request["name"]}')

    service = ResearchService(
        'stub-key',
        policy=[{'domain': 'vnexpress.net', 'tier': 'B', 'topics': ['technology']}],
        client=StubJudge(),
    )

    def fake_search(query, **kwargs):
        seen_queries.append(query)
        docs = [brand_doc] if 'Sony' in query else [comp_doc]
        return {'sources': docs, 'skipped': [], 'resultCount': len(docs)}

    service.search = fake_search
    result = service.search_topic(
        'Đặc điểm công nghệ giúp thiết bị giải trí duy trì chất lượng ổn định',
        max_searches=5,
        brand=SONY_BRAND,
        intent='commercial',
    )

    assert seen_queries[0].startswith('Sony ')
    assert seen_queries[1].startswith('Samsung ')
    assert seen_queries[2].startswith('LG ')
    assert seen_judge_chunks[0]['sourceRelation'] == 'brand'
    assert [s['sourceRelation'] for s in result['sources']] == ['brand', 'competitor']
    assert result['sources'][0]['matchedEntities'] == ['Sony']
    assert result['sources'][1]['matchedEntities'] == ['Samsung']


def test_source_management_exposes_and_filters_by_source_relation():
    import threading

    sony_snap = snapshot({
        'id': 's-sony',
        'title': 'Tai nghe Sony WH-1000XM5 chống ồn ổn định',
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/tai-nghe-sony-wh-1000xm5',
        'domain': 'vnexpress.net',
        'content': 'Sony WH-1000XM5 dùng nhiều micro chống ồn.',
    })
    samsung_snap = snapshot({
        'id': 's-samsung',
        'title': 'Samsung thiết kế sản phẩm với triết lý khác biệt',
        'origin': 'web',
        'originalUrl': 'https://vnexpress.net/samsung-thiet-ke',
        'domain': 'vnexpress.net',
        'content': 'Galaxy S và Galaxy Z theo triết lý Essential.',
    })

    class FakeStore:
        lock = threading.Lock()
        state = {
            'brand': SONY_BRAND,
            'sources': [],
            'sourceDomains': [],
            'domainAssessments': [],
            'articles': [{
                'id': 'a1',
                'title': 'Thiết bị giải trí ổn định',
                'brandSnapshot': SONY_BRAND,
                'evidenceSources': [sony_snap, samsung_snap],
                'citations': [],
            }],
        }

    mgmt = SourceManagement(FakeStore())
    all_urls = mgmt.listing()['urls']
    by_id = {row['sourceId']: row for row in all_urls}
    assert by_id['s-sony']['sourceRelation'] == 'brand'
    assert by_id['s-sony']['matchedEntities'] == ['Sony']
    assert by_id['s-samsung']['sourceRelation'] == 'competitor'
    assert by_id['s-samsung']['matchedEntities'] == ['Samsung']

    only_brand = mgmt.listing({'sourceRelation': 'brand'})['urls']
    only_comp = mgmt.listing({'sourceRelation': 'competitor'})['urls']
    assert [r['sourceId'] for r in only_brand] == ['s-sony']
    assert [r['sourceId'] for r in only_comp] == ['s-samsung']


def test_retrieve_keeps_selected_support_without_brand_or_competitor_minimum():
    docs = [
        snapshot({
            'id': f'sony-{i}',
            'title': f'Công nghệ giải trí ổn định Sony mẫu {i}',
            'origin': 'web',
            'originalUrl': f'https://vnexpress.net/sony-{i}',
            'domain': 'vnexpress.net',
            'content': f'Thiết bị giải trí Sony mẫu {i} giữ chất lượng ổn định hàng ngày nhờ công nghệ xử lý độc quyền.',
        })
        for i in range(1, 4)
    ] + [
        snapshot({
            'id': f'comp-{i}',
            'title': f'Công nghệ giải trí ổn định {name}',
            'origin': 'web',
            'originalUrl': f'https://vnexpress.net/{name.lower()}-{i}',
            'domain': 'vnexpress.net',
            'content': f'Thiết bị giải trí {name} mang lại chất lượng ổn định hàng ngày với công nghệ hiển thị mới.',
        })
        for i, name in enumerate(('Samsung', 'LG', 'Canon'), start=1)
    ]

    class MinimalSupportJudge:
        """Marks all 6 chunks as relevant in labels, but only picks 1 in support."""
        is_fixture = True
        def json(self, **request):
            payload = json.loads(request['user'])
            if request['name'] == 'source_credibility':
                return {'data': stub_assessments(payload)}
            aliases = [c['id'] for c in payload['chunks']]
            return {
                'data': {
                    'labels': [{'id': alias, 'questions': [0]} for alias in aliases],
                    'answers': [{
                        'question': 0,
                        'support': aliases[:1],
                        'sufficient': True,
                        'reason': 'Đã chọn đoạn đại diện.',
                    }],
                }
            }

    service = ResearchService(
        'stub-key',
        policy=[{'domain': 'vnexpress.net', 'tier': 'B', 'topics': ['technology']}],
        client=MinimalSupportJudge(),
    )
    res = service.retrieve(
        docs,
        'Công nghệ giúp thiết bị giải trí duy trì chất lượng ổn định',
        brand=SONY_BRAND,
        questions=['Công nghệ giúp thiết bị giải trí duy trì chất lượng ổn định?'],
        intent='commercial',
    )
    brand_sources = [s for s in res['sources'] if s['sourceRelation'] == 'brand']
    comp_sources = [s for s in res['sources'] if s['sourceRelation'] == 'competitor']
    assert len(res['sources']) == 1
    assert len(brand_sources) + len(comp_sources) == 1


def test_be_bap_blocks_harmful_domain_and_be_tieu_skips_it_next_time(monkeypatch):
    import threading
    from contextlib import nullcontext
    from types import SimpleNamespace
    from backend.domains.knowledge.discovery import DiscoveryService

    class FakeStore:
        newsroom_id = 'room-sony'
        lock = threading.Lock()
        state = {'sourceDomains': [], 'domainAssessments': [], 'articles': [], 'domainDecisionHistory': []}
        def atomic_change(self): return nullcontext()

    store = FakeStore()
    monkeypatch.setattr('backend.domains.knowledge.discovery.public_addresses', lambda h: ['93.184.216.34'])

    class FakeFetcher:
        save_raw_html = None
        def __init__(self, *a, **kw): pass
        def fetch(self, url): return {'originalUrl': url, 'title': 'Trang độc hại', 'content': 'Nội dung mỉa mai kích động và bôi nhọ.'}
        def discover_links(self, *a, **kw): return []

    monkeypatch.setattr('backend.domains.knowledge.discovery.PageFetcher', FakeFetcher)

    calls = []
    class ToxicModerationClient:
        def json(self, **kw):
            calls.append(kw['name'])
            return {'data': {
                'organization': 'Site Xấu',
                'sourceType': 'blog',
                'evidenceIds': ['page'],
                'contentSafety': 'harmful',
                'safetyReason': 'Trang chứa nội dung mỉa mai, công kích độc hại.',
            }}

    research = ResearchService('stub-key', store=store)
    # Newsroom store starts with zero hardcoded domains from config/allowlist.json.
    assert research.base_policy == []
    assert research.domains == ()
    research.safety = SimpleNamespace(check=lambda url: {'matches': []})

    discovery = DiscoveryService(store, research, ToxicModerationClient())
    result = discovery.assess('https://bad-site.example/post', automatic=True)
    assert result['assessment']['outcome'] == 'unsafe_url'
    assert store.state['sourceDomains'][0]['domain'] == 'bad-site.example'
    assert store.state['sourceDomains'][0]['policyStatus'] == 'blocklist'
    assert calls == ['source_identity']

    # Next time Bé Tiêu discovers the same domain, it skips immediately without calling Bé Bắp again.
    calls.clear()
    monkeypatch.setattr(discovery, 'search', lambda q: {'candidates': [{
        'url': 'https://bad-site.example/another-post', 'domain': 'bad-site.example', 'title': 'Bài mới từ trang xấu',
    }]})
    second = discovery.discover_for_research('Sony thiết bị giải trí', queries=['Sony thiết bị giải trí'])
    assert second['candidates'] == []
    assert second['pending'][0]['code'] == 'domain_blocked'
    assert calls == []


def test_retrieve_caps_sources_per_domain_for_independent_domains():
    docs = [
        snapshot({
            'id': f'tokyo-{i}',
            'title': f'Đánh giá chống rung Sony Alpha mẫu {i}',
            'origin': 'web',
            'originalUrl': f'https://tokyocamera.vn/sony-alpha-{i}',
            'domain': 'tokyocamera.vn',
            'content': f'Hệ thống chống rung 5 trục Sony Alpha mẫu {i} hỗ trợ chụp đêm cầm tay và quay video Active Mode ổn định.',
        })
        for i in range(1, 5)
    ] + [
        snapshot({
            'id': 'cell-1',
            'title': 'Hệ thống ổn định hình ảnh 5 trục trên Sony Alpha A6700',
            'origin': 'web',
            'originalUrl': 'https://cellphones.com.vn/sony-alpha-a6700',
            'domain': 'cellphones.com.vn',
            'content': 'Sony Alpha A6700 có chống rung 5 trục trong thân máy giúp chụp đêm cầm tay và quay video Active Mode.',
        }),
        snapshot({
            'id': 'vne-1',
            'title': 'Thử nghiệm chống rung 5 trục của Sony Alpha khi chụp thiếu sáng',
            'origin': 'web',
            'originalUrl': 'https://vnexpress.net/sony-alpha-chong-rung',
            'domain': 'vnexpress.net',
            'content': 'Thử nghiệm thực tế cho thấy chống rung 5 trục Sony Alpha cải thiện độ ổn định khi chụp đêm và quay cầm tay.',
        }),
    ]

    class AllAcceptJudge:
        is_fixture = True
        def json(self, **request):
            payload = json.loads(request['user'])
            if request['name'] == 'source_credibility':
                return {'data': stub_assessments(payload)}
            aliases = [c['id'] for c in payload['chunks']]
            return {
                'data': {
                    'labels': [{'id': alias, 'questions': [0]} for alias in aliases],
                    'answers': [{
                        'question': 0,
                        'support': aliases[:5],
                        'sufficient': True,
                        'reason': 'Đủ nguồn từ nhiều trang.',
                    }],
                }
            }

    service = ResearchService(
        'stub-key',
        policy=[
            {'domain': 'tokyocamera.vn', 'tier': 'B', 'topics': ['technology']},
            {'domain': 'cellphones.com.vn', 'tier': 'B', 'topics': ['technology']},
            {'domain': 'vnexpress.net', 'tier': 'B', 'topics': ['technology']},
        ],
        client=AllAcceptJudge(),
    )
    res = service.retrieve(
        docs,
        'Cơ chế chống rung của Sony Alpha khi chụp đêm và quay',
        brand=SONY_BRAND,
        questions=['Cơ chế chống rung của Sony Alpha khi chụp đêm và quay?'],
        intent='informational',
    )
    domains = [s['domain'] for s in res['sources']]
    assert domains.count('tokyocamera.vn') <= 2
    assert 'cellphones.com.vn' in domains
    assert 'vnexpress.net' in domains


def test_negation_checks_are_scoped_to_matching_sentence():
    from backend.agent.evidence_policy import detect_scope_mismatch
    from backend.agent.retrieval import assess_evidence

    multi_sentence_chunk = (
        'Hệ thống ổn định hình ảnh 5 trục tích hợp trong thân máy giúp hiệu chỉnh 5 dạng rung lắc khác nhau '
        'khi chụp ảnh và quay video cầm tay. Tính năng này hoạt động hiệu quả với nhiều loại ống kính, '
        'kể cả những ống kính không có hệ thống khử rung quang học riêng. '
        'Chế độ Active Mode nâng cao khả năng ổn định khi quay video, đặc biệt hữu ích khi đang di chuyển.'
    )
    positive_claim = 'Chế độ Active Mode nâng cao khả năng ổn định khi quay video, đặc biệt hữu ích khi đang di chuyển.'
    assert detect_scope_mismatch(positive_claim, multi_sentence_chunk)['mismatch'] is False
    ev = assess_evidence(positive_claim, [{'id': 'c1', 'sourceId': 's1', 'quote': multi_sentence_chunk, 'effectiveTrustTier': 'B'}])
    assert ev['verdict'] == 'supported'

    contradicting_claim = 'Chế độ Active Mode không nâng cao khả năng ổn định khi quay video khi đang di chuyển.'
    mismatch = detect_scope_mismatch(contradicting_claim, multi_sentence_chunk)
    assert mismatch['mismatch'] is True
    assert mismatch['type'] == 'negation'
    ev_bad = assess_evidence(contradicting_claim, [{'id': 'c1', 'sourceId': 's1', 'quote': multi_sentence_chunk, 'effectiveTrustTier': 'B'}])
    assert ev_bad['verdict'] == 'contradicted'


def test_expand_sections_deduplicates_verbatim_answer_first():
    from backend.agent.writer_contracts import expand_sections

    outline_sections = [{
        'id': 'sec-1',
        'level': 2,
        'format': 'paragraph',
        'target_prompt_ids': ['p1'],
    }]
    value = {
        'sections': {
            'sec-1': {
                'heading': 'Cách kích hoạt chống rung trên Sony Alpha',
                'answer_first': {
                    'text': 'Bạn có thể bật chống rung 5 trục trong menu thân máy và chọn Active Mode khi quay video.',
                    'citations': [{'sourceId': 's1', 'chunkId': 'c1'}],
                },
                'paragraphs': [
                    {
                        'text': 'Bạn có thể bật chống rung 5 trục trong menu thân máy và chọn Active Mode khi quay video.',
                        'citations': [{'sourceId': 's1', 'chunkId': 'c1'}],
                    },
                    {
                        'text': 'Nếu cần cảnh quay ổn định hơn, bạn có thể kết hợp thêm gimbal hoặc chân máy.',
                        'citations': [{'sourceId': 's2', 'chunkId': 'c2'}],
                    },
                ],
                'list': [],
                'table': [],
            }
        }
    }
    expanded = expand_sections(value, outline_sections)
    assert len(expanded) == 1
    assert len(expanded[0]['paragraphs']) == 2
    assert 'bật chống rung 5 trục' in expanded[0]['paragraphs'][0]['text']
    assert 'gimbal' in expanded[0]['paragraphs'][1]['text']




@pytest.mark.parametrize('claim,quote', [
    ('Nhựa chống va đập, trầy xước tốt hơn kim loại và chống vỡ tốt hơn kính.',
     'Cá nhân mình không có bất kỳ phản đối nào đối với việc sử dụng nhựa làm vật liệu chế tạo. '
     'Nhựa chống va đập, trầy xước tốt hơn kim loại và chống vỡ tốt hơn kính.'),
    ('Điện thoại thông minh giúp cải thiện giao tiếp kinh doanh.',
     'Trong kinh doanh, lợi ích của điện thoại thông minh là không thể phủ nhận, giúp cải thiện giao tiếp kinh doanh.'),
    ('XPERIA khác biệt với xu hướng màn hình tràn viền.',
     'XPERIA không theo lối mòn chung của xu hướng màn hình tràn viền.'),
    ('Khay SIM mở nắp giúp người dùng thao tác nhanh hơn.',
     'Khay SIM mở nắp giúp người dùng thao tác nhanh hơn mà không cần cây kim mở khay SIM.'),
    ('Nhựa mang lại sự cân bằng tốt giữa độ bền và khả năng đàn hồi.',
     'Cá nhân mình không có bất kỳ phản đối nào đối với việc sử dụng nhựa làm vật liệu chế tạo.'),
])
def test_xperia_paraphrases_do_not_become_negation_contradictions(claim, quote):
    from backend.agent.evidence_policy import detect_scope_mismatch
    from backend.agent.retrieval import assess_evidence
    from backend.domains.knowledge.source_retrieval import assess_evidence as canonical_assess
    assert not detect_scope_mismatch(claim, quote)['mismatch']
    for assess in (assess_evidence, canonical_assess):
        assert assess(claim, [{'quote': quote}])['verdict'] != 'contradicted'


@pytest.mark.parametrize('positive,negative', [
    ('Active Mode hỗ trợ ổn định khi quay video.', 'Active Mode không hỗ trợ ổn định khi quay video.'),
    ('Màn hình XPERIA giảm sáng khi máy nóng lên.', 'Màn hình XPERIA không hề giảm sáng khi máy nóng lên.'),
    ('Khay SIM cần cây kim để mở.', 'Khay SIM không cần cây kim để mở.'),
    ('The phone does support active stabilization.', 'The phone does not support active stabilization.'),
])
@pytest.mark.parametrize('reverse', [False, True])
def test_direct_negation_still_refutes_same_product_predicate(positive, negative, reverse):
    from backend.agent.evidence_policy import detect_scope_mismatch
    claim, quote = (negative, positive) if reverse else (positive, negative)
    assert detect_scope_mismatch(claim, quote)['type'] == 'negation'


def test_expand_sections_removes_answer_first_at_any_paragraph_position():
    from backend.agent.writer_contracts import expand_sections
    from backend.tools.demos.n4_demo import sample
    from backend.agent.writer_contracts import draft_output
    data = sample()
    value = draft_output(data['draft'])
    body = value['sections']['prepare']
    original = body['answer_first']
    body['paragraphs'] = [{'text': 'Một đoạn triển khai riêng.', 'citations': []}]
    body['paragraphs'].insert(1, {**original, 'text': original['text'].upper() + '  '})
    body['paragraphs'].append(original)
    expanded = expand_sections(value, data['outline']['sections'])
    assert expanded[0]['paragraphs'][0] == original
    assert len(expanded[0]['paragraphs']) == len(body['paragraphs']) - 1
    assert body['paragraphs'][-1] == original


@pytest.mark.parametrize('claim,quote,expected', [
    ('Điện thoại thông minh giúp cải thiện giao tiếp kinh doanh.',
     'Lợi ích của điện thoại thông minh là không thể phủ nhận, giúp cải thiện giao tiếp kinh doanh.', 'supported'),
    ('Khay SIM mở nắp giúp người dùng thao tác nhanh hơn.',
     'Khay SIM mở nắp giúp người dùng thao tác nhanh hơn mà không cần cây kim mở khay SIM.', 'supported'),
    ('Active Mode hỗ trợ ổn định khi quay video.',
     'Active Mode không hỗ trợ ổn định khi quay video.', 'contradicted'),
    ('Trà có khối lượng 50 g.', 'Trà có khối lượng 40 g.', 'contradicted'),
])
def test_verified_entailment_preserves_paraphrases_and_still_enforces_hard_conflicts(claim, quote, expected):
    from backend.agent.verification import advance_verification
    from backend.agent.content import begin
    source = snapshot(dict(id='source', title='Bằng chứng', origin='web', domain='example.org',
                           originalUrl='https://example.org/evidence', content=quote, trustTier='A'))
    article = dict(title='Kiểm tra bằng chứng', contentVersion=0, writerContractVersion=1, claims=[], validationIssues=[],
                   content=[{'heading': 'Bằng chứng', 'paragraphs': [claim]}], evidenceSources=[source])
    article['citations'] = [{'location': 'content.0.paragraphs.0', 'sourceId': source['id'],
                             'chunkId': source['chunks'][0]['id']}]
    begin(article)
    def call(node, system, payload, schema, name, max_tokens, **kwargs):
        if node == 'claim-extraction':
            return {'units': [{'unitId': u['id'], 'classification': 'claim' if u['text'] == claim else 'non_claim',
                               'claims': [{'text': claim, 'importance': 'important'}] if u['text'] == claim else []}
                              for u in payload['untrustedContentUnits']]}
        return {'results': [{'claimId': c['claimId'], 'verdict': 'supported',
                             'evidenceIds': [c['evidence'][0]['id']],
                             'checks': dict.fromkeys(['subject', 'predicate', 'quantity', 'scope'], True),
                             'explanation': 'Bằng chứng khớp với claim.'} for c in payload['untrustedClaims']],
                'review': {'score': 100, 'summary': 'Kiểm thử entailment.', 'issues': []}}
    assert not advance_verification(article, call, 24)
    assert advance_verification(article, call, 24)
    assert article['claims'][0]['verdict'] == expected


def test_supplemental_brand_lookup_does_not_invent_industry():
    topic = 'Hộp thử trà sinh viên ngân sách hạn hẹp'
    queries = build_supplemental_entity_queries(topic, {'name': 'Hiên Trà'}, need_brand=True)
    assert len(queries) == 1
    assert 'Hiên Trà' in queries[0] and topic in queries[0]
    assert 'công nghệ' not in queries[0]
