"""Tests for gui/live.py: the live 3D view of the scene, as the GUI in gui/ shows it.

    python3 tests/test_live.py /path/to/blender       # or a Python with the bpy module

An agent works as usual (`python3 client.py ...`, processes of their own); live.py runs beside
it and must see every change, send valid GLB, and leave the agent's scene, variables and undo
as they were.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish  # noqa: E402
from test_watch import Agent  # noqa: E402

LIVE = os.path.join(os.path.dirname(HERE), "gui", "live.py")
sys.path.insert(0, os.path.dirname(HERE))
import clientlib  # noqa: E402
# The smallest PNG: one pixel.
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def get(url, path, timeout=10):
    with urllib.request.urlopen(url + path, timeout=timeout) as response:
        return response.status, response.headers, response.read()


def state(url):
    return json.loads(get(url, "state")[2])


def wait_for(url, test, seconds=30):
    """The first state that passes `test`, else the last one."""
    end = time.monotonic() + seconds
    found = state(url)
    while not test(found) and time.monotonic() < end:
        time.sleep(0.2)
        found = state(url)
    return found


def glb_names(data):
    """The node names in the JSON chunk of a GLB, None when it is no GLB."""
    if data[:4] != b"glTF":
        return None
    length = int.from_bytes(data[12:16], "little")
    return sorted(node.get("name", "") for node in json.loads(data[20:20 + length])
                  .get("nodes", []))


def test_live(agent, url):
    status, _headers, page = get(url, "")
    check("the page: three.js from this folder, no network", status == 200 and
          b"./vendor/three-live.min.js" in page and b"cdn." not in page, page[:200])
    check("the page has the object list (Objects, key O)", b'id="outliner"' in page)
    status, headers, script = get(url, "vendor/three-live.min.js")
    check("three.js is served", status == 200 and script.startswith(b"/**") and
          "javascript" in headers["Content-Type"], str(headers))
    first = wait_for(url, lambda s: s["pid"] and s["rev"] >= 1)
    check("it finds the running Blender and sends its scene", first["pid"] and first["rev"] >= 1,
          str(first))

    agent("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    agent("run", "-c", "clear(1)")
    agent("run", "-c", "add('cube', '#c0392b', 'Box1')")
    found = wait_for(url, lambda s: s["steps"] and "Box1" in s["steps"][-1]["code"] and
                     s["objects"] == 1)
    names = glb_names(get(url, "scene.glb")[2])
    check("a step of the agent: a new GLB with its object, the step in the list", names ==
          ["Box1"] and found["steps"][-1]["changed"] and not found["error"],
          "{} {}".format(names, found))

    rev = found["rev"]
    agent("run", "-c", "bpy.data.objects['Box1'].location.x = 3")
    found = wait_for(url, lambda s: s["rev"] > rev)
    check("an object moved: sent again", found["rev"] > rev, str(found))
    # The viewer may see the move before the client wrote the step into the history: it names
    # that step once the history has it (LiveScene.late), a moment later.
    end = time.monotonic() + 10
    while True:
        made = json.loads(get(url, "objects")[2]).get("Box1", {})
        if (made.get("changed") or {}).get("code") or time.monotonic() > end:
            break
        time.sleep(0.2)
    check("/objects: the step that made Box1 and the one that moved it last",
          (made.get("made") or {}).get("code") == "add('cube', '#c0392b', 'Box1')" and
          (made.get("changed") or {}).get("code") == "bpy.data.objects['Box1'].location.x = 3",
          str(made))
    step = json.loads(get(url, "step?n={:d}".format(made["made"]["n"]))[2])
    check("/step?n=N: the whole code of step N", step.get("code") ==
          "add('cube', '#c0392b', 'Box1')", str(step))
    timeline = found["timeline"]
    check("the timeline keeps every scene sent, oldest first", len(timeline) >= 3 and
          [t[0] for t in timeline] == sorted(t[0] for t in timeline) and
          timeline[-1][0] == found["rev"], str(timeline))
    first = glb_names(get(url, "scene.glb?rev={:d}".format(timeline[0][0]))[2])
    check("an earlier scene of the timeline is still served, as it was then", first is not None
          and "Box1" not in first, str(first))

    rev = found["rev"]
    agent("run", "-c", "scene = bpy.context.scene\nscene.frame_start = 5\nscene.frame_end = 48"
          "\nscene.render.fps = 30")
    found = wait_for(url, lambda s: s["rev"] > rev and (s.get("frames") or {}).get("end") == 48)
    check("the frame range and rate changed: sent again, with them (the page counts in frames)",
          found.get("frames") == {"start": 5, "end": 48, "fps": 30.0}, str(found.get("frames")))

    rev = found["rev"]
    agent("run", "-c", "cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam'))\n"
          "scene.collection.objects.link(cam)\nscene.camera = cam\n"
          "scene.render.resolution_x, scene.render.resolution_y = 640, 480\n"
          "scene.render.resolution_percentage = 50")
    found = wait_for(url, lambda s: s["rev"] > rev and (s.get("camera") or {}).get("name"))
    check("the scene camera and the size of its pictures (the page frames the view like that)",
          found.get("camera") == {"name": "Cam", "width": 320, "height": 240,
                                  "aspect": 1.33333}, str(found.get("camera")))
    agent("run", "-c", "bpy.data.objects.remove(bpy.data.objects['Cam'])")

    worker = threading.Thread(target=agent, args=("run", "-c", "import time\ntime.sleep(3)"))
    worker.start()
    seen_busy = False
    with urllib.request.urlopen(url + "events", timeout=10) as response:
        end = time.monotonic() + 8
        while time.monotonic() < end and not seen_busy:
            line = response.readline()
            seen_busy = line.startswith(b"data: ") and json.loads(line[6:])["busy"]
    worker.join()
    check("a step that runs long: the page says the agent works", seen_busy)
    found = wait_for(url, lambda s: not s["busy"])
    check("and no more once it ended", not found["busy"], str(found))

    os.makedirs(os.path.join(agent.work, "out"), exist_ok=True)
    with open(os.path.join(agent.work, "out", "look.png"), "wb") as fh:
        fh.write(PNG)
    found = wait_for(url, lambda s: s["picture"] is not None, 15)
    status, headers, data = get(url, "picture")
    check("the newest picture in out/ of Blender's folder: named in the state, served",
          found["picture"] and found["picture"]["name"].replace("\\", "/") == "out/look.png" and
          data == PNG and headers["Content-Type"] == "image/png", str(found["picture"]))

    test_jobs_and_video(agent, url)

    rev = state(url)["rev"]
    agent("run", "-c", "out = 7\nh = 'mine'")
    found = wait_for(url, lambda s: s["rev"] > rev)
    code, out, err = agent("run", "-c", "result = [out, h, 'g' in dir()]")
    check("the agent's variables stay its own (live.py uses out, h, g in a namespace of its own)",
          code == 0 and out.strip() == '[7,"mine",false]', out + err)

    steps = len(clientlib_steps(agent))
    code, out, err = agent("run", "-c", "x = 1\nno_such_name + 1")
    found = wait_for(url, lambda s: s.get("failed"), 15)
    failed = (found.get("failed") or [{}])[-1]
    check("a step that failed: on the page, with its code, error and place", code != 0 and
          failed.get("code") == "x = 1\nno_such_name + 1" and "NameError" in failed.get(
              "error", "") and failed.get("after") == steps, str(failed) + err)
    code, out, err = agent("history")
    check("and not in the history", "no_such_name" not in out, out)

    agent("run", "-c", "add('cube', '#2980b9', 'Box2', loc=(0, 3, 0))")
    found = wait_for(url, lambda s: s["objects"] == 2)
    code, out, err = agent("undo")
    found = wait_for(url, lambda s: s["objects"] == 1)
    code, out, err = agent("run", "-c", "sorted(ob.name for ob in bpy.data.objects)")
    check("undo after live.py exported: takes back the agent's step, nothing of live.py",
          out.strip() == '["Box1"]' and found["objects"] == 1 and
          glb_names(get(url, "scene.glb")[2]) == ["Box1"], out + err + str(found))
    code, out, err = agent("history")
    check("the history has only the agent's steps", code == 0 and "export_scene" not in out and
          "blake2b" not in out, out + err)

    agent("run", "-c", "ob = bpy.data.objects['Box1']\nbpy.context.view_layer.objects.active = ob"
          "\nbpy.ops.object.mode_set(mode='EDIT')")
    rev = state(url)["rev"]
    agent("run", "-c", "bpy.ops.mesh.select_all(action='SELECT')")
    found = wait_for(url, lambda s: s["rev"] > rev or s["error"])
    code, out, err = agent("run", "-c", "bpy.context.object.mode")
    check("a mesh in edit mode: still exported, and the agent stays in edit mode",
          found["rev"] > rev and not found["error"] and out.strip() == '"EDIT"',
          str(found) + out + err)
    agent("run", "-c", "bpy.ops.object.mode_set(mode='OBJECT')")

    with urllib.request.urlopen(url + "events", timeout=10) as response:
        line = response.readline()
        event = json.loads(line[len(b"data: "):]) if line.startswith(b"data: ") else None
    check("/events: the state as a server-sent event", event is not None and
          event["rev"] >= 1 and "steps" in event, repr(line))


def clientlib_steps(agent):
    """The agent's history, as live.py reads it."""
    sys.path.insert(0, os.path.dirname(HERE))
    import clientlib
    os.environ["BLENDER_AI_FIRST_DIR"] = agent.env["BLENDER_AI_FIRST_DIR"]
    try:
        return clientlib.history_steps(clientlib.session_key(clientlib.sessions(named=False)[0]))
    finally:
        del os.environ["BLENDER_AI_FIRST_DIR"]


