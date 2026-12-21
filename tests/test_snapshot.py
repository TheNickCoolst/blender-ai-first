"""Idea 210: the whole scene as deterministic, git-friendly text, and loading it back.

    python3 tests/test_snapshot.py /path/to/blender       # or a Python with the bpy module

All through client.py as an agent uses it: objects, transforms, meshes, materials, lights,
cameras, world and render settings go into one sorted JSON text. The same scene gives the
same bytes; a change is a line or two in a diff; loading a snapshot gives the scene back.
"""
import contextlib
import difflib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness  # noqa: E402
from harness import blender_path, check, finish  # noqa: E402
import client  # noqa: E402

NEW_SCENE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
SCENE = [
    "pbr('Gold', '#d4a017', roughness=0.25, metallic=0.9)",
    "flat('Glow', '#22aaff', strength=2.5)",
    "add('cube', 'Gold', 'Box', loc=(1, 2, 3), rot=(15, 30, 0), scale=(2, 1, 1))",
    "add('sphere', 'Glow', 'Ball', loc=(-1, 0, 0.5))",
    "light('sun', 'Sun', 3.0, rot=(40, 10, 20), color=(1.0, 0.95, 0.9))",
    "light('area', 'Fill', 120.0, loc=(2, -2, 3), rot=(50, 0, 40), size=2.0)",
    "camera(loc=(4, -6, 3), target=(0, 0, 1), lens=50)",
    "root = bpy.data.objects.new('Root', None)",
    "bpy.context.scene.collection.objects.link(root)",
    "bpy.data.objects['Box'].parent = root",
    "render_setup(640, 360, samples=32, engine='EEVEE')",
]
# The same scene, made in another order: materials, objects, lights, parent first.
SCENE_REVERSED = [
    "flat('Glow', '#22aaff', strength=2.5)",
    "pbr('Gold', '#d4a017', roughness=0.25, metallic=0.9)",
    "root = bpy.data.objects.new('Root', None)",
    "bpy.context.scene.collection.objects.link(root)",
    "camera(loc=(4, -6, 3), target=(0, 0, 1), lens=50)",
    "light('area', 'Fill', 120.0, loc=(2, -2, 3), rot=(50, 0, 40), size=2.0)",
    "light('sun', 'Sun', 3.0, rot=(40, 10, 20), color=(1.0, 0.95, 0.9))",
    "add('sphere', 'Glow', 'Ball', loc=(-1, 0, 0.5))",
    "add('cube', 'Gold', 'Box', loc=(1, 2, 3), rot=(15, 30, 0), scale=(2, 1, 1))",
    "bpy.data.objects['Box'].parent = root",
    "render_setup(640, 360, samples=32, engine='EEVEE')",
]


