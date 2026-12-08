"""Speed of the heavy paths, with the same result: frames of an animation and the quality gate
on a big scene.

    python3 tests/test_render_speed.py /path/to/blender       # or a Python with the bpy module

- render: Cycles keeps what stays the same from frame to frame (use_persistent_data) while it
  renders more than one frame, here and in a background job. The pixels are those of frames
  rendered one by one; the scene's own setting is put back. The times are printed.
- check: the z-fight test compares objects whose boxes overlap along two axes only, and the
  faces of a pair by sorted plane offsets, not each with each. A grid of 324 walls of 225 faces
  took minutes before; a z-fight there is still found.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

FRAMES = [1, 2, 3, 4, 5, 6]
NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"

# Moves and deforms from frame to frame: the box is keyed, a wave runs over the ground.
SCENE_ANIMATED = '''
clear(6)
render_setup(320, 180, samples=16, engine="CYCLES")
ground = add("grid", pbr("Ground", "#88aa66"), "Ground", x_subdivisions=30, y_subdivisions=30,
             size=6)
ground.modifiers.new("Wave", "WAVE")
box = add("cube", pbr("Box", "#cc4433"), "Box", loc=(-1, 0, 1))
key(box, 1, location=(-1, 0, 1))
key(box, 6, location=(1, 0, 1.5))
light("SUN", "Sun", 3, rot=(50, 0, 30))
camera((0, -8, 4), (0, 0, 0.5))
'''

SEEN = '''
_aif["speed_seen"] = []
def _speed_seen(scene, *args):
    _aif["speed_seen"].append(scene.render.use_persistent_data)
bpy.app.handlers.render_pre.append(_speed_seen)
'''

UNSEEN = '''
for handler in list(bpy.app.handlers.render_pre):
    if handler.__name__ == "_speed_seen":
        bpy.app.handlers.render_pre.remove(handler)
result = [_aif.pop("speed_seen"), bpy.context.scene.render.use_persistent_data]
'''

# A street of walls in rows, all facing the camera: every pair in a row shares a normal.
SCENE_WALLS = '''
clear(1)
wall = pbr("Wall", "#b0a090")
for i in range(18):
    for j in range(18):
        add("grid", wall, "W%02d-%02d" % (i, j), loc=(i * 4, j * 4, 1), rot=(90, 0, 0),
            x_subdivisions=16, y_subdivisions=16, size=2)
camera((34, -60, 30), (34, 34, 0), lens=30)
'''


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue() + err.getvalue()


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text.strip()


def timed(*argv):
    began = time.perf_counter()
    code, text = cli(*argv)
    return code, text, time.perf_counter() - began


def differ(first, second, frames):
    """The largest difference of a pixel value between the frames of two folders (of the work
    folder; full paths: a relative one was not found on the Windows runner)."""
    return float(run(
        "import numpy as np\nresult = max(float(np.abs(aif_pixels({!r} % f) - "
        "aif_pixels({!r} % f)).max()) for f in {!r})".format(
            os.path.join(os.getcwd(), first, "%04d.png"),
            os.path.join(os.getcwd(), second, "%04d.png"), frames)))


def test_render(work):
    run(NEW_FILE)
    run(SCENE_ANIMATED)
    run(SEEN)
    code, text, together = timed("render", "together")
    seen, after = json.loads(run(UNSEEN))
    check("6 frames in one render: Cycles keeps the scene's data from frame to frame",
          code == 0 and seen == [True] * len(FRAMES), "{} {}".format(seen, text.strip()))
    check("the scene's own setting is put back afterwards (frees that memory)",
          after is False, str(after))
    single = 0.0
    for frame in FRAMES:
        run(SEEN)
        code, text, seconds = timed("render", "single", "--start", str(frame), "--end",
                                    str(frame))
        single += seconds
        seen, _after = json.loads(run(UNSEEN))
        if code or seen != [False]:
            break
    check("a frame alone: nothing to keep", code == 0 and seen == [False],
          "{} {}".format(seen, text.strip()))
    largest = differ("together", "single", FRAMES)
    check("the same pixels as frames rendered one by one", largest <= 2 / 255,
          "largest difference {:.4f}".format(largest))
    print("render of 6 frames: {:.2f} s together, {:.2f} s one by one".format(together, single),
          flush=True)
    began = time.perf_counter()
    code, text = cli("render", "job", "--detach", "1")
    if code == 0:
        for _ in range(6):
            code, text = cli("wait", "--timeout", "100")
            if code or "running" not in text:
                break
    seconds = time.perf_counter() - began
    check("a background job renders them too", code == 0 and all(
        os.path.exists(os.path.join(work, "job", "%04d.png" % f)) for f in FRAMES),
        text.strip())
    if code == 0:
        largest = differ("together", "job", FRAMES)
        check("the job's frames are the same pixels", largest <= 2 / 255,
              "largest difference {:.4f}".format(largest))
    print("render --detach 1 and wait, 6 frames: {:.2f} s".format(seconds), flush=True)


def test_check():
    run(NEW_FILE)
    run(SCENE_WALLS)
    code, text, seconds = timed("check")
    check("check of 324 walls of 225 faces in rows: no z-fight, in under a minute",
          "z-fight" not in text and seconds < 60, "{:.1f} s: {}".format(seconds, text.strip()))
    print("check of 324 walls: {:.2f} s".format(seconds), flush=True)
    run('add("grid", bpy.data.materials["Wall"], "Patch", loc=(0.5, 0, 1), rot=(90, 0, 0), '
        'x_subdivisions=4, y_subdivisions=4, size=1)')
    code, text, seconds = timed("check")
    check("a patch in the plane of a wall: found, by both names",
          "W z-fight" in text and "Patch and W00-00" in text, text.strip())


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
            test_render(work)
            test_check()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
