"""Offline product-profile policy tests. No web research or real model."""
import copy

import pytest

from backend.agent.brand_evidence import LABEL, brand_chunks
from backend.agent.content import reasons
from backend.agent.evidence_assessment import assess_claim
from backend.agent.verification import advance_verification
from backend.tests.agent.test_supplemental_research import article, chunks, output, source


DESCRIPTION = ('Mầm Ban Công bán bộ trồng rau gồm chậu tự tưới, giá thể xơ dừa trộn sẵn '
               'và hạt giống rau ăn lá ngắn ngày. Mỗi bộ có lịch chăm theo tuần.')
STATEMENT = ('Bộ trồng của Mầm Ban Công gồm chậu tự tưới, giá thể xơ dừa trộn sẵn '
             'và hạt giống rau ăn lá ngắn ngày, kèm lịch chăm theo tuần.')


def draft(text):
    a = article()
    a.update(engine='ai', validationIssues=[], writerContractVersion=1,
             brandSnapshot={'name': 'Mầm Ban Công', 'description': DESCRIPTION, 'products': []},
             content=[{'heading': 'Bộ trồng', 'paragraphs': [text]}])
    return a


def test_profile_reaches_verification_and_approval_with_visible_provenance():
    a = draft(STATEMENT)
    original_pool = copy.deepcopy(a['evidenceSources'])

    def stub(node, system, data, *args, **kwargs):
        if node == 'claim-extraction':
            return {'units': [{'unitId': u['id'], 'classification': 'claim' if u['text'] == STATEMENT else 'non_claim',
                               'claims': [{'text': STATEMENT, 'importance': 'important'}] if u['text'] == STATEMENT else []}
                              for u in data['untrustedContentUnits']]}
        c, = data['untrustedClaims']
        p, = [e for e in c['evidence'] if 'profileField' in e]
        return {'results': [{**output([p]), 'claimId': c['claimId']}], 'review': {'score': 100}}

    while not advance_verification(a, stub, float('inf')):
        pass
    claim, = a['claims']
    assert claim['verdict'] == 'supported' and claim['explanation'].startswith(LABEL)
    assert claim['quote'] == DESCRIPTION and claim['evidenceAssessment']['items'][0]['tier'] is None
    assert a['evidenceSources'] == original_pool and reasons(a) == []
    a['brandSnapshot']['description'] = 'Nội dung khác.'
    assert reasons(a)


@pytest.mark.parametrize('text', [
    'Bộ trồng của Mầm Ban Công gồm 3 chậu tự tưới.',
    'Bộ trồng của Mầm Ban Công gồm ba chậu tự tưới.',
    'Bộ trồng của Mầm Ban Công giúp giữ ẩm tốt hơn.',
    'Bộ trồng của Mầm Ban Công gồm chậu tự tưới và giúp giữ ẩm tốt hơn.',
    'Bộ trồng của Mầm Ban Công có khả năng giữ ẩm.',
    'Bộ trồng của Mầm Ban Công gồm bình phun sương.',
    'Bộ trồng của nhãn khác gồm chậu tự tưới.',
    'Tránh tưới giữa trưa khi nắng gắt.',
])
def test_profile_cannot_entail_other_claims_even_if_model_says_yes(text):
    a = draft(text)
    bank = brand_chunks(a)
    result = assess_claim({'text': text}, output(bank), bank, article=a)
    assert result['verdict'] == 'unverifiable'
    assert not result['evidenceIds']


def test_brand_profile_does_not_override_web_refutation():
    a = draft(STATEMENT)
    bank = brand_chunks(a) + chunks(source('r', 'Bộ trồng của Mầm Ban Công không có lịch chăm theo tuần.'))
    result = assess_claim({'text': STATEMENT}, output(bank, ['entails', 'refutes']), bank, article=a)
    assert result['abstainReason'] == 'evidence_conflict'


def test_named_product_uses_only_its_own_detail():
    a = draft('')
    a['brandSnapshot']['products'] = [{'name': 'Bộ mini', 'detail': 'Hộp giấy gồm chậu đất nung.'}]
    p = brand_chunks(a)[1]
    result = lambda text: assess_claim({'text': text}, output([p]), [p], article=a)['verdict']
    assert result('Bộ mini gồm chậu đất nung.') == 'supported'
    assert result('Bộ lớn của Mầm Ban Công gồm chậu đất nung.') != 'supported'


