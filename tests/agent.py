"""An agent as a separate process: every step is `python3 client.py ...` with its own session.

Not named test_*.py on purpose: test_static.py requires every test_*.py file to be listed in
run_all.py, and this module holds a helper only.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")


class Agent:
    """Runs client.py commands in a work folder with an environment of its own."""

    def __init__(self, work, env):
        self.work, self.env = work, env
        # What the watchdog said: the first command after it did something shows it.
        self.notes = []

    def __call__(self, *argv, timeout=300):
        done = subprocess.run([sys.executable, CLIENT, *argv], cwd=self.work, env=self.env,
                              capture_output=True, text=True, timeout=timeout)
        if done.stderr.startswith("the watchdog "):
            self.notes.append(done.stderr)
        return done.returncode, done.stdout, done.stderr

    def pid(self):
        code, out, _err = self("ping")
        return json.loads(out)["pid"] if code == 0 else 0

    def wait_new(self, old, seconds=90):
        """The process ID of the Blender that answers once it is not `old`, 0 if none came."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(0.5)
            code, out, _err = self("ping")
            if code == 0 and json.loads(out)["pid"] != old:
                return json.loads(out)["pid"]
        return 0
