"""Regression tests for developer tooling, live streaming, and extension fixes.

Runs completely headless without Blender:
    python3 tests/test_tools_and_fixes.py
"""
import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "gui"))

from harness import check, finish  # noqa: E402
import client  # noqa: E402
import clientlib  # noqa: E402
import ext_manager  # noqa: E402
import gen_docs_site  # noqa: E402
import gen_stubs  # noqa: E402
import scene_live  # noqa: E402
import stream  # noqa: E402


def _cli(*argv, env_extra=None):
    saved = {}
    if env_extra:
        for k, v in env_extra.items():
            saved[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = client.main(list(argv))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return code, out.getvalue(), err.getvalue()


def test_gen_stubs():
    sources = gen_stubs.default_sources(include_extensions=False)
    text = gen_stubs.extract_stubs(sources, include_docs=True)
    ast.parse(text, filename="kit.pyi")
    defs = [l for l in text.splitlines() if l.startswith(("def ", "async def ", "class "))]
    check("gen_stubs covers kit_*.py + qc.py (>200 symbols) and emits valid Python",
          len(defs) > 200 and "def add(" in text and "def qc_scene(" in text and '"""' in text,
          "defs={}".format(len(defs)))

    ext_text = gen_stubs.extract_stubs(gen_stubs.default_sources(include_extensions=True))
    ext_defs = [l for l in ext_text.splitlines() if l.startswith(("def ", "async def ", "class "))]
    check("gen_stubs --extensions adds extension helpers",
          len(ext_defs) > len(defs) and "def card(" in ext_text,
          "core={} ext={}".format(len(defs), len(ext_defs)))

    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, "kit.pyi")
        rc1 = gen_stubs.main(["-o", out_path])
        rc2 = gen_stubs.main(["--check", "-o", out_path])
        with open(out_path, "a", encoding="utf-8") as fh:
            fh.write("# stale\n")
        rc3 = gen_stubs.main(["--check", "-o", out_path])
        check("gen_stubs --check passes when fresh and fails when stale",
              rc1 == 0 and rc2 == 0 and rc3 == 1, str((rc1, rc2, rc3)))


def test_gen_docs_site():
    entries = gen_docs_site.gather_default_entries()
    groups = {e["group"] for e in entries}
    check("gen_docs_site indexes kit_*.py, qc, extensions, cli:ext, and packs",
          len(entries) > 300 and {"kit", "qc", "extension", "cli:ext"} <= groups,
          "count={} groups={}".format(len(entries), sorted(groups)))
    page = gen_docs_site.build_html([
        {"group": "kit", "name": "xss", "sig": "xss(a=<tag>)",
         "doc": "<script>alert(1)</script>", "full_doc": "line1\n<img src=x>",
         "source": "kit_test.py"},
    ])
    check("gen_docs_site escapes HTML and includes filter chips & shortcuts",
          "<script>alert(1)</script>" not in page and
          "&lt;script&gt;alert(1)&lt;/script&gt;" in page and
          'class="chip' in page and "press / to search" in page and
          'class="copy"' in page and 'id="theme"' in page and "focusHash()" in page,
          page[:160])

    with tempfile.TemporaryDirectory() as tmp:
        out_html = os.path.join(tmp, "index.html")
        out_json = os.path.join(tmp, "index.json")
        rc = gen_docs_site.main(["-o", out_html, "--json", out_json])
        with open(out_json, encoding="utf-8") as fh:
            jdata = json.load(fh)
        check("gen_docs_site --json exports structured entry index",
              rc == 0 and jdata["count"] == len(jdata["entries"]) and jdata["count"] > 300,
              str((rc, jdata.get("count"))))


