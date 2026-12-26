"""Tests for clientlib.notify: the webhook a finished run posts its result to.

    python3 tests/test_notify.py

No Blender needed (notify is a plain HTTP POST): a small http.server of the standard library
plays the other side, keeps what it was sent, and answers 200 (or 500) to see how the caller
reads it. One request to a port nothing listens on has to come back as a clean failure, not
an exception: a webhook that is down must never fail a render.
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402
import clientlib  # noqa: E402


class Catcher(BaseHTTPRequestHandler):
    received = []
    status = 200

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        type(self).received.append((self.headers.get("Content-Type"), body))
        self.send_response(type(self).status)
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):
        pass


def serving(status=200):
    """A server on a free port that keeps the POSTs; returns (base_url, server)."""
    Catcher.received = []
    Catcher.status = status
    server = ThreadingHTTPServer(("127.0.0.1", 0), Catcher)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return "http://127.0.0.1:{:d}/hook".format(server.server_address[1]), server


def main():
    check("notify is in clientlib", callable(getattr(clientlib, "notify", None)))

    url, server = serving()
    try:
        ok, detail = clientlib.notify(url, {"event": "report-finished", "title": "film"})
        check("a reachable webhook answers as ok", ok and detail == 200, str(detail))
        check("it was called once", len(Catcher.received) == 1, str(len(Catcher.received)))
        if Catcher.received:
            content_type, body = Catcher.received[0]
            check("it sent JSON", content_type == "application/json", str(content_type))
            check("the payload is the dict, as JSON",
                  json.loads(body.decode("utf-8")) == {"event": "report-finished",
                                                       "title": "film"},
                  body.decode("utf-8", "replace")[:80])
    finally:
        server.shutdown()
        server.server_close()

    url, server = serving(status=500)
    try:
        ok, detail = clientlib.notify(url, {"event": "x"})
        check("a webhook that answers 500 is not ok", not ok, str(detail))
        check("it says the HTTP status", detail == "HTTP 500", str(detail))
    finally:
        server.shutdown()
        server.server_close()

    # Nothing listens there: a clean (False, why), never an exception that would end a run.
    ok, detail = clientlib.notify("http://127.0.0.1:9/hook", {"event": "x"}, timeout=2)
    check("a webhook that is down is a clean failure, not an exception", not ok, str(detail))

    # A malformed or non-http URL has to be refused, not raised: the docs promise a bad
    # --notify never fails the run, and a file:// URL must not read a local file.
    for bad in ("not-a-url", "", "://nope", "file:///etc/passwd"):
        try:
            ok, detail = clientlib.notify(bad, {"event": "x"})
            raised = None
        except Exception as ex:  # noqa: BLE001 - the point is that it must not raise
            ok, detail, raised = None, None, ex
        check("a bad URL {!r} is a clean failure".format(bad), raised is None and not ok,
              "raised {:r}".format(raised) if raised else str(detail))

    return finish()


if __name__ == "__main__":
    sys.exit(main())
