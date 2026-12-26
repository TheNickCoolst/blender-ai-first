"""Tests for Wave 44+ tools and official extension packs (Ideas 213-229, 251-259, 309).

    python3 tests/test_wave44.py /path/to/blender       # or a Python with the bpy module
"""
import ast
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
WORLD_BUILDER = os.path.join(ROOT, "packs", "world_builder")
PACKS = [
    os.path.join(ROOT, "packs", "archviz"),
    os.path.join(ROOT, "packs", "product_pack"),
    os.path.join(ROOT, "packs", "agent_ergo"),
    WORLD_BUILDER,
]


def run_py(script, *argv):
    done = subprocess.run([sys.executable, os.path.join(ROOT, script), *argv],
                          capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout, done.stderr


def client(*argv, extensions=None, directory=None, isolated=False):
    env = dict(os.environ)
    env.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
    if extensions:
        env["BLENDER_AI_FIRST_EXTENSIONS"] = os.pathsep.join(extensions)
    if isolated:
        env["BLENDER_AI_FIRST_EXTENSIONS_ONLY"] = "1"
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_tools():
    with tempfile.TemporaryDirectory() as tmp:
        ext_dir = os.path.join(tmp, "extensions")
        code, out, err = run_py("tools/ext_manager.py", "--ext-dir", ext_dir, "list")
        check("ext_manager list shows bundled packs",
              code == 0 and "archviz" in out and "product_pack" in out, out + err)

        code, out, err = run_py("tools/ext_manager.py", "--ext-dir", ext_dir, "install", "archviz")
        check("ext_manager install copies pack files",
              code == 0 and os.path.isfile(os.path.join(ext_dir, "archviz.blender.py")), out + err)

        code, out, err = run_py("tools/ext_manager.py", "--ext-dir", ext_dir, "disable", "archviz")
        check("ext_manager disable prefixes files with _disabled_",
              code == 0 and os.path.isfile(os.path.join(ext_dir, "_disabled_archviz.blender.py")),
              out + err)
        code, out, err = client("help", "window_frame", extensions=[ext_dir])
        check("disabled helpers disappear from help", code == 1 and "window_frame" in err, out + err)

        code, out, err = run_py("tools/ext_manager.py", "--ext-dir", ext_dir, "enable", "archviz")
        check("ext_manager enable restores files",
              code == 0 and os.path.isfile(os.path.join(ext_dir, "archviz.blender.py")), out + err)

        code, out, err = run_py("tools/ext_manager.py", "--ext-dir", ext_dir, "new", "demo_ext")
        check("ext_manager new scaffolds client, blender and manifest files",
              code == 0 and os.path.isfile(os.path.join(ext_dir, "demo_ext.py")) and
              os.path.isfile(os.path.join(ext_dir, "demo_ext.blender.py")) and
              os.path.isfile(os.path.join(ext_dir, "demo_ext.toml")), out + err)

        code, out, err = client("help", "window_frame", "demo_ext_hello", extensions=[ext_dir])
        check("enabled and scaffolded helpers have CLI help",
              code == 0 and "window_frame(" in out and "demo_ext_hello()" in out, out + err)
        code, out, err = client("help", "world_building", "world_cable", "neon_sign",
                                extensions=[WORLD_BUILDER], isolated=True)
        check("helper-only pack contributes help without any commands",
              code == 0 and "world_building(" in out and "neon_sign(" in out, out + err)

        stub_path = os.path.join(tmp, "kit.pyi")
        code, out, err = run_py("tools/gen_stubs.py", "-o", stub_path)
        ok_stub = False
        if code == 0 and os.path.isfile(stub_path):
            with open(stub_path, encoding="utf-8") as fh:
                stub_text = fh.read()
            ast.parse(stub_text)
            ok_stub = "def add(" in stub_text
        check("gen_stubs generates parseable kit.pyi with add()", ok_stub, out + err)

        docs_path = os.path.join(tmp, "index.html")
        code, out, err = run_py("tools/gen_docs_site.py", "-o", docs_path)
        ok_docs = False
        if code == 0 and os.path.isfile(docs_path):
            with open(docs_path, encoding="utf-8") as fh:
                html_text = fh.read()
            ok_docs = "pack:archviz" in html_text and "window_frame(" in html_text
        check("gen_docs_site generates searchable HTML including packs", ok_docs, out + err)


def test_packs_in_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = os.pathsep.join(PACKS)
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            code, out, err = client("archviz-room", extensions=PACKS, directory=directory)
            check("archviz-room builds walls, window, door and baseboard",
                  code == 0 and "archviz room 4.5x3.8x2.7m created" in out, out + err)

            code, out, err = client("product-stage", "--kind", "bottle", "--frames", "25",
                                    extensions=PACKS, directory=directory)
            check("product-stage creates cyclorama, bottle and turntable",
                  code == 0 and "product stage (bottle) ready" in out, out + err)
            code, out, err = client("run", "-c", "bpy.context.scene.frame_set(7)\n"
                                    "result = math.degrees(bpy.data.objects['HeroTurntable'].rotation_euler.z)",
                                    extensions=PACKS, directory=directory)
            check("turntable rotates 90 degrees in a quarter of its duration",
                  code == 0 and abs(json.loads(out) - 90.0) < 0.001, out + err)

            code, out, err = client("scene-tree", extensions=PACKS, directory=directory)
            check("scene-tree prints compact ASCII hierarchy",
                  code == 0 and "ArchWindow" in out and "HeroProduct" in out, out + err)

            code, out, err = client("inspect-obj", "HeroProduct", extensions=PACKS,
                                    directory=directory)
            ok_inspect = False
            if code == 0:
                parsed = json.loads(out)
                ok_inspect = parsed.get("name") == "HeroProduct" and parsed.get("parent") == "HeroTurntable"
            check("inspect-obj returns structured JSON profile", ok_inspect, out + err)

            code, out, err = client("find-obj", "arch", "door", extensions=PACKS,
                                    directory=directory)
            check("find-obj matches objects with multiple tokens",
                  code == 0 and "ArchDoor" in out, out + err)

            code, out, err = client("scene-note", "Check", "lighting", "later",
                                    extensions=PACKS, directory=directory)
            check("scene-note persists notes in scene",
                  code == 0 and "Check lighting later" in out, out + err)

            wb_code = (
                "b = world_building(floors=3, floor_h=2.8, name='Tower')\n"
                "c = world_cable((0, 0, 3), (4, 0, 3), sag=0.5, name='Wire')\n"
                "n = neon_sign('AI', color='#808080', name='Sign')\n"
                "em = next(node for node in n.active_material.node_tree.nodes if node.type == 'EMISSION')\n"
                "result = [b.name, c.name, n.name, round(em.inputs['Color'].default_value[0], 4)]\n"
            )
            code, out, err = client("run", "-c", wb_code, extensions=PACKS, directory=directory)
            check("world_builder creates a tower, cable and scene-linear neon sign",
                  code == 0 and json.loads(out) == ["Tower", "Wire", "Sign", 0.2159], out + err)
            code, out, err = client("run", "-c", "result = town(blocks=(1, 1), lots=1, parks=0).name",
                                    extensions=PACKS, directory=directory)
            check("town can still call the kit building helper with world_builder enabled",
                  code == 0 and json.loads(out) == "Town", out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_tools()
    test_packs_in_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
