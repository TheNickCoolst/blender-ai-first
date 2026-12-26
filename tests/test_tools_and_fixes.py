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
          'class="chip' in page and "press / to search" in page, page[:160])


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


def test_python38_syntax():
    targets = [
        "client.py",
        "clientlib.py",
        "mcp_server.py",
        "tools/gen_stubs.py",
        "tools/gen_docs_site.py",
        "tools/ext_manager.py",
        "tools/scene_live.py",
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
    test_scene_live()
    test_ext_manager()
    test_preflight_ext_dedup_and_isolation()
    test_python38_syntax()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