def cli(*argv):
    """Run a client.py command like an agent. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = client.main(list(argv))
        except SystemExit as ex:
            code = ex.code
    return code, out.getvalue(), err.getvalue()


def show(result):
    return "exit {!r}, out {!r}, err {!r}".format(result[0], result[1][-300:], result[2][-300:])


def build(lines):
    """A fresh scene with the given code run as one step."""
    for code in (NEW_SCENE, "clear(48, 24)"):
        result = cli("run", "-c", code)
        if result[0]:
            raise RuntimeError(show(result))
    result = cli("run", "-c", "\n".join(lines))
    if result[0]:
        raise RuntimeError(show(result))


def text_of(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def linear(byte):
    """sRGB byte 0-255 to linear, as the helpers take colors (col())."""
    return linear_unit(byte / 255.0)


def linear_unit(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def near(values, expected, tolerance=2e-6):
    return len(values) >= len(expected) and all(
        abs(values[i] - expected[i]) <= tolerance for i in range(len(expected)))


def test_snapshot(directory):
    build(SCENE)
    result = cli("snapshot", "out/first.json")
    check("snapshot FILE: one line on what it holds",
          result[0] == 0 and result[1].startswith("out/first.json: 7 objects, 2 meshes, "
                                                   "2 materials, ") and
          result[1].rstrip().endswith("bytes"), show(result))
    first = text_of("out/first.json")
    try:
        data = json.loads(first)
    except ValueError as ex:
        check("snapshot FILE: valid JSON", False, repr(ex) + " " + first[:200])
        return
    check("the format is named, every section sorted by name",
          data.get("format") == "blender-ai-first snapshot 1" and
          all(list(data[part]) == sorted(data[part])
              for part in ("objects", "meshes", "materials", "lights", "cameras")),
          repr({part: list(data.get(part, ()))[:3] for part in ("objects", "materials")}))
    box = data["objects"].get("Box", {})
    check("objects: type, data, local transform in degrees, scale, parent, collection, "
          "hidden, modifiers",
          box.get("type") == "MESH" and box.get("data") == "Box" and
          box.get("location") == [1.0, 2.0, 3.0] and
          box.get("rotation") == [15.0, 30.0, 0.0] and
          box.get("scale") == [2.0, 1.0, 1.0] and box.get("parent") == "Root" and
          box.get("parent_inverse") == [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0],
                                        [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]] and
          box.get("collections") == ["Collection"] and box.get("hide_render") is False and
          box.get("modifiers") == [], repr(box))
    mesh = data["meshes"].get("Box", {})
    check("meshes: vertex count, face count, hash, materials and every vertex and face",
          mesh.get("vertex_count") == 8 and mesh.get("face_count") == 6 and
          len(mesh.get("vertices", [])) == 8 and len(mesh.get("faces", [])) == 6 and
          mesh.get("materials") == ["Gold"] and len(mesh.get("geometry_sha256", "")) == 64 and
          all(len(vertex) == 3 for vertex in mesh.get("vertices", [])), repr(list(mesh)[:8]))
    colors = mesh.get("vertices", [])
    check("mesh vertices are rounded and stay in the cube's bounds",
          colors and max(abs(value) for vertex in colors for value in vertex) == 1.0,
          repr(colors[:2]))
    ball = data["meshes"].get("Ball", {})
    check("a sphere's mesh is in the file too",
          ball.get("vertex_count", 0) > 30 and ball.get("materials") == ["Glow"] and
          len(ball.get("faces", [])) == ball.get("face_count"), repr(list(ball)[:6]))
    gold = data["materials"].get("Gold", {})
    check("materials: Principled shader numbers, linked inputs, nodes",
          gold.get("shader") == "principled" and gold.get("roughness") == 0.25 and
          gold.get("metallic") == 0.9 and gold.get("alpha") == 1.0 and
          gold.get("emission") == 0.0 and gold.get("linked") == [] and
          "BSDF_PRINCIPLED" in gold.get("nodes", []) and
          "OUTPUT_MATERIAL" in gold.get("nodes", []) and
          near(gold.get("color", []),
               [linear(0xd4), linear(0xa0), linear(0x17), 1.0]), repr(gold))
    glow = data["materials"].get("Glow", {})
    check("an emission material keeps its color and strength",
          glow.get("shader") == "emission" and glow.get("strength") == 2.5 and
          near(glow.get("color", []),
               [linear(0x22), linear(0xaa), linear(0xff), 1.0]), repr(glow))
    sun = data["lights"].get("Sun", {})
    fill = data["lights"].get("Fill", {})
    check("lights: type, energy, color and its own numbers",
          sun.get("type") == "SUN" and sun.get("energy") == 3.0 and "angle" in sun and
          near(sun.get("color", []), [1.0, linear_unit(0.95), linear_unit(0.9)], 2e-6) and
          fill.get("type") == "AREA" and fill.get("energy") == 120.0 and
          fill.get("size") == 2.0 and "shape" in fill, repr((sun, fill)))
    cam = data["cameras"].get("Camera", {})
    check("cameras: type and lens",
          cam.get("type") == "PERSP" and cam.get("lens") == 50.0 and
          "clip_start" in cam and "sensor_width" in cam, repr(cam))
    check("scene and render: frames, fps, camera, size, engine, view",
          data["scene"].get("frames") == [1, 48] and data["scene"].get("fps") == 24.0 and
          data["scene"].get("camera") == "Camera" and
          data["render"].get("resolution") == [640, 360] and
          data["render"].get("percentage") == 100 and
          data["render"].get("engine", "").startswith("BLENDER_") and
          data["render"].get("view", {}).get("transform") == "Standard" and
          isinstance(data.get("world"), dict) and len(data["world"].get("color", [])) == 4,
          repr((data["scene"], data["render"], data["world"]))[:400])
    check("text is readable: a line a key or a vector, ends with one newline",
          first.endswith("}\n") and not first.endswith("}\n\n") and
          '  "objects": {\n' in first and
          '    "Box": {\n' in first and
          '      "location": [1.0, 2.0, 3.0],\n' in first, first[:120])

    # The same scene twice, and the same scene made in another order: the same bytes.
    result = cli("snapshot", "out/second.json")
    check("the same scene again: the same bytes",
          result[0] == 0 and text_of("out/second.json") == first, show(result))
    build(SCENE_REVERSED)
    result = cli("snapshot", "out/reversed.json")
    check("made in another order: the same bytes",
          result[0] == 0 and text_of("out/reversed.json") == first, show(result))

    # --no-geometry: short, with hashes, deterministic, and loading it says why not.
    result = cli("snapshot", "out/short.json", "--no-geometry")
    short = text_of("out/short.json")
    short_data = json.loads(short) if result[0] == 0 else {}
    short_box = short_data.get("meshes", {}).get("Box", {})
    check("--no-geometry: no vertices or faces, counts and the same hash stay",
          result[0] == 0 and "vertices" not in short_box and "faces" not in short_box and
          short_box.get("vertex_count") == 8 and short_box.get("face_count") == 6 and
          short_box.get("geometry_sha256") == mesh.get("geometry_sha256") and
          len(short) < len(first), show(result))
    result = cli("snapshot", "out/short2.json", "--no-geometry")
    check("--no-geometry again: the same bytes",
          result[0] == 0 and text_of("out/short2.json") == short, show(result))

    # A change is a line or two in a diff.
    moved = cli("run", "-c", "bpy.data.objects['Box'].location.z = 4.0")
    result = cli("snapshot", "out/moved.json")
    moved_text = text_of("out/moved.json")
    diff = list(difflib.unified_diff(first.splitlines(), moved_text.splitlines(),
                                     lineterm=""))
    changed = [line for line in diff
               if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    check("one moved object: two lines changed in the diff (- old, + new)",
          moved[0] == 0 and result[0] == 0 and len(changed) == 2 and
          any('"location": [1.0, 2.0, 3.0]' in line for line in changed) and
          any('"location": [1.0, 2.0, 4.0]' in line for line in changed),
          repr(changed) + show(result))

    # Mutate the scene, then load the first snapshot back: the same text as before.
    mutate = cli("run", "-c", "\n".join([
        "bpy.data.objects['Box'].location.z = 4.0",
        "bpy.data.objects['Ball'].location.x = 7.0",
        "node = next(n for n in bpy.data.materials['Gold'].node_tree.nodes"
        " if n.type == 'BSDF_PRINCIPLED')",
        "node.inputs['Roughness'].default_value = 0.95",
        "add('cube', 'Gold', 'Extra', loc=(5, 5, 5))",
        "bpy.data.objects.remove(bpy.data.objects['Root'])",
    ]))
    result = cli("snapshot", "--load", "out/first.json")
    check("snapshot --load FILE: the scene is replaced, one line on what came",
          mutate[0] == 0 and result[0] == 0 and
          result[1] == "7 objects, 2 meshes, 2 materials\n", show(result))
    result = cli("snapshot", "out/back.json")
    check("exported again after loading: the same bytes as the first snapshot",
          result[0] == 0 and text_of("out/back.json") == first, show(result))
    result = cli("run", "-c",
                 "result = [bpy.data.objects['Box'].location[:], "
                 "next(n for n in bpy.data.materials['Gold'].node_tree.nodes "
                 "if n.type == 'BSDF_PRINCIPLED').inputs['Roughness'].default_value, "
                 "sorted(ob.name for ob in bpy.data.objects), "
                 "bpy.data.objects['Box'].parent.name]")
    loaded = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded scene has the moved object back, the old material and no Extra",
          loaded is not None and [round(v, 4) for v in loaded[0]] == [1.0, 2.0, 3.0] and
          abs(loaded[1] - 0.25) < 1e-6 and "Extra" not in loaded[2] and
          loaded[3] == "Root", show(result))

    # Printing the snapshot with no FILE, and the errors.
    result = cli("snapshot")
    check("snapshot with no FILE prints the text",
          result[0] == 0 and result[1].rstrip("\n") == first.rstrip("\n"), show(result))
    result = cli("snapshot", "out/x.json", "--load", "out/first.json")
    check("FILE and --load together: one line, exit 2",
          result[0] == 2 and "not both" in result[2], show(result))
    with open("out/not.json", "w", encoding="utf-8") as fh:
        fh.write("hello\n")
    result = cli("snapshot", "--load", "out/not.json")
    check("a file that is not JSON: says so, exit 1",
          result[0] == 1 and "not a JSON snapshot" in result[2], show(result))
    with open("out/other.json", "w", encoding="utf-8") as fh:
        json.dump({"format": "something else", "objects": {}}, fh)
    result = cli("snapshot", "--load", "out/other.json")
    check("a JSON file that is not a snapshot: says which format it needs",
          result[0] == 1 and "not a snapshot" in result[2] and
          "blender-ai-first snapshot 1" in result[2], show(result))
    result = cli("snapshot", "--load", "out/short.json")
    check("loading a --no-geometry snapshot: says to write one with geometry",
          result[0] == 1 and "has no geometry" in result[2] and "no-geometry" in result[2],
          show(result))
    result = cli("snapshot", "--load", "out/first.json")
    check("loading the full snapshot again works after the error", result[0] == 0,
          show(result))

    # A parent with a non-identity inverse, hidden flags, smooth and material indices.
    code = "\n".join([
        "pbr('A', '#ff0000')",
        "pbr('B', '#00ff00')",
        "ob = add('cube', 'A', 'Part', loc=(0, 0, 1))",
        "add('cube', 'B', 'Base', loc=(0, 0, 0))",
        "ob.parent = bpy.data.objects['Base']",
        "ob.matrix_parent_inverse.translation = (0.5, 0, 0.25)",
        "ob.hide_render = True",
        "ob.data.materials.append(bpy.data.materials['B'])",
        "ob.data.polygons[0].material_index = 1",
        "for poly in ob.data.polygons: poly.use_smooth = True",
    ])
    result = cli("run", "-c", code)
    exported = cli("snapshot", "out/special.json")
    special = json.loads(text_of("out/special.json")) if exported[0] == 0 else {}
    part = special.get("objects", {}).get("Part", {})
    part_mesh = special.get("meshes", {}).get("Part", {})
    check("snapshot of parent inverse, hidden flag, two material slots, material index, "
          "smooth faces",
          result[0] == 0 and exported[0] == 0 and
          part.get("parent") == "Base" and
          part.get("parent_inverse", [[0] * 4])[0][3] == 0.5 and
          part.get("hide_render") is True and
          part_mesh.get("materials") == ["A", "B"] and
          part_mesh.get("material_indices", []).count(1) == 1 and
          len(part_mesh.get("material_indices", [])) == 6 and
          part_mesh.get("smooth") == [True] * 6, repr((part, part_mesh))[:500])
    before = text_of("out/special.json")
    loaded = cli("snapshot", "--load", "out/special.json")
    again = cli("snapshot", "out/special2.json")
    check("loading it gives the same text, parent inverse and face flags too",
          loaded[0] == 0 and again[0] == 0 and text_of("out/special2.json") == before,
          show(loaded) + show(again))

    # A mesh with a modifier: its type and show flags are kept, noted as not its parameters.
    code = ("ob = add('cube', 'A', 'Smooth')\n"
            "mod = ob.modifiers.new('Sub', 'SUBSURF')\n"
            "mod.show_viewport = False")
    result = cli("run", "-c", code)
    exported = cli("snapshot", "out/mod.json")
    mod_data = json.loads(text_of("out/mod.json")) if exported[0] == 0 else {}
    mods = mod_data.get("objects", {}).get("Smooth", {}).get("modifiers", [])
    check("a modifier: name, type and show flags in the snapshot",
          result[0] == 0 and mods == [{"name": "Sub", "type": "SUBSURF",
                                        "show_render": True, "show_viewport": False}],
          repr(mods))
    loaded = cli("snapshot", "--load", "out/mod.json")
    again = cli("snapshot", "out/mod2.json")
    check("loading a modifier snapshot gives the same text (parameters are defaults)",
          loaded[0] == 0 and again[0] == 0 and text_of("out/mod2.json") == text_of("out/mod.json"),
          show(loaded) + show(again))


def main():
    blender = blender_path()
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as base:
        directory = os.path.join(base, "session")
        work = os.path.join(base, "work")
        os.makedirs(directory, mode=0o700)
        os.makedirs(work)
        os.chdir(work)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = harness.start(blender, directory)
        try:
            try:
                test_snapshot(directory)
            except (RuntimeError, OSError, ValueError, KeyError, TypeError) as ex:
                check("test_snapshot got its answers", False, repr(ex))
            check("Blender still answers after all of it", cli("ping")[0] == 0)
        finally:
            os.chdir(here)
            if not harness.stop(process):
                check("Blender quits", False)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
