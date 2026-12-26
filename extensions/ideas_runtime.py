"""Ideas 211 to 240: runtime, tooling and agent loop commands (waves 44 to 46).

Client side of extensions/wave44.blender.py, wave45.blender.py and wave46.blender.py.
"""
import json
import os
import sys
import time

REFERENCE = """\
gen-stubs [--to FILE]   idea 222: write .pyi type stubs of every kit helper (live signatures)
preflight [FILE ...]   idea 223: syntax and helper-name check of the tool files, no Blender needed
mem [--top N]   idea 227: heaviest meshes by vertices, faces, memory
ext-reload   idea 230: load changed extensions into the running Blender again
json-schema [--to FILE]   idea 236: JSON Schema of a brief / scene recipe
leaderboard [--file F] [--record NAME --score S] [--top N]   idea 238: best prompt/recipe scores
lesson [TEXT ...] [--list] [--file F]   idea 239: save and list lessons learned (lessons.jsonl)
plan PROMPT [--to FILE]   idea 240: prompt to a brief YAML (objects, colors, shots)
"""
# The brief / scene recipe format that `build FILE` reads.
SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://github.com/TheNickCoolst/blender-ai-first/brief.schema.json",
    "title": "blender-ai-first brief (scene recipe)",
    "type": "object",
    "properties": {
        "fps": {"type": "number", "default": 24},
        "render": {"type": "object", "properties": {
            "width": {"type": "integer"}, "height": {"type": "integer"},
            "samples": {"type": "integer"}, "engine": {"type": "string"}}},
        "sky": {"type": "object", "properties": {
            "elevation": {"type": "number"}, "azimuth": {"type": "number"}}},
        "materials": {"type": "object", "additionalProperties": {"anyOf": [
            {"type": "string"},
            {"type": "object", "properties": {
                "pbr": {"type": "string"}, "roughness": {"type": "number"},
                "metallic": {"type": "number"}}}]}},
        "objects": {"type": "array", "items": {
            "type": "object", "required": ["add"], "properties": {
                "add": {"type": "string"}, "name": {"type": "string"},
                "mat": {"type": "string"},
                "loc": {"type": "array", "items": {"type": "number"}, "minItems": 3,
                        "maxItems": 3},
                "scale": {"anyOf": [{"type": "number"},
                                    {"type": "array", "items": {"type": "number"}}]},
                "key": {"type": "array", "items": {"type": "object"}}}}},
        "shots": {"type": "array", "items": {
            "type": "object", "properties": {
                "name": {"type": "string"},
                "for": {"anyOf": [{"type": "string"}, {"type": "number"}]},
                "subject": {"type": "string"}, "framing": {"type": "string"},
                "from": {"type": "string"}, "move": {"type": "string"}}}},
        "accept": {"type": "array", "items": {"type": "string"}}},
    "additionalProperties": True,
}
PALETTE = {
    "red": "#c0392b", "blue": "#2e6fd8", "green": "#2e9e5b", "yellow": "#e7c71f",
    "orange": "#e07b1a", "purple": "#7d3fa8", "pink": "#e0568f", "black": "#1c1c1c",
    "white": "#f2f2f2", "gray": "#7a7a7a", "grey": "#7a7a7a", "brown": "#7a5230",
    "gold": "#d4a735", "silver": "#b8bcc2", "cyan": "#20b2c8", "magenta": "#c0389a",
}
SHAPES = (
    ("sphere", ("sphere", "ball", "orb", "kugel")), ("torus", ("torus", "donut", "ring")),
    ("cube", ("cube", "box", "block", "wuerfel", "würfel")),
    ("cylinder", ("cylinder", "can", "tube", "zylinder")),
    ("cone", ("cone", "kegel")),
    ("plane", ("plane", "floor", "ground", "boden")),
)


def _session_path(*parts):
    folder = os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.expanduser(
        "~/.blender-ai-first")
    return os.path.join(folder, *parts)


@command("gen-stubs", help="write .pyi type stubs of the kit helpers (idea 222)",
         arguments=[(("--to",), dict(default=None, metavar="FILE"))])
def gen_stubs(args, blender, out):
    text = blender.run("result = kit_stubs()", kit=True)
    if args.to:
        path = clientlib.target(args.to)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        out("stubs: {:s} ({:d} lines)".format(path, len(text.splitlines())))
    else:
        out(text)


@command("preflight", help="syntax and helper-name check, no Blender needed (idea 223)",
         arguments=[("files", dict(nargs="*"))], blender=False)
