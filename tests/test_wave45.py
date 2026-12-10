"""Tests for the Wave 45 architecture extension pack (packs/wave45).

    python3 tests/test_wave45.py /path/to/blender
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "wave45")


def client(*argv, directory=None):
    """Run client.py with packs/wave45 enabled."""
    env = dict(os.environ)
    env["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_without_blender():
    code, out, err = client("help", "arch-building", "floorplan", "bridge")
    check("help lists wave45 commands and helpers",
          code == 0 and "arch-building" in out and "floorplan(" in out and "bridge(" in out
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
                "fp = floorplan([{'name': 'A', 'x': 0, 'y': 0, 'w': 4, 'd': 3},"
                " {'name': 'B', 'x': 4, 'y': 0, 'w': 3, 'd': 3}]);"
                "result = len(fp.children)",
                directory=directory)
            check("floorplan() builds multi-room slabs and walls",
                  code == 0 and int(out.strip()) == 10, out + err)

            code, out, err = client(
                "run", "-c",
                "r = [roof(style=s, name='Roof_' + s).name for s in ('gable', 'hip', 'shed', 'flat')];"
                "result = len(r)",
                directory=directory)
            check("roof() supports gable, hip, shed and flat",
                  code == 0 and int(out.strip()) == 4, out + err)

            code, out, err = client(
                "run", "-c",
                "w = window(panes=(2, 2)); d = door(open=45);"
                "result = (len(w.children), len(d.children))",
                directory=directory)
            check("window() and door() build frames, glass and hinged leaf",
                  code == 0 and "[8, 4]" in out, out + err)

            code, out, err = client("arch-building", "--floors", "3", "--name", "TowerA",
                                    directory=directory)
            check("arch-building creates parametric building",
                  code == 0 and "TowerA (" in out and not err, out + err)

            code, out, err = client(
                "run", "-c",
                "rd = road([(0, 0, 0), (10, 0, 0), (10, 10, 0)]);"
                "ix = intersection(arms=4);"
                "result = (len(rd.children) >= 6, len(ix.children) >= 10)",
                directory=directory)
            check("road() and intersection() build segments, sidewalks and crosswalks",
                  code == 0 and "[true, true]" in out, out + err)

            code, out, err = client(
                "run", "-c",
                "bs = [len(bridge(style=s, name='Br_' + s).children) for s in ('arch', 'beam', 'suspension')];"
                "result = all(n >= 5 for n in bs)",
                directory=directory)
            check("bridge() supports arch, beam and suspension",
                  code == 0 and out.strip() == "true", out + err)

            code, out, err = client("arch-city", "--count", "4", "--name", "Downtown",
                                    directory=directory)
            check("arch-city creates buildings and street lamps",
                  code == 0 and "Downtown (" in out and not err, out + err)

            for rtype in ("office", "living", "kitchen", "bedroom"):
                code, out, err = client("arch-room-dress", rtype, "--name", "Room_" + rtype,
                                        directory=directory)
                check("arch-room-dress furnishes " + rtype,
                      code == 0 and ("Room_" + rtype) in out and not err, out + err)

            code, out, err = client(
                "run", "-c",
                "c = curtain(folds=6); rg = rug();"
                "w = wire([(0, 0, 3), (3, 0, 3), (6, 0, 3)], sag=0.3);"
                "result = (len(c.children), len(rg.children), len(w.data.splines[0].points))",
                directory=directory)
            check("curtain(), rug() and wire() build meshes and multi-span curve",
                  code == 0 and "[2, 2, 25]" in out, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_without_blender()
    test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
