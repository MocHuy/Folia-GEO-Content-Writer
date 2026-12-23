"""UC-10 fault/permission contracts with a stateful WordPress stub. No live CMS."""
import copy
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.agent.content import content_hash, evidence_hash, stamp_demo, touch
from backend.agent.writer import article_steps
from backend.domains.publishing.contracts import attach_editor_review
from backend.domains.publishing.publishing_service import calculate_report_binding, content_binding
from backend.integrations.wordpress.connection import WordPressConfig
from backend.shared.crypto_utils import digest


SITE = {'id': '77', 'url': 'https://n5-example.wordpress.com'}


class FakeWordPress:
    """Can accept a write and then lose its response, like a real network timeout."""
    def __init__(self):
        self.posts = {}
        self.writes = 0
        self.reads = 0
        self.timeout_after_write = False
        self.timeout_before_write = False
        self.strip_markup = False
        self.strip_marker = False
        self.redirect = False
        self.image_alt = 'Chén trà đặt trên bàn gỗ'

    def __call__(self, request):
        assert request.url.host == 'public-api.wordpress.com'
        assert request.headers['authorization'] == 'Bearer n5-stub-token'
        resource = request.url.path.removeprefix('/rest/v1.1/sites/77/')
        if resource in {'categories', 'tags'}:
            assert request.method == 'GET'
            data = {'categories': [{'ID': 12, 'name': 'Trà'}], 'tags': [{'ID': 20, 'name': 'Thử trà'}]}
            return httpx.Response(200, json={resource: data[resource]})
        if resource.startswith('media/'):
            assert request.method == 'GET'
            if resource != 'media/55':
                return httpx.Response(404, json={})
            return httpx.Response(200, json={'ID': 55, 'URL': 'https://media.example/tra.jpg', 'mime_type': 'image/jpeg',
                                            'alt': self.image_alt})
        prefix = '/rest/v1.1/sites/77/posts/'
        assert request.url.path.startswith(prefix)
        suffix = request.url.path.removeprefix(prefix)
        assert request.url.params['context'] == 'edit'
        if request.method == 'GET':
            self.reads += 1
            if suffix.startswith('slug:'):
                post = next((p for p in self.posts.values() if p['slug'] == suffix[5:]), None)
            else:
                post = self.posts.get(suffix)
            return httpx.Response(200, json=post) if post else httpx.Response(404, json={'error': 'unknown_post'})
        assert request.method == 'POST'
        self.writes += 1
        if self.redirect:
            return httpx.Response(302, headers={'Location': 'https://forbidden.example'})
        if self.timeout_before_write:
            raise httpx.ReadTimeout('stub timeout with sensitive text', request=request)
        values = {key: vals[0] for key, vals in parse_qs(request.content.decode(), keep_blank_values=True).items()}
        if suffix == 'new':
            post_id = str(len(self.posts) + 100)
            post = {'ID': int(post_id), 'URL': SITE['url'] + '/?p=' + post_id, **values}
        else:
            post_id = suffix.split('/')[0]
            post = {**self.posts[post_id], **values}
            if suffix.endswith('/delete'):
                post['status'] = 'trash'
        if 'featured_image' in values:
            post['post_thumbnail'] = {'ID': int(values['featured_image'])}
        for field in ('categories', 'tags'):
            if field in values:
                post[field] = {value: {'ID': int(value)} for value in values[field].split(',')}
        post['modified'] = 'version-' + str(self.writes)
        stored = post.copy()
        if self.strip_markup:
            stored['content'] = re.sub(r'\n<script type="application/ld\+json">.*?</script>', '', stored['content'], flags=re.S)
        if self.strip_marker:
            stored['content'] = stored['content'].rsplit('\n<!-- folio-action:', 1)[0]
        self.posts[post_id] = stored
        if self.timeout_after_write:
            raise httpx.ReadTimeout('accepted remotely then response lost', request=request)
        return httpx.Response(200, json=post)


