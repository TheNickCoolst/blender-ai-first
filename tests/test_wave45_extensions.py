"""Tests for Wave 45/46 extensions (ideas #223 preflight, #229 dedup, #239 lesson).

    python3 tests/test_wave45_extensions.py /path/to/blender   # or a Python with bpy
"""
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


def test_offline():
    code, out, err = cli("help", "preflight", "dedup", "lesson")
    check("help lists preflight, dedup and lesson commands",
          code == 0 and "preflight " in out and "dedup " in out and "lesson " in out and not err,
          out + err)

    # --- Idea #223: preflight ---
    code, out, err = cli("preflight", "-c", "x = 1 + 2")
    check("preflight accepts valid Python code",
          code == 0 and out.strip() == "ok (1 statements)" and not err, out + err)

    code, out, err = cli("preflight", "-c", "def broken(:")
    check("preflight catches syntax errors with exit 1",
          code == 1 and "E syntax line 1:" in out, out + err)

    code, out, err = cli("preflight", "-c", "while True:\n    x = 1", "--strict")
    check("preflight --strict fails on infinite loop warning",
          code == 1 and "W infinite-loop line 1:" in out, out + err)

    code, out, err = cli("preflight", "-c", "bpy.ops.mesh.primitive_cube_add()")
    check("preflight warns on raw bpy.ops calls",
          code == 0 and "W raw-ops line 1:" in out, out + err)

    # --- Idea #239: lesson ---
    with tempfile.TemporaryDirectory() as directory:
        code, out, err = cli("lesson", directory=directory)
        check("lesson: starts empty", code == 0 and out.strip() == "no lessons", out + err)

        code, out, err = cli("lesson", "--add", "boolean", "apply scale before boolean",
                             directory=directory)
        check("lesson --add stores first entry",
              code == 0 and out.strip() == "saved [count=1] boolean: apply scale before boolean",
              out + err)

        code, out, err = cli("lesson", "--add", "boolean", "apply scale before boolean",
                             directory=directory)
        check("lesson --add increments count on duplicate",
              code == 0 and out.strip() == "saved [count=2] boolean: apply scale before boolean",
              out + err)

        code, out, err = cli("lesson", "--add", "camera", "use frame() after placing objects",
                             directory=directory)
        check("lesson --add stores second topic", code == 0 and "count=1" in out, out + err)

        code, out, err = cli("lesson", "boolean", directory=directory)
        check("lesson QUERY filters and shows count",
              code == 0 and "[2x] boolean: apply scale before boolean" in out and
              "camera" not in out, out + err)

        code, out, err = cli("lesson", "--clear", directory=directory)
        check("lesson --clear removes ledger",
              code == 0 and out.strip() == "lessons cleared", out + err)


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
            # --- Idea #229: dedup ---
            setup = (
                'clear(); '
                'add("cube", pbr("RedA", "#d03030"), "BoxA", loc=(-2, 0, 1)); '
                'add("cube", pbr("RedB", "#d03030"), "BoxB", loc=(2, 0, 1)); '
                'add("sphere", pbr("Blue", "#3070d0"), "Ball", loc=(0, 3, 1))'
            )
            code, out, err = cli("run", "-c", setup, directory=directory)
            check("dedup scene setup succeeds", code == 0, out + err)

            code, out, err = cli("dedup", "--dry-run", directory=directory)
            check("dedup --dry-run reports 1 duplicate mesh and 1 duplicate material",
                  code == 0 and "dry-run: deduped 1 meshes, 1 materials" in out and not err,
                  out + err)

            code, out, err = cli("run", "-c",
                                 'result = bpy.data.objects["BoxA"].data is '
                                 'bpy.data.objects["BoxB"].data',
                                 directory=directory)
            check("dedup --dry-run leaves meshes separate",
                  code == 0 and out.strip() == "false", out + err)

            code, out, err = cli("dedup", directory=directory)
            check("dedup links duplicate mesh and material",
                  code == 0 and out.strip() == "deduped 1 meshes, 1 materials" and not err,
                  out + err)

            code, out, err = cli("run", "-c",
                                 'result = (bpy.data.objects["BoxA"].data is '
                                 'bpy.data.objects["BoxB"].data) and '
                                 '(bpy.data.objects["BoxA"].data is not '
                                 'bpy.data.objects["Ball"].data)',
                                 directory=directory)
            check("dedup links BoxA and BoxB to same mesh while keeping Ball separate",
                  code == 0 and out.strip() == "true", out + err)

            code, out, err = cli("dedup", directory=directory)
            check("second dedup finds zero remaining duplicates",
                  code == 0 and out.strip() == "deduped 0 meshes, 0 materials", out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_offline()
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
