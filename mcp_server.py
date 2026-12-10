"""Zero-dependency MCP (Model Context Protocol) stdio server for blender-ai-first.

Exposes the commands of `client.py` as typed MCP tools, resources, and prompts over
newline-delimited JSON-RPC 2.0 on stdin/stdout. Visual commands (`blender_look`,
`blender_sheet`) automatically attach the generated image inline as a base64 MCP image
content block so vision-capable agents see the scene in a single tool call.

Run directly:
    python3 mcp_server.py

Or after `pip install blender-ai-first`:
    blender-ai-first-mcp

Environment variables:
    BLENDER_AI_FIRST_WORKDIR   Working directory for relative paths like `out/look.jpg`
                               (default: current working directory).
    BLENDER_AI_FIRST_TIMEOUT   Default subprocess timeout in seconds (default: 120).
"""
import base64
import json
import mimetypes
import os
import subprocess
import sys

if sys.version_info < (3, 8):
    sys.exit("mcp_server.py needs Python 3.8 or newer, this is Python {:d}.{:d}".format(
        *sys.version_info[:2]))

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER_NAME = "blender-ai-first"
SERVER_VERSION = "0.39.0"
PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
MAX_IMAGE_BYTES = 8 * 1024 * 1024
DEFAULT_TIMEOUT = 120


def _client_command():
    """Return argv prefix to invoke client.py / clientlib."""
    client_py = os.path.join(HERE, "client.py")
    if os.path.isfile(client_py):
        return [sys.executable, client_py]
    clientlib_py = os.path.join(HERE, "clientlib.py")
    if os.path.isfile(clientlib_py):
        return [sys.executable, clientlib_py]
    return [sys.executable, "-m", "blender_ai_first.clientlib"]


def _workdir(override=None):
    if override:
        return os.path.abspath(override)
    env_dir = os.environ.get("BLENDER_AI_FIRST_WORKDIR", "").strip()
    return os.path.abspath(env_dir) if env_dir else os.getcwd()


def _default_timeout():
    raw = os.environ.get("BLENDER_AI_FIRST_TIMEOUT", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
        return value if value > 0 else DEFAULT_TIMEOUT
    except ValueError:
        return DEFAULT_TIMEOUT


def run_client(args, workdir=None, timeout=None):
    """Run `client.py` with `args` and return (returncode, combined_output)."""
    cwd = _workdir(workdir)
    limit = _default_timeout() if timeout is None else timeout
    cmd = _client_command() + [str(a) for a in args]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        done = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=limit if limit and limit > 0 else None,
        )
    except subprocess.TimeoutExpired as ex:
        out = (ex.stdout or "") + (ex.stderr or "")
        return 124, (out + "\nTimed out after {}s".format(limit)).strip()
    except OSError as ex:
        return 1, "Failed to run client: {}".format(ex)
    combined = done.stdout or ""
    if done.stderr:
        combined = (combined + "\n" + done.stderr).strip() if combined else done.stderr.strip()
    return done.returncode, combined.strip()


def _image_block(path, workdir):
    """Read an image file and return an MCP image content block, or None."""
    if not path:
        return None
    full = path if os.path.isabs(path) else os.path.join(_workdir(workdir), path)
    if not os.path.isfile(full):
        return None
    try:
        size = os.path.getsize(full)
    except OSError:
        return None
    if size <= 0 or size > MAX_IMAGE_BYTES:
        return None
    mime, _enc = mimetypes.guess_type(full)
    if not mime or not mime.startswith("image/"):
        ext = os.path.splitext(full)[1].lower()
        mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp", ".gif": "image/gif"}.get(ext)
    if not mime:
        return None
    try:
        with open(full, "rb") as fh:
            encoded = base64.b64encode(fh.read()).decode("ascii")
    except OSError:
        return None
    return {"type": "image", "data": encoded, "mimeType": mime}


def _name_flag(arguments):
    name = arguments.get("name")
    return ["--name", str(name)] if name else []


