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
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "t3code-app")
PATCH = os.path.join(HERE, "t3code.patch")
REPO = "https://github.com/pingdotgg/t3code.git"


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


def setup(args):
    git = tool("git")
    commit = pinned()
    if not os.path.isdir(os.path.join(APP, ".git")):
        os.makedirs(APP, exist_ok=True)
        call([git, "init", "-q"])
        call([git, "remote", "add", "origin", REPO])
    changed = subprocess.run([git, "status", "--porcelain", "--untracked-files=all", "apps"],
                             cwd=APP, capture_output=True, text=True).stdout.strip()
    ours = changed and subprocess.run([git, "apply", "--reverse", "--check", PATCH], cwd=APP,
                                      capture_output=True).returncode == 0
    if changed and not (ours or args.force):
        sys.exit("gui/t3code-app has changes: `diff` keeps them as the patch, setup --force "
                 "drops them")
    if changed:
        # Only the patch (again, after a pull of this repo) or --force: start from clean.
        call([git, "reset", "-q", "--hard"])
        call([git, "clean", "-qfd", "apps"])
    call([git, "fetch", "-q", "--depth", "1", "origin", commit])
    call([git, "checkout", "-q", "--detach", commit])
    call([git, "apply", "--whitespace=nowarn", PATCH])
    versions()
    call(pnpm() + ["install"])
    print("ready: python3 gui/t3code.py run")


def run(args):
    if not os.path.isfile(os.path.join(APP, "package.json")) or not os.path.isdir(
            os.path.join(APP, "node_modules")):
        print("first start: setting up T3 Code (a few minutes)", flush=True)
        setup(argparse.Namespace(force=False))
    env = dict(os.environ)
    url = "http://127.0.0.1:{:d}/".format(args.port)
    env.setdefault("VITE_BLENDER_LIVE_URL", url)
    live = subprocess.Popen([sys.executable, os.path.join(HERE, "live.py"), "--port",
                             str(args.port)])
    app = subprocess.Popen(pnpm() + ["dev:desktop" if args.desktop else "dev"], cwd=APP,
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    threading.Thread(target=relay, args=(app.stdout, not args.desktop and not args.no_browser),
                     daemon=True).start()
    try:
        app.wait()
    except KeyboardInterrupt:
        app.send_signal(signal.SIGINT)
        try:
            app.wait(timeout=20)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            app.kill()
    finally:
        live.terminate()
        live.wait(timeout=10)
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
