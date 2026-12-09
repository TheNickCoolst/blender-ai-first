"""Tests for `report FILE`: what a session made, as Markdown for the person who asked for it.

    python3 tests/test_report.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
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


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def test_ready(work):
    new_scene(24)
    get('add("cube", "#c0392b", name="Box | One")\ncamera((6, -6, 4), (0, 0, 0))\n'
        'lights("product")\nkey(bpy.data.objects["Box | One"], 1, rot_z=0)\n'
        'key(bpy.data.objects["Box | One"], 24, rot_z=90)')
    code, text = cli("look", "out/first look.jpg", "--fast")
    check("a picture to show", code == 0, text)
    with open(os.path.join(work, "out", "film.mp4"), "wb") as fh:
        fh.write(b"\0" * 2048)
    os.makedirs(os.path.join(work, "out", "frames"))
    for frame in (1, 2, 3):
        with open(os.path.join(work, "out", "frames", "{:04d}.png".format(frame)), "wb") as fh:
            fh.write(b"\0")
    code, text = cli("report", "out/report.md")
    check("report: one line on what it wrote", code == 0 and text.startswith(
        "wrote out/report.md: ") and "1 pictures" in text, text)
    found = read(os.path.join(work, "out", "report.md"))
    check("ready, no problems; the sections in order", "**Ready.**" in found and
          "check: no problems" in found and [found.find(h) for h in (
              "## Output", "## Check", "## Scene", "## Steps", "## Cost")] == sorted(
              found.find(h) for h in ("## Output", "## Check", "## Scene", "## Steps",
                                      "## Cost")) and found.find("## Output") > 0, found[:400])
    check("the picture shown inline (a space in its name kept a link), the video linked, the "
          "frames counted", "![first look.jpg](first%20look.jpg)" in found and
          "- [film.mp4](film.mp4), 2 KB" in found and "- `frames/`: 3 frames" in found,
          found[:600])
    check("no .blend saved, the file is report.md: the title is just Report",
          found.startswith("# Report\n"), found[:60])
    cli("save", "out/Product shot.blend")
    cli("report", "out/report.md")
    titled = read(os.path.join(work, "out", "report.md"))
    check("saved: the report is named after the .blend",
          titled.startswith("# Report: Product shot\n"), titled[:60])
    check("the scene and the steps: the cube, a | in code does not break the table",
          "Box | One mesh" in found and "| `add(\"cube\", \"#c0392b\", name=\"Box \\| One\")" in
          found.replace("'", '"') and "commands" in found.rpartition("## Cost")[2], found[-900:])


def test_not_ready(work):
    get('bpy.data.objects.remove(bpy.data.objects["Camera"])')
    code, text = cli("report", "out/late.md", "--steps", "1")
    check("a problem of check: still written, the line says the error", code == 0 and
          "(1 E)" in text, text)
    found = read(os.path.join(work, "out", "late.md"))
    check("not ready; the E in the check; only the last step listed, all counted",
          "**Not ready.**" in found and "- E `no-camera`" in found and
          "The last 1 of" in found and found.count("\n| ") == 2, found[:900])
    code, text = cli("report", "out/x.md", "--frames", "out/none")
    check("frames that are not there: one line", code == 1 and "No folder out/none" in text,
          text)


def test_help():
    code, text = cli("help", "report")
    check("help report: its entry", code == 0 and text.startswith("report FILE"), text[:200])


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
            test_ready(work)
            test_not_ready(work)
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
