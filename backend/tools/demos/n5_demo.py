"""Run `python -m backend.tools.demos.n5_demo`: isolated offline evidence, never a live CMS/provider.

Uses the existing labelled demo article and a fake EditorReview. This demonstrates
N5 contracts only; it is not an evaluation of writing or fact-checking quality.
"""
import json
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.agent.content import content_hash
from backend.domains.publishing.contracts import attach_editor_review
from backend.integrations.wordpress.connection import WordPressConfig


def run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    site = {'id': '77', 'url': 'https://offline-demo.wordpress.com'}
    remote = {}
    calls = {'reads': 0, 'writes': 0, 'realNetworkCalls': 0}

    def transport(request):
        assert request.url.host == 'public-api.wordpress.com'
        if request.method == 'GET':
            calls['reads'] += 1
            if remote:
                return httpx.Response(200, json=remote)
            return httpx.Response(404, json={'error': 'unknown_post'})
        calls['writes'] += 1
        values = {key: value[0] for key, value in parse_qs(request.content.decode(), keep_blank_values=True).items()}
        remote.update(ID=100, URL=site['url'] + '/?p=100', modified='offline-version-1', **values)
        # Demonstrate the hard case: remote accepted the write, response was lost.
        raise httpx.ReadTimeout('Offline simulated lost response', request=request)

    config = WordPressConfig(publish_site_id=site['id'], publish_site_url=site['url'], allow_fixture_publish=True)
    app = create_app(directory / 'workspace.sqlite3', wordpress_config=config,
                     wordpress_transport=httpx.MockTransport(transport))
    app.state.wordpress._token = 'offline-only-token'
    app.state.wordpress._site = {**site, 'name': 'Offline demo'}
    store = app.state.store
    store.state['brand']['schemaProfile'] = {
        'author': {'@type': 'Person', 'name': 'Tác giả fixture offline'},
        'publisher': {'@type': 'Organization', 'name': store.state['brand']['name']}}
    article = store.state['articles'][0]
    article['createdBy'] = 'user'
    store.save()
    revision = app.state.n5.current(article)
    attach_editor_review(store, 'a1', {
        'id': 'offline-editor', 'revisionId': revision, 'contentHash': content_hash(article),
        'score': 90, 'verdict': 'pass', 'compliance': True, 'issues': [],
        'method': 'fixture', 'rubricVersion': 'demo-only-not-model-performance',
        'items': [{'rule_id': f'fixture-{i}', 'group': ['seo', 'geo', 'brand', 'compliance'][i % 4],
                   'passed': True, 'method': 'rule' if i % 2 == 0 else 'llm', 'location': 'article',
                   'message': 'Fixture checklist item, not a real Editor judgement.', 'suggestion': ''}
                  for i in range(15)]})
    with closing(TestClient(app, base_url='http://localhost')) as client:
        def call(method, path, body=None):
            response = client.request(method, '/api/' + path, json=body)
            if response.status_code != 200:
                raise RuntimeError(f'{path}: {response.status_code}: {response.text}')
            return response.json()

        def login(role):
            call('POST', 'auth/login', {'username': role, 'password': '123'})

        login('user')
        submission = call('POST', 'articles/a1/submit', {'revisionId': revision})
        login('user2')
        decision = call('POST', 'articles/a1/decide', {
            'revisionId': revision, 'submissionId': submission['submissionId'],
            'decision': 'approve', 'reason': 'Kiểm tra hợp đồng fixture offline'})
        login('user')
        schema = call('POST', 'articles/a1/schema', {'revisionId': revision})
        assert schema['valid']
        job = call('POST', 'articles/a1/publication', {
            'revisionId': revision, 'site': site, 'requestId': 'offline-demo-request', 'action': 'publish'})
        login('user2')
        blocked = client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code
        writes_before_confirmation = calls['writes']
        login('user2')
        call('POST', 'publication-jobs/' + job['id'] + '/confirm', {
            'payloadHash': job['payloadHash'], 'reason': 'Xác nhận đích và payload mô phỏng'})
        uncertain = call('POST', 'publication-jobs/' + job['id'] + '/execute')
        resolved = call('POST', 'publication-jobs/' + job['id'] + '/reconcile')
        evidence = {
            'label': 'Offline fixtures and MockTransport only; not live WordPress/LLM performance',
            'revisionId': revision, 'schema': schema, 'submissionId': submission['submissionId'],
            'decision': decision, 'blockedBeforeConfirmationHTTP': blocked,
            'afterLostResponse': uncertain['state'], 'afterReconciliation': resolved,
            'calls': calls, 'audit': call('GET', 'articles/a1/audit'),
            'revisionCount': len(store.n5.revisions('a1')),
            'writesBeforeConfirmation': writes_before_confirmation,
        }
        return evidence


def main():
    directory = Path('.local/n5-demo') / uuid4().hex[:12]
    evidence = run(directory)
    blocked = evidence['blockedBeforeConfirmationHTTP']
    uncertain = evidence['afterLostResponse']
    resolved = evidence['afterReconciliation']['state']
    calls = evidence['calls']
    schema = evidence['schema']
    assert blocked == 409 and evidence['writesBeforeConfirmation'] == 0
    assert uncertain == 'uncertain'
    assert resolved == 'succeeded' and calls['writes'] == 1
    (directory / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    (directory / 'jsonld.json').write_text(json.dumps(schema['jsonld'], ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'label': evidence['label'], 'evidence': str(directory / 'evidence.json'),
                      'beforeConfirmationHTTP': blocked, 'afterLostResponse': uncertain,
                      'afterReconciliation': resolved, 'calls': calls}, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
