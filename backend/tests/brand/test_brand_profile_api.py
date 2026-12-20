"""N2/N5 API integration with independent workspace/clients. Zero external calls."""

from backend.paths import ROOT as PROJECT_ROOT
import copy
import hashlib
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.tools.demos.brand_brief_demo import DEMO_BRIEF, DemoBriefClient
from backend.contracts.brand_visibility import validate_contract
from backend.storage.publication_repository import encode

ROOT = PROJECT_ROOT


def complete_profile(version=1):
    value = json.loads((ROOT / 'backend/assets/contracts/n2-b01/examples/valid/BrandProfile.json').read_text(encoding='utf-8'))
    attrs = {'description': 'Thương hiệu thử nghiệm phục vụ đồ án của nhóm.',
             'audience': 'Người pha trà tại nhà.', 'voice': 'Gần gũi, rõ ràng và cụ thể.'}
    source = {'id': 'clarification-1', 'kind': 'clarification', 'reference': 'fixture:details', 'text': '\n'.join(attrs.values())}
    value['sources'].append(source)
    value['attributes'].update(attrs)
    for key, quote in attrs.items():
        start = source['text'].index(quote)
        value['provenance'].append({'path': '/attributes/' + key, 'source_id': source['id'],
                                    'quote': quote, 'start': start, 'end': start + len(quote)})
    value['missing_info'] = [k for k in value['missing_info'] if k not in attrs]
    value['clarification_questions'] = [q for q in value['clarification_questions'] if q['field'] not in attrs]
    value['version'] = version
    validate_contract('BrandProfile', value)
    return value


def login(client, role='admin'):
    assert client.post('/api/auth/login', json={'username': {'writer': 'user', 'reviewer': 'user2'}.get(role, role), 'password': '123'}).status_code == 200


def make_client(tmp_path, brief_client=None):
    app = create_app(tmp_path / 'workspace.sqlite3', brief_client=brief_client)
    client = TestClient(app, base_url='http://localhost')
    login(client)
    return app, client


def save(client, document):
    response = client.post('/api/brand-profiles', json={'profile': document, 'expectedVersion': document['version'] - 1})
    assert response.status_code == 200, response.text
    return response.json()


def path(document):
    return f"/api/brand-profiles/{document['id']}/versions/{document['version']}"


def activate(client, document):
    preview = client.get(path(document) + '/preview')
    assert preview.status_code == 200, preview.text
    return client.post(path(document) + '/activate', json={'confirm': True, 'expectedBrandHash': preview.json()['baseBrandHash']})


def test_profile_snapshot_versions_provenance_restart_and_immutability(tmp_path):
    app, client = make_client(tmp_path)
    first = complete_profile()
    old_sources = copy.deepcopy(app.state.store.state['sources'])
    record = save(client, first)
    assert record['profile'] == first and record['submittedProfile'] == first
    second = complete_profile(2)
    save(client, second)
    assert client.post('/api/brand-profiles', json={'profile': second, 'expectedVersion': 1}).status_code == 409
    assert client.get('/api/brand-profiles').json()['active'] is None
    assert app.state.store.state['brand']['name'] == 'Hiên Trà'
    # Explicitly activate version one even though version two has been saved.
    assert activate(client, first).status_code == 200
    restarted, other = make_client(tmp_path)
    loaded = other.get(path(first)).json()
    assert loaded['profile'] == first
    assert loaded['profileHash'] == hashlib.sha256(encode(first).encode('utf-8')).hexdigest()
    assert other.get('/api/brand-profiles').json()['active'] == {'id': first['id'], 'version': 1}
    # Activating a profile preserves sources and never manufactures independent evidence.
    sources = restarted.state.store.state['sources']
    assert sources == old_sources
    assert not any(s.get('origin') == 'brand-profile' for s in sources)
    with pytest.raises(sqlite3.IntegrityError), restarted.state.store.connect() as db:
        db.execute('UPDATE n5_brand_profiles SET data=?', ('{}',))
    assert other.get('/api/admin/users').status_code == 200


