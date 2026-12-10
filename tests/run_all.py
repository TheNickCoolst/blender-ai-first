"""Runs every test that works without a person and sums them up.

    python3 tests/run_all.py [BLENDER] [--times FILE] [--jobs N] [--repeat N] [test_NAME.py ...]

BLENDER: as for the single tests; test files named: only those.

BLENDER may also come from $AIF_BLENDER, N from $AIF_TEST_JOBS (1: one file after the other),
and repeats from $AIF_TEST_REPEAT (1: once; > 1 to hunt flaky tests).
With N > 1, N files run side by side (each test starts its own Blenders, on free ports, in
temporary folders), the slowest first; the files that time themselves (SERIAL) run after them,
one at a time.

A test file is one line in the summary: its checks, how many failed, how long it took.
With $GITHUB_STEP_SUMMARY set (GitHub Actions) the same numbers go there as a table, slowest
file first, the sum below: which file eats the minutes. `--times FILE` writes them as JSON.
The exit code is 1 when anything failed. In GitHub Actions a failed file is an annotation of the
run too, with its failed checks or the end of its output: readable without the log.

A test file that runs longer than $AIF_TEST_TIMEOUT seconds (20 minutes) is interrupted, as by
Ctrl-C, so that it ends its Blenders, and fails with what it printed so far: the last check
before the one that hung. Without that a hang ended the CI job with no word of where.
"""
import concurrent.futures
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_TIMEOUT = 1200.0
TESTS = ["test_static.py", "test_channel.py", "test_server.py", "test_fuzz.py", "test_properties.py", "test_helper_fuzz.py", "test_session.py",
         "test_recovery.py", "test_agent_bench.py", "test_animation.py", "test_api.py",
         "test_assets.py", "test_bench.py", "test_extensions.py", "test_build.py", "test_commands.py",
         "test_compositing.py", "test_critique.py", "test_doctor.py", "test_gpu.py",
         "test_headless.py", "test_help.py", "test_helpers.py", "test_hints.py", "test_jobs.py",
         "test_kit.py", "test_kit_fixes.py", "test_light_camera.py", "test_modelling.py",
         "test_nogpu.py", "test_output.py", "test_package.py", "test_parallel.py",
         "test_parts.py", "test_arrange.py", "test_surfaces.py", "test_lookdev.py",
         "test_shots.py", "test_motion.py", "test_animate.py", "test_characters.py",
         "test_people.py", "test_script.py", "test_sims.py", "test_outdoors.py",
         "test_titles.py", "test_delivery.py", "test_looks.py", "test_exchange.py",
         "test_encode.py",
         "test_physics.py", "test_qc.py", "test_qc_fixes.py", "test_qc_more.py",
         "test_recipes.py", "test_rigging.py", "test_roadmap.py", "test_shapes.py",
         "test_speed.py", "test_textures.py", "test_tokens.py", "test_undo.py", "test_verify.py",
         "test_visual.py", "test_watch.py", "test_history.py", "test_live.py", "test_gui.py",
         "test_sandbox.py", "test_sandbox_escape.py", "test_perf.py", "test_e2e.py",
         "test_unused.py", "test_longrun.py", "test_explore.py", "test_vehicles.py", "test_props.py", "test_animals.py",
         "test_report.py", "test_run_all.py", "test_preview.py", "test_render_speed.py",
         "test_source_build_parity.py", "test_skill.py", "test_film.py"]

# Files that time themselves (start of a command, answers in ms, memory growth, several
# Blenders at once): with --jobs N they run after the others, one at a time.
SERIAL = {"test_speed.py", "test_perf.py", "test_parallel.py", "test_longrun.py",
          "test_watch.py", "test_server.py", "test_jobs.py", "test_channel.py",
          "test_recovery.py", "test_run_all.py"}
# Seconds of the slow files (Windows CI, bpy 5.3, one at a time): with --jobs N they start first.
SLOW = {"test_qc.py": 120, "test_qc_more.py": 94, "test_bench.py": 88, "test_nogpu.py": 77,
        "test_kit.py": 52, "test_help.py": 45, "test_characters.py": 32, "test_roadmap.py": 30,
        "test_visual.py": 15, "test_headless.py": 14, "test_looks.py": 40,
        "test_titles.py": 16}


def annotation(name, lines):
    """A GitHub Actions error annotation: one per file, its lines as the message."""
    text = "\n".join(line[:300] for line in lines[:15])[:3000]
    for plain, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        text = text.replace(plain, escaped)
    return "::error title={:s}::{:s}".format(name, text)


