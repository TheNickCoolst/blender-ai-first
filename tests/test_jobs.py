"""Tests for renders in the background (wave 17): render --detach, jobs, wait, jobs --cancel.

    python3 tests/test_jobs.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. A second
Blender renders in the background; the first stays free meanwhile.
"""
import contextlib
import json
import os
import re
import signal
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, check_drawn, finish, start, stop  # noqa: E402
from test_qc import NEW_FILE, cli  # noqa: E402
import client  # noqa: E402


def get(code):
    """The result of the code, or "ERROR: ..." with what went wrong."""
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        return "ERROR: " + text.strip().replace("\n", " | ")
    text = "\n".join(line for line in text.splitlines() if not line.startswith("... "))
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return "ERROR: not a value: " + text[:200]


def new_scene(frames=1):
    get(NEW_FILE)
    return get("clear({:d})".format(frames))

SCENE = '''
add("plane", flat("Ground", "#808080"), "Ground", size=40)
ball = add("sphere", flat("Ball", "#3070d0"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-3, 0, 1))
key(ball, 24, location=(3, 0, 1))
camera((0, -12, 3), (0, 0, 1))
render_setup(64, 36, engine="WORKBENCH")
'''

# Share of blue and of red pixels of a frame file.
MEAN = '''
px = aif_pixels(os.path.abspath({!r}))[:, :, :3]
result = [round(float((px[:, :, 2] > px[:, :, 0] + 0.2).mean()), 3),
          round(float((px[:, :, 0] > px[:, :, 2] + 0.2).mean()), 3)]
'''


def test_detach():
    new_scene(24)
    get(SCENE)
    began = time.monotonic()
    code, text = cli("render", "out/bg", "--detach")
    took = time.monotonic() - began
    check("render --detach: back at once with the job's name and how many frames",
          code == 0 and text.strip() == "render-1: 24 frames to out/bg in the background; jobs, wait"
          and took < 5, "{} ({:.1f} s)".format(text.strip(), took))
    # Workbench shows the display color of a material.
    get('bpy.data.materials["Ball"].diffuse_color = (1, 0, 0, 1)')
    found = get('result = len(bpy.data.objects)')
    check("this Blender answers while the other renders", found == 4, str(found))
    code, text = cli("jobs")
    check("jobs: one line a job, how far it is",
          code == 0 and text.startswith("render-1: "), text.strip())
    code, text = cli("wait", "--timeout", "90")
    files = sorted(os.listdir("out/bg")) if os.path.isdir("out/bg") else []
    check("wait: until it is done, then how long it took",
          code == 0 and text.startswith("render-1: done, 24 frames in ") and len(files) == 24,
          "{}; {} files".format(text.strip(), len(files)))
    cli("render", "out/here", "--start", "24", "--end", "24")
    there = get(MEAN.format("out/bg/0024.png"))
    here = get(MEAN.format("out/here/0024.png"))
    # Workbench's display color; Cycles standing in (NO_GPU) shows the material's own.
    check_drawn("the frames are the scene as it was when detached: blue, not the red of later",
          isinstance(there, list) and there[0] > 0.01 and there[1] == 0 and
          isinstance(here, list) and here[1] > 0.01 and here[0] == 0,
          "background blue/red {}, now {}".format(there, here))
    code, text = cli("render", "out/rest", "--start", "1", "--end", "4", "--every", "2", "--detach")
    waited, said = cli("wait", "render-2", "--timeout", "60")
    # What render and wait said goes into the detail: a job that ended early says how.
    check("render --detach takes --start --end --every as render does",
          sorted(os.listdir("out/rest")) == ["0001.png", "0003.png"], repr("{} | {} | wait {}: {}"
          .format(os.listdir("out/rest"), text.strip(), waited, said.strip())))


def test_cancel():
    get('render_setup(640, 360, samples=64, engine="CYCLES")')
    code, text = cli("render", "out/long", "--detach")
    job = text.split(":")[0]
    time.sleep(3)
    code, text = cli("jobs", "--cancel", job)
    check("jobs --cancel ID: it stops, said in one line", code == 0 and
          text.startswith(job + ": cancelled at "), text.strip())
    code, text = cli("wait", job, "--timeout", "5")
    check("and it stays cancelled", text.startswith(job + ": cancelled"), text.strip())
    code, text = cli("wait", "render-99")
    check("wait for a job that is not there: one line", code == 1 and "No job render-99" in text,
          text.strip())


