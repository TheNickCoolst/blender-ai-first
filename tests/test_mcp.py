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

import clientlib  # noqa: E402
import mcp_server  # noqa: E402

# Minimal valid 1x1 PNG (67 bytes) for testing inline image attachment.
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _rpc_stdio(messages, env=None):
    """Spawn `mcp_server.py` over stdio, send JSON lines, return parsed responses."""
    payload = "\n".join(m if isinstance(m, str) else json.dumps(m) for m in messages) + "\n"
    done = subprocess.run(
        [sys.executable, os.path.join(ROOT, "mcp_server.py")],
        input=payload,
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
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


def test_tool_arguments_parse():
    """Every tool builds a client.py call that the client's own parser accepts.

    The MCP server once put --name after the command, called the missing command `load`,
    sent --audio without a file and gave look a --camera it does not know. None of that
    needs Blender to find: only the parser.
    """
    samples = {
        "blender_run": {"code": "result = 1"},
        "blender_do": {"commands": "scene"},
        "blender_scene": {"json": True},
        "blender_inspect": {"object_name": "Cube", "json": True},
        "blender_video": {"frames_dir": "out/frames", "out_file": "out/a.mp4",
                          "audio": "out/music.wav"},
        "blender_sheet": {"source": "out/frames"},
        "blender_save": {"path": "out/a.blend"},
        "blender_load": {"path": "out/a.blend"},
        "blender_checkpoint": {"checkpoint_name": "before"},
        "blender_restore": {"checkpoint_name": "before"},
        "blender_api": {"args": ["Scene.frame_start"]},
        "blender_build": {"file": "scene.yaml"},
        "blender_preset": {"preset_name": "oak", "on": "Cup", "plan": True},
        "blender_jobs": {"cancel": "1"},
        "blender_wait": {"timeout": 5},
        "blender_still": {"file": "out/a.png"},
        "blender_export": {"file": "out/a.glb"},
        "blender_deliver": {"file": "out/a.blend"},
        "blender_report": {"file": "out/report.md"},
        "blender_measure": {"first": "A", "second": "B"},
        "blender_imgstats": {"file": "out/a.png", "at": [3, 4]},
        "blender_diff": {"first": "out/a.png", "second": "out/b.png",
                         "out": "out/d.png"},
        "blender_pick": {"x": 10, "y": 20},
        "blender_preview": {"file": "out/p.jpg"},
        "blender_track": {"pattern": "Ball", "start": 1, "end": 4, "step": 2,
                          "csv": "out/t.csv"},
        "blender_simulate": {"detach": True, "apply": "", "force": True},
        "blender_concat": {"videos": ["out/a.mp4", "out/b.mp4"],
                           "out_file": "out/film.mp4", "audio": "out/music.mp3",
                           "fade": 0.5, "quality": "high"},
        "blender_trim": {"file": "out/a.mp4", "out_file": "out/t.mp4",
                         "start": 1.0, "end": 2.0, "quality": "high"},
        "blender_cut": {"file": "out/a.wav", "out_file": "out/c.wav",
                        "start": 1.0, "end": 2.0},
        "blender_thumbnail": {"source": "out/frames", "file": "out/thumb.jpg",
                              "frame": 3, "title": "Hi", "size": "640x360"},
        "blender_inbetween": {"directory": "out/frames", "out": "out/between", "factor": 3},
        "blender_grade": {"source": "out/frames", "out": "out/graded",
                          "lut": "out/look.cube", "strength": 0.5},
        "blender_import": {"file": "out/a.fbx", "size": 2.0, "at": "1,0,0",
                           "model_name": "Car", "no_ground": True, "look": "out/car.png"},
        "blender_stats": {"reset": True, "by_command": True, "budget": 1000,
                           "json": True},
        "blender_criteria": {"lines": ["Ball visible in shot 2"], "clear": True},
        "blender_shotlist": {},
        "blender_storyboard": {"file": "out/board.jpg", "width": 200, "columns": 2},
        "blender_reset": {},
        "blender_vars": {},
        "blender_gc": {},
        "blender_history": {"count": 5, "save": "out/history.py"},
        "blender_replay": {"file": "out/history.py", "start": 2, "timeout": 30},
        "blender_restart": {},
        "blender_init": {"directory": "work", "agent": "cursor", "force": True},
        "blender_film": {"file": "out/film.yaml", "plan": True},
        "blender_audio": {"file": "out/music.wav", "expect": 12.0},
        "blender_waveform": {"file": "out/music.wav", "out_file": "out/wave.png",
                             "width": 480, "height": 120},
        "blender_mix": {"out_file": "out/mix.wav",
                        "tracks": [{"file": "out/music.wav"},
                                   {"file": "out/pop.wav", "at": 2.0, "gain_db": -6}],
                        "volume": 0.8, "fade": 0.5, "loop": ["out/music.wav"],
                        "duck": [{"file": "out/music.wav", "db": 12}], "length": 0.5},
        "blender_sfx": {"effect": "whoosh", "out_file": "out/whoosh.wav",
                        "seconds": 0.5, "seed": 2, "volume": 0.8},
    }
    parser = clientlib.build_parser()
    problems, checked = [], 0
    for tool in mcp_server.TOOLS:
        name = tool["name"]
        if name == "blender_cmd":
            continue
        props = tool["inputSchema"]["properties"]
        arguments = dict(samples.get(name, {}))
        if "name" in props:
            arguments["name"] = "session"
        checked += 1
        try:
            argv, _image = mcp_server._build_cli_args(name, arguments)
            argv = mcp_server._name_before_command(argv)
            parsed = parser.parse_args(argv)
        except SystemExit as ex:
            problems.append("{}: client.py refuses it (exit {})".format(name, ex.code))
            continue
        if parsed.command != name[len("blender_"):]:
            problems.append("{}: runs {}".format(name, parsed.command))
        if "name" in props and argv[:2] != ["--name", "session"]:
            problems.append("{}: --name is not first: {}".format(name, argv[:4]))
    check("every MCP tool builds a client.py call the client accepts "
          "({} of {}, blender_cmd is raw)".format(checked, len(mcp_server.TOOLS) - 1),
          not problems, " | ".join(problems))
    sub = next(action for action in parser._actions
               if isinstance(getattr(action, "choices", None), dict))
    missing = sorted(set(sub.choices) - {name[len("blender_"):]
                                         for name in mcp_server.TOOL_NAMES})
    check("every client.py command has an MCP tool", not missing, str(missing))

    argv, _image = mcp_server._build_cli_args(
        "blender_video", {"frames_dir": "out/frames", "out_file": "out/a.mp4",
                          "audio": "out/music.wav"})
    check("blender_video passes --audio as a file, not as a switch",
          argv[-2:] == ["--audio", "out/music.wav"], str(argv))
    look = [tool for tool in mcp_server.TOOLS if tool["name"] == "blender_look"][0]
    check("blender_look has no camera argument (look has no --camera)",
          "camera" not in look["inputSchema"]["properties"],
          str(sorted(look["inputSchema"]["properties"])))
    preset = [tool for tool in mcp_server.TOOLS if tool["name"] == "blender_preset"][0]
    described = preset["description"] + " " + preset["inputSchema"]["properties"][
        "preset_name"]["description"]
    missing_presets = [name for name in clientlib.PRESETS if name not in described]
    check("the MCP preset description names every preset", not missing_presets,
          str(missing_presets))
    json_tools = {"blender_scene", "blender_inspect", "blender_check",
                  "blender_track", "blender_stats"}
    without_json = sorted(name for name in json_tools
                          if "json" not in next(tool for tool in mcp_server.TOOLS
                                                 if tool["name"] == name)
                          ["inputSchema"]["properties"])
    check("the five reading tools take json", not without_json, str(without_json))

    cases = [
        ("blender_scene", {"json": True}, ["--json"]),
        ("blender_inspect", {"object_name": "Cube", "json": True}, ["--json"]),
        ("blender_still", {"file": "out/a.png", "frame": 3, "transparent": True},
         ["--frame", "3", "--transparent"]),
        ("blender_export", {"file": "out/a.glb", "objects": "Box*", "no_modifiers": True,
                            "look": "out/l.png", "web": True, "engine": "godot"},
         ["--objects", "Box*", "--no-modifiers", "--look", "out/l.png", "--web", "--for",
          "godot"]),
        ("blender_report", {"file": "out/report.md", "frames": "out/frames",
                            "video": "out/a.mp4", "steps": 5},
         ["--frames", "out/frames", "--video", "out/a.mp4", "--steps", "5"]),
        ("blender_visible", {"frame": 12}, ["--frame", "12"]),
        ("blender_measure", {"first": "A", "second": "B", "third": "C"}, ["A", "B", "C"]),
        ("blender_imgstats", {"file": "out/a.png", "at": [3, 4]}, ["--at", "3", "4"]),
        ("blender_pick", {"x": 1, "y": 2, "frame": 4, "width": 240},
         ["1", "2", "--frame", "4", "--width", "240"]),
        ("blender_preview", {"file": "out/p.jpg", "count": 2, "columns": 1, "width": 120},
         ["--count", "2", "--columns", "1", "--width", "120"]),
        ("blender_track", {"pattern": "Ball", "start": 1, "end": 4, "step": 2,
                           "csv": "out/t.csv"},
         ["--start", "1", "--end", "4", "--step", "2", "--csv", "out/t.csv"]),
        ("blender_track", {"pattern": "Ball", "json": True}, ["--json"]),
        ("blender_simulate", {"detach": True, "apply": "", "force": True},
         ["--detach", "--apply", "--force"]),
        ("blender_concat", {"videos": ["a.mp4", "b.mp4"], "out_file": "film.mp4",
                            "audio": "m.mp3", "fade": 0.5, "quality": "high"},
         ["a.mp4", "b.mp4", "film.mp4", "--audio", "m.mp3", "--fade", "0.5",
          "--quality", "high"]),
        ("blender_trim", {"file": "a.mp4", "out_file": "t.mp4", "start": 1.0,
                          "end": 2.0, "quality": "medium"},
         ["a.mp4", "t.mp4", "--start", "1.0", "--end", "2.0", "--quality", "medium"]),
        ("blender_cut", {"file": "a.wav", "out_file": "c.wav", "start": 1.0,
                         "end": 2.0}, ["a.wav", "c.wav", "--start", "1.0", "--end", "2.0"]),
        ("blender_thumbnail", {"source": "frames", "file": "t.jpg", "frame": 3,
                               "title": "Hi", "size": "640x360"},
         ["--frame", "3", "--title", "Hi", "--size", "640x360"]),
        ("blender_inbetween", {"directory": "frames", "out": "between", "factor": 3},
         ["--factor", "3"]),
        ("blender_grade", {"source": "frames", "out": "g.png", "lut": "l.cube",
                           "strength": 0.5},
         ["--lut", "l.cube", "--strength", "0.5"]),
        ("blender_import", {"file": "a.fbx", "size": 2, "at": "1,0,0",
                            "model_name": "Car", "no_ground": True, "look": "car.png"},
         ["--size", "2", "--at", "1,0,0", "--name", "Car", "--no-ground", "--look",
          "car.png"]),
        ("blender_stats", {"reset": True, "by_command": True, "budget": 1000,
                           "json": True},
         ["--reset", "--by-command", "--budget", "1000", "--json"]),
        ("blender_criteria", {"lines": ["Ball"], "clear": True}, ["Ball", "--clear"]),
        ("blender_storyboard", {"file": "b.jpg", "width": 200, "columns": 2},
         ["--width", "200", "--columns", "2"]),
        ("blender_history", {"count": 5, "save": "h.py"}, ["--save", "h.py"]),
        ("blender_replay", {"file": "h.py", "start": 2, "timeout": 30},
         ["--from", "2", "--timeout", "30"]),
        ("blender_init", {"directory": "work", "agent": "cursor", "force": True},
         ["--agent", "cursor", "--force"]),
        ("blender_film", {"file": "f.yaml", "plan": False, "out": "out/f", "draft": True,
                          "quality": "medium", "timeout": 30},
         ["--out", "out/f", "--draft", "--quality", "medium", "--timeout", "30"]),
        ("blender_preset", {"preset_name": "cinematic", "target": "Chair", "plan": True},
         ["--target", "Chair", "--plan"]),
        ("blender_check", {"frames_dir": "out/frames", "video": "out/a.mp4",
                           "audio": "out/a.mp4", "json": True},
         ["--video", "out/a.mp4", "--audio", "out/a.mp4", "--json"]),
        ("blender_check", {"video": "out/a.mp4", "audio": True},
         ["--video", "out/a.mp4", "--audio"]),
        ("blender_audio", {"file": "m.wav", "expect": 12.0}, ["--expect", "12.0"]),
        ("blender_waveform", {"file": "m.wav", "out_file": "w.png", "width": 480,
                              "height": 120}, ["--width", "480", "--height", "120"]),
        ("blender_mix", {"out_file": "mix.wav",
                         "tracks": [{"file": "a.wav"},
                                    {"file": "b.wav", "at": 1.5, "gain_db": -3}],
                         "volume": 0.8, "fade": 0.5, "loop": ["a.wav"],
                         "duck": [{"file": "a.wav", "db": 12}], "length": 0.5},
         ["--at", "b.wav=1.5", "--gain", "b.wav=-3", "--volume", "0.8", "--fade", "0.5",
          "--loop", "a.wav", "--duck", "a.wav=12", "--length", "0.5"]),
        ("blender_sfx", {"effect": "whoosh", "out_file": "w.wav", "seconds": 0.5,
                         "seed": 2, "volume": 0.8},
         ["--seconds", "0.5", "--seed", "2", "--volume", "0.8"]),
    ]
    problems = []
    for tool, arguments, expected in cases:
        argv, _image = mcp_server._build_cli_args(tool, arguments)
        missing = [value for value in expected if value not in argv]
        if missing:
            problems.append("{}: {}".format(tool, missing))
    check("the optional flags of the new tools reach client.py", not problems, str(problems))

    inline = []
    for tool, arguments in (
            ("blender_thumbnail", {"source": "frames", "file": "t.jpg"}),
            ("blender_grade", {"source": "frames", "out": "g.png", "lut": "l.cube"}),
            ("blender_storyboard", {"file": "b.jpg"}),
            ("blender_waveform", {"file": "m.wav", "out_file": "w.png"})):
        arguments["include_image"] = False
        _argv, image = mcp_server._build_cli_args(tool, arguments)
        if image is not None:
            inline.append(tool)
    check("include_image false keeps the picture out of the reply", not inline, str(inline))

    try:
        mcp_server._build_cli_args("blender_criteria", {"lines": "Ball"})
        refused = False
    except ValueError:
        refused = True
    check("blender_criteria refuses a string instead of a list", refused)

    try:
        mcp_server._build_cli_args("blender_imgstats", {"file": "out/a.png", "at": [None, 1]})
        refused = False
    except ValueError:
        refused = True
    check("blender_imgstats refuses a pixel that is not a number", refused)
    resp = mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 32, "method": "tools/call",
        "params": {"name": "blender_imgstats",
                   "arguments": {"file": "out/a.png", "at": [None, 1]}}})
    check("a bad imgstats pixel is invalid params, not an internal error",
          resp.get("error", {}).get("code") == -32602, str(resp))