def test_activation_invalidates_artifacts_without_inheriting_fixture_facts(tmp_path):
    app, client = make_client(tmp_path)
    store = app.state.store
    store.state['brand']['approvedClaims'] = [{'claim': 'Old approved claim', 'evidenceId': 'old'}]
    store.state['brand']['schemaProfile'] = {'author': {'@type': 'Person', 'name': 'Old author'}}
    for article in store.state['articles']:
        article.update(editorReview={'id': 'old-editor'}, schemaResult={'valid': True}, n5ApprovalId='old-decision')
    store.save()
    document = complete_profile()
    save(client, document)
    response = activate(client, document)
    assert response.status_code == 200, response.text
    brand = response.json()['brand']
    assert brand['name'] == document['attributes']['name']
    assert brand['products'] == [] and brand['approvedClaims'] == [] and 'schemaProfile' not in brand
    assert brand['profileMissingInfo'] == document['missing_info']
    for article in store.state['articles']:
        assert article.get('verification') is None and article.get('approval') is None
        assert 'editorReview' not in article and 'schemaResult' not in article and 'n5ApprovalId' not in article
    assert client.put('/api/brand', json=brand).status_code == 409
    assert any(a['action'] == 'brand-profile-activate' and a['actor'] == 'admin' for a in store.n5.audits())


def test_partial_analysis_persists_candidate_but_never_activates(tmp_path):
    app, client = make_client(tmp_path, DemoBriefClient())
    before = copy.deepcopy(app.state.store.state['brand'])
    result = client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF})
    assert result.status_code == 200, result.text
    value = result.json()
    assert value['origin'] == 'fixture' and value['activated'] is False
    assert value['profile']['attributes']['claims'][0]['status'] == 'unverified'
    assert app.state.store.state['brand'] == before
    preview = client.get(path(value['profile']) + '/preview').json()
    assert not preview['canActivate'] and preview['blockers']
    # The page names these fields, so a person knows what to add before articles can use the profile.
    attrs = value['profile']['attributes']
    assert preview['missingFields'] == [key for key in ('name', 'description', 'audience', 'voice')
                                        if not attrs[key] or key in value['profile']['missing_info']]
    assert len(preview['missingFields']) == len(preview['blockers'])
    assert activate(client, value['profile']).status_code == 409