def interrupt(process):
    """Ctrl-C to the test and what it started, its finally blocks end its Blenders; killed when
    that takes longer than 30 s."""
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
    file: a pipe would wait for the Blenders the test left, which hold it open."""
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


def times_table(rows):
    """Markdown table of the files, slowest first, the sum in the last line."""
    lines = ["| File | Checks | Failed | Seconds |", "|---|---:|---:|---:|"]
    for name, passed, fails, seconds, _status in sorted(rows, key=lambda row: -row[3]):
        lines.append("| {:s} | {:d} | {:d} | {:.1f} |".format(name, passed, fails, seconds))
    lines.append("| **sum of {:d} files** | **{:d}** | **{:d}** | **{:.1f}** |".format(
        len(rows), sum(row[1] for row in rows), sum(row[2] for row in rows),
        sum(row[3] for row in rows)))
    return "\n".join(lines) + "\n"


def write_times(rows, times_file):
    """The table to $GITHUB_STEP_SUMMARY (added to what is there), the JSON to times_file. A file
    that cannot be written is a line of output, not a failed run."""
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    targets = []
    if summary:
        targets.append((summary, "a", "### Time per test file\n\n" + times_table(rows) + "\n"))
    if times_file:
        files = [dict(file=name, checks=passed, failed=fails, seconds=round(seconds, 2),
                      status=status) for name, passed, fails, seconds, status in rows]
        targets.append((times_file, "w", json.dumps(dict(
            files=sorted(files, key=lambda item: -item["seconds"]),
            checks=sum(row[1] for row in rows), failed=sum(row[2] for row in rows),
            seconds=round(sum(row[3] for row in rows), 2)), indent=1) + "\n"))
    for path, mode, text in targets:
        try:
            with open(path, mode, encoding="utf-8") as fh:
                fh.write(text)
        except OSError as ex:
            print("could not write the times to {:s}: {:s}".format(path, str(ex)))


def run_file(name, args, timeout):
    """One test file, run (twice after a crash of Blender): (row, failed, text to print), the
    row (name, checks passed, failed checks, seconds, status)."""
    path = os.path.join(HERE, name)
    shown = []
    failed = False
    start = time.monotonic()
    code, out, late = run_test(path, args, timeout)
    # Blender 4.x crashes now and then inside its own code (a signal: code -11): a file that
    # failed with such a crash runs once more, the crash shown. A crash in every run still
    # fails; a test that crashes Blender on purpose and passes runs once.
    crashed = re.search(r"Blender ended with code (-\d+)", out)
    passed_first = code == 0 and "all passed" in out and not re.search(r"^FAIL  ", out, re.M)
    if crashed and not late and not passed_first and \
            os.environ.get("AIF_TEST_RETRY", "1") != "0":
        shown.append(failure_text(out))
        shown.append("{:s}: Blender crashed (code {:s}), the file runs once more".format(
            name, crashed.group(1)))
        code, out, late = run_test(path, args, timeout)
    else:
        crashed = None
    seconds = time.monotonic() - start
    passed = len(re.findall(r"^ok    ", out, re.M))
    fails = re.findall(r"^FAIL  (.*)$", out, re.M)
    skipped = re.search(r"^skipped: (.*)$", out, re.M)
    if late:
        failed = True
        status = "FAILED, stopped after {:.0f} s: it hung after the last check above".format(
            timeout)
        fails.append("hung after: " + (re.findall(r"^ok    (.*)$", out, re.M) or
                                       ["its start"])[-1][:200])
        shown.append(failure_text(out))
    elif skipped:
        status = "skipped (" + skipped.group(1) + ")"
    elif code == 0 and not fails and "all passed" in out:
        skips = len(re.findall(r"^skip  ", out, re.M))
        status = "all passed" + (" ({:d} skipped)".format(skips) if skips else "") + (
            " on a second run, the first crashed (code {:s})".format(
            crashed.group(1)) if crashed else "")
    else:
        failed = True
        status = "FAILED, exit {:d}".format(code)
        shown.append(failure_text(out))
    if failed and os.environ.get("GITHUB_ACTIONS") == "true":
        shown.append(annotation(name, fails or out.strip().splitlines()[-12:]))
    row = (name, passed, len(fails), seconds, status)
    shown.append("{:<18s} {:3d} ok {:2d} failed {:6.1f} s  {:s}".format(
        name, passed, len(fails), seconds, status))
    return row, failed, "\n".join(shown)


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


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        times_file = option(args, "--times", str)
        jobs = option(args, "--jobs", int)
        repeat = option(args, "--repeat", int)
    except ValueError as ex:
        print(str(ex).replace("--times needs a value", "--times needs a FILE"))
        return 2
    if jobs is None:
        try:
            jobs = int(os.environ.get("AIF_TEST_JOBS", "1"))
        except ValueError:
            jobs = 1
    jobs = max(1, jobs)
    if repeat is None:
        try:
            repeat = int(os.environ.get("AIF_TEST_REPEAT", "1"))
        except ValueError:
            repeat = 1
    repeat = max(1, repeat)
    try:
        timeout = float(os.environ.get("AIF_TEST_TIMEOUT", TEST_TIMEOUT))
    except ValueError:
        timeout = TEST_TIMEOUT
    # Test files named among the arguments: only those.
    chosen = [arg for arg in args if re.fullmatch(r"test_\w+\.py", os.path.basename(arg))]
    args = [arg for arg in args if arg not in chosen]
    chosen = {os.path.basename(arg) for arg in chosen}
    names = [name for name in TESTS if os.path.exists(os.path.join(HERE, name)) and
             (not chosen or name in chosen)]
    rows = []
    failed = []
    lock = threading.Lock()

    def one(name):
        row, bad, text = run_file(name, args, timeout)
        with lock:
            rows.append(row)
            failed.append(bad)
            print(text, flush=True)

    for round_no in range(1, repeat + 1):
        if repeat > 1:
            print("=== round {:d}/{:d} ===".format(round_no, repeat), flush=True)
        # Side by side, the files that do not time themselves; those that do (SERIAL) after them,
        # one at a time, in a quiet machine.
        together = [name for name in names if name not in SERIAL] if jobs > 1 else []
        if together:
            print("{:d} files {:d} at a time, then {:d} one by one".format(
                len(together), jobs, len(names) - len(together)), flush=True)
            with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
                # The slowest first: the last file does not run alone for minutes.
                for done in [pool.submit(one, name) for name in sorted(
                        together, key=lambda name: -SLOW.get(name, 0))]:
                    done.result()
        for name in names:
            if name not in together:
                one(name)
    total = sum(row[1] for row in rows)
    write_times(rows, times_file)
    print("{:d} checks passed in {:d} files, {:s}".format(
        total, len(rows), "something FAILED" if any(failed) else "nothing failed"))
    return 1 if any(failed) else 0


if __name__ == "__main__":
    sys.exit(main())
