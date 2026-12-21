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
          data.get("format") == "blender-ai-first snapshot 2" and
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
    mod = mods[0] if len(mods) == 1 else {}
    check("a modifier: name, type, show flags and its parameters",
          result[0] == 0 and mod.get("name") == "Sub" and mod.get("type") == "SUBSURF" and
          mod.get("show_render") is True and mod.get("show_viewport") is False and
          "levels" in (mod.get("params") or {}) and
          "render_levels" in (mod.get("params") or {}), repr(mods))
    loaded = cli("snapshot", "--load", "out/mod.json")
    again = cli("snapshot", "out/mod2.json")
    check("loading a modifier snapshot gives the same text, parameters too",
          loaded[0] == 0 and again[0] == 0 and text_of("out/mod2.json") == text_of("out/mod.json"),
          show(loaded) + show(again))


def test_format2(directory):
    # --- UV maps: exported, hashed without geometry, deterministic, loaded back ---
    build([
        "pbr('Paint', '#cc3344')",
        "box = add('cube', 'Paint', 'Box')",
        "mesh = box.data",
        "layer = mesh.uv_layers.get('UVMap') or mesh.uv_layers.new(name='UVMap')",
        "layer.data[0].uv = (0.25, 0.75)",
        "second = mesh.uv_layers.new(name='Second')",
        "for index, item in enumerate(second.data):",
        "    item.uv = (index * 0.01, 1.0 - index * 0.01)",
    ])
    result = cli("snapshot", "out/uv.json")
    text = text_of("out/uv.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    uv = data.get("meshes", {}).get("Box", {}).get("uv_layers", {})
    rows = uv.get("UVMap", {}).get("uvs") or []
    corners = [corner for row in rows for corner in row]
    check("UV maps: named layers sorted, coordinates per face corner, the edited one there",
          result[0] == 0 and list(uv) == ["Second", "UVMap"] and
          all("uvs" in layer and layer.get("uv_sha256") for layer in uv.values()) and
          sum(len(row) for row in rows) == 24 and
          any(abs(uv0 - 0.25) < 1e-6 and abs(uv1 - 0.75) < 1e-6
              for uv0, uv1 in corners) and
          uv.get("UVMap", {}).get("active") is True, repr(list(uv) + [len(corners)]))
    again = cli("snapshot", "out/uv2.json")
    check("UV maps: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/uv2.json") == text, show(again))
    short = cli("snapshot", "out/uv-short.json", "--no-geometry")
    short_uv = json.loads(text_of("out/uv-short.json")) if short[0] == 0 else {}
    short_layer = short_uv.get("meshes", {}).get("Box", {}).get("uv_layers", {}).get("UVMap", {})
    check("--no-geometry: UV coordinates left out, the same uv_sha256 stays",
          short[0] == 0 and "uvs" not in short_layer and
          short_layer.get("uv_sha256") == uv.get("UVMap", {}).get("uv_sha256"),
          show(short))
    loaded = cli("snapshot", "--load", "out/uv.json")
    back = cli("snapshot", "out/uv-back.json")
    check("loading UV maps: the same text, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/uv-back.json") == text,
          show(loaded) + show(back))

    # --- Curves: Bezier, poly, NURBS, cyclic, material, bevel ---
    build([
        "pbr('Wire', '#2299ff')",
        "curve('Path', [(0, 0, 0), (1, 0, 1), (2, 0, 0)], 'Wire', smooth=True)",
        "curve('Line', [(0, 0, 0), (2, 2, 0), (4, 0, 0)], None, closed=True, smooth=False)",
        "path = bpy.data.objects['Path'].data",
        "path.bevel_depth = 0.05",
        "path.bevel_resolution = 2",
        "data1 = bpy.data.curves.new('Nurbs', 'CURVE')",
        "data1.dimensions = '3D'",
        "spline = data1.splines.new('NURBS')",
        "spline.points.add(2)",
        "for point, co in zip(spline.points, [(0, 0, 0), (1, 1, 0), (2, 0, 0)]):",
        "    point.co = (*co, 1.0)",
        "spline.order_u = 3",
        "spline.use_cyclic_u = True",
        "nurbs = bpy.data.objects.new('Nurbs', data1)",
        "bpy.context.scene.collection.objects.link(nurbs)",
    ])
    result = cli("snapshot", "out/curves.json")
    text = text_of("out/curves.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    curves = data.get("curves", {})
    path_curve = curves.get("Path", {})
    line_curve = curves.get("Line", {})
    nurbs_curve = curves.get("Nurbs", {})
    path_spline = (path_curve.get("splines") or [{}])[0]
    check("curves: Bezier with handles and material, poly cyclic, NURBS order and cycle",
          result[0] == 0 and list(curves) == ["Line", "Nurbs", "Path"] and
          path_curve.get("materials") == ["Wire"] and path_curve.get("bevel_depth") == 0.05 and
          path_curve.get("bevel_resolution") == 2 and
          data.get("objects", {}).get("Path", {}).get("type") == "CURVE" and
          path_spline.get("type") == "BEZIER" and len(path_spline.get("points", [])) == 3 and
          all("handle_left" in p and "handle_right" in p and "co" in p
              for p in path_spline.get("points", [])) and
          (line_curve.get("splines") or [{}])[0].get("type") == "POLY" and
          (line_curve.get("splines") or [{}])[0].get("use_cyclic_u") is True and
          (nurbs_curve.get("splines") or [{}])[0].get("type") == "NURBS" and
          (nurbs_curve.get("splines") or [{}])[0].get("order_u") == 3 and
          (nurbs_curve.get("splines") or [{}])[0].get("use_cyclic_u") is True,
          repr(curves)[:400])
    again = cli("snapshot", "out/curves2.json")
    check("curves: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/curves2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/curves.json")
    back = cli("snapshot", "out/curves-back.json")
    check("loading curves: the same text, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/curves-back.json") == text and
          loaded[1].startswith("3 objects, 0 meshes, 1 materials, 3 curves"),
          show(loaded) + show(back))
    result = cli("run", "-c", "result = [bpy.data.objects['Path'].type, "
                 "len(bpy.data.objects['Line'].data.splines), "
                 "bpy.data.objects['Line'].data.splines[0].use_cyclic_u, "
                 "bpy.data.objects['Nurbs'].data.splines[0].order_u, "
                 "round(bpy.data.objects['Path'].data.bevel_depth, 6), "
                 "bpy.data.objects['Path'].data.materials[0].name]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded curve objects are curves with their splines, bevel and material",
          values == ["CURVE", 1, True, 3, 0.05, "Wire"], show(result))

    # --- Keyframe animation: object transform and light energy, at frame 13 ---
    build([
        "pbr('Red', '#ff0000')",
        "box = add('cube', 'Red', 'Mover', loc=(0, 0, 0))",
        "sun = light('sun', 'Sun', 2.0)",
        "key(box, 1, location=(0, 0, 0), interp='LINEAR')",
        "key(box, 25, location=(4, 0, 2), interp='LINEAR')",
        "key(sun, 1, energy=2.0, interp='LINEAR')",
        "key(sun, 25, energy=5.0, interp='LINEAR')",
        "bpy.context.scene.frame_set(13)",
    ])
    result = cli("snapshot", "out/anim.json")
    text = text_of("out/anim.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    mover = data.get("objects", {}).get("Mover", {})
    curves_out = mover.get("animation") or []
    x_curve = next((item for item in curves_out if item.get("path") == "location" and
                    item.get("index") == 0), {})
    keys = x_curve.get("keys") or []
    sun = data.get("objects", {}).get("Sun", {})
    energy = next((item for item in (sun.get("data_animation") or [])
                   if item.get("path") == "energy" and item.get("index") == 0), {})
    check("keyframes: location curves indexed and sorted, key values, interpolation, light "
          "energy on data_animation",
          result[0] == 0 and [item.get("index") for item in curves_out] == [0, 1, 2] and
          [key.get("frame") for key in keys] == [1.0, 25.0] and
          [key.get("value") for key in keys] == [0.0, 4.0] and
          all(key.get("interpolation") == "LINEAR" for key in keys) and
          [(key.get("frame"), key.get("value")) for key in (energy.get("keys") or [])] ==
          [(1.0, 2.0), (25.0, 5.0)] and
          near(mover.get("location") or [], [2.0, 0.0, 1.0], 1e-4) and
          data.get("scene", {}).get("current") == 13, repr((curves_out, energy))[:500])
    again = cli("snapshot", "out/anim2.json")
    check("keyframes: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/anim2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/anim.json")
    back = cli("snapshot", "out/anim-back.json")
    check("loading keyframes: the same text, byte for byte, animation at frame 13",
          loaded[0] == 0 and back[0] == 0 and text_of("out/anim-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "scene = bpy.context.scene\nscene.frame_set(25)\n"
                 "result = [[round(v, 4) for v in bpy.data.objects['Mover'].location], "
                 "round(bpy.data.objects['Sun'].data.energy, 4)]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded animation plays: at frame 25 the cube is at 4,0,2 and the sun at 5",
          values == [[4.0, 0.0, 2.0], 5.0], show(result))

    # --- Modifier parameters: Subsurf, Bevel, Mirror, Array, Solidify, Weld, Triangulate ---
    build([
        "pbr('A', '#88ccff')",
        "box = add('cube', 'A', 'Box')",
        "root = bpy.data.objects.new('MirrorTarget', None)",
        "bpy.context.scene.collection.objects.link(root)",
        "root.location = (5, 0, 0)",
        "sub = box.modifiers.new('Sub', 'SUBSURF')",
        "sub.levels = 2",
        "sub.render_levels = 3",
        "bev = box.modifiers.new('Bevel', 'BEVEL')",
        "bev.width = 0.05",
        "bev.segments = 2",
        "bev.profile = 0.7",
        "bev.limit_method = 'ANGLE'",
        "bev.angle_limit = 0.5",
        "bev.use_clamp_overlap = True",
        "mir = box.modifiers.new('Mirror', 'MIRROR')",
        "mir.use_axis[1] = True",
        "mir.mirror_object = root",
        "mir.merge_threshold = 0.01",
        "arr = box.modifiers.new('Array', 'ARRAY')",
        "arr.count = 3",
        "arr.use_relative_offset = True",
        "arr.relative_offset_displace = (1.5, 0.0, 0.0)",
        "sol = box.modifiers.new('Solidify', 'SOLIDIFY')",
        "sol.thickness = 0.02",
        "sol.offset = -1.0",
        "sol.use_rim = True",
        "weld = box.modifiers.new('Weld', 'WELD')",
        "weld.merge_threshold = 0.001",
        "tri = box.modifiers.new('Tri', 'TRIANGULATE')",
        "tri.quad_method = 'FIXED'",
    ])
    result = cli("snapshot", "out/mods.json")
    text = text_of("out/mods.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    mods = {mod.get("name"): mod.get("params", {}) for mod in
            data.get("objects", {}).get("Box", {}).get("modifiers", [])}
    check("modifier parameters: Subsurf, Bevel, Mirror, Array, Solidify, Weld, Triangulate",
          result[0] == 0 and mods.get("Sub", {}).get("levels") == 2 and
          mods.get("Sub", {}).get("render_levels") == 3 and
          mods.get("Bevel", {}).get("width") == 0.05 and
          mods.get("Bevel", {}).get("segments") == 2 and
          mods.get("Bevel", {}).get("profile") == 0.7 and
          mods.get("Bevel", {}).get("limit_method") == "ANGLE" and
          mods.get("Bevel", {}).get("angle_limit") == 0.5 and
          mods.get("Mirror", {}).get("use_axis") == [True, True, False] and
          mods.get("Mirror", {}).get("mirror_object") == "MirrorTarget" and
          mods.get("Mirror", {}).get("merge_threshold") == 0.01 and
          mods.get("Array", {}).get("count") == 3 and
          mods.get("Array", {}).get("relative_offset_displace") == [1.5, 0.0, 0.0] and
          mods.get("Solidify", {}).get("thickness") == 0.02 and
          mods.get("Solidify", {}).get("offset") == -1.0 and
          mods.get("Solidify", {}).get("use_rim") is True and
          mods.get("Weld", {}).get("merge_threshold") == 0.001 and
          mods.get("Tri", {}).get("quad_method") == "FIXED", repr(mods)[:600])
    again = cli("snapshot", "out/mods2.json")
    check("modifier parameters: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/mods2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/mods.json")
    back = cli("snapshot", "out/mods-back.json")
    check("loading modifier parameters: the same text, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/mods-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "mods = bpy.data.objects['Box'].modifiers\n"
                 "result = [mods['Sub'].levels, mods['Sub'].render_levels, "
                 "round(mods['Bevel'].width, 6), mods['Bevel'].limit_method, "
                 "round(mods['Bevel'].angle_limit, 6), "
                 "mods['Mirror'].mirror_object.name, list(mods['Mirror'].use_axis), "
                 "round(mods['Mirror'].merge_threshold, 6), "
                 "round(mods['Array'].relative_offset_displace[0], 6), mods['Array'].count, "
                 "round(mods['Solidify'].thickness, 6), round(mods['Weld'].merge_threshold, 6), "
                 "mods['Tri'].quad_method]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded modifiers have their parameters and the mirror target",
          values == [2, 3, 0.05, "ANGLE", 0.5, "MirrorTarget", [True, True, False], 0.01,
                     1.5, 3, 0.02, 0.001, "FIXED"], show(result))

    # --- Shape keys: reference, relative keys, deltas, settings, keyframes ---
    build([
        "pbr('Skin', '#d8a878')",
        "box = add('cube', 'Skin', 'Face')",
        "box.shape_key_add(name='Basis', from_mix=False)",
        "smile = box.shape_key_add(name='Smile', from_mix=False)",
        "smile.value = 0.25",
        "smile.slider_min = -1.0",
        "smile.slider_max = 2.0",
        "grp = box.vertex_groups.new(name='Mouth')",
        "grp.add([0, 1, 2], 1.0, 'REPLACE')",
        "smile.vertex_group = 'Mouth'",
        "for point in smile.data:",
        "    point.co = (point.co.x + 0.05, point.co.y, point.co.z + 0.01)",
        "wink = box.shape_key_add(name='Wink', from_mix=False)",
        "wink.relative_key = smile",
        "wink.data[0].co = (wink.data[0].co.x, wink.data[0].co.y + 0.2, wink.data[0].co.z)",
        "smile.value = 0.0",
        "smile.keyframe_insert('value', frame=1)",
        "smile.value = 1.0",
        "smile.keyframe_insert('value', frame=12)",
        "bpy.context.scene.frame_set(6)",
    ])
    result = cli("snapshot", "out/shape.json")
    text = text_of("out/shape.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    face = data.get("meshes", {}).get("Face", {})
    sk = face.get("shape_keys") or {}
    sk_keys = sk.get("keys") or {}
    smash = sk_keys.get("Smile", {})
    wink = sk_keys.get("Wink", {})
    sk_anim = sk.get("animation") or []
    smile_curve = next((item for item in sk_anim
                        if item.get("path") == 'key_blocks["Smile"].value'), {})
    smile_keys = smile_curve.get("keys") or []
    check("shape keys: reference, relative keys sorted, value/range/group, deltas and keyframes",
          result[0] == 0 and sk.get("reference") == "Basis" and
          list(sk_keys) == ["Basis", "Smile", "Wink"] and
          sk.get("use_relative") is True and
          smash.get("slider_min") == -1.0 and smash.get("slider_max") == 2.0 and
          smash.get("vertex_group") == "Mouth" and
          smash.get("relative_key") == "Basis" and
          len(smash.get("deltas", [])) == 8 and
          all(near(delta, [0.05, 0.0, 0.01]) for delta in smash.get("deltas", [])) and
          len(wink.get("deltas", [])) == 8 and
          sum(1 for delta in wink.get("deltas", []) if not near(delta, [0, 0, 0])) == 1 and
          any(near(delta, [0.0, 0.2, 0.0]) for delta in wink.get("deltas", [])) and
          wink.get("relative_key") == "Smile" and
          0.0 < float(smash.get("value", -1.0)) < 1.0 and
          [key.get("frame") for key in smile_keys] == [1.0, 12.0] and
          [key.get("value") for key in smile_keys] == [0.0, 1.0] and
          all(key.get("interpolation") in ("LINEAR", "BEZIER") for key in smile_keys),
          repr(sk)[:700])
    again = cli("snapshot", "out/shape2.json")
    check("shape keys: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/shape2.json") == text, show(again))
    short = cli("snapshot", "out/shape-short.json", "--no-geometry")
    short_data = json.loads(text_of("out/shape-short.json")) if short[0] == 0 else {}
    short_sk = short_data.get("meshes", {}).get("Face", {}).get("shape_keys", {})
    short_smile = short_sk.get("keys", {}).get("Smile", {})
    check("--no-geometry: shape key deltas left out, delta_sha256 stays",
          short[0] == 0 and "deltas" not in short_smile and
          short_smile.get("delta_sha256") == smash.get("delta_sha256") and
          len(short_smile.get("delta_sha256", "")) == 64 and
          short_smile.get("vertex_group") == "Mouth",
          show(short))
    loaded = cli("snapshot", "--load", "out/shape.json")
    back = cli("snapshot", "out/shape-back.json")
    check("loading shape keys: the same text, byte for byte, key animation at frame 6",
          loaded[0] == 0 and back[0] == 0 and text_of("out/shape-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "keys = bpy.data.objects['Face'].data.shape_keys\n"
                 "bpy.context.scene.frame_set(12)\n"
                 "smile = keys.key_blocks['Smile']\n"
                 "wink = keys.key_blocks['Wink']\n"
                 "base = keys.key_blocks['Basis']\n"
                 "result = [[b.name for b in keys.key_blocks], round(smile.value, 4), "
                 "round(smile.slider_min, 4), round(smile.slider_max, 4), "
                 "smile.vertex_group, wink.relative_key.name, "
                 "round(smile.data[0].co.x - base.data[0].co.x, 4), "
                 "round(smile.data[0].co.z - base.data[0].co.z, 4), "
                 "round(wink.data[0].co.y - base.data[0].co.y, 4)]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded shape keys have names, settings, deltas and their animation plays",
          values == [["Basis", "Smile", "Wink"], 1.0, -1.0, 2.0, "Mouth", "Smile",
                     0.05, 0.01, 0.2], show(result))

    # --- Text objects: body, size, extrude, alignment, spacing, bevel, materials ---
    build([
        "pbr('Ink', '#f2e9d8')",
        "text('Hello\\nWorld', 'Ink', name='Title', loc=(0, 0, 2), size=1.3, "
        "extrude=0.08, bevel=0.01, align='CENTER')",
        "title = bpy.data.objects['Title'].data",
        "title.align_y = 'TOP'",
        "title.space_character = 1.2",
        "title.space_word = 1.5",
        "title.space_line = 1.1",
        "title.bevel_resolution = 2",
        "title.offset = 0.02",
        "title.shear = 0.1",
        "note_curve = bpy.data.curves.new('Note', 'FONT')",
        "note_curve.body = 'Note'",
        "note_curve.size = 0.5",
        "note_curve.extrude = 0.02",
        "note_curve.align_x = 'RIGHT'",
        "note_curve.materials.append(bpy.data.materials['Ink'])",
        "note = bpy.data.objects.new('Note', note_curve)",
        "bpy.context.scene.collection.objects.link(note)",
    ])
    result = cli("snapshot", "out/text.json")
    text = text_of("out/text.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    fonts = data.get("fonts") or {}
    title_font = fonts.get("Title", {})
    note_font = fonts.get("Note", {})
    check("text objects: fonts sorted, body with newline, size, extrude, align, spacing, bevel, "
          "materials, object type FONT",
          result[0] == 0 and list(fonts) == ["Note", "Title"] and
          data.get("objects", {}).get("Title", {}).get("type") == "FONT" and
          data.get("objects", {}).get("Note", {}).get("type") == "FONT" and
          title_font.get("body") == "Hello\nWorld" and
          title_font.get("size") == 1.3 and title_font.get("extrude") == 0.08 and
          title_font.get("bevel_depth") == 0.01 and
          title_font.get("bevel_resolution") == 2 and
          title_font.get("align_x") == "CENTER" and title_font.get("align_y") == "TOP" and
          title_font.get("space_character") == 1.2 and
          title_font.get("space_word") == 1.5 and
          title_font.get("space_line") == 1.1 and
          title_font.get("offset") == 0.02 and title_font.get("shear") == 0.1 and
          title_font.get("materials") == ["Ink"] and
          note_font.get("body") == "Note" and note_font.get("size") == 0.5 and
          note_font.get("extrude") == 0.02 and note_font.get("align_x") == "RIGHT" and
          note_font.get("materials") == ["Ink"],
          repr(fonts)[:700])
    again = cli("snapshot", "out/text2.json")
    check("text objects: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/text2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/text.json")
    back = cli("snapshot", "out/text-back.json")
    check("loading text objects: the same text, byte for byte, fonts in the summary",
          loaded[0] == 0 and back[0] == 0 and text_of("out/text-back.json") == text and
          loaded[1].startswith("2 objects, 0 meshes, 1 materials, 2 fonts"),
          show(loaded) + show(back))
    result = cli("run", "-c", "title = bpy.data.objects['Title'].data\n"
                 "note = bpy.data.objects['Note'].data\n"
                 "result = [bpy.data.objects['Title'].type, title.body, round(title.size, 6), "
                 "round(title.extrude, 6), round(title.bevel_depth, 6), "
                 "title.bevel_resolution, title.align_x, title.align_y, "
                 "round(title.space_character, 6), round(title.space_line, 6), "
                 "title.materials[0].name, note.body, round(note.size, 6), "
                 "note.align_x, round(note.extrude, 6)]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded text objects are FONT with body, shape settings and material",
          values == ["FONT", "Hello\nWorld", 1.3, 0.08, 0.01, 2, "CENTER", "TOP", 1.2, 1.1,
                     "Ink", "Note", 0.5, "RIGHT", 0.02], show(result))

    # --- Armatures: bones, pose, constraint, vertex groups, ARMATURE modifier, pose keys ---
    build([
        "pbr('Skin', '#d8a878')",
        "arm = bpy.data.armatures.new('RigData')",
        "rig = bpy.data.objects.new('Rig', arm)",
        "bpy.context.scene.collection.objects.link(rig)",
        "bpy.context.view_layer.objects.active = rig",
        "rig.select_set(True)",
        "bpy.ops.object.mode_set(mode='EDIT')",
        "root_bone = arm.edit_bones.new('Root')",
        "root_bone.head = (0, 0, 0)",
        "root_bone.tail = (0, 0, 1)",
        "root_bone.roll = 0.2",
        "arm_bone = arm.edit_bones.new('Arm')",
        "arm_bone.head = (0, 0, 1)",
        "arm_bone.tail = (0, 1, 1)",
        "arm_bone.roll = -0.3",
        "arm_bone.parent = root_bone",
        "arm_bone.use_connect = True",
        "arm_bone.use_deform = False",
        "bpy.ops.object.mode_set(mode='OBJECT')",
        "body = add('cube', 'Skin', 'Body')",
        "vg_root = body.vertex_groups.new(name='Root')",
        "vg_root.add([0, 1], 1.0, 'REPLACE')",
        "vg_arm = body.vertex_groups.new(name='Arm')",
        "vg_arm.add([2, 3], 0.5, 'REPLACE')",
        "mod = body.modifiers.new('Rig', 'ARMATURE')",
        "mod.object = rig",
        "mod.use_vertex_groups = True",
        "mod.use_bone_envelopes = False",
        "mod.use_deform_preserve_volume = True",
        "mod.use_multi_modifier = True",
        "mod.vertex_group = 'Root'",
        "pb_root = rig.pose.bones['Root']",
        "pb_root.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)",
        "pb_root.keyframe_insert('rotation_quaternion', frame=1)",
        "pb_root.rotation_quaternion = (0.9238795, 0.3826834, 0.0, 0.0)",
        "pb_root.keyframe_insert('rotation_quaternion', frame=13)",
        "for fc in fcurves(rig, 'pose.bones[\"Root\"].rotation_quaternion'):",
        "    for kp in fc.keyframe_points:",
        "        kp.interpolation = 'LINEAR'",
        "con = pb_root.constraints.new('COPY_ROTATION')",
        "con.name = 'Copy'",
        "con.target = rig",
        "con.subtarget = 'Arm'",
        "con.influence = 0.5",
        "pb_arm = rig.pose.bones['Arm']",
        "pb_arm.rotation_mode = 'XYZ'",
        "pb_arm.rotation_euler = (0.0, 0.4, 0.0)",
        "pb_arm.location = (0.0, 0.0, 0.0)",
        "pb_arm.keyframe_insert('location', frame=1)",
        "pb_arm.location = (0.2, 0.0, 0.0)",
        "pb_arm.keyframe_insert('location', frame=13)",
        "for fc in fcurves(rig, 'pose.bones[\"Arm\"].location'):",
        "    for kp in fc.keyframe_points:",
        "        kp.interpolation = 'LINEAR'",
        "bpy.context.scene.frame_set(7)",
    ])
    result = cli("snapshot", "out/arm.json")
    text = text_of("out/arm.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    arm_data = (data.get("armatures") or {}).get("RigData", {})
    bones = arm_data.get("bones") or {}
    root = bones.get("Root", {})
    arm_bone = bones.get("Arm", {})
    rig_info = data.get("objects", {}).get("Rig", {})
    pose = rig_info.get("pose") or {}
    root_pose = pose.get("Root") or {}
    arm_pose = pose.get("Arm") or {}
    constraints = root_pose.get("constraints") or []
    body_info = data.get("objects", {}).get("Body", {})
    groups = body_info.get("vertex_groups") or {}
    mods = {item.get("name"): item.get("params", {}) for item in
            body_info.get("modifiers", [])}
    rig_curves = rig_info.get("animation") or []
    root_quat_y = next((item for item in rig_curves
                        if item.get("path") == 'pose.bones["Root"].rotation_quaternion' and
                        item.get("index") == 1), {})
    arm_loc_x = next((item for item in rig_curves
                      if item.get("path") == 'pose.bones["Arm"].location' and
                      item.get("index") == 0), {})
    check("armature: bones sorted with head/tail/roll, parent, connect and deform flags",
          result[0] == 0 and list(bones) == ["Arm", "Root"] and
          data.get("objects", {}).get("Rig", {}).get("type") == "ARMATURE" and
          root.get("head") == [0.0, 0.0, 0.0] and root.get("tail") == [0.0, 0.0, 1.0] and
          near([root.get("roll")], [0.2], 1e-4) and root.get("parent") is None and
          root.get("use_connect") is False and root.get("use_deform") is True and
          arm_bone.get("head") == [0.0, 0.0, 1.0] and
          arm_bone.get("tail") == [0.0, 1.0, 1.0] and
          near([arm_bone.get("roll")], [-0.3], 1e-4) and
          arm_bone.get("parent") == "Root" and arm_bone.get("use_connect") is True and
          arm_bone.get("use_deform") is False, repr(bones)[:700])
    check("armature pose: transforms, rotation mode, constraints and pose animation curves",
          near(root_pose.get("rotation_quaternion") or [], [0.96194, 0.191342, 0.0, 0.0],
               2e-5) and
          root_pose.get("rotation_mode", "QUATERNION") == "QUATERNION" and
          arm_pose.get("rotation_mode") == "XYZ" and
          near(arm_pose.get("rotation_euler") or [], [0.0, 0.4, 0.0], 2e-5) and
          near(arm_pose.get("location") or [], [0.1, 0.0, 0.0], 2e-5) and
          len(constraints) == 1 and constraints[0].get("name") == "Copy" and
          constraints[0].get("type") == "COPY_ROTATION" and
          constraints[0].get("target") == "Rig" and
          constraints[0].get("subtarget") == "Arm" and
          constraints[0].get("influence") == 0.5 and
          [key.get("frame") for key in (root_quat_y.get("keys") or [])] == [1.0, 13.0] and
          near([key.get("value") for key in (root_quat_y.get("keys") or [])],
               [0.0, 0.382683], 2e-5) and
          all(key.get("interpolation") == "LINEAR"
              for key in (root_quat_y.get("keys") or [])) and
          [key.get("frame") for key in (arm_loc_x.get("keys") or [])] == [1.0, 13.0] and
          near([key.get("value") for key in (arm_loc_x.get("keys") or [])],
               [0.0, 0.2], 2e-5),
          repr((pose, rig_curves))[:800])
    check("armature mesh: vertex groups sorted with canonical weights and ARMATURE modifier",
          list(groups) == ["Arm", "Root"] and
          len(groups.get("Root", {}).get("weights") or []) == 2 and
          all(item[1] == 1.0 for item in
              groups.get("Root", {}).get("weights") or []) and
          len(groups.get("Arm", {}).get("weights") or []) == 2 and
          all(item[1] == 0.5 for item in groups.get("Arm", {}).get("weights") or []) and
          len(groups.get("Root", {}).get("weights_sha256", "")) == 64 and
          mods.get("Rig", {}).get("object") == "Rig" and
          mods.get("Rig", {}).get("use_vertex_groups") is True and
          mods.get("Rig", {}).get("use_bone_envelopes") is False and
          mods.get("Rig", {}).get("use_deform_preserve_volume") is True and
          mods.get("Rig", {}).get("use_multi_modifier") is True and
          mods.get("Rig", {}).get("vertex_group") == "Root",
          repr((groups, mods))[:700])
    again = cli("snapshot", "out/arm2.json")
    check("armatures: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/arm2.json") == text, show(again))
    short = cli("snapshot", "out/arm-short.json", "--no-geometry")
    short_data = json.loads(text_of("out/arm-short.json")) if short[0] == 0 else {}
    short_groups = short_data.get("objects", {}).get("Body", {}).get("vertex_groups", {})
    short_root = short_groups.get("Root", {})
    check("--no-geometry: vertex group weights left out, weights_sha256, bones and pose stay",
          short[0] == 0 and "weights" not in short_root and
          short_root.get("weights_sha256") == groups.get("Root", {}).get("weights_sha256") and
          "bones" in (short_data.get("armatures") or {}).get("RigData", {}) and
          "pose" in short_data.get("objects", {}).get("Rig", {}),
          show(short))
    loaded = cli("snapshot", "--load", "out/arm.json")
    back = cli("snapshot", "out/arm-back.json")
    check("loading armatures: the same text, byte for byte, armature in the summary",
          loaded[0] == 0 and back[0] == 0 and text_of("out/arm-back.json") == text and
          loaded[1] == "2 objects, 1 meshes, 1 materials, 1 armatures\n",
          show(loaded) + show(back))
    expected_root = [[item[0], round(item[1], 4)] for item in
                     groups.get("Root", {}).get("weights") or []]
    expected_arm = [[item[0], round(item[1], 4)] for item in
                    groups.get("Arm", {}).get("weights") or []]
    result = cli("run", "-c",
                 "rig = bpy.data.objects['Rig']\n"
                 "body = bpy.data.objects['Body']\n"
                 "mesh = body.data\n"
                 "groups = body.vertex_groups\n"
                 "def weights(group):\n"
                 "    return [[v.index, round(next(m.weight for m in v.groups "
                 "if m.group == group.index), 4)] for v in mesh.vertices "
                 "if any(m.group == group.index for m in v.groups)]\n"
                 "bpy.context.scene.frame_set(13)\n"
                 "pb_root = rig.pose.bones['Root']\n"
                 "pb_arm = rig.pose.bones['Arm']\n"
                 "con = pb_root.constraints[0]\n"
                 "mod = body.modifiers['Rig']\n"
                 "result = [list(rig.data.bones['Root'].head_local), "
                 "list(rig.data.bones['Root'].tail_local), "
                 "round(bpy.types.Bone.AxisRollFromMatrix("
                 "rig.data.bones['Root'].matrix_local.to_3x3())[1], 4), "
                 "rig.data.bones['Arm'].parent.name, rig.data.bones['Arm'].use_connect, "
                 "rig.data.bones['Arm'].use_deform, "
                 "round(bpy.types.Bone.AxisRollFromMatrix("
                 "rig.data.bones['Arm'].matrix_local.to_3x3())[1], 4), "
                 "[round(v, 4) for v in pb_root.rotation_quaternion], "
                 "pb_arm.rotation_mode, round(pb_arm.rotation_euler[1], 4), "
                 "round(pb_arm.location[0], 4), [con.name, con.type, con.target.name, "
                 "con.subtarget, round(con.influence, 4)], mod.object.name, "
                 "mod.use_vertex_groups, mod.use_bone_envelopes, "
                 "mod.use_deform_preserve_volume, mod.use_multi_modifier, "
                 "mod.vertex_group, [g.name for g in groups], weights(groups['Root']), "
                 "weights(groups['Arm'])]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("the loaded armature has bones, roll, pose, constraint, modifier and weights; "
          "pose animation plays at frame 13",
          values == [[0.0, 0.0, 0.0], [0.0, 0.0, 1.0], 0.2, "Root", True, False, -0.3,
                     [0.9239, 0.3827, 0.0, 0.0], "XYZ", 0.4, 0.2,
                     ["Copy", "COPY_ROTATION", "Rig", "Arm", 0.5], "Rig", True, False,
                     True, True, "Root", ["Arm", "Root"], expected_root, expected_arm],
          show(result))

    # --- Format 1 snapshots still load ---
    fixture = {
        "format": "blender-ai-first snapshot 1",
        "scene": {"frames": [1, 10], "current": 1, "fps": 24.0, "camera": None},
        "render": {"engine": None, "resolution": [320, 180], "percentage": 100,
                   "film_transparent": False, "view": {}},
        "world": None,
        "materials": {"Old": {"shader": "emission", "color": [1.0, 0.0, 0.0, 1.0],
                              "strength": 1.5, "nodes": [], "images": []}},
        "meshes": {"Tri": {"materials": ["Old"], "vertex_count": 3, "face_count": 1,
                           "geometry_sha256": "0" * 64, "material_indices": [],
                           "smooth": [],
                           "vertices": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
                           "faces": [[0, 1, 2]]}},
        "lights": {},
        "cameras": {},
        "objects": {"TriOb": {"type": "MESH", "data": "Tri",
                              "location": [2.0, 3.0, 4.0], "rotation_mode": "XYZ",
                              "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
                              "parent": None, "parent_inverse": None, "collections": [],
                              "hide_render": False, "hide_viewport": False,
                              "modifiers": []}},
    }
    with open("out/format1.json", "w", encoding="utf-8") as fh:
        json.dump(fixture, fh)
    loaded = cli("snapshot", "--load", "out/format1.json")
    exported = cli("snapshot", "out/from-format1.json")
    after = json.loads(text_of("out/from-format1.json")) if exported[0] == 0 else {}
    old = after.get("objects", {}).get("TriOb", {})
    old_mat = after.get("materials", {}).get("Old", {})
    check("a format 1 snapshot still loads and writes format 2",
          loaded[0] == 0 and loaded[1] == "1 objects, 1 meshes, 1 materials\n" and
          exported[0] == 0 and after.get("format") == "blender-ai-first snapshot 2" and
          old.get("location") == [2.0, 3.0, 4.0] and
          old_mat.get("shader") == "emission" and old_mat.get("strength") == 1.5 and
          after.get("scene", {}).get("frames") == [1, 10] and
          len(after.get("meshes", {}).get("Tri", {}).get("vertices", [])) == 3,
          show(loaded) + show(exported))


def test_format2_nodes_drivers(directory):
    # --- More modifiers: BOOLEAN, DISPLACE, CAST, DECIMATE, REMESH, SIMPLE_DEFORM ---
    build([
        "pbr('A', '#88ccff')",
        "box = add('cube', 'A', 'Box')",
        "target = add('cube', 'A', 'Target', loc=(3, 0, 0))",
        "bm = box.modifiers.new('Bool', 'BOOLEAN')",
        "bm.operation = 'DIFFERENCE'",
        "bm.object = target",
        "bm.solver = 'EXACT'",
        "bm.use_hole_tolerant = True",
        "bm.double_threshold = 0.001",
        "dm = box.modifiers.new('Disp', 'DISPLACE')",
        "dm.strength = 0.5",
        "dm.mid_level = 0.25",
        "dm.direction = 'Z'",
        "dm.space = 'LOCAL'",
        "cm = box.modifiers.new('Cast', 'CAST')",
        "cm.cast_type = 'SPHERE'",
        "cm.factor = 0.7",
        "cm.radius = 1.2",
        "cm.size = 2.0",
        "cm.use_x = True",
        "cm.use_y = False",
        "cm.use_z = True",
        "cm.object = target",
        "dec = box.modifiers.new('Dec', 'DECIMATE')",
        "dec.decimate_type = 'COLLAPSE'",
        "dec.ratio = 0.3",
        "dec.iterations = 2",
        "dec.use_symmetry = True",
        "dec.symmetry_axis = 'X'",
        "dec.angle_limit = 0.5",
        "rem = box.modifiers.new('Rem', 'REMESH')",
        "rem.mode = 'SMOOTH'",
        "rem.octree_depth = 4",
        "rem.scale = 0.9",
        "rem.threshold = 0.3",
        "rem.use_remove_disconnected = True",
        "rem.use_smooth_shade = True",
        "sd = box.modifiers.new('Simple', 'SIMPLE_DEFORM')",
        "sd.deform_method = 'BEND'",
        "sd.deform_axis = 'Z'",
        "sd.angle = 0.5",
        "sd.factor = 0.25",
        "sd.limits = [0.0, 1.0]",
        "sd.origin = target",
        "sd.lock_x = True",
    ])
    result = cli("snapshot", "out/moremods.json")
    text = text_of("out/moremods.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    mods = {mod.get("name"): mod.get("params", {}) for mod in
            data.get("objects", {}).get("Box", {}).get("modifiers", [])}
    check("more modifiers: export params",
          result[0] == 0 and mods.get("Bool", {}).get("operation") == "DIFFERENCE" and
          mods.get("Bool", {}).get("solver") == "EXACT" and
          mods.get("Bool", {}).get("use_hole_tolerant") is True and
          mods.get("Disp", {}).get("strength") == 0.5 and
          mods.get("Disp", {}).get("mid_level") == 0.25 and
          mods.get("Disp", {}).get("direction") == "Z" and
          mods.get("Cast", {}).get("cast_type") == "SPHERE" and
          mods.get("Cast", {}).get("factor") == 0.7 and
          mods.get("Cast", {}).get("object") == "Target" and
          mods.get("Dec", {}).get("decimate_type") == "COLLAPSE" and
          mods.get("Dec", {}).get("ratio") == 0.3 and
          mods.get("Rem", {}).get("mode") == "SMOOTH" and
          mods.get("Rem", {}).get("octree_depth") == 4 and
          mods.get("Simple", {}).get("deform_method") == "BEND" and
          mods.get("Simple", {}).get("origin") == "Target", repr(mods)[:500])
    again = cli("snapshot", "out/moremods2.json")
    check("more modifiers: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/moremods2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/moremods.json")
    back = cli("snapshot", "out/moremods-back.json")
    check("more modifiers: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/moremods-back.json") == text,
          show(loaded) + show(back))

    # --- Material node graph, socket animation, material driver ---
    build([
        "pbr('Paint', '#cc3344')",
        "box = add('cube', 'Paint', 'Box')",
        "mat = bpy.data.materials['Paint']",
        "tree = mat.node_tree",
        "ramp = tree.nodes.new('ShaderNodeValToRGB')",
        "ramp.location = (-200, 0)",
        "mix = tree.nodes.new('ShaderNodeMixRGB')",
        "mix.location = (-100, 0)",
        "bsdf = tree.nodes['Principled BSDF']",
        "tree.links.new(ramp.outputs['Color'], mix.inputs['Color1'])",
        "tree.links.new(mix.outputs['Color'], bsdf.inputs['Base Color'])",
        "ramp.color_ramp.elements[1].color = (0, 1, 0, 1)",
        "mix.inputs['Fac'].default_value = 0.35",
        "bsdf.inputs['Roughness'].default_value = 0.1",
        "tree.keyframe_insert(data_path='nodes[\"Principled BSDF\"].inputs[2].default_value', frame=1)",
        "fc = mat.driver_add('diffuse_color', 0)",
        "fc.driver.expression = '0.5'",
    ])
    result = cli("snapshot", "out/nodes.json")
    text = text_of("out/nodes.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    mat_info = data.get("materials", {}).get("Paint", {})
    graph = mat_info.get("node_graph") or {}
    nodes = graph.get("nodes") or []
    links = graph.get("links") or []
    mix_node = next((n for n in nodes if "Mix" in n.get("name", "")), {})
    check("material node graph: nodes, links and socket values",
          result[0] == 0 and len(nodes) >= 4 and len(links) == 3 and
          0.35 in (mix_node.get("inputs", {}) or {}).values() and
          mat_info.get("node_tree_animation") and
          mat_info.get("drivers"), repr(graph)[:400])
    again = cli("snapshot", "out/nodes2.json")
    check("material node graph: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/nodes2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/nodes.json")
    back = cli("snapshot", "out/nodes-back.json")
    check("material node graph: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/nodes-back.json") == text,
          show(loaded) + show(back))

    # --- Constraints, drivers and shape key drivers ---
    build([
        "pbr('A', '#88ccff')",
        "box = add('cube', 'A', 'Box')",
        "target = add('cube', 'A', 'Target', loc=(3, 0, 0))",
        "con = box.constraints.new('COPY_LOCATION')",
        "con.name = 'CopyLoc'",
        "con.target = target",
        "con.use_offset = True",
        "con.target_space = 'WORLD'",
        "con.owner_space = 'LOCAL'",
        "con.head_tail = 0.5",
        "fc = box.driver_add('constraints[\"CopyLoc\"].influence')",
        "fc.driver.expression = '0.75'",
        "box.shape_key_add(name='Basis', from_mix=False)",
        "smile = box.shape_key_add(name='Smile', from_mix=False)",
        "skfc = smile.driver_add('value')",
        "skfc.driver.expression = '0.5'",
    ])
    result = cli("snapshot", "out/drivers.json")
    text = text_of("out/drivers.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    box_info = data.get("objects", {}).get("Box", {})
    cons = box_info.get("constraints") or []
    drivers = box_info.get("drivers") or []
    # shape key drivers are stored under the mesh's shape_keys.animation? Actually _snap_drivers(keys) stores under shape_keys["drivers"].
    check("constraints and drivers: export",
          result[0] == 0 and cons and cons[0].get("use_offset") is True and
          cons[0].get("target") == "Target" and cons[0].get("target_space") == "WORLD" and
          cons[0].get("head_tail") == 0.5 and
          drivers and drivers[0].get("expression") == "0.75", repr(cons)[:300])
    again = cli("snapshot", "out/drivers2.json")
    check("constraints and drivers: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/drivers2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/drivers.json")
    back = cli("snapshot", "out/drivers-back.json")
    check("constraints and drivers: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/drivers-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "box = bpy.data.objects['Box']\n"
                 "con = box.constraints['CopyLoc']\n"
                 "result = [con.use_offset, con.target.name, con.target_space, con.head_tail, "
                 "box.animation_data.drivers[0].driver.expression, "
                 "[sk.name for sk in box.data.shape_keys.key_blocks], "
                 "box.data.shape_keys.key_blocks['Smile'].driver_add('value') is not None]")
    # the last driver_add would create a duplicate; instead query animation_data of the Key
    result = cli("run", "-c", "box = bpy.data.objects['Box']\n"
                 "key = box.data.shape_keys\n"
                 "result = [box.constraints['CopyLoc'].use_offset, "
                 "box.constraints['CopyLoc'].target.name, "
                 "box.constraints['CopyLoc'].target_space, "
                 "box.constraints['CopyLoc'].head_tail, "
                 "[d.driver.expression for d in box.animation_data.drivers], "
                 "[d.driver.expression for d in key.animation_data.drivers]]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("constraints and drivers: loaded values",
          values is not None and values[0] is True and values[1] == "Target" and
          values[2] == "WORLD" and values[3] == 0.5 and
          values[4] == ["0.75"] and values[5] == ["0.5"], show(result))


def test_format2_armature_hierarchy(directory):
    # --- Armature bone hierarchy: parent, connect, roll and head/tail survive ---
    build([
        "arm = bpy.data.armatures.new('RigData')",
        "rig = bpy.data.objects.new('Rig', arm)",
        "bpy.context.scene.collection.objects.link(rig)",
        "bpy.context.view_layer.objects.active = rig",
        "rig.select_set(True)",
        "bpy.ops.object.mode_set(mode='EDIT')",
        "root = arm.edit_bones.new('Root')",
        "root.head = (0, 0, 0)",
        "root.tail = (0, 0, 1)",
        "root.roll = 0.1",
        "mid = arm.edit_bones.new('Mid')",
        "mid.head = (0, 0, 1)",
        "mid.tail = (0, 1, 1)",
        "mid.roll = -0.2",
        "mid.parent = root",
        "mid.use_connect = True",
        "leaf = arm.edit_bones.new('Leaf')",
        "leaf.head = (0, 1, 1)",
        "leaf.tail = (0, 1, 2)",
        "leaf.roll = 0.3",
        "leaf.parent = mid",
        "bpy.ops.object.mode_set(mode='OBJECT')",
    ])
    result = cli("snapshot", "out/hier.json")
    text = text_of("out/hier.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    arm_data = (data.get("armatures") or {}).get("RigData", {})
    bones = arm_data.get("bones") or {}
    check("armature hierarchy: export parents, connect and roll",
          result[0] == 0 and
          bones.get("Root", {}).get("parent") is None and
          bones.get("Mid", {}).get("parent") == "Root" and
          bones.get("Leaf", {}).get("parent") == "Mid" and
          bones.get("Mid", {}).get("use_connect") is True and
          bones.get("Root", {}).get("roll") == 0.1 and
          bones.get("Leaf", {}).get("roll") == 0.3, repr(bones)[:400])
    again = cli("snapshot", "out/hier2.json")
    check("armature hierarchy: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/hier2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/hier.json")
    back = cli("snapshot", "out/hier-back.json")
    check("armature hierarchy: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/hier-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "arm = bpy.data.armatures['RigData']\n"
                 "result = sorted([[b.name, b.parent.name if b.parent else None] "
                 "for b in arm.bones])")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("armature hierarchy: loaded parents",
          values == [["Leaf", "Mid"], ["Mid", "Root"], ["Root", None]], show(result))


def test_format2_compat(directory):
    # --- Compatibility smoke test: node graph and constraint round trip on this Blender ---
    build([
        "pbr('Compat', '#4488cc')",
        "box = add('cube', 'Compat', 'Box')",
        "target = add('cube', 'Compat', 'Target', loc=(2, 0, 0))",
        "mat = bpy.data.materials['Compat']",
        "tree = mat.node_tree",
        "mix = tree.nodes.new('ShaderNodeMixRGB')",
        "bsdf = tree.nodes['Principled BSDF']",
        "tree.links.new(mix.outputs['Color'], bsdf.inputs['Base Color'])",
        "mix.inputs[0].default_value = 0.25 if len(mix.inputs) else 0.0",
        "con = box.constraints.new('COPY_LOCATION')",
        "con.name = 'CompatCon'",
        "con.target = target",
    ])
    result = cli("snapshot", "out/compat.json")
    text = text_of("out/compat.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    check("compat: export works on this Blender",
          result[0] == 0 and "Compat" in (data.get("materials") or {}), show(result))
    loaded = cli("snapshot", "--load", "out/compat.json")
    back = cli("snapshot", "out/compat-back.json")
    check("compat: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/compat-back.json") == text,
          show(loaded) + show(back))


def test_format2_armature_pose(directory):
    # --- Armature pose smoke test: bone transforms and a pose constraint (IK) ---
    build([
        "arm = bpy.data.armatures.new('PoseRig')",
        "rig = bpy.data.objects.new('Rig', arm)",
        "bpy.context.scene.collection.objects.link(rig)",
        "bpy.context.view_layer.objects.active = rig",
        "rig.select_set(True)",
        "bpy.ops.object.mode_set(mode='EDIT')",
        "root = arm.edit_bones.new('Root')",
        "root.head = (0, 0, 0)",
        "root.tail = (0, 0, 1)",
        "tip = arm.edit_bones.new('Tip')",
        "tip.head = (0, 0, 1)",
        "tip.tail = (0, 0, 2)",
        "tip.parent = root",
        "bpy.ops.object.mode_set(mode='OBJECT')",
        "iktarget = bpy.data.objects.new('IKTarget', None)",
        "bpy.context.scene.collection.objects.link(iktarget)",
        "iktarget.location = (0.3, 0.4, 1.0)",
        "pb = rig.pose.bones['Tip']",
        "pb.rotation_mode = 'XYZ'",
        "pb.location = (0.0, 0.0, 0.1)",
        "pb.rotation_euler = (0.1, 0.2, 0.3)",
        "con = pb.constraints.new('IK')",
        "con.name = 'IKCon'",
        "con.target = iktarget",
        "con.chain_count = 1",
    ])
    result = cli("snapshot", "out/pose.json")
    text = text_of("out/pose.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    check("armature pose: export works on this Blender",
          result[0] == 0 and "PoseRig" in (data.get("armatures") or {}), show(result))
    loaded = cli("snapshot", "--load", "out/pose.json")
    back = cli("snapshot", "out/pose-back.json")
    check("armature pose: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/pose-back.json") == text,
          show(loaded) + show(back))


def test_format2_object_parent(directory):
    # --- Object parenting: parent link and parent_inverse round trip ---
    build([
        "pbr('A', '#ffffff')",
        "parent = add('cube', 'A', 'Parent', loc=(1, 2, 3))",
        "child = add('cube', 'A', 'Child', loc=(0, 0, 0))",
        "child.parent = parent",
    ])
    result = cli("snapshot", "out/parent.json")
    text = text_of("out/parent.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    child_info = data.get("objects", {}).get("Child", {})
    check("object parent: export stores parent name",
          result[0] == 0 and child_info.get("parent") == "Parent", show(result))
    again = cli("snapshot", "out/parent2.json")
    check("object parent: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/parent2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/parent.json")
    back = cli("snapshot", "out/parent-back.json")
    check("object parent: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/parent-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "child = bpy.data.objects['Child']\n"
                 "result = child.parent.name if child.parent else None")
    value = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("object parent: loaded child keeps its parent",
          value == "Parent", show(result))


def test_format2_object_quaternion(directory):
    # --- Object quaternion rotation mode round trip ---
    build([
        "pbr('A', '#ffffff')",
        "box = add('cube', 'A', 'Spinner')",
        "box.rotation_mode = 'QUATERNION'",
        "box.rotation_quaternion = (0.9238795, 0.3826834, 0.0, 0.0)",
    ])
    result = cli("snapshot", "out/quat.json")
    text = text_of("out/quat.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    spinner = data.get("objects", {}).get("Spinner", {})
    check("object quaternion: export stores mode and quaternion",
          result[0] == 0 and spinner.get("rotation_mode") == "QUATERNION" and
          len(spinner.get("rotation_quaternion") or []) == 4,
          repr(spinner)[:300])
    again = cli("snapshot", "out/quat2.json")
    check("object quaternion: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/quat2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/quat.json")
    back = cli("snapshot", "out/quat-back.json")
    check("object quaternion: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/quat-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "box = bpy.data.objects['Spinner']\n"
                 "result = [box.rotation_mode, round(box.rotation_quaternion[0], 6), "
                 "round(box.rotation_quaternion[1], 6)]")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("object quaternion: loaded mode and quaternion",
          values == ["QUATERNION", 0.92388, 0.382683], show(result))


def test_format2_collection_membership(directory):
    # --- Named collection membership round trip ---
    build([
        "pbr('A', '#ffffff')",
        "props = bpy.data.collections.new('Props')",
        "bpy.context.scene.collection.children.link(props)",
        "box = add('cube', 'A', 'Crate')",
        "for coll in list(box.users_collection):",
        "    coll.objects.unlink(box)",
        "props.objects.link(box)",
    ])
    result = cli("snapshot", "out/coll.json")
    text = text_of("out/coll.json") if result[0] == 0 else ""
    data = json.loads(text) if text else {}
    crate = data.get("objects", {}).get("Crate", {})
    check("collection: export stores named collection membership",
          result[0] == 0 and crate.get("collections") == ["Props"],
          repr(crate)[:300])
    again = cli("snapshot", "out/coll2.json")
    check("collection: the same scene gives the same bytes",
          again[0] == 0 and text_of("out/coll2.json") == text, show(again))
    loaded = cli("snapshot", "--load", "out/coll.json")
    back = cli("snapshot", "out/coll-back.json")
    check("collection: round trip, byte for byte",
          loaded[0] == 0 and back[0] == 0 and text_of("out/coll-back.json") == text,
          show(loaded) + show(back))
    result = cli("run", "-c", "box = bpy.data.objects['Crate']\n"
                 "result = sorted(coll.name for coll in box.users_collection)")
    values = json.loads(result[1]) if result[0] == 0 and result[1].strip() else None
    check("collection: loaded object is in the named collection",
          values == ["Props"], show(result))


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
            for test in (test_snapshot, test_format2, test_format2_nodes_drivers,
                         test_format2_armature_hierarchy, test_format2_compat,
                         test_format2_armature_pose, test_format2_object_parent,
                         test_format2_object_quaternion, test_format2_collection_membership):
                try:
                    test(directory)
                except (RuntimeError, OSError, ValueError, KeyError, TypeError) as ex:
                    check(test.__name__ + " got its answers", False, repr(ex))
            check("Blender still answers after all of it", cli("ping")[0] == 0)
        finally:
            os.chdir(here)
            if not harness.stop(process):
                check("Blender quits", False)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