def test_newsroom_snapshot_reuses_user_fields_and_preserves_writer_details(tmp_path):
    app, client = make_client(tmp_path)
    original = copy.deepcopy(app.state.store.state['brand'])
    original['products'] = [dict(name='Sổ A5', detail='Giấy kẻ dòng 80 trang', price='25000')]
    original['website'] = 'https://nepgiay.example/about'
    original['personas'] = []
    app.state.store.state['brand'] = copy.deepcopy(original)
    app.state.store.save()
    current = client.get('/api/brand-profiles/from-workspace').json()
    assert current['brand'] == original
    assert client.get('/api/brand-profiles').json()['items'] == []
    body = dict(expectedBrandHash=current['brandHash'], personas=[dict(name='Lan', need='Chọn sổ dễ mang lên lớp')])
    response = client.post('/api/brand-profiles/from-workspace', json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    profile = result['profile']
    validate_contract('BrandProfile', profile)
    assert result['origin'] == 'user' and result['attempts'] == 0
    assert profile['attributes']['audience'] == original['audience']
    assert profile['attributes']['personas'][0]['name'] == 'Lan'
    assert profile['attributes']['website_domains'] == ['nepgiay.example']
    assert app.state.store.state['brand'] == original
    assert client.post('/api/brand-profiles/from-workspace', json=body).status_code == 409
    assert activate(client, profile).status_code == 200
    applied = client.get('/api/workspace').json()['brand']
    assert applied['products'] == original['products']
    assert applied['website'] == original['website']
    assert applied['personas'] == profile['attributes']['personas']
    assert applied['profileRef'] == dict(id=profile['id'], version=1)
    restarted, other = make_client(tmp_path)
    assert other.get('/api/workspace').json()['brand'] == applied
    assert other.get(path(profile)).json()['profile'] == profile
    edited = other.post(path(profile) + '/edit', json={'attributes': {'voice': 'Rõ ràng, thân thiện và cụ thể.'}})
    assert edited.status_code == 200, edited.text
    second = edited.json()['profile']
    assert other.get('/api/workspace').json()['brand'] == applied
    assert activate(other, second).status_code == 200
    updated = other.get('/api/workspace').json()['brand']
    assert updated['profileRef'] == dict(id=profile['id'], version=2)
    assert updated['voice'] == second['attributes']['voice']
    assert updated['products'] == original['products'] and updated['website'] == original['website']


def test_workspace_brand_edit_rejects_stale_hash_and_returns_new_snapshot(tmp_path):
    _, client = make_client(tmp_path)
    current = client.get('/api/brand-profiles/from-workspace').json()
    body = dict(current['brand'], expectedBrandHash=current['brandHash'], tagline='Hương trà mỗi ngày')
    response = client.put('/api/brand', json=body)
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated['brand']['tagline'] == body['tagline']
    assert updated['brandHash'] != current['brandHash']
    # Saving also reports the website read that follows it (UC02); the stored snapshot is otherwise the same.
    assert 'websiteCrawl' in updated
    snapshot = {k: v for k, v in updated.items() if k != 'websiteCrawl'}
    assert snapshot == client.get('/api/brand-profiles/from-workspace').json()
    assert client.put('/api/brand', json=dict(body, tagline='Không được ghi đè')).status_code == 409
    assert client.get('/api/brand-profiles/from-workspace').json() == snapshot


def test_manual_edit_keeps_old_version_and_does_not_activate(tmp_path):
    _, client = make_client(tmp_path)
    first = complete_profile()
    save(client, first)
    assert activate(client, first).status_code == 200
    endpoint = path(first) + '/edit'
    for invalid in ({'name': []}, {'products': 'Trà'}, {'website_domains': ['không phải tên miền']}, {'voice': 'a'},
                    {'name': first['attributes']['name']}):
        assert client.post(endpoint, json={'attributes': invalid}).status_code == 400
    assert client.post(endpoint, content=b'{"attributes":{"tagline":"\\ud800"}}',
                       headers={'Content-Type': 'application/json'}).status_code == 400
    for role in ('writer', 'reviewer'):
        login(client, role)
        assert client.post(endpoint, json={'attributes': {'tagline': 'Mới'}}).status_code == 403
    login(client)
    persona = first['attributes']['personas'][0]
    changes = {'tagline': 'Một tách trà mỗi ngày 🍵', 'description': '', 'forbidden': ['chữa bệnh'],
               'personas': [dict(persona, need='Chọn trà pha tại nhà'), dict(name='Minh', need='Pha trà nhanh')]}
    response = client.post(endpoint, json={'attributes': changes})
    assert response.status_code == 200, response.text
    result = response.json()
    edited = result['profile']
    validate_contract('BrandProfile', edited)
    attrs = edited['attributes']
    assert result['origin'] == 'user' and result['manualEdit'] is True
    assert edited['id'] == first['id'] and edited['version'] == 2
    assert attrs['description'] is None and 'description' in edited['missing_info']
    assert any(q['field'] == 'description' for q in edited['clarification_questions'])
    assert attrs['personas'][0]['id'] == persona['id']
    assert attrs['personas'][0]['need'] == changes['personas'][0]['need']
    assert attrs['forbidden'] == ['chữa bệnh']
    assert edited['sources'][:-1] == first['sources'] and edited['sources'][-1]['reference'] == 'user:edit'
    retained = {'/attributes/name', '/attributes/personas/0/name'}
    assert all(p in edited['provenance'] for p in first['provenance'] if p['path'] in retained)
    assert next(p for p in edited['provenance'] if p['path'] == '/attributes/personas/0/need')['source_id'] == edited['sources'][-1]['id']
    assert client.get(path(first)).json()['profile'] == first
    assert client.get(path(edited) + '/preview').json()['canActivate'] is False
    assert client.get('/api/brand-profiles').json()['active'] == dict(id=first['id'], version=1)
    assert client.post(endpoint, json={'attributes': changes}).status_code == 409


@pytest.mark.parametrize('personas', [[], [dict(name='Lan', need='')], [dict(name='Lan')]])
def test_workspace_snapshot_requires_explicit_persona_and_current_brand(tmp_path, personas):
    app, client = make_client(tmp_path)
    snapshot = client.get('/api/brand-profiles/from-workspace').json()
    request = dict(expectedBrandHash=snapshot['brandHash'], personas=personas)
    assert client.post('/api/brand-profiles/from-workspace', json=request).status_code == 400
    request['personas'] = [dict(name='Lan', need='Chọn sổ')]
    app.state.store.state['brand']['voice'] = 'Giọng văn đã đổi'
    assert client.post('/api/brand-profiles/from-workspace', json=request).status_code == 409
    assert client.get('/api/brand-profiles').json()['items'] == []
    login(client, 'writer')
    assert client.post('/api/brand-profiles/from-workspace', json=request).status_code == 403


@pytest.mark.parametrize('role', ['writer', 'reviewer'])
def test_permissions_and_missing_provider_do_not_fallback(tmp_path, role):
    app, client = make_client(tmp_path)
    assert client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF}).status_code == 503
    login(client, role)
    assert client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF}).status_code == 403
    assert client.post('/api/brand-profiles', json={'profile': complete_profile(), 'expectedVersion': 0}).status_code == 403
    assert client.get('/api/brand-profiles').json()['items'] == []
    assert client.post('/api/articles/a1/editor-review', json={'score': 100}).status_code == 403


