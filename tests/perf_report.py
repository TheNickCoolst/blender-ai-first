"""How long the commands an agent uses most take on this machine, as a table: a report, not a
test (nothing fails on a number). CI runs it on Linux, Windows and macOS and puts the table in
the step summary, so a change in speed shows per platform.

    python3 tests/perf_report.py /path/to/blender [--out FILE]   # or a Python with bpy

Each command runs through client.py as the agent runs it, the median of a few runs. `look`
twice: as it is (a software GPU: Cycles draws the preview, `_slow_preview` in kit.py) and with
BLENDER_AI_FIRST_PREVIEW=eevee, as before that change, in a Blender of its own.
"""
import os
import platform
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
COMMANDS = [("ping", ["ping"], 5), ("scene", ["scene"], 5), ("run -c 1", ["run", "-c", "1"], 5),
            ("inspect Cube", ["inspect", "Cube"], 5), ("check", ["check"], 3),
            ("look --fast", ["look", "{dir}/fast.jpg", "--fast"], 3),
            ("look", ["look", "{dir}/look.jpg"], 3), ("critique", ["critique"], 3)]
# The same, in a Blender that renders look's preview with the scene's EEVEE.
BEFORE = [("look (EEVEE preview)", ["look", "{dir}/eevee.jpg"], 1),
          ("critique (EEVEE preview)", ["critique"], 1)]


def timed(argv, runs, directory):
    """(median seconds, exit code, last line of the answer) of client.py with these arguments."""
    times = []
    done = None
    for _ in range(runs):
        began = time.perf_counter()
        done = subprocess.run([sys.executable, CLIENT] + [a.format(dir=directory) for a in argv],
                              capture_output=True, text=True, timeout=300)
        times.append(time.perf_counter() - began)
    text = (done.stdout + done.stderr).strip().splitlines()
    return sorted(times)[len(times) // 2], done.returncode, text[-1][:80] if text else ""


def measure(blender, commands, **env):
    """Rows (name, seconds, code, answer) of the commands in a fresh Blender with env set."""
    with tempfile.TemporaryDirectory() as directory:
        saved = dict(os.environ)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0", **env)
        try:
            began = time.perf_counter()
            process, _session = start(blender, directory)
            rows = [("start (to the session file)", time.perf_counter() - began, 0, "")]
            try:
                gpu = subprocess.run([sys.executable, CLIENT, "run", "-c",
                                      "import gpu\nresult = gpu.platform.device_type_get() + "
                                      "' ' + gpu.platform.renderer_get()"],
                                     capture_output=True, text=True, timeout=120).stdout.strip()
                rows.append(("GPU: " + gpu.strip('"'), 0.0, 0, ""))
                for name, argv, runs in commands:
                    rows.append((name,) + timed(argv, runs, directory))
            finally:
                stop(process)
        finally:
            os.environ.clear()
            os.environ.update(saved)
    return rows


def table(rows):
    lines = ["### Command times, {:s} {:s}, Python {:s}".format(
        platform.system(), platform.machine(), platform.python_version()), "",
        "| Command | Seconds | Exit | Answer |", "|---|---:|---:|---|"]
    for name, seconds, code, answer in rows:
        lines.append("| {:s} | {:.3f} | {:d} | {:s} |".format(
            name, seconds, code, answer.replace("|", "/")))
    return "\n".join(lines) + "\n"


def main():
    args = sys.argv[1:]
    out = None
    if "--out" in args:
        at = args.index("--out")
        out = args[at + 1]
        del args[at:at + 2]
    blender = blender_path([sys.argv[0]] + args)
    rows = measure(blender, COMMANDS) + measure(blender, BEFORE, BLENDER_AI_FIRST_PREVIEW="eevee")
    text = table(rows)
    print(text, flush=True)
    for path in filter(None, (out, os.environ.get("GITHUB_STEP_SUMMARY"))):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