def test_stream_inplace_overwrite_and_health():
    with tempfile.TemporaryDirectory() as tmp:
        frame = os.path.join(tmp, "live.jpg")
        with open(frame, "wb") as fh:
            fh.write(b"\xff\xd8FRAME1")
        empty = os.path.join(tmp, "empty.jpg")
        with open(empty, "wb") as fh:
            pass
        check("stream.newest_frame ignores 0-byte files",
              stream.newest_frame(tmp) == frame, str(stream.newest_frame(tmp)))

        webp = os.path.join(tmp, "a.webp")
        with open(webp, "wb") as fh:
            fh.write(b"RIFFWEBP")
        os.utime(webp, (time.time() + 10, time.time() + 10))
        check("stream.newest_frame supports .webp",
              stream.newest_frame(tmp) == webp, str(stream.newest_frame(tmp)))
        os.remove(webp)

        server = stream.serve(tmp, host="127.0.0.1", port=0, fps=20)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as resp:
                health = json.loads(resp.read().decode("utf-8"))
            check("stream /health reports ok and current frame metadata",
                  health["ok"] is True and health["frame"] == "live.jpg" and health["size"] > 0,
                  str(health))

            received = []

            def read_stream():
                with urllib.request.urlopen("http://127.0.0.1:%d/stream" % port, timeout=5) as resp:
                    buf = b""
                    while buf.count(b"FRAME") < 2:
                        chunk = resp.read1(1024)
                        if not chunk:
                            break
                        buf += chunk
                    received.append(buf)

            reader = threading.Thread(target=read_stream, daemon=True)
            reader.start()
            time.sleep(0.15)
            # Overwrite the exact same filename with a different size and newer mtime.
            with open(frame, "wb") as fh:
                fh.write(b"\xff\xd8FRAME2_LONGER")
            os.utime(frame, (time.time() + 2, time.time() + 2))
            reader.join(3.0)
            blob = received[0] if received else b""
            check("stream pushes updated frame on in-place overwrite of live.jpg",
                  b"FRAME1" in blob and b"FRAME2_LONGER" in blob, repr(blob))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)


def test_scene_live():
    with tempfile.TemporaryDirectory() as tmp:
        workdir = os.path.join(tmp, "proj")
        os.makedirs(workdir)
        fake = os.path.join(tmp, "fake_client.py")
        with open(fake, "w", encoding="utf-8") as fh:
            fh.write("import os, sys\nprint(os.getcwd(), ' '.join(sys.argv[1:]))\n")
        scene_file = os.path.join(workdir, "scene.yaml")
        with open(scene_file, "w", encoding="utf-8") as fh:
            fh.write("fps: 24\n")
        buf = io.StringIO()
        rc = scene_live.watch(scene_file, fake, interval=0.05, once=True, out=buf,
                              cwd=workdir, check_scene=True)
        text = buf.getvalue()
        check("scene_live respects --cwd and runs --check after build",
              rc == 0 and workdir in text and "build" in text and "check" in text, text)

        missing_buf = io.StringIO()
        rc_miss = scene_live.watch(os.path.join(tmp, "missing.yaml"), fake,
                                   interval=0.05, once=True, out=missing_buf)
        check("scene_live --once exits 1 cleanly on missing file",
              rc_miss == 1 and "scene_live:" in missing_buf.getvalue(), missing_buf.getvalue())

        # Failed build skips follow-up check/look unless keep_going=True.
        fail_client = os.path.join(tmp, "fail_client.py")
        with open(fail_client, "w", encoding="utf-8") as fh:
            fh.write("import sys\ncmd = sys.argv[1]\nprint('ran', cmd)\nsys.exit(1 if cmd == 'build' else 0)\n")
        ok_skip, out_skip = scene_live.run_build(fail_client, scene_file, look="out/x.jpg",
                                                 cwd=workdir, check_scene=True, keep_going=False)
        ok_keep, out_keep = scene_live.run_build(fail_client, scene_file, look="out/x.jpg",
                                                 cwd=workdir, check_scene=True, keep_going=True)
        check("scene_live skips check/look on build failure unless keep_going=True",
              not ok_skip and "skipped follow-up" in out_skip and "ran check" not in out_skip and
              not ok_keep and "ran check" in out_keep and "ran look" in out_keep,
              out_skip + " || " + out_keep)

        # max_builds=1 stops cleanly with build counter and timestamp.
        lim_buf = io.StringIO()
        rc_lim = scene_live.watch(scene_file, fake, interval=0.05, max_builds=1,
                                  debounce=0.01, out=lim_buf, cwd=workdir)
        check("scene_live supports --max-builds and logs build number",
              rc_lim == 0 and "[ok #1 " in lim_buf.getvalue(), lim_buf.getvalue())


