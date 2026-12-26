"""A live 3D view of the scene an agent builds in the headless Blender, in a browser.

    python3 gui/live.py [--port 8737] [--every 0.5] [--pictures DIR] [--open]

Then open http://127.0.0.1:8737/ (the 3D tab of the GUI in gui/ shows that page). It waits for
a Blender of `python3 client.py start`, follows the newest one, and sends the scene as glTF
(GLB) to the page whenever it changed: after every step of the agent, and when anything moved,
was added or removed in between. The page keeps your camera, lights up what changed, lists the
agent's last steps, says which step made an object you click, goes back to earlier states of
the scene (the timeline) and shows the newest picture or video the agent made (`look`,
`render`, `video`, in DIR, else in `out/` of the folder Blender was started in) and how far its
renders in the background are (`jobs`). Several pages at once are fine.

Only the standard library. It talks to Blender as client.py does, with requests that are not
steps of the agent: `undo`, the history and the agent's variables stay as they are. A big
scene is exported less often: never more than a third of the time goes to exports.

Endpoints: `/` the page, `/scene.glb?rev=N` a scene (newest without rev), `/state` JSON,
`/events` the same as server-sent events, one per change, `/objects` which step made and last
changed each object, `/step?n=N` the code of step N, `/picture` the newest picture, `/video`
the newest video (with HTTP ranges, so the page can seek in it).
"""
import argparse
import collections
import json
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import clientlib  # noqa: E402

PORT = 8737
# The last steps on the page (it scrolls); the timeline and /step reach every one.
STEPS_SHOWN = 60
# The last steps that failed, on the page between the steps.
STEPS_FAILED = 10
# Scenes kept for the timeline: at most this many, and this many bytes together.
KEEP_REVISIONS = 120
KEEP_BYTES = 200 * 1024 * 1024
# A request that waits longer than this waits behind a step of the agent.
BUSY_AFTER = 0.4
PICTURES = (".png", ".jpg", ".jpeg", ".webp")
# What a browser plays.
VIDEOS = (".mp4", ".webm", ".m4v")
# A render job that ended stays on the page this long.
JOB_ENDED_SHOWN = 30.0
WAITING = "waiting for Blender (python3 client.py start)"

