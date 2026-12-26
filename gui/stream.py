#!/usr/bin/env python3
"""Low-latency MJPEG stream of the newest picture in a folder (idea 295).

    python3 gui/stream.py --dir out --port 8765

Open http://127.0.0.1:8765/ for a bare page with the stream, or /stream directly (a
multipart/x-mixed-replace MJPEG answer that every browser shows as a live image). Take
pictures into that folder with `look out/live.jpg` in a loop (or `tools/scene_live.py`);
the stream shows the newest one as soon as its file is there. No WebRTC, no extra
packages: one thread per viewer, loopback by default.
"""
import argparse
import glob
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOUNDARY = "aifframe"


def newest_frame(folder):
    """The newest .jpg/.jpeg/.png in folder, or None."""
    files = []
    for pattern in ("*.jpg", "*.jpeg", "*.png"):
        files += glob.glob(os.path.join(folder, pattern))
    files = [path for path in files if os.path.isfile(path)]
    if not files:
        return None
    return max(files, key=lambda path: os.path.getmtime(path))


PAGE = (b"<!doctype html><meta charset=utf-8><title>blender-ai-first stream</title>"
        b"<body style=\"margin:0;background:#111;text-align:center\">"
        b"<img src=\"/stream\" style=\"max-width:100%;min-width:320px\">"
        b"<p style=\"color:#888;font:12px system-ui\">MJPEG stream</p></body>")


def make_handler(folder, fps=10.0):
    """A handler class that serves / (page) and /stream (MJPEG) from folder."""
    folder = os.path.abspath(folder)
    delay = 1.0 / max(0.5, float(fps))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            route = self.path.split("?", 1)[0]
            if route in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(PAGE)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(PAGE)
                return
            if route != "/stream":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type",
                             "multipart/x-mixed-replace; boundary=" + BOUNDARY)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last = None
            try:
                while True:
                    frame = newest_frame(folder)
                    if frame is not None and frame != last:
                        last = frame
                        try:
                            with open(frame, "rb") as fh:
                                data = fh.read()
                        except OSError:
                            time.sleep(delay)
                            continue
                        kind = "image/png" if frame.lower().endswith(".png") else "image/jpeg"
                        header = "--{:s}\r\nContent-Type: {:s}\r\nContent-Length: {:d}\r\n\r\n"
                        self.wfile.write(header.format(BOUNDARY, kind, len(data)).encode("ascii"))
                        self.wfile.write(data)
                        self.wfile.write(b"\r\n")
                        self.wfile.flush()
                    time.sleep(delay)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

    return Handler


def serve(folder="out", host="127.0.0.1", port=8765, fps=10.0):
    """The MJPEG HTTP server (not yet started): call server.serve_forever()."""
    return ThreadingHTTPServer((host, int(port)), make_handler(folder, fps))


def main(argv=None):
    parser = argparse.ArgumentParser(description="MJPEG stream of the newest frame in a folder")
    parser.add_argument("--dir", default="out", help="folder with the frames (default out)")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on")
    parser.add_argument("--port", type=int, default=8765, help="port (default 8765)")
    parser.add_argument("--fps", type=float, default=10.0, help="frames per second checked")
    args = parser.parse_args(argv)
    server = serve(args.dir, args.host, args.port, args.fps)
    print("MJPEG stream: http://{:s}:{:d}/stream  (folder {:s})".format(
        args.host, args.port, os.path.abspath(args.dir)), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
