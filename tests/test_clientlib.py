"""Tests for the extension loader of clientlib.py, without Blender: which folders and files it
takes, how it files a command, what a broken or a doubled extension does, and that it caches.

    python3 tests/test_clientlib.py

The loader keeps its state on the module (EXTENSIONS, _EXTENSIONS_LOADED): these are saved and
put back, so the rest of the run is not changed.
"""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402
import clientlib  # noqa: E402


class Loader:
    """The state of the loader, saved, changed to a temporary folder, and put back."""

    def __init__(self):
        self.saved_env = os.environ.get("BLENDER_AI_FIRST_EXTENSIONS")
        self.saved_ext = dict(clientlib.EXTENSIONS)
        self.saved_loaded = list(clientlib._EXTENSIONS_LOADED)
        self.directory = tempfile.mkdtemp()

    def __enter__(self):
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = self.directory
        self.reset()
        return self

    def reset(self):
        """As if nothing had been loaded: the next load_extensions() runs the files again."""
        clientlib.EXTENSIONS.clear()
        clientlib._EXTENSIONS_LOADED.clear()

    def write(self, name, text):
        path = os.path.join(self.directory, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def __exit__(self, *why):
        clientlib.EXTENSIONS.clear()
        clientlib.EXTENSIONS.update(self.saved_ext)
        clientlib._EXTENSIONS_LOADED[:] = self.saved_loaded
        if self.saved_env is None:
            os.environ.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
        else:
            os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = self.saved_env
        return False


GOOD = ("@command('greet', help='say hi', arguments=[('who', dict(nargs='?', default='you')), "
        "(('--loud',), dict(action='store_true'))], blender=False, reference='--loud: caps')\n"
        "def greet(args, blender, out):\n    out(args.who)\n    return 3\n")


def test_dirs_and_files(loader):
    # The folder of the tool comes first, then those of the environment variable, in order. An
    # empty one (spaces) is dropped; the others are taken as they are written.
    installed = os.path.join(clientlib.session_dir(), "extensions")
    os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = (
        "/tmp/aaa" + os.pathsep + "   " + os.pathsep + "/tmp/bbb")
    dirs = clientlib.extension_dirs()
    check("extension_dirs: this folder's extensions/ first, the installed ones, then the env "
          "var",
          dirs[0] == os.path.join(ROOT, "extensions") and dirs[1] == installed
          and dirs[2:] == ["/tmp/aaa", "/tmp/bbb"], dirs)
    os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = ""
    check("extension_dirs without the env var: this folder's and the installed ones",
          clientlib.extension_dirs() == [os.path.join(ROOT, "extensions"), installed],
          clientlib.extension_dirs())
    os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = loader.directory

    loader.write("hello.py", GOOD)
    loader.write("hello.blender.py", "def hello_text(who):\n    return who\n")
    loader.write("_shared.py", "x = 1\n")
    loader.write(".hidden.py", "x = 1\n")
    files = dict(clientlib.extension_files())
    check("extension_files: NAME.py only, not NAME.blender.py, not _shared or .hidden",
          "hello" in files and not ({"_shared", ".hidden", "hello.blender"} & set(files))
          and all(not name.endswith(".blender") for name in files), sorted(files))
    blender_files = dict(clientlib.extension_files(clientlib.EXTENSION_KIT))
    check("extension_files('.blender.py'): the Blender side of the same extension",
          "hello" in blender_files
          and blender_files["hello"] == os.path.join(loader.directory, "hello.blender.py"),
          sorted(blender_files))


def test_command_filed(loader):
    loader.write("greet.py", GOOD)
    extensions = clientlib.load_extensions()
    check("load_extensions files the command under its name, with its help and origin",
          set(extensions) >= {"greet"} and extensions["greet"].help == "say hi" and
          extensions["greet"].origin == "greet", list(extensions))
    check("the extension's `blender=False` is kept: it runs without one",
          extensions["greet"].blender is False, extensions["greet"].blender)
    check("synopsis: the name, the positionals and the flags, as the built-ins begin",
          extensions["greet"].synopsis() == "greet [WHO] [--loud]",
          extensions["greet"].synopsis())
    check("reference: the extra lines of `help NAME` are kept",
          extensions["greet"].reference == "--loud: caps", extensions["greet"].reference)


def test_call_codes(loader):
    loader.write("greet.py", GOOD)
    extensions = clientlib.load_extensions()
    printed = []
    code = extensions["greet"].call(types.SimpleNamespace(who="Nick"), None, printed.append)
    check("call: an int return is the exit code, the rest 0; the function prints through out",
          code == (3, 0) and printed == ["Nick"], (code, printed))
    loader.write("pair.py", "@command('pair', help='h', blender=False)\n"
                 "def pair(args, blender, out):\n    return (2, 17)\n")
    loader.write("nothing.py", "@command('nothing', help='h', blender=False)\n"
                 "def nothing(args, blender, out):\n    pass\n")
    loader.reset()
    extensions = clientlib.load_extensions()
    check("call: a (code, chars) return is passed on as it is",
          extensions["pair"].call(None, None, None) == (2, 17),
          extensions["pair"].call(None, None, None))
    check("call: None means exit 0", extensions["nothing"].call(None, None, None) == (0, 0),
          extensions["nothing"].call(None, None, None))


def test_name_and_duplicate(loader):
    bad = None
    try:
        clientlib.extension_command("Bad Name")
    except ValueError as ex:
        bad = str(ex)
    check("a command name with a space or a capital is refused with one line",
          bad is not None and "a-z 0-9 -" in bad, bad)

    clientlib._EXTENSION_LOADING.append("one")
    try:
        clientlib.extension_command("dup")(lambda args, blender, out: None)
        clash = None
        try:
            clientlib.extension_command("dup")(lambda args, blender, out: None)
        except ValueError as ex:
            clash = str(ex)
    finally:
        clientlib._EXTENSION_LOADING.pop()
        clientlib.EXTENSIONS.pop("dup", None)
    check("a name a command of another extension already has is refused, naming that one",
          clash is not None and "one" in clash, clash)


def test_broken_extension_left_out(loader):
    import contextlib
    import io
    loader.write("greet.py", GOOD)
    loader.write("bad.py", "raise RuntimeError('boom')\n")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        extensions = clientlib.load_extensions()
    text = err.getvalue()
    check("a broken extension is left out, the good one loads, one line says which failed",
          "greet" in extensions and "bad" not in extensions and "bad not loaded" in text
          and "boom" in text, (sorted(extensions), text))


def test_cached(loader):
    loader.write("greet.py", GOOD)
    first = clientlib.load_extensions()
    loader.write("late.py", "@command('late', help='h', blender=False)\n"
                 "def late(args, blender, out):\n    pass\n")
    second = clientlib.load_extensions()
    check("load_extensions runs the files once: a file added after it is not picked up",
          first is second and "late" not in second, sorted(second))


def main():
    check("clientlib is the module under test", hasattr(clientlib, "load_extensions"))
    for test in (test_dirs_and_files, test_command_filed, test_call_codes,
                 test_name_and_duplicate, test_broken_extension_left_out, test_cached):
        with Loader() as loader:
            test(loader)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
