"""Tests for prop() and interior(): small things of their usual sizes, standing where they are
put (on a table too), and furnished rooms whose things stay inside the walls.

    python3 tests/test_props.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: boxes in the world, the materials, what the scene holds.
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
from test_vehicles import CLOSED  # noqa: E402

# Kinds whose size is random within their box: the row of books, the leaves of a plant.
LOOSE = {"books", "plant"}


def test_sizes():
    new_scene()
    # In parts of 10 kinds: the answer of a step is cut at 1000 characters.
    kinds, found = get("result = len(prop())"), {}
    for first in range(0, kinds if isinstance(kinds, int) else 0, 10):
        part = get(BOX + CLOSED + 'out = {}\n'
                   'for i, (kind, size) in list(enumerate(prop().items()))[%d:%d]:\n'
                   '    ob = prop(kind, loc=(i * 3, 0, 0.5))\n'
                   '    low, high = box(ob.name)\n'
                   '    out[kind] = [size, [round(h - l, 4) for l, h in zip(low, high)], low[2], '
                   'closed(ob), len(ob.material_slots), all(s.material for s in '
                   'ob.material_slots)]\n'
                   'result = out' % (first, first + 10))
        found = found.update(part) or found if isinstance(part, dict) else part
        if not isinstance(found, dict):
            break
    ok = isinstance(found, dict) and len(found) >= 30
    check("prop: 30 kinds or more", ok, str(found)[:300])
    wrong = {kind: row[:2] for kind, row in found.items() if kind not in LOOSE and not all(
        abs(got - want) <= 0.02 * want + 0.0005 for got, want in zip(row[1], row[0]))} \
        if ok else found
    check("each as big as its usual size (2 %)", wrong == {}, str(wrong)[:400])
    loose = {kind: found[kind][:2] for kind in LOOSE if not (
        abs(found[kind][1][2] - found[kind][0][2]) <= 0.01 and
        all(got <= want * 1.2 for got, want in zip(found[kind][1], found[kind][0])))} \
        if ok else found
    check("books and plant: as tall as their size, not wider than a fifth more", loose == {},
          str(loose))
    check("each stands on loc, its mesh closed, every slot a material",
          ok and all(close([row[2]], [0.5], 0.001) and row[3] and row[5]
                     for row in found.values()),
          str({k: row[2:] for k, row in found.items()} if ok else found)[:400])


def test_on_and_options():
    new_scene()
    found = get(BOX + 'table = furniture("table", loc=(2, 1, 0), rot_z=30)\n'
                'mug = prop("mug", loc=(2.2, 1.1, 0), on=table)\n'
                'tall = prop("bottle", height=0.5, name="Tall", mat="#aa2222")\n'
                'tall = prop("bottle", height=0.5, name="Tall", mat="#aa2222")\n'
                'result = [box("Mug")[0][2], box("Tall")[1][2], '
                'tall.material_slots[0].material.name, tall.material_slots[1].material.name, '
                'sorted(o.name for o in bpy.data.objects)]')
    check("on=table: the mug stands on the table top (0.75)", isinstance(found, list) and
          close(found[:1], [0.75], 0.002), str(found))
    check("height=0.5: scaled to it; mat replaces the glass, the label stays; run again: "
          "replaced", isinstance(found, list) and close(found[1:2], [0.5], 0.002) and
          found[2] == "#aa2222" and found[3] == "Label" and
          found[4] == ["Mug", "Table", "Tall"], str(found))
    passed, text = failed('prop("mug", loc=(9, 9, 0), on="Table")', "is not under")
    check("on, but loc not over it: one line", passed, text)
    passed, text = failed('prop("cupp")', "(cup?)")
    check("a misspelt kind: the one meant", passed, text)
    passed, text = failed('prop("mug", height=-1)', "height")
    check("a height below 0: one line", passed, text)


INSIDE = '''
def inside(walls):
    """Every child but the floor, ceiling, trim (set into the walls), lamp and camera within
    the room's inner box."""
    w, d = _aif["INTERIORS"][walls["aif_interior"]]
    bad = []
    for ob in walls.children:
        if ob.type != 'MESH' or ob.name.endswith(("Floor", "Ceiling", "trim")):
            continue
        low, high = box(ob.name)
        if low[0] < -w / 2 - 0.001 or high[0] > w / 2 + 0.001 or low[1] < -d / 2 - 0.001 \\
                or high[1] > d / 2 + 0.001 or low[2] < -0.001 or high[2] > 2.6:
            bad.append(ob.name)
    return bad
