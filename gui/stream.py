#!/usr/bin/env python3
"""Low-latency MJPEG stream of the newest picture in a folder (idea 295).

    python3 gui/stream.py --dir out --port 8765

Open http://127.0.0.1:8765/ for a viewer page with live status, /stream for the
multipart/x-mixed-replace MJPEG stream, and /health for JSON status. Take pictures into
that folder with `look out/live.jpg` in a loop (or `tools/scene_live.py`); in-place
overwrites are detected by (path, mtime_ns, size). No WebRTC, no extra packages: one
thread per viewer, loopback by default.
"""
import argparse
import glob
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOUNDARY = "aifframe"
EXTENSIONS = ("*.jpg", "*.jpeg", "*.png", "*.webp")
MIME_MAP = {
    ".png": "image/png",
    ".webp": "image/webp",
}


def frame_stamp(path):
    """Return (path, st_mtime_ns, st_size) for a non-empty file, or None."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    if st.st_size <= 0:
        return None
    return (path, getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size)


def newest_frame_info(folder):
    """Return (path, mtime_ns, size) for the newest non-empty image in folder, or None."""
    best = None
    for pattern in EXTENSIONS:
        for path in glob.glob(os.path.join(folder, pattern)):
            if not os.path.isfile(path):
                continue
            info = frame_stamp(path)
            if info is None:
                continue
            if best is None or info[1] > best[1] or (info[1] == best[1] and info[0] > best[0]):
                best = info
    return best


def newest_frame(folder):
    """The newest .jpg/.jpeg/.png/.webp in folder, or None."""
    info = newest_frame_info(folder)
    return info[0] if info is not None else None


PAGE = (
    b"<!doctype html><meta charset=utf-8><meta name=viewport content=\"width=device-width,initial-scale=1\">"
    b"<title>blender-ai-first stream</title>"
    b"<style>"
    b"body{margin:0;background:#0f1115;color:#cbd5e1;font:13px system-ui,sans-serif;"
    b"display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;gap:10px}"
    b"img{max-width:96vw;max-height:84vh;min-width:320px;border-radius:8px;background:#171b22}"
    b".bar{display:flex;gap:12px;align-items:center;color:#94a3b8}"
    b".dot{width:8px;height:8px;border-radius:50%;background:#22c55e;display:inline-block}"
    b".dot.off{background:#ef4444}"
    b"</style>"
    b"<body><img id=v src=\"/stream\" alt=\"live frame\">"
    b"<div class=bar><span id=d class=dot></span><span id=s>MJPEG stream</span></div>"
    b"<script>"
    b"const v=document.getElementById('v'),d=document.getElementById('d'),s=document.getElementById('s');"
    b"v.onerror=()=>{d.className='dot off';s.textContent='reconnecting...';setTimeout(()=>{v.src='/stream?t='+Date.now();},1500);};"
    b"v.onload=()=>{d.className='dot';s.textContent='MJPEG stream - live';};"
    b"</script></body>"
)


def make_handler(folder, fps=10.0):
    """A handler class that serves /, /stream (MJPEG), and /health from folder."""
    folder = os.path.abspath(folder)
    delay = 1.0 / max(0.5, float(fps))
    lock = threading.Lock()
    clients = [0]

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
            if route == "/health":
                info = newest_frame_info(folder)
                with lock:
                    active = clients[0]
                payload = json.dumps({
                    "ok": True,
                    "folder": folder,
                    "frame": os.path.basename(info[0]) if info else None,
                    "mtime_ns": info[1] if info else None,
                    "size": info[2] if info else 0,
                    "fps": float(fps),
                    "clients": active,
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(payload)
                return
            if route != "/stream":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type",
                             "multipart/x-mixed-replace; boundary=" + BOUNDARY)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last_stamp = None
            with lock:
                clients[0] += 1
            try:
                while True:
                    info = newest_frame_info(folder)
                    if info is not None and info != last_stamp:
                        frame_path = info[0]
                        try:
                            with open(frame_path, "rb") as fh:
                                data = fh.read()
                        except OSError:
                            time.sleep(delay)
                            continue
                        if not data:
                            time.sleep(delay)
                            continue
                        last_stamp = info
                        ext = os.path.splitext(frame_path)[1].lower()
                        kind = MIME_MAP.get(ext, "image/jpeg")
                        header = "--{:s}\r\nContent-Type: {:s}\r\nContent-Length: {:d}\r\n\r\n"
                        self.wfile.write(header.format(BOUNDARY, kind, len(data)).encode("ascii"))
                        self.wfile.write(data)
                        self.wfile.write(b"\r\n")
                        self.wfile.flush()
                    time.sleep(delay)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            finally:
                with lock:
                    clients[0] = max(0, clients[0] - 1)

    return Handler


def serve(folder="out", host="127.0.0.1", port=8765, fps=10.0):
    """The MJPEG HTTP server (not yet started): call server.serve_forever()."""
    server = ThreadingHTTPServer((host, int(port)), make_handler(folder, fps))
    server.daemon_threads = True
    return server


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