def login(client, role):
    assert client.post('/api/auth/login', json={'username': {'writer': 'user', 'reviewer': 'user2'}.get(role, role), 'password': '123'}).status_code == 200


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def prepare(tmp_path, *, fixture=True, website_domains=(), **config_options):
    remote = FakeWordPress()
    config = WordPressConfig(publish_site_id=SITE['id'], publish_site_url=SITE['url'],
                             allow_fixture_publish=fixture, **config_options)
    app = create_app(tmp_path / 'workspace.sqlite3', wordpress_config=config, wordpress_transport=httpx.MockTransport(remote))
    app.state.wordpress._token = 'n5-stub-token'
    app.state.wordpress._site = {**SITE, 'name': 'Offline N5 site'}
    store = app.state.store
    if website_domains:
        store.state['brand']['websiteDomains'] = list(website_domains)
    store.state['brand']['schemaProfile'] = {
        'author': {'@type': 'Person', 'name': 'Tác giả fixture'},
        'publisher': {'@type': 'Organization', 'name': store.state['brand']['name']}}
    article = store.state['articles'][0]
    article['createdBy'] = 'user'
    store.save()
    revision_id = app.state.n5.current(article)
    attach_editor_review(store, article['id'], {
        'id': 'editor-fixture-1', 'revisionId': revision_id, 'contentHash': content_hash(article),
        'score': 90, 'verdict': 'pass', 'compliance': True,
        'rubricVersion': 'n5-test-only', 'method': 'fixture', 'issues': []})
    client = TestClient(app, base_url='http://localhost')
    login(client, 'writer')
    # Arrange a precomputed fixture; HTTP ordering is exercised in the v3 tests.
    from backend.domains.publishing.schema import generate
    schema = generate(article, store.state['brand'], revision_id)
    article['schemaResult'] = schema
    store.save()
    assert schema['valid'], schema['errors']
    return app, client, remote, revision_id


def approve_content(client, revision_id):
    login(client, 'writer')
    submission = ok(client.post('/api/articles/a1/submit', json={'revisionId': revision_id}))
    assert submission['gateReasons'] == []
    login(client, 'reviewer')
    return ok(client.post('/api/articles/a1/decide', json={
        'revisionId': revision_id, 'submissionId': submission['submissionId'],
        'decision': 'approve', 'reason': 'Đã xem đủ báo cáo fixture'}))


def proposal(client, revision_id, action='publish', request_id='request-one', remote_id=None, **extra):
    login(client, 'writer')
    payload = {'revisionId': revision_id, 'action': action, 'site': SITE, 'requestId': request_id, **extra}
    if remote_id:
        payload['remoteId'] = remote_id
    response = client.post('/api/articles/a1/publication', json=payload)
    # Preparing a request does not send it. Only the reviewer executes CMS writes.
    login(client, 'reviewer')
    return response


def confirm(client, job):
    login(client, 'reviewer')
    return client.post('/api/publication-jobs/' + job['id'] + '/confirm', json={
        'payloadHash': job['payloadHash'], 'reason': 'Xác nhận đúng site, bản và thao tác'})


def test_approved_publish_and_duplicate_execute_one_write(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    assert job['state'] == 'awaiting_approval' and remote.writes == 0
    assert client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code == 409
    ok(confirm(client, job))
    result = ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))
    assert result['state'] == 'succeeded' and result['result']['status'] == 'publish'
    assert result['result']['url'].startswith(SITE['url'])
    ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))
    assert remote.writes == 1
    audit = ok(client.get('/api/articles/a1/audit'))
    assert any(item['action'] == 'publication-decision' and item['actor'] == 'user2' for item in audit)
    assert any(item.get('url') == result['result']['url'] for item in audit)
    data = (tmp_path / 'workspace.sqlite3').read_bytes()
    assert b'n5-stub-token' not in data


def test_metadata_is_site_bound_confirmed_and_reconciled_after_timeout(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    options = '/api/articles/a1/publication-options'
    assert client.get(options).status_code == 403
    approve_content(client, revision)
    catalog = ok(client.get(options))
    assert catalog['site'] == SITE and catalog['revisionId'] == revision
    assert [row['id'] for row in catalog['categories']] == [12]
    image = ok(client.get(options, params={'image_id': '55'}))['image']
    assert image['id'] == 55 and image['alt']
    assert client.get(options, params={'image_id': '99'}).status_code == 409
    assert proposal(client, revision, metadata={'categories': [20]}).status_code == 409
    assert proposal(client, revision, metadata={'linkIds': ['https://example.com/improvised']}).status_code == 409
    assert proposal(client, revision, metadata={'imageId': 'https://example.com/remote.jpg'}).status_code == 400
    job = ok(proposal(client, revision, metadata={'imageId': 55, 'categories': [12, 12], 'tags': [20]}))
    assert job['payload']['metadata'] == {'image': image, 'categories': [{'id': 12, 'name': 'Trà'}],
                                          'tags': [{'id': 20, 'name': 'Thử trà'}]}
    assert remote.writes == 0
    ok(confirm(client, job))
    remote.timeout_after_write = True
    endpoint = '/api/publication-jobs/' + job['id']
    assert ok(client.post(endpoint + '/execute'))['state'] == 'uncertain'
    post = next(iter(remote.posts.values()))
    assert post['featured_image'] == '55' and post['publicize'] == 'false'
    post['tags'], tags = {}, post['tags']
    assert ok(client.post(endpoint + '/reconcile'))['state'] == 'uncertain'
    post['tags'] = tags
    assert ok(client.post(endpoint + '/reconcile'))['state'] == 'succeeded'
    assert remote.writes == 1


def test_changed_image_alt_blocks_write_after_confirmation(tmp_path):
    _, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision, metadata={'imageId': 55}))
    ok(confirm(client, job))
    remote.image_alt = 'Ảnh đã đổi mô tả'
    response = client.post('/api/publication-jobs/' + job['id'] + '/execute')
    assert response.status_code == 409 and remote.writes == 0


