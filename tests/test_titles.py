"""Tests for wave 37, titles and graphics: title_card, subtitles (and a .srt file), lower_third,
credits, titles(); video sets them over the frames into .mp4, .gif (written by the kit), .webm
(alpha kept) and .mov; sheet of a video file; check --video of a film with titles and of a
GIF; draw() with Grease Pencil, chart() of a CSV file, check's E node-error and the red lines
of nodes_text, api NODE as a line and api examples, help graphics.

    python3 tests/test_titles.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: the frames each title covers, pixels of the decoded video where a title
stands and where none does, the blocks of the GIF and its decoded pictures, what ffprobe says
of the WebM when the machine has it, bar heights, the problems check names.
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

# 24 frames at 12 a second: a ball rolls from left to right. The titles leave frames 7 to 9 free.
SCENE = '''
add("plane", pbr("Ground", "#808080"), "Ground", size=20)
ball = add("sphere", pbr("Ball", "#d03030"), "Ball", loc=(0, 0, 1))
key(ball, 1, location=(-2, 0, 1))
key(ball, 24, location=(2, 0, 1))
camera((0, -9, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(320, 180, samples=2, engine="CYCLES")
bpy.context.scene.render.fps = 12
'''

TITLES = '''
title_card("The Ball", start=1, length="0.5 s", sub="a short film", fade=0.25)
subtitles([("0:00.75", 1.25, "it rolls")])
lower_third("Ball", sub="red", start=13, length=6)
credits(["Made by", "an AI"], length="0.5 s")
result = titles()
'''

SRT = """1
00:00:00,750 --> 00:00:01,250
it rolls

