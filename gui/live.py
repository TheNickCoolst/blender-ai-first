"""A live 3D view of the scene an agent builds in the headless Blender, in a browser.

    python3 gui/live.py [--port 8737] [--every 0.5] [--open]

Then open http://127.0.0.1:8737/ (the 3D tab of the GUI in gui/ shows that page). It waits for
a Blender of `python3 client.py start`, follows the newest one, and sends the scene as glTF
(GLB) to the page whenever it changed: after every step of the agent, and when anything moved,
was added or removed in between. The page keeps your camera, lights up what changed and lists
the agent's last steps. Several pages at once are fine.

Only the standard library. It talks to Blender as client.py does, with requests that are not
steps of the agent: `undo`, the history and the agent's variables stay as they are.

Endpoints: `/` the page, `/scene.glb` the newest scene, `/state` JSON (revision, steps, state),
`/events` the same as server-sent events, one per change.
"""
import argparse
import json
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import clientlib  # noqa: E402

PORT = 8737
STEPS_SHOWN = 8

# Runs in Blender as one expression, in a namespace of its own: the agent's variables and
# `result` stay untouched. What it hashes changes when an object is added, removed, renamed,
# moved, gets another mesh, material or visibility. Not the frame: a render between frames is
# no change. Edits that keep all of that (a material's color) come with the step of the agent
# that made them, through the history.
_FINGERPRINT = r'''
import hashlib
h = hashlib.blake2b(digest_size=10)
scene = bpy.context.scene
h.update(repr((scene.name, len(bpy.data.objects), len(bpy.data.meshes),
               len(bpy.data.materials), scene.camera.name if scene.camera else None)).encode())
for ob in scene.objects:
    data = ob.data
    h.update(repr((ob.name, ob.type, ob.parent.name if ob.parent else None, ob.hide_render,
                   ob.hide_viewport, [round(v, 5) for row in ob.matrix_world for v in row],
                   data.name if data is not None else None,
                   len(data.vertices) if ob.type == "MESH" else 0,
                   [s.material.name if s.material else None for s in ob.material_slots]
                   )).encode())
out = [h.hexdigest(), len(scene.objects)]
'''

_EXPORT = r'''
import bpy
args = dict(filepath=PATH, export_format="GLB", use_selection=False, use_visible=True,
            export_apply=True, export_cameras=True, export_lights=False,
            export_animations=True, export_yup=True, export_extras=False)
mode = bpy.context.object.mode if bpy.context.object is not None else "OBJECT"
if mode != "OBJECT":
    # The exporter wants object mode, and a mesh in edit mode has its edits only after it.
    # The agent's mode comes back after the export.
    bpy.ops.object.mode_set(mode="OBJECT")
try:
    bpy.ops.export_scene.gltf(**args)
finally:
    if mode != "OBJECT":
        bpy.ops.object.mode_set(mode=mode)
out = os.path.getsize(PATH)
'''


def _in_blender(code, **values):
    """Code as one expression that runs `code` in a namespace of its own and returns its `out`."""
    head = "".join("{:s} = {!r}\n".format(name, value) for name, value in values.items())
    return ("(lambda g: (exec({!r}, g), g.get('out'))[1])"
            "({{'bpy': bpy, 'os': __import__('os')}})".format(head + code))


