"""Temporary: why detached render jobs die on Windows on ARM. Not part of the suite."""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402
from test_jobs import SCENE  # noqa: E402


def exit_code(pid):
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return "OpenProcess failed, error %d" % ctypes.get_last_error()
    code = wintypes.DWORD()
    ok = k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return "ok=%s code=%d (0x%08X)" % (ok, code.value, code.value)


def dump(directory):
    for path in sorted(glob.glob(os.path.join(directory, "**", "*"), recursive=True)):
        if path.endswith((".out", ".json", ".pid")) and os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            print("----- %s (%d bytes)\n%s" % (os.path.relpath(path, directory), len(text),
                                               text[-3000:]), flush=True)


def main():
    import clientlib
    blender = blender_path()
    bad = 0
    with tempfile.TemporaryDirectory() as directory:
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            new_scene(24)
            get(SCENE)
            for n in range(int(os.environ.get("ROUNDS", "20"))):
                code, text = cli("render", "out/d%d" % n, "--detach", "4", "--start", "1", "--end", "4")
                job = text.split(" ")[0].rstrip(":")
                print(n, text.strip(), flush=True)
                time.sleep(0.3)
                folder = glob.glob(os.path.join(directory, "jobs-*"))[0]
                with open(os.path.join(folder, job + ".pid")) as fh:
                    pid = int(fh.read())
                print("  pid", pid, "pid_alive", clientlib.pid_alive(pid), "exit", exit_code(pid),
                      flush=True)
                code, text = cli("wait", "--timeout", "60")
                files = os.listdir("out/d%d" % n) if os.path.isdir("out/d%d" % n) else []
                print("  wait:", text.strip(), files, "exit", exit_code(pid), flush=True)
                time.sleep(2)
                files = os.listdir("out/d%d" % n) if os.path.isdir("out/d%d" % n) else []
                print("  2 s later:", files, "pid_alive", clientlib.pid_alive(pid), "exit",
                      exit_code(pid), flush=True)
                if "failed" in text or len(files) < 4:
                    bad += 1
                    dump(directory)
                for path in glob.glob(os.path.join(folder, "blender-*.out")):
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        body = fh.read()
                    if "once more" in body:
                        print("RETRIED", path, body[:400], flush=True)
                    os.remove(path)
        finally:
            os.chdir(HERE)
            stop(process)
    print("BAD", bad, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
