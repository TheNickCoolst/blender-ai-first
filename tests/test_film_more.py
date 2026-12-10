"""Tests for what the film of five scenes found and its first round of fixes left open: a
crowd that walks stays in its area, camera() says when the shots of the scene leave it out of
every picture, a road does not lie in one plane with the ground, a figure that walks keeps
its shins round, check finds the subject a standing camera lost, an animal sits and lies,
and render --estimate is near the time a frame takes.

    python3 tests/test_film_more.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: places of figures over a minute, heights of hips and heads, seconds.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_arrange import failed  # noqa: E402
from test_film import codes  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402

# How far out of the area (12 x 5 m about (3, 2)) the walkers get, how far from where they
# stood, and how many turned round, over the frames of the scene.
WALKERS = '''scene = bpy.context.scene
start = [r.matrix_world.translation.copy() for r in rigs]
out, far = -9.0, 0.0
for frame in range(scene.frame_start, scene.frame_end + 1, 9):
    scene.frame_set(frame)
    for rig, first in zip(rigs, start):
        p = rig.matrix_world.translation
        out = max(out, abs(p.x - 3) - 6, abs(p.y - 2) - 2.5)
        far = max(far, (p - first).length)
turned = sum(1 for rig in rigs if any(
    c.data_path == "rotation_euler" for c in _aif["_fcurves"](rig)))
result = [round(out, 3), round(far, 2), turned]
'''


def test_crowd_stays():
    new_scene(1440)
    found = get('rigs = crowd(6, area=(12, 5), at=(3, 2, 0), motion="walk", seed=4, '
                'name="W")\n' + WALKERS)
    # A minute at 1.3 m/s is 78 m: straight ahead they were far out of 12 x 5 m, through the
    # houses beside the pavement and out of the picture.
    check("crowd(motion=\"walk\") for a minute: nobody leaves the area",
          isinstance(found, list) and found[0] <= 0.01, str(found))
    check("they walk (metres from where they stood) and turn round at its border",
          isinstance(found, list) and found[1] > 2.0 and found[2] == 6, str(found))
    new_scene(48)
    found = get('rigs = crowd(4, area=(30, 30), at=(3, 2, 0), motion="walk", seed=1, '
                'name="W")\nscene = bpy.context.scene\nscene.frame_set(1)\n'
                'a = [r.matrix_world.translation.copy() for r in rigs]\nscene.frame_set(48)\n'
                'result = [round((r.matrix_world.translation - p).length, 2) '
                'for r, p in zip(rigs, a)]')
    check("two seconds in a wide area: each walks on, about 1.3 m a second",
          isinstance(found, list) and all(1.5 < d < 4.5 for d in found), str(found))
    found = get('rigs = crowd(2, area=(1.2, 1.2), motion="walk", spacing=0.5, name="W")\n'
                'result = len(rigs)')
    check("an area with no room for a step: they stand, no error", found == 2, str(found))


def test_camera_of_no_picture():
    new_scene(48)
    get('add("cube", "#c0392b", "Box")')
    code, text = cli("run", "-c", 'shot("One", 1, 24, subject="Box")\n'
                     'shot("Two", 25, 48, subject="Box", side="left")')
    check("shot() after shot(): no word about cameras", code == 0 and "no picture" not in text,
          text)
    code, text = cli("run", "-c", 'camera((5, -5, 3), (0, 0, 0))')
    check("camera() in a scene of shots: it is in no picture, said with the shots and cut()",
          code == 0 and "Camera is in no picture" in text and "Shot One" in text and
          "cut(frame, cam)" in text, text)
    new_scene()
    code, text = cli("run", "-c", 'add("cube", "#c0392b", "Box")\ncamera((5, -5, 3), (0, 0, 0))')
    check("camera() in a scene without cuts: nothing said", code == 0 and
          "no picture" not in text, text)


def test_road_over_ground():
    new_scene()
    found = get('add("plane", "#6d8a3a", "Ground", size=80)\n'
                'r = road([(-30, 0, 0), (30, 0, 0)], sidewalk=0)\n'
                'camera((0, -14, 6), (0, 0, 0))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n'
                'result = round(max(v.co.z for v in r.data.vertices), 3)')
    check("road(): its top 3 cm over its points", found == 0.03, str(found))
    code, text = cli("check")
    check("a road on a ground at the height of its points: no W z-fight",
          "z-fight" not in codes(text), text.strip().replace("\n", " | ")[:300])


def test_figure_keeps_volume():
    new_scene(96)
    found = get('add("plane", "#6d8a3a", "Ground", size=40)\n'
                'mesh, arm = figure("Ada")\n'
                'walk_to(arm, [(0, -6)])\n'
                'camera((7, -3, 2), (0, -3, 1))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n'
                'result = [m.use_deform_preserve_volume for m in mesh.modifiers '
                'if m.type == "ARMATURE"]')
    check("figure(): its armature keeps the volume of the skin", found == [True], str(found))
    code, text = cli("check")
    check("a figure() that walks: no W volume-loss", "volume-loss" not in codes(text),
          text.strip().replace("\n", " | ")[:300])


def test_subject_lost():
    new_scene(240)
    get('add("plane", "#6d8a3a", "Ground", size=120)\n'
        'dog = animal("dog", name="Rex")\n'
        'gait(dog, distance=40, frames=(1, 240))\n'
        'light("SUN", "Sun", 3, rot=(50, 0, 30))\n'
        'shot_list([{"name": "Stands", "for": 120, "subject": "Rex", "framing": "full", '
        '"from": "left", "move": "static"}, {"name": "Follows", "for": 120, "subject": "Rex", '
        '"framing": "full", "from": "left", "move": "follow"}])')
    code, text = cli("check")
    line = next((row for row in text.splitlines() if "subject-lost" in row), "")
    check("a dog walks out of a shot whose camera stands: W subject-lost names dog and shot",
          "Rex in Shot Stands at" in line and "follow" in line and "chase()" in line,
          text.strip().replace("\n", " | ")[:400])
    check("the shot whose camera turns with it is not named", "Shot Follows" not in line, line)
    # A dog that only walks in at the start is no loss: out at one of five frames.
    get('shot("Stands", 1, 120, subject="Rex", framing=0.05, side="left")')
    code, text = cli("check")
    check("framed wide enough for its way: no W subject-lost",
          "subject-lost" not in codes(text), text.strip().replace("\n", " | ")[:300])


# [z of the hip, of the shoulders, of the head's end, of the fore feet, lowest and highest
# point of the skin] of the animal as it is posed at the frame, all over its height.
POSED = '''def posed(arm, frame):
    scene = bpy.context.scene
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    rig = arm.evaluated_get(depsgraph)
    at = lambda name, end: (rig.matrix_world @ getattr(rig.pose.bones[name], end)).z
    body = next(c for c in arm.children if c.type == 'MESH').evaluated_get(depsgraph)
    mesh = body.to_mesh()
    zs = [(body.matrix_world @ v.co).z for v in mesh.vertices]
    body.to_mesh_clear()
    high = ANIMALS[arm["aif_animal"]][2]
    return [round(v / high, 3) for v in (at("spine", "head"), at("front_thigh.L", "head"),
                                         at("head", "tail"), at("front_shin.L", "tail"),
                                         min(zs), max(zs))]
'''


def test_posture():
    new_scene(96)
    found = get(POSED + 'dog = animal("dog", name="Rex")\n'
                'stands = posed(dog, 1)\n'
                'reached = posture(dog, "sit", frame=10, frames=12)\n'
                'result = [reached, stands, posed(dog, 10), posed(dog, 16), posed(dog, 22), '
                'posed(dog, 60)]')
    ok = isinstance(found, list) and len(found) == 6
    reached, stands, before, between, sits, later = found if ok else [None] * 6
    check("posture(dog, \"sit\", frame=10, frames=12): reached at 22, said", reached == 22,
          str(found)[:300])
    check("at frame 10 it still stands", ok and before == stands, "{} {}".format(before, stands))
    check("it sits: the hip under half its height, the shoulders well over the hip, the "
          "head over both", ok and sits[0] < 0.5 * stands[0] and sits[1] > sits[0] + 0.2 and
          sits[2] > sits[1], "{} standing {}".format(sits, stands))
    check("its fore feet on the ground, no part of it in the ground",
          ok and abs(sits[3]) < 0.08 and sits[4] > -0.06, str(sits))
    check("half way down between, and it stays so after", ok and
          sits[0] < between[0] < stands[0] and later == sits, "{} {}".format(between, later))
    found = get('reached = posture(dog, "stand", frame=60, frames=12)\n'
                'up = posed(dog, 72)\n'
                'posture(dog, "lie", frame=72, frames=12)\n'
                'result = [reached, up, posed(dog, 84)]')
    ok = isinstance(found, list) and len(found) == 3
    check("posture \"stand\": up again as it stood", ok and found[0] == 72 and found[1] == stands,
          str(found)[:300])
    lies = found[2] if ok else [0] * 6
    check("it lies: its back under two thirds of its height, the hip and the shoulders low, "
          "no part of it in the ground", ok and lies[5] < 0.67 * stands[5] and
          lies[0] < 0.5 * stands[0] and lies[1] < 0.5 * stands[1] and lies[4] > -0.06,
          "{} standing {}".format(lies, stands))
    passed, text = failed('gait(dog, distance=2, frames=(84, 96))', "sits or lies at frame 84")
    check("gait() of one that lies: an error that names posture(ob, \"stand\")",
          passed and 'posture(ob, "stand", frame)' in text, text)
    found = get('posture(dog, "stand", frame=84, frames=6)\n'
                'gait(dog, distance=1, frames=(90, 96))\nresult = posed(dog, 90)[0]')
    check("after posture \"stand\" it walks", found == stands[0], str(found))
    new_scene()
    found = get(POSED + 'out = {}\n'
                'for i, kind in enumerate(("cat", "horse", "cow", "sheep", "pig")):\n'
                '    a = animal(kind, loc=(4 * i, 0, 0))\n'
                '    up = posed(a, 1)\n'
                '    posture(a, "sit", frame=1, frames=0)\n'
                '    sits = posed(a, 1)\n'
                '    posture(a, "lie", frame=1, frames=0)\n'
                '    out[kind] = [up[0], sits[0], sits[1], posed(a, 1)[5], up[5]]\n'
                'result = out')
    check("cat horse cow sheep pig sit (hip down, shoulders over it) and lie (back down)",
          isinstance(found, dict) and len(found) == 5 and all(
              sit < 0.75 * up and high > sit and back < 0.85 * top
              for up, sit, high, back, top in found.values()), str(found))
    for kind in ("fish", "bird"):
        passed, text = failed('posture(animal("{:s}"), "sit")'.format(kind),
                              "neither sits nor lies")
        check("a {:s}: one line, who does".format(kind), passed and "dog cat" in text, text)
    passed, text = failed('posture(animal("dog"), "jump")', "kind is one of sit lie stand")
    check("a posture there is none of: the three there are", passed, text)


def test_estimate_near():
    new_scene(4)
    # A frame whose time is mostly the same at every size (a small Cycles frame: the scene and
    # the file, few pixels): a quarter of its size times 16 said many times its time.
    found = get('import time\n'
                'add("plane", "#808080", "Ground", size=20)\n'
                'add("sphere", "#3070d0", "Ball", loc=(0, 0, 1))\n'
                'camera((0, -8, 3), (0, 0, 1))\nlight("SUN", "Sun", 3, rot=(40, 0, 30))\n'
                'render_setup(320, 180, engine="CYCLES", samples=8)\n'
                'took = []\n'
                'for _again in range(3):\n'
                '    began = time.perf_counter()\n'
                '    bpy.ops.render.render()\n'
                '    took.append(time.perf_counter() - began)\n'
                'result = [sorted(took)[1], _aif["aif_estimate"]()[0]]')
    ok = isinstance(found, list) and len(found) == 2
    check("render --estimate of a frame that is quick at every size: within 3 times the time "
          "it takes, not 16", ok and found[1] <= 3.0 * found[0] + 0.05, str(found))
    found = get('render = bpy.context.scene.render\n'
                'result = [render.resolution_percentage, bpy.context.scene.frame_current]')
    check("the size and the frame are as before", found == [100, 1], str(found))
    code, text = cli("render", "out/frames", "--estimate")
    check("render --estimate: one line, seconds a frame and all of them",
          code == 0 and "s a frame" in text and "for 4 frames" in text, text)


def test_help():
    code, text = cli("help", "posture")
    check("help posture", code == 0 and text.startswith("posture(ob, kind=\"sit\"") and
          "stand" in text and "gait()" in text, text[:200])
    code, text = cli("help", "crowd")
    check("help crowd says where they walk", "to and fro in the area" in text, text)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        lines, reader = collect(process)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            for test in (test_crowd_stays, test_camera_of_no_picture, test_road_over_ground,
                         test_figure_keeps_volume, test_subject_lost, test_posture,
                         test_estimate_near, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
