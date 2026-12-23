import copy
import json
import re
import unicodedata

import pytest

from backend.domains.editorial.readability import opening_findings
from backend.domains.publishing.related_links import link_candidates
from backend.domains.publishing.schema import structure_errors
from backend.integrations.wordpress.posts import _canonical_wp_html
from backend.integrations.wordpress.renderer import render, safe_url


@pytest.fixture
def article():
    question, answer = 'Có nên thử lạnh?', 'Có thể thử lạnh. [1]'
    return {
        'title': 'Thứ tự thử trà trong hộp thử: bắt đầu từ vị nhẹ hay vị ấm?',
        'excerpt': 'Đặt từng mẫu lên bàn trước khi bắt đầu.',
        'keyword': 'hộp thử trà',
        'engine': 'ai',
        'content': [
            {'heading': 'Thứ tự thử trà trong hộp thử nên bắt đầu từ vị nhẹ hay vị ấm?',
             'paragraphs': ['Đặt từng mẫu riêng lên bàn trước khi bắt đầu.', 'Phân biệt & so sánh. [3] [1] [2]']},
            {'heading': 'Độ đậm', 'format': 'steps', 'list': ['Rót nước.', 'Quan sát.'],
             'table': [['Mẫu', 'Mùi'], ['A', 'Ấm']]},
            {'heading': unicodedata.normalize('NFD', 'Độ đậm'), 'paragraphs': ['So sánh vị trà. ' * 150]},
            {'heading': question, 'level': 3, 'paragraphs': [answer]},
        ],
        'faq': [{'question': question, 'answer': answer}],
        'sourceIds': ['internal', 'blocked', 'without-url'],
        'evidenceSources': [
            {'id': 'without-url', 'title': 'Sổ ghi chép', 'originalUrl': 'javascript:alert(1)', 'chunks': [{'id': 'n'}]},
            {'id': 'blocked', 'title': 'Nguồn không dùng', 'chunks': [{'id': 'b', 'security': {'suspicious': True}}]},
            {'id': 'internal', 'title': 'Trang hướng dẫn', 'originalUrl': 'https://example.com/pha?a=1&b=2',
             'chunks': [{'id': 'i'}]},
        ],
        'citations': [
            {'sourceId': 'internal', 'chunkId': 'i', 'location': 'content.0.paragraphs.1'},
            {'sourceId': 'blocked', 'chunkId': 'b', 'location': 'content.0.paragraphs.1'},
            {'sourceId': 'without-url', 'chunkId': 'n', 'location': 'content.0.paragraphs.1'},
            {'sourceId': 'internal', 'chunkId': 'i', 'location': 'content.3.paragraphs.0'},
        ],
    }


def test_renderer_preserves_reviewed_copy_and_matches_faq(article):
    original = copy.deepcopy(article)
    assert [location for location, _ in opening_findings(article)] == ['content.0.heading', 'excerpt']
    assert not structure_errors(article)
    faq = article['faq'][0]
    document = {'@graph': [{'@type': 'FAQPage', 'mainEntity': [{'name': faq['question'],
                 'acceptedAnswer': {'text': faq['answer']}}]}]}
    html = render(article, document)
    assert '<h1' not in html and 'style=' not in html and '<details' not in html
    assert article['content'][0]['heading'] in html
    assert article['content'][0]['paragraphs'][0] in html and article['excerpt'] not in html
    assert '<ol>\n<li>Rót nước.</li>' in html and '<figure class="wp-block-table">' in html
    assert '<th scope="col">Mẫu</th>' in html and '<td>Ấm</td>' in html
    assert 'Nội dung có AI hỗ trợ' in html
    assert '<h3 id="folio-co-nen-thu-lanh">' + faq['question'] + '</h3>' in html
    assert '<p>' + faq['answer'].replace('[1]', '<sup><a href="#ref-1">[1]</a></sup>') + '</p>' in html
    assert json.loads(re.search(r'<script[^>]*>(.*?)</script>', html)[1]) == document
    assert article == original


def test_vietnamese_toc_and_citation_order(article):
    html = render(article, None, embed_jsonld=False)
    assert 'aria-label="Mục lục"' in html
    for anchor in ('folio-do-dam', 'folio-do-dam-2'):
        assert html.count(f'id="{anchor}"') == html.count(f'href="#{anchor}"') == 1
    assert html.index('id="ref-1"') < html.index('id="ref-3"')
    assert '<sup><a href="#ref-3">[3]</a></sup> <sup><a href="#ref-1">[1]</a></sup> [2]' in html
    assert 'Sổ ghi chép (không có URL hợp lệ)' in html
    assert 'https://example.com/pha?a=1&amp;b=2' in html
    assert 'ref-2' not in html and 'Nguồn không dùng' not in html
    assert render(article, None, embed_jsonld=False) == html
    article['content'][2]['paragraphs'] = ['So sánh vị trà.']
    assert '<nav' not in render(article, None, embed_jsonld=False)


@pytest.mark.parametrize('url', ['javascript:x', 'data:text/html,a', '//example.com/a', 'https://a@b/a',
                                'https://example.com\\a', 'https://example.com:444/a', 'https://[bad',
                                'https://exam\nple.com/a'])
def test_invalid_href(url):
    assert safe_url(url) is None


def test_html_and_schema_are_escaped(article):
    article['content'][0]['paragraphs'].append('<img src=x onerror="window.x=1">')
    url = 'https://example.com/x?value="onload"'
    output = render(article, {'value': '</script><img>'}, links=[{'title': '<i>x</i>', 'url': url}])
    assert '<img' not in output and '<i>x</i>' not in output
    assert output.count('</script>') == 1 and '&lt;img' in output
    assert 'href="https://example.com/x?value=&quot;onload&quot;"' in output


def test_first_party_related_links_do_not_infer_or_fetch_urls(article):
    brand = {'website': 'https://example.com'}
    assert link_candidates(article, brand) == [{'id': 'internal', 'title': 'Trang hướng dẫn',
                                               'url': 'https://example.com/pha?a=1&b=2'}]
    assert not link_candidates(article, {'website': 'https://another.example'})
    article['evidenceSources'][-1]['originalUrl'] = 'https://example.com/'
    assert not link_candidates(article, brand)


def test_normalization_does_not_hide_structural_or_semantic_changes(article):
    expected = render(article, {'q': 'Câu hỏi'}) + '\n<!-- folio-action:test -->'
    equivalent = expected.replace(' &amp; ', ' &#38; ').replace('Ấm', '&#7844;m').replace('<tbody><tr>', '<tbody>\r\n<tr>')
    assert _canonical_wp_html(expected) == _canonical_wp_html(equivalent)
    for before, after in (
        ('href="#ref-1"', 'href="#ref-2"'), ('id="ref-1"', ''), ('&amp;', '+'), ('scope="col"', ''),
        ('Câu hỏi', 'Đã sửa'), ('folio-action:test', 'folio-action:another'),
    ):
        assert _canonical_wp_html(expected) != _canonical_wp_html(expected.replace(before, after))
    assert _canonical_wp_html('<p>&lt;b&gt;x&lt;/b&gt;</p>') != _canonical_wp_html('<p><b>x</b></p>')
    assert _canonical_wp_html('<div style="font-family: Times, serif;">x</div>') == _canonical_wp_html(
        '<div style="font-family:Times,serif">x</div>')
