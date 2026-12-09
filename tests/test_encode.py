"""Tests for the faster video and export paths: video through an ffmpeg program (the same
picture as Blender's encoder, frames with alpha on black, the frame rate, falling back to
Blender's encoder), the export check in arrays, and importers that keep the scene's frames.

    python3 tests/test_encode.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. The
ffmpeg path is compared with Blender's encoder only where the machine has ffmpeg; the fallback
is tested everywhere.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# Frames as an agent's render writes them: RGBA PNG, opaque, a gradient that moves. And a set
# with alpha 0, 0.5 and 1 in three bands of an orange.
FRAMES = '''
import numpy as np
def frames(directory, count, alpha):
    os.makedirs(directory, exist_ok=True)
    y, x = np.mgrid[0:90, 0:160].astype(np.float32)
    for i in range(1, count + 1):
        px = np.ones((90, 160, 4), np.float32)
        if alpha:
            px[:, :, :3] = (0.8, 0.4, 0.2)
            px[:, :60, 3] = 0.0
            px[:, 60:110, 3] = 0.5
        else:
            px[:, :, 0] = (x / 160 + i / 12) % 1
            px[:, :, 1] = y / 90
            px[:, :, 2] = 0.5 + 0.4 * np.sin(x / 9 + i)
        image = bpy.data.images.new("f", 160, 90, alpha=True)
        image.pixels.foreach_set(px[::-1].ravel())
        image.file_format = 'PNG'
        image.filepath_raw = os.path.join(directory, "%04d.png" % i)
        image.save()
        bpy.data.images.remove(image)
frames(os.path.abspath("out/opaque"), 12, False)
frames(os.path.abspath("out/alpha"), 3, True)
'''


def ffmpeg_env(value):
    """BLENDER_AI_FIRST_FFMPEG in Blender's process: the encoder the next video takes."""
    if value is None:
        return get('os.environ.pop("BLENDER_AI_FIRST_FFMPEG", None)')
    return get('os.environ["BLENDER_AI_FIRST_FFMPEG"] = {!r}'.format(value))


