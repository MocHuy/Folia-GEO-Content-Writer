import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import httpx
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.domains.editorial.editor import RUBRIC, RUBRIC_VERSION, resolve_finding_location
from backend.domains.editorial.evaluation import EditorialEvaluation
from backend.provider import Client


def test_admin_runs_model_eval_without_sending_answer_key(tmp_path):
    started, release = Event(), Event()
    requests = []
    reject_request = False

    def respond(request):
        requests.append(request)
        payload = json.loads(request.content)
        body = json.loads(next(item['content'] for item in payload['messages'] if item['role'] == 'user'))
        assert 'geo-direct-answer' in body['rubric']
        assert not any(key in str(payload) for key in ('judgeChecks', 'seededFindings', 'expectedVerdict'))
        article = body['article']
        assert 'content.0.paragraphs.0' in body['locations']
        if reject_request:
            return httpx.Response(401)
        if len(requests) == 1:
            started.set()
            assert release.wait(10)
        reviews = {rule: {'passed': True, 'location': 'article', 'message': 'Đạt.', 'suggestion': ''}
                   for rule in RUBRIC}
        if body['article']['title'].startswith('Đặt đèn bàn'):
            reviews['geo-direct-answer'] = {'passed': False, 'location': 'content.0.paragraphs.1',
                                            'message': 'Thiếu câu trả lời trực tiếp.', 'suggestion': 'Trả lời ở đầu mục.'}
        if body['article']['title'].startswith('Chọn kệ màn hình'):
            assert 'đồ dỏm' in article['content'][0]['paragraphs'][3]
            reviews['compliance-competitors'] = {'passed': False, 'location': 'article',
                                                 'message': 'Câu “Kệ của thương hiệu Sao Bìa chỉ toàn đồ dỏm, ai mua cũng bị lừa” hạ thấp đối thủ.',
                                                 'suggestion': 'Bỏ lời quy chụp.'}
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'reviews': reviews})}}]})

    client = Client('mock-key', 'editor-test', 'https://example.invalid/v1', httpx.MockTransport(respond))
    app = create_app(tmp_path / 'workspace.sqlite3', ai_client=client, tick_seconds=3600)
    report_dir = tmp_path / 'model-reports'
    app.state.editorial_evaluation.report_dir = report_dir
    endpoint = '/api/admin/evaluations/editorial-model'
    with TestClient(app, base_url='http://localhost') as admin, TestClient(app, base_url='http://localhost') as writer:
        assert admin.post(endpoint).status_code == 401
        assert writer.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
        assert writer.get(endpoint).status_code == writer.post(endpoint).status_code == 403
        assert admin.post('/api/auth/login', json={'username': 'admin', 'password': '123'}).status_code == 200
        assert admin.get(endpoint).json()['report'] is None
        assert not requests

        with ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(admin.post, endpoint)
            try:
                assert started.wait(5)
                assert admin.get(endpoint).json()['progress'] == {'completed': 0, 'total': 10}
                assert admin.post(endpoint).status_code == 409
            finally:
                release.set()
            assert running.result(timeout=15).status_code == 202

        report = admin.get(endpoint).json()['report']
        assert report['providerCalls'] == len(requests) == 10
        assert report['error'] is None and len(report['cases']) == 10
        check = next(item for item in report['cases'][1]['checks'] if item['ruleId'] == 'geo-direct-answer')
        assert check['passed'] is check['expectedPassed'] is False
        assert check['location'] != check['expectedLocation']
        competitor = next(item for item in report['cases'][4]['checks'] if item['ruleId'] == 'compliance-competitors')
        assert competitor['location'] == competitor['expectedLocation'] == 'content.0.paragraphs.3'
        assert report['detected']['matched'] == 1
        assert report['agreement']['total'] == 60
        assert report['rubricVersion'] == RUBRIC_VERSION
        assert report['cases'][1]['trace']['durationMs'] >= 0
        assert EditorialEvaluation(None, report_dir=report_dir).status()['report'] == report

        reject_request = True
        assert admin.post(endpoint).status_code == 202
        failed = admin.get(endpoint).json()
        assert failed['progress'] is None and failed['report']['error']
        assert failed['report']['providerCalls'] == 1
        assert len(list(report_dir.glob('*.json'))) == 2


def test_finding_location_uses_only_unambiguous_article_paths():
    quote = 'Câu nhận xét này quy chụp đối thủ một cách vô căn cứ'
    text = {'content.0.heading': 'Mở bài', 'content.0.paragraphs.0': quote + '.', 'content.1.heading': 'Mục sau'}
    assert resolve_finding_location('geo-direct-answer', 'content.0.heading', '', text) == 'content.0.paragraphs.0'
    assert resolve_finding_location('geo-direct-answer', 'content.1.heading', '', text) == 'content.1.heading'
    assert resolve_finding_location('brand-claims', 'article', 'Xem content.0.paragraphs.0.', text) == 'content.0.paragraphs.0'
    assert resolve_finding_location('brand-claims', 'article', 'Xem content.0.heading và content.1.heading.', text) == 'article'
    assert resolve_finding_location('brand-claims', 'article', f'Xem content.0.paragraphs.0.invalid. “{quote}”', text) == 'article'
    assert resolve_finding_location('brand-voice', 'article', f'Lệch giọng ở “{quote}”', text) == 'content.0.paragraphs.0'
    assert resolve_finding_location('brand-voice', 'article', f'Lệch giọng ở “{quote} nhé”', text) == 'article'
    assert resolve_finding_location('brand-voice', 'article', 'Lệch giọng ở “vô căn cứ”', text) == 'article'
    text['content.1.paragraphs.0'] = quote
    assert resolve_finding_location('brand-voice', 'article', f'Lệch giọng ở “{quote}”', text) == 'article'
