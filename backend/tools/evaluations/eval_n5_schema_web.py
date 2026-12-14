from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from backend.tools.evaluations.eval_n5_schema import run
from backend.tools.evaluations.eval_n5_schema_html import render


class DemoHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path != "/":
            self.send_error(404)
            return

        report = render(run(), interactive=True).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(report)))
        self.end_headers()
        self.wfile.write(report)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8060), DemoHandler) as server:
        print("UC-06: http://127.0.0.1:8060/", flush=True)
        server.serve_forever()