def test_ext_manager():
    with tempfile.TemporaryDirectory() as tmp:
        ext_dir = os.path.join(tmp, "ext")
        os.makedirs(ext_dir)
        rc_new = ext_manager.main(["--ext-dir", ext_dir, "new", "demo_tool"])
        rc_dis = ext_manager.main(["--ext-dir", ext_dir, "disable", "demo_tool"])
        rc_en = ext_manager.main(["--ext-dir", ext_dir, "enable", "demo_tool"])
        rc_rm = ext_manager.main(["--ext-dir", ext_dir, "uninstall", "demo_tool"])
        check("ext_manager new/disable/enable/uninstall lifecycle works",
              rc_new == 0 and rc_dis == 0 and rc_en == 0 and rc_rm == 0 and
              not os.listdir(ext_dir), str((rc_new, rc_dis, rc_en, rc_rm, os.listdir(ext_dir))))

        rc_bad = ext_manager.main(["--ext-dir", ext_dir, "remove", "../escape"])
        check("ext_manager refuses path traversal names", rc_bad == 2, str(rc_bad))

        broken_dir = os.path.join(tmp, "broken")
        os.makedirs(broken_dir)
        with open(os.path.join(broken_dir, "bad.py"), "w", encoding="utf-8") as fh:
            fh.write("def broken(:\n")
        rc_syn = ext_manager.main(["--ext-dir", ext_dir, "install", broken_dir])
        check("ext_manager rejects extensions with syntax errors on install",
              rc_syn == 1 and not os.listdir(ext_dir), str(rc_syn))

        clash_dir = os.path.join(tmp, "clash")
        os.makedirs(clash_dir)
        with open(os.path.join(clash_dir, "clash.blender.py"), "w", encoding="utf-8") as fh:
            fh.write("def add():\n    return 1\n")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc_clash = ext_manager.main(["--ext-dir", ext_dir, "install", clash_dir])
        check("ext_manager warns on clash with core kit_*.py helpers",
              rc_clash == 0 and "clashes with core kit/qc" in err.getvalue(), err.getvalue())

        # list --json, info --json, validate (--strict + --json).
        ext_manager.main(["--ext-dir", ext_dir, "new", "info_demo"])
        list_buf = io.StringIO()
        with contextlib.redirect_stdout(list_buf):
            rc_lj = ext_manager.main(["--ext-dir", ext_dir, "list", "--json"])
        listed = json.loads(list_buf.getvalue())
        info_buf = io.StringIO()
        with contextlib.redirect_stdout(info_buf):
            rc_ij = ext_manager.main(["--ext-dir", ext_dir, "info", "info_demo", "--json"])
        info_data = json.loads(info_buf.getvalue())
        val_buf = io.StringIO()
        with contextlib.redirect_stdout(val_buf):
            rc_vs = ext_manager.main(["--ext-dir", ext_dir, "validate", ext_dir, "--strict", "--json"])
        val_data = json.loads(val_buf.getvalue())
        check("ext_manager list/info/validate --json work and --strict catches clash warnings",
              rc_lj == 0 and any(e["name"] == "info_demo" for e in listed["extensions"]) and
              rc_ij == 0 and info_data["name"] == "info_demo" and info_data["enabled"] is True and
              "info_demo_hello" in info_data["helpers"] and
              rc_vs == 1 and val_data["ok"] is False and len(val_data["warnings"]) >= 1,
              str((listed, info_data, val_data)))


