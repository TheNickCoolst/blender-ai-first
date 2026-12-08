"""Tests for gui/live.py: the live 3D view of the scene, as the GUI in gui/ shows it.

    python3 tests/test_live.py /path/to/blender       # or a Python with the bpy module

An agent works as usual (`python3 client.py ...`, processes of their own); live.py runs beside
it and must see every change, send valid GLB, and leave the agent's scene, variables and undo
as they were.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish  # noqa: E402
from test_watch import Agent  # noqa: E402

LIVE = os.path.join(os.path.dirname(HERE), "gui", "live.py")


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

    rev = found["rev"]
    agent("run", "-c", "out = 7\nh = 'mine'")
    found = wait_for(url, lambda s: s["rev"] > rev)
    code, out, err = agent("run", "-c", "result = [out, h, 'g' in dir()]")
    check("the agent's variables stay its own (live.py uses out, h, g in a namespace of its own)",
          code == 0 and out.strip() == '[7,"mine",false]', out + err)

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
            test_live(agent, url)
            agent("stop")
            found = wait_for(url, lambda s: s["pid"] is None)
            check("Blender gone: live.py waits for the next one", found["pid"] is None, str(found))
        finally:
            agent("stop")
            live.kill()
            live.communicate(timeout=30)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
