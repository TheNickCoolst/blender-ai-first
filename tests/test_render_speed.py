"""Speed of the heavy paths, with the same result: frames of an animation and the quality gate
on a big scene.

    python3 tests/test_render_speed.py /path/to/blender       # or a Python with the bpy module

- render: Cycles keeps what stays the same from frame to frame (use_persistent_data) while it
  renders more than one frame, here and in a background job. The pixels are those of frames
  rendered one by one; the scene's own setting is put back. The times are printed.
- check: the z-fight test compares objects whose boxes overlap along two axes only, and the
  faces of a pair by sorted plane offsets, not each with each. A grid of 324 walls of 225 faces
  took minutes before; a z-fight there is still found.
- check of what moves: the BVH trees of what stands still near it are built once for all the
  frames looked at, not in each (a town with a crowd walking 1.36 -> 1.02 s); a tree of a mesh
  that moved or changed is built again.
- check under rain: with many instances (rain drops, particles) the rays down that find what an
  object stands on go through a BVH tree per mesh and boxes, not scene.ray_cast (which goes
  through every instance on every ray): the same findings, the time printed.
- walk_cycle (crowd, walk_to, idle, gesture): which way a bone swings is worked out from its
  matrix with one scene update, not nine (crowd() 0.75 -> 0.38 s); the same answer as turning
  the bone, also for posed, scaled, moved and constrained bones.
- check under rain: with many instances (rain drops, particles) the rays down that find what an
  object stands on go through a BVH tree per mesh and boxes, not scene.ray_cast (which goes
  through every instance on every ray): the same findings, the time printed.
- check of what moves: the BVH trees of what stands still near it are built once for all the
  frames looked at, not in each (a town with a crowd walking 1.36 -> 1.02 s); a tree of a mesh
  that moved or changed is built again.
- walk_cycle (crowd, walk_to, idle, gesture): which way a bone swings is worked out from its
  matrix with one scene update, not nine (crowd() 0.75 -> 0.38 s); the same answer as turning
  the bone, also for posed, scaled, moved and constrained bones.
- check of what moves: the BVH trees of what stands still near it are built once for all the
  frames looked at, not in each (a town with a crowd walking 1.36 -> 1.02 s); a tree of a mesh
  that moved or changed is built again.
- denoise: render_setup cleans the passes that guide the denoiser FAST (half the time of a
  frame, the same picture), a look BALANCED at half the samples; film(denoise="accurate") goes back.
- video: waits for the background renders into its folder.
- look: the same look of an unchanged frame, and critique after a look, render nothing.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

FRAMES = [1, 2, 3, 4, 5, 6]
NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"

# Moves and deforms from frame to frame: the box is keyed, a wave runs over the ground.
SCENE_ANIMATED = '''
clear(6)
render_setup(320, 180, samples=16, engine="CYCLES")
ground = add("grid", pbr("Ground", "#88aa66"), "Ground", x_subdivisions=30, y_subdivisions=30,
             size=6)
ground.modifiers.new("Wave", "WAVE")
box = add("cube", pbr("Box", "#cc4433"), "Box", loc=(-1, 0, 1))
key(box, 1, location=(-1, 0, 1))
key(box, 6, location=(1, 0, 1.5))
light("SUN", "Sun", 3, rot=(50, 0, 30))
camera((0, -8, 4), (0, 0, 0.5))
'''

SEEN = '''
_aif["speed_seen"] = []
def _speed_seen(scene, *args):
    _aif["speed_seen"].append(scene.render.use_persistent_data)
bpy.app.handlers.render_pre.append(_speed_seen)
'''

UNSEEN = '''
for handler in list(bpy.app.handlers.render_pre):
    if handler.__name__ == "_speed_seen":
        bpy.app.handlers.render_pre.remove(handler)
result = [_aif.pop("speed_seen"), bpy.context.scene.render.use_persistent_data]
'''

# A street of walls in rows, all facing the camera: every pair in a row shares a normal.
SCENE_WALLS = '''
clear(1)
wall = pbr("Wall", "#b0a090")
for i in range(18):
    for j in range(18):
        add("grid", wall, "W%02d-%02d" % (i, j), loc=(i * 4, j * 4, 1), rot=(90, 0, 0),
            x_subdivisions=16, y_subdivisions=16, size=2)
camera((34, -60, 30), (34, 34, 0), lens=30)
'''


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue() + err.getvalue()


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text.strip()


def timed(*argv):
    began = time.perf_counter()
    code, text = cli(*argv)
    return code, text, time.perf_counter() - began


def apart(first, second):
    """The largest difference of a pixel value between two pictures, as text."""
    return run("import numpy as np\nresult = float(np.abs(aif_pixels({!r}) - aif_pixels({!r}))"
               ".max())".format(os.path.abspath(first), os.path.abspath(second)))


def differ(first, second, frames):
    """The largest difference of a pixel value between the frames of two folders (of the work
    folder; full paths: a relative one was not found on the Windows runner)."""
    return float(run(
        "import numpy as np\nresult = max(float(np.abs(aif_pixels({!r} % f) - "
        "aif_pixels({!r} % f)).max()) for f in {!r})".format(
            os.path.join(os.getcwd(), first, "%04d.png"),
            os.path.join(os.getcwd(), second, "%04d.png"), frames)))


def test_render(work):
    run(NEW_FILE)
    run(SCENE_ANIMATED)
    run(SEEN)
    code, text, together = timed("render", "together")
    seen, after = json.loads(run(UNSEEN))
    check("6 frames in one render: Cycles keeps the scene's data from frame to frame",
          code == 0 and seen == [True] * len(FRAMES), "{} {}".format(seen, text.strip()))
    check("the scene's own setting is put back afterwards (frees that memory)",
          after is False, str(after))
    single = 0.0
    for frame in FRAMES:
        run(SEEN)
        code, text, seconds = timed("render", "single", "--start", str(frame), "--end",
                                    str(frame))
        single += seconds
        seen, _after = json.loads(run(UNSEEN))
        if code or seen != [False]:
            break
    check("a frame alone: nothing to keep", code == 0 and seen == [False],
          "{} {}".format(seen, text.strip()))
    largest = differ("together", "single", FRAMES)
    check("the same pixels as frames rendered one by one", largest <= 2 / 255,
          "largest difference {:.4f}".format(largest))
    print("render of 6 frames: {:.2f} s together, {:.2f} s one by one".format(together, single),
          flush=True)
    began = time.perf_counter()
    code, text = cli("render", "job", "--detach", "1")
    if code == 0:
        for _ in range(6):
            code, text = cli("wait", "--timeout", "100")
            if code or "running" not in text:
                break
    seconds = time.perf_counter() - began
    check("a background job renders them too", code == 0 and all(
        os.path.exists(os.path.join(work, "job", "%04d.png" % f)) for f in FRAMES),
        text.strip())
    if code == 0:
        largest = differ("together", "job", FRAMES)
        check("the job's frames are the same pixels", largest <= 2 / 255,
              "largest difference {:.4f}".format(largest))
    print("render --detach 1 and wait, 6 frames: {:.2f} s".format(seconds), flush=True)


def test_check():
    run(NEW_FILE)
    run(SCENE_WALLS)
    code, text, seconds = timed("check")
    check("check of 324 walls of 225 faces in rows: no z-fight, in under a minute",
          "z-fight" not in text and seconds < 60, "{:.1f} s: {}".format(seconds, text.strip()))
    print("check of 324 walls: {:.2f} s".format(seconds), flush=True)
    run('add("grid", bpy.data.materials["Wall"], "Patch", loc=(0.5, 0, 1), rot=(90, 0, 0), '
        'x_subdivisions=4, y_subdivisions=4, size=1)')
    code, text, seconds = timed("check")
    check("a patch in the plane of a wall: found, by both names",
          "W z-fight" in text and "Patch and W00-00" in text, text.strip())


SIGNS = '''
from mathutils import Vector
fig, arm = figure(name="Signs", loc=(1, 2, 0))
arm.rotation_euler = (0, 0, 1)
arm.scale = (1.3, 1.3, 1.3)
bones = arm.pose.bones
bones["upper_arm.L"].rotation_mode = "XYZ"
bones["upper_arm.L"].rotation_euler = (0.3, 0.5, 1.0)
bones["spine"].rotation_mode = "QUATERNION"
bones["spine"].rotation_quaternion = (0.9, 0.1, 0.2, 0.1)
bones["thigh.R"].scale = (1, 1.2, 1)
bones["shin.L"].location = (0, 0.05, 0)
arm.data.bones["forearm.R"].inherit_scale = "NONE"
arm.data.bones["shin.R"].use_inherit_rotation = False
bones["hand.L"].constraints.new("COPY_ROTATION").target = bpy.data.objects["Wall"]
differ, count = [], 0
for bone in bones:
    for want in (Vector((0, -1, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))):
        turned = [_aif["_walk_sign"](arm, bone.name, axis, want) for axis in (0, 1, 2)]
        worked = _aif["_walk_signs"](arm, bone.name, want)
        count += 1
        if max(abs(a - b) for a, b in zip(turned, worked)) > 1e-4:
            differ.append([bone.name, turned, worked])
result = [count, differ]
'''


def test_walk_signs():
    run(NEW_FILE)
    run('clear(1)\nadd("cube", None, "Wall")')
    count, differ = json.loads(run(SIGNS).splitlines()[-1])
    check("{:d} bones and ways: the swing worked out as turning the bone finds it".format(count),
          count > 30 and not differ, str(differ[:3]))


TREES = '''
cache = {}
depsgraph = bpy.context.evaluated_depsgraph_get()
tree = _aif["_qc21_tree"]
wall = bpy.data.objects["Wall"]
first = tree(wall.evaluated_get(depsgraph), True, cache)
again = tree(wall.evaluated_get(depsgraph), True, cache) is first
other = tree(wall.evaluated_get(depsgraph), False, cache) is not first
wall.location.x += 0.5
depsgraph = bpy.context.evaluated_depsgraph_get()
moved = tree(wall.evaluated_get(depsgraph), True, cache) is not first
wall.location.x -= 0.5
wall.data.vertices[0].co.z += 0.3
depsgraph = bpy.context.evaluated_depsgraph_get()
changed = tree(wall.evaluated_get(depsgraph), True, cache) is not first
result = [again, other, moved, changed, len(cache)]
'''


def test_check_trees():
    run(NEW_FILE)
    run('clear(1)\nadd("cube", None, "Wall", scale=(0.1, 2, 1))')
    again, other, moved, changed, count = json.loads(run(TREES).splitlines()[-1])
    check("check: the tree of a mesh that stands still is built once", again)
    check("... shrunk and not shrunk are two trees", other)
    check("... built again when it moved", moved)
    check("... and when its points changed", changed and count == 4, str(count))
# Things that stand, float and sink, under rain: 22 000 rain drops are instances.
SCENE_RAIN = '''
clear(24)
ground = add("plane", pbr("Ground", "#667755"), "Ground", scale=(20, 20, 1))
stone = pbr("Stone", "#888888")
for i in range(12):
    add("cube", stone, "Stand%d" % i, loc=(i * 1.5 - 9, 2, 0.5), scale=0.5)
add("cube", stone, "Floats", loc=(0, -3, 2.0), scale=0.5)
add("sphere", stone, "Sunk", loc=(4, -3, 0.0), scale=0.5)
table = furniture("table", loc=(-4, -3, 0))
prop("mug", on=table, loc=(-4, -3, 0))
weather("rain", area=30)
camera((0, -25, 8), (0, 0, 0.5))
'''

QC_BOTH = '''
import time
def _qc_with(n):
    _aif["_RAYS_INSTANCES"] = n
    began = time.perf_counter()
    found = _aif["qc_run"]()
    return found, time.perf_counter() - began
try:
    scene_rays, slow = _qc_with(10 ** 9)
    boxes, fast = _qc_with(1000)
finally:
    _aif["_RAYS_INSTANCES"] = 1000
instances = sum(i.is_instance for i in bpy.context.evaluated_depsgraph_get().object_instances)
result = [scene_rays, boxes, slow, fast, instances]
'''

# Rays over a grid and from the top of what floats and what is sunk: the same surface as
# scene.ray_cast. Not from objects standing on something: there two faces lie in one plane (the
# bottom of a cube, the ground) and scene.ray_cast meets either first, by chance.
RAYS_SAME = '''
import random
from mathutils import Vector
scene = bpy.context.scene
depsgraph = bpy.context.evaluated_depsgraph_get()
rays = _aif["_DownRays"](depsgraph)
under = _aif["_surface_under"]
spots = [("-", x * 1.7 - 17, y * 1.3 - 13, 9.0) for x in range(20) for y in range(20)]
for ob in (bpy.data.objects["Floats"], bpy.data.objects["Sunk"]):
    box = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    spots.append((ob.name, sum(v.x for v in box) / 8, sum(v.y for v in box) / 8,
                  max(v.z for v in box) + 1e-3))
differ = []
for lowest in (False, True):
    for name, x, y, z in spots:
        a = under(scene, depsgraph, name, x, y, z, lowest)
        b = rays.under(name, x, y, z, lowest)
        if (a is None) != (b is None) or a and (abs(a[0] - b[0]) > 1e-3 or a[2] != b[2]):
            differ.append([name, round(x, 2), round(y, 2), lowest, a, b])
result = [len(spots) * 2, differ]
'''


def test_check_rain():
    run(NEW_FILE)
    run(SCENE_RAIN)
    scene_rays, boxes, slow, fast, instances = json.loads(run(QC_BOTH))
    check("the rain is many instances", instances > 5000, str(instances))
    check("check under rain: the same findings with boxes and BVH trees as with scene.ray_cast",
          scene_rays == boxes, "{} | {}".format(scene_rays, boxes))
    codes = " ".join(code + " " + text for _level, code, text in boxes)
    check("check under rain still finds what floats and what is sunk",
          "Floats" in codes and "Sunk" in codes, codes)
    check("check under rain: faster than with scene.ray_cast", fast < slow,
          "{:.2f} s, before {:.2f} s".format(fast, slow))
    print("check under rain ({:d} instances): {:.2f} s, with scene.ray_cast {:.2f} s".format(
        instances, fast, slow), flush=True)
    text = run(RAYS_SAME)
    count, differ = json.loads(text.splitlines()[-1])
    check("{:d} rays down: the same surface as scene.ray_cast".format(count), not differ,
          str(differ[:4]))
SIGNS = '''
from mathutils import Vector
fig, arm = figure(name="Signs", loc=(1, 2, 0))
arm.rotation_euler = (0, 0, 1)
arm.scale = (1.3, 1.3, 1.3)
bones = arm.pose.bones
bones["upper_arm.L"].rotation_mode = "XYZ"
bones["upper_arm.L"].rotation_euler = (0.3, 0.5, 1.0)
bones["spine"].rotation_mode = "QUATERNION"
bones["spine"].rotation_quaternion = (0.9, 0.1, 0.2, 0.1)
bones["thigh.R"].scale = (1, 1.2, 1)
bones["shin.L"].location = (0, 0.05, 0)
arm.data.bones["forearm.R"].inherit_scale = "NONE"
arm.data.bones["shin.R"].use_inherit_rotation = False
bones["hand.L"].constraints.new("COPY_ROTATION").target = bpy.data.objects["Wall"]
differ, count = [], 0
for bone in bones:
    for want in (Vector((0, -1, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))):
        turned = [_aif["_walk_sign"](arm, bone.name, axis, want) for axis in (0, 1, 2)]
        worked = _aif["_walk_signs"](arm, bone.name, want)
        count += 1
        if max(abs(a - b) for a, b in zip(turned, worked)) > 1e-4:
            differ.append([bone.name, turned, worked])
result = [count, differ]


TREES = '''
cache = {}
depsgraph = bpy.context.evaluated_depsgraph_get()
tree = _aif["_qc21_tree"]
wall = bpy.data.objects["Wall"]
first = tree(wall.evaluated_get(depsgraph), True, cache)
again = tree(wall.evaluated_get(depsgraph), True, cache) is first
other = tree(wall.evaluated_get(depsgraph), False, cache) is not first
wall.location.x += 0.5
depsgraph = bpy.context.evaluated_depsgraph_get()
moved = tree(wall.evaluated_get(depsgraph), True, cache) is not first
wall.location.x -= 0.5
wall.data.vertices[0].co.z += 0.3
depsgraph = bpy.context.evaluated_depsgraph_get()
changed = tree(wall.evaluated_get(depsgraph), True, cache) is not first
result = [again, other, moved, changed, len(cache)]
'''


def test_walk_signs():
    run(NEW_FILE)
    run('clear(1)\nadd("cube", None, "Wall")')
    count, differ = json.loads(run(SIGNS).splitlines()[-1])
    check("{:d} bones and ways: the swing worked out as turning the bone finds it".format(count),
          count > 30 and not differ, str(differ[:3]))
    run('clear(1)\nadd("cube", None, "Wall", scale=(0.1, 2, 1))')
    again, other, moved, changed, count = json.loads(run(TREES).splitlines()[-1])
    check("check: the tree of a mesh that stands still is built once", again)
    check("... shrunk and not shrunk are two trees", other)
    check("... built again when it moved", moved)
    check("... and when its points changed", changed and count == 4, str(count))


def test_video_waits():
    """video right after a render that went to the background: it waits for those frames and
    cuts them all, no jobs or wait between."""
    run(NEW_FILE)
    run(SCENE_ANIMATED)
    code, text = cli("render", "vid", "--detach", "1")
    began = time.perf_counter()
    code2, text2 = cli("video", "vid", "vid.mp4")
    check("video right after render --detach: waits, then all frames",
          code == 0 and code2 == 0 and "{:d} frames".format(len(FRAMES)) in text2,
          text.strip() + " | " + text2.strip())
    print("video waited {:.2f} s for the background render".format(
        time.perf_counter() - began), flush=True)


def test_denoise():
    """render_setup cleans the passes that guide the denoiser the fast way; film() goes back;
    a look denoises BALANCED for a while and puts the scene's settings back."""
    run(NEW_FILE)
    run(SCENE_ANIMATED)
    prefilter = run("bpy.context.scene.cycles.denoising_prefilter")
    check("render_setup: the denoiser's guiding passes cleaned FAST", "FAST" in prefilter,
          prefilter)
    run('film(denoise="accurate")')
    back = run("bpy.context.scene.cycles.denoising_prefilter")
    check('film(denoise="accurate"): ACCURATE again', "ACCURATE" in back, back)
    code, text = cli("run", "-c", 'film(denoise="slow")')
    check("film(denoise=...) another word: an error that names the choices",
          code != 0 and "accurate" in text, text.strip()[-200:])
    run('_aif["speed_samples"] = []\n'
        'def _speed_samples(scene, *args):\n'
        '    _aif["speed_samples"].append(scene.cycles.samples)\n'
        'bpy.app.handlers.render_pre.append(_speed_samples)')
    code, text = cli("look", "denoise.jpg")
    after = run("c = bpy.context.scene.cycles\nresult = [c.denoising_prefilter, "
                "c.denoising_quality, c.samples]")
    seen = run('for h in list(bpy.app.handlers.render_pre):\n'
               '    if h.__name__ == "_speed_samples":\n'
               '        bpy.app.handlers.render_pre.remove(h)\n'
               'result = _aif.pop("speed_samples")')
    check("a look puts the denoiser's settings and the samples back", code == 0 and
          "ACCURATE" in after and "HIGH" in after and after.endswith("16]"), after)
    check("a look of a denoised scene renders half the samples (16 -> 8)", seen == "[8]", seen)