class Live:
    """Follows the newest Blender; `rev` grows with every scene it exported."""

    def __init__(self, every=0.5):
        self.every = every
        self.lock = threading.Condition()
        self.rev = 0
        self.glb = b""
        self.state = "waiting for Blender (python3 client.py start)"
        self.steps = []
        self.objects = 0
        self.pid = None
        self.error = ""
        self.export_ms = 0
        self.stopped = False

    def snapshot(self):
        with self.lock:
            return {"rev": self.rev, "state": self.state, "steps": self.steps,
                    "objects": self.objects, "pid": self.pid, "error": self.error,
                    "bytes": len(self.glb), "export_ms": self.export_ms}

    def publish(self, **changes):
        with self.lock:
            for name, value in changes.items():
                setattr(self, name, value)
            self.lock.notify_all()

    def wait_change(self, seen, timeout):
        """The snapshot after `seen` changed, or the same after `timeout` seconds."""
        with self.lock:
            self.lock.wait_for(lambda: self._mark() != seen or self.stopped, timeout)
            return self.snapshot()

    def _mark(self):
        return (self.rev, self.state, len(self.steps), self.error)

    def loop(self):
        while not self.stopped:
            try:
                blender = clientlib.Blender(timeout=300.0)
            except (RuntimeError, OSError):
                self.publish(state="waiting for Blender (python3 client.py start)", pid=None)
                time.sleep(1.0)
                continue
            # What Blender says to the agent ("previous step stopped") is not for us.
            blender.output_note = blender.output_progress = lambda text: None
            # Nor what Blender and its exporter print.
            blender.output = blender.output_error = lambda text: None
            try:
                self.follow(blender)
            except (OSError, ValueError, clientlib.BlenderError) as ex:
                self.publish(state="lost Blender: {:s}".format(str(ex)[:200]), pid=None)
                time.sleep(1.0)
            finally:
                try:
                    blender.close()
                except OSError:
                    pass

    def follow(self, blender):
        pid = blender.session.get("pid")
        key = blender.key()
        self.publish(state="connected", pid=pid)
        last = None
        while not self.stopped:
            if clientlib.sessions() and clientlib.sessions()[0].get("pid") != pid:
                return  # A newer Blender came up: follow that one.
            steps = clientlib.history_steps(key)
            fingerprint, count = blender.run(_in_blender(_FINGERPRINT))
            mark = (fingerprint, len(steps), steps[-1].get("time") if steps else None)
            if mark != last:
                self.export(blender, key, steps, count)
                last = mark
            time.sleep(self.every)

    def export(self, blender, key, steps, count):
        path = os.path.join(clientlib.session_dir(), "live-{:s}.glb".format(key))
        began = time.monotonic()
        try:
            blender.run(_in_blender(_EXPORT, PATH=path), timeout=120)
            with open(path, "rb") as fh:
                glb = fh.read()
        except clientlib.BlenderError as ex:
            lines = str(ex).strip().splitlines()
            self.publish(error=lines[-1][:300] if lines else "export failed",
                         steps=self.lines(steps))
            return
        self.publish(rev=self.rev + 1, glb=glb, objects=count, error="",
                     export_ms=round((time.monotonic() - began) * 1000),
                     steps=self.lines(steps))

    @staticmethod
    def lines(steps):
        first = len(steps) - min(len(steps), STEPS_SHOWN) + 1
        return [{"n": first + i, "time": step.get("time", ""), "changed": bool(step.get("changed")),
                 "code": clientlib.first_line(step.get("code", ""), 90)}
                for i, step in enumerate(steps[-STEPS_SHOWN:])]


def handler(live):
    with open(os.path.join(HERE, "live.html"), "rb") as fh:
        page = fh.read()
    with open(os.path.join(HERE, "vendor", "three-live.min.js"), "rb") as fh:
        three = fh.read()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def send(self, code, kind, body, extra=(), cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            # The GUI shows this page in a frame and reads /state from its own origin.
            self.send_header("Access-Control-Allow-Origin", "*")
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self.send(200, "text/html; charset=utf-8", page)
            elif path == "/vendor/three-live.min.js":
                self.send(200, "text/javascript; charset=utf-8", three, cache="max-age=86400")
            elif path == "/state":
                self.send(200, "application/json", json.dumps(live.snapshot()).encode())
            elif path == "/scene.glb":
                with live.lock:
                    glb, rev = live.glb, live.rev
                if not glb:
                    self.send(404, "text/plain", b"no scene yet")
                else:
                    self.send(200, "model/gltf-binary", glb, [("X-Revision", str(rev))])
            elif path == "/events":
                self.events()
            else:
                self.send(404, "text/plain", b"not found")

        def events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            seen = None
            try:
                while not live.stopped:
                    state = live.wait_change(seen, 15.0)
                    mark = (state["rev"], state["state"], len(state["steps"]), state["error"])
                    if mark == seen:
                        self.wfile.write(b": keep-alive\n\n")
                    else:
                        self.wfile.write(b"data: " + json.dumps(state).encode() + b"\n\n")
                        seen = mark
                    self.wfile.flush()
            except OSError:
                pass  # The page went away.

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=PORT, help="port on 127.0.0.1 (%(default)s)")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (%(default)s)")
    parser.add_argument("--every", type=float, default=0.5, metavar="S",
                        help="look for changes every S seconds (%(default)s)")
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    args = parser.parse_args(argv)
    live = Live(every=max(0.1, args.every))
    try:
        server = ThreadingHTTPServer((args.host, args.port), handler(live))
    except OSError as ex:
        print("port {:d}: {:s}; another live.py runs? --port N takes another".format(
            args.port, ex.strerror or str(ex)), file=sys.stderr)
        return 1
    server.daemon_threads = True
    url = "http://{:s}:{:d}/".format(args.host, server.server_address[1])
    print("live 3D view: " + url, flush=True)
    threading.Thread(target=live.loop, daemon=True).start()
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        live.publish(stopped=True)
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