def test_reject_bad_provenance_and_stale_activation(tmp_path):
    app, client = make_client(tmp_path)
    document = complete_profile()
    bad = copy.deepcopy(document)
    bad['provenance'][0]['quote'] = 'Fabricated quote'
    assert client.post('/api/brand-profiles', json={'profile': bad, 'expectedVersion': 0}).status_code == 400
    save(client, document)
    preview = client.get(path(document) + '/preview').json()
    app.state.store.state['brand']['tagline'] += ' changed'
    app.state.store.save()
    assert client.post(path(document) + '/activate', json={'confirm': True, 'expectedBrandHash': preview['baseBrandHash']}).status_code == 409
    assert app.state.store.state.get('brandProfileRef') is None
    assert client.post(path(document) + '/activate', json={'confirm': False, 'expectedBrandHash': preview['baseBrandHash']}).status_code == 400


def test_claim_status_cannot_be_promoted_by_http_import(tmp_path):
    app, client = make_client(tmp_path)
    document = complete_profile()
    quote = 'Sản phẩm có chất lượng được người dùng tự khai.'
    document['sources'].append({'id': 'claims', 'kind': 'brief', 'reference': 'user:claim', 'text': quote})
    document['attributes']['claims'] = [{'text': quote, 'status': 'supported', 'evidence_refs': ['unverified-ref']}]
    document['provenance'].append({'path': '/attributes/claims/0/text', 'source_id': 'claims', 'quote': quote, 'start': 0, 'end': len(quote)})
    record = save(client, document)
    assert record['profile']['attributes']['claims'][0]['status'] == 'unverified'
    assert record['submittedProfile']['attributes']['claims'][0]['status'] == 'supported'
    assert activate(client, document).json()['brand']['approvedClaims'] == []


def test_activation_rollback_restores_workspace_and_audit(tmp_path, monkeypatch):
    app, client = make_client(tmp_path)
    document = complete_profile()
    save(client, document)
    original = copy.deepcopy(app.state.store.state)
    generation = app.state.store.generation
    audit_count = len(app.state.store.n5.audits())
    def fail(db):
        raise RuntimeError('Simulated disk/transaction failure')
    monkeypatch.setattr(app.state.store, '_write_state', fail)
    # TestClient intentionally re-raises unexpected server exceptions.
    with pytest.raises(RuntimeError):
        activate(client, document)
    assert app.state.store.state == original and app.state.store.generation == generation
    assert len(app.state.store.n5.audits()) == audit_count


def test_analysis_does_not_hold_workspace_lock_or_overwrite_newer_profile(tmp_path):
    started, released = threading.Event(), threading.Event()
    class Slow(DemoBriefClient):
        origin = 'fixture'
        def json(self, **kwargs):
            started.set()
            assert released.wait(10)
            return super().json(**kwargs)
    app, client = make_client(tmp_path, Slow())
    first = complete_profile()
    save(client, first)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, '/api/brand-profiles/analyze', json={
            'brief': DEMO_BRIEF, 'profileId': first['id'], 'expectedVersion': 1})
        assert started.wait(10)
        other = TestClient(app, base_url='http://localhost')
        login(other)
        assert other.get('/api/workspace').status_code == 200
        second = complete_profile(2)
        save(other, second)
        released.set()
        assert future.result().status_code == 409
    assert client.get(path(second)).json()['profile'] == second


