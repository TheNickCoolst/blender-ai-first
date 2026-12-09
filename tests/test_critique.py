"""Tests for `critique`: the composition of the camera's picture judged by rules of thumb.

A framed, lit subject has nothing to fix; each scene below breaks one rule and gets the "-"
line of it, with the fix, and a lower score.

    python3 tests/test_critique.py /path/to/blender       # or a Python with the bpy module
"""
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get  # noqa: E402
from test_qc import cli  # noqa: E402

NEW = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
BASE = '''clear(24)
render_setup(320, 180, samples=4, engine="CYCLES")
world("#9aa3ad", 0.8)
light("SUN", "Sun", 3, rot=(50, 0, 30))
add("plane", pbr("Floor", "#5a5048"), "Ground", size=60)
'''
BOX = 'box = add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1))\n'
FRAMED = BOX + 'camera((5, -7, 3), (0, 0, 1))\nframe(["Box"], margin=0.3)\n'
FLAT = ('clear(24)\nrender_setup(320, 180, samples=4, engine="CYCLES")\nworld("#9aa3ad", 1)\n'
        'add("plane", flat("Floor", "#9aa3ad"), "Ground", size=60)\n')

# name: (scene, the "-" line it has to get, or None for none)
SCENES = {
    "good": (BASE + FRAMED, None),
    "small": (BASE + BOX + 'camera((30, -40, 12), (0, 0, 1))\n',
              "- the subjects fill 0.4"),
    "cramped": (BASE + BOX + 'camera((1.5, -2.2, 1.5), (0, 0, 1))\n',
                "- the subjects fill 98"),
    "tilted": (BASE + FRAMED + 'cam = bpy.context.scene.camera\ncam.constraints.clear()\n'
               'cam.rotation_mode = "XYZ"\n'
               'cam.rotation_euler = (math.radians(72), math.radians(8), math.radians(35))\n',
               "- the horizon leans -8 degrees: aim() the camera again"),
    "dark": (BASE.replace('world("#9aa3ad", 0.8)', 'world("#000000", 0)').replace(
        '"Sun", 3', '"Sun", 0.02') + FRAMED, "- dark: the subjects 0"),
    "aside": (BASE + FRAMED + 'bpy.data.objects["Camera Target"].location.x += 3.6\n',
              "- the subjects sit at x 0.2"),
    "blend": (FLAT + 'add("cube", flat("Gray", "#9aa3ad"), "Box", loc=(0, 0, 1))\n'
              'camera((5, -7, 3), (0, 0, 1))\nframe(["Box"], margin=0.3)\n',
              # 0.63 in Blender 5, 0.64 in 4.x: a pattern (^...).
              r"^- the subjects \(0\.6\d\) hardly stand out from around them \(0\.6\d\)"),
    "room": (BASE + BOX + 'key(box, 1, location=(2.5, 0, 1))\nkey(box, 24, location=(4.5, 0, 1))\n'
             'camera((0, -14, 2), (0, 0, 1), lens=40)\n',
             "- no room ahead: the subjects move right but 1"),
    "headroom": (BASE + 'add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1), '
                 'scale=(1, 1, 2.5))\ncamera((6, -8, 1.0), (0, 0, -0.6), lens=45)\n',
                 "- no headroom: the top touches the edge"),
    "balance": ('clear(24)\nrender_setup(320, 180, samples=4, engine="CYCLES")\n'
                'world("#20242a", 1)\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n' + BOX +
                'camera((0, -9, 1), (0, 0, 1))\n'
                'bpy.data.objects["Camera Target"].location.x += 3.2\n',
                "- the detail sits on the left"),
    # An image texture whose file is gone renders Blender's magenta.
    "missing": (BASE + FRAMED + 'tree = bpy.data.materials["Red"].node_tree\n'
                'image = bpy.data.images.new("Gone", 8, 8)\nimage.source = "FILE"\n'
                'image.filepath = "//gone.png"\ntex = tree.nodes.new("ShaderNodeTexImage")\n'
                'tex.image = image\ntree.links.new(tex.outputs["Color"], '
                'next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED").inputs[0])\n',
                "- 1"),
    "empty": ('clear(24)\nrender_setup(320, 180, samples=4, engine="CYCLES")\n'
              'world("#9aa3ad", 1)\ncamera((0, 0, 5), (0, 0, 10))\n',
              "- one flat color (0.6"),
}


def critique(scene, *more):
    get(NEW)
    get(scene)
    code, text = cli("critique", "--frame", "12", *more)
    return code, text.strip().splitlines()


def test_scenes():
    scores = {}
    for name, (scene, wanted) in SCENES.items():
        code, lines = critique(scene)
        head = re.fullmatch(r"composition (\d+)/10 at frame 12 \(320x180\): (.*)", lines[0]
                            if lines else "")
        scores[name] = int(head.group(1)) if head else None
        fixes = [line for line in lines[1:] if line.startswith("- ")]
        if wanted is None:
            check("a framed, lit subject: 10/10, nothing to fix, the rest as + and ~ lines",
                  code == 0 and head and head.group(2) == "nothing to fix" and not fixes and
                  all(line[:2] in ("+ ", "~ ") for line in lines[1:]), "\n".join(lines))
        elif name == "missing":
            check("missing: a picture with Blender's magenta of a missing image says so, "
                  "with what to do", code == 0 and any(
                      re.match(r"- \d+(\.\d+)?% bright magenta: Blender's color of an image "
                               r"texture whose file is missing", line) for line in fixes),
                  "\n".join(lines))
        else:
            check("{:s}: {:s}".format(name, wanted), code == 0 and head and
                  any(re.match(wanted, line) if wanted.startswith("^") else
                      line.startswith(wanted) for line in fixes) and
                  head.group(2) == "{:d} to fix".format(len(fixes)), "\n".join(lines))
    check("each broken rule costs score: all under 10, the good one 10",
          scores.pop("good") == 10 and all(s is not None and s < 10 for s in scores.values()),
          str(scores))