'''


def test_interior():
    found = {}
    for kind in ("living", "bedroom", "office", "kitchen", "dining"):
        new_scene()
        found[kind] = get(BOX + INSIDE + 'walls = interior({!r})\n'
                          'sc = bpy.context.scene\n'
                          'result = [len(walls.children), inside(walls), sc.camera.name, '
                          'sc.camera.parent == walls, '
                          'sorted(o.data.type for o in walls.children if o.type == "LIGHT"), '
                          'sorted({{o.get("aif_item") for o in walls.children}} - {{None}})]'
                          .format(kind))
    ok = all(isinstance(row, list) for row in found.values())
    check("interior: each of 5 kinds furnished (8 things or more)",
          ok and all(row[0] >= 8 for row in found.values()), str(found)[:500])
    check("everything inside the walls, on or over the floor",
          ok and all(row[1] == [] for row in found.values()),
          str({k: row[1] for k, row in found.items()} if ok else found)[:400])
    check("the scene camera in a corner, a ceiling light and the sun; children of the walls",
          ok and all(row[2] == "Interior Camera" and row[3] and row[4] == ["AREA", "SUN"]
                     for row in found.values()), str(found)[:400])
    check("a living room has a sofa, a tv and books; a dining room plates and chairs",
          ok and {"sofa", "tv", "books"} <= set(found["living"][5]) and
          {"plate", "chair", "table"} <= set(found["dining"][5]), str(found)[:400])
    again = get('before = len(bpy.data.objects)\n'
                'interior("dining", name="Interior")\n'
                'result = [before, len(bpy.data.objects), '
                '[o.name for o in bpy.data.objects if ".0" in o.name]]')
    check("run again: replaced, nothing doubled", isinstance(again, list) and
          again[0] == again[1] and again[2] == [], str(again))
    new_scene()
    trim = get('w = interior("living", name="Trimmed")\n'
               'result = [sorted(o.name for o in w.children if o.name.endswith(("trim", '
               '"curtains"))), sorted(o.data.type for o in w.children if o.type == "LIGHT")]')
    check("skirting, window frames and curtains; a ceiling light and the sun",
          trim == [["Trimmed curtains", "Trimmed trim"], ["AREA", "SUN"]], str(trim))
    walls = get('w = interior("office", width=6, depth=5, name="Big", cam=False, lamp=False, '
                'loc=(20, 0, 0))\n'
                'bpy.context.view_layer.update()\n'
                'result = [round(w.dimensions.x, 2), round(w.dimensions.y, 2), '
                'w.location.x, len([o for o in w.children if o.type in ("LIGHT", "CAMERA")]),'
                ' bpy.data.objects["Big desk 1"].matrix_world.translation.x > 15]')
    check("width, depth: that size; cam, lamp False: none; loc moves it all",
          walls == [6.3, 5.3, 20.0, 0, True], str(walls))
    slots = get('r = room(windows=[("N", 0, 1, 1)], doors=[("S", 0, 0.9, 2)], mat="#ffffff", '
                'name="Cut")\n'
                'result = [m.name if m else None for m in r.data.materials]')
    check("room() with windows and doors: no empty material slot left by the cuts",
          slots == ["#ffffff"], str(slots))
    for kind in ("living", "office"):
        new_scene()
        get('interior({!r}, seed=3)'.format(kind))
        _code, text = cli("check")
        check("check: the shelf of a {:s} room has no faces of no area".format(kind),
              "mesh-health" not in text, text.strip().replace("\n", " | ")[:300])
    passed, text = failed('interior("garage")', "kinds: living bedroom")
    check("a kind that is none: one line with all kinds", passed, text)
    passed, text = failed('interior("office", width=1)', "width")
    check("a room too small: one line", passed, text)
    new_scene()
    get('interior("bedroom", seed=1)')
    _code, text = cli("check")
    check("check: the candle of a bedroom glows, it is no flat color to keep from AgX",
          "tone-mapped" not in text and "no-bloom" not in text,
          text.strip().replace("\n", " | ")[:300])


FACING = '''
def facing(walls):
    """Chairs of the room whose front points away from the nearest table or desk."""
    tables = [o for o in walls.children if o.get("aif_furniture") in ("table", "desk")]
    bad = []
    for chair in [o for o in walls.children if o.get("aif_furniture") == "chair"]:
        at = chair.matrix_world.translation
        table = min(tables, key=lambda t: (t.matrix_world.translation - at).length)
        toward = (table.matrix_world.translation - at) * Vector((1, 1, 0))
        front = chair.matrix_world.to_3x3() @ Vector((0, -1, 0))
        if front.normalized().dot(toward.normalized()) < 0.5:
            bad.append(chair.name)
    return bad
