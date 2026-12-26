#!/usr/bin/env python3
"""Live preview for scene.yaml / brief files (idea 300): rebuild when the file changes.

    python3 tools/scene_live.py scene.yaml
    python3 tools/scene_live.py scene.yaml --look out/live.jpg --check
    python3 tools/scene_live.py scene.yaml --once

It watches the modification time and size of FILE; on every change it runs

    python3 client.py build FILE
    python3 client.py check                           (with --check)
    python3 client.py look out/live.jpg --fast        (with --look)

in --cwd (default: current working directory). Pair it with `python3 gui/stream.py --dir out`
to see the picture in a browser, or with `diff-web` between two saved looks. Ctrl-C ends it.
Handles atomic editor save (brief delete+rename) without exiting immediately.
No extra packages: polling the mtime works on every file system.
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_build(client, scene_file, look=None, timeout=600, cwd=None, check_scene=False,
              keep_going=False):
    """Build FILE, optionally run check and render a fast look. Returns (ok, output).

    When `build` fails, follow-up `check` / `look` steps are skipped unless `keep_going=True`
    so the user never sees a stale preview for a broken build.
    """
    workdir = os.path.abspath(cwd) if cwd else os.getcwd()
    commands = [[sys.executable, client, "build", scene_file]]
    if check_scene:
        commands.append([sys.executable, client, "check"])
    if look:
        commands.append([sys.executable, client, "look", look, "--fast"])
    output = []
    ok = True
    for index, command in enumerate(commands):
        try:
            done = subprocess.run(command, cwd=workdir, capture_output=True, text=True,
                                  timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as ex:
            output.append(str(ex))
            ok = False
            if index == 0 and not keep_going:
                break
            continue
        text = (done.stdout or "") + (done.stderr or "")
        output.append(text.strip().splitlines()[-1] if text.strip() else
                      "exit {:d}".format(done.returncode))
        if done.returncode != 0:
            ok = False
            if index == 0 and not keep_going:
                if len(commands) > 1:
                    output.append("skipped follow-up check/look after build failure")
                break
    return ok, "\n".join(output)


def _stat_stamp(path):
    st = os.stat(path)
    return (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size)


def watch(scene_file, client, look=None, interval=1.0, once=False, timeout=600,
          out=sys.stdout, cwd=None, check_scene=False, quiet=False, max_missing=5,
          debounce=0.0, keep_going=False, max_builds=0):
    """Build FILE now and again each time it changes (until Ctrl-C, once=True, or max_builds)."""
    last = None
    missing = 0
    builds = 0
    step = max(0.05, float(interval))
    wait_debounce = max(0.0, float(debounce))
    limit = max(0, int(max_builds))
    while True:
        try:
            stamp = _stat_stamp(scene_file)
            missing = 0
        except OSError as ex:
            missing += 1
            if once or missing > max_missing:
                print("scene_live: {:s}".format(str(ex)), file=out, flush=True)
                return 1
            time.sleep(step)
            continue
        if stamp != last:
            if last is not None and wait_debounce > 0:
                time.sleep(wait_debounce)
                try:
                    stamp = _stat_stamp(scene_file)
                except OSError:
                    continue
            last = stamp
            builds += 1
            began = time.monotonic()
            ok, text = run_build(client, scene_file, look, timeout=timeout,
                                 cwd=cwd, check_scene=check_scene, keep_going=keep_going)
            if not quiet or not ok:
                now = time.strftime("%H:%M:%S")
                print("[{:s} #{:d} {:s}] {:s} ({:.1f} s)".format(
                    "ok" if ok else "FAIL", builds, now,
                    text.replace("\n", " | "),
                    time.monotonic() - began),
                    file=out, flush=True)
            if once or (limit and builds >= limit):
                return 0 if ok else 1
        time.sleep(step)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild scene.yaml when it changes")
    parser.add_argument("file", help="the scene or brief file to watch")
    parser.add_argument("--client", default=os.path.join(ROOT, "client.py"))
    parser.add_argument("--cwd", default=None, help="working directory for client.py (default: cwd)")
    parser.add_argument("--look", default=None, help="picture path to render after a build")
    parser.add_argument("--check", action="store_true", help="run `client.py check` after build")
    parser.add_argument("--keep-going", action="store_true",
                        help="still run --check/--look even if build fails")
    parser.add_argument("--quiet", action="store_true", help="print only failed builds")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--debounce", type=float, default=0.0,
                        help="seconds to wait after a change before rebuilding")
    parser.add_argument("--max-builds", type=int, default=0,
                        help="stop after N builds (0 = watch forever)")
    parser.add_argument("--once", action="store_true", help="build once and exit")
    args = parser.parse_args(argv)
    try:
        return watch(os.path.abspath(args.file), args.client, args.look, args.interval,
                     args.once, cwd=args.cwd, check_scene=args.check, quiet=args.quiet,
                     debounce=args.debounce, keep_going=args.keep_going,
                     max_builds=args.max_builds)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
