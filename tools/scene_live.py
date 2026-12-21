#!/usr/bin/env python3
"""Live preview for scene.yaml / brief files (idea 300): rebuild when the file changes.

    python3 tools/scene_live.py scene.yaml
    python3 tools/scene_live.py scene.yaml --look out/live.jpg
    python3 tools/scene_live.py scene.yaml --once

It watches the modification time of FILE; on every change it runs

    python3 client.py build FILE
    python3 client.py look out/live.jpg --fast        (with --look)

in the repository root. Pair it with `python3 gui/stream.py --dir out` to see the
picture in a browser, or with `diff --web` between two saved looks. Ctrl-C ends it.
No extra packages: polling the mtime works on every file system.
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_build(client, scene_file, look=None, timeout=600):
    """Build FILE, then render the look picture when given. Returns (ok, output)."""
    commands = [[sys.executable, client, "build", scene_file]]
    if look:
        commands.append([sys.executable, client, "look", look, "--fast"])
    output = []
    ok = True
    for command in commands:
        try:
            done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                  timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as ex:
            output.append(str(ex))
            ok = False
            continue
        text = (done.stdout or "") + (done.stderr or "")
        output.append(text.strip().splitlines()[-1] if text.strip() else
                      "exit {:d}".format(done.returncode))
        if done.returncode != 0:
            ok = False
    return ok, "\n".join(output)


def watch(scene_file, client, look=None, interval=1.0, once=False, timeout=600,
          out=sys.stdout):
    """Build FILE now and again each time it changes (until Ctrl-C or once=True)."""
    last = None
    while True:
        try:
            stamp = (os.path.getmtime(scene_file), os.path.getsize(scene_file))
        except OSError as ex:
            print("scene_live: {:s}".format(str(ex)), file=out, flush=True)
            return 1
        if stamp != last:
            last = stamp
            began = time.monotonic()
            ok, text = run_build(client, scene_file, look, timeout=timeout)
            print("[{:s}] {:s} ({:.1f} s)".format("ok" if ok else "FAIL",
                                                  text.replace("\n", " | "),
                                                  time.monotonic() - began),
                  file=out, flush=True)
            if once:
                return 0 if ok else 1
        time.sleep(max(0.1, float(interval)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild scene.yaml when it changes")
    parser.add_argument("file", help="the scene or brief file to watch")
    parser.add_argument("--client", default=os.path.join(ROOT, "client.py"))
    parser.add_argument("--look", default=None, help="picture path to render after a build")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--once", action="store_true", help="build once and exit")
    args = parser.parse_args(argv)
    try:
        return watch(os.path.abspath(args.file), args.client, args.look, args.interval,
                     args.once)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
