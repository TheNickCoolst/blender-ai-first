"""Tests for the Wave 44-53 starter extension pack (packs/wave44).

    python3 tests/test_wave44.py /path/to/blender
"""
import json
import os
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "wave44")


def client(*argv, directory=None):
    """Run client.py with packs/wave44 enabled."""
    env = dict(os.environ)
    env["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_without_blender():
    code, out, err = client("help", "scene-tree", "sfx-synth", "cable")
    check("help lists wave44 commands and helpers",
          code == 0 and "scene-tree" in out and "sfx-synth" in out and "cable(" in out
          and not err, out + err)

    with tempfile.TemporaryDirectory() as tmp:
        for kind in ("whoosh", "pop", "click", "impact", "bass_drop", "tone"):
            wav_path = os.path.join(tmp, kind + ".wav")
            code, out, err = client("sfx-synth", kind, wav_path, "--duration", "0.15")
            ok = code == 0 and os.path.isfile(wav_path) and not err
            nframes = 0
            if ok:
                with wave.open(wav_path, "rb") as wf:
                    nframes = wf.getnframes()
                    ok = wf.getnchannels() == 1 and wf.getsampwidth() == 2 and nframes > 1000
            check("sfx-synth generates valid WAV for " + kind, ok,
                  "{} {} frames={}".format(out, err, nframes))


def test_with_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            code, out, err = client("scene-tree", directory=directory)
            check("scene-tree returns collection hierarchy",
                  code == 0 and "[Collection]" in out and "Cube" in out and not err, out + err)

            code, out, err = client("scene-tree", "--focus", "Cube", directory=directory)
            check("scene-tree --focus isolates one object",
                  code == 0 and "Cube [MESH]" in out and "[Collection]" not in out and not err,
                  out + err)

            code, out, err = client("prompt-context", "--json", directory=directory)
            info = json.loads(out) if code == 0 and out.strip() else {}
            check("prompt-context --json returns structured scene metadata",
                  code == 0 and info.get("objects", 0) >= 1 and "engine" in info and not err,
                  out + err)

            code, out, err = client("prompt-context", directory=directory)
            check("prompt-context returns terse one-liner",
                  code == 0 and "blender=" in out and "objs=" in out and not err, out + err)

            code, out, err = client(
                "run", "-c",
                "c = cable((0, 0, 2), (4, 0, 2), sag=0.5, radius=0.02, name='WireA');"
                "pts = c.data.splines[0].points;"
                "mid_z = pts[len(pts) // 2].co.z;"
                "result = (c.name, len(pts), round(mid_z, 2))",
                directory=directory)
            check("cable() creates a sagging 3D curve",
                  code == 0 and "WireA" in out and "1.5" in out, out + err)

            code, out, err = client(
                "run", "-c",
                "r = array_radial('Cube', count=4, radius=3.0);"
                "g = array_grid('Cube', nx=2, ny=2, dx=2.0, dy=2.0);"
                "result = (len(r), len(g))",
                directory=directory)
            check("array_radial() and array_grid() create linked copies",
                  code == 0 and "[4, 4]" in out, out + err)

            code, out, err = client(
                "run", "-c",
                "orig = explode_view(factor=2.0);"
                "result = len(orig)",
                directory=directory)
            check("explode_view() offsets meshes and returns originals",
                  code == 0 and int(out.strip()) >= 2, out + err)

            code, out, err = client(
                "run", "-c",
                "m1 = bpy.data.materials.new('OldMat');"
                "m2 = bpy.data.materials.new('NewMat');"
                "cube = bpy.data.objects['Cube'];"
                "cube.data.materials.clear(); cube.data.materials.append(m1);"
                "n = mat_replace('OldMat', 'NewMat', purge=True);"
                "result = (n, bpy.data.materials.get('OldMat') is None, "
                "cube.data.materials[0].name)",
                directory=directory)
            check("mat_replace() swaps material and purges orphan",
                  code == 0 and "true" in out.lower() and "NewMat" in out, out + err)

            code, out, err = client(
                "run", "-c",
                "bpy.data.meshes.new('OrphanMesh');"
                "bpy.data.objects['Cube'].scale = (1.0, 2.0, 1.0);"
                "bpy.context.scene.camera = None",
                directory=directory)
            check("setup dirty scene for orphan-report and autofix", code == 0, out + err)

            code, out, err = client("orphan-report", directory=directory)
            check("orphan-report flags unused datablocks",
                  code == 0 and "W orphan-data:" in out and "meshes=" in out, out + err)

            code, out, err = client("autofix", "--dry", directory=directory)
            check("autofix --dry reports planned fixes without applying",
                  code == 0 and "autofix (dry):" in out and "camera" in out, out + err)

            code, out, err = client("autofix", directory=directory)
            check("autofix applies fixes cleanly",
                  code == 0 and "autofix:" in out and "camera" in out and "orphan" in out,
                  out + err)

            code, out, err = client("orphan-report", directory=directory)
            check("orphan-report is clean after autofix",
                  code == 0 and "orphans: none" in out, out + err)

            code, out, err = client("look-preset", "cyberpunk", directory=directory)
            check("look-preset configures world and 3-point lights",
                  code == 0 and "applied 'cyberpunk'" in out and not err, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_without_blender()
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
