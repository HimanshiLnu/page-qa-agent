"""Serve the Page QA Agent demo pages.

Run from the project folder:  python demo/serve.py
  http://localhost:8000/demo/northfield/   the demo page (and the rest of the project folder)
  http://localhost:8001/                   a stand-in "partner site" that answers every request
                                           with 403 Forbidden, like a site that blocks automated checks
Stop with Ctrl+C.
"""
import functools
import http.server
import os
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Blocked(http.server.BaseHTTPRequestHandler):
    def _forbid(self):
        body = b"403 Forbidden: automated requests are blocked."
        self.send_response(403)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = do_HEAD = _forbid

    def log_message(self, *args):
        pass


def main():
    static = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    site = http.server.ThreadingHTTPServer(("localhost", 8000), static)
    partner = http.server.ThreadingHTTPServer(("localhost", 8001), Blocked)
    threading.Thread(target=partner.serve_forever, daemon=True).start()
    print("Demo page:    http://localhost:8000/demo/northfield/")
    print("Partner (403): http://localhost:8001/")
    try:
        site.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
