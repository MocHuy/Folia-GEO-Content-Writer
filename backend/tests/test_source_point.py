"""Activity lines for curated sources: no separator dots, no stray None, honest origin labels."""
from backend.agent.workflow import source_point
from backend.domains.knowledge.brand_knowledge import brand_source


def test_web_source_shows_status_then_url():
    web = {'id': 'w1', 'title': 'Trà thảo mộc', 'originalUrl': 'https://example.org/tra'}
    assert source_point(web, {'w1'}) == 'Trà thảo mộc: Đã có trong Nguồn tin cậy; https://example.org/tra'
    assert source_point(web, set()) == 'Trà thảo mộc: Nguồn web mới; https://example.org/tra'


def test_source_without_url_never_prints_none():
    line = source_point({'id': 'w2', 'title': 'Bài chưa có liên kết', 'originalUrl': None}, set())
    assert line == 'Bài chưa có liên kết: Nguồn web mới'
    assert 'None' not in line


def test_brand_profile_is_internal_context_not_a_trusted_source():
    brand = brand_source({'name': 'Mầm Ban Công'})
    line = source_point(brand, {brand['id']})
    assert line == 'Hồ sơ thương hiệu Mầm Ban Công: Ngữ cảnh nội bộ của thương hiệu'
    assert not any(mark in line for mark in ('\u00b7', '\u2013', '\u2014', 'None'))