def test_brand_website_backs_signature_numeric_specs_but_blocks_health_claims():
    a = draft('')
    a['brandSnapshot'] = {
        'name': 'Hiên Trà',
        'website': 'https://hientrablog.wordpress.com/',
        'description': 'Bộ sưu tập gồm 12 lựa chọn từ trà hoa, lá, vị ấm và rang, trái cây đến hộp thử và bộ pha.',
        'products': [],
    }
    web_chunk = {
        'id': 'c-brand-web',
        'sourceId': 's-brand-web',
        'snapshotId': 'snap-brand-web',
        'domain': 'hientrablog.wordpress.com',
        'origin': 'web',
        'trustTier': 'C',
        'quote': 'Hộp thử trà 12 vị của Hiên Trà chia thành ba nhóm hoa, lá và vị ấm. Hộp thử trà 12 vị giúp chữa mất ngủ.',
        'security': {'suspicious': False},
    }
    a['citations'] = [{'sourceId': 's-brand-web', 'chunkId': 'c-brand-web', 'location': 'content.0.paragraphs.0'}]

    sig_claim = {'text': 'Hộp thử trà 12 vị của Hiên Trà chia thành ba nhóm hoa, lá và vị ấm.', 'location': {'path': 'content.0.paragraphs.0.sentence.0'}}
    res_ok = assess_claim(sig_claim, output([web_chunk]), [web_chunk], article=a)
    assert res_ok['verdict'] == 'supported'
    assert 'website chính thức' in res_ok['explanation']

    health_claim = {'text': 'Hộp thử trà 12 vị giúp chữa mất ngủ.', 'location': {'path': 'content.0.paragraphs.0.sentence.1'}}
    res_block = assess_claim(health_claim, output([web_chunk]), [web_chunk], article=a)
    assert res_block['verdict'] == 'unverifiable'
    assert res_block['abstainReason'] == 'tier_insufficient'


def test_table_label_cells_and_everyday_advice_are_not_hard_claims():
    from backend.agent.verification import is_table_label
    from backend.agent.supervisor import _DETERMINISTIC_OBVIOUS_PATTERNS as patterns

    unit = lambda path, text: {'category': 'table', 'path': path, 'text': text}
    assert is_table_label(unit('content.2.table.1.0', 'Nhóm trà hoa'))
    assert is_table_label(unit('content.2.table.0.1', 'Cách pha'))
    assert not is_table_label(unit('content.2.table.2.1', 'Thường thử sau các mẫu nhẹ để dễ cảm nhận sự chuyển biến của vị.'))
    assert not is_table_label(unit('content.2.table.1.0', 'Trà 40 g'))

    advice = [
        'Bảo quản trà và trái cây khô nơi khô ráo, tránh ánh nắng trực tiếp.',
        'Nên bảo quản trà và trái cây khô trong hũ kín, tránh độ ẩm.',
        'Thưởng thức nguyên tách khi còn nóng.',
        'Nếu bạn thích hương thơm rõ hơn, trà hoa có hương nhẹ cũng là một lựa chọn.',
    ]
    for text in advice:
        assert any(p.search(text) for p, _ in patterns), text
    assert not any(p.search('Trà xanh bảo quản được 12 tháng, giúp chữa mất ngủ.') for p, _ in patterns)


def test_question_and_faq_intro_with_number_are_not_forced_into_claims():
    a = article()
    a.update(
        engine='ai',
        validationIssues=[],
        writerContractVersion=1,
        title='Hộp thử trà 12 vị sắp xếp hoa lá vị ấm thế nào?',
        excerpt='',
        content=[
            {'id': 'sec-1', 'heading': 'Hộp thử trà 12 vị sắp xếp thế nào?', 'level': 2,
             'paragraphs': ['Trà hoa nhẹ dễ uống.'], 'list': [], 'table': []},
            {'id': 'faq-intro', 'heading': 'Câu hỏi thường gặp', 'level': 2,
             'paragraphs': ['Dưới đây là một số câu hỏi thường gặp về hộp thử trà 12 vị.'], 'list': [], 'table': []},
        ],
    )

    def stub(node, system, data, *args, **kwargs):
        if node == 'claim-extraction':
            return {
                'units': [
                    {'unitId': u['id'], 'classification': 'non_claim', 'claims': []}
                    for u in data['untrustedContentUnits']
                ]
            }
        raise AssertionError('No claims should need checking when all numeric wrappers are non_claim')

    assert advance_verification(a, stub, float('inf')) is False
    assert a['claims'] == []