def test_approval_rejects_changed_citation_number_order(tmp_path):
    from backend.domains.publishing.schema import generate

    app, client, remote, _ = prepare(tmp_path)
    store = app.state.store
    article, brand = store.state['articles'][0], store.state['brand']
    sid = article['sourceIds'][0]
    source = next(s for s in article['evidenceSources'] if s['id'] == sid)
    article['citations'] = [{'sourceId': sid, 'chunkId': source['chunks'][0]['id'],
                             'location': 'content.0.paragraphs.0'}]
    touch(article)
    stamp_demo(article)
    revision = app.state.n5.current(article)
    attach_editor_review(store, article['id'], {
        'id': 'editor-with-citation', 'revisionId': revision, 'contentHash': content_hash(article),
        'score': 90, 'verdict': 'pass', 'compliance': True, 'rubricVersion': 'n5-test-only', 'method': 'fixture', 'issues': [],
    })
    article['schemaResult'] = generate(article, brand, revision)
    store.save()
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    # This field is not in the historical content hash. The approved snapshot still binds it.
    article['sourceIds'] = list(reversed(article['sourceIds']))
    store.save()
    assert app.state.n5.current(article) == revision
    assert confirm(client, job).status_code == 409
    assert remote.writes == 0


def test_existing_slug_collision_is_not_overwritten(tmp_path):
    _, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    remote.posts['100'] = {'ID': 100, 'slug': job['payload']['body']['slug'],
                           'URL': SITE['url'] + '/existing/', 'title': 'Bài thuộc tác giả khác',
                           'content': 'Không được ghi đè', 'status': 'publish'}
    ok(confirm(client, job))
    endpoint = '/api/publication-jobs/' + job['id']
    assert client.post(endpoint + '/execute').status_code == 409
    assert remote.writes == 0 and remote.posts['100']['content'] == 'Không được ghi đè'
    response = proposal(client, revision, action='update', remote_id='100', request_id='no-rename', slug='changed')
    assert response.status_code == 400 and remote.posts['100']['URL'].endswith('/existing/')


def test_rejection_withdrawal_and_stale_submissions_cannot_publish(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    submitted = ok(client.post('/api/articles/a1/submit', json={'revisionId': revision}))
    ok(client.post('/api/articles/a1/withdraw', json={'revisionId': revision, 'submissionId': submitted['submissionId']}))
    login(client, 'reviewer')
    stale = {'revisionId': revision, 'submissionId': submitted['submissionId'], 'decision': 'approve', 'reason': 'Đã kiểm tra'}
    assert client.post('/api/articles/a1/decide', json=stale).status_code == 409
    login(client, 'writer')
    new = ok(client.post('/api/articles/a1/submit', json={'revisionId': revision}))
    login(client, 'reviewer')
    ok(client.post('/api/articles/a1/decide', json={**stale, 'submissionId': new['submissionId'], 'decision': 'reject'}))
    assert proposal(client, revision).status_code == 409 and remote.writes == 0


@pytest.mark.parametrize('change', ['disclosure', 'editor', 'schema', 'verification', 'content'])
def test_missing_or_stale_artifact_blocks_before_any_cms_call(tmp_path, change):
    app, client, remote, revision = prepare(tmp_path)
    article = app.state.store.state['articles'][0]
    if change == 'disclosure':
        article['aiDisclosure'] = False
    elif change == 'editor':
        article['editorReview']['compliance'] = False
    elif change == 'schema':
        article['schemaResult']['jsonld']['@graph'][0]['aggregateRating'] = 5
    elif change == 'verification':
        article['verification']['complete'] = False
    else:
        article['title'] += ' changed'
    assert proposal(client, app.state.n5.current(article), action='draft').status_code == 409
    assert remote.writes == 0 and remote.reads == 0


def test_fixtures_not_allowed_by_default_and_no_editor_shortcut(tmp_path):
    app, client, remote, revision = prepare(tmp_path, fixture=False)
    assert proposal(client, revision, action='draft').status_code == 409
    assert client.post('/api/articles/a1/editor', json={'verdict': 'pass'}).status_code == 403
    assert remote.writes == 0


def test_forbidden_site_and_direct_writer_admin_publish_are_denied(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    login(client, 'writer')
    assert client.post('/api/publication-jobs/' + job['id'] + '/confirm', json={
        'payloadHash': job['payloadHash'], 'reason': 'Tự duyệt không hợp lệ'}).status_code == 403
    login(client, 'admin')
    assert client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code == 403
    login(client, 'writer')
    response = client.post('/api/articles/a1/publication', json={
        'revisionId': revision, 'site': {'id': '88', 'url': 'https://forbidden.example'},
        'action': 'publish', 'requestId': 'wrong-site'})
    assert response.status_code == 409 and remote.writes == 0
    app.state.wordpress._site = {'id': '88', 'url': 'https://forbidden.example'}
    assert proposal(client, revision).status_code == 403


def test_accepted_then_timeout_restart_reconcile_never_creates_duplicate(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    remote.timeout_after_write = True
    result = ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))
    assert result['state'] == 'uncertain' and remote.writes == 1
    assert client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code == 409
    restarted = create_app(tmp_path / 'workspace.sqlite3', wordpress_config=app.state.wordpress.config,
                           wordpress_transport=httpx.MockTransport(remote))
    restarted.state.wordpress._token = 'n5-stub-token'
    restarted.state.wordpress._site = {**SITE, 'name': 'stub'}
    second = TestClient(restarted, base_url='http://localhost')
    login(second, 'reviewer')
    recovered = ok(second.post('/api/publication-jobs/' + job['id'] + '/reconcile'))
    assert recovered['state'] == 'succeeded' and remote.writes == 1
    assert len(remote.posts) == 1


def test_timeout_with_no_post_stays_uncertain_and_blocks_alternate_job(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    remote.timeout_before_write = True
    assert ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))['state'] == 'uncertain'
    assert ok(client.post('/api/publication-jobs/' + job['id'] + '/reconcile'))['state'] == 'uncertain'
    other = ok(proposal(client, revision, request_id='another-request'))
    ok(confirm(client, other))
    assert client.post('/api/publication-jobs/' + other['id'] + '/execute').status_code == 409
    assert remote.writes == 1