def test_preflight_ext_dedup_and_isolation():
    with tempfile.TemporaryDirectory() as tmp:
        clash_file = os.path.join(tmp, "bad_ext.blender.py")
        with open(clash_file, "w", encoding="utf-8") as fh:
            fh.write("def add():\n    return 42\n")
        code, out, err = _cli("preflight", os.path.join(ROOT, "kit_10_core.py"), clash_file)
        check("preflight catches helper name clashes against kit_*.py parts",
              code == 1 and "clashes with a public name" in (out + err), out + err)

        # extension_reference deduplicates REFERENCE lines that match registered commands.
        ref = clientlib.extension_reference()
        gen_count = sum(1 for line in ref.splitlines() if "gen-stubs" in line)
        pin_count = sum(1 for line in ref.splitlines() if line.strip().startswith("pin "))
        check("extension_reference does not duplicate command lines",
              gen_count == 1 and pin_count == 1, "gen={} pin={}".format(gen_count, pin_count))

        # Path traversal refusal in batch-variants and ext install.
        csv_path = os.path.join(tmp, "v.csv")
        with open(csv_path, "w", encoding="utf-8") as fh:
            fh.write("name,shape,color,x\n../evil,sphere,#ff0000,0\n")
        old_cwd = os.getcwd()
        os.chdir(tmp)
        try:
            code_v, _out_v, err_v = _cli("batch-variants", csv_path, "out_vars")
        finally:
            os.chdir(old_cwd)
        check("batch-variants rejects path-traversal variant names",
              code_v == 2 and "unsafe variant name" in err_v, err_v)

        code_e, _out_e, err_e = _cli("ext", "install", "https://example.invalid/x.git",
                                     "--name", "../bad")
        check("ext install rejects invalid extension names",
              code_e == 2 and "invalid extension name" in err_e, err_e)

        # BLENDER_AI_FIRST_EXTENSIONS_ONLY=1 isolates extensions_pack without collisions.
        saved_env = {k: os.environ.get(k) for k in ("BLENDER_AI_FIRST_EXTENSIONS",
                                                     "BLENDER_AI_FIRST_EXTENSIONS_ONLY")}
        saved_loaded, saved_ext = clientlib._EXTENSIONS_LOADED, clientlib.EXTENSIONS
        clientlib._EXTENSIONS_LOADED = []
        clientlib.EXTENSIONS = {}
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = os.path.join(ROOT, "extensions_pack")
        os.environ["BLENDER_AI_FIRST_EXTENSIONS_ONLY"] = "1"
        err_iso = io.StringIO()
        try:
            with contextlib.redirect_stderr(err_iso):
                loaded = clientlib.load_extensions()
            check("BLENDER_AI_FIRST_EXTENSIONS_ONLY=1 loads extensions_pack cleanly without clashes",
                  {"preflight", "mem", "lesson", "note", "spatial"} <= set(loaded) and
                  "audit" not in loaded and not err_iso.getvalue(),
                  "err={!r} keys={}".format(err_iso.getvalue(), sorted(loaded)))
        finally:
            clientlib._EXTENSIONS_LOADED = saved_loaded
            clientlib.EXTENSIONS = saved_ext
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def test_stream_frame_and_head():
    with tempfile.TemporaryDirectory() as tmp:
        server = stream.serve(tmp, host="127.0.0.1", port=0, fps=10)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            # Empty directory: /frame returns 404.
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/frame" % port, timeout=5)
                code_empty = 200
            except urllib.error.HTTPError as ex:
                code_empty = ex.code
            frame = os.path.join(tmp, "latest.png")
            png = b"\x89PNG\r\n\x1a\nTEST"
            with open(frame, "wb") as fh:
                fh.write(png)
            with urllib.request.urlopen("http://127.0.0.1:%d/frame" % port, timeout=5) as resp:
                body = resp.read()
                ctype = resp.headers.get("Content-Type")
                fname = resp.headers.get("X-Frame-Name")
            req_head = urllib.request.Request("http://127.0.0.1:%d/health" % port, method="HEAD")
            with urllib.request.urlopen(req_head, timeout=5) as hresp:
                head_code = hresp.status
                head_body = hresp.read()
            check("stream /frame serves newest frame with MIME + name and HEAD returns empty body",
                  code_empty == 404 and body == png and ctype == "image/png" and
                  fname == "latest.png" and head_code == 200 and head_body == b"",
                  str((code_empty, ctype, fname, head_code, len(head_body))))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)


