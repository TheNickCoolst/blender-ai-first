"""The GUI: T3 Code (MIT, https://github.com/pingdotgg/t3code) with a live 3D view of Blender.

    python3 gui/t3code.py setup              # once: fetch T3 Code, apply t3code.patch, pnpm install
    python3 gui/t3code.py run [--desktop]    # setup when needed, live.py and T3 Code, opens
                                             # the browser; Ctrl-C ends both
    python3 gui/t3code.py diff               # after changes in gui/t3code-app: write the patch anew

T3 Code drives the agents you are signed in to (Claude Code with your subscription, Codex, ...).
The patch adds a "3D" tab to its right panel, open in every new thread, which shows the page of
gui/live.py: the scene of the headless Blender, updated after every step of the agent.

T3 Code is fetched at the commit in T3CODE_COMMIT into gui/t3code-app (not part of this repo).
It wants Node.js in the version of its package.json ("engines"); pnpm comes through npx when it
is not installed. On Windows and macOS gui/start.cmd and gui/start.command start it by a click.
This is an unofficial build, not made or endorsed by T3 Tools Inc.; see gui/README.md.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "t3code-app")
PATCH = os.path.join(HERE, "t3code.patch")
REPO = "https://github.com/pingdotgg/t3code.git"
# What the last setup set up: the commit and the patch. A pull of this repo that changes one of
# them makes `run` set T3 Code up again; the copy of the patch lets setup take the old one back.
STAMP = os.path.join(APP, ".git", "blender-ai-first-setup.json")
APPLIED = os.path.join(APP, ".git", "blender-ai-first-applied.patch")


def pinned():
    with open(os.path.join(HERE, "T3CODE_COMMIT"), encoding="utf-8") as fh:
        return fh.read().split()[0]


HINTS = {"git": "https://git-scm.com/downloads",
         "node": "Node.js from https://nodejs.org (the version in gui/README.md)",
         "npx": "Node.js from https://nodejs.org (the version in gui/README.md)"}


def tool(name):
    found = shutil.which(name)
    if not found:
        sys.exit("{:s} is missing: install {:s}".format(name, HINTS.get(name, name)))
    return found


def wanted():
    """The Node.js and pnpm versions of T3 Code's package.json."""
    with open(os.path.join(APP, "package.json"), encoding="utf-8") as fh:
        package = json.load(fh)
    return {"node": package.get("engines", {}).get("node", "?"),
            "pnpm": package.get("packageManager", "pnpm@?").split("@", 1)[1]}


def pnpm():
    """The command of pnpm: the installed one, else the one T3 Code names through npx."""
    found = shutil.which("pnpm")
    if found:
        return [found]
    return [tool("npx"), "--yes", "pnpm@" + wanted()["pnpm"]]


def call(argv, cwd=APP, check=True):
    print("$ " + " ".join(os.path.basename(argv[0]) if i == 0 else a
                          for i, a in enumerate(argv)), flush=True)
    done = subprocess.run(argv, cwd=cwd)
    if check and done.returncode != 0:
        sys.exit("failed: {:s} (exit {:d})".format(" ".join(argv[1:3]), done.returncode))
    return done.returncode


def versions():
    """A warning when Node.js or pnpm have another major version than T3 Code wants."""
    for name, want in wanted().items():
        command = [tool("node")] if name == "node" else pnpm()
        have = subprocess.run(command + ["--version"], capture_output=True, text=True,
                              cwd=APP).stdout.strip().lstrip("v")
        if have.split(".")[0] != want.split(".")[0]:
            print("warning: T3 Code wants {:s} {:s}, this is {:s}{:s}".format(
                name, want, have or "?", ": " + HINTS["node"] if name == "node" else ""),
                file=sys.stderr)


def patch_hash():
    with open(PATCH, "rb") as fh:
        # The same patch with Windows line ends (git autocrlf) is the same patch.
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def current():
    """The commit and patch hash a setup now would set up."""
    return {"commit": pinned(), "patch": patch_hash()}


def needs_setup():
    """Why `run` sets T3 Code up first, else "": nothing there yet, or the commit or the patch
    changed since the last setup (a pull of this repo)."""
    if not os.path.isfile(os.path.join(APP, "package.json")) or not os.path.isdir(
            os.path.join(APP, "node_modules")):
        return "first start: setting up T3 Code (a few minutes)"
    try:
        with open(STAMP, encoding="utf-8") as fh:
            done = json.load(fh)
    except (OSError, ValueError):
        done = {}
    if done == current():
        return ""
    return "the GUI changed since its last setup (T3CODE_COMMIT or t3code.patch): setting it " \
        "up again"


def ours(git):
    """The changes in gui/t3code-app are the patch: the one of now, or the one the last setup
    applied (this repo was pulled since)."""
    return any(os.path.isfile(patch) and subprocess.run(
        [git, "apply", "--reverse", "--check", patch], cwd=APP, capture_output=True).returncode
        == 0 for patch in (PATCH, APPLIED))


