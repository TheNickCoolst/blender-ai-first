"""Extensions: new commands and helpers without editing clientlib.py or kit.py.

    python3 tests/test_extensions.py /path/to/blender       # or a Python with the bpy module

The example of docs/extensions/ (the command hello, the helper hello_text) is loaded through
BLENDER_AI_FIRST_EXTENSIONS, with a broken extension and one that takes a built-in name next
to it: those two are left out with a line on stderr, the tool goes on. Without extensions
`help` is as before: they cost the agent nothing until there are some.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
EXAMPLE = os.path.join(ROOT, "docs", "extensions")

BROKEN = "raise RuntimeError('half written')\n"
TAKEN = '''
@command("look", help="not mine to take")
def look(args, blender, out):
    out("wrong look")


@command("second", help="a second command of one file", blender=False)
def second(args, blender, out):
    return 3
'''


def client(*argv, extensions=None, directory=None):
    """client.py as an agent runs it. Returns (exit code, stdout, stderr)."""
    env = dict(os.environ)
    env.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
    if extensions:
        env["BLENDER_AI_FIRST_EXTENSIONS"] = os.pathsep.join(extensions)
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_without_blender(more):
    code, plain, err = client("help")
    code_ext, extended, err_ext = client("help", extensions=[EXAMPLE])
    check("without extensions help is as before: no topic extensions",
          code == 0 and "extensions" not in plain.split("Topics:")[1], plain[-200:])
    check("with them: the commands in the line of commands, the topic extensions",
          code_ext == 0 and " hello hello-here" in " ".join(extended.split()) and
          extended.rstrip().endswith("extensions") and not err_ext, extended[-300:] + err_ext)
    code, out, err = client("help", "hello", "hello_text", extensions=[EXAMPLE])
    check("help NAME: an entry for the command, made from its arguments, and for the helper",
          code == 0 and out.split("\n")[:3] == [
              "hello [WHO] [--loud]   a greeting from Blender", "    --loud: in capitals",
              'hello_text(who="you")   a greeting with the version of this Blender'],
          out + err)
    code, out, err = client("hello-here", extensions=[EXAMPLE])
    check("a command with blender=False runs without a Blender",
          code == 0 and out.startswith("hello from ") and not err, out + err)
    code, out, err = client("help", extensions=[EXAMPLE, more])
    check("a broken extension and a built-in name: left out, a line each on stderr, the rest works",
          # Wherever the line of the commands wraps: a built-in command more moved it.
          code == 0 and " hello hello-here second" in " ".join(out.split()) and
          sorted(err.strip().split("\n")) == [
              "extension broken not loaded: RuntimeError: half written",
              "extension taken: look is a built-in command, left out"], err)
    code, out, err = client("second", extensions=[more])
    check("an extension's exit code is the command's", code == 3, "{} {}".format(code, err))
    code, out, err = client("hello", "--lowd", extensions=[EXAMPLE])
    check("its arguments are checked like those of any command: one line, exit 2",
          code == 2 and err.count("\n") == 1 and "--lowd" in err, err)


def test_with_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = EXAMPLE
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            code, out, err = client("hello", "Nick", "--loud", extensions=[EXAMPLE],
                                    directory=directory)
            check("the command runs its helper in Blender", code == 0 and
                  out.startswith("HELLO NICK, FROM BLENDER ") and not err, out + err)
            code, out, err = client("run", "-c", "hello_text('run')", extensions=[EXAMPLE],
                                    directory=directory)
            check("the helper is one of run's, like add()", code == 0 and
                  out.startswith('"hello run, from Blender '), out + err)
            code, out, err = client("run", "-c", "hello_text(' ')", extensions=[EXAMPLE],
                                    directory=directory)
            check("an error in it names the extension's file and line, as kit.py's",
                  code == 1 and "of extensions/hello.blender.py in hello_text" in err and
                  "ValueError: hello_text: whom to greet?" in err, err)
            code, out, err = client("run", "-c", "result = 'add' in dir()", directory=directory)
            check("without the extension the kit loads again, the helpers still there",
                  code == 0 and out.strip() == "true", out + err)
            code, out, err = client("do", "hello; hello-here", extensions=[EXAMPLE],
                                    directory=directory)
            check("do runs extension commands too", code == 0 and "hello you" in out and
                  "hello from " in out, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as more:
        with open(os.path.join(more, "broken.py"), "w", encoding="utf-8") as fh:
            fh.write(BROKEN)
        with open(os.path.join(more, "taken.py"), "w", encoding="utf-8") as fh:
            fh.write(TAKEN)
        # A file of the example under another name: the first folder wins a name.
        shutil.copy(os.path.join(EXAMPLE, "hello.py"), os.path.join(more, "_shared.py"))
        test_without_blender(more)
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
