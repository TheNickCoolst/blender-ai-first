"""Tests for gui/t3code.py, the start of the GUI, without Node.js or T3 Code.

    python3 tests/test_gui.py [BLENDER]         # needs no Blender, takes the argument as all do

- After a pull that changes T3CODE_COMMIT or t3code.patch, `run` sets T3 Code up again, and setup
  takes the patch the last setup applied back (it is not the one in the repo any more).
- stop() ends a process with the processes it started, gently first, else by force (pnpm
  starts node, node starts the server: a kill of pnpm alone leaves them on the ports).
- A live.py on the port already is used, not started twice.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402

GUI = os.path.join(os.path.dirname(HERE), "gui")


def load():
    spec = importlib.util.spec_from_file_location("t3code_under_test",
                                                  os.path.join(GUI, "t3code.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(cwd, *argv):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *argv], cwd=cwd,
                          capture_output=True, text=True)


def test_setup_again(t3, base):
    """A fake T3 Code: a git repo with apps/, a patch, node_modules. No network, no pnpm."""
    gui = os.path.join(base, "gui")
    app = os.path.join(gui, "t3code-app")
    os.makedirs(os.path.join(app, "apps"))
    with open(os.path.join(app, "apps", "a.txt"), "w") as fh:
        fh.write("one\n")
    with open(os.path.join(app, "package.json"), "w") as fh:
        json.dump({"engines": {"node": "26"}, "packageManager": "pnpm@10.0.0"}, fh)
    git(app, "init", "-q")
    git(app, "add", "-A")
    git(app, "commit", "-qm", "base")
    commit = git(app, "rev-parse", "HEAD").stdout.strip()
    with open(os.path.join(gui, "T3CODE_COMMIT"), "w") as fh:
        fh.write(commit + "\n")
    patch = os.path.join(gui, "t3code.patch")

    def make_patch(text):
        with open(os.path.join(app, "apps", "a.txt"), "w") as fh:
            fh.write(text)
        with open(patch, "wb") as fh:
            fh.write(git(app, "diff").stdout.encode())
        git(app, "checkout", "-q", "--", "apps")

    make_patch("one\ntwo\n")
    t3.HERE, t3.APP, t3.PATCH = gui, app, patch
    t3.STAMP = os.path.join(app, ".git", "blender-ai-first-setup.json")
    t3.APPLIED = os.path.join(app, ".git", "blender-ai-first-applied.patch")
    check("no node_modules: run sets up", t3.needs_setup().startswith("first start"))
    os.makedirs(os.path.join(app, "node_modules"))
    check("an older setup without a stamp: set up again", "changed" in t3.needs_setup())

    # setup as t3code.py does it, minus fetch and pnpm.
    ran = []
    t3.pnpm = lambda: ["pnpm"]
    t3.versions = lambda: None

    def call(argv, cwd=None, check=True):
        ran.append(argv)
        if argv[1:2] == ["fetch"] or argv[0] == "pnpm":
            return 0
        code = subprocess.run(argv, cwd=cwd or app, capture_output=True).returncode
        if check and code:
            sys.exit("failed: " + " ".join(argv))
        return code

    t3.call = call
    t3.setup(type("A", (), {"force": False})())
    with open(os.path.join(app, "apps", "a.txt")) as fh:
        applied = fh.read()
    check("setup applies the patch and installs", applied == "one\ntwo\n" and
          ["pnpm", "install"] in ran, applied + repr(ran))
    check("after setup: nothing to do", t3.needs_setup() == "", t3.needs_setup())

    # A pull of this repo brings a new patch; the old one is still applied in t3code-app.
    with open(os.path.join(app, "apps", "a.txt"), "w") as fh:
        fh.write("one\n")
    make_patch("one\nthree\n")
    git(app, "apply", t3.APPLIED)
    check("a new patch: run sets up again", "changed" in t3.needs_setup())
    try:
        t3.setup(type("A", (), {"force": False})())
        ok = True
    except SystemExit as ex:
        ok = str(ex)
    with open(os.path.join(app, "apps", "a.txt")) as fh:
        applied = fh.read()
    check("setup takes the old patch back and applies the new one", ok is True and
          applied == "one\nthree\n", "{!r} {!r}".format(ok, applied))
    check("and is done then", t3.needs_setup() == "")

    # The patch with Windows line ends (git autocrlf) is no change.
    with open(patch, "rb") as fh:
        data = fh.read()
    with open(patch, "wb") as fh:
        fh.write(data.replace(b"\n", b"\r\n"))
    check("the same patch with CRLF line ends: no setup", t3.needs_setup() == "")
    with open(patch, "wb") as fh:
        fh.write(data)

    # Changes of the person's own: setup does not drop them.
    with open(os.path.join(app, "apps", "a.txt"), "a") as fh:
        fh.write("mine\n")
    try:
        t3.setup(type("A", (), {"force": False})())
        refused = False
    except SystemExit as ex:
        refused = "diff" in str(ex)
    check("changes that are not the patch: setup keeps them and says so", refused)


CHILD = """
import subprocess, sys, time
grand = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
print(grand.pid, flush=True)
try:
    time.sleep(60)
except KeyboardInterrupt:
    pass
"""

STUBBORN = """
import signal, subprocess, sys, time
if hasattr(signal, "SIGINT"):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
if hasattr(signal, "SIGBREAK"):
    signal.signal(signal.SIGBREAK, signal.SIG_IGN)
grand = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
print(grand.pid, flush=True)
try:
    time.sleep(60)
except KeyboardInterrupt:
    pass
"""


def alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq {:d}".format(pid), "/NH"],
                             capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # A zombie child of ours is gone for this test.
    try:
        with open("/proc/{:d}/stat".format(pid)) as fh:
            return fh.read().split(") ")[-1][:1] not in ("Z", "X")
    except (FileNotFoundError, ProcessLookupError):
        # Reaped between the kill and the open: gone (where there is no /proc, nothing known).
        return not os.path.isdir("/proc/self")
    except OSError:
        return True


def gone(pid, seconds=10):
    end = time.monotonic() + seconds
    while alive(pid) and time.monotonic() < end:
        time.sleep(0.1)
    return not alive(pid)


def test_stop(t3):
    # Windows: nothing is sent gently (the console's Ctrl-C does that), taskkill /T after grace.
    gentle = 3.0 if os.name == "nt" else 10.0
    for name, code, grace in (("gently", CHILD, gentle), ("by force", STUBBORN, 1.0)):
        process = t3.spawn([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        grand = int(process.stdout.readline())
        began = time.monotonic()
        t3.stop(process, grace=grace)
        spent = time.monotonic() - began
        check("stop() {:s}: the process and the one it started end".format(name),
              process.poll() is not None and gone(grand),
              "exit {!r}, grandchild alive {!r}".format(process.poll(), alive(grand)))
        check("stop() {:s}: in time ({:.1f} s)".format(name, spent), spent < grace + 12)
    t3.stop(None)
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    t3.stop(done)
    check("stop() of nothing or of an ended process: no error", True)


def test_live_reused(t3):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body = json.dumps({"rev": 3}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        check("a live.py on the port: found", t3.live_running(port))
        check("start_live: uses it, starts none", t3.start_live(port) is None)
    finally:
        server.shutdown()
        server.server_close()
    check("nothing on the port: not found", not t3.live_running(port, 0.5))


def main():
    t3 = load()
    test_live_reused(t3)
    test_stop(t3)
    if shutil.which("git"):
        with tempfile.TemporaryDirectory() as base:
            test_setup_again(t3, base)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
