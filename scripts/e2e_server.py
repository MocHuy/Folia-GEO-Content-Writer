"""Isolated E2E fixture server. Never imports runtime/.env or calls real providers."""
import sys
import copy
import tempfile
import os
from pathlib import Path
from http.cookies import SimpleCookie
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import uvicorn
from backend.tests.publishing.test_n5_publication import FakeWordPress, prepare
from backend.tests.editorial.test_editor_v2 import report_for
from backend.domains.publishing.contracts import attach_editor_review
from backend.agent.content import content_hash
from fastapi.responses import JSONResponse

if __name__ == '__main__':
    root = Path('.local/e2e')
    root.mkdir(parents=True, exist_ok=True)
    app, client, remote, revision = prepare(Path(tempfile.mkdtemp(dir=root)))
    if os.environ.get('E2E_REFRESH_AI') == '1':
        from backend.tests.authoring.test_ai_refresh import RefreshStub
        refresh_stub = RefreshStub()
        app.state.api_handlers.ai_client = refresh_stub
        app.state.api_handlers.articles.ai_client = refresh_stub
        app.state.newsroom_services.ai_client = refresh_stub
    if frozen_day := os.environ.get('E2E_CALENDAR_DAY'):
        from datetime import date
        from backend.api.routers import content_calendar
        calendar_day = date.fromisoformat(frozen_day)
        content_calendar.calendar_today = lambda: calendar_day
    store = app.state.store
    article = store.state['articles'][0]
    article.pop('schemaResult', None)
    attach_editor_review(store, article['id'], report_for(store, fixture=True))
    from backend.storage.publication_repository import revision_data
    for identifier, disclosure in [('e2e-reject', True), ('e2e-blocked', False)]:
        example = copy.deepcopy(article)
        example.update(id=identifier, aiDisclosure=disclosure)
        store.state['articles'].append(example)
        report = report_for(store, fixture=True)
        report['revisionId'] = revision_data(example, store.state['brand'])['revisionId']
        report['contentHash'] = content_hash(example)
        attach_editor_review(store, identifier, report)
    store.save()
    remote.timeout_after_write = True

    # Only the isolated browser fixture server exposes its in-memory mailbox.
    import re
    from fastapi import Request
    from backend.api.errors import ApiError

    mailbox = {}

    def capture_email(address, subject, body):
        mailbox[address] = body

    app.state.auth.send_mail = capture_email

    async def test_origin(scope, receive, send):
        if scope.get('type') == 'http' and scope.get('path') == '/api/__qa/account':
            credentials = await Request(scope, receive).json()
            try:
                result = app.state.auth.register(credentials['username'], credentials['password'])
            except ApiError as error:
                return await JSONResponse({'error': error.message}, status_code=error.status)(scope, receive, send)
            return await JSONResponse(result, status_code=201)(scope, receive, send)
        if scope.get('type') == 'http' and scope.get('path') == '/api/__qa/otp':
            address = Request(scope).query_params.get('email', '').lower()
            code = re.search(r'[0-9]{6}', mailbox.get(address, ''))
            return await JSONResponse({'otp': code[0] if code else None})(scope, receive, send)
        if scope.get('type') == 'http' and scope.get('path') == '/__qa/calls':
            return await JSONResponse({'writes':remote.writes,'reads':remote.reads,'realNetworkCalls':0})(scope,receive,send)
        if scope.get('type') == 'http' and scope.get('path') == '/api/__qa/newsroom-fixture' and scope.get('method') == 'POST':
            headers = dict(scope.get('headers', []))
            cookies = SimpleCookie()
            cookies.load(headers.get(b'cookie', b'').decode())
            user = app.state.auth.user(cookies['folio_session'].value if 'folio_session' in cookies else None)
            query = parse_qs(scope.get('query_string', b'').decode())
            newsroom_id = query.get('newsroom', [''])[0]
            scenario = query.get('scenario', [''])[0]
            if not user:
                return await JSONResponse({'error': 'login required'}, status_code=401)(scope, receive, send)
            membership = app.state.newsrooms.membership(user['username'], newsroom_id)
            if membership['role'] != 'owner':
                return await JSONResponse({'error': 'owner required'}, status_code=403)(scope, receive, send)
            tenant = app.state.newsroom_services.get(newsroom_id, membership['name'])
            if scenario == 'editable-draft':
                from backend.tools.demos.n4_demo import run_demo
                fixture = run_demo()
                fixture.update(engine='ai', stageIndex=3, createdBy=user['username'])
                tenant.store.state['articles'] = [fixture]
                tenant.store.save()
                return await JSONResponse({'articleId': fixture['id']})(scope, receive, send)
            fixture = copy.deepcopy(store.state['articles'][0])
            fixture['createdBy'] = user['username']
            fixture.pop('schemaResult', None)
            tenant.store.state.update(
                brand=copy.deepcopy(store.state['brand']),
                sources=copy.deepcopy(store.state['sources']),
                articles=[fixture],
            )
            if scenario == 'invalid-schema':
                tenant.store.state['brand'].pop('schemaProfile', None)
            if scenario in {'blocked', 'blocked-reviewer'}:
                fixture['aiDisclosure'] = False
            tenant.store.save()
            report = report_for(tenant.store, fixture=True)
            report['items'][0].update(passed=False, message='Tiêu đề dài.', suggestion='Rút gọn tiêu đề.')
            attach_editor_review(tenant.store, fixture['id'], report)
            tenant.wordpress._token = None if scenario == 'disconnected' else 'n5-stub-token'
            tenant.wordpress._site = {'id': '77', 'url': 'https://n5-example.wordpress.com', 'name': 'Offline N5 site'}
            import httpx
            tenant_remote = FakeWordPress()
            tenant_remote.timeout_after_write = scenario == 'uncertain'
            tenant.wordpress.transport = httpx.MockTransport(tenant_remote)
            return await JSONResponse({'articleId': fixture['id']})(scope, receive, send)
        # The Vite proxy preserves Host; let the app check the matching browser origin.
        return await app(scope, receive, send)

    # Used only by Playwright webServer; the app has no real network clients.
    client.close()
    uvicorn.run(test_origin, host='127.0.0.1', port=3101, log_level='warning')
