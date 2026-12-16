import pytest

from backend.agent.validators import validate_article as validate_legacy
from backend.domains.editorial.validators import validate_article


@pytest.mark.parametrize('validate', [validate_article, validate_legacy])
def test_similarity_points_to_source_over_limit_not_first_match(validate):
    short = 'đất mặt chậu trông khô nhưng phía dưới ẩm'
    long = 'đợi đến khi đất bên dưới khô rồi mới tưới để tránh làm rễ ẩm quá lâu'
    section = {'heading': 'Thử đất', 'paragraphs': [short, long, ' '.join(f'riêng{n}' for n in range(60))]}
    sources = [{'id': 'first', 'content': short}, {'id': 'second', 'content': long}]
    article = {'id': 'test', 'title': 'Kiểm tra đất chậu', 'content': [section],
               'evidenceSources': sources, 'sourceIds': ['first', 'second']}
    report = validate(article)
    assert report['similarity']['comparisons'][0]['passed']
    assert not report['similarity']['comparisons'][1]['passed']
    finding, = [issue for issue in report['issues'] if issue['rule_id'] == 'compliance-similarity']
    assert finding['severity'] == 'error'
    assert finding['location'] == 'content.0.paragraphs.1'
    assert 'nguồn [2]' in finding['message'] and 'giới hạn 5%' in finding['message']
