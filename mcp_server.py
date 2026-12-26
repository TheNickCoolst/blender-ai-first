"""Zero-dependency MCP (Model Context Protocol) stdio server for blender-ai-first.

Exposes the commands of `client.py` as typed MCP tools, resources, resource templates,
and prompts over newline-delimited JSON-RPC 2.0 on stdin/stdout. Visual commands
(`blender_look`, `blender_sheet`, `blender_still`, `blender_diff`, `blender_import`,
`blender_export`) automatically attach generated images inline as base64 MCP image
content blocks so vision-capable agents see the scene in a single tool call.

Run directly:
    python3 mcp_server.py

Or after `pip install blender-ai-first`:
    blender-ai-first-mcp

Environment variables:
    BLENDER_AI_FIRST_WORKDIR       Working directory for relative paths like `out/look.jpg`
                                   (default: current working directory).
    BLENDER_AI_FIRST_TIMEOUT       Default subprocess timeout in seconds (default: 120).
    BLENDER_AI_FIRST_MAX_IMAGE_MB  Maximum inline image size in MB (default: 8).
"""
import base64
import json
import mimetypes
import os
import subprocess
import sys
from urllib.parse import unquote

if sys.version_info < (3, 8):
    sys.exit("mcp_server.py needs Python 3.8 or newer, this is Python {:d}.{:d}".format(
        *sys.version_info[:2]))

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER_NAME = "blender-ai-first"
SERVER_VERSION = "0.39.0"
PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
DEFAULT_MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = DEFAULT_MAX_IMAGE_BYTES
DEFAULT_TIMEOUT = 120
DEFAULT_LONG_TIMEOUT = 600
OBJECT_URI_PREFIX = "blender://objects/"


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


def _max_image_bytes():
    raw = os.environ.get("BLENDER_AI_FIRST_MAX_IMAGE_MB", "").strip()
    if not raw:
        return MAX_IMAGE_BYTES
    try:
        mb = float(raw)
        return int(mb * 1024 * 1024) if mb > 0 else MAX_IMAGE_BYTES
    except ValueError:
        return MAX_IMAGE_BYTES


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


def _image_block_with_note(path, workdir):
    """Read an image file and return (mcp_image_block_or_None, diagnostic_note_or_None)."""
    if not path:
        return None, None
    full = path if os.path.isabs(path) else os.path.join(_workdir(workdir), path)
    if not os.path.isfile(full):
        return None, "[image not attached: file not found: {}]".format(path)
    try:
        size = os.path.getsize(full)
    except OSError as ex:
        return None, "[image not attached: cannot stat {}: {}]".format(path, ex)
    if size <= 0:
        return None, "[image not attached: file is empty: {}]".format(path)
    limit = _max_image_bytes()
    if size > limit:
        return None, (
            "[image not attached: {} is {:.1f} MB (limit {:.1f} MB); "
            "try smaller --width/--fast or raise BLENDER_AI_FIRST_MAX_IMAGE_MB]"
        ).format(path, size / (1024.0 * 1024.0), limit / (1024.0 * 1024.0))
    mime, _enc = mimetypes.guess_type(full)
    if not mime or not mime.startswith("image/"):
        ext = os.path.splitext(full)[1].lower()
        mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp", ".gif": "image/gif"}.get(ext)
    if not mime:
        return None, "[image not attached: unsupported image type: {}]".format(path)
    try:
        with open(full, "rb") as fh:
            encoded = base64.b64encode(fh.read()).decode("ascii")
    except OSError as ex:
        return None, "[image not attached: cannot read {}: {}]".format(path, ex)
    return {"type": "image", "data": encoded, "mimeType": mime}, None


def _image_block(path, workdir):
    """Read an image file and return an MCP image content block, or None."""
    block, _note = _image_block_with_note(path, workdir)
    return block


def _global_flags(arguments):
    """Top-level flags accepted by client.py before the subcommand."""
    flags = []
    name = arguments.get("name")
    if name:
        flags += ["--name", str(name)]
    return flags


def _schema(properties=None, required=None):
    obj = {"type": "object", "properties": properties or {}, "additionalProperties": False}
    if required:
        obj["required"] = list(required)
    return obj


_NAME_PROP = {"type": "string", "description": "Optional named session identifier."}