def test_cancel_all():
    jobs = [cli("render", "out/all{:d}".format(n), "--detach")[1].split(":")[0]
            for n in range(2)]
    time.sleep(2)
    began = time.monotonic()
    code, text = cli("jobs", "--cancel", "all")
    took = time.monotonic() - began
    lines = text.strip().splitlines()
    check("jobs --cancel all: every running job stops, one line each", code == 0 and
          sorted(line.split(":")[0] for line in lines) == sorted(jobs) and
          all(": cancelled at " in line for line in lines), text.strip())
    check("they stop together, not one after the other", took < 8, "{:.1f} s".format(took))
    code, text = cli("jobs", "--cancel", "all")
    check("again: no job runs", (code, text) == (0, "no job runs\n"), text.strip())


def test_timeout():
    code, text = cli("render", "out/slow", "--detach")
    job = text.split(":")[0]
    began = time.monotonic()
    code, text = cli("wait", job, "--timeout", "2")
    took = time.monotonic() - began
    check("wait --timeout 2: back after 2 s with how far it is, the job goes on",
          code == 0 and 1.5 < took < 6 and "/" in text and "frames" in text,
          "{} ({:.1f} s)".format(text.strip(), took))
    cli("jobs", "--cancel", job)


def job_pid(job, least_done=0, timeout=90):
    """The process of a running job once it has done that many frames, None if it never does."""
    import clientlib
    blender = clientlib.Blender()
    end = time.monotonic() + timeout
    try:
        while time.monotonic() < end:
            for state in clientlib.job_states(blender):
                if state["id"] == job and state["state"] == "running" and \
                        state.get("done", 0) >= least_done and state.get("pid"):
                    return state["pid"]
            time.sleep(0.2)
    finally:
        blender.close()
    return None


def crash(pid):
    """Kill a job's Blender as a crash would: no last state, no clean up."""
    import clientlib
    os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
    end = time.monotonic() + 20
    while clientlib.pid_alive(pid) and time.monotonic() < end:
        time.sleep(0.1)


def test_restart():
    """A job whose Blender crashed starts again by itself and renders only what is missing."""
    import clientlib
    get('render_setup(320, 180, samples=16, engine="CYCLES")')
    code, text = cli("render", "out/crash", "--start", "1", "--end", "6", "--detach")
    job = text.split(":")[0]
    pid = job_pid(job, least_done=2)
    first = os.path.getmtime("out/crash/0001.png") if pid else None
    if pid:
        crash(pid)
    code, text = cli("jobs")
    line = [line for line in text.splitlines() if line.startswith(job + ":")]
    check("a job whose Blender crashed: started again, jobs says so and why",
          pid and line and "started again after a crash" in line[0] and "failed" not in line[0],
          repr(text.strip()))
    code, text = cli("wait", job, "--timeout", "100")
    files = sorted(os.listdir("out/crash")) if os.path.isdir("out/crash") else []
    check("it finishes: every frame there, the done line names the restart",
          code == 0 and text.startswith(job + ": done") and "started again after a crash" in
          text and len(files) == 6, repr("{} | {}".format(text.strip(), files)))
    check("the frames from before the crash stay, not rendered twice", first is not None and
          os.path.getmtime("out/crash/0001.png") == first, str(first))
    # Again and again: after JOB_RESTARTS tries it stays failed.
    code, text = cli("render", "out/crash2", "--start", "1", "--end", "6", "--detach")
    job = text.split(":")[0]
    folder = clientlib.jobs_dir(clientlib.Blender())
    with open(os.path.join(folder, job + ".launch"), encoding="utf-8") as fh:
        how = json.load(fh)
    how["restarts"] = clientlib.JOB_RESTARTS
    with open(os.path.join(folder, job + ".launch"), "w", encoding="utf-8") as fh:
        json.dump(how, fh)
    pid = job_pid(job)
    if pid:
        crash(pid)
    code, text = cli("wait", job, "--timeout", "10")
    check("crashed as often as it may start again: failed, with why",
          code == 1 and text.startswith(job + ": failed at ") and "ended without finishing" in
          text, repr(text.strip()))


