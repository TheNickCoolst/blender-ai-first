"""Tests for characters in motion: walk_to, idle, gesture, crowd and chase.

    python3 tests/test_people.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: where a figure is and where it faces frame by frame, how far its planted
foot slides, where a waving hand is, how far apart the people of a crowd stand, where the
chasing camera is and that the figure stays in its picture.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402
from test_shots import failed  # noqa: E402

# Where the figure stands and faces at a frame, and the lowest foot.
PROBE = '''
def probe(arm, f):
    bpy.context.scene.frame_set(f)
    w = arm.matrix_world
    hips = w @ arm.pose.bones["hips"].head
    front = w.to_3x3() @ Vector((0, -1, 0))
    feet = [w @ arm.pose.bones["foot." + s].tail for s in "LR"]
    return [round(hips.x, 3), round(hips.y, 3), round(front.x, 3), round(front.y, 3),
            [tuple(p) for p in feet]]
'''


def test_walk_to():
    new_scene()
    found = get('clear(240)\n' + PROBE +
                'body, arm = figure(face=False, loc=(1, 0, 0))\n'
                'end = walk_to(arm, [(1, -4), (4, -4)])\n'
                'rows = [probe(arm, f) for f in range(1, end + 12)]\n'
                'body_way = foot_way = 0.0\n'
                'for a, b in zip(rows[24:end // 2 - 10], rows[25:end // 2 - 9]):\n'
                '    body_way += abs(b[1] - a[1])\n'
                '    for p, q in zip(a[4], b[4]):\n'
                '        if p[2] < 0.02 and q[2] < 0.02:\n'
                '            foot_way += ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5\n'
                'rows = [r[:4] for r in rows]\n'
                'base = list(arm.pose.bones["thigh.L"]["aif_base"])\n'
                'bpy.context.scene.frame_set(end + 11)\n'
                'still = list(arm.pose.bones["thigh.L"].rotation_euler)\n'
                'result = [end, rows[0], rows[end // 4], rows[end - 1], round(body_way, 3), '
                'round(foot_way, 3), max(abs(a - b) for a, b in zip(still, base))]')
    ok = isinstance(found, list)
    if not ok:
        check("walk_to runs", False, str(found))
    end, first, middle, last, body, foot, settled = found if ok else (0, [0] * 4, [0] * 4,
                                                                      [0] * 4, 0, 0, 1)
    check("walk_to: starts where it stands, ends on the last point", ok and abs(
        first[0] - 1) < 0.01 and abs(first[1]) < 0.01 and abs(last[0] - 4) < 0.02 and abs(
        last[1] + 4) < 0.02, str((first, last)))
    check("it faces where it goes: -Y on the first leg, +X at the end", ok and middle[3] < -0.99
          and last[2] > 0.99, str((middle, last)))
    # 7 m at 1 m/s (steps of 0.5 m, 24 frames a cycle, 24 fps): about 168 frames.
    check("at the speed of its steps: 7 m in about 7 s", ok and 160 <= end <= 176, str(end))
    # A foot on the ground (its toes under 2 cm) bears the weight and stays put.
    check("its feet do not slide: a foot on the ground moves under a quarter as far as the "
          "body",
          ok and body > 1 and foot < body / 4, "body {:.3f} foot {:.3f}".format(body, foot))
    check("then it stands: the legs back where they were", ok and settled < 1e-3, str(settled))
    again = get('end2 = walk_to(arm, [(1, -4), (4, -4)])\n'
                'result = [end2, len(keys(arm, "location"))]')
    check("again: replaced, the same keys", isinstance(again, list) and again[0] == end and
          again[1] == end, str(again))
    passed, text = failed('walk_to(arm, [])', "at least one")
    check("no points: one line that says so", passed, text)
    both = get('pair = figure(face=False, name="Pair", loc=(10, 0, 0))\n'
               'result = [walk_to(pair, [(10, -2)]), walk_to(pair[0], [(10, -2)]), '
               'bpy.data.objects["Pair Rig"].animation_data is not None]')
    check("figure()'s (mesh, armature) or its mesh walk as its armature",
          isinstance(both, list) and both[0] == both[1] > 1 and both[2], str(both))
    passed, text = failed('cube = add("cube", None, "Lone")\nwalk_to(cube, [(0, 0)])',
                          "no armature")
    check("a mesh of no armature: says it needs an armature", passed, text)
    passed, text = failed('walk_to([arm, arm], [(0, 0)])', "not one armature")
    check("a list of two armatures: one line, not one of them taken", passed, text)


def test_figure_check():
    new_scene()
    get('figure(name="Face")\ncamera((0, -3, 1.7), (0, 0, 1.6))\n'
        'light("SUN", "Sun", 3, rot=(50, 0, 30))')
    _code, text = cli("check")
    check("check: a figure's face has no colors no real surface has (eyes not too black)",
          "albedo" not in text, text.strip().replace("\n", " | ")[:300])


def test_idle_gesture():
    new_scene()
    found = get('clear(120)\n'
                'body, arm = figure(face=False)\n'
                'idle(arm, frames=96)\n'
                'pb = arm.pose.bones\n'
                'def at(f):\n'
                '    bpy.context.scene.frame_set(f)\n'
                '    return [round(v, 5) for v in pb["chest"].rotation_euler] + '
                '[round(v, 5) for v in pb["hips"].location]\n'
                'head = (arm.matrix_world @ pb["head"].tail).z\n'
                'end = gesture(arm, "wave", frame=20)\n'
                'bpy.context.scene.frame_set(38)\n'
                'hand = (arm.matrix_world @ pb["hand.R"].tail).z\n'
                'other = (arm.matrix_world @ pb["hand.L"].tail).z\n'
                'bpy.context.scene.frame_set(end + 2)\n'
                'back = (arm.matrix_world @ pb["hand.R"].tail).z\n'
                'result = [at(1), at(25), at(97), round(hand - head, 3), round(other, 3), '
                'round(back, 3), end, sorted({c.data_path for c in fcurves(arm)})]')
    ok = isinstance(found, list)
    check("idle: the chest breathes, the hips sway, a loop", ok and found[0] != found[1] and
          all(abs(a - b) < 1e-4 for a, b in zip(found[0], found[2])), str(found))
    check("gesture wave on an idle figure: the right hand above the head, the left down; "
          "after it the hand down again", ok and found[3] > 0.1 and found[4] < 1.0 and
          found[5] < 1.0 and found[6] == 56, str(found))
    nod = get('bpy.context.scene.frame_set(60)\n'
              'before = (arm.matrix_world @ pb["head"].tail).copy()\n'
              'gesture(arm, "nod", frame=60)\n'
              'bpy.context.scene.frame_set(65)\n'
              'down = (arm.matrix_world @ pb["head"].tail)\n'
              'end = gesture(arm, "cheer", frame=80, frames=24)\n'
              'bpy.context.scene.frame_set(85)\n'
              'up = [(arm.matrix_world @ pb["hand." + s].tail).z for s in "LR"]\n'
              'result = [round(down.y - before.y, 3), round(down.z - before.z, 3), end, '
              'min(up) > before.z]')
    check("nod: the head goes forward and down; cheer: both hands above the head",
          nod == [nod[0], nod[1], 104, True] and nod[0] < -0.02 and nod[1] < 0, str(nod))
    passed, text = failed('walk_cycle(arm)\ngesture(arm, "wave")', "looped by walk_cycle")
    check("a gesture on a walking arm: refused with what to do", passed, text)
    passed, text = failed('gesture(arm, "dance")', "wave point cheer nod shake")
    check("an unknown gesture: the kinds", passed, text)


def test_crowd():
    new_scene()
    found = get('clear(48)\n'
                'rigs = crowd(10, area=(8, 8), variants=3, seed=2)\n'
                'pts = [(arm.matrix_world @ arm.pose.bones["hips"].head) for arm in rigs]\n'
                'gap = min((a - b).xy.length for i, a in enumerate(pts) for b in pts[i + 1:])\n'
                'bodies = [o for o in bpy.data.objects if o.type == "MESH" and '
                'o.get("aif_crowd") == "Crowd"]\n'
                'result = [len(rigs), len(bodies), len({b.data.name for b in bodies}), '
                'round(gap, 3), all(len(fcurves(a)) > 0 for a in rigs), '
                'max(abs(p.x) for p in pts) <= 4, len({b.parent.name for b in bodies})]')
    check("crowd: 10 people of 3 bodies, 0.9 m apart at least, inside the area, each its own "
          "rig and breathing", found == [10, 10, 3, found[3], True, True, 10] and
          found[3] >= 0.9, str(found))
    again = get('crowd(10, area=(8, 8), variants=3, seed=2)\n'
                'result = len([o for o in bpy.data.objects if o.get("aif_crowd")])')
    check("again: replaced, not copied", again == 20, str(again))
    # In an area with room for two seconds of walking: at its border they turn round.
    walk = get('rigs = crowd(4, area=(30, 30), motion="walk", seed=1, name="Walkers")\n'
               'def where(f):\n'
               '    bpy.context.scene.frame_set(f)\n'
               '    return [(a.matrix_world @ a.pose.bones["hips"].head).xy.copy() for a in rigs]\n'
               'a, b = where(1), where(48)\n'
               'result = [round((q - p).length, 2) for p, q in zip(a, b)]')
    check("motion walk: each goes ahead about 1.6 to 2.8 m in 2 s", isinstance(walk, list) and
          len(walk) == 4 and all(1.3 < d < 3.0 for d in walk), str(walk))
    passed, text = failed('crowd(50, area=(2, 2))', "do not fit")
    check("too many for the area: says what fits", passed, text)


def test_crowd_on_ground():
    new_scene()
    # On hills: before on= they all stood at z 0, buried to the head, and check said nothing.
    found = get('clear(48)\n'
                'hill = terrain(size=40, height=3, seed=2)\n'
                'crowd(8, area=(10, 10), on=hill)\n'
                'crowd(3, area=(8, 8), at=(0, 6, 0), motion="walk", on=hill, name="Walkers", '
                'seed=3)\n'
                'def gaps(f):\n'
                '    bpy.context.scene.frame_set(f)\n'
                '    out = []\n'
                '    for arm in [o for o in bpy.data.objects if o.type == "ARMATURE"]:\n'
                '        w = arm.matrix_world\n'
                '        for side in "LR":\n'
                '            foot = w @ arm.pose.bones["foot." + side].tail\n'
                '            hit, at, _n, _i = hill.ray_cast((foot.x, foot.y, 50), (0, 0, -1))\n'
                '            out.append(foot.z - at.z)\n'
                '    return out\n'
                'heights = [o.matrix_world.translation.z for o in bpy.data.objects '
                'if o.type == "ARMATURE"]\n'
                'all_gaps = gaps(1) + gaps(24) + gaps(48)\n'
                'result = [round(min(heights), 2), round(min(all_gaps), 2), '
                'round(max(all_gaps), 2)]')
    # 0.4 m: a foot lifted in its step (0.15 m) ahead of the body down a slope; which slopes
    # they walk depends on the ways they are turned (0.33 m with those of seed 3).
    check("crowd on a ground: on the hills, feet at most a few cm in it and 0.4 m over it",
          isinstance(found, list) and found[0] > 0.5 and found[1] > -0.05 and found[2] < 0.4,
          str(found))
    get('camera((14, -14, 7), (0, 0, 2))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n'
        'for o in [o for o in bpy.data.objects if o.get("aif_crowd") == "Walkers"]:\n'
        '    bpy.data.objects.remove(o)')
    _code, text = cli("check")
    check("check: people standing on the hills are not in them", "intersect" not in text and
          "floating" not in text, text.strip().replace("\n", " | ")[:300])
    passed, text = failed('crowd(2, on=[hill, hill])', "list of 2")
    check("on: not a list of grounds", passed, text)


def test_chase():
    new_scene()
    found = get('clear(260)\n'
                'body, arm = figure(face=False)\n'
                'end = walk_to(arm, [(0, -5), (5, -5)])\n'
                'cam = camera((0, 5, 2), (0, 0, 1))\n'
                'chase(arm, distance=4, height=1.5, lag=0.3)\n'
                'from bpy_extras.object_utils import world_to_camera_view\n'
                'scene = bpy.context.scene\n'
                'rows = []\n'
                'for f in (40, 80, 150, end):\n'
                '    scene.frame_set(f)\n'
                '    hips = arm.matrix_world @ arm.pose.bones["hips"].head\n'
                '    view = world_to_camera_view(scene, cam, hips)\n'
                '    rows.append([round((cam.location - hips).xy.length, 2), '
                'round(cam.location.x - hips.x, 2), round(cam.location.y - hips.y, 2), '
                'round(view.x, 2), round(view.y, 2), round(view.z, 2)])\n'
                'result = [end, rows]')
    ok = isinstance(found, list)
    rows = found[1] if ok else []
    check("chase: the camera 4 m from the figure", ok and all(
        abs(r[0] - 4) < 0.05 for r in rows), str(found))
    check("behind it: north of it on the way south, west of it at the end on the way east",
          ok and rows[0][2] > 3.9 and rows[-1][1] < -3.5, str(rows))
    check("the figure in the middle of the picture", ok and all(
        0.4 < r[3] < 0.6 and 0.3 < r[4] < 0.7 and r[5] > 0 for r in rows), str(rows))
    passed, text = failed('chase(arm, distance=0)', "distance over 0")
    check("a distance of 0: one line", passed, text)


def test_help():
    code, text = cli("help", "people")
    check("help people: walk_to, idle, gesture, crowd", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("walk_to", "idle", "gesture", "crowd")),
        text[-400:])
    code, text = cli("help", "shots")
    check("help shots: chase", code == 0 and "\n  chase(" in text, text[-400:])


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
            for test in (test_walk_to, test_figure_check, test_idle_gesture, test_crowd,
                         test_crowd_on_ground,
                         test_chase, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