def test_name_reaches_the_client():
    """A session name must arrive before the command; the client refuses it after."""
    seen = []

    def fake_runner(args, workdir=None, timeout=None):
        seen.append(args)
        return 0, "ok"

    mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 30, "method": "tools/call",
        "params": {"name": "blender_scene", "arguments": {"name": "work"}},
    }, runner=fake_runner)
    check("blender_scene calls client.py with --name before the command",
          seen[-1] == ["--name", "work", "scene"], str(seen[-1]))

    mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 31, "method": "tools/call",
        "params": {"name": "blender_video",
                   "arguments": {"frames_dir": "out/frames", "out_file": "out/a.mp4",
                                 "audio": "out/music.wav", "name": "work"}},
    }, runner=fake_runner)
    check("blender_video calls client.py with --name first and --audio FILE",
          seen[-1] == ["--name", "work", "video", "out/frames", "out/a.mp4",
                       "--audio", "out/music.wav"], str(seen[-1]))

    mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 32, "method": "tools/call",
        "params": {"name": "blender_import",
                   "arguments": {"file": "out/a.fbx", "name": "work",
                                 "model_name": "Car"}}},
        runner=fake_runner)
    check("import keeps the session --name first and the model --name after import",
          seen[-1][:3] == ["--name", "work", "import"]
          and seen[-1][-2:] == ["--name", "Car"], str(seen[-1]))

    with tempfile.TemporaryDirectory() as session:
        code, resps, err = _rpc_stdio([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1.0"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "blender_ping", "arguments": {"name": "audit"}}},
        ], env=dict(os.environ, BLENDER_AI_FIRST_DIR=session))
    text = resps[1]["result"]["content"][0]["text"] if len(resps) > 1 else err
    check("blender_ping with a name reaches client.py, not the argument parser",
          code == 0 and "unrecognized arguments" not in text and
          ("No running" in text or "no Blender" in text.lower()), str(text)[:200])


