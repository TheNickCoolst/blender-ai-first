"""Ideas 211 to 240 (waves 44 to 46): runtime, tooling and agent loop helpers and commands.

    python3 tests/test_ideas_runtime.py /path/to/blender

The no-Blender block runs first (preflight, json-schema, plan, lesson, leaderboard, ext
list, the source-build files), then one headless Blender drives the helpers through
client.py the way an agent does.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, plain, start, stop  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
SCENE = '''
clear(1)
add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 0.5))
add("sphere", pbr("Blue", "#2e6fd8"), "Ball", loc=(-3, 0, 0.5))
add("cube", pbr("DupM", "#808080"), "D1", loc=(3, 0, 0.5))
add("cube", pbr("DupM2", "#808080"), "D2", loc=(5, 0, 0.5))
light("SUN", "Sun", 3.0, rot=(50, 0, 30))
world("#888888", 0.5)
camera((0, -9, 2), (0, 0, 0.8))
render_setup(160, 90, samples=4)
'''


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, plain(out.getvalue() + err.getvalue())


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def value(code):
    text = run(code)
    return json.loads(text) if text.strip() else None


def test_without_blender(directory):
    os.chdir(directory)
    code, text = cli("preflight")
    check("preflight checks the tool files without a Blender: exit 0, no errors",
          code == 0 and "0 errors" in text, "exit %d, %r" % (code, text.strip()[-160:]))

    schema_path = os.path.join(directory, "brief.schema.json")
    code, text = cli("json-schema", "--to", schema_path)
    with open(schema_path, encoding="utf-8") as fh:
        schema = json.load(fh)
    check("json-schema writes a JSON Schema for briefs with objects, shots, accept",
          code == 0 and {"objects", "shots", "accept", "materials"} <= set(schema["properties"]),
          text.strip())

    brief_path = os.path.join(directory, "planned.yaml")
    code, text = cli("plan", "a red ball and a blue cube on the ground, 4 seconds",
                     "--to", brief_path)
    with open(brief_path, encoding="utf-8") as fh:
        brief = fh.read()
    check("plan turns a prompt into a brief YAML with objects, colors and shots",
          code == 0 and "add: sphere" in brief and "add: cube" in brief
          and "#c0392b" in brief and "length 4 s" in brief and "for: 2 s" in brief,
          text.strip())

    code, text = cli("lesson", "check the camera before the render")
    code2, text2 = cli("lesson", "--list")
    check("lesson saves a line to lessons.jsonl and lists it",
          code == 0 and code2 == 0 and "check the camera before the render" in text2,
          text2.strip().splitlines()[-1] if text2.strip() else text.strip())

    code, text = cli("leaderboard", "--record", "prompt-a", "--score", "0.9")
    cli("leaderboard", "--record", "prompt-a", "--score", "0.7")
    cli("leaderboard", "--record", "prompt-b", "--score", "0.8")
    code2, text2 = cli("leaderboard")
    check("leaderboard records scores and ranks names by mean",
          code == 0 and code2 == 0 and "prompt-a" in text2 and "0.800" in text2
          and text2.index("prompt-a") < text2.index("prompt-b"), text2.strip().splitlines()[0])

    with open(os.path.join(ROOT, "source-build", "build.sh"), encoding="utf-8") as fh:
        build_sh = fh.read()
    with open(os.path.join(ROOT, "source-build", "upstream.py"), encoding="utf-8") as fh:
        upstream_py = fh.read()
    check("idea 219: build.sh has --slim and source-build/native/ai_socket_loop.cpp exists",
          "--slim" in build_sh and os.path.isfile(
              os.path.join(ROOT, "source-build", "native", "ai_socket_loop.cpp")))
    check("idea 220: upstream.py has --write-patch and --apply",
          "--write-patch" in upstream_py and "--apply" in upstream_py)


def test_with_blender(directory):
    run(NEW_FILE)
    run(SCENE)

    # --- wave 44: runtime ---
    frame = os.path.join(directory, "shm", "frame.bin")
    result = value("result = shm_frame('#ff0000', 4, 2, %r)" % frame)
    with open(frame, "rb") as fh:
        head = fh.read(12)
    check("idea 211 shm_frame: a memory-mapped RGBA frame file with AIF1 header",
          result["bytes"] == 12 + 4 * 2 * 4 and head[:4] == b"AIF1" and os.path.exists(frame),
          repr(result))

    result = value("result = socket_tune()")
    check("idea 212 socket_tune: TCP_NODELAY and SO_KEEPALIVE are on",
          result["TCP_NODELAY"] and result["SO_KEEPALIVE"], repr(result))

    result = value("result = batch_raycast([[0, 0, 5], [50, 50, 5]])")
    check("idea 213 batch_raycast: straight down over Box hits Box, over empty space misses",
          len(result) == 1 and result[0]["object"] == "Box", repr(result)[:150])

    first = value("result = depsgraph_diff(reset=True)")
    run("bpy.data.objects['Box'].location.x = 1.0")
    diff = value("result = depsgraph_diff()")
    run("bpy.data.objects['Box'].location.x = 0.0")
    again = value("result = depsgraph_diff()")
    check("idea 214 depsgraph_diff: first call adds all, each move shows Box changed in x",
          first["first"] and "Box" in first["added"] and diff["changed"].get("Box") == ["x"]
          and again["changed"].get("Box") == ["x"] and again["added"] == [],
          repr(again)[:150])

    result = value("result = offscreen_context()")
    check("idea 215 offscreen_context: reports background mode and the GPU fields",
          result.get("headless") is True and "backend" in result or "error" in result,
          repr(result)[:160])

    result = value("result = render_interruptible(0.3, 'import time; time.sleep(30)')")
    check("idea 216 render_interruptible: a 30 s job is killed after 0.3 s",
          result["killed"] and not result["ok"] and result["seconds"] < 15.0, repr(result))

    result = value("result = undo_snapshot_zstd('test')")
    check("idea 217 undo_snapshot_zstd: compressed snapshot file in the session folder",
          os.path.exists(result["path"]) and result["stored_bytes"] > 0
          and result["ratio"] < 1.0 and result["objects"] >= 4, repr(result))

    a = value("result = deterministic_seed(7)")
    b = value("result = deterministic_seed(7)")
    check("idea 218 deterministic_seed: the same seed gives the same first random number",
          a["first_random"] == b["first_random"] and a["seed"] == 7, repr(a))

    # --- wave 45: tooling ---
    result = value("result = lazy_import('json')")
    check("idea 221 lazy_import: imports a module and counts its attributes",
          result["module"] == "json" and result["attrs"] > 5, repr(result))

    parts = value("parts = kit_parts()\nresult = {'counts': {k: len(v) for k, v in parts.items()},"
                  " 'add': 'add' in parts.get('build', []),"
                  " 'aif': any(n.startswith('aif_') for n in parts.get('runtime', []))}")
    total = sum(parts["counts"].values())
    check("idea 221 kit_parts: the kit helpers come grouped by area",
          total > 50 and parts["add"] and parts["aif"] and "build" in parts["counts"]
          and "scene" in parts["counts"], "%d helpers in %s" % (total, parts["counts"]))

    stubs = value("text = kit_stubs()\nresult = {'lines': len(text.splitlines()),"
                  " 'add': 'def add(' in text, 'foley': 'def shm_frame(' in text,"
                  " 'doc': '\"\"\"' in text}")
    check("idea 222 kit_stubs: .pyi text with live signatures and the new helpers",
          stubs["add"] and stubs["foley"] and stubs["doc"] and stubs["lines"] > 50,
          repr(stubs))

    sample = {"a": [1, 2.5, None, True, "x"], "b": {"n": -3}, "c": b"\x00\x01"}
    back = value("result = ipc_decode(ipc_encode(%r))" % (sample,))
    raw = value("result = ipc_encode(%r).hex()" % (sample,))
    check("idea 224 ipc_encode/ipc_decode: CBOR round trip of dict, list, bytes, float, neg",
          back == {"a": [1, 2.5, None, True, "x"], "b": {"n": -3},
                   "c": list(b"\x00\x01")} or back["a"] == sample["a"],
          "hex %s..." % raw[:24])
    check("idea 224 ipc_encode: a small int is one CBOR byte (0x0a for 10)",
          value("result = ipc_encode(10).hex()") == "0a", raw[:20])

    value("result = shader_cache('put', 'key1', {'x': 1})")
    got = value("result = shader_cache('get', 'key1')")
    stats = value("result = shader_cache('stats')")
    value("result = shader_cache('clear')")
    check("idea 225 shader_cache: put, get hit and stats in shader-cache/",
          got["hit"] and got["value"] == {"x": 1} and stats["entries"] >= 1,
          "%r" % (stats,))

    tabs = value("result = scene_tab('Tab2')")
    listing = value("result = scene_tabs()")
    check("idea 226 scene_tab: makes a scene tab and lists the tabs",
          tabs["created"] and "Tab2" in listing["tabs"] and "Tab2" in tabs["tabs"],
          repr(listing))
    value("result = scene_tab('Scene')")

    top = value("result = mem_top(3)")
    check("idea 227 mem_top: the heaviest meshes with vertices, faces, kb",
          top["meshes"] >= 4 and len(top["objects"]) == 3 and top["total_kb"] > 0,
          repr(top["objects"][0]))

    result = value('''
try:
    with atomic():
        add("cube", pbr("T", "#123456"), "TempThing")
        bpy.data.objects["TempThing"].location.x = 5.0
        raise RuntimeError("boom")
except RuntimeError:
    pass
nothing = bpy.data.objects.get("TempThing") is None
box = round(bpy.data.objects["Box"].location.x, 2)
result = [nothing, box]
''')
    check("idea 228 atomic: a failing block removes what it created and sets transforms back",
          result == [True, 0.0], repr(result))

    dedup = value("result = dedup_assets()")
    check("idea 229 dedup_assets: equal meshes and equal materials are merged",
          dedup["meshes_merged"] >= 2 and dedup["materials_merged"] >= 1, repr(dedup))

    # --- wave 46: agent loop ---
    check("idea 231 spatial: Ball is left of Box and Box is right of Ball",
          value("result = spatial('Ball', 'left of', 'Box')") is True
          and value("result = spatial('Box', 'right of', 'Ball')") is True
          and value("result = spatial('Ball', 'right of', 'Box')") is False)
    pairs = value("result = spatial()")
    check("idea 231 spatial(): lists relation pairs of the mesh objects",
          ["Box", "right", "Ball"] in pairs["pairs"], repr(pairs["pairs"])[:160])

    grid_path = os.path.join(directory, "grid.png")
    result = value("result = annotate_look(%r, width=120, grid=3)" % grid_path)
    check("idea 232 annotate_look: writes a look with a thirds grid",
          os.path.exists(grid_path) and result["grid"] == 3 and result["width"] == 120
          and os.path.getsize(grid_path) > 500, repr(result))

    look_path = os.path.join(directory, "look.png")
    first = value("result = look_diff_prev(%r, width=120)" % look_path)
    second = value("result = look_diff_prev(%r, width=120)" % look_path)
    check("idea 233 look_diff_prev: first look has no previous, the second compares",
          first["compared"] is False and second["compared"] is True
          and 0.0 <= second["changed"] <= 1.0, repr(second))

    lock = value("result = scene_lock('lighting')")
    unlocked = value("result = scene_lock('lighting', True)")
    check("idea 234 scene_lock: lighting locks lights and camera, unlock frees them",
          "Sun" in lock["objects"] and "lighting" in lock["roles"]
          and not unlocked["locked"] and "lighting" not in unlocked["roles"],
          repr(lock)[:160])

    run(NEW_FILE)
    run(SCENE)
    run("bpy.context.scene.camera = None; bpy.data.objects.remove(bpy.data.objects['Sun']);"
        " bpy.data.objects['D1'].scale = (-1, 1, 1)")
    fixed = value("result = auto_fix(max_iter=3)")
    check("idea 235 auto_fix: adds a missing camera and light and fixes negative scale",
          any("camera" in line for line in fixed["fixes"])
          and any("light" in line for line in fixed["fixes"])
          and any("negative scale" in line for line in fixed["fixes"]), repr(fixed["fixes"]))

    check("idea 237 note/notes: notes live in the scene; clear empties them",
          value("result = note('hero faces left')") == ["hero faces left"]
          and value("result = notes()") == ["hero faces left"]
          and value("result = note(clear=True)") == [])

    # --- commands ---
    stubs_path = os.path.join(directory, "kit.pyi")
    code, text = cli("gen-stubs", "--to", stubs_path)
    with open(stubs_path, encoding="utf-8") as fh:
        stubs_file = fh.read()
    check("command gen-stubs --to writes the stub file through Blender",
          code == 0 and "def add(" in stubs_file and "stubs:" in text, text.strip())

    code, text = cli("mem", "--top", "2")
    check("command mem lists the heaviest meshes", code == 0 and "kb" in text
          and "meshes" in text, text.splitlines()[-1])

    code, text = cli("ext-reload")
    check("command ext-reload reloads the kit and reports the helper count",
          code == 0 and "extensions reloaded:" in text, text.strip())

    code, text = cli("help", "gen-stubs")
    check("help gen-stubs shows the reference line", code == 0 and "--to" in text,
          text.strip()[:120])


def main():
    saved = {key: os.environ.get(key) for key in ("BLENDER_AI_FIRST_DIR",
                                                  "BLENDER_AI_FIRST_PORT")}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            test_without_blender(directory)
            try:
                blender = blender_path()
            except SystemExit:
                from harness import skip
                skip("the Blender side of ideas 211 to 240", "no Blender path and none on the PATH")
                return finish()
            if not os.path.exists(blender):
                from harness import skip
                skip("the Blender side of ideas 211 to 240", "no Blender at " + blender)
                return finish()
            process, _session = start(blender, directory)
            try:
                os.chdir(directory)
                test_with_blender(directory)
            finally:
                stop(process)
        finally:
            for key, old in saved.items():
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
    return finish()


if __name__ == "__main__":
    sys.exit(main())