def preflight(args, blender, out):
    import ast
    root = os.path.dirname(os.path.abspath(clientlib.__file__))
    if args.files:
        paths = [os.path.abspath(item) for item in args.files]
    else:
        kit_parts = sorted(name for name in os.listdir(root)
                           if name.startswith("kit_") and name.endswith(".py"))
        paths = [os.path.join(root, name) for name in
                 kit_parts + ["kit.py", "qc.py", "clientlib.py", "server.py", "mcp_server.py"]]
        folder = os.path.join(root, "extensions")
        if os.path.isdir(folder):
            paths += [os.path.join(folder, name) for name in sorted(os.listdir(folder))
                      if name.endswith(".py")]
    errors = []
    core_names = set()

    def defined_names(tree):
        found = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        found.add(target.id)
        return found

    extensions = []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            tree = ast.parse(source, filename=path)
        except OSError as ex:
            errors.append("{:s}: cannot read: {!s}".format(path, ex))
            continue
        except SyntaxError as ex:
            errors.append("{:s}:{:s}: syntax error: {:s}".format(path, ex.lineno, ex.msg))
            continue
        base = os.path.basename(path)
        if base in ("kit.py", "qc.py") or (base.startswith("kit_") and base.endswith(".py")):
            core_names |= {name for name in defined_names(tree) if not name.startswith("_")}
        if path.endswith(".blender.py"):
            extensions.append((path, defined_names(tree)))
    for path, names in extensions:
        for name in sorted(names & core_names):
            if not name.startswith("_") and name != "REFERENCE":
                errors.append("{:s}: helper {:s} clashes with a public name of kit.py".format(
                    path, name))
    for line in errors:
        out(line, sys.stderr)
    out("preflight: {:d} files, {:d} errors".format(len(paths), len(errors)))
    return 1 if errors else 0


@command("mem", help="heaviest meshes of the scene (idea 227)",
         arguments=[(("--top",), dict(type=int, default=10))])
def mem(args, blender, out):
    value = blender.run("result = mem_top({:d})".format(args.top), kit=True)
    out("{:>10s} {:>9s} {:>9s}  {:s}".format("kb", "vertices", "faces", "object"))
    for row in value["objects"]:
        out("{:10.1f} {:9d} {:9d}  {:s}".format(row["kb"], row["vertices"], row["faces"],
                                                row["object"]))
    out("{:d} meshes, {:.1f} kb estimated".format(value["meshes"], value["total_kb"]))


@command("ext-reload", help="load changed extensions into the running Blender (idea 230)")
def ext_reload(args, blender, out):
    try:
        os.remove(blender._kit_file())
    except OSError:
        pass
    parts = blender.run("result = kit_parts()", kit=True)
    total = sum(len(names) for names in parts.values())
    out("extensions reloaded: {:d} helpers ({:s})".format(
        total, ", ".join("{:s} {:d}".format(key, len(value)) for key, value in parts.items())))


@command("json-schema", help="JSON Schema of a brief / scene recipe (idea 236)",
         arguments=[(("--to",), dict(default=None, metavar="FILE"))], blender=False)
def json_schema(args, blender, out):
    text = json.dumps(SCHEMA, indent=1, sort_keys=True)
    if args.to:
        path = clientlib.target(args.to)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        out("schema: {:s}".format(path))
    else:
        out(text)


@command("leaderboard", help="prompt and recipe scores (idea 238)",
         arguments=[(("--file",), dict(default=None)),
                    (("--record",), dict(default=None, metavar="NAME")),
                    (("--score",), dict(type=float, default=None)),
                    (("--top",), dict(type=int, default=10))], blender=False)
def leaderboard(args, blender, out):
    path = args.file or _session_path("leaderboard.jsonl")
    if args.record is not None:
        if args.score is None:
            out("leaderboard: --record needs --score", sys.stderr)
            return 2
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"name": str(args.record), "score": float(args.score),
                                 "time": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
        out("recorded {:s}: {:g}".format(args.record, args.score))
        return 0
    try:
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
    except (OSError, ValueError):
        rows = []
    scores = {}
    for row in rows:
        if not isinstance(row, dict) or "name" not in row:
            continue
        scores.setdefault(str(row["name"]), []).append(float(row.get("score", 0.0)))
    ranked = sorted(scores.items(), key=lambda pair: -(sum(pair[1]) / len(pair[1])))
    if not ranked:
        out("leaderboard: empty ({:s}); add one with --record NAME --score 0.9".format(path))
        return 0
    out("{:>4s} {:>8s} {:>8s} {:>5s}  {:s}".format("#", "mean", "best", "runs", "name"))
    for index, (name, values) in enumerate(ranked[:max(1, args.top)], start=1):
        out("{:4d} {:8.3f} {:8.3f} {:5d}  {:s}".format(
            index, sum(values) / len(values), max(values), len(values), name))
    out("leaderboard: {:d} names in {:s}".format(len(ranked), path))
    return 0