def test_load_command():
    args = clientlib.build_parser().parse_args(["load", "out/scene.blend"])
    check("client.py load FILE is a command",
          args.command == "load" and args.file == "out/scene.blend", str(args))
    try:
        compile(clientlib._load_code("/tmp/scene.blend"), "<load>", "exec")
        valid = True
    except SyntaxError as ex:
        valid = str(ex)
    check("the code that load sends to Blender is valid Python", valid is True, str(valid))
    with tempfile.TemporaryDirectory() as session:
        done = subprocess.run(
            [sys.executable, os.path.join(ROOT, "client.py"), "load", "out/scene.blend"],
            capture_output=True, text=True, cwd=ROOT, timeout=60,
            env=dict(os.environ, BLENDER_AI_FIRST_DIR=session))
    check("client.py load is known to the client (not 'unknown command')",
          "unknown command" not in done.stderr, done.stderr.strip()[-200:])


def test_core_tools():
    names = [tool["name"] for tool in mcp_server.listed_tools()]
    check("the core list is exactly CORE_TOOLS and every name exists",
          set(names) == set(mcp_server.CORE_TOOLS) and
          len(names) == len(mcp_server.CORE_TOOLS) and
          set(names) <= mcp_server.TOOL_NAMES, str(len(names)))
    required = {"blender_start", "blender_run", "blender_scene", "blender_inspect",
                "blender_look", "blender_check", "blender_checkpoint", "blender_restore",
                "blender_undo", "blender_render", "blender_video", "blender_sheet",
                "blender_preset",
                "blender_save", "blender_load", "blender_report", "blender_cmd"}
    check("the core set has every step of the agent guide", required <= set(names), str(names))
    old = os.environ.get("BLENDER_AI_FIRST_MCP_TOOLS")
    os.environ["BLENDER_AI_FIRST_MCP_TOOLS"] = " all "
    try:
        all_names = [tool["name"] for tool in mcp_server.listed_tools()]
    finally:
        if old is None:
            os.environ.pop("BLENDER_AI_FIRST_MCP_TOOLS", None)
        else:
            os.environ["BLENDER_AI_FIRST_MCP_TOOLS"] = old
    check("BLENDER_AI_FIRST_MCP_TOOLS=all lists all 62",
          all_names == [tool["name"] for tool in mcp_server.TOOLS] and len(all_names) == 62,
          str(len(all_names)))

    seen = []

    def fake_runner(args, workdir=None, timeout=None):
        seen.append(args)
        return 0, "ok"

    resp = mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 40, "method": "tools/call",
        "params": {"name": "blender_track", "arguments": {"pattern": "Ball"}}},
        runner=fake_runner)
    check("a tool that the core list hides is still callable",
          "error" not in resp and seen and seen[-1][-1] == "Ball", str(resp))

    with tempfile.TemporaryDirectory() as session:
        clean = dict(os.environ, BLENDER_AI_FIRST_DIR=session)
        clean.pop("BLENDER_AI_FIRST_MCP_TOOLS", None)
        code, resps, err = _rpc_stdio([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1.0"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ], env=clean)
    listed = resps[1]["result"]["tools"] if len(resps) > 1 else []
    check("stdio tools/list shows the core set",
          code == 0 and len(listed) == len(mcp_server.CORE_TOOLS),
          "{} {}".format(code, len(listed)))

    with tempfile.TemporaryDirectory() as session:
        code, resps, err = _rpc_stdio([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1.0"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ], env=dict(os.environ, BLENDER_AI_FIRST_DIR=session,
                    BLENDER_AI_FIRST_MCP_TOOLS="all"))
    listed = resps[1]["result"]["tools"] if len(resps) > 1 else []
    check("stdio tools/list shows all 62 with the variable",
          code == 0 and len(listed) == 62, "{} {}".format(code, len(listed)))


def test_docs_table():
    path = os.path.join(ROOT, "docs", "mcp.md")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    start = text.index("| Category |")
    end = text.index("\n\n", start)
    table = text[start:end]
    missing = sorted(name for name in mcp_server.TOOL_NAMES
                     if "`{}`".format(name) not in table)
    check("docs/mcp.md names every tool", not missing, str(missing))
    check("docs/mcp.md tells how to list all tools", "BLENDER_AI_FIRST_MCP_TOOLS=all" in text)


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
    test_tool_arguments_parse()
    test_name_reaches_the_client()
    test_core_tools()
    test_docs_table()
    test_load_command()
    test_agent_guides()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