def test_budget():
    """A render that would take longer than the step should: the frames so far, the rest in
    the background (BLENDER_AI_FIRST_RENDER_BUDGET, 80 s; here 0.05 s)."""
    new_scene(12)
    get(SCENE + 'render_setup(64, 36, samples=4, engine="CYCLES")')
    os.environ["BLENDER_AI_FIRST_RENDER_BUDGET"] = "0.05"
    try:
        code, text = cli("render", "out/budget")
        match = re.match(r"(\d+) of 12 frames in out/budget, \S+ s a frame: all would take about "
                         r"\S+ s, the other (\d+) render in the background: (render-\d+): \2 "
                         r"frames to out/budget in the background; jobs, wait \(render --wait: "
                         r"all in the step\)\n$", text)
        here = len(os.listdir("out/budget"))
        check("render longer than it may take in a step: the first frames, the rest in the "
              "background, in one line", code == 0 and match and int(match.group(1)) == here and
              0 < here < 12, text)
        if match:
            cli("wait", match.group(3), "--timeout", "90")
        check("and then all 12 frames are there", len(os.listdir("out/budget")) == 12,
              str(sorted(os.listdir("out/budget"))))
        code, text = cli("render", "out/whole", "--wait")
        check("render --wait: all in the step, however long", code == 0 and
              text.startswith("12 frames in out/whole, ") and
              len(os.listdir("out/whole")) == 12, text)
    finally:
        os.environ["BLENDER_AI_FIRST_RENDER_BUDGET"] = "0"


def test_old_jobs(directory):
    """The job folders of Blenders that are gone go, once none of their jobs runs."""
    import subprocess
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    folders = {"jobs-0123456789ab": ended.pid, "jobs-ba9876543210": os.getpid()}
    for name, pid in folders.items():
        os.makedirs(os.path.join(directory, name))
        for entry, text in (("render-1.pid", str(pid)), ("render-1.blend", "x"),
                            ("render-1.json", "{}")):
            with open(os.path.join(directory, name, entry), "w") as fh:
                fh.write(text)
    live = [name for name in os.listdir(directory) if name.startswith("jobs-") and
            name not in folders]
    client.remove_old_jobs(directory)
    left = sorted(name for name in os.listdir(directory) if name.startswith("jobs-"))
    check("old job folders: gone when no job runs, kept while one does and for the Blender "
          "that runs", left == sorted(live + ["jobs-ba9876543210"]), str(left))
    import shutil
    shutil.rmtree(os.path.join(directory, "jobs-ba9876543210"))


def test_bpy_retry():
    """Windows on ARM, now and then: "DLL load failed while importing bpy", and a job ended at
    0 frames. The job runs once more in a process of its own; twice at most, other errors not."""
    import subprocess
    import clientlib
    work = tempfile.mkdtemp(dir=".")
    # A bpy that does not load in the first process, and loads in the next.
    with open(os.path.join(work, "bpy.py"), "w", encoding="utf-8") as fh:
        fh.write("import os\n"
                 "if int(os.environ.get('AIF_JOB_TRIES', '0')) < int(os.environ['FAILS']):\n"
                 "    raise ImportError(os.environ['WHY'])\n")
    script = os.path.join(work, "job.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(clientlib.JOB_IMPORT + "print('ran, pid', os.getpid(), 'tries', "
                 "os.environ.get('AIF_JOB_TRIES', '0'))\n")

    def run(fails, why="DLL load failed while importing bpy: The specified module could not "
                      "be found."):
        environ = dict(os.environ, PYTHONPATH=work, FAILS=str(fails), WHY=why)
        environ.pop("AIF_JOB_TRIES", None)
        done = subprocess.run([sys.executable, script], capture_output=True, text=True,
                              env=environ, timeout=60)
        return done.returncode, done.stdout + done.stderr

    code, text = run(1)
    check("bpy did not load: once more, says so, and the job runs", code == 0 and
          text.startswith("bpy did not load, once more: DLL load failed") and
          "tries 1" in text, text)
    code, text = run(3)
    check("three times not: the job ends with the error", code != 0 and
          text.count("once more") == 2 and "ImportError: DLL load failed" in text, text)
    code, text = run(1, why="No module named 'bpy'")
    check("another ImportError: no second try", code != 0 and "once more" not in text, text)


def test_last_state():
    """A job that wrote "done" between a read of its state and its end is done, not failed
    (Windows CI: simulate --apply found "the render process ended without finishing")."""
    import json
    import clientlib
    blender = clientlib.Blender()
    folder = clientlib.jobs_dir(blender)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "render-90.json")
    base = dict(id="render-90", kind="render", total=24, pid=2 ** 22 + 7, started=0)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(dict(base, state="running", done=1), fh)
    alive = clientlib.pid_alive

    def ended(pid):
        # The job writes its last state, then ends: after the client read the one before.
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(dict(base, state="done", done=24), fh)
        return False
    clientlib.pid_alive = ended
    try:
        found = [s for s in clientlib.job_states(blender) if s["id"] == "render-90"]
    finally:
        clientlib.pid_alive = alive
    check("a job that ended right after its last state: done, not failed",
          [s["state"] for s in found] == ["done"], repr(found))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(dict(base, state="running", done=1), fh)
    found = [s for s in clientlib.job_states(blender) if s["id"] == "render-90"]
    check("one that ended without a last state: failed, says so", [
        (s["state"], s.get("error")) for s in found] == [
        ("failed", "the render process ended without finishing")], repr(found))
    output = os.path.join(folder, "blender-{:d}.out".format(base["pid"]))
    with open(output, "w", encoding="utf-8") as fh:
        fh.write('Read blend\nAIF-JOB {"state": "running"}\nSegmentation fault (core dumped)\n\n')
    found = [s for s in clientlib.job_states(blender) if s["id"] == "render-90"]
    check("with the last line Blender printed: why it ended", [s.get("error") for s in found] ==
          ["the render process ended without finishing: Segmentation fault (core dumped)"],
          repr(found))
    os.remove(output)
    os.remove(path)
    blender.close()