def test_offline_cli_features():
    # recipe --search and --json.
    code_hit, out_hit, _err_hit = _cli("recipe", "--search", "turntable")
    code_miss, _out_miss, err_miss = _cli("recipe", "--search", "zzz_no_such_recipe_zzz")
    code_rj, out_rj, _ = _cli("recipe", "--json")
    data_rj = json.loads(out_rj)
    code_rsj, out_rsj, _ = _cli("recipe", "--search", "turntable", "--json")
    data_rsj = json.loads(out_rsj)
    check("recipe --search and --json find matching recipes and exit 1 on no match",
          code_hit == 0 and "turntable" in out_hit.lower() and
          code_miss == 1 and "No recipe matching" in err_miss and
          code_rj == 0 and any(r["name"] == "turntable" for r in data_rj["recipes"]) and
          code_rsj == 0 and data_rsj["ok"] is True and len(data_rsj["matches"]) >= 1,
          "hit={} miss={}".format(code_hit, code_miss))

    # Offline build --plan and --plan --json (no Blender required).
    with tempfile.TemporaryDirectory() as tmp:
        good_yaml = os.path.join(tmp, "scene.yaml")
        bad_yaml = os.path.join(tmp, "bad.yaml")
        with open(good_yaml, "w", encoding="utf-8") as fh:
            fh.write("fps: 24\nobjects:\n  - add: cube\n    name: Box\n")
        with open(bad_yaml, "w", encoding="utf-8") as fh:
            fh.write("bogus_part: 123\n")
        rc_bp, out_bp, _ = _cli("build", good_yaml, "--plan")
        rc_bpj, out_bpj, _ = _cli("build", good_yaml, "--plan", "--json")
        data_bpj = json.loads(out_bpj)
        rc_bad, out_bad, _ = _cli("build", bad_yaml, "--plan", "--json")
        data_bad = json.loads(out_bad)
        check("build --plan works offline with human and --json output",
              rc_bp == 0 and "Box" in out_bp and
              rc_bpj == 0 and data_bpj["ok"] is True and "objects" in data_bpj["parts"] and
              rc_bad == 1 and data_bad["ok"] is False and data_bad["problem"] == "unknown",
              str((rc_bp, data_bpj, data_bad)))

    # help --json core, topic/entry, unknown.
    code_core, out_core, _ = _cli("help", "--json")
    data_core = json.loads(out_core)
    code_one, out_one, _ = _cli("help", "look", "--json")
    data_one = json.loads(out_one)
    code_bad, out_bad, _ = _cli("help", "definitely_unknown_xyz", "--json")
    data_bad = json.loads(out_bad)
    check("help --json emits structured JSON for core, entry, and unknown names",
          code_core == 0 and "commands" in data_core and "topics" in data_core and
          code_one == 0 and data_one["ok"] is True and data_one["results"][0]["name"] == "look" and
          code_bad == 1 and data_bad["ok"] is False and len(data_bad["unknown"]) == 1,
          str((code_core, code_one, code_bad)))

    # doctor --json emits structured JSON (regardless of whether Blender is installed here).
    code_doc, out_doc, _ = _cli("doctor", "--json")
    data_doc = json.loads(out_doc)
    check("doctor --json emits structured JSON report",
          isinstance(data_doc.get("checks"), list) and "ok" in data_doc and
          "errors" in data_doc and (code_doc == 0) == data_doc["ok"],
          str((code_doc, data_doc.get("ok"), data_doc.get("errors"))))

    # snapshot --summary and --diff using real kit_93_snapshot.py format-2 schema.
    with tempfile.TemporaryDirectory() as tmp:
        snap_a = {
            "format": "blender-ai-first-snapshot/2",
            "scene": {"frames": [1, 120], "current": 1, "fps": 24.0, "camera": "Camera"},
            "render": {"engine": "CYCLES", "resolution": [1920, 1080], "percentage": 50},
            "objects": {
                "Cube": {"type": "MESH", "location": [0, 0, 0], "animation": [{"path": "location"}]},
                "Camera": {"type": "CAMERA", "location": [0, -5, 2]},
            },
            "meshes": {
                "Cube": {"vertex_count": 8, "face_count": 6},
            },
            "materials": {"Mat": {"type": "PRINCIPLED"}},
            "lights": {},
            "cameras": {"Camera": {"lens": 50.0}},
            "curves": {},
        }
        snap_b = json.loads(json.dumps(snap_a))
        snap_b["objects"]["Cube"]["location"] = [1, 0, 0]
        snap_b["objects"]["Lamp"] = {"type": "LIGHT", "location": [2, 2, 4]}
        snap_a["meshes"]["Cube"]["vertices"] = [[0, 0, 0]] * 8
        snap_b["meshes"]["Cube"]["vertices"] = [[1, 0, 0]] * 9
        path_a = os.path.join(tmp, "a.json")
        path_b = os.path.join(tmp, "b.json")
        with open(path_a, "w", encoding="utf-8") as fh:
            json.dump(snap_a, fh)
        with open(path_b, "w", encoding="utf-8") as fh:
            json.dump(snap_b, fh)

        rc_s, out_s, _ = _cli("snapshot", "--summary", path_a)
        rc_sj, out_sj, _ = _cli("snapshot", "--summary", path_a, "--json")
        info_s = json.loads(out_sj)
        check("snapshot --summary reads format-2 resolution, percentage, frames, and camera",
              rc_s == 0 and "1920x1080 (50%)" in out_s and "frames 1-120" in out_s and
              "24.0 fps" in out_s and "camera Camera" in out_s and
              rc_sj == 0 and info_s["objects"] == 2 and info_s["animated_objects"] == 1 and
              info_s["vertices"] == 8 and info_s["faces"] == 6,
              out_s)

        rc_same, out_same, _ = _cli("snapshot", "--diff", path_a, path_a)
        rc_diff, out_diff, _ = _cli("snapshot", "--diff", path_a, path_b)
        rc_dj, out_dj, _ = _cli("snapshot", "--diff", path_a, path_b, "--json")
        diff_j = json.loads(out_dj)
        rc_conf, _out_conf, err_conf = _cli("snapshot", "--summary", path_a, "--diff", path_a, path_b)
        check("snapshot --diff shows value deltas, truncates large lists, and rejects conflicts",
              rc_same == 0 and "no differences" in out_same and
              rc_diff == 1 and "+ objects/Lamp" in out_diff and
              "location: [0, 0, 0] -> [1, 0, 0]" in out_diff and
              "<list len=8> -> <list len=9>" in out_diff and
              rc_dj == 1 and diff_j["same"] is False and
              diff_j["sections"]["objects"]["added"] == ["Lamp"] and
              rc_conf == 2 and "not both" in err_conf,
              out_diff + " | " + err_conf)


