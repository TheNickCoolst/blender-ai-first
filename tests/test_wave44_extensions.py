"""Tests for the Wave 44 extensions pack (ideas #227 mem, #231 spatial, #237 note).

    python3 tests/test_wave44_extensions.py /path/to/blender   # or a Python with bpy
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
    code, out, err = cli("help", "note", "spatial", "mem")
    check("help lists note, spatial and mem commands",
          code == 0 and "note " in out and "spatial " in out and "mem " in out and not err,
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
            # --- Idea #237: note (semantic scene memory) ---
            code, out, err = cli("note", directory=directory)
            check("note: empty scene starts with no notes",
                  code == 0 and out.strip() == "no notes" and not err, out + err)

            code, out, err = cli("note", "style", "warm", "studio", directory=directory)
            check("note: stores multi-word note",
                  code == 0 and out.strip() == "style: warm studio" and not err, out + err)

            code, out, err = cli("note", "lighting", "key from left", directory=directory)
            check("note: stores second note",
                  code == 0 and out.strip() == "lighting: key from left" and not err, out + err)

            code, out, err = cli("checkpoint", "with-notes", directory=directory)
            check("checkpoint saves scene with notes", code == 0, out + err)

            code, out, err = cli("note", "--clear", directory=directory)
            check("note --clear clears all notes",
                  code == 0 and out.strip() == "notes cleared", out + err)

            code, out, err = cli("restore", "with-notes", directory=directory)
            check("restore brings back checkpoint", code == 0, out + err)

            code, out, err = cli("note", "style", directory=directory)
            check("note: survives checkpoint and restore",
                  code == 0 and out.strip() == "style: warm studio", out + err)

            code, out, err = cli("note", "--delete", "lighting", directory=directory)
            check("note --delete removes a single note",
                  code == 0 and out.strip() == "deleted lighting", out + err)

            # --- Idea #231: spatial (semantic spatial queries) ---
            setup = (
                'clear(); '
                'add("cube", pbr("Red", "#d03030"), "LeftBox", loc=(-3, 0, 1)); '
                'add("cube", pbr("Blue", "#3070d0"), "CenterBox", loc=(0, 0, 1)); '
                'add("cube", pbr("Green", "#30a050"), "TopBox", loc=(0, 0, 3))'
            )
            code, out, err = cli("run", "-c", setup, directory=directory)
            check("spatial scene setup succeeds", code == 0, out + err)

            code, out, err = cli("spatial", "TopBox", directory=directory)
            check("spatial TopBox detects above and touching CenterBox",
                  code == 0 and "CenterBox: touching, above (0.000m)" in out and not err,
                  out + err)

            code, out, err = cli("run", "-c", "result = spatial('LeftBox', near=2.5)",
                                 directory=directory)
            data = json.loads(out) if code == 0 else {}
            neighbors = {n["name"]: n for n in data.get("neighbors", [])}
            check("spatial('LeftBox', near=2.5) finds CenterBox to its right and excludes TopBox",
                  code == 0 and "CenterBox" in neighbors and "TopBox" not in neighbors and
                  "left_of" in neighbors["CenterBox"]["relations"], out + err)

            # --- Idea #227: mem (geometry & datablock profiler) ---
            code, out, err = cli("mem", "--top", "5", directory=directory)
            check("mem reports totals, meshes and unused counts",
                  code == 0 and "totals:" in out and "meshes:" in out and "unused:" in out and
                  not err, out + err)

            code, out, err = cli("run", "-c",
                                 'bpy.data.meshes.new("OrphanMesh"); result = mem_top(5)',
                                 directory=directory)
            mem_data = json.loads(out) if code == 0 else {}
            check("mem_top counts orphan meshes as unused",
                  code == 0 and mem_data.get("unused", {}).get("meshes", 0) >= 1 and
                  mem_data.get("total_verts", 0) >= 24, out + err)

            # --- Batch execution via `do` ---
            code, out, err = cli("do", "note style; spatial; mem --top 2", directory=directory)
            check("do runs all three extension commands in one call",
                  code == 0 and "style: warm studio" in out and "LeftBox" in out and
                  "totals:" in out, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_help()
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
