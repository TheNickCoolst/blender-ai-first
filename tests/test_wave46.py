"""Tests for the Wave 46 hard-surface & mechanics extension pack (packs/wave46).

    python3 tests/test_wave46.py /path/to/blender
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "wave46")


def client(*argv, directory=None):
    """Run client.py with packs/wave46 enabled."""
    env = dict(os.environ)
    env["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_without_blender():
    code, out, err = client("help", "hs-gear", "panel_cut", "loft")
    check("help lists wave46 commands and helpers",
          code == 0 and "hs-gear" in out and "panel_cut(" in out and "loft(" in out
          and not err, out + err)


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
            code, out, err = client(
                "run", "-c",
                "before = len(bpy.data.objects['Cube'].data.polygons);"
                "panel_cut('Cube', thickness=0.1, depth=0.05);"
                "after = len(bpy.data.objects['Cube'].data.polygons);"
                "result = (before, after, after > before)",
                directory=directory)
            check("panel_cut() insets faces on Cube",
                  code == 0 and "true" in out.lower(), out + err)

            code, out, err = client(
                "run", "-c",
                "g = greeble('Cube', count=6, height=0.05);"
                "result = len(g)",
                directory=directory)
            check("greeble() adds surface-aligned detail boxes",
                  code == 0 and int(out.strip()) == 6, out + err)

            code, out, err = client(
                "run", "-c",
                "arr = array_linear('Cube', count=4, offset=(2, 0, 0), scale_step=0.9);"
                "result = len(arr)",
                directory=directory)
            check("array_linear() creates progressive linked copies",
                  code == 0 and int(out.strip()) == 4, out + err)

            code, out, err = client("hs-gear", "--teeth", "12", "--name", "Cog12",
                                    directory=directory)
            check("hs-gear creates parametric toothed gear",
                  code == 0 and "Cog12 (" in out and not err, out + err)

            code, out, err = client("hs-bolt", "--name", "M8Bolt", directory=directory)
            check("hs-bolt creates hex bolt assembly",
                  code == 0 and "M8Bolt (2 parts)" in out and not err, out + err)

            code, out, err = client("hs-spring", "--turns", "5", "--name", "Coil5",
                                    directory=directory)
            check("hs-spring creates 3D helix curve",
                  code == 0 and "Coil5 (" in out and not err, out + err)

            for kind in ("box", "bottle", "can", "tube"):
                code, out, err = client("hs-packaging", kind, "--name", "Pack_" + kind,
                                        directory=directory)
                check("hs-packaging builds " + kind,
                      code == 0 and ("Pack_" + kind) in out and not err, out + err)

            code, out, err = client(
                "run", "-c",
                "s = sign(name='OpenSign');"
                "n = neon([(0, 0, 1), (1, 0, 1), (1, 0, 2)], name='NeonTube');"
                "result = (len(s.children), len(n.data.splines[0].points))",
                directory=directory)
            check("sign() and neon() create illuminated geometry",
                  code == 0 and "[2, 3]" in out, out + err)

            code, out, err = client(
                "run", "-c",
                "prof = [(-0.2, -0.2), (0.2, -0.2), (0.2, 0.2), (-0.2, 0.2)];"
                "sw = sweep(prof, [(0, 0, 0), (0, 0, 1), (1, 0, 2)], name='SwPipe');"
                "result = (len(sw.data.vertices), len(sw.data.polygons))",
                directory=directory)
            check("sweep() and loft() skin profile along 3D path",
                  code == 0 and "[12, 10]" in out, out + err)

            code, out, err = client(
                "run", "-c",
                "retopo_quad('Cube', voxel_size=0.1);"
                "result = 'RetopoQuad' in bpy.data.objects['Cube'].modifiers",
                directory=directory)
            check("retopo_quad() attaches Voxel Remesh modifier",
                  code == 0 and out.strip() == "true", out + err)

            code, out, err = client("hs-lod", "Cog12", "--ratios", "0.5,0.2",
                                    directory=directory)
            check("hs-lod creates LOD chain",
                  code == 0 and "Cog12_LOD1" in out and "Cog12_LOD2" in out and not err,
                  out + err)

            code, out, err = client(
                "run", "-c",
                "orig = {'Cube': (0, 0, 0)};"
                "bpy.data.objects['Cube'].location = (0, 0, 3);"
                "ln = explode_lines(orig);"
                "result = len(ln.data.splines)",
                directory=directory)
            check("explode_lines() creates leader spline",
                  code == 0 and int(out.strip()) == 1, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_without_blender()
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