def test_content_changed_before_confirmation_requires_new_decision(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    article = app.state.store.state['articles'][0]
    article['title'] += ' bản mới'
    touch(article)
    app.state.store.save()
    assert confirm(client, job).status_code == 409 and remote.writes == 0


def test_confirmed_old_revision_stays_immutable_but_requires_current_approval(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    original_title = job['payload']['body']['title']
    ok(confirm(client, job))
    article = app.state.store.state['articles'][0]
    article['title'] += ' Bản mới chưa duyệt'
    touch(article)
    app.state.store.save()
    response = client.post('/api/publication-jobs/' + job['id'] + '/execute')
    assert response.status_code == 409
    assert app.state.store.n5.job(job['id'])['payload']['body']['title'] == original_title
    assert remote.writes == 0


def test_draft_publish_update_slug_delete_and_remote_conflict(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    draft = ok(proposal(client, revision, action='draft', request_id='draft-request'))
    result = ok(client.post('/api/publication-jobs/' + draft['id'] + '/execute'))
    remote_id = result['result']['remoteId']
    assert result['result']['status'] == 'draft'
    assert remote.reads == 2  # Check the slug, then verify persisted markup by ID.
    approve_content(client, revision)
    publish = ok(proposal(client, revision, remote_id=remote_id, request_id='publish-request'))
    ok(confirm(client, publish))
    assert ok(client.post('/api/publication-jobs/' + publish['id'] + '/execute'))['result']['status'] == 'publish'
    update = ok(proposal(client, revision, action='update', remote_id=remote_id, request_id='update-request'))
    ok(confirm(client, update))
    ok(client.post('/api/publication-jobs/' + update['id'] + '/execute'))
    slug = ok(proposal(client, revision, action='slug', remote_id=remote_id, request_id='slug-request', slug='ten-moi'))
    ok(confirm(client, slug))
    assert ok(client.post('/api/publication-jobs/' + slug['id'] + '/execute'))['result']['slug'] == 'ten-moi'
    delete = ok(proposal(client, revision, action='delete', remote_id=remote_id, request_id='delete-request'))
    ok(confirm(client, delete))
    remote.posts[remote_id]['modified'] = 'external-edit'
    writes = remote.writes
    assert client.post('/api/publication-jobs/' + delete['id'] + '/execute').status_code == 409
    assert remote.writes == writes
    delete2 = ok(proposal(client, revision, action='delete', remote_id=remote_id, request_id='delete-new-request'))
    ok(confirm(client, delete2))
    assert ok(client.post('/api/publication-jobs/' + delete2['id'] + '/execute'))['result']['status'] == 'trash'


def test_two_reviewers_race_only_one_confirmation_wins(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    def decide(_):
        other = TestClient(app, base_url='http://localhost')
        return confirm(other, job).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, [1, 2])) == [200, 409]


@pytest.mark.parametrize('removed, field', [('strip_markup', 'markup'), ('strip_marker', 'marker')])
def test_removed_markup_is_not_reported_as_success(tmp_path, removed, field):
    app, client, remote, revision = prepare(tmp_path)
    job = ok(proposal(client, revision, action='draft'))
    assert job['payload']['jsonldEmbedded'] is True
    setattr(remote, removed, True)
    result = ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))
    assert result['state'] == 'uncertain'
    assert f'trường {field}.' in result['error']
    assert remote.writes == 1 and remote.reads == 2
    assert next(iter(remote.posts.values()))['status'] == 'draft'
    login(client, 'reviewer')
    result = ok(client.post('/api/publication-jobs/' + job['id'] + '/reconcile'))
    assert result['state'] == 'uncertain'
    assert f'trường {field}.' in result['reconcileReason']
    assert remote.writes == 1