@command("lesson", help="save or list lessons learned (idea 239)",
         arguments=[("text", dict(nargs="*")), (("--list",), dict(action="store_true")),
                    (("--file",), dict(default=None))], blender=False)
def lesson(args, blender, out):
    path = args.file or _session_path("lessons.jsonl")
    if args.text and not args.list:
        text = " ".join(args.text).strip()
        if not text:
            out("lesson: empty text", sys.stderr)
            return 2
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"text": text, "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
                     + "\n")
        out("lesson saved ({:s})".format(path))
        return 0
    try:
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
    except (OSError, ValueError):
        rows = []
    if not rows:
        out("lessons: none yet ({:s}); add one with: lesson TEXT".format(path))
        return 0
    for index, row in enumerate(rows, start=1):
        out("{:2d}. {:s}".format(index, row.get("text", "") if isinstance(row, dict) else row))
    out("lessons: {:d} in {:s}".format(len(rows), path))
    return 0


def _plan_brief(prompt):
    """A brief YAML text planned from a prompt: objects, colors, shots."""
    import re
    text = " ".join(str(prompt).split())
    lower = text.lower()
    seconds = 3.0
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:s\b|sec|seconds|sekunden)", lower)
    if match:
        seconds = max(0.5, min(60.0, float(match.group(1))))
    colors = [word for word in PALETTE if re.search(r"\b" + word + r"\b", lower)]
    objects = []
    for shape, words in SHAPES:
        if any(re.search(r"\b" + word + r"\b", lower) for word in words):
            objects.append(shape)
    ground = any(word in objects for word in ("plane",)) or "ground" in lower
    on_ground = [shape for shape in objects if shape != "plane"][:4]
    if not on_ground and not ground:
        on_ground = ["sphere"]
    lines = ["# planned by `plan` from: {:s}".format(text.replace('"', "'")[:70]),
             "fps: 24",
             "render: {width: 640, height: 360, samples: 16, engine: AUTO}",
             "sky: {elevation: %d}" % (8 if any(w in lower for w in ("night", "nacht", "dusk",
                                                                       "sunset")) else 30),
             "materials:",
             "  Ground: \"#7a7a7a\""]
    palette = colors[:len(on_ground)] or ["gray"]
    for index, shape in enumerate(on_ground):
        lines.append("  M{:d}: \"{:s}\"".format(index, PALETTE[palette[index % len(palette)]]))
    lines.append("objects:")
    if ground:
        lines += ["  - add: plane", "    name: Ground", "    mat: Ground", "    size: 30"]
    if len(on_ground) == 1:
        lines += ["  - add: {:s}".format(on_ground[0]), "    name: Hero", "    mat: M0",
                  "    loc: [0, 0, 0.8]"]
        subject = "Hero"
    else:
        for index, shape in enumerate(on_ground):
            x = -3.0 + 6.0 * index / max(1, len(on_ground) - 1)
            lines += ["  - add: {:s}".format(shape), "    name: {:s}{:d}".format(
                shape.capitalize(), index), "    mat: M{:d}".format(index % len(palette)),
                      "    loc: [{:.1f}, 0, 0.8]".format(x)]
        subject = "{:s}0".format(on_ground[0].capitalize())
    shot_seconds = max(1.0, round(seconds / 2.0, 1))
    shots = 1 if seconds < 2.5 else 2
    lines.append("shots:")
    if shots == 1:
        lines.append("  - {{name: Wide, for: {:g} s, subject: {:s}, framing: wide, "
                     "from: front}}".format(shots * shot_seconds, subject))
    else:
        lines.append("  - {{name: Wide, for: {:g} s, subject: {:s}, framing: wide, "
                     "from: front, move: push}}".format(shot_seconds, subject))
        lines.append("  - {{name: Close, for: {:g} s, subject: {:s}, framing: close, "
                     "from: three-quarter}}".format(shot_seconds, subject))
    lines += ["accept:", "  - {:s} visible".format(subject), "  - length {:g} s".format(
        shots * shot_seconds), "  - no E"]
    return "\n".join(lines) + "\n"


@command("plan", help="prompt to a brief YAML (idea 240)",
         arguments=[("prompt", dict()), (("--to",), dict(default=None, metavar="FILE"))],
         blender=False)
def plan(args, blender, out):
    text = _plan_brief(args.prompt)
    if args.to:
        path = clientlib.target(args.to)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        out("brief: {:s}".format(path))
    else:
        out(text.rstrip("\n"))
    return 0