TOOLS = [
    {
        "name": "blender_start",
        "description": "Start a headless Blender background session.",
        "inputSchema": _schema({
            "blender": {"type": "string", "description": "Path to Blender executable or Python with bpy."},
            "name": _NAME_PROP,
            "watch": {"type": "boolean", "description": "Auto-restart Blender on crash or hang."},
            "sandbox": {"type": "boolean", "description": "Enable Python audit-hook sandbox."},
            "no_gpu": {"type": "boolean", "description": "Force CPU Cycles rendering without GPU context."},
        }),
    },
    {
        "name": "blender_stop",
        "description": "Stop the running headless Blender session.",
        "inputSchema": _schema({"name": _NAME_PROP}),
    },
    {
        "name": "blender_ping",
        "description": "Check if headless Blender is running and show version and memory (rss_mb).",
        "inputSchema": _schema({"name": _NAME_PROP}),
    },
    {
        "name": "blender_doctor",
        "description": "Diagnose Blender, GPU, FFmpeg, and disk readiness; optionally repair with fix=true.",
        "inputSchema": _schema({
            "blender": {"type": "string", "description": "Path to Blender executable or Python with bpy."},
            "fix": {"type": "boolean", "description": "Apply automatic fixes (e.g. fallback to CPU Cycles)."},
            "json": {"type": "boolean", "description": "Emit structured JSON report (--json)."},
        }),
    },
    {
        "name": "blender_help",
        "description": "Read the concise command and helper reference. Call once per session or with a topic/name.",
        "inputSchema": _schema({
            "topic": {"type": "string", "description": "Optional topic or helper name (e.g. 'recipes', 'camera', 'extensions')."},
            "json": {"type": "boolean", "description": "Emit structured JSON (--json)."},
        }),
    },
    {
        "name": "blender_reset",
        "description": "Reset user variables in Blender while keeping bpy and kit helpers loaded.",
        "inputSchema": _schema({"name": _NAME_PROP}),
    },
    {
        "name": "blender_run",
        "description": "Execute Python code (with bpy and kit helpers preloaded) or a script file inside Blender.",
        "inputSchema": _schema({
            "code": {"type": "string", "description": "Inline Python code to execute (-c)."},
            "file": {"type": "string", "description": "Path to a Python script file to execute."},
            "atomic": {"type": "boolean", "description": "Rollback scene if execution raises an error."},
            "dry": {"type": "boolean", "description": "Preview what the code would change, then roll back."},
            "quiet": {"type": "boolean", "description": "Suppress change summary line."},
            "full": {"type": "boolean", "description": "Do not shorten long output."},
            "timeout": {"type": "number", "description": "Step timeout in seconds (default 100, 0 = no limit)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_do",
        "description": "Run several client.py commands in one call, separated by ';' (supports '||' and 'try').",
        "inputSchema": _schema({
            "commands": {"type": "string", "description": "Command chain, e.g. 'scene; check; look out/a.jpg --fast'."},
            "name": _NAME_PROP,
        }, required=["commands"]),
    },
    {
        "name": "blender_scene",
        "description": "Get a compact text overview of objects, cameras, lights, materials, and frame range.",
        "inputSchema": _schema({
            "diff": {"type": "string", "description": "Diff scene against a checkpoint name or scene --text file."},
            "text": {"type": "string", "description": "Write deterministic one-line-per-object text dump to FILE."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_inspect",
        "description": "Inspect detailed transform, bounds, modifiers, and materials of a named object (wildcards allowed).",
        "inputSchema": _schema({
            "object_name": {"type": "string", "description": "Blender object name or glob pattern."},
            "why": {"type": "boolean", "description": "Explain why the object is or is not visible in the camera."},
            "name": _NAME_PROP,
        }, required=["object_name"]),
    },
    {
        "name": "blender_measure",
        "description": "Measure distance/relationship between two objects, or angle at the second between three.",
        "inputSchema": _schema({
            "first": {"type": "string", "description": "First object name."},
            "second": {"type": "string", "description": "Second object name."},
            "third": {"type": "string", "description": "Optional third object name for angle measurement."},
            "name": _NAME_PROP,
        }, required=["first", "second"]),
    },
    {
        "name": "blender_look",
        "description": "Render a preview image of the current scene and return it inline as an image.",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "Output image path (default: out/look.jpg)."},
            "width": {"type": "integer", "description": "Preview width in pixels (default 480)."},
            "fast": {"type": "boolean", "description": "Fast Workbench layout preview (--fast)."},
            "frame": {"type": "integer", "description": "Frame number to render (--frame)."},
            "crop": {"type": "string", "description": "Crop preview tightly around the named object (--crop)."},
            "views": {"type": "boolean", "description": "Render camera + front/side/top multi-angle overview (--views)."},
            "shading": {"type": "string", "description": "Workbench shading mode (random, xray, matcap, flat, texture, cavity)."},
            "gray": {"type": "boolean", "description": "Grayscale value study (--gray)."},
            "include_image": {"type": "boolean", "description": "Attach rendered image inline (default: true)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_still",
        "description": "Render one full-resolution deliverable frame (.png, .jpg, .exr, .webp, .tif).",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Output still path (e.g. out/hero.png)."},
            "frame": {"type": "integer", "description": "Optional frame number to render (--frame)."},
            "transparent": {"type": "boolean", "description": "Render with transparent background (--transparent)."},
            "include_image": {"type": "boolean", "description": "Attach rendered image inline when format is web-displayable (default: true)."},
            "name": _NAME_PROP,
        }, required=["file"]),
    },
    {
        "name": "blender_diff",
        "description": "Compare two images and report what changed; optionally write and attach a diff image.",
        "inputSchema": _schema({
            "first": {"type": "string", "description": "First image path."},
            "second": {"type": "string", "description": "Second image path."},
            "out": {"type": "string", "description": "Optional output diff image path (--out)."},
            "include_image": {"type": "boolean", "description": "Attach diff image inline when 'out' is set (default: true)."},
            "name": _NAME_PROP,
        }, required=["first", "second"]),
    },
    {
        "name": "blender_critique",
        "description": "Evaluate scene composition and lighting with rule-of-thumb checks.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Optional existing image file to critique."},
            "frame": {"type": "integer", "description": "Optional frame number to critique."},
            "width": {"type": "integer", "description": "Width when rendering a fresh preview (default 320)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_check",
        "description": "Run quality checks (E = errors, W = warnings) on the scene, rendered frames, or video.",
        "inputSchema": _schema({
            "frames_dir": {"type": "string", "description": "Optional rendered frames directory to check."},
            "video": {"type": "string", "description": "Optional video file path to check (--video)."},
            "frames": {"type": "integer", "description": "Expected number of frames (--frames)."},
            "loop": {"type": "boolean", "description": "Check seamless loop continuity (--loop)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_render",
        "description": "Render animation frames to a directory (incremental by default; hands off long renders).",
        "inputSchema": _schema({
            "out_dir": {"type": "string", "description": "Output frames directory (default: out/frames)."},
            "start": {"type": "integer", "description": "First frame to render (--start)."},
            "end": {"type": "integer", "description": "Last frame to render (--end)."},
            "every": {"type": "integer", "description": "Render every Nth frame (--every)."},
            "draft": {"type": "boolean", "description": "Half resolution and fewer samples (--draft)."},
            "all": {"type": "boolean", "description": "Re-render all frames, ignoring cache (--all)."},
            "changed": {"type": "boolean", "description": "Render only frames whose scene changed (--changed)."},
            "missing": {"type": "boolean", "description": "Render only missing frames (--missing)."},
            "detach": {"type": "boolean", "description": "Start render immediately in background (--detach)."},
            "wait": {"type": "boolean", "description": "Wait for all frames in this step (--wait)."},
            "estimate": {"type": "boolean", "description": "Estimate render time without rendering (--estimate)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_video",
        "description": "Encode rendered frames into a video file (H.264 MP4 or ProRes MOV).",
        "inputSchema": _schema({
            "frames_dir": {"type": "string", "description": "Input frames directory (e.g. out/frames)."},
            "out_file": {"type": "string", "description": "Output video file path (e.g. out/film.mp4)."},
            "fps": {"type": "number", "description": "Optional frames per second (--fps)."},
            "quality": {"type": "string", "enum": ["lossless", "high", "medium", "low"], "description": "Encoding quality preset (--quality)."},
            "audio": {"type": "string", "description": "Optional audio file path to mux underneath (--audio FILE)."},
            "prores": {"type": "boolean", "description": "Encode .mov in ProRes (--prores)."},
            "name": _NAME_PROP,
        }, required=["frames_dir", "out_file"]),
    },
    {
        "name": "blender_sheet",
        "description": "Create a contact sheet from frames or a video and return it inline as an image.",
        "inputSchema": _schema({
            "source": {"type": "string", "description": "Frames directory or video file path."},
            "out_file": {"type": "string", "description": "Output sheet image path (default: out/sheet.jpg)."},
            "count": {"type": "integer", "description": "Number of frames to sample (--count)."},
            "columns": {"type": "integer", "description": "Grid column count (--columns)."},
            "width": {"type": "integer", "description": "Width per tile in pixels (--width)."},
            "shots": {"type": "boolean", "description": "Group sheet by shots (--shots)."},
            "include_image": {"type": "boolean", "description": "Attach sheet image inline (default: true)."},
            "name": _NAME_PROP,
        }, required=["source"]),
    },
    {
        "name": "blender_import",
        "description": "Import a 3D model file, auto-scaled and grounded, with optional probe or preview.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Path to input model file."},
            "size": {"type": "number", "description": "Target largest dimension in meters (--size)."},
            "at": {"type": "string", "description": "World position as 'X,Y,Z' (--at)."},
            "object_name": {"type": "string", "description": "Optional name for imported root (--name)."},
            "no_ground": {"type": "boolean", "description": "Do not shift onto z=0 (--no-ground)."},
            "probe": {"type": "boolean", "description": "Inspect file contents without changing the scene (--probe)."},
            "look": {"type": "string", "description": "Render preview picture of imported model to this path (--look)."},
            "include_image": {"type": "boolean", "description": "Attach --look image inline (default: true)."},
            "name": _NAME_PROP,
        }, required=["file"]),
    },
    {
        "name": "blender_export",
        "description": "Export scene objects to a 3D model file (glb, gltf, obj, fbx, stl, usd) and verify readback.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Destination model path."},
            "objects": {"type": "string", "description": "Glob pattern of objects to export (--objects)."},
            "no_modifiers": {"type": "boolean", "description": "Do not apply modifiers (--no-modifiers)."},
            "from_file": {"type": "string", "description": "Convert an existing model file without touching scene (--from)."},
            "look": {"type": "string", "description": "Render preview picture of exported model (--look)."},
            "web": {"type": "boolean", "description": "Generate companion model-viewer HTML page for glb/gltf (--web)."},
            "target_for": {"type": "string", "enum": ["unity", "unreal", "godot", "print"], "description": "Use target preset (--for)."},
            "include_image": {"type": "boolean", "description": "Attach --look image inline (default: true)."},
            "name": _NAME_PROP,
        }, required=["file"]),
    },
    {
        "name": "blender_save",
        "description": "Save the current Blender scene to a .blend file.",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "Destination .blend path (e.g. out/scene.blend)."},
            "name": _NAME_PROP,
        }, required=["path"]),
    },
    {
        "name": "blender_load",
        "description": "Load a .blend file into the headless Blender session.",
        "inputSchema": _schema({
            "path": {"type": "string", "description": "Path to the .blend file to open."},
            "name": _NAME_PROP,
        }, required=["path"]),
    },
    {
        "name": "blender_snapshot",
        "description": "Write, load, summarize, or structurally diff deterministic JSON scene snapshots.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Output snapshot JSON path (omit to print JSON)."},
            "load": {"type": "string", "description": "Load and replace the scene from this snapshot file (--load)."},
            "no_geometry": {"type": "boolean", "description": "Omit vertex/face arrays while keeping hashes (--no-geometry)."},
            "summary": {"type": "string", "description": "Summarize a snapshot file offline, no Blender needed (--summary)."},
            "diff": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
                "maxItems": 2,
                "description": "Structurally diff two snapshot files [A, B] offline (--diff).",
            },
            "json": {"type": "boolean", "description": "Emit JSON output with summary or diff (--json)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_history",
        "description": "List recent successful steps or save the full step history for replay.",
        "inputSchema": _schema({
            "count": {"type": "integer", "description": "Number of recent steps to show (default 20)."},
            "save": {"type": "string", "description": "Write full replayable history to FILE (--save)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_checkpoint",
        "description": "Save a named checkpoint of the current scene before risky steps.",
        "inputSchema": _schema({
            "checkpoint_name": {"type": "string", "description": "Checkpoint identifier."},
            "name": _NAME_PROP,
        }, required=["checkpoint_name"]),
    },
    {
        "name": "blender_restore",
        "description": "Restore a previously saved named checkpoint.",
        "inputSchema": _schema({
            "checkpoint_name": {"type": "string", "description": "Checkpoint identifier to restore."},
            "name": _NAME_PROP,
        }, required=["checkpoint_name"]),
    },
    {
        "name": "blender_undo",
        "description": "Undo previous scene-modifying steps.",
        "inputSchema": _schema({
            "steps": {"type": "integer", "description": "Number of steps to undo (default 1)."},
            "name": _NAME_PROP,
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
            "grep": {"type": "string", "description": "Filter output names containing TEXT (--grep)."},
            "full": {"type": "boolean", "description": "Do not shorten long answers (--full)."},
            "name": _NAME_PROP,
        }, required=["args"]),
    },
    {
        "name": "blender_recipe",
        "description": "List tested scene recipes, search them by keyword, or print the code of a specific recipe.",
        "inputSchema": _schema({
            "recipe_name": {"type": "string", "description": "Optional recipe name to inspect."},
            "search": {"type": "string", "description": "Filter recipes matching keyword TEXT (--search)."},
        }),
    },
    {
        "name": "blender_build",
        "description": "Build a scene declaratively from a YAML or JSON specification file.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Path to YAML or JSON scene file."},
            "plan": {"type": "boolean", "description": "Print build plan without executing; works offline (--plan)."},
            "json": {"type": "boolean", "description": "Emit structured JSON with plan=true (--json)."},
            "add": {"type": "boolean", "description": "Add into the existing scene instead of resetting (--add)."},
            "code": {"type": "boolean", "description": "Print the generated helper calls (--code)."},
            "timeout": {"type": "number", "description": "Build timeout in seconds."},
            "name": _NAME_PROP,
        }, required=["file"]),
    },
    {
        "name": "blender_jobs",
        "description": "List or cancel background render jobs.",
        "inputSchema": _schema({
            "cancel": {"type": "string", "description": "Optional job ID or 'all' to cancel."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_wait",
        "description": "Wait for background render jobs to progress or finish.",
        "inputSchema": _schema({
            "id": {"type": "string", "description": "Optional specific job ID to wait for."},
            "timeout": {"type": "number", "description": "Maximum seconds to wait (default 100)."},
            "name": _NAME_PROP,
        }),
    },
    {
        "name": "blender_cmd",
        "description": "Run any `client.py` subcommand with raw arguments (escape hatch for extensions and advanced flags).",
        "inputSchema": _schema({
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "CLI arguments passed to client.py, e.g. ['report', 'out/report.md'] or ['audit'].",
            },
            "image_path": {
                "type": "string",
                "description": "Optional path to an image created by the command to attach inline.",
            },
            "include_image": {
                "type": "boolean",
                "description": "Attach image_path inline when provided (default: true).",
            },
            "timeout": {
                "type": "number",
                "description": "Optional subprocess timeout in seconds (0 = no limit).",
            },
            "name": _NAME_PROP,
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
    {
        "uri": "blender://scene",
        "name": "Current Scene Summary",
        "description": "Compact summary of the active Blender scene (objects, lights, cameras, frames).",
        "mimeType": "text/plain",
    },
    {
        "uri": "blender://extensions",
        "name": "Loaded Extensions",
        "description": "Extension commands and helpers currently loaded from extensions/.",
        "mimeType": "text/plain",
    },
    {
        "uri": "blender://doctor",
        "name": "Environment Diagnostics",
        "description": "Readiness report for Blender, GPU, FFmpeg, and disk space.",
        "mimeType": "text/plain",
    },
]

RESOURCE_TEMPLATES = [
    {
        "uriTemplate": "blender://objects/{name}",
        "name": "Scene Object Inspection",
        "description": "Inspect transform, bounds, modifiers, and materials of a named Blender object.",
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
    {
        "name": "blender_product_shot",
        "description": "Workflow prompt for lighting, framing, checking, and delivering a studio product shot.",
        "arguments": [
            {
                "name": "product",
                "description": "Product object or scene to photograph.",
                "required": True,
            },
        ],
    },
    {
        "name": "blender_review_scene",
        "description": "Workflow prompt for inspecting, critiquing, and auditing an existing Blender scene.",
        "arguments": [
            {
                "name": "focus",
                "description": "Optional area to emphasize (e.g. lighting, framing, topology).",
                "required": False,
            },
        ],
    },
]


def _tool_timeout(tool_name, arguments):
    """Compute subprocess timeout in seconds (or None for default)."""
    args = arguments or {}
    raw = args.get("timeout")
    if raw is not None and tool_name in ("blender_run", "blender_wait", "blender_build", "blender_cmd"):
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        if value <= 0:
            return 0
        return max(_default_timeout(), value + 30.0)
    if tool_name in ("blender_render", "blender_video", "blender_build",
                     "blender_import", "blender_export", "blender_still"):
        return max(_default_timeout(), DEFAULT_LONG_TIMEOUT)
    return None


def _build_cli_args(tool_name, arguments):
    """Map an MCP tool call to (client_args, image_path_or_None)."""
    args = arguments or {}
    prefix = _global_flags(args)

    if tool_name == "blender_start":
        cmd = prefix + ["start"]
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
        return prefix + ["stop"], None

    if tool_name == "blender_ping":
        return prefix + ["ping"], None

    if tool_name == "blender_doctor":
        cmd = ["doctor"]
        if args.get("blender"):
            cmd += ["--blender", str(args["blender"])]
        if args.get("fix"):
            cmd.append("--fix")
        if args.get("json"):
            cmd.append("--json")
        return cmd, None

    if tool_name == "blender_help":
        cmd = ["help"]
        if args.get("topic"):
            cmd.append(str(args["topic"]))
        if args.get("json"):
            cmd.append("--json")
        return cmd, None

    if tool_name == "blender_reset":
        return prefix + ["reset"], None

    if tool_name == "blender_run":
        code = args.get("code")
        script = args.get("file")
        if not code and not script:
            raise ValueError("blender_run requires either 'code' or 'file'")
        cmd = prefix + ["run"]
        if args.get("atomic"):
            cmd.append("--atomic")
        if args.get("dry"):
            cmd.append("--dry")
        if args.get("quiet"):
            cmd.append("--quiet")
        if args.get("full"):
            cmd.append("--full")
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
        return prefix + ["do", str(commands)], None

    if tool_name == "blender_scene":
        cmd = prefix + ["scene"]
        if args.get("diff") and args.get("text"):
            raise ValueError("blender_scene accepts 'diff' or 'text', not both")
        if args.get("diff"):
            cmd += ["--diff", str(args["diff"])]
        if args.get("text"):
            cmd += ["--text", str(args["text"])]
        return cmd, None

    if tool_name == "blender_inspect":
        obj = args.get("object_name")
        if not obj:
            raise ValueError("blender_inspect requires 'object_name'")
        cmd = prefix + ["inspect", str(obj)]
        if args.get("why"):
            cmd.append("--why")
        return cmd, None

    if tool_name == "blender_measure":
        first = args.get("first")
        second = args.get("second")
        if not first or not second:
            raise ValueError("blender_measure requires 'first' and 'second'")
        cmd = prefix + ["measure", str(first), str(second)]
        if args.get("third"):
            cmd.append(str(args["third"]))
        return cmd, None

    if tool_name == "blender_look":
        path = str(args.get("path") or "out/look.jpg")
        if args.get("gray") and args.get("views"):
            raise ValueError("blender_look accepts 'gray' or 'views', not both")
        cmd = prefix + ["look", path]
        if args.get("width") is not None:
            cmd += ["--width", str(args["width"])]
        if args.get("fast"):
            cmd.append("--fast")
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("crop"):
            cmd += ["--crop", str(args["crop"])]
        if args.get("views"):
            cmd.append("--views")
        if args.get("shading"):
            cmd += ["--shading", str(args["shading"])]
        if args.get("gray"):
            cmd.append("--gray")
        include = args.get("include_image", True)
        return cmd, (path if include else None)

    if tool_name == "blender_still":
        out_file = args.get("file")
        if not out_file:
            raise ValueError("blender_still requires 'file'")
        cmd = prefix + ["still", str(out_file)]
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("transparent"):
            cmd.append("--transparent")
        ext = os.path.splitext(str(out_file))[1].lower()
        attachable = ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")
        include = args.get("include_image", True) and attachable
        return cmd, (str(out_file) if include else None)

    if tool_name == "blender_diff":
        first = args.get("first")
        second = args.get("second")
        if not first or not second:
            raise ValueError("blender_diff requires 'first' and 'second'")
        cmd = prefix + ["diff", str(first), str(second)]
        out_file = args.get("out")
        if out_file:
            cmd += ["--out", str(out_file)]
        include = args.get("include_image", True)
        return cmd, (str(out_file) if (out_file and include) else None)

    if tool_name == "blender_critique":
        cmd = prefix + ["critique"]
        if args.get("file"):
            cmd.append(str(args["file"]))
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("width") is not None:
            cmd += ["--width", str(args["width"])]
        return cmd, None

    if tool_name == "blender_check":
        cmd = prefix + ["check"]
        if args.get("frames_dir"):
            cmd.append(str(args["frames_dir"]))
        if args.get("video"):
            cmd += ["--video", str(args["video"])]
        if args.get("frames") is not None:
            cmd += ["--frames", str(args["frames"])]
        if args.get("loop"):
            cmd.append("--loop")
        return cmd, None

    if tool_name == "blender_render":
        out_dir = str(args.get("out_dir") or "out/frames")
        cmd = prefix + ["render", out_dir]
        if args.get("start") is not None:
            cmd += ["--start", str(args["start"])]
        if args.get("end") is not None:
            cmd += ["--end", str(args["end"])]
        if args.get("every") is not None:
            cmd += ["--every", str(args["every"])]
        if args.get("draft"):
            cmd.append("--draft")
        if args.get("all"):
            cmd.append("--all")
        if args.get("changed"):
            cmd.append("--changed")
        if args.get("missing"):
            cmd.append("--missing")
        if args.get("detach"):
            cmd.append("--detach")
        if args.get("wait"):
            cmd.append("--wait")
        if args.get("estimate"):
            cmd.append("--estimate")
        return cmd, None

    if tool_name == "blender_video":
        frames_dir = args.get("frames_dir")
        out_file = args.get("out_file")
        if not frames_dir or not out_file:
            raise ValueError("blender_video requires 'frames_dir' and 'out_file'")
        cmd = prefix + ["video", str(frames_dir), str(out_file)]
        if args.get("fps") is not None:
            cmd += ["--fps", str(args["fps"])]
        if args.get("quality"):
            cmd += ["--quality", str(args["quality"])]
        if args.get("audio"):
            cmd += ["--audio", str(args["audio"])]
        if args.get("prores"):
            cmd.append("--prores")
        return cmd, None

    if tool_name == "blender_sheet":
        source = args.get("source")
        if not source:
            raise ValueError("blender_sheet requires 'source'")
        out_file = str(args.get("out_file") or "out/sheet.jpg")
        cmd = prefix + ["sheet", str(source), out_file]
        if args.get("count") is not None:
            cmd += ["--count", str(args["count"])]
        if args.get("columns") is not None:
            cmd += ["--columns", str(args["columns"])]
        if args.get("width") is not None:
            cmd += ["--width", str(args["width"])]
        if args.get("shots"):
            cmd.append("--shots")
        include = args.get("include_image", True)
        return cmd, (out_file if include else None)

    if tool_name == "blender_import":
        src = args.get("file")
        if not src:
            raise ValueError("blender_import requires 'file'")
        cmd = prefix + ["import", str(src)]
        if args.get("size") is not None:
            cmd += ["--size", str(args["size"])]
        if args.get("at"):
            cmd += ["--at", str(args["at"])]
        if args.get("object_name"):
            cmd += ["--name", str(args["object_name"])]
        if args.get("no_ground"):
            cmd.append("--no-ground")
        if args.get("probe"):
            cmd.append("--probe")
        look = args.get("look")
        if look:
            cmd += ["--look", str(look)]
        include = args.get("include_image", True)
        return cmd, (str(look) if (look and include) else None)

    if tool_name == "blender_export":
        dest = args.get("file")
        if not dest:
            raise ValueError("blender_export requires 'file'")
        cmd = prefix + ["export", str(dest)]
        if args.get("objects"):
            cmd += ["--objects", str(args["objects"])]
        if args.get("no_modifiers"):
            cmd.append("--no-modifiers")
        if args.get("from_file"):
            cmd += ["--from", str(args["from_file"])]
        look = args.get("look")
        if look:
            cmd += ["--look", str(look)]
        if args.get("web"):
            cmd.append("--web")
        if args.get("target_for"):
            cmd += ["--for", str(args["target_for"])]
        include = args.get("include_image", True)
        return cmd, (str(look) if (look and include) else None)

    if tool_name == "blender_save":
        path = args.get("path")
        if not path:
            raise ValueError("blender_save requires 'path'")
        return prefix + ["save", str(path)], None

    if tool_name == "blender_load":
        path = args.get("path")
        if not path:
            raise ValueError("blender_load requires 'path'")
        # client.py has no `load` subcommand: open via bpy.ops.wm.open_mainfile.
        full = str(path) if os.path.isabs(str(path)) else os.path.abspath(str(path))
        code = "bpy.ops.wm.open_mainfile(filepath={!r}); result = bpy.data.filepath".format(full)
        return prefix + ["run", "-c", code], None

    if tool_name == "blender_snapshot":
        summary = args.get("summary")
        diff = args.get("diff")
        if summary and diff:
            raise ValueError("blender_snapshot accepts 'summary' or 'diff', not both")
        if summary or diff:
            if args.get("file") or args.get("load"):
                raise ValueError("blender_snapshot offline 'summary'/'diff' cannot be combined with 'file' or 'load'")
            cmd = ["snapshot"]
            if summary:
                cmd += ["--summary", str(summary)]
            else:
                if not isinstance(diff, list) or len(diff) != 2:
                    raise ValueError("blender_snapshot 'diff' requires exactly two file paths")
                cmd += ["--diff", str(diff[0]), str(diff[1])]
            if args.get("json"):
                cmd.append("--json")
            return cmd, None
        if args.get("file") and args.get("load"):
            raise ValueError("blender_snapshot accepts 'file' or 'load', not both")
        cmd = prefix + ["snapshot"]
        if args.get("load"):
            cmd += ["--load", str(args["load"])]
        elif args.get("file"):
            cmd.append(str(args["file"]))
        if args.get("no_geometry"):
            cmd.append("--no-geometry")
        return cmd, None

    if tool_name == "blender_history":
        cmd = prefix + ["history"]
        if args.get("count") is not None:
            cmd.append(str(args["count"]))
        if args.get("save"):
            cmd += ["--save", str(args["save"])]
        return cmd, None

    if tool_name == "blender_checkpoint":
        cp = args.get("checkpoint_name")
        if not cp:
            raise ValueError("blender_checkpoint requires 'checkpoint_name'")
        return prefix + ["checkpoint", str(cp)], None

    if tool_name == "blender_restore":
        cp = args.get("checkpoint_name")
        if not cp:
            raise ValueError("blender_restore requires 'checkpoint_name'")
        return prefix + ["restore", str(cp)], None

    if tool_name == "blender_undo":
        cmd = prefix + ["undo"]
        if args.get("steps") is not None:
            cmd.append(str(args["steps"]))
        return cmd, None

    if tool_name == "blender_api":
        raw = args.get("args")
        if not isinstance(raw, list) or not raw:
            raise ValueError("blender_api requires a non-empty 'args' list")
        cmd = prefix + ["api"] + [str(x) for x in raw]
        if args.get("grep"):
            cmd += ["--grep", str(args["grep"])]
        if args.get("full"):
            cmd.append("--full")
        return cmd, None

    if tool_name == "blender_recipe":
        cmd = ["recipe"]
        if args.get("search"):
            cmd += ["--search", str(args["search"])]
        elif args.get("recipe_name"):
            cmd.append(str(args["recipe_name"]))
        return cmd, None

    if tool_name == "blender_build":
        spec = args.get("file")
        if not spec:
            raise ValueError("blender_build requires 'file'")
        if args.get("json") and not args.get("plan"):
            raise ValueError("blender_build 'json' requires plan=true")
        cmd = prefix + ["build", str(spec)]
        if args.get("plan"):
            cmd.append("--plan")
            if args.get("json"):
                cmd.append("--json")
            return cmd, None
        if args.get("add"):
            cmd.append("--add")
        if args.get("code"):
            cmd.append("--code")
        if args.get("timeout") is not None:
            cmd += ["--timeout", str(args["timeout"])]
        return cmd, None

    if tool_name == "blender_jobs":
        cmd = prefix + ["jobs"]
        if args.get("cancel"):
            cmd += ["--cancel", str(args["cancel"])]
        return cmd, None

    if tool_name == "blender_wait":
        cmd = prefix + ["wait"]
        if args.get("id"):
            cmd.append(str(args["id"]))
        if args.get("timeout") is not None:
            cmd += ["--timeout", str(args["timeout"])]
        return cmd, None

    if tool_name == "blender_cmd":
        raw = args.get("args")
        if not isinstance(raw, list) or not raw:
            raise ValueError("blender_cmd requires a non-empty 'args' list")
        include = args.get("include_image", True)
        image_path = args.get("image_path") if include else None
        return prefix + [str(x) for x in raw], image_path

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


def _read_resource(uri, exec_fn, workdir):
    if uri == "blender://guide":
        return {"uri": uri, "mimeType": "text/markdown", "text": _read_guide()}, None
    live_map = {
        "blender://recipes": ["recipe"],
        "blender://scene": ["scene"],
        "blender://extensions": ["help", "extensions"],
        "blender://doctor": ["doctor"],
    }
    if uri in live_map:
        code, text = exec_fn(live_map[uri], workdir=workdir)
        if code != 0:
            return None, (code, text or "Failed to read {}".format(uri))
        return {"uri": uri, "mimeType": "text/plain", "text": text}, None
    if isinstance(uri, str) and uri.startswith(OBJECT_URI_PREFIX):
        obj_name = unquote(uri[len(OBJECT_URI_PREFIX):]).strip()
        if not obj_name:
            return None, (-32602, "Object name missing in URI: {}".format(uri))
        code, text = exec_fn(["inspect", obj_name], workdir=workdir)
        if code != 0:
            return None, (code, text or "Object not found: {}".format(obj_name))
        return {"uri": uri, "mimeType": "text/plain", "text": text}, None
    return None, (-32602, "Unknown resource URI: {}".format(uri))


def _prompt_payload(name, prompt_args):
    if name == "blender_create_scene":
        goal = str(prompt_args.get("goal") or "a 3D scene")
        return {
            "description": "Workflow for building and verifying a Blender scene with minimal tokens.",
            "messages": [{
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
            }],
        }
    if name == "blender_product_shot":
        product = str(prompt_args.get("product") or "the hero object")
        return {
            "description": "Studio lighting, framing, verification, and deliverable workflow for a product shot.",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        "Create a polished studio product shot of: {product}\n\n"
                        "1. Verify Blender is running (blender_ping / blender_start).\n"
                        "2. Check blender_recipe for 'product' or build on a seamless backdrop.\n"
                        "3. Frame with camera/frame(), light with soft key/fill/rim lights.\n"
                        "4. Inspect with blender_look (fast=true, then full, plus views=true).\n"
                        "5. Run blender_critique and blender_check; fix all E errors.\n"
                        "6. Render deliverable with blender_still to out/product.png and save out/product.blend."
                    ).format(product=product),
                },
            }],
        }
    if name == "blender_review_scene":
        focus = str(prompt_args.get("focus") or "overall quality")
        return {
            "description": "Structured scene inspection, critique, and audit workflow.",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        "Review the current headless Blender scene with focus on: {focus}\n\n"
                        "1. Read blender_scene and blender_look (views=true) to inspect layout.\n"
                        "2. Run blender_critique and blender_check; summarize every E and W.\n"
                        "3. Run blender_cmd with ['audit'] for extended look/cinema checks.\n"
                        "4. Inspect questionable objects with blender_inspect (why=true if hidden).\n"
                        "5. Propose concrete fixes prioritized by impact."
                    ).format(focus=focus),
                },
            }],
        }
    return None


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
        timeout = _tool_timeout(tool_name, arguments)
        if timeout is not None:
            code, output = exec_fn(cli_args, workdir=workdir, timeout=timeout)
        else:
            code, output = exec_fn(cli_args, workdir=workdir)
        content = [{"type": "text", "text": output or ("ok" if code == 0 else "exit {}".format(code))}]
        if code == 0 and image_path:
            img, note = _image_block_with_note(image_path, workdir)
            if img is not None:
                content.append(img)
            elif note:
                content[0]["text"] = (content[0]["text"] + "\n" + note).strip()
        return _result(req_id, {"content": content, "isError": code != 0})

    if method == "resources/list":
        return _result(req_id, {"resources": RESOURCES})

    if method == "resources/templates/list":
        return _result(req_id, {"resourceTemplates": RESOURCE_TEMPLATES})

    if method == "resources/read":
        uri = params.get("uri")
        exec_fn = runner or run_client
        item, err = _read_resource(uri, exec_fn, workdir)
        if err is not None:
            err_code, err_msg = err
            rpc_code = -32602 if err_code == -32602 else -32603
            return _error(req_id, rpc_code, str(err_msg))
        return _result(req_id, {"contents": [item]})

    if method == "prompts/list":
        return _result(req_id, {"prompts": PROMPTS})

    if method == "prompts/get":
        name = params.get("name")
        prompt_args = params.get("arguments") or {}
        payload = _prompt_payload(name, prompt_args)
        if payload is None:
            return _error(req_id, -32602, "Unknown prompt: {}".format(name))
        return _result(req_id, payload)

    if req_id is None:
        return None
    return _error(req_id, -32601, "Method not found: {}".format(method))


def _dispatch_message(message, runner=None, workdir=None):
    if isinstance(message, list):
        if not message:
            return _error(None, -32600, "Invalid Request: empty batch")
        responses = []
        for item in message:
            try:
                resp = handle_message(item, runner=runner, workdir=workdir)
            except Exception as ex:
                req_id = item.get("id") if isinstance(item, dict) else None
                resp = _error(req_id, -32603, "Internal error: {}".format(ex))
            if resp is not None:
                responses.append(resp)
        return responses if responses else None
    try:
        return handle_message(message, runner=runner, workdir=workdir)
    except Exception as ex:
        req_id = message.get("id") if isinstance(message, dict) else None
        return _error(req_id, -32603, "Internal error: {}".format(ex))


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
            response = _dispatch_message(message, runner=runner, workdir=workdir)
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
            "Options: --version, --list-tools, --help\n"
        )
        return 0
    if "--version" in args:
        sys.stdout.write("{} {}\n".format(SERVER_NAME, SERVER_VERSION))
        return 0
    if "--list-tools" in args:
        for tool in TOOLS:
            sys.stdout.write("{}\n".format(tool["name"]))
        return 0
    return serve()


if __name__ == "__main__":
    sys.exit(main())