def decoded(video, size=(160, 90)):
    """The frames of a video as RGB bytes (BT.709, limited range, as written), by ffmpeg."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf",
                          "scale=in_color_matrix=bt709:in_range=tv,format=rgb24", "-f",
                          "rawvideo", "-"], capture_output=True).stdout
    step = size[0] * size[1] * 3
    return [raw[i:i + step] for i in range(0, len(raw), step)]


def mean_error(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / max(1, len(a))


def probe(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                          "stream=r_frame_rate,nb_frames,pix_fmt,color_space", "-of",
                          "default=nw=1", video], capture_output=True, text=True).stdout
    return dict(line.split("=", 1) for line in out.split())


def test_video():
    new_scene(12)
    get(FRAMES)
    # A program that is not there, and one that fails: Blender's encoder makes the video.
    for program, what in (("no-such-ffmpeg-here", "no program"),
                          (sys.executable, "a program that fails (not ffmpeg)")):
        ffmpeg_env(program)
        code, text = cli("video", "out/opaque", "out/fallback.mp4")
        check("video with {:s}: Blender's encoder makes it".format(what),
              code == 0 and text.strip() == "out/fallback.mp4, 12 frames" and
              os.path.getsize("out/fallback.mp4") > 1000, text.strip())
    ffmpeg_env("0")
    code, text = cli("video", "out/opaque", "out/blender.mp4")
    check("BLENDER_AI_FIRST_FFMPEG=0: Blender's encoder", code == 0, text.strip())
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("no ffmpeg on this machine: only Blender's encoder tested")
        ffmpeg_env(None)
        return
    ffmpeg_env(shutil.which("ffmpeg"))
    took = time.perf_counter()
    code, text = cli("video", "out/opaque", "out/fast.mp4")
    took = time.perf_counter() - took
    check("video through ffmpeg: one line, as before", code == 0 and
          text.strip() == "out/fast.mp4, 12 frames", text.strip())
    fast, slow = probe("out/fast.mp4"), probe("out/blender.mp4")
    check("ffmpeg's video is H.264 like Blender's: 12 frames at 24 fps, yuv420p, BT.709",
          fast.get("nb_frames") == "12" and fast.get("r_frame_rate") == "24/1" and
          fast.get("pix_fmt") == slow.get("pix_fmt") == "yuv420p" and
          fast.get("color_space") == slow.get("color_space") == "bt709", "{} {}".format(fast, slow))
    frames = [subprocess.run(["ffmpeg", "-v", "error", "-i", "out/opaque/{:04d}.png".format(i),
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True).stdout for i in (1, 6, 12)]
    a, b = decoded("out/fast.mp4"), decoded("out/blender.mp4")
    errors = [round(mean_error(frames[k], video[i]), 2) for k, i in enumerate((0, 5, 11))
              for video in (a, b)]
    # Pairs (ffmpeg, Blender) for frames 1, 6, 12: a stripy test picture, both lose a little.
    check("ffmpeg's picture is about as close to the frames as Blender's (mean error of 255)",
          len(a) == len(b) == 12 and max(errors) < 4.5 and
          all(errors[i] < errors[i + 1] + 1.0 for i in (0, 2, 4)), str(errors))
    rates = []
    for fps in ("29.97", "12.5"):
        code, _text = cli("video", "out/opaque", "out/f.mp4", "--fps", fps)
        num, _slash, den = probe("out/f.mp4").get("r_frame_rate", "0/1").partition("/")
        rates.append(round(float(num) / float(den), 4))
    check("--fps 29.97 and 12.5: that rate in the file (Blender's made 12.5 into 12.63)",
          code == 0 and rates == [29.97, 12.5], str(rates))
    sizes = {}
    for quality in ("lossless", "high", "low"):
        cli("video", "out/opaque", "out/q_{:s}.mp4".format(quality), "--quality", quality)
        sizes[quality] = os.path.getsize("out/q_{:s}.mp4".format(quality))
    check("--quality: lossless > high > low in size, lossless in yuv444p as Blender's",
          sizes["lossless"] > sizes["high"] > sizes["low"] and
          probe("out/q_lossless.mp4").get("pix_fmt") == "yuv444p", str(sizes))
    # Alpha: Blender lays the frames on black (straight color times alpha).
    cli("video", "out/alpha", "out/alpha_fast.mp4")
    ffmpeg_env("0")
    cli("video", "out/alpha", "out/alpha_blender.mp4")
    picks = []
    for video in ("out/alpha_fast.mp4", "out/alpha_blender.mp4"):
        frame = decoded(video)[0]
        picks.append([tuple(frame[(45 * 160 + x) * 3:(45 * 160 + x) * 3 + 3]) for x in (30, 85, 140)])
    same = all(abs(p - q) <= 4 for f, s in zip(*picks) for p, q in zip(f, s))
    check("frames with alpha lie on black, as in Blender's video", same and
          max(picks[0][0]) <= 4 and 90 < picks[0][1][0] < 115 and picks[0][2][0] > 190,
          str(picks))
    # A file without .mp4: Blender's encoder, which names it its own way.
    ffmpeg_env(shutil.which("ffmpeg"))
    code, text = cli("video", "out/opaque", "out/film.mov")
    check("a video not named .mp4: Blender's encoder, as before", code == 0, text.strip())
    print("video of 12 frames through ffmpeg: {:.2f} s".format(took))
    ffmpeg_env(None)


def test_export():
    new_scene(48)
    get('add("plane", None, "Ground", size=4)\n'
        'ball = add("sphere", pbr("Ball", "#d03030"), "Ball", loc=(1, 2, 1))\n'
        'ball.rotation_euler = (0.3, 0.2, 0.1)\n'
        'ball.scale = (1.3, 1.0, 0.7)\n'
        'ball.modifiers.new("s", "SUBSURF").levels = 1')
    # The points as the export check counted them before, a vertex at a time.
    counts = get('''
K = aif_export.__globals__
obs = list(bpy.context.scene.objects)
depsgraph = bpy.context.evaluated_depsgraph_get()
result = []
for unit in (1e-4, 1e-3):
    points = set()
    for ob in obs:
        if ob.type == 'MESH':
            shown = ob.evaluated_get(depsgraph)
            mesh = shown.to_mesh()
            points.update(tuple(round(c / unit) for c in shown.matrix_world @ v.co)
                          for v in mesh.vertices)
            shown.to_mesh_clear()
    result.append([len(points), list(K["_asset_counts"](obs, unit))])
''')
    check("the export check in arrays counts the points as the loop did",
          isinstance(counts, list) and all(old == new[1] and new[0] == 2 and new[2] == 1
                                           for old, new in counts), str(counts))
    # USD and Alembic keep a subdivision as such, not its points: without it from here.
    get('bpy.data.objects["Ball"].modifiers.clear()')
    for ending in ("usdc", "abc", "glb", "fbx"):
        code, text = cli("export", "out/model." + ending)
        frames = get("s = bpy.context.scene\nresult = [s.frame_start, s.frame_end]")
        check("export .{:s}: read back the same, the scene keeps its frames 1-48".format(ending),
              code == 0 and "read back the same" in text and frames == [1, 48],
              "{} {}".format(text.strip(), frames))
    get('load(os.path.abspath("out/model.usdc"), name="Again")')
    frames = get("s = bpy.context.scene\nresult = [s.frame_start, s.frame_end]")
    check("load of a USD model without motion: the scene keeps its frames 1-48",
          frames == [1, 48], str(frames))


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
            for test in (test_video, test_export):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
