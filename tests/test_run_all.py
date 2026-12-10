"""Checks without Blender: run_all.py writes the time of each test file to the GitHub step
summary (a Markdown table) and with --times FILE as JSON; --jobs N runs files side by side;
--repeat N runs the suite multiple times to catch flaky tests.

    python3 tests/test_run_all.py
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402

PASSING = '''import time
time.sleep(0.3)
print("ok    one")
print("ok    two")
print("all passed")
'''
FAILING = '''print("ok    one")
print("FAIL  two")
print("1 failed: two")
raise SystemExit(1)
'''


def short(text):
    """Detail of a check on one line: the outer run_all counts lines that start with ok/FAIL."""
    return repr(text[-800:])


def main():
    with tempfile.TemporaryDirectory() as directory:
        for name, source in (("test_fast_a.py", PASSING), ("test_mini_b.py", FAILING)):
            with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
                fh.write(source)
        summary = os.path.join(directory, "summary.md")
        with open(summary, "w", encoding="utf-8") as fh:
            fh.write("earlier step\n")
        times = os.path.join(directory, "times.json")
        # Two mini files in place of the real list, run as run_all.py runs them.
        code = ("import sys; sys.path.insert(0, {here!r}); import run_all; "
                "run_all.HERE = {dir!r}; run_all.TESTS = ['test_fast_a.py', 'test_mini_b.py']; "
                "sys.exit(run_all.main(['--times', {times!r}]))").format(
            here=HERE, dir=directory, times=times)
        env = {key: value for key, value in os.environ.items() if key != "GITHUB_ACTIONS"}
        env["GITHUB_STEP_SUMMARY"] = summary
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                env=env, timeout=120)
        check("run_all with a failed mini file exits 1", result.returncode == 1,
              short(result.stdout + result.stderr))
        with open(summary, encoding="utf-8") as fh:
            text = fh.read()
        check("the step summary keeps what was there", text.startswith("earlier step\n"),
              short(text))
        lines = [line for line in text.splitlines() if line.startswith("| test_")]
        check("the summary table has both files", len(lines) == 2 and
              "test_fast_a.py" in lines[0] and "test_mini_b.py" in lines[1], short(text))
        check("slowest first, with checks and failures", lines[:1] and
              lines[0].startswith("| test_fast_a.py | 2 | 0 |") and
              lines[1].startswith("| test_mini_b.py | 1 | 1 |"), short(text))
        check("the sum is the last row", "| **sum of 2 files** | **3** | **1** |" in
              text.splitlines()[-2] if len(text.splitlines()) > 1 else False, short(text))
        try:
            with open(times, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as ex:
            data = {}
            print(repr(ex))
        files = data.get("files", [])
        check("--times writes the same numbers as JSON",
              [item.get("file") for item in files] == ["test_fast_a.py", "test_mini_b.py"] and
              files[0]["checks"] == 2 and files[1]["failed"] == 1 and data.get("checks") == 3 and
              files[0]["seconds"] >= 0.3, json.dumps(data))
        result = subprocess.run([sys.executable, "-c", code.replace(
            "['--times', {!r}]".format(times), "['--times']")], capture_output=True, text=True,
            env=env, timeout=60)
        check("--times without FILE is an error, nothing runs", result.returncode == 2 and
              "--times needs a FILE" in result.stdout, short(result.stdout + result.stderr))
        jobs(directory, env)
        repeat(directory, env)
    finish()


SLEEPER = '''import time
began = time.time()
time.sleep(1.0)
print("ok    slept from {:.2f}".format(began))
print("all passed")
'''


def jobs(directory, env):
    """--jobs 2: two files that sleep a second each end together; a SERIAL file runs after them,
    alone."""
    for name in ("test_sleep_a.py", "test_sleep_b.py", "test_sleep_c.py"):
        with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
            fh.write(SLEEPER)
    times = os.path.join(directory, "jobs.json")
    code = ("import sys, time; sys.path.insert(0, {here!r}); import run_all; "
            "run_all.HERE = {dir!r}; run_all.TESTS = ['test_sleep_a.py', 'test_sleep_b.py', "
            "'test_sleep_c.py']; run_all.SERIAL = {{'test_sleep_a.py'}}; began = time.time(); "
            "code = run_all.main(['--jobs', '2', '--times', {times!r}]); "
            "print('took %.2f' % (time.time() - began)); sys.exit(code)").format(
        here=HERE, dir=directory, times=times)
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            env=env, timeout=120)
    out = result.stdout
    took = float(out.rsplit("took ", 1)[-1]) if "took " in out else 99.0
    starts = {}
    for line in out.splitlines():
        if line.startswith("test_sleep_"):
            starts[line.split()[0]] = line
    check("--jobs 2: three files of 1 s in about 2 s, all passed", result.returncode == 0 and
          1.9 < took < 2.9 and "3 checks passed in 3 files" in out, short(out + result.stderr))
    check("the SERIAL file runs after the others", out.find("test_sleep_a.py") >
          max(out.find("test_sleep_b.py"), out.find("test_sleep_c.py")) and
          "2 files 2 at a time, then 1 one by one" in out, short(out))
    result = subprocess.run([sys.executable, "-c", code.replace("'2'", "'two'")],
                            capture_output=True, text=True, env=env, timeout=60)
    check("--jobs with a wrong number is an error", result.returncode == 2 and
          "--jobs: not two" in result.stdout, short(result.stdout + result.stderr))


def repeat(directory, env):
    """--repeat N runs the selected test files N times to uncover flaky tests."""
    code = ("import sys; sys.path.insert(0, {here!r}); import run_all; "
            "run_all.HERE = {dir!r}; run_all.TESTS = ['test_fast_a.py']; "
            "sys.exit(run_all.main(['--repeat', '2']))").format(here=HERE, dir=directory)
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            env=env, timeout=120)
    out = result.stdout
    check("--repeat 2 runs the test file twice and sums all checks",
          result.returncode == 0 and "=== round 1/2 ===" in out and "=== round 2/2 ===" in out and
          "4 checks passed in 2 files" in out, short(out + result.stderr))
    result = subprocess.run([sys.executable, "-c", code.replace("'2'", "'bad'")],
                            capture_output=True, text=True, env=env, timeout=60)
    check("--repeat with a wrong number is an error", result.returncode == 2 and
          "--repeat: not bad" in result.stdout, short(result.stdout + result.stderr))


if __name__ == "__main__":
    main()