def test_wordpress_without_embedding_preserves_gate_and_publishes_same_post(tmp_path):
    app, client, remote, revision = prepare(tmp_path, embed_jsonld=False)
    remote.strip_markup = True
    approval = approve_content(client, revision)
    assert ok(client.get('/api/wordpress/publication-config'))['embedJsonld'] is False
    article = app.state.store.state['articles'][0]
    schema = article['schemaResult']
    article['schemaResult'] = {**schema, 'valid': False}
    assert proposal(client, revision, action='draft').status_code == 409
    assert remote.reads == remote.writes == 0
    article['schemaResult'] = schema

    draft = ok(proposal(client, revision, action='draft', request_id='no-markup-draft'))
    assert draft['payload']['jsonldEmbedded'] is False
    assert draft['payload']['reportIds']['schema'] == schema['id']
    result = ok(client.post('/api/publication-jobs/' + draft['id'] + '/execute'))
    assert result['state'] == 'succeeded' and result['result']['status'] == 'draft'
    remote_id = result['result']['remoteId']
    publish = ok(proposal(client, revision, remote_id=remote_id, request_id='no-markup-publish'))
    assert publish['state'] == 'awaiting_approval' and publish['payload']['jsonldEmbedded'] is False
    assert client.post('/api/publication-jobs/' + publish['id'] + '/execute').status_code == 409
    assert remote.writes == 1
    ok(confirm(client, publish))
    result = ok(client.post('/api/publication-jobs/' + publish['id'] + '/execute'))
    assert result['state'] == 'succeeded' and result['result']['status'] == 'publish'
    assert result['result']['remoteId'] == remote_id
    assert len(remote.posts) == 1 and remote.writes == 2
    content = remote.posts[remote_id]['content']
    assert 'application/ld+json' not in content
    assert publish['payload']['marker'] in content
    assert 'Nội dung có AI hỗ trợ, được người dùng kiểm duyệt.' in content
    assert article['schemaResult'] == schema and article['n5ApprovalId'] == approval['id']


@pytest.mark.parametrize('after_confirmation', [False, True])
def test_embed_setting_change_blocks_pending_job(tmp_path, after_confirmation):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    if after_confirmation:
        ok(confirm(client, job))
    connection = app.state.wordpress
    connection.config = replace(connection.config, embed_jsonld=False)
    response = (client.post('/api/publication-jobs/' + job['id'] + '/execute')
                if after_confirmation else confirm(client, job))
    assert response.status_code == 409
    assert 'Cấu hình nhúng JSON-LD đã đổi' in response.json()['error']
    assert remote.writes == remote.reads == 0


