"""Headless tests for Wave 53 pipeline pack & DevOps tools (Ideas 301-310).

    python3 tests/test_wave53.py /path/to/blender       # or a Python with the bpy module
"""
import json
import os
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "pipeline")


def run_py(script, *argv):
    done = subprocess.run([sys.executable, os.path.join(ROOT, script), *argv],
                          capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout, done.stderr


def client(*argv, extensions=None, directory=None):
    env = dict(os.environ)
    env.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
    if extensions:
        env["BLENDER_AI_FIRST_EXTENSIONS"] = os.pathsep.join(extensions)
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_devops_tools():
    with tempfile.TemporaryDirectory() as tmp:
        sample = os.path.join(tmp, "clip.mp4")
        with open(sample, "wb") as fh:
            fh.write(b"fake-mp4-bytes")
        code, out, err = run_py(
            "tools/s3_upload.py", sample,
            "--bucket", "renders",
            "--endpoint", "https://example.r2.cloudflarestorage.com",
            "--access-key", "AKIAEXAMPLE",
            "--secret-key", "SECRETEXAMPLE",
            "--dry-run",
        )
        ok_s3 = code == 0 and json.loads(out).get("dry_run") is True and "renders/clip.mp4" in out
        check("s3_upload.py signs AWS SigV4 request in --dry-run mode", ok_s3, out + err)

        notes = os.path.join(tmp, "release_notes.md")
        code, out, err = run_py("tools/release_bot.py", "--version", "1.2.3", "--notes-out", notes)
        ok_rel = (code == 0 and json.loads(out).get("tag") == "v1.2.3" and
                  os.path.isfile(notes))
        check("release_bot.py generates versioned release notes", ok_rel, out + err)


def test_wave53_in_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        usd_path = os.path.join(directory, "scene.usda")
        glb_path = os.path.join(directory, "web", "model.glb")
        zip_path = os.path.join(directory, "bundle.zip")

        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            setup_code = """
import bmesh
m = bpy.data.meshes.new('HiMesh')
bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
bm.to_mesh(m)
bm.free()
ob = bpy.data.objects.new('HeroSphere', m)
bpy.context.collection.objects.link(ob)

r_usd = export_usd({usd!r})
r_imp = import_usd({usd!r})
r_adap = adaptive_sample_stop(target_noise=0.02, min_samples=16, max_samples=256,
                              measured_noise=0.04, current_samples=32)
result = {
    'usd_bytes': r_usd['bytes'],
    'imp_count': len(r_imp['imported_objects']),
    'rec_samples': r_adap['recommended_samples'],
}
""".format(usd=usd_path)
            code, out, err = client("run", "-c", setup_code, extensions=[PACK], directory=directory)
            ok_core = False
            if code == 0:
                d = json.loads(out)
                ok_core = d.get("usd_bytes", 0) > 0 and d.get("rec_samples") == 128
            check("export_usd, import_usd and adaptive_sample_stop work", ok_core, out + err)

            code, out, err = client("set-seed", "1337", extensions=[PACK], directory=directory)
            check("set-seed CLI sets reproducible seed",
                  code == 0 and json.loads(out).get("seed") == 1337, out + err)

            code, out, err = client("gen-lods", "HeroSphere", "--levels", "1.0,0.5,0.2",
                                    extensions=[PACK], directory=directory)
            ok_lods = False
            if code == 0:
                lods = json.loads(out)
                ok_lods = len(lods) == 3 and lods[2]["polys"] < lods[0]["polys"]
            check("gen-lods CLI creates progressively decimated LODs", ok_lods, out + err)

            code, out, err = client("export-web", glb_path, "--no-draco",
                                    extensions=[PACK], directory=directory)
            ok_web = False
            if code == 0:
                w = json.loads(out)
                ok_web = w.get("bytes", 0) > 0 and os.path.isfile(w.get("viewer_html", ""))
            check("export-web CLI exports .glb and standalone index.html viewer", ok_web, out + err)

            code, out, err = client("pack-project", zip_path, extensions=[PACK], directory=directory)
            ok_pack = False
            if code == 0 and os.path.isfile(zip_path):
                with zipfile.ZipFile(zip_path) as zf:
                    names = zf.namelist()
                ok_pack = "scene.blend" in names and "manifest.json" in names
            check("pack-project CLI bundles scene.blend and manifest.json", ok_pack, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_devops_tools()
    test_wave53_in_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
