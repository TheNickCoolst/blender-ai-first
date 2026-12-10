"""Regression tests for what an exploratory session found: inputs an agent really writes.

Each check is one input that once gave a Python trace of client.py, an answer that was wrong,
or code that failed far from its cause:

- `build` of a file that is not UTF-8: a trace of client.py; now one line.
- `build`, `run`, `replay` of a file that starts with a BOM (Notepad on Windows writes one):
  "no part \\ufeffframes" and "invalid non-printable character U+FEFF"; now read as UTF-8.
- `build` with 1e999, NaN or Infinity: the generated code read `inf`, a NameError; now the
  file says where the number is.
- `build` without frames: the factory cube, light and camera stayed, an `add: cube` became
  Cube.001 "(copy: step ran twice?)"; now the scene starts empty.
- `clear(0)` / `clear(-5)`: the range 0-0 with frame 1 shown; `clear(fps=0)`: a division by
  zero after the scene was gone. Now a ValueError before anything is removed.
- `do 'run -c "x=1'`: a shlex trace; now one line and exit code 2.
- `imgstats`, `diff` of a file that is no picture: an IndexError, "the same picture (0x0)".
- `render --start 5 --end 2`: "0 frames", exit 0; `video --fps 0`: the scene's rate unsaid.
- `save /tmp/../etc/x.blend` wrote to /etc: commands now write only into the folder they run
  in (out/ in it), unless --allow-outside or BLENDER_AI_FIRST_WRITE_ANYWHERE=1.

    python3 tests/test_explore.py /path/to/blender       # or a Python with the bpy module

The parser checks run without Blender.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_commands import cli as exit_cli  # noqa: E402
from test_qc import cli  # noqa: E402

sys.path.insert(0, ROOT)
import clientlib  # noqa: E402


def short(text):
    return " | ".join(str(text).strip().splitlines())[:300]


def no_trace(text):
    return "Traceback" not in text


def test_parser():
    for text, where in (('{"objects": [{"add": "cube", "loc": [1e999, 0, 0]}]}',
                         "objects[0].loc[0]"),
                        ('{"frames": NaN}', "frames"),
                        ('{"world": {"strength": -Infinity}}', "world.strength"),
                        ("objects:\n  - add: cube\n    loc: [1e999, 0, 0]\n",
                         "objects[0].loc[0]")):
        try:
            clientlib.parse_scene_file(text, "s")
            told = "no error"
        except clientlib.SceneFileError as ex:
            told = str(ex)
        check("a scene file with an infinite number says where: " + where,
              told == "s: {:s} is not a finite number".format(where), told)
    check("finite numbers stay as they are",
          clientlib.parse_scene_file('{"objects": [{"add": "cube", "loc": [1e300, -2.5, 0]}]}')
          == {"objects": [{"add": "cube", "loc": [1e300, -2.5, 0]}]})
    try:
        clientlib.batch_parts('run -c "x=1')
        told = "no error"
    except ValueError as ex:
        told = str(ex)
    check("an open quote in do is a ValueError the command catches", "quotation" in told, told)


def write(name, data):
    with open(name, "wb") as fh:
        fh.write(data)
    return name


def test_files():
    new_scene()
    code, text = cli("build", write("latin.yaml", b"frames: 2\n# Gr\xfc\xdfe\n"))
    check("build of a file that is not UTF-8: one line, no trace",
          code == 1 and no_trace(text) and "not UTF-8" in text and len(text.splitlines()) == 1,
          short(text))
    code, text = cli("build", write("bom.yaml", b"\xef\xbb\xbfframes: 3\n"))
    check("build of YAML with a BOM", code == 0 and get(
        "result = bpy.context.scene.frame_end") == 3, short(text))
    code, text = cli("build", write("bom.json", b'\xef\xbb\xbf{"frames": 4}'))
    check("build of JSON with a BOM", code == 0 and get(
        "result = bpy.context.scene.frame_end") == 4, short(text))
    code, text = cli("run", write("bom.py", b"\xef\xbb\xbfresult = 5\r\n"))
    check("run of a file with a BOM and CRLF", code == 0 and text.strip() == "5", short(text))
    code, text = cli("build", write("inf.json",
                                    b'{"objects": [{"add": "cube", "loc": [1e999, 0, 0]}]}'))
    check("build with 1e999 says where, before Blender runs anything",
          code == 1 and "objects[0].loc[0] is not a finite number" in text and
          "NameError" not in text, short(text))

    code, text = cli("build", write("cube.json", b'{"objects": [{"add": "cube"}]}'))
    names = get("result = sorted(o.name for o in bpy.data.objects)")
    check("build without frames starts from an empty scene", code == 0 and names == ["Cube"],
          "%s %s" % (names, short(text)))
    check("and does not call its own cube a copy", "copy" not in text, short(text))
    check("build without frames: one frame",
          get("result = [bpy.context.scene.frame_start, bpy.context.scene.frame_end]") == [1, 1])
    code, text = cli("build", "--add", write("more.json", b'{"objects": [{"add": "sphere"}]}'))
    names = get("result = sorted(o.name for o in bpy.data.objects)")
    check("build --add keeps the scene", code == 0 and names == ["Cube", "Sphere"],
          "%s %s" % (names, short(text)))


def test_clear():
    new_scene(10)
    for call, word in (("clear(0)", "frames"), ("clear(-5)", "frames"), ("clear(2.5)", "frames"),
                       ("clear('abc')", "frames"), ("clear(10, fps=0)", "fps"),
                       ("clear(10, fps=-24)", "fps")):
        told = get("add('cube', None, name='Keep')\n" + call)
        kept = get("result = 'Keep' in bpy.data.objects")
        check(call + " is refused before the scene goes",
              str(told).startswith("ERROR") and "clear(%s)" % word in str(told) and kept is True,
              "%s; kept %s" % (short(told), kept))
    check("clear(24, fps=29.97) still works",
          get("clear(24, fps=29.97)\nr = bpy.context.scene.render\n"
              "result = round(r.fps / r.fps_base, 2)") == 29.97)


def test_commands():
    new_scene()
    code, text = cli("do", 'run -c "x=1')
    check("do with an open quote: one line, exit 2",
          code == 2 and no_trace(text) and "no closing quotation" in text, short(text))
    write("note.txt", b"not a picture")
    code, text = cli("imgstats", "note.txt")
    check("imgstats of a file that is no picture says so",
          code == 1 and "not a picture" in text and "IndexError" not in text, short(text))
    get("import numpy as np\npx = np.zeros((20, 40, 4), dtype=np.float32)\npx[:, :, 3] = 1\n"
        "px[:10, :20, :3] = (1.0, 0.0, 0.0)\npx[10:, 20:, :3] = (0.0, 0.0, 1.0)\n"
        "_aif['aif_save_image'](px, os.path.abspath('out/quads.png'))\nresult = 1")
    code, text = cli("imgstats", "out/quads.png", "--at", "5", "5", "--at", "30", "15",
                     "--at", "5", "15")
    check("imgstats --at X Y: the color there and its brightness, y from the top, a line each",
          code == 0 and text.splitlines() == [
              "at 5 5: #ff0000, brightness 0.21", "at 30 15: #0000ff, brightness 0.07",
              "at 5 15: #000000, brightness 0"], short(text))
    code, text = cli("imgstats", "out/quads.png", "--at", "40", "0")
    check("imgstats --at outside the picture: says its size",
          code == 1 and "outside the picture, 0-39 0-19" in text, short(text))
    code, text = cli("diff", "note.txt", "note.txt")
    check("diff of files that are no pictures does not call them the same",
          code == 1 and "not a picture" in text and "same" not in text, short(text))
    code, text = cli("render", "frames", "--start", "5", "--end", "2")
    check("render --start after --end fails and says why",
          code == 2 and "--start 5 comes after --end 2" in text and not os.path.isdir("frames"),
          short(text))
    # argparse refuses it: SystemExit with its exit code, which this cli returns.
    code, text = exit_cli("video", "frames", "film.mp4", "--fps", "0")
    check("video --fps 0 is refused", code == 2 and "--fps" in text, short(text))


def test_outside(directory):
    """Commands write only into the current folder; the message names the way out."""
    new_scene()
    get("add('cube', None)\ncamera((6, -6, 4), (0, 0, 0))")
    outside = os.path.join(directory, "elsewhere")
    os.makedirs(outside)
    link = os.path.join("out", "link")
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        link = None
    cases = [("save", os.path.join(outside, "a.blend")),
             ("save", os.path.join("..", "b.blend")),
             ("look", os.path.join(outside, "c.jpg"), "--fast", "--width", "64"),
             ("render", os.path.join(outside, "frames"), "--end", "1"),
             ("history", "--save", os.path.join(outside, "h.py")),
             ("recipe", "turntable", "--to", os.path.join(outside, "r.py"))]
    if link:
        cases.append(("save", os.path.join(link, "d.blend")))
    for argv in cases:
        code, text = exit_cli(*argv)
        check("{:s} outside the folder is refused and names --allow-outside: {:s}".format(
            argv[0], short(argv)), code == 2 and "--allow-outside" in text and
            "BLENDER_AI_FIRST_WRITE_ANYWHERE" in text, short(text))
    check("and nothing was written there", os.listdir(outside) == [] and
          not os.path.exists(os.path.join(directory, "b.blend")), str(os.listdir(outside)))
    code, text = exit_cli("do", "ping; save " + os.path.join(outside, "e.blend").replace(
        "\\", "/"))
    check("do stops at a write outside the folder", code == 2 and "--allow-outside" in text and
          not os.listdir(outside), short(text))
    for argv in (("save", "out/in.blend"), ("save", "in.blend"),
                 ("look", "out/sub/in.jpg", "--fast", "--width", "64")):
        code, text = exit_cli(*argv)
        check("{:s} in the folder still writes: {:s}".format(argv[0], argv[1]),
              code == 0 and os.path.exists(argv[1]), short(text))
    code, text = exit_cli("--allow-outside", "save", os.path.join(outside, "f.blend"))
    check("--allow-outside writes there", code == 0 and
          os.path.exists(os.path.join(outside, "f.blend")), short(text))
    os.environ["BLENDER_AI_FIRST_WRITE_ANYWHERE"] = "1"
    try:
        code, text = exit_cli("look", os.path.join(outside, "g.jpg"), "--fast", "--width", "64")
    finally:
        del os.environ["BLENDER_AI_FIRST_WRITE_ANYWHERE"]
    check("BLENDER_AI_FIRST_WRITE_ANYWHERE=1 writes there", code == 0 and
          os.path.exists(os.path.join(outside, "g.jpg")), short(text))
    code, text = exit_cli("save", os.path.join(outside, "h.blend"))
    check("and without them it is refused again", code == 2, short(text))


def main():
    test_parser()
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            test_files()
            test_clear()
            test_commands()
            test_outside(directory)
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
