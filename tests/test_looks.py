"""Tests for wave 39, the compositor: post(flare=, defocus=), backdrop(), shadow_catcher(),
shot_color() and shot(color=), one chain for all on the effects of Blender 5.3, the scene's node
group of 5.0 to 5.2 and the scene's node tree of 4.x; the checks of them.

    python3 tests/test_looks.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Small Cycles and EEVEE renders, judged by numbers: pixels beside a lamp, how sharp an edge
is near and far, the colors of a photo behind, the darkness of a shadow on it, red against
blue of a shot.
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

# Renders a frame to out/NAME.png and returns its pixels (rows, columns, RGBA).
RENDER = '''
import numpy as np
def shot_px(name, frame=None):
    scene = bpy.context.scene
    if frame is not None:
        scene.frame_set(frame)
    path = os.path.abspath(os.path.join("out", name + ".png"))
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return aif_pixels(path)
'''

# A small bright lamp off the middle before a gray wall.
LAMP = '''
add("plane", pbr("Back", "#808080"), "Back", loc=(0, 3, 0), rot=(90, 0, 0), size=20)
add("sphere", pbr("Lamp", "#ffffff", emission="#ffffff", strength=30), "Lamp", radius=0.06,
    loc=(-1.2, 0, 0.6))
camera((0, -5, 0), (0, 0, 0))
light("SUN", "Sun", 2, rot=(80, 0, 0))
render_setup(160, 90, samples=4, engine="CYCLES")
film(denoise=False)
'''

# A near white cube in focus and a far one, before a dark wall.
DEPTH = '''
add("plane", pbr("Dark", "#101010"), "Back", loc=(0, 30, 0), rot=(90, 0, 0), size=80)
add("cube", flat("White", "#ffffff"), "Near", loc=(-0.6, 0, 0), size=0.5)
add("cube", flat("White", "#ffffff"), "Far", loc=(4, 12, 0), size=1.5)
cam = camera((0, -3, 0), (0, 0, 0))
cam.data.dof.use_dof = False
cam.data.dof.focus_object = bpy.data.objects["Near"]
render_setup(320, 180, samples=4, engine="CYCLES")
film(denoise=False)
'''

# The sharpest step between two pixels side by side in a range of columns.
SHARP = '''
def sharp(px, left, right):
    gray = px[:, left:right, :3].mean(axis=2)
    return round(float(np.abs(np.diff(gray, axis=1)).max()), 3)
'''

# A photo of 400x200, left red, right blue, its first tenth green; a green box on a ground in
# the sun.
PHOTO = '''
w, h = 400, 200
img = np.zeros((h, w, 4), dtype=np.float32)
img[..., 3] = 1
img[:, :w // 2, 0] = 1.0
img[:, w // 2:, 2] = 1.0
img[:, :40, :3] = (0.0, 1.0, 0.0)
im = bpy.data.images.new("photo", w, h, alpha=True)
im.pixels.foreach_set(img.ravel())
im.filepath_raw = os.path.abspath("out/photo.png")
im.file_format = 'PNG'
im.save()
bpy.data.images.remove(im)
add("plane", pbr("Ground", "#808080"), "Ground", size=10)
add("cube", pbr("Box", "#30c030"), "Box", loc=(0, 0, 0.5), size=1)
camera((0, -6, 3), (0, 0, 0.5))
light("SUN", "Sun", 3, rot=(50, 0, -60))
render_setup(320, 180, samples=8, engine="EEVEE")
tone(transform="Standard")
'''


def scene(code, frames=1):
    new_scene(frames)
    get(RENDER + SHARP + code)


def codes(text):
    return [line.split(":")[0] for line in text.splitlines() if line[:2] in ("E ", "W ")]


def test_flare():
    scene(LAMP)
    found = get('a = shot_px("plain")[..., :3]\npost(flare=1)\nb = shot_px("flare")[..., :3]\n'
                'd = np.abs(b - a).mean(axis=2)\n'
                'result = [int((d > 0.03).sum()), round(float(d[-10:, -10:].mean()), 3)]')
    check("post(flare=1): streaks and ghosts round a small bright lamp, the far corner stays",
          isinstance(found, list) and found[0] > 150 and found[1] < 0.02, str(found))
    found = get('tree = post(flare=1, bloom=1)\nresult = [n.label for n in sorted(tree.nodes, '
                'key=lambda n: n.location.x) if n.label.startswith(("Flare", "Bloom")) or '
                '(n.bl_idname == "CompositorNodeGroup" and n.node_tree.name == "Bloom")] '
                'if tree is not None else None')
    check("the flare comes after the bloom, two glare nodes", isinstance(found, list) and
          found[-2:] == ["Flare Ghosts", "Flare Streaks"], str(found))
    get('post(flare=1)')
    code, text = cli("check")
    check("a flare is no bloom: W no-bloom of the lamp still", "W no-bloom" in codes(text),
          text[-300:])
    get('post()')


def test_defocus():
    scene(DEPTH)
    found = get('a = shot_px("sharp")\npost(defocus=1.4)\nb = shot_px("defocus")\n'
                'result = [sharp(a, 200, 320), sharp(b, 200, 320), sharp(a, 0, 160), '
                'sharp(b, 0, 160), bpy.context.view_layer.use_pass_z]')
    check("post(defocus=1.4): the far cube's edge goes soft, the near one in focus stays sharp",
          isinstance(found, list) and found[1] < 0.75 * found[0] and found[3] > 0.85 * found[2]
          and found[4] is True, str(found))
    get('post(defocus=8)')
    found = get('c = shot_px("defocus8")\nresult = sharp(c, 200, 320)')
    check("a larger f-stop blurs less", isinstance(found, float) and found > 0.75 * 0.84,
          str(found))
    get('bpy.data.objects["Camera"].data.dof.use_dof = True')
    code, text = cli("check")
    check("W defocus-twice: the camera blurs by its own depth of field too",
          "W defocus-twice" in codes(text) and "use_dof = False" in text, text[-300:])
    get('bpy.data.objects["Camera"].data.dof.use_dof = False\npost()')
    code, text = cli("run", "--quiet", "-c",
                     "bpy.context.scene.camera = None\npost(defocus=2)")
    check("defocus without a camera: an error that says so", code == 1 and "no camera" in text,
          text.strip()[-150:])


def test_backdrop():
    scene(PHOTO)
    found = get('result = backdrop("out/photo.png")')
    check("backdrop(): one line with the photo's size and fit", isinstance(found, str) and
          "photo.png (400x200)" in found and "cover" in found, str(found))
    found = get('p = shot_px("behind")\nresult = [[round(float(v), 2) for v in p[5, 24, :3]], '
                '[round(float(v), 2) for v in p[5, -5, :3]], [round(float(v), 2) for v in '
                'p[90, 160, :3]], round(float(p[..., 3].min()), 2), '
                'int((p[5, :, 1] > 0.5).sum())]')
    check("the photo fills the picture behind the box: red left, blue right, the box green, "
          "no pixel transparent", isinstance(found, list) and found[0] == [1.0, 0.0, 0.0] and
          found[1] == [0.0, 0.0, 1.0] and found[2][1] > found[2][0] + 0.2 and found[3] == 1.0,
          str(found))
    check("cover: the 2:1 photo cut at its sides, 16 of its 36 green columns left",
          isinstance(found, list) and 13 <= found[4] <= 19, str(found))
    code, text = cli("check")
    check("no W transparent with a photo behind: the picture is whole",
          "W transparent" not in codes(text), text[-300:])
    found = get('result = shadow_catcher("Ground")')
    check("shadow_catcher(): the ground catches, Cycles now (EEVEE has none), said in its line",
          isinstance(found, str) and "Ground catches the shadows" in found and
          "Cycles now" in found and get('result = bpy.context.scene.render.engine') == "CYCLES",
          str(found))
    found = get('p = shot_px("shadow")\nright = p[:, 160:, :3]\n'
                'result = [int(((right[..., 2] < 0.6) & (right[..., 0] < 0.3)).sum()), '
                '[round(float(v), 2) for v in p[5, -5, :3]]]')
    check("the box's shadow darkens the photo beside it, the photo far from it as it was",
          isinstance(found, list) and found[0] > 300 and found[1] == [0.0, 0.0, 1.0], str(found))
    get('render_setup(320, 180, samples=8, engine="EEVEE")')
    code, text = cli("check")
    check("W catcher-engine: a shadow catcher outside Cycles renders as it is",
          "W catcher-engine" in codes(text) and "Ground" in text, text[-300:])
    get('bpy.context.scene.render.engine = "CYCLES"')
    found = get('backdrop("out/photo.png", fit="stretch")\np = shot_px("fit")\n'
                'result = int((p[5, :, 1] > 0.5).sum())')
    check('fit="stretch": all of the photo, its green tenth 32 columns wide',
          isinstance(found, int) and 29 <= found <= 35, str(found))
    found = get('flat("Ground", "#808080")\nresult = shadow_catcher("Ground")')
    check("a catcher whose material takes no light: its line says so", isinstance(found, str)
          and "takes no light" in found, str(found))
    os.rename(os.path.join("out", "photo.png"), os.path.join("out", "photo2.png"))
    code, text = cli("check")
    check("E backdrop-missing: the photo is gone", code == 1 and
          "E backdrop-missing" in codes(text), text[-300:])
    os.rename(os.path.join("out", "photo2.png"), os.path.join("out", "photo.png"))
    found = get('result = [backdrop(), bpy.context.scene.render.film_transparent, '
                'shadow_catcher(), bpy.context.scene.render.film_transparent, '
                '"aif_backdrop" in bpy.context.scene]')
    check("backdrop() and shadow_catcher() with nothing: off, the film opaque as before",
          found == ["no backdrop", True, "no shadow catcher (Ground renders again)", False,
                    False], str(found))
    found = get('result = [len(list(bpy.context.scene.compositor_effects)) '
                'if hasattr(bpy.context.scene, "compositor_effects") else '
                'int(bpy.context.scene.compositing_node_group is not None) '
                'if hasattr(bpy.context.scene, "compositing_node_group") else '
                'len([n for n in bpy.context.scene.node_tree.nodes '
                'if n.name.startswith("AI Post")])]')
    check("nothing left in the compositor", found == [0], str(found))
    code, text = cli("run", "--quiet", "-c", 'backdrop("out/nothing.png")')
    check("a photo that is not there: an error", code == 1 and "no file" in text,
          text.strip()[-100:])


def test_shot_color():
    scene(PHOTO.replace("#30c030", "#c0c0c0"), 24)
    get('backdrop()\nrender_setup(160, 90, samples=4, engine="EEVEE")')
    found = get('result = [shot_color(1, "warm"), shot_color(13, "cool", exposure=-0.5)]')
    check("shot_color(): the grades kept, each from its frame", isinstance(found, list) and
          found[1] == [[1, 0.0, 1.05, 0.5], [13, -0.5, 0.95, -0.5]], str(found))
    found = get('def rgb(p):\n    return [round(float(p[..., i].mean()), 3) for i in range(3)]\n'
                'result = [rgb(shot_px("warm", 5)), rgb(shot_px("cool", 18))]')
    check("frame 5 warm (red over blue), frame 18 cool and darker (blue over red)",
          isinstance(found, list) and found[0][0] > found[0][2] + 0.03 and
          found[1][2] > found[1][0] + 0.03 and sum(found[1]) < sum(found[0]), str(found))
    found = get('shot_color()\nresult = rgb(shot_px("plain", 5))')
    check("shot_color(): none left, the picture gray again", isinstance(found, list) and
          max(found) - min(found) < 0.01, str(found))
    get('pbr("Box", "#c04040")')
    get('shot_list([{"name": "A", "for": 12, "subject": "Box"}, {"name": "B", "for": 12, '
        '"subject": "Box", "from": "three-quarter", "color": "noir"}])')
    found = get('result = [rgb(shot_px("a", 6)), rgb(shot_px("b", 18)), '
                'list(bpy.context.scene["aif_shot_color"][0])]')
    check("shot_list color: noir makes shot B gray, shot A keeps its colors",
          isinstance(found, list) and max(found[1]) - min(found[1]) < 0.01 and
          max(found[0]) - min(found[0]) > 0.02 and found[2][0] == 13, str(found))
    found = get('result = shot_color("B", exposure=1)')
    check("shot_color by a shot's name, numbers alone: over neutral", isinstance(found, list) and
          found == [[13, 1.0, 1.0, 0.0]], str(found))
    code, text = cli("run", "--quiet", "-c", 'shot_color(1, "sepia")')
    check("a look there is not: an error with the looks there are", code == 1 and
          "golden" in text and "noir" in text, text.strip()[-150:])
    code, text = cli("run", "--quiet", "-c", 'shot_color("Z", "warm")')
    check("a shot there is not: an error with the shots there are", code == 1 and
          "no shot Z" in text and "A, B" in text, text.strip()[-150:])
    get('shot_color()')


def test_help():
    code, text = cli("help", "compositing")
    check("help compositing: post with flare and defocus, backdrop, shadow_catcher, shot_color",
          code == 0 and all(name in text for name in (
              "flare=0", "defocus=0", "backdrop(", "shadow_catcher(", "shot_color(")), text[:200])
    code, text = cli("help", "shot")
    check("help shot: color=", code == 0 and "color=None" in text, text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        lines, reader = collect(process)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            test_flare()
            test_defocus()
            test_backdrop()
            test_shot_color()
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
