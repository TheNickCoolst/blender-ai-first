"""Ideas 291 to 310: review, streaming, extensions and pipeline commands.

Client side of extensions/wave52.blender.py and wave53.blender.py. The MJPEG stream server
is gui/stream.py, the scene.yaml watcher tools/scene_live.py.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys

EXT_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

REFERENCE = """\
click-prompt X Y [--width 480] [--frame F]   idea 291: what the camera sees at a pixel as a prompt line
timeline [--to FILE]   idea 292: write the HTML timeline scrubber (default out/timeline.html)
diff-web A B OUT   idea 293: HTML A/B diff slider for two pictures
nodes-web [MATERIAL] OUT   idea 294: HTML node graph viewer of a material
ext list | install URL [--name NAME] | remove NAME   idea 297: extension installer (~/.blender-ai-first/extensions, no Blender)
timelapse DIR OUT [--fps 12]   idea 298: video from the frames in DIR (making-of timelapse)
pin X Y Z [--text TEXT] [--name NAME]   idea 299: 3D review pin with a comment
batch-variants CSV OUTDIR [--template FILE] [--render]   idea 303: one brief per CSV row, optional build (no Blender)
cost-report [--session DIR]   idea 308: usage totals, tokens and cost estimate
"""
DEFAULT_VARIANT = """\
fps: 24
render: {width: 640, height: 360, samples: 16, engine: AUTO}
materials:
  Ground: "#7a7a7a"
  Variant: "$color"
objects:
  - add: plane
    name: Ground
    mat: Ground
    size: 30
  - add: $shape
    name: $name
    mat: Variant
    loc: [$x, $y, $z]
shots:
  - {name: Wide, for: 2 s, subject: $name, framing: wide, from: front}
