"""Tests for animal(), gait() and surface(): rigged animals of their usual sizes that walk
without sliding off their way, and materials by name.

    python3 tests/test_animals.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: boxes in the world, bones, keys, the nodes of the materials.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_arrange import BOX, failed  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402

LEGS = ["back_shin.L", "back_shin.R", "back_thigh.L", "back_thigh.R", "front_shin.L",
        "front_shin.R", "front_thigh.L", "front_thigh.R", "head", "neck", "spine", "tail"]
BIRDS = ["bird", "duck", "chicken"]


def test_sizes():
    new_scene()
    # In parts of 4 kinds: the answer of a step is cut at 1000 characters.
    found = {}
    for first in range(0, 12, 4):
        part = get(BOX + 'out = {}\n'
                   'for i, (kind, size) in list(enumerate(animal().items()))[%d:%d]:\n'
                   '    arm = animal(kind, loc=(i * 4, 0, 0.2))\n'
                   '    body = bpy.data.objects[arm.name + " body"]\n'
                   '    low, high = box(body.name)\n'
                   '    out[kind] = [size, [round(h - l, 3) for l, h in zip(low, high)], '
                   'low[2], arm.type, body.parent == arm, sorted(b.name for b in '
                   'arm.data.bones), sum(1 for v in body.data.vertices if not v.groups), '
                   'len(body.material_slots)]\n'
                   'result = out' % (first, first + 4))
        found = found.update(part) or found if isinstance(part, dict) else part
        if not isinstance(found, dict):
            break
    ok = isinstance(found, dict) and len(found) == 10
    check("animal: 10 kinds", ok, str(found)[:300])
    wrong = {k: row[:2] for k, row in found.items() if not (
        all(abs(got - want) <= 0.05 * want for got, want in zip(
            (row[1][0], row[1][2]), (row[0][0], row[0][2]))) and
        abs(row[1][1] - row[0][1]) <= 0.25 * row[0][1])} if ok else found
    check("each as long and tall as its size (5 %), as wide (25 %)", wrong == {}, str(wrong))
    check("each stands on loc, an armature with its body as child, every vertex weighted",
          ok and all(close([row[2]], [0.2], 0.002) and row[3] == "ARMATURE" and row[4] and
                     row[6] == 0 and row[7] == 4 for row in found.values()), str(found)[:500])
    check("four-legged ones share bone names; the fish has a spine of 3 and a head; birds "
          "two legs",
          ok and all(found[k][5] == LEGS for k in found if k not in BIRDS + ["fish"]) and
          found["fish"][5] == ["head", "spine.1", "spine.2", "spine.3"] and
          all(found[k][5] == ["head", "leg.L", "leg.R", "neck", "spine", "tail"]
              for k in BIRDS),
          str({k: row[5] for k, row in found.items()} if ok else found)[:400])
    # Their eyes were #1c120c and a horse's hooves and mane darker than charcoal: check said
    # albedo for every animal.
    get('camera((12, -20, 4), (12, 0, 0.8))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))')
    _code, text = cli("check")
    check("check: no color of an animal is darker or brighter than real surfaces (albedo)",
          "albedo" not in text, text.strip().replace("\n", " | ")[:300])


def test_options():
    new_scene()
    found = get(BOX + 'animal("horse", name="Pony", size=1.2, color="#ffffff", rot_z=90)\n'
                'animal("horse", name="Pony", size=1.2, color="#ffffff", rot_z=90)\n'
                'low, high = box("Pony body")\n'
                'result = [round(high[0] - low[0], 3), round(high[1] - low[1], 3), '
                'sorted(o.name for o in bpy.data.objects), '
                'bpy.data.objects["Pony body"].material_slots[0].material.name]')
    check("size=1.2 turned 90 degrees: 1.2 long along y; run again: replaced; color: fur",
          isinstance(found, list) and abs(found[1] - 1.2) < 0.02 and found[2] == [
              "Pony", "Pony body"] and found[3] == "Pony fur", str(found))
    passed, text = failed('animal("dgo")', "(dog?)")
    check("a misspelt kind: the one meant", passed, text)
    passed, text = failed('animal("cat", size=0)', "size")
    check("size 0: one line", passed, text)
    # Where the cat's skin branches met it left two faces of no area: check said mesh-health.
    found = get('result = [k for k in animal() if k != "fish" and any(p.area < 1e-12 for p in '
                'bpy.data.objects[animal(k, name="Health " + k).name + " body"].data.polygons)]')
    check("no animal has faces of no area (check: mesh-health)", found == [], str(found))


def test_gait():
    new_scene(49)
    found = get('sc = bpy.context.scene\n'
                'dog = animal("dog", loc=(0, 0, 0), rot_z=90)\n'
                'gait(dog, 3, frames=(1, 49))\n'
                'def at(f):\n'
                '    sc.frame_set(f)\n'
                '    return [round(c, 3) for c in dog.location]\n'
                'def swing(f):\n'
                '    sc.frame_set(f)\n'
                '    return dog.pose.bones["front_thigh.L"].rotation_quaternion.angle\n'
                'angles = [swing(f) for f in range(1, 50)]\n'
                'pair = []\n'
                'for f in (5, 9):\n'
                '    sc.frame_set(f)\n'
                '    pb = dog.pose.bones\n'
                '    pair.append([round(pb["front_thigh.L"].rotation_quaternion.angle, 3), '
                'round(pb["back_thigh.R"].rotation_quaternion.angle, 3)])\n'
                'result = [at(1), at(25), at(49), round(max(angles), 3), pair]')
    check("gait 3 m turned 90 degrees: from (0, 0) to (0, 3), halfway at the middle frame",
          isinstance(found, list) and close(found[0], [0, 0, 0]) and
          close(found[1], [0, 1.5, 0], 0.01) and close(found[2], [0, 3, 0]), str(found))
    check("the legs swing (a front thigh turns over 20 degrees), diagonal legs together",
          isinstance(found, list) and found[3] > 0.35 and all(
              abs(a - b) < 1e-3 for a, b in found[4]), str(found))
    fish = get('f = animal("fish", loc=(0, 0, 1))\n'
               'gait(f, to=(2, 2), frames=(1, 49))\n'
               'sc = bpy.context.scene\n'
               'sc.frame_set(49)\n'
               'a = [round(c, 3) for c in f.location]\n'
               'b = round(math.degrees(f.rotation_euler.z), 1)\n'
               'sc.frame_set(10)\n'
               'result = [a, b, round(f.pose.bones["spine.1"].rotation_quaternion.angle, 3)]')
    check("a fish swims to (2, 2), turned 45 degrees, its tail bending",
          isinstance(fish, list) and close(fish[0], [2, 2, 1]) and close([fish[1]], [45]) and
          fish[2] > 0.02, str(fish))
    hen = get('h = animal("chicken", loc=(0, 0, 0))\n'
              'gait(h, 1, frames=(1, 49))\n'
              'sc = bpy.context.scene\n'
              'legs = []\n'
              'for f in range(1, 50):\n'
              '    sc.frame_set(f)\n'
              '    pb = h.pose.bones\n'
              '    legs.append([pb["leg.L"].rotation_quaternion.angle, '
              'pb["leg.R"].rotation_quaternion.angle])\n'
              'sc.frame_set(49)\n'
              'result = [[round(c, 3) for c in h.location], round(max(a for a, b in legs), 3), '
              'round(max(abs(a - b) for a, b in legs), 3)]')
    check("a hen walks 1 m, its legs swinging (over 20 degrees) in turn",
          isinstance(hen, list) and close(hen[0], [1, 0, 0]) and hen[1] > 0.35 and
          hen[2] < 1e-3, str(hen))
    # Trotting, the thighs turn far: the skin there thinned to half (W volume-loss) for the
    # dog, cat, cow, sheep and pig.
    get('for i, kind in enumerate(("dog", "cat", "cow", "sheep", "pig")):\n'
        '    gait(animal(kind, name="Trot " + kind, loc=(i * 4, 6, 0)), 3, frames=(1, 49))\n'
        'camera((8, -14, 4), (8, 3, 0.6))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))')
    _code, text = cli("check")
    check("check: trotting animals keep their legs round (no volume-loss)",
          "volume-loss" not in text, text.strip().replace("\n", " | ")[:300])
    passed, text = failed('gait(bpy.data.objects["Cube"] if "Cube" in bpy.data.objects '
                          'else add("cube", None), 2)', "an animal()")
    check("not an animal: one line", passed, text)
    passed, text = failed('gait("Dog")', "give distance")
    check("neither distance nor to: one line", passed, text)


def test_keeps_frame():
    new_scene()
    # crowd(motion="walk") left the scene at frame -14 (a walk_cycle start before the first
    # frame): look, critique and render then showed that frame. gait() too, at its start.
    found = get('clear(60)\n'
                'scene = bpy.context.scene\n'
                'found = {}\n'
                'def keeps(label, make):\n'
                '    scene.frame_set(10)\n'
                '    make()\n'
                '    found[label] = scene.frame_current\n'
                'body, arm = figure(name="A", face=False)\n'
                'keeps("walk_cycle", lambda: walk_cycle(arm, start=-5))\n'
                'body, arm = figure(name="B", face=False, loc=(3, 0, 0))\n'
                'keeps("walk_to", lambda: walk_to(arm, [(3, -3)], start=20))\n'
                'body, arm = figure(name="C", face=False, loc=(6, 0, 0))\n'
                'keeps("gesture", lambda: gesture(arm, "wave", frame=40))\n'
                'keeps("crowd", lambda: crowd(3, area=(6, 6), at=(0, 10, 0), motion="walk"))\n'
                'dog = animal("dog", loc=(0, -5, 0))\n'
                'keeps("gait", lambda: gait(dog, distance=3, frames=(5, 40)))\n'
                'result = found')
    check("walk_cycle, walk_to, gesture, crowd, gait keep the frame the scene is at",
          isinstance(found, dict) and set(found.values()) == {10}, str(found))


def test_surfaces():
    new_scene()
    found = get('out = {}\n'
                'for k in surface():\n'
                '    m = surface(k)\n'
                '    out[k] = [m.name, len(m.node_tree.nodes), m["aif_surface"]]\n'
                'again = surface("concrete")\n'
                'tinted = surface("leather", name="Seat", color="#202020", scale=2)\n'
                'bsdf = [n for n in tinted.node_tree.nodes if n.type == "BSDF_PRINCIPLED"][0]\n'
                'result = [out, len([m for m in bpy.data.materials if m.name.startswith('
                '"Concrete")]), tinted.name, _aif["_hex"](bsdf.inputs["Base Color"].default_value)]')
    ok = isinstance(found, list) and isinstance(found[0], dict)
    check("surface: 20 kinds or more, each a material of its name, most with pattern nodes",
          ok and len(found[0]) >= 20 and all(row[2] == k for k, row in found[0].items()) and
          sum(row[1] > 3 for row in found[0].values()) >= 15, str(found)[:400])
    check("made again: rebuilt, no Concrete.001; name and color given",
          ok and found[1] == 1 and found[2] == "Seat" and found[3] == "#202020", str(found)[-200:])
    passed, text = failed('surface("concret")', "(concrete?)")
    check("a misspelt kind: the one meant", passed, text)


def test_help():
    code, text = cli("help", "characters")
    check("help characters: animal and gait", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("animal", "gait")), text[:200])
    code, text = cli("help", "surface")
    check("help surface", code == 0 and text.startswith("surface("), text[:200])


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
            for test in (test_sizes, test_options, test_gait, test_keeps_frame, test_surfaces,
                         test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
