"""Line coverage of the client modules, for working on them.

    python3 tests/coverage.py [--source A,B] [--html] [-- tests/run_all.py ...]

`tests/run_all.py` starts every test file as its own process, and each of those starts
Blender: plain `coverage run` would see none of it. This helper therefore runs the suite
through coverage with `--parallel` and `COVERAGE_PROCESS_START`, so the child processes
write their own data, and combines them afterwards. The tests must be launched with the
same Python that has coverage; that is what `uv run --no-project --with coverage` is for.

This is a developer tool, not a test: it is not in `tests/run_all.py`'s TESTS and nothing
imports it. coverage is not a dependency of the project (like ruff):

    uv run --no-project --with coverage python -m coverage

Without it the helper says so in one line and ends non-zero: no traceback.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# The client-side Python: the modules a person runs, not tests/ or extensions/.
DEFAULT_SOURCE = (["clientlib.py", "client.py", "kit.py", "server.py", "qc.py", "mcp_server.py"] +
                  sorted(name for name in os.listdir(ROOT)
                         if name.startswith("kit_") and name.endswith(".py")))

# The rc for the child processes: same interpreter, one data file each, combined later.
RC = """[run]
parallel = true
source = {here}

[report]
show_missing = true
"""

# Process start hook for the children: `coverage.process_startup()` reads COVERAGE_PROCESS_START.
SITECUSTOMIZE = """\
try:
    import coverage
    coverage.process_startup()
except Exception:
    pass
"""


def option(args, flag, convert):
    """The value after flag, both taken out of args; None without the flag. A missing or wrong
    value: ValueError with what to write."""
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


def cover(cargs, env):
    """One `uv run --with coverage python -m coverage` call: (returncode, output). A missing
    coverage is code 1 with what uv printed, not an exception here."""
    try:
        done = subprocess.run(["uv", "run", "--no-project", "--with", "coverage", "python",
                               "-m", "coverage", *cargs], cwd=ROOT, env=env,
                              capture_output=True, text=True)
    except OSError as ex:
        return 1, "uv could not run: {:s}".format(str(ex))
    return done.returncode, (done.stdout or "") + (done.stderr or "")


def shows(out):
    if out.strip():
        print(out, end="" if out.endswith("\n") else "\n")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        source = option(args, "--source", str)
        use_html = "--html" in args
    except ValueError as ex:
        print(str(ex))
        return 2
    if use_html:
        args = [arg for arg in args if arg != "--html"]
    # Everything after `--` is what to run under coverage; default: the whole suite.
    if "--" in args:
        at = args.index("--")
        command = args[at + 1:]
        args = args[:at] + args[at + 1:]
    else:
        command = [os.path.join("tests", "run_all.py")]
    includes = DEFAULT_SOURCE if not source else [name.strip() for name in source.split(",")]
    glob = ",".join(includes)

    # Quick check that coverage is there at all, with one line instead of a traceback.
    code, out = cover(["--version"], os.environ)
    if code != 0:
        print("coverage not available: run `uv run --no-project --with coverage python -m"
              " coverage` (it is not a dependency)")
        print(out.strip()[:400])
        return 1

    work = tempfile.mkdtemp(prefix="aif-coverage-")
    try:
        rc = os.path.join(work, "coveragerc")
        with open(rc, "w", encoding="utf-8") as fh:
            fh.write(RC.format(here=ROOT.replace(os.sep, "/")))
        with open(os.path.join(work, "sitecustomize.py"), "w", encoding="utf-8") as fh:
            fh.write(SITECUSTOMIZE)
        env = dict(os.environ)
        env["COVERAGE_PROCESS_START"] = rc
        env["COVERAGE_FILE"] = os.path.join(work, ".coverage")
        env["PYTHONPATH"] = os.pathsep.join(
            [work] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        env["PYTHONIOENCODING"] = "utf-8"

        # Run the suite: the children write `.coverage.*` into work (COVERAGE_FILE's folder).
        run = ["run", "--parallel-mode", "--rcfile", rc, "-m", *_module_of(command)]
        run_code, out = cover(run, env)
        shows(out)
        combine_code, out = cover(["combine", "--rcfile", rc], env)
        shows(out)
        # The report even when the tests failed: the numbers are what one came for.
        extras = [["report", "-m", "--include", glob, "--rcfile", rc]]
        if use_html:
            extras.append(["html", "-d", "htmlcov", "--include", glob, "--rcfile", rc])
        code = run_code or combine_code
        for extra in extras:
            more_code, more_out = cover(extra, env)
            shows(more_out)
            code = code or more_code
        if use_html:
            print("htmlcov/ written")
        return code
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _module_of(command):
    """The given command as a `-m` module path: `tests/run_all.py` -> `tests.run_all`. A path
    that is not a .py file under the root is taken as a module name already."""
    if not command:
        return ["tests.run_all"]
    path = command[0]
    if not path.endswith(".py"):
        return command
    rel = os.path.relpath(os.path.abspath(path) if os.path.isabs(path)
                          else os.path.join(ROOT, path), ROOT)
    dotted = rel[:-3].replace(os.sep, ".")
    return [dotted] + command[1:]


if __name__ == "__main__":
    sys.exit(main())
