"""Tests for wave 38, delivery: social(), camera_360(), stereo(), passes() into a multilayer EXR
and exr_channels(), product_sheet(), watermark(), video --prores, thumbnail, grade (3D LUTs),
tone(), inbetween (frames between by motion), check --loop; a still in EXR leaves the PNG frames
8-bit, a 16-bit PNG is read as stored.

    python3 tests/test_delivery.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: sizes of files, pixels where the sky, the ground, a mark, a title stand,
the channels in the head of an EXR, colors through a LUT, how near frames made in between come
to frames rendered there, what check says of a loop.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402
from test_shots import failed  # noqa: E402

# A red ball rolls from left to right over 24 frames at 12 a second.
SCENE = '''
world("#3a3a3a", 1)
add("plane", pbr("Ground", "#808080"), "Ground", size=20)
ball = add("sphere", pbr("Ball", "#d03030"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-2, 0, 1))
key(ball, 24, location=(2, 0, 1))
camera((0, -9, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(160, 90, samples=2, engine="CYCLES")
# The frames clean as before render_setup took the FAST prefilter: at 2 samples its grain is
# as large as the motion inbetween follows, and its check compares pixels.
film(denoise="accurate")
bpy.context.scene.render.fps = 12
'''

MEAN = '''
import numpy as np
def mean(path, rows=(0, 1), cols=(0, 1)):
    px = aif_pixels(os.path.abspath(path))[:, :, :3]
    h, w = px.shape[:2]
    part = px[int(rows[0] * h):max(int(rows[0] * h) + 1, int(rows[1] * h)),
              int(cols[0] * w):max(int(cols[0] * w) + 1, int(cols[1] * w))]
    return [round(float(v), 3) for v in part.reshape(-1, 3).mean(axis=0)]
'''

# A LUT of 2 points a side that swaps red and blue.
SWAP = "TITLE \"swap\"\nLUT_3D_SIZE 2\n" + "".join(
    "{:d} {:d} {:d}\n".format(b, g, r) for b in (0, 1) for g in (0, 1) for r in (0, 1))


def probe(path):
    """The first video stream of a file by ffprobe, None without it."""
    if not shutil.which("ffprobe"):
        return None
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path],
                         capture_output=True, text=True).stdout
    return next((s for s in json.loads(out or "{}").get("streams", [])
                 if s.get("codec_type") == "video"), {})


def png_depth(path):
    with open(path, "rb") as fh:
        return fh.read(25)[24]


def test_formats():
    new_scene(24)
    get(SCENE)
    found = get('''
from bpy_extras.object_utils import world_to_camera_view
size = social("reel")
scene = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()
ball = bpy.data.objects["Ball"].evaluated_get(dg)
seen = [world_to_camera_view(scene, scene.camera, ball.matrix_world @ Vector(c))
        for c in ball.bound_box]
inside = all(0 <= p.x <= 1 and 0 <= p.y <= 1 for p in seen)
result = [size, scene.render.resolution_x, scene.render.resolution_y, inside,
          social("youtube"), social("4:5")]''')
    check("social: reel 1080x1920, the ball framed again inside; youtube; 4:5 of the width",
          found == [[1080, 1920], 1080, 1920, True, [1920, 1080], [1920, 2400]], str(found))
    passed, text = failed('social("cinemascope")', "youtube short reel")
    check("social of a place there is none: one line with those there are", passed, text)
    get('render_setup(160, 90, samples=2, engine="CYCLES")\n'
        'camera((0, -9, 3), (0, 0, 1))')
    found = get('''
cam = camera_360()
scene = bpy.context.scene
result = [cam.data.type, cam.data.panorama_type, scene.render.engine,
          scene.render.resolution_x, scene.render.resolution_y,
          [round(math.degrees(a)) for a in cam.rotation_euler[:2]]]''')
    check("camera_360: equirectangular, Cycles, 2:1, level with the horizon", found == [
        "PANO", "EQUIRECTANGULAR", "CYCLES", 160, 80, [90, 0]], str(found))
    code, text = cli("still", "out/pano.png")
    found = get(MEAN + 'result = [mean("out/pano.png", (0, 0.1)), mean("out/pano.png", (0.9, 1))]')
    check("the 360 picture: the sky at the top, the ground at the bottom", code == 0 and
          text.strip() == "out/pano.png 160x80" and isinstance(found, list) and
          max(found[0]) < 0.4 and min(found[1]) > max(found[0]) + 0.1, "{} {}".format(
              text.strip(), found))
    found = get('cam = camera_360(None)\nresult = [cam.data.type, '
                'bpy.context.scene.render.resolution_y]')
    check("camera_360(None): a lens again", found == ["PERSP", 80], str(found))
    get('bpy.context.scene.render.resolution_y = 90\ncamera((0, -9, 3), (0, 0, 1))')
    found = get('result = stereo("side", eyes=0.2, focus=3)')
    code, text = cli("still", "out/stereo.png")
    pair = get(MEAN + '''
px = aif_pixels(os.path.abspath("out/stereo.png"))[:, :, :3]
def middle(half):
    red = np.argwhere(half[..., 0] > half[..., 1] + 0.2)
    return float(red[:, 1].mean()) if len(red) else -1.0
result = [round(middle(px[:, :160]), 1), round(middle(px[:, 160:]), 1)]''')
    check("stereo side: one file twice as wide, a picture for each eye; the ball, behind the "
          "focus, stands apart in them", found == [320, 90] and
          text.strip() == "out/stereo.png 320x90" and isinstance(pair, list) and
          min(pair) > 0 and abs(pair[0] - pair[1]) > 2, "{} {} {}".format(
              found, text.strip(), pair))
    found = get('result = [stereo("over"), stereo("anaglyph"), stereo(None), '
                'bpy.context.scene.render.use_multiview]')
    check("stereo over: twice as high; anaglyph: one; None: one picture again",
          found == [[160, 180], [160, 90], [160, 90], False], str(found))


def test_passes():
    found = get('result = passes("depth", "normal", "cryptomatte")')
    check("passes: the names that are on", found == ["depth", "normal", "cryptomatte"],
          str(found))
    code, text = cli("still", "out/passes.exr")
    channels = get('result = exr_channels(os.path.abspath("out/passes.exr"))')
    check("still FILE.exr with passes: one multilayer EXR with depth, normal and cryptomatte",
          code == 0 and isinstance(channels, list) and "ViewLayer.Depth.Z" in channels and
          "ViewLayer.Normal.X" in channels and "ViewLayer.Combined.R" in channels and
          any("CryptoObject" in name for name in channels), str(channels)[:300])
    get("passes(clear=True)")
    cli("still", "out/plain.exr")
    channels = get('result = exr_channels(os.path.abspath("out/plain.exr"))')
    check("passes(clear=True): an EXR of the picture alone", channels in (
        ["B", "G", "R"], ["A", "B", "G", "R"]), str(channels))
    cli("render", "out/after", "--end", "2")
    check("after an EXR the frames are 8-bit PNG again", png_depth("out/after/0001.png") == 8,
          str(png_depth("out/after/0001.png")))
    found = get(MEAN + '''
image = bpy.data.images.new("deep", 4, 4, float_buffer=True)
image.pixels.foreach_set(np.full(64, 0.5, dtype=np.float32))
image.filepath_raw = os.path.abspath("out/deep.png")
image.file_format = 'PNG'
bpy.context.scene.render.image_settings.color_depth = '16'
image.save_render(os.path.abspath("out/deep.png"))
bpy.context.scene.render.image_settings.color_depth = '8'
bpy.data.images.remove(image)
result = mean("out/deep.png")''')
    check("a 16-bit PNG is read as stored, not made linear", isinstance(found, list) and
          png_depth("out/deep.png") == 16 and all(0.6 < v < 0.8 for v in found), str(found))
    passed, text = failed('passes("depthh")', "depth mist normal")
    check("a pass there is none of: one line with those there are", passed, text)
    passed, text = failed('exr_channels(os.path.abspath("out/after/0001.png"))', "no EXR file")
    check("exr_channels of a picture that is no EXR: one line", passed, text)


def test_product_sheet():
    found = get(MEAN + '''
size = product_sheet("Ball", "out/product.png", views=("front", "top"), size=96, title="Ball")
px = aif_pixels(os.path.abspath("out/product.png"))[:, :, :3]
cells = [px[19 + 48, 6 + 48], px[19 + 48, 108 + 48]]
corners = [px[19 + 2, 6 + 2], px[19 + 93, 108 + 93]]
title = float(px[2:17, 60:150].min())
result = [size, [[round(float(v), 2) for v in c] for c in cells],
          [round(float(c.min()), 2) for c in corners], round(title, 2),
          "Sheet" in bpy.data.objects]''')
    ok = isinstance(found, list)
    check("product_sheet: two views side by side, a title band over them", ok and
          found[0] == [210, 130], str(found))
    check("each view: the ball red in its middle, the ground left out (white corners), "
          "a dark title on white", ok and all(c[0] > c[1] + 0.2 for c in found[1]) and
          min(found[2]) > 0.95 and found[3] < 0.5 and found[4] is False, str(found))
    passed, text = failed('product_sheet("Ball", "out/p.png", views=("side",))', "views are")
    check("a view there is none of: one line", passed, text)


def test_video():
    cli("render", "out/frames")
    found = get('watermark("DRAFT", corner="top right", size=0.12, opacity=1.0)\n'
                'result = titles()')
    check("watermark: a mark over the whole film", found == ["watermark, all frames: DRAFT"],
          str(found))
    code, text = cli("video", "out/frames", "out/mark.mp4")
    found = get(MEAN + '''
import tempfile
with tempfile.TemporaryDirectory() as folder:
    paths, length = _aif["_video_stills"](os.path.abspath("out/mark.mp4"), [8], folder)
    frame = aif_pixels(paths[0])[:, :, :3]
source = aif_pixels(os.path.abspath("out/frames/0008.png"))[:, :, :3]
result = [round(float(frame[:20, 100:].max() - source[:20, 100:].max()), 2),
          round(float(np.abs(frame[30:, :100] - source[30:, :100]).mean()), 3)]''')
    check("video: the mark light in the top right corner, the rest the frame", code == 0 and
          isinstance(found, list) and found[0] > 0.2 and found[1] < 0.02, str(found))
    code, text = cli("check", "out/frames", "--video", "out/mark.mp4")
    check("check --video: a watermark is no other picture", code == 0 and not text.strip(),
          text.strip())
    found = get(MEAN + '''
logo = np.zeros((32, 64, 4), dtype=np.float32)
logo[..., 0] = 1.0
logo[..., 3] = 1.0
aif_save_image(logo, os.path.abspath("logo.png"))
watermark(image="logo.png", corner="bottom left", size=0.3, opacity=1.0)
_aif["aif_encode"](os.path.abspath("out/frames"), os.path.abspath("out/logo.mp4"))
import tempfile
with tempfile.TemporaryDirectory() as folder:
    paths, length = _aif["_video_stills"](os.path.abspath("out/logo.mp4"), [8], folder)
    frame = aif_pixels(paths[0])[:, :, :3]
corner = frame[90 - 8:90 - 4, 4:40].reshape(-1, 3).mean(axis=0)
away = frame[90 - 8:90 - 4, 120:156].reshape(-1, 3).mean(axis=0)
watermark()
result = [[round(float(v), 2) for v in corner], [round(float(v), 2) for v in away],
          titles()]''')
    check("watermark(image=): the logo red in the bottom left corner; watermark(): none",
          isinstance(found, list) and found[0][0] > 0.8 and found[0][1] < 0.2 and
          found[1][0] < found[0][0] - 0.3 and found[2] == [], str(found))
    passed, text = failed('watermark("x", corner="middle")', "corner is")
    check("a corner there is none of: one line", passed, text)
    prores = get("result = 'PRORES' in [i.identifier for i in "
                 "_aif['_ffmpeg_codecs'](bpy.context.scene)]")
    code, text = cli("video", "out/frames", "out/pro.mov", "--prores")
    if prores:
        info = probe("out/pro.mov")
        check("video --prores: ProRes 422 HQ in a .mov", code == 0 and (
            info is None or (info.get("codec_name") == "prores" and
                             info.get("profile") == "HQ")), "{} {}".format(text.strip(), info))
    else:
        check("video --prores where there is no ProRes (before 4.5): one line, the way out",
              code == 1 and "no ProRes" in text, text.strip()[-160:])
    code, text = cli("video", "out/frames", "out/pro.mp4", "--prores")
    check("--prores into an .mp4: one line, it makes a .mov", code == 1 and ".mov" in text,
          text.strip()[-120:])


def test_thumbnail():
    code, text = cli("thumbnail", "out/frames", "out/thumb.jpg", "--title", "Red Ball")
    found = get(MEAN + '''
px = aif_pixels(os.path.abspath("out/thumb.jpg"))[:, :, :3]
result = [list(px.shape[:2]), round(float(px[620:700, 80:300].max()), 2),
          round(float(px[300:400, 600:700].mean()), 2)]''')
    check("thumbnail: 1280x720, the title light at the bottom left", code == 0 and
          text.strip().startswith("out/thumb.jpg 1280x720, frame ") and
          isinstance(found, list) and found[0] == [720, 1280] and found[1] > 0.8,
          "{} {}".format(text.strip(), found))
    get('title_card("Start", start=1, length=8)')
    cli("video", "out/frames", "out/titled.mp4")
    code, text = cli("thumbnail", "out/titled.mp4", "out/t2.jpg", "--size", "320x320")
    number = int(text.strip().rsplit(" ", 1)[-1]) if code == 0 else 0
    check("thumbnail of a video: not a frame of the title card; --size square", code == 0 and
          number > 8 and text.strip().startswith("out/t2.jpg 320x320"), text.strip())
    get("titles(clear=True)")
    code, text = cli("thumbnail", "out/frames", "out/t3.jpg", "--frame", "5")
    check("thumbnail --frame N: that frame", code == 0 and text.strip().endswith("frame 5"),
          text.strip())
    code, text = cli("thumbnail", "out/frames", "out/t4.jpg", "--size", "big")
    check("--size that is no WIDTHxHEIGHT: one line", code == 1 and "WIDTHxHEIGHT" in text,
          text.strip())


def test_grade_tone():
    with open("swap.cube", "w") as fh:
        fh.write(SWAP)
    code, text = cli("grade", "out/frames/0008.png", "out/swap.png", "--lut", "swap.cube")
    found = get(MEAN + '''
a = aif_pixels(os.path.abspath("out/frames/0008.png"))
b = aif_pixels(os.path.abspath("out/swap.png"))
result = [round(float(np.abs(a[..., 0] - b[..., 2]).max()), 3),
          round(float(np.abs(a[..., 2] - b[..., 0]).max()), 3)]''')
    check("grade of a picture through a LUT that swaps red and blue: swapped", code == 0 and
          text.strip() == "out/swap.png: 1 picture graded" and found == [0.0, 0.0],
          "{} {}".format(text.strip(), found))
    code, text = cli("grade", "out/frames", "out/graded", "--lut", "swap.cube", "--strength",
                     "0.5")
    found = get(MEAN + '''
a = aif_pixels(os.path.abspath("out/frames/0008.png"))
c = aif_pixels(os.path.abspath("out/graded/0008.png"))
result = round(float(np.abs(c[..., 0] - (a[..., 0] + a[..., 2]) / 2).max()), 3)''')
    check("grade of the frames at strength 0.5: half way", code == 0 and
          text.strip() == "out/graded: 24 pictures graded" and isinstance(found, float) and
          found < 0.01, "{} {}".format(text.strip(), found))
    with open("flat.cube", "w") as fh:
        fh.write("LUT_1D_SIZE 2\n0 0 0\n1 1 1\n")
    code, text = cli("grade", "out/frames", "out/bad", "--lut", "flat.cube")
    check("a 1D LUT: one line", code == 1 and "1D LUT" in text, text.strip()[-120:])
    found = get('result = [tone("punchy"), tone("high contrast"), tone("none", "standard", '
                'exposure=0.5), bpy.context.scene.view_settings.exposure]')
    check("tone: AgX looks by their short names, Standard, exposure in stops", found == [
        ["AgX", "AgX - Punchy"], ["AgX", "AgX - High Contrast"], ["Standard", "None"], 0.5],
        str(found))
    passed, text = failed('tone("glow")', "punchy")
    check("a look there is none of: one line with those there are", passed, text)
    get('tone("none", "standard", exposure=0)')


def test_inbetween():
    os.makedirs("out/odd")
    for number in range(1, 13):
        shutil.copy("out/frames/{:04d}.png".format(2 * number - 1),
                    "out/odd/{:04d}.png".format(number))
    code, text = cli("inbetween", "out/odd", "out/tween")
    check("inbetween: twice the frames less one, at twice the frames a second", code == 0 and
          text.strip().startswith("23 frames in out/tween at 24 a second"), text.strip())
    found = get(MEAN + '''
made, fade = [], []
for n in range(2, 24, 2):
    real = aif_pixels(os.path.abspath("out/frames/%04d.png" % n))[:, :, :3]
    tween = aif_pixels(os.path.abspath("out/tween/%04d.png" % n))[:, :, :3]
    a = aif_pixels(os.path.abspath("out/frames/%04d.png" % (n - 1)))[:, :, :3]
    b = aif_pixels(os.path.abspath("out/frames/%04d.png" % (n + 1)))[:, :, :3]
    made.append(float(np.abs(tween - real).mean()))
    fade.append(float(np.abs((a + b) / 2 - real).mean()))
result = [round(sum(made), 4), round(sum(fade), 4)]''')
    check("the frames between come nearer to the rendered ones than a cross-fade, by half",
          isinstance(found, list) and found[0] < 0.5 * found[1], str(found))
    code, text = cli("video", "out/tween", "out/tween.mp4")
    info = probe("out/tween.mp4")
    check("video of them: all 23, at 24 a second", code == 0 and
          text.strip() == "out/tween.mp4, 23 frames" and (
              info is None or info.get("r_frame_rate") == "24/1"), "{} {}".format(
                  text.strip(), info and info.get("r_frame_rate")))
    code, text = cli("inbetween", "out/odd", "out/x", "--factor", "1")
    check("--factor 1: one line", code == 1 and "factor is 2 to 8" in text, text.strip()[-80:])


def test_loop():
    code, text = cli("check", "out/frames", "--loop")
    check("check --loop of a ball that goes from left to right: W loop-jump",
          "W loop-jump" in text and "from frame 24 back to 1" in text, text.strip())
    get('ball = bpy.data.objects["Ball"]\n'
        'ball.animation_data_clear()\n'
        'key(ball, 1, location=(-2, 0, 1))\nkey(ball, 13, location=(2, 0, 1))\n'
        'key(ball, 25, location=(-2, 0, 1))')
    cli("render", "out/round")
    code, text = cli("check", "out/round", "--loop")
    check("a ball that goes there and back, frame 25 as frame 1: nothing about the loop",
          "loop-" not in text, text.strip())
    get('bpy.context.scene.frame_end = 25')
    cli("render", "out/round", "--start", "25", "--end", "25")
    code, text = cli("check", "out/round", "--loop")
    check("frame 25 rendered too, the first again: W loop-double", "W loop-double" in text,
          text.strip())
    get('bpy.context.scene.frame_end = 24')
    code, text = cli("check", "--loop")
    check("check --loop without frames: one line", code == 1 and "check DIR --loop" in text,
          text.strip())


def test_help():
    code, text = cli("help", "output")
    check("help output: video --prores, still, sheet, thumbnail, inbetween, watermark",
          code == 0 and all(name in text for name in (
              "--prores", "still FILE", "sheet DIR", "thumbnail SRC", "inbetween DIR",
              "watermark(")), text[:200])
    code, text = cli("help", "formats")
    check("help formats: social, camera_360, stereo, passes, exr_channels, product_sheet",
          code == 0 and all(name + "(" in text for name in (
              "social", "camera_360", "stereo", "passes", "exr_channels", "product_sheet")),
          text[:200])
    code, text = cli("help", "check")
    check("help check: --loop", code == 0 and "--loop" in text, text[-300:])
    code, text = cli("help", "compositing")
    check("help compositing: tone and grade", code == 0 and "tone(" in text and
          "grade SRC" in text, text[-300:])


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
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            test_formats()
            test_passes()
            new_scene(24)
            get(SCENE)
            test_product_sheet()
            if get("result = bpy.app.build_options.codec_ffmpeg"):
                test_video()
            else:
                cli("render", "out/frames")
            test_thumbnail()
            test_grade_tone()
            test_inbetween()
            test_loop()
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
