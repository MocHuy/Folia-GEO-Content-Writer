from backend.domains.brand.workspace_profile import workspace_profile


def test_old_forbidden_string_becomes_separate_terms_without_long_dash():
    profile = workspace_profile(dict(name='Mây Rang', forbidden='tốt nhất, chữa bệnh;rẻ nhất\nchữa bệnh'))
    assert profile['attributes']['forbidden'] == ['tốt nhất', 'chữa bệnh', 'rẻ nhất']
    text = profile['sources'][0]['text']
    assert '—' not in text
    for row in profile['provenance']:
        assert text[row['start']:row['end']] == row['quote']


def test_forbidden_terms_list_wins_over_old_string():
    profile = workspace_profile(dict(name='Mây Rang', forbidden='a, b', forbiddenTerms=['tốt nhất, an toàn']))
    assert profile['attributes']['forbidden'] == ['tốt nhất, an toàn']


def test_missing_fields_get_a_concrete_question():
    from backend.domains.brand.brand_brief import FIELDS, QUESTIONS
    profile = workspace_profile(dict(name='Mây Rang'))
    questions = {row['field']: row['question'] for row in profile['clarification_questions']}
    assert set(QUESTIONS) == set(FIELDS) and 'name' not in questions
    assert questions['products'] == QUESTIONS['products'] and 'giá' in questions['products']
    assert not any(text.startswith('Bạn có thể bổ sung') for text in questions.values())
    assert all(text.endswith('?') for text in QUESTIONS.values())


def test_ai_suggested_personas_and_competitors_get_their_own_source():
    # Onboarding (11/12/2026): personas and competitors an AI proposed and the user kept were
    # stored as the newsroom's own brand kit. They now cite a separate suggestion source.
    from backend.contracts.brand_visibility import validate_contract
    brand = dict(name='Mây Rang', personas=[dict(name='Lan', need='Pha nhanh buổi sáng'),
                                           dict(name='Minh', need='Chọn hạt cho phin')],
                 competitors=[dict(name='Lá Xanh', aliases=[]), dict(name='Hạt Sớm', aliases=['HS'])])
    profile = workspace_profile(brand, dict(personas=['Minh'], competitors=['Hạt Sớm']))
    validate_contract('BrandProfile', profile)
    by_path = {row['path']: row['source_id'] for row in profile['provenance']}
    assert by_path['/attributes/personas/0/name'] == 'newsroom-brand'
    assert by_path['/attributes/personas/1/need'] == 'newsroom-suggestion'
    assert by_path['/attributes/competitors/0/name'] == 'newsroom-brand'
    assert by_path['/attributes/competitors/1/aliases/0'] == 'newsroom-suggestion'
    suggestion = next(source for source in profile['sources'] if source['id'] == 'newsroom-suggestion')
    assert suggestion['reference'] == 'onboarding:ai-suggestion' and 'Mây Rang' not in suggestion['text']
    # Without suggestions the profile keeps a single source, as before.
    assert [source['id'] for source in workspace_profile(brand)['sources']] == ['newsroom-brand']
