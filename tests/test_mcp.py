"""Tests for the zero-dependency MCP stdio server (`mcp_server.py`) and multi-agent guides.

Runs without Blender (tests the JSON-RPC 2.0 protocol, tool dispatch, inline image
attachments, resources, prompts, error handling, and real `client.py` commands that need
no Blender).

    python3 tests/test_mcp.py
"""
import ast
import base64
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

import mcp_server  # noqa: E402

# Minimal valid 1x1 PNG (67 bytes) for testing inline image attachment.
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _rpc_stdio(messages):
    """Spawn `mcp_server.py` over stdio, send JSON lines, return parsed responses."""
    payload = "\n".join(m if isinstance(m, str) else json.dumps(m) for m in messages) + "\n"
    done = subprocess.run(
        [sys.executable, os.path.join(ROOT, "mcp_server.py")],
        input=payload,
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
    )
    responses = [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
    return done.returncode, responses, done.stderr


def test_python38_syntax():
    path = os.path.join(ROOT, "mcp_server.py")
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    try:
        ast.parse(source, feature_version=(3, 8))
        err = ""
    except SyntaxError as ex:
        err = "line {}: {}".format(ex.lineno, ex.msg)
    check("mcp_server.py has no syntax newer than Python 3.8", not err, err)


def test_stdio_protocol():
    code, resps, err = _rpc_stdio([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
        {"jsonrpc": "2.0", "id": 5, "method": "resources/read",
         "params": {"uri": "blender://guide"}},
        {"jsonrpc": "2.0", "id": 6, "method": "prompts/list"},
        {"jsonrpc": "2.0", "id": 7, "method": "prompts/get",
         "params": {"name": "blender_create_scene", "arguments": {"goal": "a spinning cube"}}},
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call",
         "params": {"name": "blender_recipe", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
         "params": {"name": "blender_help", "arguments": {}}},
    ])
    check("mcp_server.py exits 0 on EOF and produces 9 responses (notification silent)",
          code == 0 and len(resps) == 9, "code={} count={} stderr={}".format(
              code, len(resps), err[-300:]))
    if len(resps) < 9:
        return

    by_id = {r.get("id"): r for r in resps}
    init = by_id[1]["result"]
    check("initialize returns protocolVersion, capabilities, and serverInfo",
          init.get("protocolVersion") == "2024-11-05" and
          init.get("serverInfo", {}).get("name") == "blender-ai-first" and
          "tools" in init.get("capabilities", {}), str(init))

    check("ping returns empty result object", by_id[2].get("result") == {}, str(by_id[2]))

    tools = by_id[3]["result"]["tools"]
    names = {t["name"] for t in tools}
    required = {"blender_start", "blender_run", "blender_look", "blender_check",
                "blender_render", "blender_video", "blender_sheet", "blender_cmd"}
    check("tools/list exposes all core blender_* tools",
          required <= names and all("inputSchema" in t for t in tools), str(sorted(names)))

    resources = by_id[4]["result"]["resources"]
    check("resources/list exposes blender://guide and blender://recipes",
          {r["uri"] for r in resources} >= {"blender://guide", "blender://recipes"},
          str(resources))

    guide = by_id[5]["result"]["contents"][0]["text"]
    check("resources/read blender://guide returns operating instructions",
          "client.py" in guide and "out/" in guide, guide[:120])

    prompts = by_id[6]["result"]["prompts"]
    check("prompts/list exposes blender_create_scene",
          any(p["name"] == "blender_create_scene" for p in prompts), str(prompts))

    prompt_text = by_id[7]["result"]["messages"][0]["content"]["text"]
    check("prompts/get embeds the requested goal", "a spinning cube" in prompt_text,
          prompt_text[:120])

    recipe_res = by_id[8]["result"]
    check("tools/call blender_recipe runs real client.py and succeeds",
          not recipe_res.get("isError") and
          recipe_res["content"][0]["text"].startswith("Recipes"),
          str(recipe_res)[:200])

    help_res = by_id[9]["result"]
    check("tools/call blender_help runs real client.py and returns reference",
          not help_res.get("isError") and len(help_res["content"][0]["text"]) > 100,
          str(help_res)[:200])


def test_inline_images_and_errors():
    with tempfile.TemporaryDirectory() as tmp:
        out_dir = os.path.join(tmp, "out")
        os.makedirs(out_dir)
        img_path = os.path.join(out_dir, "preview.png")
        with open(img_path, "wb") as fh:
            fh.write(TINY_PNG)

        seen_args = []

        def fake_runner(args, workdir=None, timeout=None):
            seen_args.append(args)
            if args and args[0] == "fail":
                return 1, "boom"
            return 0, "out/preview.png 1x1"

        resp = mcp_server.handle_message({
            "jsonrpc": "2.0", "id": 10, "method": "tools/call",
            "params": {"name": "blender_look",
                       "arguments": {"path": "out/preview.png", "fast": True}},
        }, runner=fake_runner, workdir=tmp)
        content = resp["result"]["content"]
        check("blender_look attaches generated image inline as base64 MCP image block",
              len(content) == 2 and content[1]["type"] == "image" and
              content[1]["mimeType"] == "image/png" and
              base64.b64decode(content[1]["data"]) == TINY_PNG and
              seen_args[-1] == ["look", "out/preview.png", "--fast"],
              str(content))

        resp_no_img = mcp_server.handle_message({
            "jsonrpc": "2.0", "id": 11, "method": "tools/call",
            "params": {"name": "blender_look",
                       "arguments": {"path": "out/preview.png", "include_image": False}},
        }, runner=fake_runner, workdir=tmp)
        check("blender_look with include_image=False omits image block",
              len(resp_no_img["result"]["content"]) == 1, str(resp_no_img))

        resp_err = mcp_server.handle_message({
            "jsonrpc": "2.0", "id": 12, "method": "tools/call",
            "params": {"name": "blender_cmd", "arguments": {"args": ["fail"]}},
        }, runner=fake_runner, workdir=tmp)
        check("non-zero client exit sets isError=True",
              resp_err["result"]["isError"] is True and
              resp_err["result"]["content"][0]["text"] == "boom", str(resp_err))

    code, resps, _err = _rpc_stdio([
        "{not valid json",
        {"jsonrpc": "2.0", "id": 20, "method": "nonexistent/method"},
        {"jsonrpc": "2.0", "id": 21, "method": "tools/call",
         "params": {"name": "no_such_tool", "arguments": {}}},
    ])
    check("malformed JSON, unknown method, unknown tool return JSON-RPC errors without crashing",
          code == 0 and len(resps) == 3 and
          resps[0]["error"]["code"] == -32700 and
          resps[1]["error"]["code"] == -32601 and
          resps[2]["error"]["code"] == -32602, str(resps))


def test_cli_flag_compatibility_and_new_features():
    import clientlib
    parser = clientlib.build_parser()

    samples = [
        ("blender_start", {"name": "s1", "watch": True, "sandbox": True, "no_gpu": True}),
        ("blender_stop", {"name": "s1"}),
        ("blender_ping", {"name": "s1"}),
        ("blender_doctor", {"fix": True}),
        ("blender_help", {"topic": "extensions"}),
        ("blender_reset", {"name": "s1"}),
        ("blender_run", {"name": "s1", "code": "result = 1", "atomic": True, "dry": True,
                         "quiet": True, "full": True, "timeout": 42}),
        ("blender_do", {"name": "s1", "commands": "scene; check"}),
        ("blender_scene", {"name": "s1", "diff": "cp1"}),
        ("blender_inspect", {"name": "s1", "object_name": "Cube", "why": True}),
        ("blender_measure", {"name": "s1", "first": "A", "second": "B", "third": "C"}),
        ("blender_look", {"name": "s1", "path": "out/l.jpg", "width": 320, "fast": True,
                          "frame": 5, "crop": "Cube", "shading": "cavity", "gray": True}),
        ("blender_still", {"name": "s1", "file": "out/hero.png", "frame": 2, "transparent": True}),
        ("blender_diff", {"name": "s1", "first": "a.png", "second": "b.png", "out": "out/d.png"}),
        ("blender_critique", {"name": "s1", "file": "out/l.jpg", "frame": 3, "width": 240}),
        ("blender_check", {"name": "s1", "frames_dir": "out/f", "video": "out/v.mp4",
                           "frames": 10, "loop": True}),
        ("blender_render", {"name": "s1", "out_dir": "out/f", "start": 1, "end": 10,
                            "every": 2, "draft": True, "changed": True, "missing": True,
                            "wait": True, "estimate": True}),
        ("blender_video", {"name": "s1", "frames_dir": "out/f", "out_file": "out/v.mp4",
                           "fps": 24, "quality": "high", "audio": "out/a.wav", "prores": False}),
        ("blender_sheet", {"name": "s1", "source": "out/f", "out_file": "out/s.jpg",
                           "count": 8, "columns": 4, "width": 240, "shots": True}),
        ("blender_import", {"name": "s1", "file": "a.glb", "size": 2.0, "at": "1,2,3",
                            "object_name": "Chair", "no_ground": True, "probe": True,
                            "look": "out/i.jpg"}),
        ("blender_export", {"name": "s1", "file": "out/a.glb", "objects": "Hero*",
                            "no_modifiers": True, "from_file": "in.obj", "look": "out/e.jpg",
                            "web": True, "target_for": "unity"}),
        ("blender_save", {"name": "s1", "path": "out/s.blend"}),
        ("blender_load", {"name": "s1", "path": "out/s.blend"}),
        ("blender_snapshot", {"name": "s1", "file": "out/snap.json", "no_geometry": True}),
        ("blender_history", {"name": "s1", "count": 5, "save": "out/hist.py"}),
        ("blender_checkpoint", {"name": "s1", "checkpoint_name": "cp1"}),
        ("blender_restore", {"name": "s1", "checkpoint_name": "cp1"}),
        ("blender_undo", {"name": "s1", "steps": 2}),
        ("blender_api", {"name": "s1", "args": ["find", "Emission"], "grep": "Em", "full": True}),
        ("blender_recipe", {"recipe_name": "turntable"}),
        ("blender_build", {"name": "s1", "file": "scene.yaml", "plan": True, "add": True,
                           "code": True, "timeout": 120}),
        ("blender_jobs", {"name": "s1", "cancel": "all"}),
        ("blender_wait", {"name": "s1", "id": "j1", "timeout": 200}),
        ("blender_cmd", {"name": "s1", "args": ["audit"]}),
    ]
    bad = []
    for tool_name, arguments in samples:
        cli_args, _img = mcp_server._build_cli_args(tool_name, arguments)
        if arguments.get("name"):
            if cli_args[:2] != ["--name", "s1"]:
                bad.append("{}: --name not placed before subcommand: {}".format(tool_name, cli_args))
        try:
            parser.parse_args(cli_args)
        except SystemExit as ex:
            bad.append("{}: argparse rejected {}: exit {}".format(tool_name, cli_args, ex.code))
    check("every MCP tool generates valid client.py CLI flags with --name before subcommand",
          not bad, "; ".join(bad))

    # Dynamic timeout propagation.
    check("mcp_server scales subprocess timeout for long/explicit timeouts",
          mcp_server._tool_timeout("blender_run", {"timeout": 300}) == 330.0 and
          mcp_server._tool_timeout("blender_run", {"timeout": 0}) == 0 and
          mcp_server._tool_timeout("blender_render", {}) >= 600 and
          mcp_server._tool_timeout("blender_ping", {}) is None,
          str((mcp_server._tool_timeout("blender_run", {"timeout": 300}),
               mcp_server._tool_timeout("blender_run", {"timeout": 0}),
               mcp_server._tool_timeout("blender_render", {}))))

    # Image omission diagnostics (missing and oversized).
    with tempfile.TemporaryDirectory() as tmp:
        def ok_runner(args, workdir=None, timeout=None):
            return 0, "ok"

        missing = mcp_server.handle_message({
            "jsonrpc": "2.0", "id": 30, "method": "tools/call",
            "params": {"name": "blender_look", "arguments": {"path": "out/missing.png"}},
        }, runner=ok_runner, workdir=tmp)
        check("missing image appends diagnostic note instead of failing silently",
              len(missing["result"]["content"]) == 1 and
              "file not found" in missing["result"]["content"][0]["text"], str(missing))

        big_path = os.path.join(tmp, "out", "big.png")
        os.makedirs(os.path.dirname(big_path), exist_ok=True)
        with open(big_path, "wb") as fh:
            fh.write(b"x" * 2048)
        old_env = os.environ.get("BLENDER_AI_FIRST_MAX_IMAGE_MB")
        os.environ["BLENDER_AI_FIRST_MAX_IMAGE_MB"] = "0.001"
        try:
            oversized = mcp_server.handle_message({
                "jsonrpc": "2.0", "id": 31, "method": "tools/call",
                "params": {"name": "blender_look", "arguments": {"path": "out/big.png"}},
            }, runner=ok_runner, workdir=tmp)
        finally:
            if old_env is None:
                os.environ.pop("BLENDER_AI_FIRST_MAX_IMAGE_MB", None)
            else:
                os.environ["BLENDER_AI_FIRST_MAX_IMAGE_MB"] = old_env
        check("oversized image appends size diagnostic note",
              "limit" in oversized["result"]["content"][0]["text"], str(oversized))

    # Resource templates, live resources, percent-decoding, and error propagation.
    tmpl = mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": 40, "method": "resources/templates/list"})
    check("resources/templates/list exposes blender://objects/{name}",
          any(t["uriTemplate"] == "blender://objects/{name}"
              for t in tmpl["result"]["resourceTemplates"]), str(tmpl))

    seen = []

    def res_runner(args, workdir=None, timeout=None):
        seen.append(args)
        if args == ["inspect", "Missing"]:
            return 1, "no such object: Missing"
        return 0, "ok:" + " ".join(args)

    obj_resp = mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": 41, "method": "resources/read",
         "params": {"uri": "blender://objects/Hero%20Box"}}, runner=res_runner)
    err_resp = mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": 42, "method": "resources/read",
         "params": {"uri": "blender://objects/Missing"}}, runner=res_runner)
    scene_resp = mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": 43, "method": "resources/read",
         "params": {"uri": "blender://scene"}}, runner=res_runner)
    check("resources/read decodes object names, serves blender://scene, and propagates errors",
          obj_resp["result"]["contents"][0]["text"] == "ok:inspect Hero Box" and
          scene_resp["result"]["contents"][0]["text"] == "ok:scene" and
          err_resp["error"]["code"] == -32603 and "Missing" in err_resp["error"]["message"],
          str((obj_resp, scene_resp, err_resp)))

    # New offline/JSON flags on doctor, help, recipe, build, snapshot.
    check("mcp maps doctor/help/recipe/build/snapshot offline and json flags",
          mcp_server._build_cli_args("blender_doctor", {"json": True})[0] == ["doctor", "--json"] and
          mcp_server._build_cli_args("blender_help", {"topic": "look", "json": True})[0] == ["help", "look", "--json"] and
          mcp_server._build_cli_args("blender_recipe", {"search": "orbit"})[0] == ["recipe", "--search", "orbit"] and
          mcp_server._build_cli_args("blender_build", {"file": "scene.yaml", "plan": True, "json": True})[0] == ["build", "scene.yaml", "--plan", "--json"] and
          mcp_server._build_cli_args("blender_snapshot", {"summary": "a.json", "json": True})[0] == ["snapshot", "--summary", "a.json", "--json"] and
          mcp_server._build_cli_args("blender_snapshot", {"diff": ["a.json", "b.json"], "json": True})[0] == ["snapshot", "--diff", "a.json", "b.json", "--json"],
          "unexpected command mapping")
    try:
        mcp_server._build_cli_args("blender_snapshot", {"summary": "a.json", "file": "b.json"})
        conflict_ok = False
    except ValueError:
        conflict_ok = True
    try:
        mcp_server._build_cli_args("blender_build", {"file": "scene.yaml", "json": True})
        build_conflict_ok = False
    except ValueError:
        build_conflict_ok = True
    check("mcp rejects conflicting offline snapshot and build json flags",
          conflict_ok and build_conflict_ok, "expected ValueError")

    # JSON-RPC batch arrays and --version / --list-tools CLI flags.
    batch_in = io.StringIO(
        json.dumps([
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        ]) + "\n[]\n"
    )
    batch_out = io.StringIO()
    mcp_server.serve(stdin=batch_in, stdout=batch_out)
    batch_lines = [json.loads(line) for line in batch_out.getvalue().splitlines() if line.strip()]
    ver_out = io.StringIO()
    tools_out = io.StringIO()
    with contextlib.redirect_stdout(ver_out):
        rc_ver = mcp_server.main(["--version"])
    with contextlib.redirect_stdout(tools_out):
        rc_tools = mcp_server.main(["--list-tools"])
    check("mcp supports JSON-RPC batches, rejects empty batch, and provides --version/--list-tools",
          isinstance(batch_lines[0], list) and len(batch_lines[0]) == 2 and
          batch_lines[1]["error"]["code"] == -32600 and
          rc_ver == 0 and "blender-ai-first" in ver_out.getvalue() and
          rc_tools == 0 and "blender_look" in tools_out.getvalue().splitlines(),
          str((batch_lines, rc_ver, rc_tools)))

    # New prompts.
    prompts = mcp_server.handle_message({"jsonrpc": "2.0", "id": 50, "method": "prompts/list"})
    pnames = {p["name"] for p in prompts["result"]["prompts"]}
    prod = mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": 51, "method": "prompts/get",
         "params": {"name": "blender_product_shot", "arguments": {"product": "Watch"}}})
    check("prompts include blender_product_shot and blender_review_scene",
          {"blender_create_scene", "blender_product_shot", "blender_review_scene"} <= pnames and
          "Watch" in prod["result"]["messages"][0]["content"]["text"], str(pnames))


def test_agent_guides():
    guides = [
        "AGENTS.md",
        "GEMINI.md",
        ".github/copilot-instructions.md",
        ".cursor/rules/blender-ai-first.mdc",
        "docs/mcp.md",
    ]
    missing = [g for g in guides if not os.path.isfile(os.path.join(ROOT, g))]
    empty = [g for g in guides if g not in missing and
             os.path.getsize(os.path.join(ROOT, g)) < 100]
    check("multi-agent instruction files and docs/mcp.md exist and are populated",
          not missing and not empty, "missing={} empty={}".format(missing, empty))


def main():
    test_python38_syntax()
    test_stdio_protocol()
    test_inline_images_and_errors()
    test_cli_flag_compatibility_and_new_features()
    test_agent_guides()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
