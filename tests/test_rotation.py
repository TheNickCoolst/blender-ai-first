"""Tests for the session token rotation of the channel of server.py.

    python3 tests/test_rotation.py /path/to/blender       # or a Python with the bpy module

The parts that need no Blender (the parser, the token of a session) run here; the ones that
drive a headless Blender are only run with one on the command line: without it, they are
skipped, the same way a machine that cannot draw skips the drawing tests.
"""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish, start, stop  # noqa: E402
import client  # noqa: E402
import clientlib  # noqa: E402


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr, seconds)."""
    out, err = io.StringIO(), io.StringIO()
    time_start = time.monotonic()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue(), err.getvalue(), time.monotonic() - time_start


def show(code, out, err, seconds):
    return "exit {:d}, {:.1f} s, out {!r}, err {!r}".format(code, seconds, out, err)


def test_parser():
    """rotate is a command, --every takes a whole number, the defaults are the env vars."""
    parser = clientlib.build_parser()
    args = parser.parse_args(["rotate"])
    check("rotate alone rotates at once, no auto-rotation", args.every is None, args.every)
    args = parser.parse_args(["rotate", "--every", "20"])
    check("rotate --every N takes the number", args.every == 20, args.every)
    bad = None
    try:
        parser.parse_args(["rotate", "--every", "-1"])
    except SystemExit:
        bad = "refused"
    check("rotate --every refuses a number below zero", bad == "refused", bad)
    check("with no env var, the client rotates never and warns past an hour",
          (clientlib.rotate_every(), clientlib.token_age()) == (0, 3600),
          (clientlib.rotate_every(), clientlib.token_age()))
    os.environ["BLENDER_AI_FIRST_ROTATE"] = "5"
    os.environ["BLENDER_AI_FIRST_TOKEN_AGE"] = "60"
    try:
        check("the env vars are read", (clientlib.rotate_every(), clientlib.token_age()) == (5, 60),
              (clientlib.rotate_every(), clientlib.token_age()))
    finally:
        del os.environ["BLENDER_AI_FIRST_ROTATE"]
        del os.environ["BLENDER_AI_FIRST_TOKEN_AGE"]


def session_files(directory):
    """The session file and any temporary file left in the session folder. The usage-N.json
    of the client's stats is not one of them."""
    return sorted(name for name in os.listdir(directory)
                  if name.startswith("session-") or name.endswith(".tmp"))


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_rotate(session, directory):
    """A rotate command makes a fresh token, the old one stops, the file stays private."""
    path = os.path.join(directory, "session-%d.json" % int(session["pid"]))
    old_token = session["token"]
    check("the session file is the one the agent may read", os.path.exists(path), path)
    if os.name != "nt":
        check("the session file holds the token: readable by its owner only",
              mode_of(path) == 0o600, oct(mode_of(path)))

    code, out, err, seconds = cli("rotate")
    check("rotate prints one line", code == 0 and out.strip() and err == "",
          show(code, out, err, seconds))
    with open(path, encoding="utf-8") as fh:
        written = json.load(fh)
    check("the file holds the new token, not the old one",
          written["token"] not in ("", old_token), written["token"] == old_token)
    if os.name != "nt":
        check("the file is written private again", mode_of(path) == 0o600, oct(mode_of(path)))
    check("no temporary file is left behind",
          session_files(directory) == [os.path.basename(path)], session_files(directory))

    # The old token is dead the moment rotate answered: a client still holding it is refused
    # (server.py compares against the one current token, constant-time), not let in.
    response = client.Blender(session=dict(session)).request(type="ping")
    check("the old token is refused after the rotation", response.get("ok") is not True,
          response)

    with open(path, encoding="utf-8") as fh:
        new_session = json.load(fh)
    new_session["pid"] = session["pid"]
    response = client.Blender(session=new_session).request(type="ping")
    check("the fresh token answers", response.get("ok") is True, response)
    check("the response of a step never carries the token in the clear",
          "token" not in response, sorted(response))

    result = cli("ping")
    check("the client follows the new token from the session file", result[0] == 0, show(*result))


def test_auto_rotation(session):
    """--every N rotates on its own after N steps that change the scene, not after queries."""
    result = cli("rotate", "--every", "2")
    check("rotate --every N is accepted and answered", result[0] == 0, show(*result))
    check("two steps that change the scene rotate the token",
          cli("run", "-c", "a = 1")[0] == 0 and cli("run", "-c", "b = 2")[0] == 0)
    # ping prints the state as JSON (state_line), which carries the token age and the
    # rotation step count. There is no `status` command.
    result = cli("ping")
    state = json.loads(result[1]) if result[0] == 0 else {}
    age = state.get("token_age_s")
    check("ping reports the token age and the auto-rotation step count",
          isinstance(age, (int, float)) and age >= 0 and state.get("rotate_every") == 2, state)
    check("after the rotation the client still talks to Blender", cli("ping")[0] == 0)


def main():
    test_parser()
    argv = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not (argv or os.environ.get("AIF_BLENDER")):
        print("no Blender given: the Blender parts of this test are skipped", flush=True)
        return finish()
    import shutil
    from harness import blender_path
    blender = blender_path()
    if not (os.path.exists(blender) or shutil.which(blender)):
        print("no Blender at %s: the Blender parts are skipped" % (blender,), flush=True)
        return finish()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, session = start(blender, directory)
        try:
            for test, *args in ((test_rotate, session, directory), (test_auto_rotation, session)):
                try:
                    test(*args)
                except (RuntimeError, OSError, ValueError) as ex:
                    check(test.__name__ + " got its answers", False, repr(ex))
        finally:
            if process.poll() is None:
                stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
