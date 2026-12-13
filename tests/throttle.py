"""Runs the test suite while the CPU is loaded, to catch tests that only pass on a quiet
machine (idea #202, "Tests unter CPU-Drosselung").

    python3 tests/throttle.py [BLENDER] [--only test_NAME.py ...] [--workers N] [--seconds S]

The point: CI runners are slow and shared, so a timing-sensitive test can pass here on an idle
laptop and fail there. This starts N busy worker processes (a tight Python loop each, N defaults
to cpu_count() - 1) to take the machine over, then runs the chosen tests exactly as
tests/run_all.py runs them (subprocess, the same timeout, the same "all passed" and exit 0
detection). The workers are always stopped again, also when a test fails or you press Ctrl-C:
they run in a finally block.

A failure here is a hint that a test times something too tightly, not proof: under load a test
may fail that would pass in CI. With --only the named test files run, one after the other;
without it every file of tests/run_all.py TESTS runs. --seconds S caps how long the whole run
takes (nothing is started after it; a running test still ends by itself).

BLENDER, when given, is handed to the tests as tests/run_all.py hands it over ($AIF_BLENDER
works too). --workers N must be at least 1.

    python3 tests/throttle.py --workers 1 --only test_static.py
"""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_TIMEOUT = 1200.0
# An infinite loop, the worker eats one core until it is killed.
WORKER = (
    "import signal, sys\n"
    "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
    "signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))\n"
    "value = 0\n"
    "while True:\n"
    "    value = (value * 1103515245 + 12345) & 0x7fffffff\n"
)


def test_files():
    """The files of tests/run_all.py TESTS, as run_all.py lists them (it is the one that says
    which tests there are)."""
    import run_all
    return [name for name in run_all.TESTS if os.path.exists(os.path.join(HERE, name))]


def interrupt(process):
    """Ctrl-C to the test and what it started, its finally blocks end its Blenders; killed when
    that takes longer than 30 s. As in run_all.py."""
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


def run_test(path, args, timeout):
    """(exit code, output, whether it ran out of time) of one test file. The output goes to a
    file: a pipe would wait for the Blenders the test left, which hold it open. As in
    run_all.py."""
    group = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else \
        dict(start_new_session=True)
    with tempfile.TemporaryFile() as log:
        # UTF-8 both ways, also where the locale is another (Windows: cp1252).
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
        return process.returncode, log.read().decode("utf-8", "replace"), late


def failure_text(out):
    """What to show of a test that failed: its first failed checks, the end of the output of a
    Blender that ended during it (a crash: where, by the faulthandler), then the end of all."""
    parts = [line[:600] for line in re.findall(r"^FAIL  .*$", out, re.M)[:3]]
    crash = out.find("Blender ended with code")
    if crash >= 0:
        parts.append(out[crash:crash + 4000])
    parts.append(out[-1500:] if parts else out[-3000:])
    return "\n".join(parts)


def run_file(name, args, timeout):
    """One test file: (name, failed, text to print). It ran fine when it exited 0, ended with
    "all passed" and had no FAIL line, exactly as run_all.py decides it."""
    path = os.path.join(HERE, name)
    start = time.monotonic()
    code, out, late = run_test(path, args, timeout)
    seconds = time.monotonic() - start
    fails = re.findall(r"^FAIL  (.*)$", out, re.M)
    lines = []
    if late:
        failed = True
        status = "FAILED, stopped after {:.0f} s: it hung under the load".format(timeout)
        lines.append(failure_text(out))
    elif code == 0 and not fails and "all passed" in out:
        failed = False
        status = "all passed"
    else:
        failed = True
        status = "FAILED, exit {:d}".format(code)
        lines.append(failure_text(out))
    lines.append("{:<18s} {:6.1f} s  {:s}  {:s}".format(
        name, seconds, "PASS" if not failed else "FAIL", status))
    return name, failed, "\n".join(lines)


def option(args, flag, convert):
    """The value after flag in args, both taken out of args; None without the flag. A missing
    or wrong value: ValueError with what to write."""
    if flag not in args:
        return None
    at = args.index(flag)
    if at + 1 >= len(args):
        raise ValueError(flag + " needs a value")
    try:
        value = convert(args[at + 1])
    except ValueError:
        raise ValueError("{:s}: not {:s}".format(flag, args[at + 1]))
    del args[at:at + 2]
    return value


def start_workers(count):
    """N busy processes, each running WORKER; a list of Popen, ready to be stopped."""
    processes = []
    for _ in range(count):
        processes.append(subprocess.Popen([sys.executable, "-c", WORKER],
                                          stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL,
                                          start_new_session=(os.name != "nt")))
    return processes


def stop_workers(processes):
    """Terminate and reap every worker; a stubborn one is killed. Asks politely first so a
    worker ends by itself, then SIGKILL for the rest."""
    for process in processes:
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
    deadline = time.monotonic() + 10
    for process in processes:
        left = max(0.0, deadline - time.monotonic())
        try:
            process.wait(left)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass
            process.wait()


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        workers = option(args, "--workers", int)
        seconds = option(args, "--seconds", float)
        only = option(args, "--only", str)
    except ValueError as ex:
        print(str(ex))
        return 2
    # The names after --only are read until the next flag; --only may repeat.
    chosen = []
    if only is not None:
        chosen.append(only)
    while "--only" in args:
        at = args.index("--only")
        for value in args[at + 1:]:
            if value.startswith("--"):
                break
            chosen.append(value)
        args = args[:at] + args[at + 1 + sum(1 for value in args[at + 1:]
                                             if not value.startswith("--")):]

    if workers is None:
        workers = max(1, (os.cpu_count() or 1) - 1)
    if workers < 1:
        print("--workers must be 1 or more")
        return 2
    try:
        timeout = float(os.environ.get("AIF_TEST_TIMEOUT", TEST_TIMEOUT))
    except ValueError:
        timeout = TEST_TIMEOUT

    # Test files named among the arguments (also the ones of --only): only those.
    wanted = {os.path.basename(name) for name in chosen}
    wanted.update(os.path.basename(arg) for arg in args
                  if re.fullmatch(r"test_\w+\.py", os.path.basename(arg)))
    args = [arg for arg in args
            if not re.fullmatch(r"test_\w+\.py", os.path.basename(arg))]
    names = [name for name in test_files() if not wanted or name in wanted]

    print("{:d} files, {:d} workers loading the CPU{:s}".format(
        len(names), workers, ", at most {:.0f} s".format(seconds) if seconds else ""),
        flush=True)
    processes = start_workers(workers)
    failed = []
    start = time.monotonic()
    try:
        for name in names:
            if seconds and time.monotonic() - start > seconds:
                print("{:s} not run, --seconds {:.0f} is over".format(name, seconds))
                failed.append(name)
                continue
            _name, bad, text = run_file(name, args, timeout)
            print(text, flush=True)
            if bad:
                failed.append(name)
    finally:
        stop_workers(processes)

    print("{:d} files, {:d} failed, {:.1f} s under load".format(
        len(names), len(failed), time.monotonic() - start))
    if failed:
        print("a failure under load is a hint of a timing-sensitive test, not proof: it may "
              "pass in CI. Check the test before blaming it.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