"""


def _extensions_folder():
    folder = os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.expanduser(
        "~/.blender-ai-first")
    return os.path.join(folder, "extensions")


def _installed_file():
    return os.path.join(clientlib.session_dir(), "extensions.json")


def _installed_read():
    try:
        with open(_installed_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _installed_write(data):
    path = _installed_file()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)


@command("click-prompt", help="what the camera sees at a pixel, as a prompt line (idea 291)",
         arguments=[("x", dict(type=int)), ("y", dict(type=int)),
                    (("--width",), dict(type=int, default=480)),
                    (("--frame",), dict(type=int, default=None))])
def click_prompt(args, blender, out):
    code = "result = pick_prompt({:d}, {:d}, width={:d}, frame={!r})".format(
        args.x, args.y, args.width, args.frame)
    value = blender.run(code, kit=True)
    out(value["prompt"])
    out(json.dumps({"object": value["object"], "point": value["point"]}))
    return 0


@command("timeline", help="write the HTML timeline scrubber (idea 292)",
         arguments=[(("--to",), dict(default=None, metavar="FILE"))])
def timeline(args, blender, out):
    path = clientlib.target(args.to or "out/timeline.html")
    value = blender.run("result = timeline_html({!r})".format(path), kit=True)
    out("timeline: {:s}".format(value))
    return 0


@command("diff-web", help="HTML A/B diff slider for two pictures (idea 293)",
         arguments=[("first", dict()), ("second", dict()), ("out", dict())])
def diff_web(args, blender, out):
    path = clientlib.target(args.out)
    code = "result = diff_html({!r}, {!r}, {!r})".format(
        os.path.abspath(args.first), os.path.abspath(args.second), path)
    value = blender.run(code, kit=True)
    out("diff: {:s}".format(value))
    return 0


@command("nodes-web", help="HTML node graph viewer of a material (idea 294)",
         arguments=[("material", dict(nargs="?", default=None)), ("out", dict())])
def nodes_web(args, blender, out):
    path = clientlib.target(args.out)
    code = "result = nodes_html({!r}, material={!r})".format(path, args.material)
    value = blender.run(code, kit=True)
    out("nodes: {:s} ({:d} nodes, {:d} links)".format(value["path"], value["nodes"],
                                                      value["links"]))
    return 0


@command("ext", help="list, install or remove extensions from git (idea 297, no Blender)",
         arguments=[("action", dict(choices=("list", "install", "remove"))),
                    ("target", dict(nargs="?", default=None)),
                    (("--name",), dict(default=None))], blender=False)
def ext(args, blender, out):
    folder = _extensions_folder()
    installed = _installed_read()
    if args.action == "list":
        for name in sorted(installed):
            files = installed[name].get("files", [])
            kinds = []
            if any(item.endswith(".blender.py") for item in files):
                kinds.append("helper")
            if any(item.endswith(".py") and not item.endswith(".blender.py") for item in files):
                kinds.append("command")
            out("{:s}  {:s}  ({:s})".format(name, ", ".join(kinds) or "no .py files",
                                            installed[name].get("url", "")))
        out("ext: {:d} installed in {:s}".format(len(installed), folder))
        return 0
    if args.target is None:
        out("ext: {:s} needs a git URL or a name".format(args.action), sys.stderr)
        return 2
    if args.action == "install":
        name = args.name or os.path.basename(args.target.rstrip("/\\"))
        if name.endswith(".git"):
            name = name[:-4]
        if not name or not EXT_NAME_RE.match(name):
            out("ext: invalid extension name {!r}; use letters, digits, _ or -".format(name),
                sys.stderr)
            return 2
        if name in installed:
            out("ext: {:s} is installed already; remove it first".format(name), sys.stderr)
            return 1
        import tempfile
        os.makedirs(folder, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aif-ext-") as checkout:
            try:
                done = subprocess.run(["git", "clone", "--depth", "1", args.target, checkout],
                                      capture_output=True, text=True)
            except OSError as ex:
                out("ext: cannot run git: {:s}".format(ex), sys.stderr)
                return 1
            if done.returncode != 0:
                tail = (done.stderr or "").strip().splitlines()
                out("ext: git clone failed: {:s}".format(
                    tail[-1] if tail else "exit {:d}".format(done.returncode)), sys.stderr)
                return 1
            files = sorted(item for item in os.listdir(checkout)
                           if item.endswith(".py") and not item.startswith("_")
                           and os.path.isfile(os.path.join(checkout, item)))
            if not files:
                out("ext: {:s} has no .py files at its top level".format(args.target),
                    sys.stderr)
                return 1
            clash = [item for item in files if os.path.exists(os.path.join(folder, item))]
            if clash:
                out("ext: files exist already: {:s}".format(", ".join(clash)), sys.stderr)
                return 1
            for item in files:
                shutil.copy2(os.path.join(checkout, item), os.path.join(folder, item))
        installed[name] = {"files": files, "url": args.target}
        _installed_write(installed)
        out("installed {:s} -> {:s} ({:s})".format(name, folder, ", ".join(files)))
        out("next: python3 client.py ext-reload (and help)")
        return 0
    entry = installed.get(args.target)
    if entry is None:
        out("ext: {:s} is not installed (ext list shows what is)".format(args.target),
            sys.stderr)
        return 1
    removed = []
    for item in entry.get("files", []):
        path = os.path.join(folder, item)
        if os.path.exists(path):
            os.remove(path)
            removed.append(item)
    del installed[args.target]
    _installed_write(installed)
    out("removed {:s}: {:s}".format(args.target, ", ".join(removed) or "nothing"))
    return 0


@command("timelapse", help="video from the frames in a folder (idea 298)",
         arguments=[("folder", dict()), ("out", dict()),
                    (("--fps",), dict(type=float, default=12.0))])
def timelapse(args, blender, out):
    folder = os.path.abspath(args.folder)
    frames = [item for item in sorted(os.listdir(folder))
              if item.lower().endswith((".png", ".jpg", ".jpeg"))] if os.path.isdir(folder) else []
    if not frames:
        out("timelapse: no .png/.jpg frames in {:s}".format(folder), sys.stderr)
        return 1
    path = clientlib.target(args.out)
    code = ("aif_encode({!r}, {!r}, fps={!r}, quality=\"medium\")\n"
            "result = os.path.exists({!r})").format(folder, path, float(args.fps), path)
    exists = blender.run(code, kit=True)
    out("timelapse: {:s} ({:d} frames, exists={!s})".format(path, len(frames), bool(exists)))
    return 0 if exists else 1


@command("pin", help="3D review pin with a comment (idea 299)",
         arguments=[("x", dict(type=float)), ("y", dict(type=float)),
                    ("z", dict(type=float)),
                    (("--text",), dict(default="")),
                    (("--name",), dict(default=None))])
def pin(args, blender, out):
    code = "result = pin({:g}, {:g}, {:g}, text={!r}, name={!r})".format(
        args.x, args.y, args.z, args.text, args.name)
    value = blender.run(code, kit=True)
    out("pin {:s} at ({:g}, {:g}, {:g}): {:s}".format(
        value["name"], args.x, args.y, args.z, value["text"] or "-"))
    return 0


@command("batch-variants", help="one brief per CSV row, optional build (idea 303, no Blender)",
         arguments=[("csv", dict()), ("outdir", dict()),
                    (("--template",), dict(default=None, metavar="FILE")),
                    (("--render",), dict(action="store_true"))], blender=False)
def batch_variants(args, blender, out):
    import string
    try:
        with open(args.csv, newline="", encoding="utf-8-sig") as fh:
            rows = [dict(row) for row in csv.DictReader(fh)]
    except OSError as ex:
        out("batch-variants: cannot read {:s}: {!s}".format(args.csv, ex), sys.stderr)
        return 1
    if not rows:
        out("batch-variants: {:s} has no rows".format(args.csv), sys.stderr)
        return 1
    template = DEFAULT_VARIANT
    if args.template:
        with open(args.template, encoding="utf-8") as fh:
            template = fh.read()
    folder = clientlib.target(args.outdir)
    os.makedirs(folder, exist_ok=True)
    made = []
    for index, row in enumerate(rows, start=1):
        values = {"name": row.get("name") or row.get("Name") or "variant{:02d}".format(index),
                  "shape": row.get("shape") or row.get("add") or "sphere",
                  "color": row.get("color") or "#c0392b",
                  "x": row.get("x") or "0", "y": row.get("y") or "0", "z": row.get("z") or "1"}
        values.update(row)
        raw_name = str(values["name"]).strip()
        if not raw_name or not EXT_NAME_RE.match(raw_name):
            out("batch-variants: row {:d} has unsafe variant name {!r}".format(
                index, raw_name), sys.stderr)
            return 2
        text = string.Template(template).safe_substitute(values)
        path = os.path.join(folder, "{:s}.yaml".format(raw_name))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        made.append({"name": raw_name, "file": path, "row": row})
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"variants": made, "csv": os.path.abspath(args.csv)}, fh, indent=1)
    out("variants: {:d} briefs in {:s}".format(len(made), folder))
    if not args.render:
        out("next: build each with: python3 client.py build {:s}/<name>.yaml".format(folder))
        return 0
    root = os.path.dirname(os.path.abspath(clientlib.__file__))
    failed = 0
    for item in made:
        done = subprocess.run([sys.executable, os.path.join(root, "client.py"), "build",
                               item["file"]], cwd=os.getcwd(), capture_output=True, text=True)
        if done.returncode != 0:
            failed += 1
            out("failed: {:s}: {:s}".format(item["name"],
                                            (done.stderr or "").strip().splitlines()[-1]
                                            if (done.stderr or "").strip() else "exit"),
                sys.stderr)
    out("variants built: {:d} ok, {:d} failed".format(len(made) - failed, failed))
    return 1 if failed else 0


@command("cost-report", help="usage totals, tokens and cost estimate (idea 308)",
         arguments=[(("--session",), dict(default=None, metavar="DIR"))])
def cost_report(args, blender, out):
    value = blender.run("result = cost_report({!r})".format(args.session), kit=True)
    out("files: {:d}  folder: {:s}".format(value["files"], value["folder"]))
    for key in ("commands", "requests", "written", "read", "pictures", "pixels"):
        out("{:>9s}: {:d}".format(key, value[key]))
    out("estimated tokens: {:d}  estimated USD: {:.4f}  pixels per picture: {:.1f}".format(
        value["estimated_tokens"], value["estimated_usd"], value["pixels_per_picture"]))
    out(json.dumps(value, sort_keys=True))
    return 0
