"""Checklist contracts and publication gates; fixtures do not measure Editor quality."""

from backend.paths import ROOT as PROJECT_ROOT
import copy
import json
from pathlib import Path

import pytest

from backend.agent.content import content_hash, touch
from backend.api.errors import ApiError
from backend.domains.publishing.contracts import FULL_EDITOR_SCHEMA, attach_editor_review, editor_gate_errors, normalize_editor_review
from backend.storage.workspace import Store


def report_for(store, article_id='a1', fixture=False):
    article = next(a for a in store.state['articles'] if a['id'] == article_id)
    groups = ['seo', 'geo', 'brand', 'compliance']
    return {'id': 'editor-full-1', 'revisionId': store.n5.revisions(article_id)[-1]['revisionId'],
            'contentHash': content_hash(article), 'score': 90, 'verdict': 'pass',
            'rubricVersion': 'test-checklist-not-model-quality',
            **({'method': 'fixture'} if fixture else {}),
            'items': [{'rule_id': f'r{i}', 'group': groups[i % 4], 'passed': True,
                       'method': 'rule' if i % 2 == 0 else 'llm', 'location': 'article',
                       'message': 'Fixture criterion', 'suggestion': ''} for i in range(15)]}


def test_full_checklist_roundtrip_preserves_detail_and_original(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    source = report_for(store)
    source['items'][0].update(passed=False, location='title', message='Tiêu đề dài.', suggestion='Rút gọn tiêu đề.')
    original = copy.deepcopy(source)
    checked = attach_editor_review(store, 'a1', source)
    assert source == original
    assert checked['contractVersion'] == 2 and checked['compliance'] is True and checked['method'] == 'mixed'
    assert checked['items'] == original['items'] and 'title' in checked['issues'][0]
    restarted = Store(store.path)
    assert restarted.state['articles'][0]['editorReview'] == checked
    record = restarted.n5.records('editor', 'a1')[-1]
    assert record['sourceReport'] == original and record['editorReview'] == checked


@pytest.mark.parametrize('failure', ['short', 'duplicate', 'group', 'method', 'location', 'depth',
                                      'missing_suggestion', 'false_pass', 'compliance_lie', 'score', 'nan'])
def test_reject_incomplete_or_contradictory_checklist(tmp_path, failure):
    store = Store(tmp_path / 'workspace.sqlite3')
    report = report_for(store)
    if failure == 'short':
        report['items'].pop()
    elif failure == 'duplicate':
        report['items'][1]['rule_id'] = report['items'][0]['rule_id']
    elif failure == 'group':
        for item in report['items']:
            item['group'] = 'seo'
    elif failure == 'method':
        for item in report['items']:
            item['method'] = 'llm'
    elif failure == 'location':
        report['items'][0]['location'] = 'content.999.heading'
    elif failure == 'depth':
        report['items'][0]['location'] = 'content.0.heading.0'
    elif failure == 'missing_suggestion':
        report['items'][0]['passed'] = False
    elif failure == 'false_pass':
        report['items'][3].update(passed=False, message='Thiếu nhãn AI.', suggestion='Bổ sung nhãn.')
    elif failure == 'compliance_lie':
        report.update(verdict='revise', compliance=True)
        report['items'][3].update(passed=False, message='Thiếu nhãn AI.', suggestion='Bổ sung nhãn.')
    elif failure == 'score':
        report['score'] = 79
    else:
        report['score'] = float('nan')
    with pytest.raises(ApiError):
        attach_editor_review(store, 'a1', report)
    assert not store.n5.records('editor', 'a1')


def test_revise_is_stored_and_blocks_publication(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    report = report_for(store)
    report.update(verdict='revise', score=70)
    report['items'][3].update(passed=False, location='excerpt', message='Thiếu nhãn AI.', suggestion='Thêm nhãn.')
    checked = attach_editor_review(store, 'a1', report)
    assert checked['verdict'] == 'revise' and checked['compliance'] is False
    assert editor_gate_errors(checked, store.state['articles'][0], checked['revisionId'])


def test_legacy_summary_requires_new_checklist_for_real_publication(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    full = report_for(store)
    legacy = {key: value for key, value in full.items() if key != 'items'}
    legacy.update(method='llm', issues=[], compliance=True)
    article = store.state['articles'][0]
    assert 'v1' in ' '.join(editor_gate_errors(legacy, article, full['revisionId']))
    legacy['method'] = 'fixture'
    assert editor_gate_errors(legacy, article, full['revisionId'], allow_fixture=True) == []
    article['engine'] = 'ai'
    assert editor_gate_errors(legacy, article, full['revisionId'], allow_fixture=True)


def test_current_full_review_passes_editor_gate_and_stale_result_does_not_commit(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    report = report_for(store)
    article = store.state['articles'][0]
    checked = attach_editor_review(store, 'a1', report)
    assert editor_gate_errors(checked, article, checked['revisionId']) == []
    article['title'] += ' Phiên bản mới'
    touch(article)
    store.save()
    with pytest.raises(ApiError) as error:
        attach_editor_review(store, 'a1', report)
    assert error.value.status == 409


def test_complete_v2_fixture_flows_through_submission_and_publication(tmp_path):
    from backend.tests.publishing.test_n5_publication import prepare, approve_content, proposal, confirm, ok
    app, client, remote, revision = prepare(tmp_path)
    report = report_for(app.state.store, fixture=True)
    assert report['revisionId'] == revision
    attach_editor_review(app.state.store, 'a1', report)
    approve_content(client, revision)
    job = ok(proposal(client, revision, request_id='full-editor-publication'))
    ok(confirm(client, job))
    assert ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))['state'] == 'succeeded'
    assert remote.writes == 1


def test_exported_editor_schema_and_labelled_example_match_contract():
    folder = PROJECT_ROOT / 'backend/assets/contracts/n5-editor-v2'
    exported = json.loads((folder / 'EditorReview.schema.json').read_text(encoding='utf-8'))
    exported.pop('$schema')
    assert exported == FULL_EDITOR_SCHEMA
    checked = normalize_editor_review(json.loads((folder / 'EditorReview.fixture.json').read_text(encoding='utf-8')))
    assert checked['method'] == 'fixture' and checked['contractVersion'] == 2


def test_jobs_created_under_old_editor_policy_cannot_execute_after_upgrade(tmp_path):
    from backend.tests.publishing.test_n5_publication import prepare, approve_content, proposal, ok
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    current = ok(proposal(client, revision, request_id='new-policy-template'))
    payload = copy.deepcopy(current['payload'])
    payload.pop('publicationPolicy')
    old = app.state.store.n5.enqueue(kind='wordpress', scope=current['scope'], key='pre-upgrade-job',
                                     payload=payload, actor='writer', approved=True)
    app.state.store.n5.transition(old['id'], {'queued'}, 'queued', actor='reviewer', updates={
        'approval': {'payloadHash': old['payloadHash'], 'actor': 'reviewer'}})
    assert client.post('/api/publication-jobs/' + old['id'] + '/execute').status_code == 409
    assert remote.writes == 0