def test_newsroom_and_brief_profiles_never_replace_each_other(tmp_path):
    class Fixture(DemoBriefClient):
        origin = 'fixture'

    _, client = make_client(tmp_path, Fixture())
    current = client.get('/api/brand-profiles/from-workspace').json()
    first = client.post('/api/brand-profiles/from-workspace', json={
        'expectedBrandHash': current['brandHash'], 'personas': [{'name': 'Lan', 'need': 'Cần chọn trà dễ pha.'}]}).json()['profile']

    def analyze(expected):
        return client.post('/api/brand-profiles/analyze', json={
            'brief': DEMO_BRIEF, 'profileId': first['id'], 'expectedVersion': expected})

    def edit(document, tagline):
        return client.post(path(document) + '/edit', json={'attributes': {'tagline': tagline}})

    brief = analyze(1).json()['profile']
    assert brief['version'] == 2
    # The newsroom profile stays editable after a brief, and the brief stays the latest of its own kind.
    edited = edit(first, 'Trà cho ngày mới').json()['profile']
    assert edited['version'] == 3 and edited['attributes']['name'] == first['attributes']['name']
    assert client.get(path(brief)).json()['profile'] == brief
    assert edit(first, 'Ghi đè bản cũ').status_code == 409
    # A new brief can start from either profile; only an outdated one is refused.
    assert analyze(1).status_code == 409
    again = analyze(3).json()['profile']
    assert again['version'] == 4
    assert edit(brief, 'Sửa brief cũ').status_code == 409
    changed = edit(again, 'Từ brief').json()['profile']
    assert changed['version'] == 5
    items = client.get('/api/brand-profiles').json()['items']
    assert [(item['version'], item['source']) for item in items] == [
        (1, 'newsroom'), (2, 'brief'), (3, 'newsroom'), (4, 'brief'), (5, 'brief')]
    assert client.get(path(edited)).json()['profile'] == edited


def test_api_errors_safely_preserve_limits_and_b02_failures(tmp_path):
    class Broken:
        def json(self, **kwargs):
            raise RuntimeError('sensitive-client-secret')
    app, client = make_client(tmp_path, Broken())
    result = client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF})
    assert result.status_code == 502 and 'sensitive-client-secret' not in result.text
    assert client.post('/api/brand-profiles/analyze', json={'brief': ''}).status_code == 400
    assert client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF, 'activate': True}).status_code == 400
    assert client.post('/api/brand-profiles/analyze', content='x' * 65537).status_code == 413
    assert client.get('/api/brand-profiles').json()['items'] == []


def test_website_suggest_then_save_selected_excerpts(tmp_path, monkeypatch):
    from backend.domains.brand import website_enrichment

    url = 'https://example.org/san-pham'
    excerpt = 'Kệ nâng màn hình làm từ gỗ cao su.'
    slogan = 'Thêm chỗ trên bàn làm việc.'

    class Fetcher:
        def __init__(self, domains):
            assert domains == ['example.org', 'www.example.org']

        def fetch(self, requested):
            assert requested == url
            return {'finalUrl': url, 'content': f'{slogan}\n{excerpt}'}

    class Suggestions:
        calls = 0

        def json(self, **request):
            self.calls += 1
            payload = json.loads(request['user'])
            assert payload['website_excerpts'] == {'1': slogan, '2': excerpt}
            if self.calls == 1:
                return {'data': {'result': []}}
            assert payload['repair_issues']
            return {'data': {'description': 0, 'tagline': 1, 'products': [2]}}

    monkeypatch.setattr(website_enrichment, 'PageFetcher', Fetcher)
    ai = Suggestions()
    _, client = make_client(tmp_path, ai)
    profile = complete_profile()
    source = {'id': 'domain-proof', 'kind': 'clarification', 'reference': 'fixture:domain', 'text': 'example.org'}
    profile['sources'].append(source)
    profile['attributes']['website_domains'] = ['example.org']
    profile['provenance'].append(dict(path='/attributes/website_domains/0', source_id=source['id'],
                                      quote=source['text'], start=0, end=len(source['text'])))
    profile['missing_info'] = [field for field in profile['missing_info'] if field != 'website_domains']
    profile['clarification_questions'] = [item for item in profile['clarification_questions']
                                          if item['field'] != 'website_domains']
    save(client, profile)
    endpoint = path(profile) + '/website'

    assert client.post(endpoint, json={'url': 'https://other.example.org/'}).status_code == 400
    assert ai.calls == 0
    preview = client.post(endpoint, json={'url': url})
    assert preview.status_code == 200, preview.text
    assert [item['text'] for item in preview.json()['suggestions']] == [slogan, excerpt]
    assert len(client.get('/api/brand-profiles').json()['items']) == 1
    assert client.post(endpoint, json={'url': url, 'selected': [
        {'field': 'products', 'text': 'Tuyên bố do model tự thêm.'},
    ]}).status_code == 409

    saved = client.post(endpoint, json={'url': url, 'selected': [{'field': 'products', 'text': excerpt}]})
    assert saved.status_code == 200, saved.text
    updated = saved.json()['profile']
    validate_contract('BrandProfile', updated)
    assert updated['attributes']['products'] == [excerpt]
    assert updated['attributes']['tagline'] == profile['attributes']['tagline']
    assert updated['version'] == 2 and updated['sources'][-1]['reference'] == url
    assert client.get(path(profile)).json()['profile'] == profile
    assert client.post(endpoint, json={'url': url}).status_code == 409
    assert ai.calls == 2
    carried = website_enrichment.carry_website_sources(copy.deepcopy(profile), updated)
    validate_contract('BrandProfile', carried)
    assert carried['attributes']['products'] == [excerpt]


