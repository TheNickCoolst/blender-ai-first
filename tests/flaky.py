"""Runs every test file several times and reports the ones that do not pass every time: a
wackelig (flaky) test fails once and passes the next run, which a single run never shows.

    python3 tests/flaky.py [BLENDER] [--times N] [--only test_NAME.py ...]

BLENDER: as for the single tests; test files named after --only: only those (also plain
test_NAME.py arguments). BLENDER may also come from $AIF_BLENDER.

Each file runs N times (default 3), every run a separate subprocess exactly as run_all.py
runs a file: a run passed when its exit code is 0 and its output says "all passed" and has
no "FAIL  " line. A file's line is PASS x/N, FLAKY (k/N) when it failed k of N runs, or
FAIL when it failed every run. Only the flaky and failed files are listed at the end. The
exit code is 1 when any file was flaky or failed.

This is a tool, not a test: it is not in run_all.py's TESTS.
"""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_all import TESTS, TEST_TIMEOUT, option  # noqa: E402


def interrupt(process):
    """Ctrl-C to the test and what it started, its finally blocks end its Blenders; killed when
    that takes longer than 30 s. As run_all.py interrupts a file that runs out of time."""
    try:
        if os.name == "nt":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(process.pid, signal.SIGINT)
        process.wait(30)
    except (OSError, subprocess.TimeoutExpired):
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           capture_output=True)
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
        process.wait()


def run_once(path, args, timeout):
    """(passed, seconds) of one run of one test file: exit code 0 and "all passed" in the
    output, no failed check. Mirrors run_all.py: the output to a file (a pipe would wait for
    the Blenders the test left), Ctrl-C on a run that takes longer than timeout."""
    group = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else \
        dict(start_new_session=True)
    start = time.monotonic()
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen([sys.executable, path, *args], stdout=log,
                                   stderr=subprocess.STDOUT,
                                   env=dict(os.environ, PYTHONIOENCODING="utf-8",
                                            PYTHONUNBUFFERED="1"), **group)
        late = False
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            late = True
            interrupt(process)
        except KeyboardInterrupt:
            interrupt(process)
            raise
        log.seek(0)
        out = log.read().decode("utf-8", "replace")
    seconds = time.monotonic() - start
    passed = (not late and process.returncode == 0 and "all passed" in out and
              not re.search(r"^FAIL  ", out, re.M))
    return passed, seconds


def run_file(name, args, timeout, times):
    """Runs one file `times` times: (line to print, whether it was flaky or failed). The line
    is PASS x/N, FLAKY (k/N) with the seconds of every failed run, or FAIL."""
    path = os.path.join(HERE, name)
    failed = []
    seconds = []
    for run in range(1, times + 1):
        ok, took = run_once(path, args, timeout)
        seconds.append(took)
        if not ok:
            failed.append(run)
    if not failed:
        line = "{:<18s} PASS {:d}/{:d}".format(name, times, times)
    elif len(failed) == times:
        line = "{:<18s} FAIL (0/{:d}, every run failed)".format(name, times)
    else:
        line = "{:<18s} FLAKY ({:d}/{:d}), failed on run {:s} ({:s} s)".format(
            name, len(failed), times, ",".join(str(run) for run in failed),
            ", ".join("{:.1f}".format(seconds[run - 1]) for run in failed))
    return line, bool(failed)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        times = option(args, "--times", int)
    except ValueError as ex:
        print(str(ex).replace("--times needs a value", "--times needs a NUMBER"))
        return 2
    if times is None:
        try:
            times = int(os.environ.get("AIF_FLAKY_TIMES", "3"))
        except ValueError:
            times = 3
    times = max(1, times)
    try:
        timeout = float(os.environ.get("AIF_TEST_TIMEOUT", TEST_TIMEOUT))
    except ValueError:
        timeout = TEST_TIMEOUT
    # Files after --only (and plain test_NAME.py arguments): only those.
    chosen = [os.path.basename(arg) for arg in args
              if re.fullmatch(r"test_\w+\.py", os.path.basename(arg))]
    args = [arg for arg in args if not re.fullmatch(r"test_\w+\.py", os.path.basename(arg))]
    chosen = set(chosen)
    names = [name for name in TESTS if os.path.exists(os.path.join(HERE, name)) and
             (not chosen or name in chosen)]
    if not names:
        print("no test file to run" + (" (--only {:s})".format(", ".join(sorted(chosen)))
                                       if chosen else ""))
        return 2
    bad = []
    for name in names:
        line, wrong = run_file(name, args, timeout, times)
        print(line, flush=True)
        if wrong:
            bad.append(name)
    print("{:d} files {:d} times each, {:s}".format(
        len(names), times, "FLAKY or FAILED: " + ", ".join(bad) if bad else "nothing flaky"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
