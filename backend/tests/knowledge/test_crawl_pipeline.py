"""CRAWL-01..03: deterministic HTTP, fidelity and persisted proof regressions."""

from backend.tests.helpers.paths import FIXTURES as FIXTURES_ROOT
from pathlib import Path
from types import SimpleNamespace
import copy

import httpx
import pytest

from backend.domains.knowledge.research_fetch import ArticleHTML, PageFetcher
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_answers import render_citations
from backend.domains.knowledge.source_repository import save_raw_html, verify_raw_html
from backend.domains.knowledge.source_audit import validate_corpus
from backend.contracts.llm_contracts import ProviderError
from backend.storage.workspace import Store

FIXTURES = FIXTURES_ROOT / 'crawl'
URL = 'https://example.org/start'
TEXT = 'Public source body with measured values 1.5 kg and 85 degrees. ' * 4


def test_mediawiki_article_body_excludes_language_menu_and_page_tools():
    parser = ArticleHTML()
    parser.feed('<html><head><title>Mèo</title></head><body><main><h1>Mèo</h1>'
                '<div id="p-lang-btn"><ul><li>Acèh</li><li>Afrikaans</li></ul></div>'
                '<div>Page tools outside article</div><div class="mw-parser-output">'
                '<p>Mèo là động vật có vú. Nội dung thân bài cần giữ lại.</p>'
                '<h2>Đặc điểm</h2><ul><li>Động vật có vú</li></ul>'
                '<table><tr><th>Khối lượng</th><td>4 kg</td></tr></table>'
                '<div role="navigation"><ul><li>Related pages menu</li></ul></div>'
                '<span class="mw-editsection">sửa mã nguồn</span>'
                '<div class="navbox">Other species navigation</div>'
                '<ol class="references"><li>Scientific reference retained</li></ol>'
                '</div><div>Footer tools outside article</div></main></body></html>')
    parser.close()
    result = parser.result()
    for noise in ['Acèh', 'Afrikaans', 'Page tools', 'Related pages', 'sửa mã nguồn',
                  'Other species', 'Footer tools']:
        assert noise not in result['content']
    for evidence in ['Mèo là động vật', '## Đặc điểm', 'Động vật có vú',
                     'Khối lượng | 4 kg', 'Scientific reference retained']:
        assert evidence in result['content']
    assert result['extraction']['textScope'] == 'extracted-article'
    assert result['extraction']['lossWarnings'] == []
    assert result['extractedCounts']['tables'] == 1


def test_explicit_short_article_body_never_falls_back_to_page_chrome():
    parser = ArticleHTML()
    parser.feed('<main>' + '<p>Page tools and unrelated menu text.</p>' * 30
                + '<div itemprop="articleBody"><p>Short body.</p></div></main>')
    parser.close()
    result = parser.result()
    assert result['content'] == 'Short body.'
    assert 'short_body' in result['extraction']['reasons']


def test_unclosed_mediawiki_body_is_marked_incomplete():
    parser = ArticleHTML()
    parser.feed('<div class="mw-parser-output"><p>' + TEXT + '</p>')
    parser.close()
    assert 'unclosed_article_structure' in parser.result()['extraction']['reasons']


def test_html_line_wrapping_preserves_paragraphs_and_inline_spacing():
    parser = ArticleHTML()
    parser.feed('<article><h2>Research</h2><p>Daily salt\n  intake is <strong>5 g</strong>\n per day.</p>'
                '<p>Another paragraph.</p><ul><li>First\n item</li></ul></article>')
    parser.close()
    assert parser.result()['content'] == ('## Research\nDaily salt intake is 5 g per day.\n'
                                          'Another paragraph.\n• First item')


def make_fetcher(handler, logs=None, domains=('example.org', 'other.org')):
    return PageFetcher(domains, transport=httpx.MockTransport(handler),
                       resolver=lambda host: ['93.184.216.34'], log_attempt=logs.append if logs is not None else None)


