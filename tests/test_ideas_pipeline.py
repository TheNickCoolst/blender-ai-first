"""Ideas 291 to 310 (waves 52 and 53): review, streaming, extensions and pipeline.

    python3 tests/test_ideas_pipeline.py /path/to/blender

The no-Blender block checks the extension installer, gui/stream.py and
tools/scene_live.py; then one headless Blender drives the helpers and commands of
extensions/wave52.blender.py and wave53.blender.py through client.py.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, plain, start, stop  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
SCENE = '''
clear(1)
add("plane", pbr("GroundM", "#7a7a7a"), "Ground", scale=(10, 10, 1), size=1)
add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1))
add("sphere", pbr("Blue", "#2e6fd8"), "Ball", loc=(2.5, 0, 1))
light("SUN", "Sun", 3.0, rot=(50, 0, 30))
world("#888888", 0.5)
camera((0, -8, 2.5), (0.4, 0, 1))
render_setup(320, 180, samples=4)
'''


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, plain(out.getvalue() + err.getvalue())


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def value(code):
    lines = [line for line in run(code).splitlines() if line.strip()]
    for line in reversed(lines):
        if line[:1] in '{"[0123456789-tfn':
            try:
                return json.loads(line)
            except ValueError:
                continue
    raise ValueError("no JSON value in %r" % "\n".join(lines[-3:])[:300])


def test_without_blender(directory):
    os.chdir(directory)
    # --- idea 297: ext install / list / remove from a local git repository ---
    source = os.path.join(directory, "hello2-repo")
    os.makedirs(source)
    with open(os.path.join(source, "hello2.py"), "w", encoding="utf-8") as fh:
        fh.write('@command("hello2", help="a test extension", blender=False)\n'
                 'def hello2(args, blender, out):\n    out("hello from hello2")\n')
    with open(os.path.join(source, "hello2.blender.py"), "w", encoding="utf-8") as fh:
        fh.write('def hello2_text():\n    return "hi"\n')
    for command in (["git", "init", "-q"], ["git", "add", "."],
                    ["git", "-c", "user.name=Test", "-c", "user.email=t@example.com",
                     "commit", "-q", "-m", "hello2"]):
        subprocess.run(command, cwd=source, check=True, capture_output=True)
    code, text = cli("ext", "install", source, "--name", "hello2")
    folder = os.path.join(directory, "extensions")
    check("idea 297 ext install: clones an extension into <session>/extensions",
          code == 0 and os.path.isfile(os.path.join(folder, "hello2.py"))
          and os.path.isfile(os.path.join(folder, "hello2.blender.py"))
          and "installed hello2" in text, text.strip()[:140])
    code, text = cli("ext", "list")
    check("idea 297 ext list: shows the installed extension", code == 0 and "hello2" in text,
          text.strip().splitlines()[0])
    import clientlib
    loaded_flag, extensions = clientlib._EXTENSIONS_LOADED, clientlib.EXTENSIONS
    clientlib._EXTENSIONS_LOADED = []
    clientlib.EXTENSIONS = {}
    try:
        loaded = clientlib.load_extensions()
        check("idea 297 an installed extension is loaded as a command",
              "hello2" in loaded and loaded["hello2"].origin == "hello2", repr(sorted(loaded)))
    finally:
        clientlib._EXTENSIONS_LOADED = loaded_flag
        clientlib.EXTENSIONS = extensions
    code, text = cli("ext", "remove", "hello2")
    check("idea 297 ext remove: deletes the installed files",
          code == 0 and not os.path.exists(os.path.join(folder, "hello2.py")), text.strip())

    # --- idea 295: gui/stream.py (MJPEG server) ---
    sys.path.insert(0, os.path.join(ROOT, "gui"))
    import stream
    frames = os.path.join(directory, "stream-frames")
    os.makedirs(frames)
    older = os.path.join(frames, "a.jpg")
    newer = os.path.join(frames, "b.jpg")
    with open(older, "wb") as fh:
        fh.write(b"\xff\xd8old")
    time.sleep(0.02)
    with open(newer, "wb") as fh:
        fh.write(b"\xff\xd8new")
    os.utime(older, (time.time() - 5, time.time() - 5))
    check("idea 295 stream.newest_frame picks the newest picture",
          stream.newest_frame(frames) == newer, str(stream.newest_frame(frames)))
    server = stream.serve(frames, host="127.0.0.1", port=0, fps=5)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        import urllib.request
        port = server.server_address[1]
        with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=5) as answer:
            page = answer.read().decode("utf-8")
        check("idea 295 stream serves the viewer page on /", "MJPEG stream" in page
              and "/stream" in page, page[:60])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)

    # --- idea 300: tools/scene_live.py ---
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import scene_live
    fake = os.path.join(directory, "fake_client.py")
    with open(fake, "w", encoding="utf-8") as fh:
        fh.write("import sys\nprint('built', sys.argv[2])\n")
    scene_file = os.path.join(directory, "scene.yaml")
    with open(scene_file, "w", encoding="utf-8") as fh:
        fh.write("fps: 24\n")
    buf = io.StringIO()
    code = scene_live.watch(scene_file, fake, interval=0.05, once=True, out=buf)
    check("idea 300 scene_live: one build run with --once returns 0 and prints ok",
          code == 0 and "[ok]" in buf.getvalue() and "built" in buf.getvalue(),
          buf.getvalue().strip()[:120])


def test_pipeline(directory):
    run(NEW_FILE)
    run(SCENE)

    # --- wave 52: review ---
    look = os.path.join(directory, "look.png")
    run("aif_look(%r, width=320, fast=True)" % look)
    picked = value("result = pick_prompt(160, 90, width=320)")
    check("idea 291 pick_prompt: the pixel in the middle returns an object and a prompt line",
          picked["object"] is not None and picked["prompt"].startswith("Object ")
          and len(picked["point"]) == 3, repr(picked))
    code, text = cli("click-prompt", "160", "90", "--width", "320")
    check("command click-prompt prints the prompt line", code == 0 and "Object " in text,
          text.strip().splitlines()[0])

    run("bpy.context.scene.timeline_markers.new('S1', frame=1)")
    run("m = bpy.context.scene.timeline_markers.new('S2', frame=10);"
        " m.camera = bpy.context.scene.camera")
    info = value("result = timeline_info()")
    check("idea 292 timeline_info: markers, shots split by markers, cameras, fps",
          len(info["markers"]) == 2 and len(info["shots"]) == 2
          and info["shots"][0]["start"] == 1 and info["shots"][1]["camera"] == "Camera",
          repr(info)[:180])
    timeline_path = os.path.join(directory, "timeline.html")
    run("result = timeline_html(%r)" % timeline_path)
    with open(timeline_path, encoding="utf-8") as fh:
        page = fh.read()
    check("idea 292 timeline_html: self-contained scrubber HTML with slider and shots",
          "<input" in page and "slider" in page and "S1" in page and "data" not in
          page.split("<script>")[0][:0], "%d bytes" % len(page))
    code, text = cli("timeline", "--to", timeline_path)
    check("command timeline writes the scrubber", code == 0 and "timeline:" in text,
          text.strip())

    graph = value("result = node_graph()")
    check("idea 294 node_graph: nodes and links of a material",
          len(graph["nodes"]) >= 2 and len(graph["links"]) >= 1 and graph["material"],
          repr(graph)[:160])
    nodes_path = os.path.join(directory, "nodes.html")
    value("result = nodes_html(%r)" % nodes_path)
    with open(nodes_path, encoding="utf-8") as fh:
        nodes_page = fh.read()
    check("idea 294 nodes_html: HTML with SVG links and node boxes",
          "<svg" in nodes_page and 'class="node"' in nodes_page, "%d bytes" % len(nodes_page))
    code, text = cli("nodes-web", nodes_path)
    check("command nodes-web writes the viewer", code == 0 and "nodes:" in text,
          text.strip())

    second = os.path.join(directory, "look2.png")
    run("aif_look(%r, width=320, fast=True)" % second)
    diff_path = os.path.join(directory, "diff.html")
    value("result = diff_html(%r, %r, %r)" % (look, second, diff_path))
    with open(diff_path, encoding="utf-8") as fh:
        diff_page = fh.read()
    check("idea 293 diff_html: HTML with two embedded pictures and a slider",
          "data:image/png;base64," in diff_page and 'type="range"' in diff_page,
          "%d bytes" % len(diff_page))
    code, text = cli("diff-web", look, second, diff_path)
    check("command diff-web writes the slider", code == 0 and "diff:" in text, text.strip())

    made = value("result = pin(1.0, 2.0, 3.0, text='move this')")
    all_pins = value("result = pins()")
    check("idea 299 pin/pins: a marker object with the comment in the scene",
          made["object"] == "Pin_01" and all_pins[0]["text"] == "move this"
          and all_pins[0]["point"] == [1.0, 2.0, 3.0], repr(all_pins))
    code, text = cli("pin", "0", "0", "1", "--text", "second")
    check("command pin adds a second pin", code == 0 and "Pin_02" in text, text.strip())

    # --- wave 53: export and delivery ---
    web = value("result = export_web(path=%r)" % os.path.join(directory, "web", "scene.glb"))
    with open(web["html"], encoding="utf-8") as fh:
        web_page = fh.read()
    check("idea 301 export_web: a GLB and a model-viewer HTML snippet",
          os.path.exists(web["glb"]) and web["bytes"] > 100 and "model-viewer" in web_page
          and 'src="scene.glb"' in web_page, repr(web))

    viewer = value("result = product_viewer(path=%r, frames=4, width=96)"
                   % os.path.join(directory, "pv", "index.html"))
    frame_files = [name for name in os.listdir(viewer["folder"]) if name.endswith(".png")]
    check("idea 302 product_viewer: turntable frames and a drag-to-turn HTML page",
          viewer["frames"] == 4 and len(frame_files) == 4
          and os.path.isfile(viewer["html"]), repr(frame_files))

    brand_path = os.path.join(directory, "brand.yaml")
    value("result = brand_init('Acme', primary='#112233', secondary='#cc8800',"
          " path=%r)" % brand_path)
    applied = value("result = brand_apply(path=%r)" % brand_path)
    check("idea 304 brand_init/brand_apply: brand.yaml, Brand_* materials and BrandSun",
          os.path.exists(brand_path) and applied["brand"] == "Acme"
          and applied["materials"]["primary"] == "Brand_Primary"
          and value("result = bpy.data.objects['BrandSun'].type") == "LIGHT"
          and value("result = bpy.data.materials['Brand_Primary'].name") == "Brand_Primary",
          repr(applied))

    splat = value("result = splat_rig(views=4, path=%r)"
                  % os.path.join(directory, "splat.json"))
    with open(splat["json"], encoding="utf-8") as fh:
        poses = json.load(fh)
    check("idea 305 splat_rig: a ring of views plus top view with poses JSON",
          splat["views"] == 5 and len(poses["poses"]) == 5
          and poses["intrinsics"]["sensor_mm"] == 36.0, repr(splat)[:160])

    obj_path = os.path.join(directory, "tri.obj")
    with open(obj_path, "w", encoding="utf-8") as fh:
        fh.write("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    cad = value("result = import_cad(%r)" % obj_path)
    check("idea 306 import_cad: imports an OBJ mesh and lists the new objects",
          cad["importer"] == "wm.obj_import" and cad["count"] >= 1, repr(cad))

    signed = value("import datetime\nresult = s3_sign('PUT',"
                   " 'https://examplebucket.s3.amazonaws.com/test.txt',"
                   " {'content-type': 'text/plain'}, 'UNSIGNED-PAYLOAD',"
                   " 'AKIAIOSFODNN7EXAMPLE', 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY',"
                   " 'us-east-1', now=datetime.datetime(2013, 5, 24,"
                   " tzinfo=datetime.timezone.utc))")
    check("idea 307 s3_sign: AWS4-HMAC-SHA256 Authorization with scope and signature",
          signed["Authorization"].startswith(
              "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/"
              "aws4_request, SignedHeaders=content-type;host;x-amz-content-sha256;"
              "x-amz-date, Signature=")
          and len(signed["Authorization"].split("Signature=")[-1]) == 64,
          signed["Authorization"][:150])

    with open(os.path.join(directory, "usage-999999.json"), "w", encoding="utf-8") as fh:
        json.dump({"session": "x", "commands": 10, "written": 4000, "read": 2000,
                   "pictures": 2, "pixels": 500000, "requests": 7}, fh)
    report = value("result = cost_report()")
    tokens = (report["written"] + report["read"]) // 4 + report["pictures"] * 850
    check("idea 308 cost_report: sums usage-*.json into tokens and USD",
          report["commands"] >= 10 and report["files"] >= 2
          and report["written"] >= 4000 and report["read"] >= 2000
          and abs(report["estimated_tokens"] - tokens) <= 1
          and abs(report["estimated_usd"] - round(tokens / 1000000.0 * 3.0, 4)) < 1e-6,
          repr(report))
    code, text = cli("cost-report")
    check("command cost-report prints the totals", code == 0
          and "estimated tokens:" in text and "commands:" in text,
          text.strip().splitlines()[-1][:100])

    usd = value("result = usd_layer(path=%r, export=False,"
                " attributes={'purpose': 'preview', 'layer': 3})"
                % os.path.join(directory, "usd", "scene.usda"))
    with open(usd["usda"], encoding="utf-8") as fh:
        usd_text = fh.read()
    check("idea 309 usd_layer: overlay .usda sublayers the base and sets custom attributes",
          os.path.exists(usd["base"]) and "@scene_base.usda@" in usd_text
          and "subLayers" in usd_text and 'custom layer = 3' in usd_text
          and 'custom purpose = "preview"' in usd_text, usd_text[:200])

    first = os.path.join(directory, "repro1.zip")
    second_zip = os.path.join(directory, "repro2.zip")
    a = value("result = repro_archive(out=%r, files=[%r, %r])"
              % (first, obj_path, brand_path))
    b = value("result = repro_archive(out=%r, files=[%r, %r])"
              % (second_zip, obj_path, brand_path))
    import zipfile
    with zipfile.ZipFile(first) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
    check("idea 310 repro_archive: same input gives the same sha256; manifest and files "
          "inside",
          a["sha256"] == b["sha256"] and names == sorted(names)
          and "manifest.json" in names and "tri.obj" in names
          and manifest["scene"]["objects"], repr(a)[:160])

    frame_dir = os.path.join(directory, "timelapse")
    os.makedirs(frame_dir)
    run("aif_look(%r, width=160, fast=True); aif_look(%r, width=160, fast=True)"
        % (os.path.join(frame_dir, "0001.png"), os.path.join(frame_dir, "0002.png")))
    video = os.path.join(directory, "timelapse.mp4")
    code, text = cli("timelapse", frame_dir, video, "--fps", "6")
    check("idea 298 timelapse: encodes the frames of a folder into a video",
          code == 0 and os.path.exists(video) and os.path.getsize(video) > 500
          and "timelapse:" in text, text.strip()[-120:])

    code, text = cli("help", "pin")
    check("help pin shows the idea commands and helpers of the pipeline extension",
          code == 0 and "3D review pin" in text, text.strip()[:100])


def test_batch_variants(directory):
    csv_path = os.path.join(directory, "variants.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        fh.write("name,shape,color,x\nv1,sphere,#c0392b,-1\nv2,cube,#2e6fd8,1\n")
    outdir = os.path.join(directory, "variants")
    code, text = cli("batch-variants", csv_path, outdir)
    files = sorted(name for name in os.listdir(outdir) if name.endswith(".yaml"))
    with open(os.path.join(outdir, "v1.yaml"), encoding="utf-8") as fh:
        brief = fh.read()
    with open(os.path.join(outdir, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    check("idea 303 batch-variants: one brief YAML per CSV row plus manifest.json",
          code == 0 and files == ["v1.yaml", "v2.yaml"] and "add: sphere" in brief
          and "#c0392b" in brief and len(manifest["variants"]) == 2, text.strip()[:140])


def main():
    saved = {key: os.environ.get(key) for key in ("BLENDER_AI_FIRST_DIR",
                                                  "BLENDER_AI_FIRST_PORT")}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            test_without_blender(directory)
            test_batch_variants(directory)
            try:
                blender = blender_path()
            except SystemExit:
                from harness import skip
                skip("the Blender side of ideas 291 to 310",
                     "no Blender path and none on the PATH")
                return finish()
            if not os.path.exists(blender):
                from harness import skip
                skip("the Blender side of ideas 291 to 310", "no Blender at " + blender)
                return finish()
            process, _session = start(blender, directory)
            try:
                os.chdir(directory)
                test_pipeline(directory)
            finally:
                stop(process)
        finally:
            for key, old in saved.items():
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
    return finish()


if __name__ == "__main__":
    sys.exit(main())