'''


def test_facing():
    found = {}
    for kind in ("office", "kitchen", "dining"):
        new_scene()
        get(BOX + FACING + 'walls = interior({!r})\nresult = facing(walls)'.format(kind))
        found[kind] = [get('result = facing(bpy.data.objects["Interior"])'),
                       [line for line in cli("check")[1].splitlines()
                        if line.split()[1:2] in (["faces-away"], ["faces-wall"], ["tipped"])]]
    check("interior: every chair faces its table or desk, check has nothing to say",
          all(row == [[], []] for row in found.values()), str(found)[:500])
    new_scene()
    get('t = furniture("table")\n'
        'furniture("chair", name="Good", loc=(0, -0.7, 0), rot_z=180)\n'
        'furniture("chair", name="Bad", loc=(0.5, 0.7, 0), rot_z=180)\n'
        'add("plane", "#888888", name="Wall", loc=(0, 3, 1), rot=(90, 0, 0), scale=3)\n'
        'furniture("sofa", name="Sofa", loc=(0, 2.5, 0))\n'
        'furniture("sofa", name="Backwards", loc=(3, 2.5, 0), rot_z=180)\n'
        'prop("laptop", name="Flipped", loc=(-3, 0, 0.1)).rotation_euler.x = math.pi\n'
        'camera((0, -9, 5), (0, 0, 0.5))')
    lines = cli("check")[1]
    hints = {code: line for line in lines.splitlines() for code in ("faces-away", "faces-wall",
                                                                    "tipped") if code in line}
    check("check: the chair turned from the table, not the one at it", "Bad from Table" in
          hints.get("faces-away", "") and "Good" not in hints.get("faces-away", ""), lines)
    check("check: the sofa with its front to the wall, not the one with its back to it",
          "Backwards into Wall" in hints.get("faces-wall", "") and
          "Sofa " not in hints.get("faces-wall", ""), lines)
    check("check: the laptop upside down", "Flipped (180 deg)" in hints.get("tipped", ""), lines)
    code, text = cli("inspect", "Bad")
    check("inspect: where the front points", code == 0 and "front toward +y" in text, text)
    get('own = add("cube", "#888888", name="Own", loc=(6, 0, 0.5))\n'
        'own["front"] = "+X"\n'
        'own.rotation_euler.y = math.radians(90)')
    code, text = cli("inspect", "Own")
    check('an own model with own["front"]: inspect and check know it',
          "front toward -z" in text and "Own (90 deg)" in cli("check")[1], text)


def test_help():
    code, text = cli("help", "props")
    check("help props: prop and interior", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("prop", "interior")), text[:200])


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
            for test in (test_sizes, test_on_and_options, test_interior, test_facing,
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