def test_look_cache():
    """The same look of an unchanged frame again, and critique after look: no new render, the
    same picture and the same lines. A change in the scene renders again."""
    run(NEW_FILE)
    run(SCENE_ANIMATED)
    code, _text, first = timed("look", "a.jpg")
    # Counted, not timed: where the render itself is fast (0.46 s on Windows), the rest of a
    # look is a good part of it, and no factor of the time tells a render from none.
    run('_aif["speed_renders"] = []\n'
        'def _speed_renders(scene, *args):\n'
        '    _aif["speed_renders"].append(scene.name)\n'
        'bpy.app.handlers.render_pre.append(_speed_renders)')
    code2, _text, again = timed("look", "b.jpg")
    renders = run('for h in list(bpy.app.handlers.render_pre):\n'
                  '    if h.__name__ == "_speed_renders":\n'
                  '        bpy.app.handlers.render_pre.remove(h)\n'
                  'result = len(_aif.pop("speed_renders"))')
    same = apart("a.jpg", "b.jpg")
    check("the same look twice: the same picture", code == 0 and code2 == 0 and
          float(same) == 0.0, same)
    check("the second look renders nothing", renders == "0",
          "{} renders; {:.2f} s then {:.2f} s".format(renders, first, again))
    code, cached, seconds = timed("critique")
    run('_aif["_LOOK_CACHE"].clear()')
    code2, fresh, rendered = timed("critique")
    check("critique after a look: the same lines as with a render of its own",
          code == 0 and code2 == 0 and cached == fresh, cached + "\n" + fresh)
    print("look {:.2f} s, again {:.2f} s; critique after look {:.2f} s, alone {:.2f} s".format(
        first, again, seconds, rendered), flush=True)
    run('bpy.data.objects["Ground"].scale.x = 0.5')
    cli("look", "c.jpg")
    moved = apart("a.jpg", "c.jpg")
    check("after a change look renders again", float(moved) > 0.1, moved)
    run('pbr("Box", "#3344cc")')
    cli("look", "d.jpg")
    color = apart("c.jpg", "d.jpg")
    check("after a material change too", float(color) > 0.1, color)
    run('over = pbr("Over", "#22cc33")\nfor layer in bpy.context.scene.view_layers:\n'
        '    layer.material_override = over')
    cli("look", "e.jpg")
    run('for layer in bpy.context.scene.view_layers:\n    layer.material_override = None')
    override = apart("d.jpg", "e.jpg")
    check("after a material override of the view layer too", float(override) > 0.1, override)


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
            test_render(work)
            test_check()
            test_check_trees()
            test_check_rain()
            test_walk_signs()
            test_check_rain()
            test_check_trees()
            test_walk_signs()
            test_check_trees()
            test_video_waits()
            test_denoise()
            test_look_cache()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
