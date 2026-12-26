"""Small helpers shared by tests that drive Blender through client.py, as an agent does.

Not named test_*.py on purpose: test_static.py requires every test_*.py file to be listed in
run_all.py, and these modules hold helpers only.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_qc import NEW_FILE, cli  # noqa: E402


def get(code):
    """The result of the code, or "ERROR: ..." with what went wrong."""
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        return "ERROR: " + text.strip().replace("\n", " | ")
    # A step slower than 30 s (a busy machine: test files side by side) gets "... still running
    # after 30 s" on stderr, which cli() adds to the answer: not part of the value.
    text = "\n".join(line for line in text.splitlines() if not line.startswith("... "))
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return "ERROR: not a value: " + text[:200]


def new_scene(frames=1):
    """A factory-startup scene with the frame range 1..frames."""
    get(NEW_FILE)
    return get("clear({:d})".format(frames))
