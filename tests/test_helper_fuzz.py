"""Every helper of kit.py with wrong arguments: an agent's mistake must cost it one clear line.

    python3 tests/test_helper_fuzz.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and calls each public helper of kit.py the way a confused agent
would: None, 0, NaN, [], {}, "" and the name of an object that is not there as the first
argument; then each keyword argument of each helper set to such a value (about 2000 calls, 15 s).
The rules, for every call:

- Blender lives on and answers: no crash, no step that never ends.
- No SystemError (bpy's collections given a None), UnboundLocalError, NameError,
  RecursionError or ZeroDivisionError: those are bugs of kit.py, not a word to the agent.

And the rules of names: a helper whose first argument is an object takes its name as well
("Box" works as the object does), and a name that is not there gives an error that names it;
a helper that fails on a wrong name leaves no half-made object behind. Last, the two helpers
nothing tested (unused_helpers.py): wood() and marble().
"""
import ast
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402
import harness  # noqa: E402

# Helpers that render, bake or wait (seconds each, a GPU on some runners), and progress(),
# which prints for the agent. They have tests of their own.
SKIP = {"render", "film", "bake", "bake_textures", "use_gpu", "progress", "exposure", "lens_for"}
# Errors that are bugs of kit.py: the agent learns nothing from them.
BUGS = ("SystemError", "UnboundLocalError", "NameError", "RecursionError", "ZeroDivisionError")

# The first argument as each helper calls it, for the keyword sweep.
FIRST = {"ob": "Box", "objects": ["Box"], "child": "Box", "mat": "M", "mat_or_name": "M",
         "name": "Made", "cam": "Cam", "target": "Box"}

SETUP = '''
clear(1)
add("cube", None, name="Box")
'''

# One helper, each wrong first argument on a scene of its own. A list [value, error, message].
FIRST_SWEEP = '''
import inspect, json, math
fn = globals()[NAME]
takes = [p for p in inspect.signature(fn).parameters.values()
         if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
found = []
for value in (None, 0, float("nan"), [], {}, "", "Nope"):
    clear(1)
    add("cube", None, name="Box")
    try:
        fn(value) if takes else fn()
        found.append([repr(value), "ok", ""])
    except Exception as ex:
        found.append([repr(value), type(ex).__name__, str(ex)[:200]])
result = found
'''

# One helper, each keyword argument set to each wrong value. A list [keyword, value, error, ...].
KEYWORD_SWEEP = '''
import inspect, json, math
fn = globals()[NAME]
params = [p for p in inspect.signature(fn).parameters.values() if p.kind == p.POSITIONAL_OR_KEYWORD]
needed = [p for p in params if p.default is p.empty]
found = []
if len(needed) <= 1 and (not needed or needed[0].name in FIRST):
    args = [FIRST[needed[0].name]] if needed else []
    for p in params:
        if p.default is p.empty:
            continue
        for value in (None, -1, 0, float("nan"), "", [], -10 ** 9):
            clear(1)
            add("cube", None, name="Box")
            pbr("M", "#808080")
            camera((0, -5, 2), (0, 0, 0), name="Cam")
            try:
                fn(*args, **{p.name: value})
                found.append([p.name, repr(value), "ok", ""])
            except Exception as ex:
                found.append([p.name, repr(value), type(ex).__name__, str(ex)[:200]])
result = found
'''


