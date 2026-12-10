"""Tests for the zero-dependency MCP stdio server (`mcp_server.py`) and multi-agent guides.

Runs without Blender (tests the JSON-RPC 2.0 protocol, tool dispatch, inline image
attachments, resources, prompts, error handling, and real `client.py` commands that need
no Blender).

    python3 tests/test_mcp.py
"""
import ast
import base64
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
    test_agent_guides()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