def test_lines():
    code, lines = critique(BASE + FRAMED)
    check("lines in order: what to fix, notes, what holds", [l[:2] for l in lines[1:]] ==
          sorted([l[:2] for l in lines[1:]], key=lambda s: {"- ": 0, "~ ": 1, "+ ": 2}[s]),
          "\n".join(lines))
    check("a low key picture with lit subjects is a note, not a fault",
          critique(BASE.replace('world("#9aa3ad", 0.8)', 'world("#000000", 0)') + FRAMED)[1][0]
          .endswith("nothing to fix"), "")
    critique(BASE + FRAMED)
    code, text = cli("look", "out/framed.jpg", "--frame", "12", "--width", "240")
    code, from_file = cli("critique", "out/framed.jpg", "--frame", "12")
    check("critique FILE judges that picture, with the scene for where the subjects are",
          code == 0 and from_file.startswith("composition 10/10 at frame 12 (240x135): "),
          text + from_file)
    code, text = cli("critique", "out/nothing.jpg")
    check("a file that is not there: one line", code == 1 and text == "No file out/nothing.jpg\n",
          text)
    get("bpy.context.scene.camera = None")
    code, text = cli("critique")
    check("no camera: one line that says how to make one",
          code == 1 and text.strip().endswith("RuntimeError: no camera: make one with "
                                              "camera(...)"), text)
    now = get("result = bpy.context.scene.frame_current")
    check("the frame is put back afterwards", now == 1, str(now))
    get(NEW)
    get(BASE + FRAMED + 'render_setup(320, 180, samples=1, engine="CYCLES")\n'
        'bpy.context.scene.cycles.use_denoising = False\n')
    cli("still", "out/grain.png", "--frame", "12")
    code, grainy = cli("imgstats", "out/grain.png")
    get('render_setup(320, 180, samples=32, engine="CYCLES")')
    cli("still", "out/clean.png", "--frame", "12")
    code, clean = cli("imgstats", "out/clean.png")
    noise = [float(re.search(r"noise ([\d.]+)", t).group(1)) if "noise " in t else None
             for t in (grainy, clean)]
    check("imgstats: noise of 1 sample without the denoiser over 0.02, denoised under 0.01",
          None not in noise and noise[0] > 0.02 and noise[1] < 0.01, grainy + clean)
    code, text = cli("critique", "out/grain.png", "--frame", "12")
    check("critique of the grainy picture: a ~ note with the fix, not a fault",
          code == 0 and "~ grainy (noise" in text and "more samples" in text, text)
    code, text = cli("help", "critique")
    check("help critique says what it judges", code == 0 and "critique [FILE]" in text and
          "headroom" in text, text)


def test_background():
    """Hills and a room are where the subjects are, not subjects: frame() and critique fit
    what stands in them."""
    subjects = ('result = sorted(o.name for o in _aif["_subjects"](bpy.context.scene, '
                'bpy.context.evaluated_depsgraph_get()))')
    get(NEW)
    found = get('clear(1)\nterrain(40, 3, seed=2)\n'
                'rock(1.2, loc=(2, 0, 1))\ncamera((0, -15, 3), (0, 0, 1))\n' + subjects)
    check("hills 40 m wide and 3 high are ground, the rock on them the subject",
          found == ["Rock"], str(found))
    found = get('room(width=5, depth=4, height=2.6, name="Hall")\n'
                'bpy.data.objects["Terrain"].hide_render = True\n'
                'bpy.data.objects["Terrain"].hide_viewport = True\n'
                'camera((0, -1.5, 1.6), (0, 1, 1))\n' + subjects)
    check("a room the camera is inside is background too", found == ["Rock"], str(found))
    found = get('clear(1)\nterrain(40, 3, seed=2)\n' + subjects)
    check("hills alone: they are the subject", found == ["Terrain"], str(found))


LIGHT = '''clear(1)
world("#000000", 0)
add("plane", pbr("Floor", "#808080"), "Ground", size=40)
add("cube", pbr("Red", "#c04040"), "Lit", loc=(-1.5, 0, 1))
add("cube", pbr("Blue", "#4040c0"), "Shade", loc=(1.5, 0, 1))
spot = light("SPOT", "Spot", {energy}, loc=(-1.5, -3, 4), target="Lit")
spot.data.spot_size = 0.5
camera((0, -9, 2), (0, 0, 1))
render_setup(320, 180, samples=16, engine="CYCLES")
'''


def test_light():
    """The light on each subject: one the light misses, one it burns out."""
    get(NEW)
    get(LIGHT.format(energy=20000))
    code, text = cli("critique")
    check("a subject in the dark while the rest is lit: named, with a light aimed at it",
          code == 0 and '- Shade is in the dark (' in text and 'target="Shade"' in text and
          "Lit is" not in text, text)
    get('bpy.data.objects["Spot"].data.energy = 300000\n'
        'light("AREA", "Fill", 300, loc=(2, -3, 3), target="Shade")')
    code, text = cli("critique")
    check("one the light burns out: named, how much of it is white",
          code == 0 and "- Lit burns out: " in text and "% of it clipped white" in text and
          "Shade is in the dark" not in text, text)
    get('bpy.data.objects["Spot"].data.energy = 20000')
    code, text = cli("critique")
    check("both lit: nothing about the light on them", code == 0 and "in the dark" not in text
          and "burns out" not in text, text)


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            test_scenes()
            test_lines()
            test_background()
            test_light()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
