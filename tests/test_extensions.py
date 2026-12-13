"""The extension contract: extensions/NAME.py adds commands, NAME.blender.py adds helpers.

    python3 tests/test_extensions.py /path/to/blender    # or a Python with the bpy module

Drives the working example in docs/extensions/ (hello.py, hello.blender.py) the way an agent
does, in this process: the first block needs no Blender and always runs, prints its ok/FAIL
lines, then the Blender is looked up with harness.blender_path(). That one sys.exits when no
path was given and none is on the PATH (BLENDER_AI_FIRST_EXTENSIONS=docs/extensions and
BLENDER_AI_FIRST_DIR point at the example and a temporary session, so the repo is not
polluted). Without a Blender the Blender block is a `skip  ` line and the file still ends with
finish(), so the checks that need none are proven on this machine.

Extensions load once per process (clientlib._EXTENSIONS_LOADED) and their commands land in the
module global clientlib.EXTENSIONS. A case that needs a fresh load resets both, the originals
are put back in a finally so this file leaks nothing into the other tests of run_all.py.
"""
import contextlib
import io
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, skip, start, stop  # noqa: E402
import client  # noqa: E402

EXTENSIONS_DIR = os.path.join(ROOT, "docs", "extensions")
HELLO = os.path.join(EXTENSIONS_DIR, "hello.py")


def cli(*argv):
    """Run a client.py command in this process. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue() + err.getvalue()


@contextlib.contextmanager
def fresh_extensions():
    """clientlib.EXTENSIONS and its loaded flag as they were, empty for the block, put back
    after: load_extensions() caches and would otherwise keep the hello commands for the whole
    process and hand them to the next test."""
    import clientlib
    loaded, extensions = clientlib._EXTENSIONS_LOADED, clientlib.EXTENSIONS
    clientlib._EXTENSIONS_LOADED = []
    clientlib.EXTENSIONS = {}
    try:
        yield clientlib
    finally:
        clientlib._EXTENSIONS_LOADED = loaded
        clientlib.EXTENSIONS = extensions


def test_without_blender():
    """Everything the example extension contract promises without a Blender running."""
    with fresh_extensions() as module:
        loaded = module.load_extensions()
        check("BLENDER_AI_FIRST_EXTENSIONS=docs/extensions loads the example: the commands "
              "hello and hello-here are there",
              isinstance(loaded, dict) and {"hello", "hello-here"} <= set(loaded),
              ", ".join(sorted(loaded)))

        hello = module.EXTENSIONS.get("hello")
        check("Extension.synopsis of hello renders the positional as [WHO] and the flag as "
              "[--loud]",
              hello is not None and hello.synopsis() == "hello [WHO] [--loud]",
              hello.synopsis() if hello else "no hello")

        here = module.EXTENSIONS.get("hello-here")
        check("hello-here needs no Blender (blender=False)",
              here is not None and here.blender is False,
              repr(here.blender) if here else "no hello-here")

        # extension_command refuses a name that is not a-z 0-9 - and takes one that is.
        try:
            module.extension_command("Bad_Name")(lambda *a: None)
            refused = None
        except ValueError as ex:
            refused = str(ex)
        check("extension_command refuses a name outside a-z 0-9 -",
              refused is not None, refused or "no ValueError")
        try:
            module.extension_command("a-b1")(lambda *a: None)
            accepted = True
        except ValueError:
            accepted = False
        check("extension_command accepts a-b1", accepted)

        # A second command of the same name is refused.
        try:
            module.extension_command("hello")(lambda *a: None)
            clash = None
        except ValueError as ex:
            clash = str(ex)
        check("a name already taken by another command is refused",
              clash is not None, clash or "no ValueError")

        reference = module.extension_reference()
        header = "## extensions: commands and helpers of extensions/ (docs/extensions.md)"
        check("extension_reference lists hello and carries the topic header",
              "hello" in reference and header in reference,
              reference.splitlines()[0] if reference else "empty")

        # The REFERENCE of hello.py must be in kit.py's format: two spaces, the name, three
        # spaces, the description. A helper line that reflows would silently drop out of help.
        with open(HELLO, encoding="utf-8") as fh:
            source = fh.read()
        line = next((text for text in source.splitlines()
                     if "hello_text(" in text and text.startswith("  ")), "")
        check("hello.py's REFERENCE line is two spaces, name, three spaces, description",
              re.match(r"^  \S+\(.*\)   \S", line) is not None, repr(line))

        # The command hello-here runs in this process, no Blender: exit 0, one greeting line.
        # Inside this block, so the commands it loads into EXTENSIONS go away with the block.
        code, text = cli("hello-here")
        check("client.main(['hello-here']) exits 0 with a greeting, no Blender needed",
              code == 0 and text.startswith("hello from "),
              "exit %d, %r" % (code, text.strip()))


def test_with_blender(directory, blender):
    """The Blender side of the example, in a headless Blender: hello runs hello_text in `run`."""
    process, session = start(blender, directory)
    try:
        # `hello` needs the Blender: main_command starts one only for a command that needs it,
        # so the running Blender of this test is the one it reaches through the session.
        code, text = cli("hello", "Nick")
        check("the hello command runs hello_text in Blender: exit 0, a greeting from Blender",
              code == 0 and text.startswith("hello ") and "from Blender" in text,
              "exit %d, %r" % (code, text.strip()))

        code, text = cli("hello", "")
        # The extension's ValueError comes back as a BlenderError, main_command turns it into
        # one line on stderr and exit 1 (clientlib.py, command_error).
        check("hello with a blank who surfaces the extension's ValueError: exit 1, its message",
              code == 1 and "whom to greet" in text and "extensions/" not in text,
              "exit %d, %r" % (code, text.strip()))

        code, text = cli("help", "hello")
        check("help hello mentions the --loud reference line of the extension",
              code == 0 and "--loud" in text, text.strip()[:200])
    finally:
        stop(process)


def main():
    # The no-Blender checks first, on docs/extensions, in this process. The env var must be set
    # before anything loads the example; a temporary session keeps the real one untouched.
    saved = os.environ.get("BLENDER_AI_FIRST_EXTENSIONS")
    os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = EXTENSIONS_DIR
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            test_without_blender()
            # Now the Blender: blender_path() sys.exits when none was given and none is on the
            # PATH. The no-Blender checks above are already printed by then.
            try:
                blender = blender_path()
            except SystemExit:
                skip("the Blender side of hello (hello_text in run), no Blender given",
                     "no Blender path and none on the PATH")
                return finish()
            if not os.path.exists(blender):
                skip("the Blender side of hello (hello_text in run)",
                     "no Blender at " + blender)
                return finish()
            test_with_blender(directory, blender)
        finally:
            if saved is None:
                os.environ.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
            else:
                os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = saved
    return finish()


if __name__ == "__main__":
    sys.exit(main())