@pytest.mark.parametrize('name', ['structured', 'body'])
def test_golden_text_retains_every_critical_span_and_no_boilerplate(name):
    parser = ArticleHTML()
    parser.feed((FIXTURES / f'{name}.html').read_text(encoding='utf8'))
    parser.close()
    result = parser.result()
    assert result['title'] == ('Hướng dẫn pha trà' if name == 'structured' else 'Bản tin số liệu')
    assert result['content'] == (FIXTURES / f'{name}.expected.txt').read_text(encoding='utf8').strip()
    assert result['extraction']['status'] == 'extracted'
    assert result['extraction']['lossWarnings'] == []


@pytest.mark.parametrize('target', ['/private', 'https://other.org/private'])
def test_every_redirect_target_checks_robots_before_get_and_logs_target(target):
    calls, logs = [], []
    def handler(request):
        calls.append((request.headers['host'], request.url.path))
        if request.url.path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\nDisallow: /private')
        assert request.url.path == '/start', 'Forbidden target reached transport'
        return httpx.Response(302, headers={'location': target})
    with pytest.raises(ProviderError, match='robots'):
        make_fetcher(handler, logs).fetch(URL)
    host = 'other.org' if 'other.org' in target else 'example.org'
    assert calls[-1] == (host, '/robots.txt')
    assert logs[-1]['requestedUrl'] == URL
    assert logs[-1]['finalUrl'] == f'https://{host}/private'
    assert logs[-1]['domain'] == host
    assert logs[-1]['failureStage'] == 'robots'
    assert len(logs[-1]['redirects']) == 1


def test_cross_host_redirect_success_is_pinned_and_provenance_preserved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    calls, logs = [], []
    def handler(request):
        assert request.url.host == '93.184.216.34'
        assert request.extensions['sni_hostname'] == request.headers['host']
        calls.append((request.headers['host'], request.url.path))
        if request.url.path == '/robots.txt':
            return httpx.Response(404)
        if request.headers['host'] == 'example.org':
            return httpx.Response(302, headers={'location': 'https://other.org/end'})
        return httpx.Response(200, text=TEXT, headers={'content-type': 'text/plain'})
    page = make_fetcher(handler, logs).fetch(URL)
    assert calls == [('example.org', '/robots.txt'), ('example.org', '/start'),
                     ('other.org', '/robots.txt'), ('other.org', '/end')]
    assert page['requestedUrl'] == URL and page['finalUrl'] == 'https://other.org/end'
    assert page['textScope'] == 'plain-text'
    assert verify_raw_html(page['rawHtml'])
    assert page['rawHtml']['kind'] == 'http-response-body'


def test_policy_rejection_is_logged_without_any_request():
    logs = []
    with pytest.raises(ProviderError):
        make_fetcher(lambda r: pytest.fail('Policy bypass'), logs).fetch('https://unapproved.org/path')
    assert logs[0]['errorCode'] == 'blocked_url' and logs[0]['failureStage'] == 'policy'


def test_redirect_private_dns_is_blocked_before_target_transport():
    calls = []
    def handler(request):
        calls.append((request.headers['host'], request.url.path))
        return httpx.Response(404) if request.url.path == '/robots.txt' else httpx.Response(302, headers={'location': 'https://other.org/end'})
    fetcher = make_fetcher(handler)
    fetcher.resolver = lambda host: ['127.0.0.1'] if host == 'other.org' else ['93.184.216.34']
    with pytest.raises(ProviderError) as error:
        fetcher.fetch(URL)
    assert error.value.code == 'blocked_address'
    assert all(host == 'example.org' for host, _ in calls)