# Runs in Blender as one expression, in a namespace of its own: the agent's variables and
# `result` stay untouched. What it hashes changes when an object is added, removed, renamed,
# moved, gets another mesh, material or visibility. Not the frame: a render between frames is
# no change. Edits that keep all of that (a material's color) come with the step of the agent
# that made them, through the history. Each object's own hash says which ones changed.
_FINGERPRINT = r'''
import hashlib
whole = hashlib.blake2b(digest_size=10)
scene = bpy.context.scene
frames = [scene.frame_start, scene.frame_end, scene.render.fps / (scene.render.fps_base or 1.0)]
render = scene.render
view = [scene.camera.name if scene.camera else None,
        round(render.resolution_x * render.resolution_percentage / 100),
        round(render.resolution_y * render.resolution_percentage / 100),
        render.pixel_aspect_x / (render.pixel_aspect_y or 1.0)]
whole.update(repr((scene.name, len(bpy.data.objects), len(bpy.data.meshes),
                   len(bpy.data.materials), scene.camera.name if scene.camera else None,
                   frames, view)).encode())
each = []
for ob in scene.objects:
    data = ob.data
    h = hashlib.blake2b(repr((ob.type, ob.parent.name if ob.parent else None, ob.hide_render,
                              ob.hide_viewport, [round(v, 5) for row in ob.matrix_world
                                                 for v in row],
                              data.name if data is not None else None,
                              len(data.vertices) if ob.type == "MESH" else 0,
                              [s.material.name if s.material else None
                               for s in ob.material_slots])).encode(), digest_size=6).hexdigest()
    whole.update((ob.name + h).encode())
    each.append([ob.name, h])
out = [whole.hexdigest(), each, frames, view]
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


def newest_picture(directory, kinds=PICTURES):
    """(mtime, path) of the newest non-empty picture (file of `kinds`) in `directory` and the
    folders right in it."""
    best = (0.0, None)
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return best
    for entry in entries:
        try:
            if entry.is_dir():
                for inner in os.scandir(entry.path):
                    if inner.name.lower().endswith(kinds) and inner.is_file():
                        st = inner.stat()
                        if st.st_size > 0:
                            best = max(best, (st.st_mtime, inner.path))
            elif entry.name.lower().endswith(kinds):
                st = entry.stat()
                if st.st_size > 0:
                    best = max(best, (st.st_mtime, entry.path))
        except OSError:
            continue
    return best


class Live:
    """Follows the newest Blender; `rev` grows with every scene it exported."""

    def __init__(self, every=0.5, pictures=None):
        self.every = every
        self.pictures = pictures
        self.lock = threading.Condition()
        self.rev = 0
        self.revisions = collections.OrderedDict()  # rev: {"glb", "step", "time", "objects"}
        self.state = WAITING
        self.steps = []
        self.objects = 0
        self.pid = None
        self.error = ""
        self.export_ms = 0
        self.busy = False
        self.home = None
        self.picture = None  # {"path", "name", "mtime"}
        # The agent's last steps that failed: {"code", "time", "error", "text", "after"}.
        self.failed = []
        # The animation of the scene sent last: first and last frame, frames a second.
        self.frames = None
        # The scene camera and the size of its pictures: {"name", "width", "height"}.
        self.camera = None
        self.video = None  # the same, of the newest video
        self.jobs = []  # renders in the background: {"id", "state", "done", "total", "line"}
        self.ended = {}  # job id: when live.py saw it end
        self.made = {}  # object name: [step that made it, step that changed it last]
        # What the last look found made and changed, and the step it named for them (`late`).
        self.seen = ([], [], 0)
        self.key = None
        self.stopped = False
        self.started_at = time.monotonic()
        self.clients = 0
        self.last_glb_path = None

    def health(self):
        """Lightweight JSON status for readiness checks and dashboards."""
        with self.lock:
            total_bytes = sum(len(kept["glb"]) for kept in self.revisions.values())
            return {
                "ok": True,
                "connected": self.pid is not None,
                "pid": self.pid,
                "state": self.state,
                "rev": self.rev,
                "objects": self.objects,
                "export_ms": self.export_ms,
                "busy": self.busy,
                "revisions": len(self.revisions),
                "bytes": total_bytes,
                "clients": self.clients,
                "uptime_s": round(time.monotonic() - self.started_at, 2),
                "error": self.error,
            }

    def media_info(self, attr):
        """Thread-safe snapshot of the current picture/video entry."""
        with self.lock:
            item = getattr(self, attr)
            return dict(item) if item else None

    def cleanup_glb(self):
        path = self.last_glb_path
        if path and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass
        self.last_glb_path = None

    def snapshot(self):
        with self.lock:
            return {"rev": self.rev, "state": self.state, "steps": self.steps,
                    "objects": self.objects, "pid": self.pid, "error": self.error,
                    "bytes": len(self.revisions[self.rev]["glb"]) if self.rev in self.revisions
                    else 0, "export_ms": self.export_ms, "busy": self.busy,
                    "failed": self.failed,
                    "frames": self.frames, "camera": self.camera,
                    "timeline": [[rev, kept["step"], kept["time"], kept["objects"]]
                                 for rev, kept in self.revisions.items()],
                    "picture": {"name": self.picture["name"], "mtime": self.picture["mtime"]}
                    if self.picture else None,
                    "video": {"name": self.video["name"], "mtime": self.video["mtime"]}
                    if self.video else None,
                    "jobs": self.jobs}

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
        return (self.rev, self.state, len(self.steps), self.error, self.busy,
                len(self.failed), self.failed[-1]["time"] if self.failed else None,
                self.picture and self.picture["mtime"], self.video and self.video["mtime"],
                json.dumps(self.jobs))

    def glb(self, rev=None):
        with self.lock:
            kept = self.revisions.get(self.rev if rev is None else rev)
            return (kept["glb"], self.rev if rev is None else rev) if kept else (b"", None)

    def loop(self):
        threading.Thread(target=self.watch_pictures, daemon=True).start()
        while not self.stopped:
            try:
                blender = clientlib.Blender(timeout=300.0)
            except (RuntimeError, OSError):
                self.publish(state=WAITING, pid=None, busy=False)
                time.sleep(1.0)
                continue
            # What Blender says to the agent ("previous step stopped") is not for us.
            blender.output_note = blender.output_progress = lambda text: None
            # Nor what Blender and its exporter print.
            blender.output = blender.output_error = lambda text: None
            try:
                self.follow(blender)
            except Exception as ex:  # noqa: BLE001 - this thread must not end, the page waits
                if not isinstance(ex, (OSError, ValueError, clientlib.BlenderError)):
                    # Unforeseen: on stderr for whoever reads it; the page goes on waiting.
                    import traceback
                    traceback.print_exc()
                self.publish(state="lost Blender: {:s}".format(str(ex)[:200]), pid=None,
                             busy=False)
                time.sleep(1.0)
            finally:
                try:
                    blender.close()
                except OSError:
                    pass

    def ask(self, blender, code, **options):
        """blender.run, and `busy` while it waits behind a step of the agent."""
        done = threading.Event()
        fired = threading.Event()

        def mark_busy():
            if not done.is_set():
                fired.set()
                self.publish(busy=True)

        timer = threading.Timer(BUSY_AFTER, mark_busy)
        timer.daemon = True
        timer.start()
        try:
            return blender.run(code, **options)
        finally:
            done.set()
            timer.cancel()
            if fired.is_set():
                with self.lock:
                    if self.busy:
                        self.busy = False
                        self.lock.notify_all()

    def follow(self, blender):
        pid = blender.session.get("pid")
        key = blender.key()
        # The folder Blender was started in: a request without "cwd" runs there.
        home = blender.run("__import__('os').getcwd()", cwd=None)
        with self.lock:
            if key != self.key:
                # Another Blender: its scenes, steps and objects are not those of the last.
                self.cleanup_glb()
                self.revisions.clear()
                self.made = {}
                self.failed = []
                self.ended = {}
                self.key = key
        self.publish(state="connected", pid=pid, home=home)
        last, objects, after = None, {}, 0.0
        while not self.stopped:
            if clientlib.sessions() and clientlib.sessions()[0].get("pid") != pid:
                return  # A newer Blender came up: follow that one.
            steps = clientlib.history_steps(key)
            fingerprint, each, frames, view = self.ask(blender, _in_blender(_FINGERPRINT))
            mark = (fingerprint, len(steps), steps[-1].get("time") if steps else None)
            if last is not None and fingerprint == last[0] and len(steps) > last[1]:
                # The scene as it was, the history longer: the client writes a step into it
                # after its answer, so the scene of the last look may have been that step's.
                self.late(steps, last[1])
            if mark != last and time.monotonic() >= after:
                now = {name: h for name, h in each}
                # What was there before live.py looked: made by a step it can not name.
                self.attribute(objects, now, len(steps) if last is not None else 0)
                began = time.monotonic()
                self.export(blender, key, steps, len(each), frames, view)
                spent = time.monotonic() - began
                # A big scene: at most a third of the time goes to exports.
                after = time.monotonic() + 2 * spent if spent > 0.3 else 0.0
                last, objects = mark, now
            time.sleep(self.every)

    def attribute(self, before, now, step):
        """Which step made and last changed each object: the newest step when it was seen."""
        with self.lock:
            for name in list(self.made):
                if name not in now:
                    del self.made[name]
            self.seen = ([], [], step)
            for name, h in now.items():
                if name not in self.made:
                    self.made[name] = [step, step]
                    self.seen[0].append(name)
                elif before.get(name) != h:
                    self.made[name][1] = step
                    self.seen[1].append(name)

    def late(self, steps, count):
        """The steps after the first `count` came into the history after Blender answered the
        last look, the scene unchanged since: what that look found new, the newest of them that
        changed the scene made it (not the step before, which `attribute` named then)."""
        changed = [n for n in range(count + 1, len(steps) + 1) if steps[n - 1].get("changed")]
        made, moved, step = self.seen
        if not changed or step != count:
            return
        with self.lock:
            for name in made:
                if self.made.get(name) == [step, step]:
                    self.made[name] = [changed[-1], changed[-1]]
            for name in moved:
                if name in self.made and self.made[name][1] == step:
                    self.made[name][1] = changed[-1]
            self.seen = ([], [], changed[-1])

    def export(self, blender, key, steps, count, frames=None, view=None):
        path = os.path.join(clientlib.session_dir(), "live-{:s}.glb".format(key))
        self.last_glb_path = path
        began = time.monotonic()
        try:
            self.ask(blender, _in_blender(_EXPORT, PATH=path), timeout=120)
            with open(path, "rb") as fh:
                glb = fh.read()
        except (clientlib.BlenderError, OSError) as ex:
            lines = str(ex).strip().splitlines()
            self.publish(error=lines[-1][:300] if lines else "export failed",
                         steps=self.lines(steps))
            return
        if not glb:
            return
        with self.lock:
            rev = self.rev + 1
            self.revisions[rev] = {"glb": glb, "step": len(steps), "objects": count,
                                   "time": time.strftime("%H:%M:%S")}
            while len(self.revisions) > KEEP_REVISIONS or (
                    len(self.revisions) > 1 and
                    sum(len(kept["glb"]) for kept in self.revisions.values()) > KEEP_BYTES):
                self.revisions.popitem(last=False)
        self.publish(rev=rev, objects=count, error="", frames={
                         "start": frames[0], "end": frames[1], "fps": round(frames[2], 3)}
                     if frames else None,
                     camera={"name": view[0], "width": view[1], "height": view[2],
                             "aspect": round(view[1] * view[3] / max(1, view[2]), 5)}
                     if view and view[0] else None,
                     export_ms=round((time.monotonic() - began) * 1000), steps=self.lines(steps))

    @staticmethod
    def lines(steps):
        first = len(steps) - min(len(steps), STEPS_SHOWN) + 1
        return [{"n": first + i, "time": step.get("time", ""), "changed": bool(step.get("changed")),
                 "code": clientlib.first_line(step.get("code", ""), 90)}
                for i, step in enumerate(steps[-STEPS_SHOWN:])]

    def step(self, number, steps=None):
        """The step `number` of the history: its whole code and time, else None."""
        if steps is None:
            steps = clientlib.history_steps(self.key) if self.key else []
        if not 1 <= number <= len(steps):
            return None
        step = steps[number - 1]
        return {"n": number, "time": step.get("time", ""), "code": step.get("code", ""),
                "changed": bool(step.get("changed"))}

    def objects_info(self):
        with self.lock:
            made = dict(self.made)
        steps = clientlib.history_steps(self.key) if self.key else []
        lines = {}
        for name, (first, last) in made.items():
            lines[name] = {"made": self.step(first, steps) if first else None,
                           "changed": self.step(last, steps) if last and last != first else None}
        return lines

    def watch_pictures(self):
        while not self.stopped:
            directory = self.pictures or (os.path.join(self.home, "out") if self.home else None)
            if directory:
                for name, kinds in (("picture", PICTURES), ("video", VIDEOS)):
                    mtime, path = newest_picture(directory, kinds)
                    shown = getattr(self, name)
                    # Only once the file is written: no change for half a second.
                    if path and time.time() - mtime > 0.5 and (
                            not shown or shown["path"] != path or shown["mtime"] != mtime):
                        self.publish(**{name: {"path": path, "mtime": mtime,
                                               "name": os.path.relpath(
                                                   path, os.path.dirname(directory))}})
            jobs = self.job_lines()
            if jobs != self.jobs:
                self.publish(jobs=jobs)
            key = self.key
            if key:
                failed = [dict(step, code=step.get("code", "")[:4000])
                          for step in clientlib.failed_steps(key)[-STEPS_FAILED:]]
                if failed != self.failed:
                    self.publish(failed=failed)
            time.sleep(1.0)

    def job_lines(self):
        """The renders and bakes in the background of the Blender followed: those that run, and
        those that ended in the last JOB_ENDED_SHOWN seconds while live.py looked."""
        key = self.key
        if not key:
            return []

        class Session:
            @staticmethod
            def key():
                return key

        try:
            states = clientlib.job_states(Session)
        except (OSError, ValueError, KeyError):
            return self.jobs
        now = time.monotonic()
        shown = []
        for state in states:
            ident = state.get("id", "?")
            running = state.get("state") in ("starting", "running")
            if not running:
                if ident not in self.ended:
                    # A job that had ended before live.py looked is old news.
                    self.ended[ident] = now if any(job["id"] == ident for job in self.jobs) \
                        else 0.0
                if now - self.ended[ident] > JOB_ENDED_SHOWN:
                    continue
            try:
                line = clientlib.job_line(dict(state))
            except (KeyError, TypeError, ValueError):
                line = "{:s}: {:s}".format(ident, str(state.get("state")))
            shown.append({"id": ident, "state": state.get("state"), "kind": state.get(
                "kind", "render"), "done": state.get("done", 0), "total": state.get("total", 0),
                "line": line})
        return shown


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
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

        def send_json(self, value, code=200):
            self.send(code, "application/json", json.dumps(value).encode())

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            url = urlsplit(self.path)
            path, query = url.path, parse_qs(url.query)

            def number(name):
                try:
                    return int(query[name][0])
                except (KeyError, ValueError):
                    return None

            if path in ("/", "/index.html"):
                self.send(200, "text/html; charset=utf-8", page)
            elif path == "/vendor/three-live.min.js":
                self.send(200, "text/javascript; charset=utf-8", three, cache="max-age=86400")
            elif path == "/health":
                self.send_json(live.health())
            elif path == "/state":
                self.send_json(live.snapshot())
            elif path == "/scene.glb":
                glb, rev = live.glb(number("rev"))
                if not glb:
                    self.send(404, "text/plain", b"no such scene (kept: /state timeline)")
                else:
                    headers = [("X-Revision", str(rev))]
                    if query.get("download"):
                        headers.append(("Content-Disposition",
                                        'attachment; filename="scene-rev{:d}.glb"'.format(rev)))
                    self.send(200, "model/gltf-binary", glb, headers)
            elif path == "/objects":
                self.send_json(live.objects_info())
            elif path == "/step":
                step = live.step(number("n") or 0)
                self.send_json(step if step else {"error": "no such step"}, 200 if step else 404)
            elif path == "/picture":
                self.picture()
            elif path == "/video":
                self.video()
            elif path == "/events":
                self.events()
            else:
                self.send(404, "text/plain", b"not found")

        def picture(self):
            shown = live.media_info("picture")
            try:
                with open(shown["path"], "rb") as fh:
                    data = fh.read()
            except (OSError, TypeError):
                self.send(404, "text/plain", b"no picture yet")
                return
            kind = {".png": "image/png", ".webp": "image/webp"}.get(
                os.path.splitext(shown["path"])[1].lower(), "image/jpeg")
            self.send(200, kind, data)

        def video(self):
            """The newest video, in parts when the browser asks for a range (to seek)."""
            shown = live.media_info("video")
            try:
                fh = open(shown["path"], "rb")
            except (OSError, TypeError):
                self.send(404, "text/plain", b"no video yet")
                return
            with fh:
                size = os.fstat(fh.fileno()).st_size
                kind = {".webm": "video/webm"}.get(os.path.splitext(shown["path"])[1].lower(),
                                                   "video/mp4")
                first, last = 0, size - 1
                ranged = self.headers.get("Range", "")
                if ranged.startswith("bytes="):
                    start, _, end = ranged[6:].split(",")[0].strip().partition("-")
                    try:
                        if start:
                            first = int(start)
                            last = min(int(end), size - 1) if end else size - 1
                        else:
                            first = max(0, size - int(end))
                    except ValueError:
                        first, last = 0, size - 1
                    if first > last or first >= size:
                        self.send(416, "text/plain", b"", [("Content-Range",
                                                           "bytes */{:d}".format(size))])
                        return
                self.send_response(206 if ranged.startswith("bytes=") else 200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(last - first + 1))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Access-Control-Allow-Origin", "*")
                if ranged.startswith("bytes="):
                    self.send_header("Content-Range", "bytes {:d}-{:d}/{:d}".format(
                        first, last, size))
                self.end_headers()
                if self.command == "HEAD":
                    return
                fh.seek(first)
                left = last - first + 1
                try:
                    while left > 0:
                        chunk = fh.read(min(left, 1 << 20))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                except OSError:
                    pass  # The page stopped loading it.

        def events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            seen = None
            with live.lock:
                live.clients += 1
            try:
                while not live.stopped:
                    state = live.wait_change(seen, 15.0)
                    with live.lock:
                        mark = live._mark()
                    if mark == seen:
                        self.wfile.write(b": keep-alive\n\n")
                    else:
                        self.wfile.write(b"data: " + json.dumps(state).encode() + b"\n\n")
                        seen = mark
                    self.wfile.flush()
            except OSError:
                pass  # The page went away.
            finally:
                with live.lock:
                    live.clients = max(0, live.clients - 1)

    return Handler


def main(argv=None):
    import faulthandler
    import signal
    if hasattr(signal, "SIGUSR1"):
        # kill -USR1 PID: where each thread is, on stderr; for a live.py that seems stuck.
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=PORT, help="port on 127.0.0.1 (%(default)s)")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (%(default)s)")
    parser.add_argument("--every", type=float, default=0.5, metavar="S",
                        help="look for changes every S seconds (%(default)s)")
    parser.add_argument("--pictures", metavar="DIR", help="show the newest picture in DIR (out/ "
                        "of the folder Blender was started in)")
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        print("port {:d}: must be between 0 and 65535".format(args.port), file=sys.stderr)
        return 2
    live = Live(every=max(0.1, args.every),
                pictures=os.path.abspath(args.pictures) if args.pictures else None)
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
        live.cleanup_glb()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
