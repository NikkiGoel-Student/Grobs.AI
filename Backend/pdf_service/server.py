"""POST / with HTML -> PDF. External resources are refused: templates are self-contained."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from weasyprint import HTML

MAX_BYTES = 2 * 1024 * 1024


def refuse(url, *args, **kwargs):
    raise ValueError("external resources are not allowed")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(200, b"ok")

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_BYTES:
            return self._send(413, b"bad size")
        html = self.rfile.read(size).decode("utf-8")
        try:
            pdf = HTML(string=html, url_fetcher=refuse).write_pdf()
        except Exception as exc:  # reported to the caller as a failed render
            return self._send(500, str(exc).encode())
        self._send(200, pdf, "application/pdf")

    def log_message(self, *args):  # resume content must not reach logs
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
