"""Tests for `diff-tokens`: two files as text, what differs, and what it costs the agent in
tokens (a token is a character here). No Blender: the two sides are read here.

    python3 tests/test_diff_tokens.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402
import client  # noqa: E402


def cli(*argv, stdin=None):
    """Run a client.py command like an agent. Returns (exit code, what it printed), stderr
    included: argparse's refusals end in SystemExit, any other exception is no exit code."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv), stdin=stdin)
        except SystemExit as ex:
            code = ex.code
        except Exception as ex:  # noqa: BLE001
            code = "raised " + repr(ex)
    return code, out.getvalue() + err.getvalue()


def write(directory, name, text):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def main():
    with tempfile.TemporaryDirectory() as folder:
        # The command writes nothing and reads files in the current folder, so run it there.
        was = os.getcwd()
        os.chdir(folder)
        try:
            a = write(folder, "a.txt", "one\ntwo\nthree\nfour\nfive\n")
            b = write(folder, "b.txt", "one\ntwo\nTHREE\nfour\nfive\nsix\n")

            code, text = cli("diff-tokens", a, b)
            check("two files that differ: exit 1, the header says -1 +2 lines and the tokens",
                  code == 1 and "b.txt" in text and "-1 +2 lines" in text and
                  "tokens" in text, repr(text[:200]))
            check("the diff is unified: the --- +++ header and the @@ range",
                  "--- " in text and "+++ " in text and "@@" in text, repr(text[:200]))
            check("the changed line shows as - and + with the new text",
                  "\n-three\n" in text and "\n+THREE\n" in text, repr(text))

            code, text = cli("diff-tokens", a, a)
            check("the same file: exit 0 and one line, no diff",
                  code == 0 and text.strip().endswith("the same") and "@@" not in text,
                  repr(text))

            code, text = cli("diff-tokens", a, b, "--json")
            numbers = json.loads(text)
            check("--json: one object with the counts, exit 1",
                  code == 1 and numbers["same"] is False and numbers["removed_lines"] == 1 and
                  numbers["added_lines"] == 2, text)
            check("the token counts are characters: -three (6) +THREE\\n +six\\n (6+4+... )",
                  numbers["removed_tokens"] == len("three\n") and
                  numbers["added_tokens"] == len("THREE\n") + len("six\n"),
                  str(numbers))
            code, text = cli("diff-tokens", a, a, "--json")
            check("--json on the same pair: same true, nothing added or removed, exit 0",
                  code == 0 and json.loads(text) == dict(
                      same=True, added_lines=0, removed_lines=0, added_tokens=0,
                      removed_tokens=0), text)

            code, text = cli("diff-tokens", a, "-", stdin=io.StringIO("one\ntwo\nthree\n"))
            check("- reads the second side from stdin: a line of three is gone, exit 1",
                  code == 1 and "four" in text and "five" in text, repr(text))

            code, text = cli("diff-tokens", "nope.txt", b)
            check("a file that is not there: one line, exit 2, no diff",
                  code == 2 and "nope.txt" in text and "@@" not in text, repr(text))

            code, text = cli("diff-tokens", a, b, "--context", "0")
            check("--context 0: only the changed line, no neighbour lines",
                  "\n one\n" not in text and "\n-one\n" not in text and "\n+THREE\n" in text,
                  repr(text))

            code, text = cli("diff-tokens", a, b, "--max-tokens", "10")
            check("--max-tokens 10: the output is a few lines and a note on what is left out",
                  code == 1 and "tokens left out" in text and
                  text.count("\n") <= 6, repr(text))

            # A file outside this folder is refused, as every command that reads one: the
            # agent's mistake costs one line, not a diff of something it cannot see.
            code, text = cli("diff-tokens", os.path.join("..", "a.txt"), b)
            check("a file outside the folder: one line, exit 2",
                  code == 2 and "outside this folder" in text, repr(text[:200]))
        finally:
            os.chdir(was)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
