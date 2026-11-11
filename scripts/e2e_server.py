"""Isolated E2E fixture server. Never imports runtime/.env or calls real providers."""
import sys
import copy
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import uvicorn
from backend.tests.test_n5_publication import prepare
from backend.tests.test_editor_v2 import report_for
from backend.n5_contracts import attach_editor_review
from backend.agent.content import content_hash
from fastapi.responses import JSONResponse

if __name__ == '__main__':
    root = Path('.local/e2e')
    root.mkdir(parents=True, exist_ok=True)
    app, client, remote, revision = prepare(Path(tempfile.mkdtemp(dir=root)))
    store = app.state.store
    article = store.state['articles'][0]
    article.pop('schemaResult', None)
    attach_editor_review(store, article['id'], report_for(store, fixture=True))
    from backend.n5_repository import revision_data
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

    async def test_origin(scope, receive, send):
        if scope.get('type') == 'http' and scope.get('path') == '/__qa/calls':
            return await JSONResponse({'writes':remote.writes,'reads':remote.reads,'realNetworkCalls':0})(scope,receive,send)
        # Dedicated Vite port avoids touching an already-running user's app.
        # Translate only this test origin into the backend's allowed local origin.
        scope['headers'] = [
            (key, b'http://127.0.0.1:3101' if key == b'origin' and value == b'http://127.0.0.1:5174' else value)
            for key, value in scope.get('headers', [])]
        return await app(scope, receive, send)

    # Used only by Playwright webServer; the app has no real network clients.
    client.close()
    uvicorn.run(test_origin, host='127.0.0.1', port=3101, log_level='warning')