PROBE = """
import os, sys
if os.name == "nt":
    import ctypes
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    value = kernel.GetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()))
else:
    value = os.getpriority(os.PRIO_PROCESS, 0)
with open(sys.argv[1] + ".tmp", "w") as fh:
    fh.write(str(value))
os.replace(sys.argv[1] + ".tmp", sys.argv[1])
"""


def priority_of(low, environ=None):
    """The priority a process started by launch() sees: its nice (POSIX) or priority class."""
    import clientlib
    path = os.path.join(os.getcwd(), "priority-{:d}.txt".format(int(low)))
    with contextlib.suppress(OSError):
        os.remove(path)
    process, _output = clientlib.launch([sys.executable, "-c", PROBE, path], os.getcwd(),
                                        environ, low=low)
    process.wait(timeout=60)
    with open(path, encoding="utf-8") as fh:
        return int(fh.read())


def test_priority():
    """Background jobs run below the agent's Blender: look beside a render stays quick."""
    import clientlib
    # Windows: BELOW_NORMAL_PRIORITY_CLASS, or the class of this process when it is as low
    # already (IDLE, BELOW_NORMAL: on CI the tests may run so); nice elsewhere.
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        normal = kernel.GetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()))
        low = normal if normal in (0x40, 0x4000) else 0x4000
    else:
        normal = os.getpriority(os.PRIO_PROCESS, 0)
        low = min(normal + clientlib.JOB_NICE, 19)
    check("launch(low=True): the process runs at a lower priority", priority_of(True) == low,
          "{:d}, wanted {:d}".format(priority_of(True), low))
    check("launch(): the same priority as this one", priority_of(False) == normal,
          str(priority_of(False)))
    check("background jobs ask for the low priority, BLENDER_AI_FIRST_JOB_PRIORITY=normal not",
          clientlib.job_priority() == dict(low=True), str(clientlib.job_priority()))
    os.environ["BLENDER_AI_FIRST_JOB_PRIORITY"] = "normal"
    try:
        check("BLENDER_AI_FIRST_JOB_PRIORITY=normal: the same priority",
              clientlib.job_priority() == {}, str(clientlib.job_priority()))
    finally:
        del os.environ["BLENDER_AI_FIRST_JOB_PRIORITY"]
    if sys.platform.startswith("linux") and os.path.exists("/proc/self/autogroup"):
        # The CPU is shared between autogroups first: the job's group has to be lower too.
        path = os.path.join(os.getcwd(), "autogroup.txt")
        process, _output = clientlib.launch(
            [sys.executable, "-c", "import sys; open(sys.argv[1], 'w').write("
             "open('/proc/self/autogroup').read())", path], os.getcwd(), low=True)
        process.wait(timeout=60)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        check("Linux: the job's autogroup is lower as well", text.strip().endswith(
            "nice {:d}".format(clientlib.JOB_NICE)), text.strip())


def test_help():
    code, text = cli("help", "render")
    check("help render: --detach, jobs, wait",
          code == 0 and "--detach" in text and "\n  jobs [--cancel ID]" in text and
          "\n  wait [ID]" in text, text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            for test in (test_detach, test_cancel, test_cancel_all, test_timeout, test_restart,
                         test_budget, test_bpy_retry,
                         test_last_state, test_priority, test_help):
                test()
            test_old_jobs(directory)
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
