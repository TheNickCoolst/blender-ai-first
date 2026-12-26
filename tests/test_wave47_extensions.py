"""Tests for Wave 47/50 extensions (ideas #245 cable, #247 lod, #274 special shaders).

    python3 tests/test_wave47_extensions.py /path/to/blender   # or a Python with bpy
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "extensions_pack")


def cli(*argv, directory=None):
    """Run client.py with extensions_pack enabled. Returns (exit_code, stdout, stderr)."""
    env = dict(os.environ)
    env["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
    env["BLENDER_AI_FIRST_EXTENSIONS_ONLY"] = "1"
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_help():
    code, out, err = cli("help", "cable", "lod", "shader")
    check("help lists cable, lod and shader commands",
          code == 0 and "cable " in out and "lod " in out and "shader " in out and not err,
          out + err)


def test_with_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
        os.environ["BLENDER_AI_FIRST_EXTENSIONS_ONLY"] = "1"
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            # --- Idea #245: cable ---
            setup = (
                'clear(); '
                'add("cube", pbr("PostA", "#808080"), "PostA", loc=(-2, 0, 2)); '
                'add("cube", pbr("PostB", "#808080"), "PostB", loc=(2, 0, 2)); '
                'add("sphere", pbr("Hero", "#d03030"), "Hero", loc=(0, 3, 1), radius=1.0)'
            )
            code, out, err = cli("run", "-c", setup, directory=directory)
            check("wave47 scene setup succeeds", code == 0, out + err)

            code, out, err = cli("cable", "PostA", "PostB", "--sag", "0.5", "--name", "Wire1",
                                 directory=directory)
            check("cable connects two objects with sag",
                  code == 0 and out.startswith("Wire1 length=") and "sag=0.500m" in out and
                  not err, out + err)

            code, out, err = cli("run", "-c",
                                 'ob = bpy.data.objects["Wire1"]; '
                                 'pts = ob.data.splines[0].points; '
                                 'result = [ob.type, len(pts), round(pts[len(pts)//2].co.z, 2)]',
                                 directory=directory)
            wire_info = json.loads(out) if code == 0 else []
            check("cable midpoint sags by 0.5m below endpoints (2.0 -> 1.5)",
                  code == 0 and wire_info == ["CURVE", 25, 1.5], out + err)

            # --- Idea #247: lod ---
            code, out, err = cli("lod", "Hero", "--levels", "3", "--ratio", "0.5",
                                 directory=directory)
            check("lod creates 3 progressive LOD meshes",
                  code == 0 and "Hero_LOD0:" in out and "Hero_LOD1:" in out and
                  "Hero_LOD2:" in out and not err, out + err)

            code, out, err = cli("run", "-c",
                                 'rows = lod("Hero", levels=3, ratio=0.5); '
                                 'result = [r["faces"] for r in rows]',
                                 directory=directory)
            faces = json.loads(out) if code == 0 else []
            check("lod face counts decrease progressively (LOD0 > LOD1 > LOD2)",
                  code == 0 and len(faces) == 3 and faces[0] > faces[1] > faces[2] > 0,
                  out + err)

            # --- Idea #274: special shaders ---
            code, out, err = cli("shader", "neon", "NeonCyan", "--color", "#00f0ff",
                                 "--strength", "10", "--obj", "Wire1", directory=directory)
            check("shader neon creates material and assigns it to Wire1",
                  code == 0 and "NeonCyan (neon," in out and "-> Wire1" in out and not err,
                  out + err)

            code, out, err = cli("shader", "hologram", "HoloBlue", "--obj", "Hero",
                                 directory=directory)
            check("shader hologram creates translucent Fresnel shader",
                  code == 0 and "HoloBlue (hologram," in out and "-> Hero" in out and not err,
                  out + err)

            code, out, err = cli("shader", "xray", "XRayMat", directory=directory)
            check("shader xray creates X-ray shader",
                  code == 0 and "XRayMat (xray," in out and not err, out + err)

            code, out, err = cli("run", "-c",
                                 'result = [bpy.data.objects["Wire1"].data.materials[0].name, '
                                 'bpy.data.objects["Hero"].data.materials[0].name, '
                                 '"XRayMat" in bpy.data.materials]',
                                 directory=directory)
            mat_check = json.loads(out) if code == 0 else []
            check("all three shaders exist and are assigned properly",
                  code == 0 and mat_check == ["NeonCyan", "HoloBlue", True], out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_help()
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