@pytest.mark.parametrize('answer_page,expected_count', [(2, 2), (8, 5)])
def test_website_discovery_follows_only_relevant_internal_links_with_a_five_page_cap(monkeypatch, answer_page, expected_count):
    from backend.domains.brand import website_enrichment as website

    root = 'https://example.org/'
    seen = []
    profile = {'attributes': {'website_domains': ['example.org']}, 'missing_info': ['products']}

    def read(profile, url, *, include_links):
        assert include_links
        seen.append(url)
        return {'url': url, 'links': [
            ('https://elsewhere.org/products', 'Sản phẩm'),
            ('/ve-chung-toi', 'Về chúng tôi'),
            (f'/san-pham/{len(seen)}#category', 'Sản phẩm'),
        ]}

    def suggest(profile, page, client):
        return [{'field': 'products', 'text': 'Bộ sản phẩm mẫu', 'current': []}] if len(seen) == answer_page else []

    monkeypatch.setattr(website, 'read_website', read)
    monkeypatch.setattr(website, 'suggest_website', suggest)
    preview = website.discover_website(profile, root, object())
    assert len(seen) == expected_count and preview['sources'] == seen
    assert seen[0] == root and seen[1] == root + 'san-pham/1'
    assert all(url.startswith(root) and '#' not in url for url in seen)
    if answer_page == 2:
        assert preview['suggestions'][0]['url'] == seen[-1]
    else:
        assert preview['suggestions'] == []


def test_website_discovery_uses_sitemap_when_homepage_has_no_links(monkeypatch):
    from backend.domains.brand import website_enrichment as website

    root = 'https://example.org/'
    products = root + 'san-pham/cafe'
    seen = []
    metadata = []

    def read(profile, url, *, include_links):
        seen.append(url)
        return {'url': url, 'links': []}

    def get(fetcher, url, deadline):
        metadata.append(url)
        if url.endswith('/robots.txt'):
            return 200, {}, b'Sitemap: https://outside.example.org/sitemap.xml'
        return 200, {}, b'<urlset><url><loc>https://example.org/san-pham/cafe</loc></url></urlset>'

    def suggest(profile, page, client):
        return [{'field': 'products', 'text': 'Cà phê mẫu', 'current': []}] if page['url'] == products else []

    monkeypatch.setattr(website, 'read_website', read)
    monkeypatch.setattr(website.PageFetcher, '_get', get)
    monkeypatch.setattr(website, 'suggest_website', suggest)
    profile = {'attributes': {'website_domains': ['example.org']}, 'missing_info': ['products']}
    preview = website.discover_website(profile, root, object())
    assert metadata == [root + 'robots.txt', root + 'sitemap.xml']
    assert seen == [root, products]
    assert preview['suggestions'][0]['url'] == products


def test_website_discovery_uses_domain_search_when_local_links_are_unavailable(monkeypatch):
    from backend.domains.brand import website_enrichment as website

    root = 'https://example.org/'
    product = root + 'san-pham/cafe'
    seen = []

    def read(profile, url, *, include_links):
        seen.append(url)
        return {'url': url, 'links': []}

    def lookup(query, *, domains):
        assert query == 'site:example.org danh mục sản phẩm'
        assert domains == ['example.org', 'www.example.org']
        return ['https://other.example.org/products', product], False

    def suggest(profile, page, client):
        return [{'field': 'products', 'text': 'Cà phê mẫu', 'current': []}] if page['url'] == product else []

    monkeypatch.setattr(website, 'read_website', read)
    monkeypatch.setattr(website.PageFetcher, 'sitemap_pages', lambda self, url: [])
    monkeypatch.setattr(website, 'suggest_website', suggest)
    profile = {'attributes': {'website_domains': ['example.org']}, 'missing_info': ['products']}
    preview = website.discover_website(profile, root, object(), lookup=lookup)
    assert seen == [root, product]
    assert preview['suggestions'][0]['url'] == product