def test_jobs_and_video(agent, url):
    """A render in the background shows how far it is; the newest video is served, in ranges."""
    os.environ["BLENDER_AI_FIRST_DIR"] = agent.env["BLENDER_AI_FIRST_DIR"]
    try:
        key = clientlib.session_key(clientlib.sessions(named=False)[0])
    finally:
        del os.environ["BLENDER_AI_FIRST_DIR"]
    folder = os.path.join(agent.env["BLENDER_AI_FIRST_DIR"], "jobs-" + key)
    os.makedirs(folder, exist_ok=True)

    def job(**fields):
        job = dict(id="render-1", state="running", done=3, total=12, seconds=6.0,
                   directory="out/frames", pid=os.getpid())
        job.update(fields)
        with open(os.path.join(folder, "render-1.json"), "w", encoding="utf-8") as fh:
            json.dump(job, fh)

    job()
    found = wait_for(url, lambda s: s.get("jobs"), 15)
    jobs = found.get("jobs") or [{}]
    check("a render in the background: on the page with how far it is",
          jobs[0].get("state") == "running" and jobs[0].get("done") == 3 and
          jobs[0].get("total") == 12 and "3/12 frames" in jobs[0].get("line", ""), str(jobs))
    job(state="done", done=12)
    found = wait_for(url, lambda s: s.get("jobs") and s["jobs"][0]["state"] == "done", 15)
    jobs = found.get("jobs") or [{}]
    check("and when it is done: says so a while", jobs[0].get("state") == "done" and
          "done, 12 frames" in jobs[0].get("line", ""), str(jobs))

    data = bytes(range(256)) * 40
    with open(os.path.join(agent.work, "out", "film.mp4"), "wb") as fh:
        fh.write(data)
    found = wait_for(url, lambda s: s.get("video") is not None, 15)
    check("the newest video in out/: named in the state",
          (found.get("video") or {}).get("name", "").replace("\\", "/") == "out/film.mp4",
          str(found.get("video")))
    status, headers, whole = get(url, "video")
    check("/video: the whole file, says it takes ranges", status == 200 and whole == data and
          headers["Content-Type"] == "video/mp4" and headers["Accept-Ranges"] == "bytes",
          "{} {}".format(status, dict(headers)))
    request = urllib.request.Request(url + "video", headers={"Range": "bytes=100-199"})
    with urllib.request.urlopen(request, timeout=10) as response:
        part = (response.status, response.headers["Content-Range"], response.read())
    check("/video with a range: that part (the page seeks in it)", part == (
        206, "bytes 100-199/{:d}".format(len(data)), data[100:200]), str(part[:2]))
    request = urllib.request.Request(url + "video", headers={"Range": "bytes=-10"})
    with urllib.request.urlopen(request, timeout=10) as response:
        tail = response.read()
    check("/video with the last bytes asked for", tail == data[-10:])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as base:
        session = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(session, mode=0o700)
        os.makedirs(work)
        env = dict(os.environ, BLENDER_AI_FIRST_DIR=session, BLENDER_AI_FIRST_AUTOSAVE="0")
        env.pop("BLENDER_AI_FIRST_PORT", None)
        env.pop("BLENDER_AI_FIRST_NAME", None)
        if os.name == "nt":
            env["BLENDER_AI_FIRST_PORT"] = "0"
        agent = Agent(work, env)
        live = subprocess.Popen([sys.executable, LIVE, "--port", "0", "--every", "0.2"],
                                cwd=work, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        try:
            line = live.stdout.readline().strip()
            check("live.py says where its page is", line.startswith("live 3D view: http://"),
                  line + (live.stderr.read() if live.poll() is not None else ""))
            url = line.split(": ", 1)[1]
            found = state(url)
            check("without a Blender: it waits for one", found["pid"] is None and
                  found["state"].startswith("waiting"), str(found))
            code, out, err = agent("start", "--blender", blender)
            check("start", code == 0, out + err)
            pid = next((json.loads(line)["pid"] for line in out.splitlines()
                        if line.startswith("{")), 0)
            test_live(agent, url)
            began = time.monotonic()
            stopped = agent("stop")
            # Whether stop or live.py is at fault when it fails (red on macOS 4 times).
            stopped = "stop: exit {}, {:.1f} s, {!r}; Blender {} alive after stop {}".format(
                stopped[0], time.monotonic() - began, (stopped[1] + stopped[2]).strip()[:300],
                pid, clientlib.pid_alive(pid))
            found = wait_for(url, lambda s: s["pid"] is None)
            gone = found["pid"] is None
            if not gone:
                stopped += ", after the wait {}".format(clientlib.pid_alive(pid))
                try:
                    with open(os.path.join(session, "blender-{:d}.out".format(pid)),
                              encoding="utf-8", errors="replace") as fh:
                        stopped += "\nits output ends:\n" + fh.read()[-1500:]
                except OSError as ex:
                    stopped += "; no output file: {!s}".format(ex)
                # What live.py printed tells where it hangs (CI shows nothing else of it),
                # with the stack of each thread where the system has SIGUSR1.
                if hasattr(signal, "SIGUSR1"):
                    live.send_signal(signal.SIGUSR1)
                    time.sleep(1.0)
                live.kill()
                found = "{:s}\n{!s}\nlive.py stderr:\n{:s}".format(
                    stopped, {key: found.get(key) for key in ("state", "pid", "busy", "error")},
                    live.communicate(timeout=30)[1][-3000:])
            check("Blender gone: live.py waits for the next one", gone, str(found))
        finally:
            agent("stop")
            if live.poll() is None:
                live.kill()
                live.communicate(timeout=30)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