def test_redirect_target_crawl_delay_is_applied(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    waits = []
    monkeypatch.setattr('backend.domains.knowledge.research_fetch.time.sleep', waits.append)
    def handler(request):
        if request.url.path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\nAllow: /' + ('\nCrawl-delay: 2' if request.headers['host'] == 'other.org' else ''))
        if request.headers['host'] == 'example.org':
            return httpx.Response(302, headers={'location': 'https://other.org/end'})
        assert waits and waits[-1] >= 2
        return httpx.Response(200, text=TEXT, headers={'content-type': 'text/plain'})
    make_fetcher(handler).fetch(URL)


def test_declared_http_truncation_is_rejected():
    def handler(request):
        return httpx.Response(404) if request.url.path == '/robots.txt' else httpx.Response(200, content=b'partial', headers={'content-type': 'text/plain', 'content-length': '900'})
    with pytest.raises(ProviderError) as error:
        make_fetcher(handler).fetch(URL)
    assert error.value.code == 'fetch_incomplete'


def test_retries_are_two_and_share_one_deadline(monkeypatch):
    clock, calls, logs = [0.0], [], []
    monkeypatch.setattr('backend.domains.knowledge.research_fetch.time.monotonic', lambda: clock[0])
    monkeypatch.setattr('backend.domains.knowledge.research_fetch.time.sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    def handler(request):
        if request.url.path == '/robots.txt':
            return httpx.Response(404)
        calls.append(request.url.path)
        clock[0] += 1
        return httpx.Response(503)
    with pytest.raises(ProviderError):
        make_fetcher(handler, logs).fetch(URL)
    assert len(calls) == len(logs) == 3
    assert [log['attempt'] for log in logs] == [1, 2, 3]
    # A slow first attempt consumes the shared 45s crawl budget, not a new budget per retry.
    calls.clear()
    def slow(request):
        if request.url.path == '/robots.txt':
            return httpx.Response(404)
        calls.append(request.url.path)
        clock[0] += 45
        return httpx.Response(200, text=TEXT, headers={'content-type': 'text/plain'})
    with pytest.raises(ProviderError) as error:
        make_fetcher(slow).fetch(URL)
    assert error.value.code == 'fetch_timeout' and len(calls) == 1


@pytest.mark.parametrize('encoding,header,meta', [
    ('utf-8-sig', 'text/html', ''),
    ('windows-1252', 'text/html; charset=windows-1252', ''),
    ('windows-1252', 'text/html', '<meta charset="windows-1252">'),
])
def test_bom_http_and_meta_charset(encoding, header, meta, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    text = 'Température 85 °C, café: 1.5 kg. ' * 5
    body = f'<html><head>{meta}</head><body><article><p>{text}</p></article></body></html>'.encode(encoding)
    def handler(request):
        return httpx.Response(404) if request.url.path == '/robots.txt' else httpx.Response(200, content=body, headers={'content-type': header})
    assert text.strip() in make_fetcher(handler).fetch(URL)['content']


@pytest.mark.parametrize('body,code', [
    (b'<article>' + b'Public measured data. ' * 10, 'fetch_incomplete'),
    (b'<article><div class="paywall">' + b'Public teaser data. ' * 10 + b'</div></article>', 'fetch_incomplete'),
    (b'<main>' + b'Please enable JavaScript to read this article. ' * 5 + b'</main>', 'fetch_incomplete'),
    (b'<main>shell</main>', 'fetch_empty'),
    (b'<main>' + b'valid text ' * 20 + b'\xff</main>', 'fetch_charset'),
])
def test_incomplete_or_invalid_body_is_rejected_and_never_saved(body, code):
    logs = []
    def handler(request):
        return httpx.Response(404) if request.url.path == '/robots.txt' else httpx.Response(200, content=body, headers={'content-type': 'text/html'})
    fetcher = make_fetcher(handler, logs)
    fetcher.save_raw_html = lambda *args: pytest.fail('Rejected body saved as evidence')
    with pytest.raises(ProviderError) as error:
        fetcher.fetch(URL)
    assert error.value.code == code
    assert logs[-1]['failureStage'] == 'parse' and len(logs) == 1
    assert logs[-1]['extraction']['status'] in {'incomplete', 'rejected'}


def test_short_main_cannot_be_padded_with_outside_body():
    parser = ArticleHTML()
    parser.feed('<body>' + '<div>Unrelated links</div>' * 200 + '<main><p>Short teaser.</p></main></body>')
    assert parser.result()['content'] == 'Short teaser.'


def test_single_column_table_is_preserved_without_false_loss():
    parser = ArticleHTML()
    parser.feed('<main><p>' + TEXT + '</p><table><tr><td>123.45 mg</td></tr></table></main>')
    result = parser.result()
    assert '123.45 mg' in result['content']
    assert result['extraction']['extractedCounts']['tables'] == 1
    assert not result['extraction']['lossWarnings']


def test_raw_bytes_change_does_not_overwrite_old_snapshot_proof(tmp_path):
    a = save_raw_html('sha256:same-cleaned-text', b'<p>Original bytes</p>', tmp_path)
    b = save_raw_html('sha256:same-cleaned-text', b'<p>Different bytes</p>', tmp_path)
    assert a['sidecarPath'] != b['sidecarPath']
    assert verify_raw_html(a) and verify_raw_html(b)


def test_citations_require_persisted_proof_and_exact_offsets(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    store = Store(tmp_path / 'state.json')
    def handler(request):
        return httpx.Response(404) if request.url.path == '/robots.txt' else httpx.Response(200, text=TEXT, headers={'content-type': 'text/plain'})
    store.state['sourceDomains'] = [{'domain': 'example.org', 'policyStatus': 'allowlist', 'trustTier': 'B', 'categories': ['khác']}]
    research = ResearchService(fetcher=make_fetcher(handler), store=store)
    research.safety = SimpleNamespace(check=lambda url: {'matches': []})
    source = research.fetch(URL)['source']
    chunk = source['chunks'][0]
    refs = [{'chunkId': chunk['id'], 'quote': chunk['quote']}]
    assert chunk['quote'] in render_citations(refs, [source], ['example.org'], source_repo=store.source_repo)
    altered = copy.deepcopy(source)
    altered['chunks'][0]['startOffset'] += 1
    with pytest.raises(ValueError):
        render_citations(refs, [altered], ['example.org'], source_repo=store.source_repo)
    altered = {**source, 'snapshotId': 'sha256:missing'}
    with pytest.raises(ValueError):
        render_citations(refs, [altered], ['example.org'], source_repo=store.source_repo)
    Path(source['rawHtml']['sidecarPath']).unlink()
    with pytest.raises(ValueError, match='proof'):
        render_citations(refs, [source], ['example.org'], source_repo=store.source_repo)
    assert not validate_corpus([source], source_repo=store.source_repo).valid


def test_long_article_persists_whole_body_and_chunks_exact_slices(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    content = TEXT * 150 + ' FINAL CRITICAL VALUE 123.45 mg.'
    def handler(request):
        return httpx.Response(404) if request.url.path == '/robots.txt' else httpx.Response(200, text=content, headers={'content-type': 'text/plain'})
    store = Store(tmp_path / 'state.json')
    store.state['sourceDomains'] = [{'domain': 'example.org', 'policyStatus': 'allowlist', 'trustTier': 'B', 'categories': ['khác']}]
    research = ResearchService(fetcher=make_fetcher(handler), store=store)
    research.safety = SimpleNamespace(check=lambda url: {'matches': []})
    source = research.fetch(URL)['source']
    persisted = store.source_repo.get_snapshot(source['snapshotId'])
    assert persisted['content'] == content and len(content) > 24000
    assert persisted['textScope'] == 'plain-text'
    assert persisted['extraction']['status'] == 'extracted'
    assert all(c['quote'] == content[c['startOffset']:c['endOffset']] for c in persisted['chunks'])
    assert any('123.45 mg' in c['quote'] for c in persisted['chunks'])


def test_imported_excerpt_and_fragment_are_never_promoted_to_full_response(tmp_path):
    store = Store(tmp_path / 'state.json')
    raw = {**save_raw_html('unused', b'<p>An excerpt</p>', tmp_path / 'raw'), 'kind': 'article-fragment'}
    with store.connect() as db:
        snap = store.source_repo.register_snapshot(db, dict(id='excerpt', title='Excerpt',
            origin='web', originalUrl=URL, domain='example.org', textScope='excerpt',
            content=TEXT, rawHtml=raw))
    persisted = store.source_repo.get_snapshot(snap['snapshotId'])
    assert persisted['textScope'] == 'excerpt'
    assert persisted['rawHtml']['kind'] == 'article-fragment'