def _schema(properties=None, required=None):
    obj = {"type": "object", "properties": properties or {}, "additionalProperties": False}
    if required:
        obj["required"] = list(required)
    return obj


TOOLS = [
    {
        "name": "blender_start",
        "description": "Start a headless Blender background session.",
        "inputSchema": _schema({
            "blender": {"type": "string", "description": "Path to Blender executable or Python with bpy."},
            "name": {"type": "string", "description": "Optional named session identifier."},
            "watch": {"type": "boolean", "description": "Auto-restart Blender on crash or hang."},
            "sandbox": {"type": "boolean", "description": "Enable Python audit-hook sandbox."},
            "no_gpu": {"type": "boolean", "description": "Force CPU Cycles rendering without GPU context."},
        }),
    },
    {
        "name": "blender_stop",
        "description": "Stop the running headless Blender session.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_ping",
        "description": "Check if headless Blender is running and show version and memory (rss_mb).",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_doctor",
        "description": "Diagnose Blender, GPU, FFmpeg, and disk readiness; optionally repair with fix=true.",
        "inputSchema": _schema({
            "blender": {"type": "string", "description": "Path to Blender executable or Python with bpy."},
            "fix": {"type": "boolean", "description": "Apply automatic fixes (e.g. fallback to CPU Cycles)."},
        }),
    },
    {
        "name": "blender_help",
        "description": "Read the concise command and helper reference. Call once per session or with a topic/name.",
        "inputSchema": _schema({
            "topic": {"type": "string", "description": "Optional topic or helper name (e.g. 'recipes', 'camera')."},
        }),
    },
    {
        "name": "blender_run",
        "description": "Execute Python code (with bpy and kit helpers preloaded) or a script file inside Blender.",
        "inputSchema": _schema({
            "code": {"type": "string", "description": "Inline Python code to execute (-c)."},
            "file": {"type": "string", "description": "Path to a Python script file to execute."},
            "atomic": {"type": "boolean", "description": "Rollback scene if execution raises an error."},
            "timeout": {"type": "number", "description": "Step timeout in seconds (default 100, 0 = no limit)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_do",
        "description": "Run several client.py commands in one call, separated by ';' (supports '||' and 'try').",
        "inputSchema": _schema({
            "commands": {"type": "string", "description": "Command chain, e.g. 'scene; check; look out/a.jpg --fast'."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["commands"]),
    },
    {
        "name": "blender_scene",
        "description": "Get a compact text overview of objects, cameras, lights, materials, and frame range.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_inspect",
        "description": "Inspect detailed transform, bounds, modifiers, and materials of a named object.",
        "inputSchema": _schema({
            "object_name": {"type": "string", "description": "Exact Blender object name to inspect."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["object_name"]),
    },
    {
        "name": "blender_look",
        "description": "Render a preview image of the current scene and return it inline as an image.",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "Output image path (default: out/look.jpg)."},
            "fast": {"type": "boolean", "description": "Fast layout preview (--fast)."},
            "frame": {"type": "integer", "description": "Frame number to render (--frame)."},
            "camera": {"type": "string", "description": "Camera object name (--camera)."},
            "views": {"type": "boolean", "description": "Render multi-angle overview (--views)."},
            "include_image": {"type": "boolean", "description": "Attach rendered image inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_critique",
        "description": "Evaluate scene composition and lighting with rule-of-thumb checks.",
        "inputSchema": _schema({
            "frame": {"type": "integer", "description": "Optional frame number to critique."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_check",
        "description": "Run quality checks (E = errors, W = warnings) on the scene, rendered frames, or video.",
        "inputSchema": _schema({
            "frames_dir": {"type": "string", "description": "Optional rendered frames directory to check."},
            "video": {"type": "string", "description": "Optional video file path to check (--video)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_render",
        "description": "Render animation frames to a directory (incremental by default; hands off long renders).",
        "inputSchema": _schema({
            "out_dir": {"type": "string", "description": "Output frames directory (default: out/frames)."},
            "draft": {"type": "boolean", "description": "Half resolution and fewer samples (--draft)."},
            "all": {"type": "boolean", "description": "Re-render all frames, ignoring cache (--all)."},
            "missing": {"type": "boolean", "description": "Render only missing frames (--missing)."},
            "detach": {"type": "boolean", "description": "Start render immediately in background (--detach)."},
            "estimate": {"type": "boolean", "description": "Estimate render time without rendering (--estimate)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_video",
        "description": "Encode rendered frames into a video file (MP4, WebM, GIF, MOV, MKV).",
        "inputSchema": _schema({
            "frames_dir": {"type": "string", "description": "Input frames directory (e.g. out/frames)."},
            "out_file": {"type": "string", "description": "Output video file path (e.g. out/film.mp4)."},
            "fps": {"type": "number", "description": "Optional frames per second (--fps)."},
            "audio": {"type": "boolean", "description": "Include scene audio (--audio)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["frames_dir", "out_file"]),
    },
    {
        "name": "blender_sheet",
        "description": "Create a contact sheet from frames or a video and return it inline as an image.",
        "inputSchema": _schema({
            "source": {"type": "string", "description": "Frames directory or video file path."},
            "out_file": {"type": "string", "description": "Output sheet image path (default: out/sheet.jpg)."},
            "shots": {"type": "boolean", "description": "Group sheet by shots (--shots)."},
            "include_image": {"type": "boolean", "description": "Attach sheet image inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["source"]),
    },
    {
        "name": "blender_save",
        "description": "Save the current Blender scene to a .blend file.",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "Destination .blend path (e.g. out/scene.blend)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["path"]),
    },
    {
        "name": "blender_load",
        "description": "Load a .blend file into the headless Blender session.",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "Path to the .blend file to open."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["path"]),
    },
    {
        "name": "blender_checkpoint",
        "description": "Save a named checkpoint of the current scene before risky steps.",
        "inputSchema": _schema({
            "checkpoint_name": {"type": "string", "description": "Checkpoint identifier."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["checkpoint_name"]),
    },
    {
        "name": "blender_restore",
        "description": "Restore a previously saved named checkpoint.",
        "inputSchema": _schema({
            "checkpoint_name": {"type": "string", "description": "Checkpoint identifier to restore."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["checkpoint_name"]),
    },
    {
        "name": "blender_undo",
        "description": "Undo the previous scene-modifying step.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_api",
        "description": "Inspect Blender 5.x API properties, node types, or operators before guessing names.",
        "inputSchema": _schema({
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Arguments to `client.py api`, e.g. ['find', 'Emission'] or ['op', 'mesh.bevel'].",
            },
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["args"]),
    },
    {
        "name": "blender_recipe",
        "description": "List tested scene recipes or print the code of a specific recipe.",
        "inputSchema": _schema({
            "recipe_name": {"type": "string", "description": "Optional recipe name to inspect."},
        }),
    },
    {
        "name": "blender_build",
        "description": "Build a scene declaratively from a YAML or JSON specification file.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Path to YAML or JSON scene file."},
            "plan": {"type": "boolean", "description": "Print build plan without executing (--plan)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_jobs",
        "description": "List or cancel background render jobs.",
        "inputSchema": _schema({
            "cancel": {"type": "string", "description": "Optional job ID or 'all' to cancel."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_wait",
        "description": "Wait for background render jobs to progress or finish.",
        "inputSchema": _schema({
            "timeout": {"type": "number", "description": "Maximum seconds to wait (default 100)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_cmd",
        "description": "Run any `client.py` subcommand with raw arguments (escape hatch for advanced flags).",
        "inputSchema": _schema({
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "CLI arguments passed to client.py, e.g. ['report', 'out/report.md'].",
            },
            "image_path": {
                "type": "string",
                "description": "Optional path to an image created by the command to attach inline.",
            },
        }, required=["args"]),
    },
]

TOOL_NAMES = {tool["name"] for tool in TOOLS}

RESOURCES = [
    {
        "uri": "blender://guide",
        "name": "Agent Operating Guide",
        "description": "Concise workflow and rules for operating blender-ai-first with minimal tokens.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "blender://recipes",
        "name": "Scene Recipes",
        "description": "List of tested starter recipes available via `recipe`.",
        "mimeType": "text/plain",
    },
]

PROMPTS = [
    {
        "name": "blender_create_scene",
        "description": "Step-by-step workflow prompt for building, checking, and rendering a 3D scene.",
        "arguments": [
            {
                "name": "goal",
                "description": "What 3D scene or animation to build.",
                "required": True,
            },
        ],
    },
]


def _build_cli_args(tool_name, arguments):
    """Map an MCP tool call to (client_args, image_path_or_None)."""
    args = arguments or {}
    if tool_name == "blender_start":
        cmd = ["start"] + _name_flag(args)
        if args.get("blender"):
            cmd += ["--blender", str(args["blender"])]
        if args.get("watch"):
            cmd.append("--watch")
        if args.get("sandbox"):
            cmd.append("--sandbox")
        if args.get("no_gpu"):
            cmd.append("--no-gpu")
        return cmd, None

    if tool_name == "blender_stop":
        return ["stop"] + _name_flag(args), None

    if tool_name == "blender_ping":
        return ["ping"] + _name_flag(args), None

    if tool_name == "blender_doctor":
        cmd = ["doctor"]
        if args.get("blender"):
            cmd += ["--blender", str(args["blender"])]
        if args.get("fix"):
            cmd.append("--fix")
        return cmd, None

    if tool_name == "blender_help":
        cmd = ["help"]
        if args.get("topic"):
            cmd.append(str(args["topic"]))
        return cmd, None

    if tool_name == "blender_run":
        code = args.get("code")
        script = args.get("file")
        if not code and not script:
            raise ValueError("blender_run requires either 'code' or 'file'")
        cmd = ["run"] + _name_flag(args)
        if args.get("atomic"):
            cmd.append("--atomic")
        if args.get("timeout") is not None:
            cmd += ["--timeout", str(args["timeout"])]
        if code:
            cmd += ["-c", str(code)]
        else:
            cmd.append(str(script))
        return cmd, None

    if tool_name == "blender_do":
        commands = args.get("commands")
        if not commands:
            raise ValueError("blender_do requires 'commands'")
        return ["do"] + _name_flag(args) + [str(commands)], None

    if tool_name == "blender_scene":
        return ["scene"] + _name_flag(args), None

    if tool_name == "blender_inspect":
        obj = args.get("object_name")
        if not obj:
            raise ValueError("blender_inspect requires 'object_name'")
        return ["inspect"] + _name_flag(args) + [str(obj)], None

    if tool_name == "blender_look":
        path = str(args.get("path") or "out/look.jpg")
        cmd = ["look"] + _name_flag(args) + [path]
        if args.get("fast"):
            cmd.append("--fast")
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("camera"):
            cmd += ["--camera", str(args["camera"])]
        if args.get("views"):
            cmd.append("--views")
        include = args.get("include_image", True)
        return cmd, (path if include else None)

    if tool_name == "blender_critique":
        cmd = ["critique"] + _name_flag(args)
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        return cmd, None

    if tool_name == "blender_check":
        cmd = ["check"] + _name_flag(args)
        if args.get("frames_dir"):
            cmd.append(str(args["frames_dir"]))
        if args.get("video"):
            cmd += ["--video", str(args["video"])]
        return cmd, None

    if tool_name == "blender_render":
        out_dir = str(args.get("out_dir") or "out/frames")
        cmd = ["render"] + _name_flag(args) + [out_dir]
        if args.get("draft"):
            cmd.append("--draft")
        if args.get("all"):
            cmd.append("--all")
        if args.get("missing"):
            cmd.append("--missing")
        if args.get("detach"):
            cmd.append("--detach")
        if args.get("estimate"):
            cmd.append("--estimate")
        return cmd, None

    if tool_name == "blender_video":
        frames_dir = args.get("frames_dir")
        out_file = args.get("out_file")
        if not frames_dir or not out_file:
            raise ValueError("blender_video requires 'frames_dir' and 'out_file'")
        cmd = ["video"] + _name_flag(args) + [str(frames_dir), str(out_file)]
        if args.get("fps") is not None:
            cmd += ["--fps", str(args["fps"])]
        if args.get("audio"):
            cmd.append("--audio")
        return cmd, None

    if tool_name == "blender_sheet":
        source = args.get("source")
        if not source:
            raise ValueError("blender_sheet requires 'source'")
        out_file = str(args.get("out_file") or "out/sheet.jpg")
        cmd = ["sheet"] + _name_flag(args) + [str(source), out_file]
        if args.get("shots"):
            cmd.append("--shots")
        include = args.get("include_image", True)
        return cmd, (out_file if include else None)

    if tool_name == "blender_save":
        path = args.get("path")
        if not path:
            raise ValueError("blender_save requires 'path'")
        return ["save"] + _name_flag(args) + [str(path)], None

    if tool_name == "blender_load":
        path = args.get("path")
        if not path:
            raise ValueError("blender_load requires 'path'")
        return ["load"] + _name_flag(args) + [str(path)], None

    if tool_name == "blender_checkpoint":
        cp = args.get("checkpoint_name")
        if not cp:
            raise ValueError("blender_checkpoint requires 'checkpoint_name'")
        return ["checkpoint"] + _name_flag(args) + [str(cp)], None

    if tool_name == "blender_restore":
        cp = args.get("checkpoint_name")
        if not cp:
            raise ValueError("blender_restore requires 'checkpoint_name'")
        return ["restore"] + _name_flag(args) + [str(cp)], None

    if tool_name == "blender_undo":
        return ["undo"] + _name_flag(args), None

    if tool_name == "blender_api":
        raw = args.get("args")
        if not isinstance(raw, list) or not raw:
            raise ValueError("blender_api requires a non-empty 'args' list")
        return ["api"] + _name_flag(args) + [str(x) for x in raw], None

    if tool_name == "blender_recipe":
        cmd = ["recipe"]
        if args.get("recipe_name"):
            cmd.append(str(args["recipe_name"]))
        return cmd, None

    if tool_name == "blender_build":
        spec = args.get("file")
        if not spec:
            raise ValueError("blender_build requires 'file'")
        cmd = ["build"] + _name_flag(args) + [str(spec)]
        if args.get("plan"):
            cmd.append("--plan")
        return cmd, None

    if tool_name == "blender_jobs":
        cmd = ["jobs"] + _name_flag(args)
        if args.get("cancel"):
            cmd += ["--cancel", str(args["cancel"])]
        return cmd, None

    if tool_name == "blender_wait":
        cmd = ["wait"] + _name_flag(args)
        if args.get("timeout") is not None:
            cmd += ["--timeout", str(args["timeout"])]
        return cmd, None

    if tool_name == "blender_cmd":
        raw = args.get("args")
        if not isinstance(raw, list) or not raw:
            raise ValueError("blender_cmd requires a non-empty 'args' list")
        return [str(x) for x in raw], args.get("image_path")

    raise KeyError(tool_name)


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _result(req_id, payload):
    return {"jsonrpc": "2.0", "id": req_id, "result": payload}


def _read_guide():
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = os.path.join(HERE, name)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                return fh.read()
    return "Operate headless Blender through blender_* MCP tools. Start with blender_ping / blender_start and blender_help."


def handle_message(message, runner=None, workdir=None):
    """Handle one parsed JSON-RPC 2.0 request/notification. Returns response dict or None."""
    if not isinstance(message, dict):
        return _error(None, -32600, "Invalid Request: expected JSON object")

    req_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}

    if not isinstance(method, str):
        return _error(req_id, -32600, "Invalid Request: missing method")

    # Notifications have no 'id' and must not produce a response.
    if req_id is None and method.startswith("notifications/"):
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion", PROTOCOL_VERSION)
        negotiated = client_version if client_version in SUPPORTED_PROTOCOLS else PROTOCOL_VERSION
        return _result(req_id, {
            "protocolVersion": negotiated,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Headless Blender for AI agents. Call blender_ping (or blender_start), "
                "read blender_help once per session, build in small steps, inspect with "
                "blender_look (returns inline images), verify with blender_check, and put "
                "all outputs in out/."
            ),
        })

    if method == "ping":
        return _result(req_id, {})

    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if tool_name not in TOOL_NAMES:
            return _error(req_id, -32602, "Unknown tool: {}".format(tool_name))
        if not isinstance(arguments, dict):
            return _error(req_id, -32602, "Tool arguments must be a JSON object")
        try:
            cli_args, image_path = _build_cli_args(tool_name, arguments)
        except ValueError as ex:
            return _error(req_id, -32602, str(ex))

        exec_fn = runner or run_client
        code, output = exec_fn(cli_args, workdir=workdir)
        content = [{"type": "text", "text": output or ("ok" if code == 0 else "exit {}".format(code))}]
        if code == 0 and image_path:
            img = _image_block(image_path, workdir)
            if img is not None:
                content.append(img)
        return _result(req_id, {"content": content, "isError": code != 0})

    if method == "resources/list":
        return _result(req_id, {"resources": RESOURCES})

    if method == "resources/read":
        uri = params.get("uri")
        if uri == "blender://guide":
            return _result(req_id, {
                "contents": [{
                    "uri": uri,
                    "mimeType": "text/markdown",
                    "text": _read_guide(),
                }],
            })
        if uri == "blender://recipes":
            exec_fn = runner or run_client
            _code, text = exec_fn(["recipe"], workdir=workdir)
            return _result(req_id, {
                "contents": [{
                    "uri": uri,
                    "mimeType": "text/plain",
                    "text": text,
                }],
            })
        return _error(req_id, -32602, "Unknown resource URI: {}".format(uri))

    if method == "prompts/list":
        return _result(req_id, {"prompts": PROMPTS})

    if method == "prompts/get":
        name = params.get("name")
        prompt_args = params.get("arguments") or {}
        if name != "blender_create_scene":
            return _error(req_id, -32602, "Unknown prompt: {}".format(name))
        goal = str(prompt_args.get("goal") or "a 3D scene")
        return _result(req_id, {
            "description": "Workflow for building and verifying a Blender scene with minimal tokens.",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            "Build the following in headless Blender using the blender_* MCP tools: "
                            "{goal}\n\n"
                            "Follow this workflow:\n"
                            "1. Call blender_ping; if not running, call blender_start.\n"
                            "2. Call blender_help once (and blender_recipe if a starter fits).\n"
                            "3. Reset cleanly, then build in small atomic steps.\n"
                            "4. Call blender_look (fast=true first, then full) to visually inspect.\n"
                            "5. Call blender_check and fix all E errors before final render.\n"
                            "6. Render frames/video into out/, verify with blender_sheet, and save out/scene.blend."
                        ).format(goal=goal),
                    },
                },
            ],
        })

    if req_id is None:
        return None
    return _error(req_id, -32601, "Method not found: {}".format(method))


def serve(stdin=None, stdout=None, runner=None, workdir=None):
    """Run the newline-delimited JSON-RPC 2.0 stdio loop until EOF."""
    inp = sys.stdin if stdin is None else stdin
    out = sys.stdout if stdout is None else stdout
    for raw in inp:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as ex:
            response = _error(None, -32700, "Parse error: {}".format(ex))
        else:
            try:
                response = handle_message(message, runner=runner, workdir=workdir)
            except Exception as ex:
                req_id = message.get("id") if isinstance(message, dict) else None
                response = _error(req_id, -32603, "Internal error: {}".format(ex))
        if response is not None:
            out.write(json.dumps(response, ensure_ascii=False) + "\n")
            out.flush()
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        sys.stderr.write(
            "blender-ai-first MCP stdio server (JSON-RPC 2.0 over stdin/stdout).\n"
            "Configure in Claude Desktop, Cursor, VS Code, or Claude Code:\n"
            "  python3 mcp_server.py\n"
        )
        return 0
    return serve()


if __name__ == "__main__":
    sys.exit(main())
