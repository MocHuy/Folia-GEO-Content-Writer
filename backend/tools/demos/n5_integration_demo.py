"""Offline N2->N5 candidate/version/activation demo; never calls an AI or CMS."""
import copy
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.tools.demos.brand_brief_demo import DEMO_BRIEF, DemoBriefClient


def main():
    directory = Path('.local/n5-integration-demo') / uuid4().hex[:12]
    directory.mkdir(parents=True)
    app = create_app(directory / 'workspace.sqlite3', brief_client=DemoBriefClient())
    client = TestClient(app, base_url='http://localhost')

    def call(method, route, body=None):
        response = client.request(method, '/api/' + route, json=body)
        if response.status_code != 200:
            raise RuntimeError(f'{route}: {response.status_code}: {response.text}')
        return response.json()

    call('POST', 'auth/login', {'username': 'admin', 'password': '123'})
    before = copy.deepcopy(app.state.store.state['brand'])
    analysis = call('POST', 'brand-profiles/analyze', {'brief': DEMO_BRIEF})
    first = analysis['profile']
    base = f"brand-profiles/{first['id']}/versions/"
    partial = call('GET', base + '1/preview')
    assert not partial['canActivate'] and app.state.store.state['brand'] == before
    # A deliberately labelled user clarification, not facts invented by a model.
    second = copy.deepcopy(first)
    second['version'] = 2
    fields = {'description': 'Thương hiệu hư cấu để minh họa tích hợp N2 và N5.',
              'audience': 'Người pha trà tại nhà trong tình huống mẫu.',
              'voice': 'Gần gũi, rõ ràng và cụ thể.'}
    source = {'id': 'offline-clarification', 'kind': 'clarification',
              'reference': 'fixture:explicit-user-clarification', 'text': '\n'.join(fields.values())}
    second['sources'].append(source)
    second['attributes'].update(fields)
    for key, quote in fields.items():
        start = source['text'].index(quote)
        second['provenance'].append({'path': '/attributes/' + key, 'source_id': source['id'],
                                     'quote': quote, 'start': start, 'end': start + len(quote)})
    second['missing_info'] = [key for key in second['missing_info'] if key not in fields]
    second['clarification_questions'] = [q for q in second['clarification_questions'] if q['field'] not in fields]
    call('POST', 'brand-profiles', {'profile': second, 'expectedVersion': 1})
    preview = call('GET', base + '2/preview')
    assert preview['canActivate']
    activated = call('POST', base + '2/activate', {'confirm': True, 'expectedBrandHash': preview['baseBrandHash']})
    assert activated['brand']['approvedClaims'] == []
    assert 'schemaProfile' not in activated['brand']
    versions = call('GET', f"brand-profiles/{first['id']}/versions")
    evidence = {'label': 'Offline N2 fixture and explicitly supplied fixture clarification; not real AI quality',
                'networkCalls': 0, 'candidateOrigin': analysis['origin'], 'partialPreview': partial,
                'activated': activated, 'versions': versions,
                'invalidatedArticles': [a['id'] for a in app.state.store.state['articles'] if a.get('verification') is None]}
    target = directory / 'evidence.json'
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'evidence': str(target), 'networkCalls': 0,
                      'partialBlocked': not partial['canActivate'], 'versionCount': len(versions['items']),
                      'active': activated['active'], 'approvedClaims': activated['brand']['approvedClaims']}, indent=2))


if __name__ == '__main__':
    main()