def setup(args):
    git = tool("git")
    commit = pinned()
    if not os.path.isdir(os.path.join(APP, ".git")):
        os.makedirs(APP, exist_ok=True)
        call([git, "init", "-q"])
        call([git, "remote", "add", "origin", REPO])
    changed = subprocess.run([git, "status", "--porcelain", "--untracked-files=all", "apps"],
                             cwd=APP, capture_output=True, text=True).stdout.strip()
    if changed and not (ours(git) or args.force):
        sys.exit("gui/t3code-app has changes: `diff` keeps them as the patch, setup --force "
                 "drops them")
    if changed:
        # Only the patch (again, after a pull of this repo) or --force: start from clean.
        call([git, "reset", "-q", "--hard"])
        call([git, "clean", "-qfd", "apps"])
    call([git, "fetch", "-q", "--depth", "1", "origin", commit])
    call([git, "checkout", "-q", "--detach", commit])
    call([git, "apply", "--whitespace=nowarn", PATCH])
    shutil.copyfile(PATCH, APPLIED)
    versions()
    call(pnpm() + ["install"])
    with open(STAMP, "w", encoding="utf-8") as fh:
        json.dump(current(), fh)
    print("ready: python3 gui/t3code.py run")


def live_running(port, timeout=1.0):
    """A live.py answers on the port already (another GUI, or one started by hand)."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:{:d}/state".format(port),
                                    timeout=timeout) as response:
            return "rev" in json.loads(response.read())
    except (OSError, ValueError):
        return False


def spawn(argv, **options):
    """A process in a group of its own: stop() ends it with everything it started (pnpm starts
    node, node starts vite and the server)."""
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    return subprocess.Popen(argv, **options)


def stop(process, grace=20.0):
    """End `process` and its children: gently first, after `grace` seconds by force."""
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == "nt":
            # A process of another group gets no Ctrl-C; CTRL_BREAK_EVENT is what it takes.
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(process.pid, signal.SIGINT)
    except OSError:
        pass
    try:
        process.wait(timeout=grace)
        return
    except subprocess.TimeoutExpired:
        pass
    if os.name == "nt":
        # kill() ends pnpm.cmd alone; its node processes would keep the ports.
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                       capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def start_live(port):
    """live.py on `port`, or None when one runs there already."""
    if live_running(port):
        print("live view: the one on port {:d} that runs already".format(port), flush=True)
        return None
    live = spawn([sys.executable, os.path.join(HERE, "live.py"), "--port", str(port)])
    end = time.monotonic() + 3.0
    while time.monotonic() < end and live.poll() is None and not live_running(port, 0.3):
        time.sleep(0.1)
    if live.poll() is not None:
        print("warning: the live view did not start (port {:d} taken? run --port N takes "
              "another); the 3D tab stays empty".format(port), file=sys.stderr, flush=True)
    return live


def _interrupt(*_args):
    raise KeyboardInterrupt


def run(args):
    # The terminal closed or a kill: end T3 Code and live.py as Ctrl-C does, they run in
    # process groups of their own and would stay.
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _interrupt)
    why = needs_setup()
    if why:
        print(why, flush=True)
        setup(argparse.Namespace(force=False))
    env = dict(os.environ)
    url = "http://127.0.0.1:{:d}/".format(args.port)
    env.setdefault("VITE_BLENDER_LIVE_URL", url)
    live = start_live(args.port)
    app = spawn(pnpm() + ["dev:desktop" if args.desktop else "dev"], cwd=APP, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    threading.Thread(target=relay, args=(app.stdout, not args.desktop and not args.no_browser),
                     daemon=True).start()
    try:
        app.wait()
    except KeyboardInterrupt:
        print("stopping…", flush=True)
    finally:
        # Ctrl-C again while it stops: stop by force.
        try:
            stop(app)
        except KeyboardInterrupt:
            stop(app, grace=0)
        stop(live, grace=5)
    return app.returncode or 0


def relay(stream, browser):
    """What T3 Code prints, as it comes; its pairing link opens in the browser once."""
    opened = False
    for raw in iter(stream.readline, b""):
        line = raw.decode("utf-8", "replace")
        sys.stdout.write(line)
        sys.stdout.flush()
        found = re.search(r"https?://\S+/pair#token=\S+", re.sub(r"\x1b\[[0-9;]*m", "", line))
        if browser and found and not opened:
            opened = True
            print("opening " + found.group(0), flush=True)
            webbrowser.open(found.group(0))


def diff(_args):
    git = tool("git")
    subprocess.run([git, "add", "-N", "apps"], cwd=APP, check=True)
    text = subprocess.run([git, "diff"], cwd=APP, capture_output=True, check=True).stdout
    with open(PATCH, "wb") as fh:
        fh.write(text)
    print("wrote gui/t3code.patch ({:d} lines)".format(text.count(b"\n")))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    setup_parser = commands.add_parser("setup", help="fetch T3 Code, apply the patch, install")
    setup_parser.add_argument("--force", action="store_true",
                              help="drop changes in gui/t3code-app first")
    run_parser = commands.add_parser("run", help="live.py and T3 Code; Ctrl-C ends both")
    run_parser.add_argument("--desktop", action="store_true",
                            help="the desktop app (Electron) in place of the web app")
    run_parser.add_argument("--port", type=int, default=8737, help="port of live.py")
    run_parser.add_argument("--no-browser", action="store_true",
                            help="do not open the pairing link in the browser")
    commands.add_parser("diff", help="write t3code.patch from gui/t3code-app")
    args = parser.parse_args(argv)
    return {"setup": setup, "run": run, "diff": diff}[args.command](args) or 0


if __name__ == "__main__":
    sys.exit(main())