def test_heading_claim_inherits_citations_from_its_own_section():
    a = draft('')
    sec_chunk = {
        'id': 'c-h2',
        'sourceId': 's-h2',
        'snapshotId': 'snap-h2',
        'domain': 'example.org',
        'origin': 'web',
        'trustTier': 'B',
        'quote': 'Môi trường phòng nhỏ có thể làm trà lá khô thay đổi nhanh hơn khi độ ẩm cao.',
        'security': {'suspicious': False},
    }
    a['citations'] = [{'sourceId': 's-h2', 'chunkId': 'c-h2', 'location': 'content.3.paragraphs.0'}]
    heading_claim = {
        'text': 'Môi trường phòng nhỏ có thể làm trà lá khô thay đổi nhanh hơn',
        'location': {'path': 'content.3.heading'},
    }
    res = assess_claim(heading_claim, output([sec_chunk]), [sec_chunk], article=a)
    assert res['verdict'] == 'supported'
    assert res['evidenceAssessment']['metrics']['citationBinding'] == 'pass'


def test_scope_mismatch_ignores_heading_ordinals_and_propagates_range_units():
    from backend.agent.evidence_policy import detect_scope_mismatch

    claim_text = 'Một số hướng dẫn ghi nhiệt độ nước pha khoảng 90-95°C tùy cách pha.'
    quote_ok = '### 1.2. Cà phê\n### Yếu tố 3: Nhiệt độ nước pha cà phê phin\nNước pha cà phê phin nên ở khoảng 90-95°C để giữ hương.'
    assert detect_scope_mismatch(claim_text, quote_ok)['mismatch'] is False

    quote_other_temp = '### 1.2. Cà phê\nNước pha cà phê phin nên ở mức 80°C.'
    res = detect_scope_mismatch(claim_text, quote_other_temp)
    assert res['mismatch'] is True and res['type'] == 'quantity' and '80' in res['reason']


def test_alternative_numeric_ranges_supported_across_sources_and_reports_tier():
    c1 = {
        'id': 'c-temp-1', 'sourceId': 's-1', 'snapshotId': 'snap-1', 'domain': 'a.example.org',
        'origin': 'web', 'trustTier': 'B',
        'quote': 'Nhiệt độ nước pha cà phê phin khoảng 90-95°C để giữ hương.',
        'security': {'suspicious': False},
    }
    c2 = {
        'id': 'c-temp-2', 'sourceId': 's-2', 'snapshotId': 'snap-2', 'domain': 'b.example.org',
        'origin': 'web', 'trustTier': 'B',
        'quote': 'Một số hướng dẫn dùng nước 92-98°C khi pha phin.',
        'security': {'suspicious': False},
    }
    claim_obj = {'text': 'Một số hướng dẫn ghi nhiệt độ nước pha khoảng 90-95°C hoặc 92-98°C tùy cách pha.'}

    # 1. Two independent Tier B sources covering each branch -> supported!
    res_b = assess_claim(claim_obj, output([c1, c2]), [c1, c2])
    assert res_b['verdict'] == 'supported'

    # 2. Both branches covered only by Tier C -> unverifiable with tier_insufficient (not no_relevant_sources)
    c1_c, c2_c = {**c1, 'trustTier': 'C'}, {**c2, 'trustTier': 'C'}
    res_c = assess_claim(claim_obj, output([c1_c, c2_c]), [c1_c, c2_c])
    assert res_c['verdict'] == 'unverifiable'
    assert res_c['abstainReason'] == 'tier_insufficient'

    # 3. One branch has fabricated number (150°C) -> rejected as no_relevant_sources!
    bad_claim = {'text': 'Một số hướng dẫn ghi nhiệt độ nước pha khoảng 90-95°C hoặc 150°C.'}
    res_bad = assess_claim(bad_claim, output([c1, c2]), [c1, c2])
    assert res_bad['verdict'] == 'unverifiable'
    assert res_bad['abstainReason'] == 'no_relevant_sources'