def test_live_server_and_html():
    import live  # noqa: E402
    state = live.Live()
    server = live.ThreadingHTTPServer(("127.0.0.1", 0), live.handler(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=5) as resp:
            h = json.loads(resp.read().decode("utf-8"))
        req_head = urllib.request.Request("http://127.0.0.1:%d/health" % port, method="HEAD")
        with urllib.request.urlopen(req_head, timeout=5) as hresp:
            hcode = hresp.status
            hbody = hresp.read()
        with state.lock:
            state.rev = 1
            state.revisions[1] = {"glb": b"glTFDATA", "step": 1, "objects": 1, "time": "12:00"}
        with urllib.request.urlopen("http://127.0.0.1:%d/scene.glb?rev=1&download=1" % port,
                                    timeout=5) as gresp:
            gbody = gresp.read()
            disp = gresp.headers.get("Content-Disposition")
        check("live.py serves /health, HEAD, and downloadable GLB revision",
              h["ok"] is True and h["clients"] == 0 and hcode == 200 and hbody == b"" and
              gbody == b"glTFDATA" and disp and "scene-rev1.glb" in disp,
              str((h, hcode, disp)))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)

    with tempfile.TemporaryDirectory() as tmp:
        glb = os.path.join(tmp, "live-test.glb")
        with open(glb, "wb") as fh:
            fh.write(b"x")
        state.last_glb_path = glb
        state.cleanup_glb()
        check("live.cleanup_glb removes temporary GLB file", not os.path.exists(glb), glb)

    with open(os.path.join(ROOT, "gui", "live.html"), encoding="utf-8") as fh:
        html = fh.read()
    check("gui/live.html uses e.code for Shift+1/3/7 presets and syncs card buttons",
          'code === "Digit1"' in html and 'code === "Digit3"' in html and
          'code === "Digit7"' in html and "syncCardButtons()" in html and
          "alreadySolo" in html and 'id="spinbtn"' in html and
          "PREFS_KEY" in html and '"ArrowDown"' in html and
          '"rev #" + state.rev' in html, "missing expected live.html helpers")
    check("stream.PAGE includes Pause, 1:1, Fullscreen, and Save frame controls",
          b"id=pb" in stream.PAGE and b"id=fit" in stream.PAGE and
          b"id=fs" in stream.PAGE and b'href="/frame"' in stream.PAGE,
          "missing stream viewer controls")


def test_python38_syntax():
    targets = [
        "client.py",
        "clientlib.py",
        "mcp_server.py",
        "tools/gen_stubs.py",
        "tools/gen_docs_site.py",
        "tools/ext_manager.py",
        "tools/scene_live.py",
        "gui/live.py",
        "gui/stream.py",
    ]
    bad = []
    for rel in targets:
        path = os.path.join(ROOT, rel)
        with open(path, encoding="utf-8") as fh:
            try:
                ast.parse(fh.read(), filename=rel, feature_version=(3, 8))
            except SyntaxError as ex:
                bad.append("{}:{}: {}".format(rel, ex.lineno, ex.msg))
    check("all updated client, MCP, tool, and stream files parse as Python 3.8",
          not bad, "; ".join(bad))


def main():
    test_gen_stubs()
    test_gen_docs_site()
    test_stream_inplace_overwrite_and_health()
    test_stream_frame_and_head()
    test_scene_live()
    test_ext_manager()
    test_preflight_ext_dedup_and_isolation()
    test_offline_cli_features()
    test_live_server_and_html()
    test_python38_syntax()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
