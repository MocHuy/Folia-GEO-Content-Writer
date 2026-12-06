from backend.domains.brand.workspace_profile import workspace_profile


def test_old_forbidden_string_becomes_separate_terms_without_long_dash():
    profile = workspace_profile(dict(name='About Coffee', forbidden='tốt nhất, chữa bệnh;rẻ nhất\nchữa bệnh'))
    assert profile['attributes']['forbidden'] == ['tốt nhất', 'chữa bệnh', 'rẻ nhất']
    text = profile['sources'][0]['text']
    assert '—' not in text
    for row in profile['provenance']:
        assert text[row['start']:row['end']] == row['quote']


def test_forbidden_terms_list_wins_over_old_string():
    profile = workspace_profile(dict(name='About Coffee', forbidden='a, b', forbiddenTerms=['tốt nhất, an toàn']))
    assert profile['attributes']['forbidden'] == ['tốt nhất, an toàn']
