"""Single human-only mini-web UI and snapshot server; never an agent input."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.mini_web_ui import render_index


def review_document(root, labels):
    sources = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))['sources']
    trap_ids = set(json.loads(labels.read_text(encoding='utf-8'))['trap_ids'])
    return render_index(sources, trap_ids=trap_ids)


class ReviewHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory, labels, **kwargs):
        self.root = Path(directory).resolve()
        self.labels = Path(labels).resolve()
        if self.labels.is_relative_to(self.root):
            raise ValueError('Evaluator labels must stay outside the runtime bundle')
        super().__init__(*args, directory=str(self.root), **kwargs)

    def list_directory(self, path):
        self.send_error(403)

    def do_GET(self):
        route = unquote(urlsplit(self.path).path)
        if '..' in route or '\\' in route:
            self.send_error(404)
            return
        if route in ('/', '/index.html'):
            document = review_document(self.root, self.labels).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(document)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(document)
            return
        target = (self.root / route.lstrip('/')).resolve()
        if not (route.startswith('/pages/') and route.endswith('.html')
                and target.is_relative_to(self.root / 'pages')):
            self.send_error(404)
            return
        if self.command == 'HEAD':
            super().do_HEAD()
        else:
            super().do_GET()

    def do_HEAD(self):
        self.do_GET()

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; style-src 'unsafe-inline'; font-src data:; sandbox")
        super().end_headers()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('.local/mini-web'))
    parser.add_argument('--labels', type=Path, default=Path('.local/mini-web-evaluator/labels.json'))
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8801)
    args = parser.parse_args()
    if args.labels.resolve().is_relative_to(args.root.resolve()):
        parser.error('Evaluator labels must stay outside the runtime bundle')
    review_document(args.root, args.labels)
    handler = partial(ReviewHandler, directory=str(args.root), labels=args.labels)
    print(f'Mini-web review at http://{args.host}:{args.port}/', flush=True)
    ThreadingHTTPServer((args.host, args.port), handler).serve_forever()


if __name__ == '__main__':
    main()