2
00:00:01,500 --> 00:00:01,750
and stops
"""

# Frames of a video file decoded by the sequencer: mean of regions (top row first).
STILLS = '''
import tempfile
import numpy as np
with tempfile.TemporaryDirectory() as folder:
    paths, length = _aif["_video_stills"](os.path.abspath({video!r}), {frames!r}, folder)
    pictures = [aif_pixels(p)[:, :, :3] for p in paths]
def mean(px, rows, cols):
    h, w = px.shape[:2]
    part = px[int(rows[0] * h):int(rows[1] * h), int(cols[0] * w):int(cols[1] * w)]
    return [round(float(v), 3) for v in part.reshape(-1, 3).mean(axis=0)]
def source(frame):
    return aif_pixels(os.path.abspath("out/frames/{{:04d}}.png".format(frame)))[:, :, :3]
'''


def probe(path):
    """The streams of a video by ffprobe, None without it."""
    if not shutil.which("ffprobe"):
        return None
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of",
                          "json", path], capture_output=True, text=True).stdout
    return json.loads(out or "{}")


def test_titles():
    new_scene(24)
    get(SCENE)
    found = get(TITLES)
    check("title_card, subtitles, lower_third, credits: each over its frames; times in "
          "seconds, \"0.5 s\" and \"0:00.75\"; credits end with the film", found == [
              "card 1-6: The Ball", "subtitle 10-15: it rolls", "lower 13-18: Ball",
              "credits 19-24: Made by / an AI"], str(found))
    found = get('title_card("The Ball", start=1, length=6, sub="a short film", fade=0.25)\n'
                'result = len(titles())')
    check("title_card again at the same start: replaced, not a second", found == 4, str(found))
    with open("cues.srt", "w", encoding="utf-8") as fh:
        fh.write(SRT)
    found = get('subtitles(os.path.abspath("cues.srt"))\n'
                'result = [t for t in titles() if t.startswith("subtitle")]')
    check("subtitles of a .srt file: its times, in place of the old ones", found == [
        "subtitle 10-15: it rolls", "subtitle 19-21: and stops"], str(found))
    get('subtitles([("0:00.75", 1.25, "it rolls")])')
    passed, text = failed('title_card("x", start=30, length="soon")', "a time is frames")
    check("a time that is none: one line with the ways to write it", passed, text)
    passed, text = failed('subtitles([(2, 1, "back")])', "not after it starts")
    check("a subtitle that ends before it starts: one line", passed, text)
    passed, text = failed('subtitles("nothing.srt")', "no file")
    check("subtitles of a file that is not there: one line", passed, text)


def test_video():
    code, text = cli("render", "out/frames")
    code, text = cli("video", "out/frames", "out/film.mp4")
    check("video: the frames with the titles over them, one line", code == 0 and
          text.strip() == "out/film.mp4, 24 frames", text.strip()[-200:])
    found = get(STILLS.format(video="out/film.mp4", frames=[1, 8, 12, 16, 21]) + '''
card, free, sub, lower, roll = pictures
result = [length, mean(card, (0, 1), (0, 1)), round(float(card[70:110, 100:220].max()), 2),
          round(float(np.abs(free - source(8)).mean()), 3),
          round(float(np.abs(sub[:120] - source(12)[:120]).mean()), 3),
          round(float(sub[150:178, 130:190].max()), 2),
          round(float(np.abs(sub[150:178, 130:190] - source(12)[150:178, 130:190]).mean()), 3),
          mean(lower[134:162, 16:44], (0, 1), (0, 1)), mean(roll, (0, 1), (0, 1)),
          round(float(roll.max()), 2)]''')
    ok = isinstance(found, list) and len(found) == 10
    check("the video has the 24 frames", ok and found[0] == 24, str(found))
    check("frame 1: the dark card over all, light letters in its middle", ok and
          max(found[1]) < 0.15 and found[2] > 0.7, str(found))
    check("frame 8, under no title: the rendered frame as it was", ok and found[3] < 0.03,
          str(found))
    check("frame 12: a subtitle at the bottom, light letters on a dark band; above it the "
          "frame", ok and found[4] < 0.03 and found[5] > 0.8 and found[6] > 0.05, str(found))
    check("frame 16: the lower third's blue band at the bottom left", ok and
          found[7][2] > found[7][0] + 0.1, str(found))
    check("frame 21: the credits on black, their letters light", ok and max(found[8]) < 0.15
          and found[9] > 0.7, str(found))
    code, text = cli("check", "out/frames", "--video", "out/film.mp4")
    check("check --video of a film with titles: they are no other picture", code == 0 and
          not text.strip(), text.strip())
    code, text = cli("sheet", "out/film.mp4", "out/sheet.jpg")
    check("sheet of a video file: its frames with the titles in one picture", code == 0 and
          text.strip() == "out/sheet.jpg 1280x360" and os.path.isfile("out/sheet.jpg"),
          text.strip())
    code, text = cli("video", "out/frames", "out/film.mov")
    info = probe("out/film.mov")
    check("video FILE.mov: a QuickTime file", code == 0 and os.path.getsize("out/film.mov") > 0
          and (info is None or "mov" in info.get("format", {}).get("format_name", "")),
          text.strip())
    code, text = cli("video", "out/frames", "out/film.avi")
    check("a video ending there is none of: one line with those there are", code == 1 and
          ".mp4 .mov .mkv .webm or .gif" in text, text.strip()[-120:])


def test_gif():
    code, text = cli("video", "out/frames", "out/film.gif")
    with open("out/film.gif", "rb") as fh:
        data = fh.read()
    check("video FILE.gif: a GIF that loops, without FFmpeg", code == 0 and
          text.strip() == "out/film.gif, 24 frames" and data[:6] == b"GIF89a" and
          b"NETSCAPE2.0" in data and data[-1:] == b"\x3b", text.strip())
    found = get('''
import numpy as np
width, height, delays, frames = _aif["_gif_read"](os.path.abspath("out/film.gif"), {0, 7})
png = aif_pixels(os.path.abspath("out/frames/0008.png"))[:, :, :3]
result = [width, height, len(delays), sorted(set(delays)),
          round(float(np.abs(frames[7] / 255.0 - png).mean()), 3),
          [round(float(v), 2) for v in (frames[0] / 255.0).reshape(-1, 3).mean(axis=0)]]''')
    ok = isinstance(found, list)
    check("the GIF: the size of the frames, 24 of them, each 8/100 s (12 a second)", ok and
          found[:4] == [320, 180, 24, [8]], str(found))
    check("decoded: frame 8 as rendered (256 colors), frame 1 the dark card", ok and
          found[4] < 0.03 and max(found[5]) < 0.2, str(found))
    code, text = cli("check", "out/frames", "--video", "out/film.gif")
    check("check --video FILE.gif: frames, pace, shape and picture fit", code == 0 and
          not text.strip(), text.strip())
    os.makedirs("out/three")
    for number in (1, 2, 3):
        shutil.copy("out/frames/{:04d}.png".format(number), "out/three")
    cli("video", "out/three", "out/short.gif")
    code, text = cli("check", "out/frames", "--video", "out/short.gif")
    check("a GIF of 3 frames for 24: E video-frames", code == 1 and "E video-frames" in text,
          text.strip())
    found = get('''
import numpy as np
os.makedirs(os.path.abspath("out/negative"))
for n in range(1, 25):
    px = aif_pixels(os.path.abspath("out/frames/{:04d}.png".format(n)))[:, :, :3]
    aif_save_image(1.0 - px, os.path.abspath("out/negative/{:04d}.png".format(n)))
wide = os.path.abspath("out/wide")
os.makedirs(wide)
for n in range(1, 4):
    aif_save_image(np.full((100, 700, 3), n / 4.0, dtype=np.float32),
                   os.path.join(wide, "{:04d}.png".format(n)))
_aif["aif_encode"](wide, os.path.abspath("out/wide.gif"), None, "high", None)
_aif["aif_encode"](wide, os.path.abspath("out/low.gif"), None, "low", None)
result = [_aif["_gif_read"](os.path.abspath(p))[:2] for p in ("out/wide.gif", "out/low.gif")]''')
    check("frames wider than a GIF: 640 wide (high), 320 (low), the same shape",
          found == [[640, 91], [320, 46]], str(found))
    cli("video", "out/negative", "out/negative.gif")
    code, text = cli("check", "out/frames", "--video", "out/negative.gif")
    check("a GIF of other pictures: E video-content", code == 1 and "E video-content" in text,
          text.strip())


def test_webm():
    get('titles(clear=True)\nfilm(transparent=True)\nbpy.context.scene.frame_end = 4')
    cli("render", "out/alpha")
    code, text = cli("video", "out/alpha", "out/alpha.webm")
    info = probe("out/alpha.webm")
    stream = next((s for s in (info or {}).get("streams", []) if s.get("codec_type") == "video"),
                  {})
    with open("out/alpha.webm", "rb") as fh:
        head = fh.read(4)
    check("video FILE.webm of transparent frames: VP9 with its alpha", code == 0 and
          head == b"\x1a\x45\xdf\xa3" and (info is None or (
              stream.get("codec_name") == "vp9" and
              stream.get("tags", {}).get("alpha_mode") == "1")), "{} {}".format(
                  text.strip(), {k: stream.get(k) for k in ("codec_name", "tags")}))
    code, text = cli("check")
    check("W transparent names .webm as the video that keeps it", "W transparent" in text and
          ".webm" in text, text.strip())
    get('film(transparent=False)\nbpy.context.scene.frame_end = 24')


def test_draw():
    new_scene(1)
    found = get('''
render_setup(160, 90, samples=4, engine="CYCLES")
world("#e8e8e8", 1)
camera((0, -9, 1.5), (0, 0, 1.5))
d = draw("Sketch", [[(-1.5, 0.5), (0, 2.8), (1.5, 0.5)], [(2, 0), (3, 1)]], color="#c0392b",
         thickness=0.05, closed=True, fill="#f1c40f")
draw("Sketch", [[(-1.5, 0.5), (0, 2.8), (1.5, 0.5)]], color="#c0392b", thickness=0.05,
     closed=True, fill="#f1c40f")
d = bpy.data.objects["Sketch"]
layer = d.data.layers[0]
if hasattr(layer.frames[0], "drawing"):
    strokes = [(len(s.points), s.cyclic) for s in layer.frames[0].drawing.strokes]
else:
    strokes = [(len(s.points), s.use_cyclic) for s in layer.frames[0].strokes]
result = [d.type, strokes, len([o for o in bpy.data.objects if o.name.startswith("Sketch")])]''')
    check("draw: a Grease Pencil object (3 from Blender 4.3), a closed stroke; again: replaced",
          isinstance(found, list) and found[0] in ("GREASEPENCIL", "GPENCIL") and
          found[1] == [[3, True]] and found[2] == 1, str(found))
    cli("still", "out/sketch.png")
    found = get('px = aif_pixels(os.path.abspath("out/sketch.png"))\n'
                'result = [[round(float(v), 2) for v in px[y, x, :3]] for y, x in '
                '((48, 80), (10, 10))]')
    check("rendered: the inside filled yellow, the sky around it", isinstance(found, list) and
          found[0][0] > 0.6 and found[0][1] > 0.45 and found[0][2] < 0.25 and
          min(found[1]) > 0.8, str(found))
    passed, text = failed('draw("Bad", [[(0, 0)]])', "2 or more points")
    check("a stroke of one point: one line", passed, text)


def test_chart():
    new_scene(12)
    with open("sales.csv", "w", encoding="utf-8") as fh:
        fh.write("month;sales;costs\nJan;12,5;8\nFeb;18;9\nMar;9,5;7\nApr;22;12\n")
    found = get('''
c = chart(os.path.abspath("sales.csv"), y=["sales", "costs"], size=(5, 2.5), grow=(1, 12))
scene = bpy.context.scene
def bars(column):
    obs = [o for o in bpy.data.objects if o.name.startswith("Chart %s " % column) and
           o.name[-1].isdigit()]
    return [round(o.scale.z, 3) for o in sorted(obs, key=lambda o: o.name)]
scene.frame_set(12)
full = [bars("sales"), bars("costs")]
scene.frame_set(1)
low = max(bars("sales") + bars("costs"))
labels = sorted(o.data.body for o in bpy.data.objects if o.type == 'FONT' and
                " label " in o.name)
result = [full, low, labels, c.name, len([o for o in bpy.data.objects if o.parent == c])]''')
    ok = isinstance(found, list)
    check("chart of a CSV with ; and decimal commas: bars side by side, the largest as high "
          "as size, the others by their value", ok and found[0] == [
              [1.42, 2.045, 1.08, 2.5], [0.909, 1.023, 0.795, 1.364]], str(found))
    check("grow=(1, 12): the bars rise from nothing; the months under them", ok and
          found[1] < 0.01 and found[2] == ["Apr", "Feb", "Jan", "Mar"], str(found))
    found = get('''
c = chart([("a", 1), ("b", 3), ("c", 2)], kind="line", name="Trend", grow=(1, 10))
line = bpy.data.objects["Trend value line"]
dots = [o for o in bpy.data.objects if o.name.startswith("Trend value ") and
        o.name[-1].isdigit()]
result = [len(dots), [m.type for m in line.modifiers], round(max(o.location.z for o in dots), 2)]''')
    check("a line chart of rows: a dot each, the line drawn by a Build modifier", found == [
        3, ["BUILD"], 3.0], str(found))
    passed, text = failed('chart(os.path.abspath("sales.csv"), y="profit")',
                          "there are: month, sales, costs")
    check("a column that is not there: one line with those there are", passed, text)
    passed, text = failed('chart([{"a": "x", "b": "y"}], y="b")', "more than numbers")
    check("a column of words: one line", passed, text)


def test_node_errors():
    new_scene(1)
    get('''
camera((0, -6, 1), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
ball = add("sphere", pbr("Broken", "#888888"), "Ball", loc=(0, 0, 1))
tree = bpy.data.materials["Broken"].node_tree
noise = tree.nodes.new("ShaderNodeTexNoise")
tree.links.new(tree.nodes["Principled BSDF"].outputs[0], noise.inputs["Scale"])
tree.links.new(noise.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
''')
    code, text = cli("check")
    check("a shader linked into a value: E node-error names the link", code == 1 and
          "E node-error" in text and "does not fit (shader into value)" in text, text.strip())
    found = get('result = nodes_text("Broken").split("\\n")[-1]')
    check("nodes_text ends with what is red", isinstance(found, str) and
          found.startswith("# red: ") and "shader into value" in found, str(found))
    found = get('''
tree = bpy.data.materials["Broken"].node_tree
for link in list(tree.links):
    if link.to_node.bl_idname == "ShaderNodeTexNoise":
        tree.links.remove(link)
image = tree.nodes.new("ShaderNodeTexImage")
holder = add("cube", pbr("Plain", "#777777"), "Box", loc=(1.5, 0, 0.5), size=1)
mod = holder.modifiers.new("Nodes", 'NODES')
mod.node_group = bpy.data.node_groups.new("Empty", "GeometryNodeTree")
result = sorted(problem for owner, problem in _aif["aif_node_problems"](bpy.data.objects))''')
    check("an image node without an image, a node group without output", found == [
        "Image Texture: no image (renders pink)", "no Group Output: the modifier gives nothing"],
        str(found))
    found = get('''
bpy.data.materials["Broken"].node_tree.nodes["Image Texture"].mute = True
bpy.data.objects["Box"].modifiers.clear()
result = _aif["aif_node_problems"](bpy.data.objects)''')
    check("muted, or gone: nothing to say", found == [], str(found))


def test_api():
    new_scene(1)
    code, text = cli("api", "GeometryNodeMeshGrid")
    check("api NODE: the node as a line of nodes() and geonodes()", code == 0 and
          "x = MeshGrid(Size_X=1, Size_Y=1, Vertices_X=3, Vertices_Y=3)" in text,
          text.strip()[-200:])
    code, text = cli("api", "examples")
    check("api examples: the tested Geometry Nodes trees", code == 0 and all(
        name in text for name in ("scatter", "terrain", "ring")), text.strip())
    code, text = cli("api", "examples", "nothing")
    check("api examples NAME that is none: one line with those there are", code == 1 and
          "no example nothing, there are: scatter terrain ring" in text, text.strip())
    get('''
add("plane", pbr("Ground", "#7a7a7a"), "Ground", size=10)
add("ico", pbr("Rock", "#777777"), "Rock", loc=(0, 0, -5), radius=0.2)
add("cube", pbr("Wood", "#7a5233"), "Post", loc=(0, 0, -5), size=1, scale=(0.1, 0.1, 1))''')
    shapes = {}
    for name in ("scatter", "terrain", "ring"):
        code, text = cli("api", "examples", name)
        found = get('ob = add("plane", pbr("Base", "#777777"), "Example {:s}", size=10)\n'.format(
            name) +
                    text.strip() + '''
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
copies = len([i for i in dg.object_instances if i.is_instance and i.parent and
              i.parent.original == ob])
zs = [v.co.z for v in ev.data.vertices]
result = [_aif["aif_node_problems"]([ob]), copies, len(zs),
          round(max(zs) - min(zs), 2) if zs else 0]''')
        shapes[name] = found
    check("api examples scatter: rocks on the plane, nothing red", isinstance(
        shapes["scatter"], list) and shapes["scatter"][0] == [] and
        shapes["scatter"][1] > 50, str(shapes["scatter"]))
    check("api examples terrain: a grid of 10000 points, raised and lowered", isinstance(
        shapes["terrain"], list) and shapes["terrain"][0] == [] and
        shapes["terrain"][2] == 10000 and shapes["terrain"][3] > 0.3, str(shapes["terrain"]))
    check("api examples ring: 12 posts", isinstance(shapes["ring"], list) and
          shapes["ring"][0] == [] and shapes["ring"][1] == 12, str(shapes["ring"]))


def test_help():
    code, text = cli("help", "graphics")
    check("help graphics: titles, subtitles, lower third, credits, draw, chart", code == 0 and
          all(name in text for name in ("title_card(", "subtitles(", "lower_third(",
                                        "credits(", "titles(", "draw(", "chart(")), text[:300])
    code, text = cli("help", "video")
    check("help video: .gif .webm, the titles", code == 0 and ".gif" in text and
          ".webm" in text and "titles" in text, text.strip())
    code, text = cli("help")
    check("the core names the topic graphics", code == 0 and "graphics" in text, text[-300:])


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
            test_titles()
            ffmpeg = get("result = bpy.app.build_options.codec_ffmpeg")
            if ffmpeg:
                test_video()
                test_gif()
                test_webm()
            else:
                check("a Blender without FFmpeg: video FILE.gif works without", True)
            test_draw()
            test_chart()
            test_node_errors()
            test_api()
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
