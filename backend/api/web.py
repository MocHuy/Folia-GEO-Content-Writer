"""Escaped/noindex preview, Markdown export and frontend static files."""
import html
from urllib.parse import quote
from fastapi.responses import Response, FileResponse
from backend.api.errors import ApiError
from backend.agent.content import approval_current
from backend.paths import ROOT
from backend.domains.publishing.schema import script, validate

def markdown(a, *, newsroom_id=None):
    lines = ['# ' + a['title'], '', a.get('excerpt', '')]
    for s in a['content']:
        lines += ['', '#' * s.get('level', 2) + ' ' + s['heading'], '', '\n\n'.join(s['paragraphs'])]
        lines += [(f'{index + 1}. ' if s.get('format') == 'steps' else '- ') + v for index, v in enumerate(s.get('list', []))]
        for i, row in enumerate(s.get('table', [])):
            lines.append('| ' + ' | '.join(row) + ' |')
            if i == 0:
                lines.append('| ' + ' | '.join(('---' for _ in row)) + ' |')
    if newsroom_id and a.get('calendarRelatedArticles'):
        lines += ['', '## Đọc thêm trong cùng lịch nội dung']
        room = quote(newsroom_id, safe='')
        for link in a['calendarRelatedArticles']:
            target = quote(link['articleId'], safe='')
            title = link['title'].replace('[', r'\[').replace(']', r'\]')
            lines.append(f'- [{title}](#newsrooms/{room}/articles/{target})')
    if a.get('citations'):
        lines += ['', '## Nguồn tham khảo']
        for i, sid in enumerate(a.get('sourceIds', [])):
            source = next((s for s in a.get('evidenceSources', []) if s['id'] == sid), None)
            if source:
                lines.append(f"[{i + 1}] {source['title']} ({source.get('originalUrl') or 'nguồn mẫu tự biên soạn'})")
                for ref in a['citations']:
                    if ref['sourceId'] == sid:
                        chunk = next((c for c in source.get('chunks', []) if c['id'] == ref['chunkId']), None)
                        if chunk:
                            lines.append(f"- {ref['chunkId']}: {chunk['quote']}")
    return '\n'.join(lines) + '\n\n---\nNội dung có AI hỗ trợ. ' + ('Bài dữ liệu mẫu, chưa gọi LLM.' if a.get('engine') != 'ai' else 'Model: ' + str(a.get('model'))) + '\n'

def render_preview(store, article_id):
    with store.lock:
        a = next((a for a in store.state['articles'] if a['id'] == article_id), None)
        if not a or a['status'] != 'published' or (not approval_current(a)):
            raise ApiError(404, 'Bài chưa được duyệt hoặc duyệt mất hiệu lực.')
        esc = html.escape
        parts = []
        for s in a['content']:
            heading = 'h3' if s.get('level') == 3 else 'h2'
            parts.append('<' + heading + '>' + esc(s['heading']) + '</' + heading + '>')
            parts += ['<p>' + esc(v) + '</p>' for v in s['paragraphs']]
            tag = 'ol' if s.get('format') == 'steps' else 'ul'
            parts += ['<' + tag + '>' + ''.join(('<li>' + esc(v) + '</li>' for v in s.get('list', []))) + '</' + tag + '>']
            parts += ['<table>' + ''.join(('<tr>' + ''.join(('<td>' + esc(c) + '</td>' for c in row)) + '</tr>' for row in s.get('table', []))) + '</table>']
        page = '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>' + esc(a['title']) + '</title><style>body{font:16px/1.8 system-ui;max-width:800px;margin:40px auto;padding:20px}td{padding:8px;border-bottom:1px solid #ddd}</style><h1>' + esc(a['title']) + '</h1><aside>Nội dung có AI hỗ trợ, đã được người duyệt. ' + ('Dữ liệu mẫu, chưa gọi LLM. ' if a.get('engine') != 'ai' else 'Viết và kiểm tra bằng ' + esc(str(a.get('model'))) + '. ') + 'Trang thử nghiệm local.</aside>' + ''.join(parts) + '</html>'
        schema = a.get('schemaResult') or {}
        if schema.get('valid') and not validate(schema.get('jsonld'), a, store.state['brand']):
            page = page.replace('</html>', script(schema['jsonld']) + '</html>')
        return Response(page, media_type='text/html', headers={'X-Robots-Tag': 'noindex, nofollow', 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"})


def register_web_routes(app, store):
    @app.get('/preview/{article_id}')
    async def preview(article_id):
        return render_preview(store, article_id)
    @app.get('/{path:path}')
    async def static(path):
        root = (ROOT / 'dist').resolve()
        target = (root / path).resolve()
        if not target.is_relative_to(root):
            raise ApiError(403, 'Đường dẫn không hợp lệ.')
        if not target.is_file():
            target = root / 'index.html'
        if not target.exists():
            raise ApiError(404, 'Chạy npm run build trước.')
        return FileResponse(target)