def helpers():
    """The public helpers of kit.py (and its parts kit_*.py, where it is split), by name."""
    names = []
    for file in sorted(os.listdir(ROOT)):
        if file == "kit.py" or (file.startswith("kit_") and file.endswith(".py")):
            with open(os.path.join(ROOT, file), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            names += [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and
                      not node.name.startswith(("_", "aif_"))]
    return [name for name in names if name not in SKIP]


def sweep(code, name, timeout=60):
    """(the result, or None) of a sweep, and what went wrong around it: Blender gone, a step
    that did not end."""
    exit_code, text = cli("run", "--quiet", "--full", "--timeout", str(timeout), "-c",
                          "NAME = {!r}\nFIRST = {!r}\n".format(name, FIRST) + code +
                          "\nprint('RESULT' + json.dumps(result))")
    if "RESULT" not in text:
        return None, text.strip()[-300:]
    return json.loads(text.split("RESULT", 1)[1].splitlines()[0]), None


def alive():
    code, text = cli("ping")
    return code == 0, text.strip()[-200:]


def test_first_arguments(names):
    bugs, broken = [], []
    started = time.monotonic()
    for name in names:
        found, problem = sweep(FIRST_SWEEP, name)
        if found is None:
            broken.append("{:s}: {:s}".format(name, problem))
            ok, said = alive()
            if not ok:
                broken.append("Blender is gone after {:s}: {:s}".format(name, said))
                break
            continue
        bugs += ["{:s}({:s}): {:s}: {:s}".format(name, value, kind, message[:100])
                 for value, kind, message in found if kind in BUGS]
    check("every helper with None, 0, NaN, [], {}, '' or a missing name first: Blender lives "
          "and the step ends", not broken, "; ".join(broken)[:1500])
    check("... and the error is one the agent can read (no SystemError, NameError, ...)",
          not bugs, "; ".join(bugs)[:1500])
    print("first arguments of {:d} helpers: {:.1f} s".format(
        len(names), time.monotonic() - started), flush=True)


def test_keywords(names):
    chosen = names
    bugs, broken = [], []
    started = time.monotonic()
    for name in chosen:
        found, problem = sweep(KEYWORD_SWEEP, name, timeout=90)
        if found is None:
            broken.append("{:s}: {:s}".format(name, problem))
            if not alive()[0]:
                broken.append("Blender is gone after {:s}".format(name))
                break
            continue
        bugs += ["{:s}({:s}={:s}): {:s}: {:s}".format(name, key, value, kind, message[:100])
                 for key, value, kind, message in found if kind in BUGS]
    check("every helper, each keyword None, -1, 0, NaN, '', [] or -1e9: Blender lives, the step "
          "ends", not broken, "; ".join(broken)[:1500])
    check("... and the error is one the agent can read", not bugs, "; ".join(bugs)[:1500])
    print("keywords of {:d} helpers: {:.1f} s".format(len(chosen), time.monotonic() - started),
          flush=True)


# Helpers whose first argument is an object, each called with its name: (call, what it needs
# first). Each must work with "Box" as with the object.
BY_NAME = [
    ('ink("Box")', ''),
    ('mirror("Box")', ''),
    ('modifier("Box", "BEVEL")', ''),
    ('array("Box", 3)', ''),
    ('key("Box", 1, "location")', ''),
    ('ring("Box", 3, 2.0)', ''),
    ('parent("Box", "Other")', 'add("cube", None, name="Other", loc=(3, 0, 0))'),
    ('aim("Box", "Other")', 'add("cube", None, name="Other", loc=(3, 0, 0))'),
    ('follow("Box", "Path")', 'curve("Path", [(0, 0, 0), (4, 0, 0), (4, 4, 0)])'),
    ('fcurves("Box")', 'key("Box", 1, "location")'),
    ('loop("Box")', 'key("Box", 1, "location")\nkey("Box", 9, "location", location=(1, 0, 0))'),
    ('shake("Box")', ''),
    ('keys("Box")', 'key("Box", 1, "location")'),
    ('rigid("Box")', ''),
    ('collider("Box")', ''),
    ('cloth("Box")', ''),
    ('rig("Box", [("root", (0, 0, -1), (0, 0, 1))])', ''),
    ('pose("Rig", "root", rot=(10, 0, 0))', 'rig("Box", [("root", (0, 0, -1), (0, 0, 1))], '
                                            'name="Rig")'),
    ('focus("Cam", "Box")', 'camera((0, -5, 2), (0, 0, 0), name="Cam")'),
]


def test_names():
    wrong = []
    for call, before in BY_NAME:
        code, text = cli("run", "--quiet", "-c", SETUP + before + "\n" + call)
        if code or "'str' object" in text:
            wrong.append("{:s}: {:s}".format(call, text.strip().splitlines()[-1][:120]
                                             if text.strip() else "exit {:d}".format(code)))
    check("helpers whose first argument is an object take its name too ({:d} helpers)".format(
        len(BY_NAME)), not wrong, "; ".join(wrong))
    unnamed = []
    for call, before in BY_NAME:
        call = call.replace('"Box"', '"Nope"', 1) if '"Box"' in call else call.replace(
            '"Rig"', '"Nope"', 1).replace('"Cam"', '"Nope"', 1)
        code, text = cli("run", "--quiet", "-c", SETUP + before + "\n" + call)
        if code == 0 or "Nope" not in text.strip().splitlines()[-1]:
            unnamed.append("{:s}: {:s}".format(call, text.strip()[-120:] or "no error"))
    check("... and a name that is not there is an error that names it", not unnamed,
          "; ".join(unnamed))
    # A wrong name fails before anything is made: no half-made copy is left.
    found = get(SETUP + 'before = len(bpy.data.objects)\n'
                'for call in (lambda: dup("Box", name=5), lambda: join(["Box"], name=[]), '
                'lambda: material(None), lambda: figure(name=0), lambda: smoke(None), '
                'lambda: water(3), lambda: clear(1, fps=0)):\n'
                '    try:\n        call()\n        result = "no error"\n        break\n'
                '    except (TypeError, ValueError):\n        pass\n'
                'else:\n    result = len(bpy.data.objects) - before')
    check("a name that is no text and fps 0: a TypeError or ValueError, nothing made", found == 0,
          repr(found))


def test_stale_variables():
    """Data inside an ID that clear() or a new file removed is freed memory: read in a later step
    it ended Blender (found by this test: `nodes` of a material, then clear()). After the step
    such variables are None, and the line on the step names them."""
    get(SETUP + 'stale_mat = pbr("Stale", "#808080")\nstale_nodes = stale_mat.node_tree.nodes\n'
        'stale_verts = bpy.data.objects["Box"].data.vertices\n'
        'stale_pair = [bpy.data.objects["Box"].modifiers, 3]\n'
        'stale_render = bpy.context.scene.render')
    code, text = cli("run", "-c", "clear(1)")
    check("clear(): the line on the step names the variables whose data went",
          code == 0 and "variables now invalid: stale_nodes, stale_verts, stale_pair" in text,
          text.strip())
    found = get('result = [stale_nodes, stale_verts, stale_pair, stale_render is None]')
    check("... they are None (a list keeps its other items), the scene's render settings stay",
          found == [None, None, [None, 3], False], repr(found))
    get('stale_render = bpy.context.scene.render')
    code, text = cli("run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)")
    found = get('result = stale_render')
    check("a new file: data of the old scene is None too", code == 0 and found is None and
          "stale_render" in text, text.strip()[-200:])
    for _ in range(30):
        # Many IDs made and removed: a freed address is soon another ID's.
        get(SETUP + 'keep = [pbr("S%d" % i, "#808080").node_tree.nodes for i in range(5)]')
    check("30 rounds of data kept over clear(): Blender lives", alive()[0])


def test_wood_and_marble():
    new_scene()
    found = get(SETUP + 'mat = pbr("Plank", "#808080")\nbpy.data.objects["Box"].data.materials'
                '.append(mat)\nwood("Plank")\ntree_nodes = mat.node_tree.nodes\n'
                'wave = next(n for n in tree_nodes if n.type == "TEX_WAVE")\n'
                'bsdf = next(n for n in tree_nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = [wave.wave_type, wave.rings_direction, '
                'bsdf.inputs["Base Color"].is_linked, len(tree_nodes)]')
    check("wood(): rings of a Wave texture along X, into the Base Color",
          isinstance(found, list) and found[:3] == ["RINGS", "X", True], repr(found))
    again = get('wood("Plank", scale=5)\nresult = len(bpy.data.materials["Plank"].node_tree.nodes)')
    check("wood() again replaces its nodes, none stack up",
          isinstance(found, list) and again == found[3], "{!r} then {!r}".format(found, again))
    found = get('mat = marble("Stone", veins=0.2)\ntree_nodes = mat.node_tree.nodes\n'
                'wave = next(n for n in tree_nodes if n.type == "TEX_WAVE")\n'
                'ramp = next(n for n in tree_nodes if n.type == "VALTORGB")\n'
                'result = [wave.wave_type, wave.inputs["Distortion"].default_value, '
                '[round(e.position, 3) for e in ramp.color_ramp.elements]]')
    check("marble(): bent Wave bands, thin veins at veins 0.2 (a narrow ramp)",
          isinstance(found, list) and found[0] == "BANDS" and found[1] > 10 and
          found[2][-1] < 0.06, repr(found))
    wide = get('mat = marble("Stone", veins=1)\nramp = next(n for n in mat.node_tree.nodes '
               'if n.type == "VALTORGB")\nresult = round(ramp.color_ramp.elements[-1].position, 3)')
    check("marble(): veins 1 are wider than veins 0.2",
          isinstance(found, list) and isinstance(wide, float) and wide > found[2][-1],
          "{!r} {!r}".format(found, wide))
    found = get('mat = marble("Stone", into="roughness", colors=(0.2, 0.9))\n'
                'bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = bsdf.inputs["Roughness"].is_linked')
    check("marble(into='roughness') with two numbers: the veins in the roughness", found is True,
          repr(found))
    code, text = cli("run", "--quiet", "-c", 'marble("Stone", colors=("#fff", "#888", "#000"))')
    check("marble() with three colors: one line, it takes two",
          code == 1 and "two colors" in text, text.strip()[-120:])
    # The pattern shows: a plane in Cycles, the spread of its pixels against a flat one.
    stage = ('clear(1)\nadd("plane", pbr("Ground", "#808080"), "Ground", size=2)\n'
             'camera((0, 0, 3), (0, 0, 0), lens=50)\nlight("SUN", "Sun", 3)\n'
             'render_setup(48, 48, engine="CYCLES", samples=4)\n')
    shot = ('import numpy as np\npath = os.path.join(os.getcwd(), "shot.png")\n'
            'bpy.context.scene.render.filepath = path\n'
            'bpy.ops.render.render(write_still=True)\n'
            'result = float(aif_pixels(path)[:, :, :3].std())')
    flat = get(stage + shot)
    spreads = [get(stage + call + "\n" + shot) for call in ('wood("Ground", scale=4)',
                                                           'marble("Ground", scale=2)')]
    check("wood() and marble() vary the picture of a flat plane",
          isinstance(flat, float) and all(isinstance(s, float) and s > flat + 0.02
                                          for s in spreads), "flat {!r}, {!r}".format(flat, spreads))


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
            names = helpers()
            check("kit.py has helpers to try", len(names) > 100, str(len(names)))
            test_names()
            test_stale_variables()
            test_wood_and_marble()
            # The sweeps take each helper by its name: no variable of the tests may hide one.
            cli("reset")
            test_first_arguments(names)
            test_keywords(names)
        finally:
            os.chdir(HERE)
            if not stop(process):
                print(harness.output(process)[-2000:], flush=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