def test_legacy_reject_revokes_n5_content_approval(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    login(client, 'reviewer')
    ok(client.post('/api/articles/a1/reject', json={'reason': 'Cần chỉnh sửa thêm'}))
    assert proposal(client, revision).status_code == 409
    assert remote.writes == 0


def test_profile_roles_schema_stale_request_and_regeneration(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    login(client, 'writer')
    profile = app.state.store.state['brand']['schemaProfile']
    assert client.put('/api/brand/schema-profile', json=profile).status_code == 403
    assert client.post('/api/articles/a1/schema', json={'revisionId': 'old'}).status_code == 409
    assert client.post('/api/articles/a1/schema', json={'revisionId': revision, 'mode': 'ai'}).status_code == 503
    ok(client.post('/api/articles/a1/schema', json={'revisionId': revision}))
    ok(client.post('/api/articles/a1/schema', json={'revisionId': revision}))
    login(client, 'admin')
    assert client.put('/api/brand/schema-profile', json={'author': 'invented'}).status_code == 400
    running = copy.deepcopy(app.state.store.state['articles'][0])
    running.update(id='a-running', status='writing', stageIndex=0)
    app.state.store.state['articles'].append(running)
    app.state.store.save()
    updated_profile = copy.deepcopy(profile)
    updated_profile['author']['name'] = 'Tác giả mới'
    ok(client.put('/api/brand/schema-profile', json=updated_profile))
    # Content verification must stay intact, running articles must stay untouched,
    # while stale JSON-LD schemaResult is cleared so schema is regenerated before publish.
    assert app.state.store.state['articles'][0].get('verification') is not None
    assert app.state.store.state['articles'][0].get('schemaResult') is None
    saved_running = next(a for a in app.state.store.state['articles'] if a['id'] == 'a-running')
    assert saved_running['status'] == 'writing'
    assert saved_running.get('verification') is not None
    assert remote.writes == 0


def test_schema_skips_citation_only_steps_without_changing_approved_revision(tmp_path):
    app, client, remote, _ = prepare(tmp_path)
    store = app.state.store
    article = store.state['articles'][0]
    items = ['[1]', 'Đặt ngón tay vào đất. [1] [2]', '[1]', '[1]', 'Kiểm tra độ ẩm. [1]']
    article['content'][0].update(format='steps', list=items)
    # Replicate persisted drafts produced before the Writer filtered bare citations.
    article['steps'] = [{'name': item, 'text': item} for item in items]
    stamp_demo(article)
    revision = app.state.n5.current(article)
    attach_editor_review(store, article['id'], {
        'id': 'editor-citation-only-steps', 'revisionId': revision, 'contentHash': content_hash(article),
        'score': 90, 'verdict': 'pass', 'compliance': True,
        'rubricVersion': 'n5-test-only', 'method': 'fixture', 'issues': []})
    store.save()
    approval = approve_content(client, revision)
    login(client, 'writer')
    result = ok(client.post('/api/articles/a1/schema', json={'revisionId': revision}))
    assert result['valid'], result['errors']
    steps = next(node['step'] for node in result['jsonld']['@graph'] if node['@type'] == 'HowTo')
    assert [step['text'] for step in steps] == [items[1], items[4]]
    assert [step['position'] for step in steps] == [1, 2]
    assert [step['text'] for step in article_steps(article['content'])] == [items[1], items[4]]
    saved = store.state['articles'][0]
    assert saved['steps'] == [{'name': item, 'text': item} for item in items]
    assert app.state.n5.current(saved) == revision
    assert saved['n5ApprovalId'] == approval['id']
    assert remote.writes == 0


def test_revision_and_bindings_survive_object_key_reordering(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approved = approve_content(client, revision)
    store = app.state.store
    article, brand = store.state['articles'][0], store.state['brand']
    reordered_article, reordered_brand = json.loads(json.dumps([article, brand], sort_keys=True))
    assert list(brand) != list(reordered_brand)
    assert content_binding(article, brand) == content_binding(reordered_article, reordered_brand)
    assert calculate_report_binding(article, brand) == calculate_report_binding(reordered_article, reordered_brand)
    store.state['brand'], store.state['articles'][0] = reordered_brand, reordered_article
    login(client, 'writer')
    state = ok(client.get('/api/articles/a1/submission'))
    assert state['revisionId'] == revision
    assert state['contentApproved'] and state['approvalId'] == approved['id']
    assert state['gateReasons'] == []
    assert remote.writes == 0


@pytest.mark.parametrize('change', [None, 'content', 'version', 'brand', 'evidence', 'verification', 'editor', 'submission'])
def test_legacy_approval_needs_original_submission_and_identical_snapshot(tmp_path, change):
    app, client, remote, revision = prepare(tmp_path)
    store, repo = app.state.store, app.state.store.n5
    article, brand = store.state['articles'][0], store.state['brand']
    legacy_revision = 'rev-' + digest({'articleId': article['id'], 'version': article['contentVersion'],
                                       'contentHash': content_hash(article), 'brandHash': digest(brand)})
    assert legacy_revision != revision
    article['editorReview']['revisionId'] = legacy_revision
    legacy_binding = digest({'content': content_hash(article), 'brand': digest(brand), 'evidence': evidence_hash(article),
                             'verification': article['verification'], 'editorReview': article['editorReview']})
    submission = repo.record('submission', article['id'], {
        'revisionId': legacy_revision, 'binding': legacy_binding, 'actor': 'user',
        'snapshot': article, 'brand': brand})
    approval = repo.record('content-decision', article['id'], {
        'revisionId': legacy_revision, 'binding': legacy_binding, 'submissionId': submission['id'],
        'decision': 'approve', 'actor': 'user2', 'reason': 'Duyệt snapshot mẫu'})
    article.update(n5SubmissionId=submission['id'], n5ApprovalId=approval['id'])
    article, brand = json.loads(json.dumps([article, brand], sort_keys=True))
    store.state['brand'], store.state['articles'][0] = brand, article
    if change == 'content':
        article['title'] += ' đã đổi'
    elif change == 'version':
        article['contentVersion'] += 1
    elif change == 'brand':
        brand['name'] += ' đã đổi'
    elif change == 'evidence':
        article.setdefault('evidenceSources', []).append({'id': 'different-source'})
    elif change == 'verification':
        article['verification']['complete'] = False
    elif change == 'editor':
        article['editorReview']['id'] += '-changed'
    elif change == 'submission':
        article['n5SubmissionId'] = 'different-submission'
    state = ok(client.get('/api/articles/a1/submission'))
    response = client.post('/api/articles/a1/schema', json={'revisionId': state['revisionId']})
    if change:
        assert not state['contentApproved'] and response.status_code == 409
    else:
        assert state['contentApproved'] and state['contentGateReasons'] == []
        assert state['revisionId'] == revision
        assert ok(response)['valid']
        assert ok(client.get('/api/articles/a1/submission'))['gateReasons'] == []
        assert repo.records('content-decision', article['id']) == [approval]
    assert remote.writes == 0


def test_schema_ai_network_does_not_hold_workspace_lock_and_rejects_stale_result(tmp_path):
    import threading
    from backend.domains.publishing.schema import build
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    login(client, 'writer')
    captured_article = copy.deepcopy(app.state.store.state['articles'][0])
    brand = copy.deepcopy(app.state.store.state['brand'])
    started, release = threading.Event(), threading.Event()
    class Stub:
        def json(self, **kwargs):
            started.set()
            assert release.wait(10)
            return {'data': build(captured_article, brand), 'usage': {}}
    app.state.n5.ai_client = Stub()
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(client.post, '/api/articles/a1/schema', json={'revisionId': revision, 'mode': 'ai'})
        assert started.wait(10)
        with app.state.store.lock:
            article = app.state.store.state['articles'][0]
            article['title'] += ' thay đổi trong lúc gọi'
            touch(article)
            app.state.store.save()
        release.set()
        assert request.result().status_code == 409


def test_reconciliation_detects_remote_content_tampering_even_with_marker(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    remote.timeout_after_write = True
    assert ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))['state'] == 'uncertain'
    post = next(iter(remote.posts.values()))
    post['content'] += '<p>Changed externally after write.</p>'
    assert ok(client.post('/api/publication-jobs/' + job['id'] + '/reconcile'))['state'] == 'uncertain'


def test_cancelled_job_cannot_execute_and_api_lists_remote_status(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    assert client.post('/api/publication-jobs/' + job['id'] + '/cancel', json={
        'payloadHash': 'different', 'reason': 'Hủy yêu cầu đã đổi'}).status_code == 409
    ok(client.post('/api/publication-jobs/' + job['id'] + '/cancel', json={
        'payloadHash': job['payloadHash'], 'reason': 'Hủy yêu cầu đã xác nhận'}))
    assert client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code == 409
    assert ok(client.get('/api/articles/a1/publication'))['items'][0]['state'] == 'cancelled'
    assert ok(client.get('/api/wordpress/publication-config'))['site'] == SITE
    assert remote.writes == 0


def test_content_decisions_are_single_use_under_concurrency(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    submission = ok(client.post('/api/articles/a1/submit', json={'revisionId': revision}))
    def decide(_):
        reviewer = TestClient(app, base_url='http://localhost')
        login(reviewer, 'reviewer')
        return reviewer.post('/api/articles/a1/decide', json={
            'revisionId': revision, 'submissionId': submission['submissionId'],
            'decision': 'approve', 'reason': 'Kiểm đủ báo cáo và phiên bản'}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, [1, 2])) == [200, 409]
    assert remote.writes == 0


def test_outbound_redirect_is_not_followed(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    remote.redirect = True
    assert client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code == 502
    assert app.state.store.n5.job(job['id'])['state'] == 'failed'
    assert remote.writes == 1 and not remote.posts


def test_wordpress_render_inherits_theme_and_preserves_approved_heading():
    from backend.integrations.wordpress.posts import WordPressPosts, render

    article = {
        'title': 'Dấu hiệu trà hoa nhẹ đạt chuẩn',
        'excerpt': 'Trà hoa nhẹ cho nước trong và mùi dịu.',
        'engine': 'ai',
        'content': [
            {
                'heading': 'Dấu hiệu trà hoa nhẹ đạt chuẩn',
                'level': 2,
                'paragraphs': [
                    'Trà hoa nhẹ cho nước trong và mùi dịu.',
                    'Quan sát dưới ánh sáng tự nhiên giúp dễ nhận biết.',
                ],
                'list': ['Nước trong', 'Hương dịu'],
            },
            {
                'heading': 'Bảng so sánh nhanh',
                'level': 2,
                'paragraphs': [],
                'table': [['Tiêu chí', 'Đạt chuẩn'], ['Màu nước', 'Vàng nhạt, trong']],
            },
        ],
    }
    rendered = render(article, {'@context': 'https://schema.org', '@graph': []}, embed_jsonld=False)
    assert 'style=' not in rendered and '<h1' not in rendered
    assert '<h2' in rendered and 'Bảng so sánh nhanh' in rendered
    assert rendered.count('Dấu hiệu trà hoa nhẹ đạt chuẩn') == 1
    assert rendered.count('Trà hoa nhẹ cho nước trong và mùi dịu.') == 1
    assert '<thead><tr><th scope="col">' in rendered and '<tbody>\n<tr><td>' in rendered
    assert 'application/ld+json' not in rendered

    marker = '<!-- folio-action:test -->'
    full_html = rendered + '\n' + marker
    # Fixture for harmless entity and table whitespace normalization in edit context.
    kses_html = full_html.replace('Bảng', 'B&#7843;ng').replace('<thead><tr>', '<thead>\r\n <tr>')
    posts = WordPressPosts(connection=None)
    payload = {
        'action': 'draft',
        'site': SITE,
        'desiredStatus': 'draft',
        'marker': marker,
        'jsonldEmbedded': False,
        'body': {'slug': 'folio-test', 'title': article['title'], 'content': full_html},
    }
    remote_post = {
        'ID': 123,
        'URL': SITE['url'] + '/?p=123',
        'status': 'draft',
        'slug': 'folio-test',
        'title': article['title'],
        'content': kses_html,
        'modified': 'v1',
    }
    res, mismatch = posts.verify_result(remote_post, payload)
    assert mismatch is None and res['remoteId'] == '123'
    # WordPress wp_unique_post_slug may append -2 when an earlier trashed/draft post used the base slug.
    dedup_post = {**remote_post, 'status': 'publish', 'slug': 'folio-test-2'}
    pub_payload = {**payload, 'action': 'publish', 'desiredStatus': 'publish'}
    res2, mismatch2 = posts.verify_result(dedup_post, pub_payload)
    assert mismatch2 is None and res2['slug'] == 'folio-test-2'
    # Explicit slug rename still requires an exact match, and unrelated slugs are rejected.
    slug_payload = {**pub_payload, 'action': 'slug'}
    assert posts.verify_result(dedup_post, slug_payload) == (None, 'slug')
    assert posts.verify_result({**dedup_post, 'slug': 'other-slug'}, pub_payload) == (None, 'slug')
    tampered = {**remote_post, 'content': kses_html + '<p>Injected</p>'}
    assert posts.verify_result(tampered, payload) == (None, 'content')


def test_stale_embed_uncertain_job_can_be_cancelled_after_policy_change(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    job = ok(proposal(client, revision, action='draft'))
    remote.strip_markup = True
    result = ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))
    assert result['state'] == 'uncertain'
    login(client, 'reviewer')
    # Before policy change, cancelling an uncertain job is still forbidden.
    assert client.post('/api/publication-jobs/' + job['id'] + '/cancel', json={
        'payloadHash': job['payloadHash'], 'reason': 'Thử hủy khi chính sách chưa đổi'
    }).status_code == 409
    # After disabling JSON-LD embed on the server, the stale markup-mismatched job can be cancelled.
    app.state.wordpress.config = replace(app.state.wordpress.config, embed_jsonld=False)
    cancelled = ok(client.post('/api/publication-jobs/' + job['id'] + '/cancel', json={
        'payloadHash': job['payloadHash'], 'reason': 'Hủy yêu cầu lỗi nhúng JSON-LD cũ'
    }))
    assert cancelled['state'] == 'cancelled'
    # Combined publication-state returns all panel fields in a single request.
    state = ok(client.get('/api/articles/a1/publication-state'))
    assert state['submission']['revisionId'] == revision
    assert state['config']['ready'] is True and state['config']['embedJsonld'] is False
    assert state['connection']['connected'] is True
    assert state['schema']['valid'] is True
    assert state['jobs'][0]['state'] == 'cancelled'
    assert state['profile']['publisher']['name'] == app.state.store.state['brand']['name']


def test_editor_review_from_before_schema_profile_stays_valid_for_approval(tmp_path):
    from backend.storage.publication_repository import revision_data

    app, client, remote, _ = prepare(tmp_path)
    store = app.state.store
    article = store.state['articles'][0]
    brand_without_sp = {k: v for k, v in store.state['brand'].items() if k != 'schemaProfile'}
    article['brandSnapshot'] = copy.deepcopy(brand_without_sp)
    # Simulate Bé Cám finishing while brandSnapshot had no schemaProfile yet,
    # before the owner filled in author/publisher in Đăng WordPress.
    article['editorReview']['revisionId'] = revision_data(article, brand_without_sp)['revisionId']
    store.save()

    state = ok(client.get('/api/articles/a1/submission'))
    assert state['contentGateReasons'] == []
    assert state['gateReasons'] == []

    # Real editorial brand edits (e.g. changing brand name) must still invalidate EditorReview.
    store.state['brand']['name'] += ' đổi tên'
    store.save()
    stale = ok(client.get('/api/articles/a1/submission'))
    assert any('EditorReview' in reason for reason in stale['contentGateReasons'])
