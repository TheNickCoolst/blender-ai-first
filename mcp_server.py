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


def _name_before_command(cli_args):
    """--name is a global option of client.py: it goes before the command, or the client
    refuses the call with 'unrecognized arguments'. _name_flag() adds it after the command."""
    if len(cli_args) >= 3 and cli_args[1] == "--name":
        return cli_args[1:3] + cli_args[:1] + cli_args[3:]
    return cli_args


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
            "json": {"type": "boolean", "description": "Machine-readable JSON output (--json)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_inspect",
        "description": "Inspect detailed transform, bounds, modifiers, and materials of a named object.",
        "inputSchema": _schema({
            "object_name": {"type": "string", "description": "Exact Blender object name to inspect."},
            "json": {"type": "boolean", "description": "The facts as JSON (--json)."},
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
        "description": "Run quality checks (E = errors, W = warnings) on the scene, rendered frames, video, or its sound track.",
        "inputSchema": _schema({
            "frames_dir": {"type": "string", "description": "Optional rendered frames directory to check."},
            "video": {"type": "string", "description": "Optional video file path to check (--video)."},
            "audio": {"oneOf": [{"type": "string"}, {"type": "boolean"}],
                      "description": "Optional video or WAV whose sound track is checked (--audio FILE); true checks --video's track (--audio). Missing, clipped and short are E."},
            "json": {"type": "boolean", "description": "The problems as JSON (--json)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_visible",
        "description": "Show how much of the picture each object covers and what hides it.",
        "inputSchema": _schema({
            "frame": {"type": "integer", "description": "Frame number (--frame)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_measure",
        "description": "Measure the gap, overlap or angle between two or three objects.",
        "inputSchema": _schema({
            "first": {"type": "string", "description": "First object name."},
            "second": {"type": "string", "description": "Second object name."},
            "third": {"type": "string", "description": "Angle at the second one (optional)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["first", "second"]),
    },
    {
        "name": "blender_imgstats",
        "description": "Read brightness, contrast, saturation and noise of a picture as numbers.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Picture file to measure."},
            "at": {"type": "array", "items": {"type": "integer"},
                   "minItems": 2, "maxItems": 2,
                   "description": "Pixel X Y for its color, y from the top (--at)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_diff",
        "description": "Compare two pictures: how much changed, where, and a picture of it.",
        "inputSchema": _schema({
            "first": {"type": "string", "description": "First picture."},
            "second": {"type": "string", "description": "Second picture."},
            "out": {"type": "string", "description": "Picture of the change (--out)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["first", "second"]),
    },
    {
        "name": "blender_pick",
        "description": "Say which object is at a pixel of a look picture, with point and material.",
        "inputSchema": _schema({
            "x": {"type": "integer", "description": "Pixel X."},
            "y": {"type": "integer", "description": "Pixel Y, from the top."},
            "frame": {"type": "integer", "description": "Frame number (--frame)."},
            "width": {"type": "integer", "description": "Width of the look picture (--width, 480)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["x", "y"]),
    },
    {
        "name": "blender_preview",
        "description": "Show frames of the animation in one small picture, fast, as look --fast.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Output picture (e.g. out/preview.jpg)."},
            "count": {"type": "integer", "description": "How many frames (--count, 8)."},
            "columns": {"type": "integer", "description": "Columns (--columns, 4)."},
            "width": {"type": "integer", "description": "Width of one frame (--width, 240)."},
            "include_image": {"type": "boolean",
                              "description": "Attach the picture inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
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
            "audio": {"type": "string",
                      "description": "Sound file under the video (--audio FILE)."},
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
        "name": "blender_still",
        "description": "Render one frame at full size; PNG, JPG and WebP come back inline.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Picture (.png .jpg .webp .tif .exr)."},
            "frame": {"type": "integer", "description": "Frame number (--frame)."},
            "transparent": {"type": "boolean", "description": "No background (--transparent)."},
            "include_image": {"type": "boolean",
                              "description": "Attach the picture inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_export",
        "description": "Write objects to a model file, read it back; --for a game engine or print.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Model file (.glb .gltf .fbx .obj ...)."},
            "objects": {"type": "string", "description": "Names to export, * and ? work."},
            "no_modifiers": {"type": "boolean", "description": "Do not apply modifiers."},
            "source": {"type": "string", "description": "Convert that model file (--from)."},
            "look": {"type": "string", "description": "Picture of what was read back (--look)."},
            "web": {"type": "boolean", "description": "Write a .html viewer beside a .glb."},
            "engine": {"type": "string", "enum": ["unity", "unreal", "godot", "print"],
                       "description": "Settings for that target (--for)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_deliver",
        "description": "Save a .blend with every image, font and sound packed in.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Destination .blend path."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_report",
        "description": "Write a Markdown report for the user: scene, check, pictures and cost.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The .md file to write."},
            "frames": {"type": "string", "description": "Rendered frames to check (--frames)."},
            "video": {"type": "string", "description": "The video to check (--video)."},
            "steps": {"type": "integer", "description": "Last N steps listed (--steps, 30)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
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
        "description": "Open a .blend file: it replaces the scene and undo starts again.",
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
        "name": "blender_preset",
        "description": "List ready looks, or apply a material, light or style preset.",
        "inputSchema": _schema({
            "preset_name": {"type": "string", "description": "oak (wood), walnut, steel (metal), brass, gold, glass, frosted_glass, marble, studio, product, outdoor, night, cinematic, noir, golden; omit for the list."},
            "on": {"type": "string", "description": "Material presets: put it on this object."},
            "target": {"type": "string", "description": "Light and style presets: aim them at this object."},
            "plan": {"type": "boolean", "description": "Print the code, change nothing."},
            "name": {"type": "string", "description": "Optional named session identifier."},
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
        "name": "blender_track",
        "description": "Where objects are frame by frame: position, lowest point and speed.",
        "inputSchema": _schema({
            "pattern": {"type": "string", "description": "Object name, * and ? work."},
            "start": {"type": "integer", "description": "First frame (--start)."},
            "end": {"type": "integer", "description": "Last frame (--end)."},
            "step": {"type": "integer", "description": "Every Nth frame (--step)."},
            "csv": {"type": "string", "description": "Every frame into this file (--csv)."},
            "json": {"type": "boolean", "description": "The same rows as JSON (--json)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["pattern"]),
    },
    {
        "name": "blender_simulate",
        "description": "Bake the simulations, here or in the background, and load a bake later.",
        "inputSchema": _schema({
            "detach": {"type": "boolean", "description": "Bake in a second Blender (--detach)."},
            "apply": {"type": "string", "description": "Load the bake with this ID (--apply)."},
            "force": {"type": "boolean", "description": "Apply though the scene changed (--force)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_concat",
        "description": "Put videos one after the other into one film.",
        "inputSchema": _schema({
            "videos": {"type": "array", "minItems": 2, "items": {"type": "string"},
                       "description": "The videos, in their order."},
            "out_file": {"type": "string", "description": "The film to write."},
            "audio": {"type": "string", "description": "A sound file under it (--audio)."},
            "fade": {"type": "number", "description": "Seconds each part fades (--fade)."},
            "quality": {"type": "string", "enum": ["lossless", "high", "medium", "low"],
                        "description": "Quality of the film (--quality, high)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["videos", "out_file"]),
    },
    {
        "name": "blender_trim",
        "description": "Keep a part of a video or WAV, its sound too.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The video or WAV to read."},
            "out_file": {"type": "string", "description": "The video or WAV to write."},
            "start": {"type": "number", "description": "First second to keep (--start, 0)."},
            "end": {"type": "number", "description": "Second after the last to keep (--end)."},
            "quality": {"type": "string", "enum": ["lossless", "high", "medium", "low"],
                        "description": "Quality of a video (--quality, high)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file", "out_file"]),
    },
    {
        "name": "blender_cut",
        "description": "Remove a part of a video or WAV, the rest stays, its sound too.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The video or WAV to read."},
            "out_file": {"type": "string", "description": "The video or WAV to write."},
            "start": {"type": "number", "description": "First second to remove (--start, 0)."},
            "end": {"type": "number", "description": "Second after the last to remove (--end)."},
            "quality": {"type": "string", "enum": ["lossless", "high", "medium", "low"],
                        "description": "Quality of a video (--quality, high)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file", "out_file"]),
    },
    {
        "name": "blender_thumbnail",
        "description": "The frame with the most to see, cut to size; returns it inline.",
        "inputSchema": _schema({
            "source": {"type": "string", "description": "A folder of frames or a video."},
            "file": {"type": "string", "description": "Output picture."},
            "frame": {"type": "integer", "description": "This frame, not the best (--frame)."},
            "title": {"type": "string", "description": "Large letters at the bottom (--title)."},
            "size": {"type": "string", "description": "WIDTHxHEIGHT (--size, 1280x720)."},
            "include_image": {"type": "boolean",
                              "description": "Attach the picture inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["source", "file"]),
    },
    {
        "name": "blender_inbetween",
        "description": "Make frames between rendered frames, by motion.",
        "inputSchema": _schema({
            "directory": {"type": "string", "description": "The rendered frames."},
            "out": {"type": "string", "description": "The new frames directory."},
            "factor": {"type": "integer", "description": "2 to 8 times the frames (--factor)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["directory", "out"]),
    },
    {
        "name": "blender_grade",
        "description": "Pictures through a 3D LUT (.cube); one PNG/JPG/WebP comes back inline.",
        "inputSchema": _schema({
            "source": {"type": "string", "description": "A folder of frames or a picture."},
            "out": {"type": "string", "description": "A folder, or a file for one picture."},
            "lut": {"type": "string", "description": "The .cube file (--lut)."},
            "strength": {"type": "number", "description": "0 to 1 (--strength, 1)."},
            "include_image": {"type": "boolean",
                              "description": "Attach one picture inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["source", "out", "lut"]),
    },
    {
        "name": "blender_import",
        "description": "Import a model file, scaled and on the ground; option probe or look.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The model file."},
            "size": {"type": "number", "description": "The largest side, in meters (--size)."},
            "at": {"type": "string", "description": "Position X,Y,Z (--at, 0,0,0)."},
            "model_name": {"type": "string", "description": "Name for what comes in (--name)."},
            "no_ground": {"type": "boolean", "description": "Leave its height (--no-ground)."},
            "probe": {"type": "boolean", "description": "Only say what the file holds (--probe)."},
            "look": {"type": "string", "description": "A picture of the model alone (--look)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_stats",
        "description": "What the session cost the agent so far.",
        "inputSchema": _schema({
            "reset": {"type": "boolean", "description": "Then count from zero (--reset)."},
            "by_command": {"type": "boolean",
                           "description": "Which commands cost what (--by-command)."},
            "budget": {"type": "integer", "description": "Warn at 50, 80 and 100 percent (--budget)."},
            "json": {"type": "boolean", "description": "The counts as JSON (--json)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_criteria",
        "description": "Criteria the scene must meet, tested by check.",
        "inputSchema": _schema({
            "lines": {"type": "array", "items": {"type": "string"},
                      "description": "E.g. \"Ball visible in shot 2\"."},
            "clear": {"type": "boolean", "description": "Drop the criteria first (--clear)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_shotlist",
        "description": "The shot list of the scene: frames, camera, what it shows.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_storyboard",
        "description": "The middle of each shot in one picture; returns it inline.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "Output picture."},
            "width": {"type": "integer", "description": "Width of one shot (--width, 240)."},
            "columns": {"type": "integer", "description": "Columns (--columns, 4)."},
            "include_image": {"type": "boolean",
                              "description": "Attach the picture inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_reset",
        "description": "Forget your variables, keep bpy and the helpers.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_vars",
        "description": "Your variables in Blender and what they hold.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_gc",
        "description": "Remove data nothing uses; memory comes back.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_history",
        "description": "The steps that worked, as replay runs them.",
        "inputSchema": _schema({
            "count": {"type": "integer", "description": "The last N (default 20)."},
            "save": {"type": "string", "description": "All of them into this file (--save)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_replay",
        "description": "Run the steps of a file again, one by one.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "A history --save file."},
            "start": {"type": "integer", "description": "From step N on (--from, 1)."},
            "timeout": {"type": "number", "description": "For each step (--timeout)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_restart",
        "description": "End Blender and start a fresh one with the newest checkpoint.",
        "inputSchema": _schema({
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_init",
        "description": "Make an agent folder: client.py, its guide and, for Claude/Cursor, its MCP config.",
        "inputSchema": _schema({
            "directory": {"type": "string", "description": "The new folder (default: here)."},
            "agent": {"type": "string",
                      "enum": ["claude", "gemini", "cursor", "copilot", "codex", "all"],
                      "description": "Whose guide and MCP config (--agent, claude)."},
            "force": {"type": "boolean", "description": "Replace the files there (--force)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }),
    },
    {
        "name": "blender_audio",
        "description": "What a WAV or MP4 sound track holds: seconds, rate, peak, RMS, silence, clipping and a missing or short track.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The WAV or MP4 file."},
            "expect": {"type": "number", "description": "The seconds it should have (--expect)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
    },
    {
        "name": "blender_waveform",
        "description": "The wave of a WAV as a grayscale picture; returns it inline.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The WAV file."},
            "out_file": {"type": "string", "description": "The .png to write."},
            "width": {"type": "integer", "description": "Width in pixels (--width, 960)."},
            "height": {"type": "integer", "description": "Height in pixels (--height, 240)."},
            "include_image": {"type": "boolean",
                              "description": "Attach the picture inline (default: true)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file", "out_file"]),
    },
    {
        "name": "blender_mix",
        "description": "WAV files together into one, normalized to a peak.",
        "inputSchema": _schema({
            "out_file": {"type": "string", "description": "The .wav to write."},
            "tracks": {"type": "array", "minItems": 1, "items": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "file": {"type": "string", "description": "The WAV file."},
                    "at": {"type": "number", "description": "Start at this second (default 0)."},
                    "gain_db": {"type": "number",
                                "description": "Louder (+) or quieter (-) in dB."}},
                "required": ["file"]},
                "description": "The WAV files, with an optional start and gain."},
            "volume": {"type": "number", "description": "Peak, 0 to 1 (--volume, 0.95)."},
            "fade": {"type": "number", "description": "Seconds in and out (--fade)."},
            "loop": {"type": "array", "items": {"type": "string"},
                     "description": "Files to repeat until the mix ends (--loop)."},
            "duck": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "file": {"type": "string", "description": "The WAV to lower."},
                    "db": {"type": "number", "description": "How much to lower it, 0 to 60."}},
                "required": ["file", "db"]},
                "description": "Files to lower while another track plays (--duck)."},
            "length": {"type": "number", "description": "Output seconds (--length)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["out_file", "tracks"]),
    },
    {
        "name": "blender_sfx",
        "description": "Make a sound effect and write it as a WAV.",
        "inputSchema": _schema({
            "effect": {"type": "string",
                       "enum": ["whoosh", "impact", "pop", "click", "rain", "wind", "hum",
                                "riser", "steps"],
                       "description": "Which effect."},
            "out_file": {"type": "string", "description": "The .wav to write."},
            "seconds": {"type": "number", "description": "Length (--seconds, 1)."},
            "seed": {"type": "integer", "description": "Same seed, same sound (--seed)."},
            "volume": {"type": "number", "description": "Peak, 0 to 1 (--volume, 0.9)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["effect", "out_file"]),
    },
    {
        "name": "blender_film",
        "description": "Scenes as one film: fps, size, music and acceptance in one file.",
        "inputSchema": _schema({
            "file": {"type": "string", "description": "The film file: YAML or JSON."},
            "plan": {"type": "boolean", "description": "Say what it would do, render nothing."},
            "out": {"type": "string", "description": "Parts and film go here (--out, out/film)."},
            "draft": {"type": "boolean", "description": "Half size and fewer samples (--draft)."},
            "quality": {"type": "string", "enum": ["lossless", "high", "medium", "low"],
                        "description": "Quality of the film (--quality, high)."},
            "timeout": {"type": "number", "description": "For one build (--timeout, 100)."},
            "name": {"type": "string", "description": "Optional named session identifier."},
        }, required=["file"]),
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

# What `tools/list` shows by default: the steps of a normal session. The other tools stay
# callable by name; BLENDER_AI_FIRST_MCP_TOOLS=all lists every one of them.
CORE_TOOLS = (
    "blender_start", "blender_stop", "blender_ping", "blender_doctor", "blender_help",
    "blender_api", "blender_recipe", "blender_preset", "blender_run", "blender_do",
    "blender_scene",
    "blender_inspect", "blender_look", "blender_check", "blender_checkpoint",
    "blender_restore", "blender_undo", "blender_render", "blender_still", "blender_video",
    "blender_sheet", "blender_save", "blender_load", "blender_report", "blender_jobs",
    "blender_wait", "blender_cmd",
)


def listed_tools():
    """The tools of `tools/list`: the core set, or all with BLENDER_AI_FIRST_MCP_TOOLS=all."""
    if os.environ.get("BLENDER_AI_FIRST_MCP_TOOLS", "").strip().lower() == "all":
        return TOOLS
    return [tool for tool in TOOLS if tool["name"] in CORE_TOOLS]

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
        return ["scene"] + _name_flag(args) + (["--json"] if args.get("json") else []), None

    if tool_name == "blender_inspect":
        obj = args.get("object_name")
        if not obj:
            raise ValueError("blender_inspect requires 'object_name'")
        return (["inspect"] + _name_flag(args) + [str(obj)] +
                (["--json"] if args.get("json") else [])), None

    if tool_name == "blender_look":
        path = str(args.get("path") or "out/look.jpg")
        cmd = ["look"] + _name_flag(args) + [path]
        if args.get("fast"):
            cmd.append("--fast")
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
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
        if args.get("audio") is True:
            cmd.append("--audio")
        elif args.get("audio"):
            cmd += ["--audio", str(args["audio"])]
        if args.get("json"):
            cmd.append("--json")
        return cmd, None

    if tool_name == "blender_visible":
        cmd = ["visible"] + _name_flag(args)
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        return cmd, None

    if tool_name == "blender_measure":
        first, second = args.get("first"), args.get("second")
        if not first or not second:
            raise ValueError("blender_measure requires 'first' and 'second'")
        cmd = ["measure"] + _name_flag(args) + [str(first), str(second)]
        if args.get("third"):
            cmd.append(str(args["third"]))
        return cmd, None

    if tool_name == "blender_imgstats":
        path = args.get("file")
        if not path:
            raise ValueError("blender_imgstats requires 'file'")
        cmd = ["imgstats"] + _name_flag(args) + [str(path)]
        at = args.get("at")
        if at is not None:
            if not isinstance(at, (list, tuple)) or len(at) != 2:
                raise ValueError("blender_imgstats 'at' is [x, y]")
            try:
                x, y = int(at[0]), int(at[1])
            except (TypeError, ValueError):
                raise ValueError("blender_imgstats 'at' is [x, y] of integers")
            cmd += ["--at", str(x), str(y)]
        return cmd, None

    if tool_name == "blender_diff":
        first, second = args.get("first"), args.get("second")
        if not first or not second:
            raise ValueError("blender_diff requires 'first' and 'second'")
        cmd = ["diff"] + _name_flag(args) + [str(first), str(second)]
        change = args.get("out")
        if change:
            cmd += ["--out", str(change)]
        return cmd, (str(change) if change else None)

    if tool_name == "blender_pick":
        if args.get("x") is None or args.get("y") is None:
            raise ValueError("blender_pick requires 'x' and 'y'")
        cmd = ["pick"] + _name_flag(args) + [str(args["x"]), str(args["y"])]
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("width") is not None:
            cmd += ["--width", str(args["width"])]
        return cmd, None

    if tool_name == "blender_preview":
        path = args.get("file")
        if not path:
            raise ValueError("blender_preview requires 'file'")
        cmd = ["preview"] + _name_flag(args) + [str(path)]
        for key, flag in (("count", "--count"), ("columns", "--columns"),
                          ("width", "--width")):
            if args.get(key) is not None:
                cmd += [flag, str(args[key])]
        include = args.get("include_image", True)
        return cmd, (str(path) if include else None)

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
            cmd += ["--audio", str(args["audio"])]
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

    if tool_name == "blender_still":
        path = args.get("file")
        if not path:
            raise ValueError("blender_still requires 'file'")
        cmd = ["still"] + _name_flag(args) + [str(path)]
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("transparent"):
            cmd.append("--transparent")
        inline = str(path).lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        include = args.get("include_image", True) and inline
        return cmd, (str(path) if include else None)

    if tool_name == "blender_export":
        path = args.get("file")
        if not path:
            raise ValueError("blender_export requires 'file'")
        cmd = ["export"] + _name_flag(args) + [str(path)]
        if args.get("objects"):
            cmd += ["--objects", str(args["objects"])]
        if args.get("no_modifiers"):
            cmd.append("--no-modifiers")
        if args.get("source"):
            cmd += ["--from", str(args["source"])]
        look = args.get("look")
        if look:
            cmd += ["--look", str(look)]
        if args.get("web"):
            cmd.append("--web")
        if args.get("engine"):
            cmd += ["--for", str(args["engine"])]
        return cmd, (str(look) if look else None)

    if tool_name == "blender_deliver":
        path = args.get("file")
        if not path:
            raise ValueError("blender_deliver requires 'file'")
        return ["deliver"] + _name_flag(args) + [str(path)], None

    if tool_name == "blender_report":
        path = args.get("file")
        if not path:
            raise ValueError("blender_report requires 'file'")
        cmd = ["report"] + _name_flag(args) + [str(path)]
        if args.get("frames"):
            cmd += ["--frames", str(args["frames"])]
        if args.get("video"):
            cmd += ["--video", str(args["video"])]
        if args.get("steps") is not None:
            cmd += ["--steps", str(args["steps"])]
        return cmd, None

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

    if tool_name == "blender_preset":
        cmd = ["preset"] + _name_flag(args)
        if args.get("preset_name"):
            cmd.append(str(args["preset_name"]))
        if args.get("on"):
            cmd += ["--on", str(args["on"])]
        if args.get("target"):
            cmd += ["--target", str(args["target"])]
        if args.get("plan"):
            cmd.append("--plan")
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

    if tool_name == "blender_track":
        pattern = args.get("pattern")
        if not pattern:
            raise ValueError("blender_track requires 'pattern'")
        cmd = ["track"] + _name_flag(args) + [str(pattern)]
        for key, flag in (("start", "--start"), ("end", "--end"), ("step", "--step")):
            if args.get(key) is not None:
                cmd += [flag, str(args[key])]
        if args.get("csv"):
            cmd += ["--csv", str(args["csv"])]
        if args.get("json"):
            cmd.append("--json")
        return cmd, None

    if tool_name == "blender_simulate":
        cmd = ["simulate"] + _name_flag(args)
        if args.get("detach"):
            cmd.append("--detach")
        if args.get("apply") is not None:
            cmd.append("--apply")
            if str(args["apply"]):
                cmd.append(str(args["apply"]))
        if args.get("force"):
            cmd.append("--force")
        return cmd, None

    if tool_name == "blender_concat":
        videos = args.get("videos")
        film = args.get("out_file")
        if not isinstance(videos, list) or len(videos) < 2 or not film:
            raise ValueError("blender_concat requires 'videos' (2 or more) and 'out_file'")
        cmd = ["concat"] + _name_flag(args) + [str(v) for v in videos] + [str(film)]
        if args.get("audio"):
            cmd += ["--audio", str(args["audio"])]
        if args.get("fade") is not None:
            cmd += ["--fade", str(args["fade"])]
        if args.get("quality"):
            cmd += ["--quality", str(args["quality"])]
        return cmd, None

    if tool_name == "blender_thumbnail":
        source, path = args.get("source"), args.get("file")
        if not source or not path:
            raise ValueError("blender_thumbnail requires 'source' and 'file'")
        cmd = ["thumbnail"] + _name_flag(args) + [str(source), str(path)]
        if args.get("frame") is not None:
            cmd += ["--frame", str(args["frame"])]
        if args.get("title"):
            cmd += ["--title", str(args["title"])]
        if args.get("size"):
            cmd += ["--size", str(args["size"])]
        include = args.get("include_image", True)
        return cmd, (str(path) if include else None)

    if tool_name == "blender_inbetween":
        directory, out = args.get("directory"), args.get("out")
        if not directory or not out:
            raise ValueError("blender_inbetween requires 'directory' and 'out'")
        cmd = ["inbetween"] + _name_flag(args) + [str(directory), str(out)]
        if args.get("factor") is not None:
            cmd += ["--factor", str(args["factor"])]
        return cmd, None

    if tool_name == "blender_grade":
        source, out, lut = args.get("source"), args.get("out"), args.get("lut")
        if not source or not out or not lut:
            raise ValueError("blender_grade requires 'source', 'out' and 'lut'")
        cmd = ["grade"] + _name_flag(args) + [str(source), str(out), "--lut", str(lut)]
        if args.get("strength") is not None:
            cmd += ["--strength", str(args["strength"])]
        image = str(out)
        if os.path.splitext(image)[1].lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            image = None
        if not args.get("include_image", True):
            image = None
        return cmd, image

    if tool_name == "blender_import":
        path = args.get("file")
        if not path:
            raise ValueError("blender_import requires 'file'")
        cmd = ["import"] + _name_flag(args) + [str(path)]
        if args.get("size") is not None:
            cmd += ["--size", str(args["size"])]
        if args.get("at"):
            cmd += ["--at", str(args["at"])]
        if args.get("model_name"):
            cmd += ["--name", str(args["model_name"])]
        if args.get("no_ground"):
            cmd.append("--no-ground")
        if args.get("probe"):
            cmd.append("--probe")
        if args.get("look"):
            cmd += ["--look", str(args["look"])]
        image = str(args["look"]) if args.get("look") and not args.get("probe") else None
        return cmd, image

    if tool_name == "blender_stats":
        cmd = ["stats"] + _name_flag(args)
        if args.get("reset"):
            cmd.append("--reset")
        if args.get("by_command"):
            cmd.append("--by-command")
        if args.get("budget") is not None:
            cmd += ["--budget", str(args["budget"])]
        if args.get("json"):
            cmd.append("--json")
        return cmd, None

    if tool_name == "blender_criteria":
        lines = args.get("lines") or []
        if not isinstance(lines, list):
            raise ValueError("blender_criteria 'lines' is a list of strings")
        cmd = ["criteria"] + _name_flag(args) + [str(x) for x in lines]
        if args.get("clear"):
            cmd.append("--clear")
        return cmd, None

    if tool_name == "blender_shotlist":
        return ["shotlist"] + _name_flag(args), None

    if tool_name == "blender_storyboard":
        path = args.get("file")
        if not path:
            raise ValueError("blender_storyboard requires 'file'")
        cmd = ["storyboard"] + _name_flag(args) + [str(path)]
        if args.get("width") is not None:
            cmd += ["--width", str(args["width"])]
        if args.get("columns") is not None:
            cmd += ["--columns", str(args["columns"])]
        include = args.get("include_image", True)
        return cmd, (str(path) if include else None)

    if tool_name in ("blender_reset", "blender_vars", "blender_gc", "blender_restart"):
        return [tool_name[8:]] + _name_flag(args), None

    if tool_name == "blender_history":
        cmd = ["history"] + _name_flag(args)
        if args.get("count") is not None:
            cmd.append(str(args["count"]))
        if args.get("save"):
            cmd += ["--save", str(args["save"])]
        return cmd, None

    if tool_name == "blender_replay":
        path = args.get("file")
        if not path:
            raise ValueError("blender_replay requires 'file'")
        cmd = ["replay"] + _name_flag(args) + [str(path)]
        if args.get("start") is not None:
            cmd += ["--from", str(args["start"])]
        if args.get("timeout") is not None:
            cmd += ["--timeout", str(args["timeout"])]
        return cmd, None

    if tool_name == "blender_init":
        cmd = ["init"] + _name_flag(args)
        if args.get("directory"):
            cmd.append(str(args["directory"]))
        if args.get("agent"):
            cmd += ["--agent", str(args["agent"])]
        if args.get("force"):
            cmd.append("--force")
        return cmd, None

    if tool_name == "blender_audio":
        path = args.get("file")
        if not path:
            raise ValueError("blender_audio requires 'file'")
        cmd = ["audio"] + _name_flag(args) + [str(path)]
        if args.get("expect") is not None:
            cmd += ["--expect", str(args["expect"])]
        return cmd, None

    if tool_name == "blender_waveform":
        path, out_file = args.get("file"), args.get("out_file")
        if not path or not out_file:
            raise ValueError("blender_waveform requires 'file' and 'out_file'")
        cmd = ["waveform"] + _name_flag(args) + [str(path), str(out_file)]
        if args.get("width") is not None:
            cmd += ["--width", str(args["width"])]
        if args.get("height") is not None:
            cmd += ["--height", str(args["height"])]
        include = args.get("include_image", True)
        return cmd, (str(out_file) if include else None)

    if tool_name in ("blender_trim", "blender_cut"):
        path, out_file = args.get("file"), args.get("out_file")
        if not path or not out_file:
            raise ValueError("{} requires 'file' and 'out_file'".format(tool_name))
        cmd = [tool_name[len("blender_"):]] + _name_flag(args) + [str(path), str(out_file)]
        if args.get("start") is not None:
            cmd += ["--start", str(args["start"])]
        if args.get("end") is not None:
            cmd += ["--end", str(args["end"])]
        if args.get("quality"):
            cmd += ["--quality", str(args["quality"])]
        return cmd, None

    if tool_name == "blender_mix":
        tracks, out_file = args.get("tracks"), args.get("out_file")
        if not isinstance(tracks, list) or not tracks or not out_file:
            raise ValueError("blender_mix requires 'out_file' and 'tracks' (one or more)")
        cmd = ["mix"] + _name_flag(args) + [str(out_file)]
        flags = []
        for track in tracks:
            if not isinstance(track, dict) or not track.get("file"):
                raise ValueError("every blender_mix track needs 'file'")
            name = str(track["file"])
            cmd.append(name)
            if track.get("at") is not None:
                flags += ["--at", "{}={}".format(name, track["at"])]
            if track.get("gain_db") is not None:
                flags += ["--gain", "{}={}".format(name, track["gain_db"])]
        cmd += flags
        if args.get("volume") is not None:
            cmd += ["--volume", str(args["volume"])]
        if args.get("fade") is not None:
            cmd += ["--fade", str(args["fade"])]
        for path in args.get("loop") or []:
            cmd += ["--loop", str(path)]
        for item in args.get("duck") or []:
            if not isinstance(item, dict) or not item.get("file") or item.get("db") is None:
                raise ValueError("every blender_mix duck needs 'file' and 'db'")
            cmd += ["--duck", "{}={}".format(item["file"], item["db"])]
        if args.get("length") is not None:
            cmd += ["--length", str(args["length"])]
        return cmd, None

    if tool_name == "blender_sfx":
        effect, out_file = args.get("effect"), args.get("out_file")
        if not effect or not out_file:
            raise ValueError("blender_sfx requires 'effect' and 'out_file'")
        cmd = ["sfx"] + _name_flag(args) + [str(effect), str(out_file)]
        if args.get("seconds") is not None:
            cmd += ["--seconds", str(args["seconds"])]
        if args.get("seed") is not None:
            cmd += ["--seed", str(args["seed"])]
        if args.get("volume") is not None:
            cmd += ["--volume", str(args["volume"])]
        return cmd, None

    if tool_name == "blender_film":
        path = args.get("file")
        if not path:
            raise ValueError("blender_film requires 'file'")
        cmd = ["film"] + _name_flag(args) + [str(path)]
        if args.get("plan"):
            cmd.append("--plan")
        if args.get("out"):
            cmd += ["--out", str(args["out"])]
        if args.get("draft"):
            cmd.append("--draft")
        if args.get("quality"):
            cmd += ["--quality", str(args["quality"])]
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
                "all outputs in out/. The list shows the core tools; set "
                "BLENDER_AI_FIRST_MCP_TOOLS=all for every command."
            ),
        })

    if method == "ping":
        return _result(req_id, {})

    if method == "tools/list":
        return _result(req_id, {"tools": listed_tools()})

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
        if tool_name != "blender_cmd":
            # blender_cmd passes the agent's own words; every other tool is built here.
            cli_args = _name_before_command(cli_args)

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
                            "2. Call blender_help once (and blender_recipe or blender_preset if a starter or look fits).\n"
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
