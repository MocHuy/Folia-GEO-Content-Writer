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