def test_manual_edit_adds_and_renames_competitors(tmp_path):
    # B03 navigational rows outside the brand budget may only target declared competitors,
    # so a workspace profile without them (Mây Rang, 05/12/2026) needs a way to add them.
    _, client = make_client(tmp_path)
    first = complete_profile()
    save(client, first)
    endpoint = path(first) + '/edit'
    for invalid in ([dict(name='', aliases=[])], [dict(name='Lá Xanh')], [dict(name='Lá Xanh', aliases=['lá xanh'])],
                    [dict(name='Lá Xanh', aliases=[]), dict(name='lá xanh', aliases=[])],
                    [dict(id='competitor-unknown', name='Lá Xanh', aliases=[])]):
        assert client.post(endpoint, json={'attributes': {'competitors': invalid}}).status_code == 400
    response = client.post(endpoint, json={'attributes': {'competitors': [dict(name='Lá Xanh', aliases=['LX'])]}})
    assert response.status_code == 200, response.text
    edited = response.json()['profile']
    validate_contract('BrandProfile', edited)
    competitor = edited['attributes']['competitors'][0]
    assert competitor['name'] == 'Lá Xanh' and competitor['aliases'] == ['LX'] and competitor['id'].startswith('competitor-')
    cited = {p['path'] for p in edited['provenance']}
    assert {'/attributes/competitors/0/name', '/attributes/competitors/0/aliases/0'} <= cited
    renamed = client.post(path(edited) + '/edit', json={'attributes': {'competitors': [
        dict(id=competitor['id'], name='Lá Xanh', aliases=[]), dict(name='Trà Mây', aliases=[])]}})
    assert renamed.status_code == 200, renamed.text
    third = renamed.json()['profile']
    validate_contract('BrandProfile', third)
    assert [row['name'] for row in third['attributes']['competitors']] == ['Lá Xanh', 'Trà Mây']
    assert third['attributes']['competitors'][0]['id'] == competitor['id']


def test_clarification_answers_save_without_ai_and_are_labelled(tmp_path):
    """Answers on a profile without a brief go through the edit route, not the analyzer."""
    _, client = make_client(tmp_path)
    first = complete_profile()
    first['attributes']['claims'] = []
    first['attributes']['aliases'] = []
    save(client, first)
    endpoint = path(first) + '/edit'
    assert client.post(endpoint, json={'attributes': {'aliases': ['Trà X']}, 'source': 'other'}).status_code == 400
    assert client.post(endpoint, json={'attributes': {'aliases': ['A', 'a']}, 'source': 'clarification'}).status_code == 400
    response = client.post(endpoint, json={'source': 'clarification', 'attributes': {
        'aliases': ['Trà X'], 'claims': ['Số 1 Việt Nam'],
        'website_domains': [*first['attributes']['website_domains'], 'https://www.traxanh.vn/gioi-thieu']}})
    assert response.status_code == 200, response.text
    edited = response.json()['profile']
    validate_contract('BrandProfile', edited)
    attrs = edited['attributes']
    assert attrs['aliases'] == ['Trà X']
    assert attrs['claims'] == [dict(text='Số 1 Việt Nam', status='unverified', evidence_refs=[])]
    assert attrs['website_domains'][-1] == 'www.traxanh.vn'
    assert 'aliases' not in edited['missing_info'] and 'claims' not in edited['missing_info']
    source = edited['sources'][-1]
    assert source['kind'] == 'clarification' and source['reference'] == 'user:clarification'
    assert source['id'].startswith('clarification-')
    quotes = {p['path']: p['quote'] for p in edited['provenance'] if p['source_id'] == source['id']}
    assert quotes['/attributes/claims/0/text'] == 'Số 1 Việt Nam'
    assert all(source['text'][p['start']:p['end']] == p['quote'] for p in edited['provenance'] if p['source_id'] == source['id'])
    # Earlier citations, including those of the website list that gained an item, stay as they were.
    assert all(p in edited['provenance'] for p in first['provenance'])
