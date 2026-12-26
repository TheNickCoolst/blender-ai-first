"""Ideas 311 to 330 (waves 54 and 55): discovery and inspection, input robustness.

    python3 tests/test_ideas_311_330.py /path/to/blender

One headless Blender drives the helpers of extensions/wave54..55.blender.py through
client.py, the way an agent does.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, plain, start, stop  # noqa: E402
import client  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
SCENE = '''
clear(1)
add("cube", pbr("Red", "#c0392b"), "Crate", loc=(2, 0, 0.5))
'''

CARD_SCENE = '''
clear(1)
pbr("Red", "#c0392b")
add("cube", "Red", "Crate", loc=(2, 3, 0.5))
box = bpy.data.objects["Crate"]
props = bpy.data.collections.new("Props")
bpy.context.scene.collection.children.link(props)
for coll in list(box.users_collection):
    coll.objects.unlink(box)
props.objects.link(box)
parent = bpy.data.objects.new("Holder", None)
bpy.context.scene.collection.objects.link(parent)
box.parent = parent
bevel = box.modifiers.new("Edge", "BEVEL")
result = card(box)
'''


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, plain(out.getvalue() + err.getvalue())


def run(code):
    exit_code, text = cli("run", "--quiet", "-c", code)
    if exit_code:
        raise RuntimeError(text)
    return text


def value(code):
    lines = [line for line in run(code).splitlines() if line.strip()]
    for line in reversed(lines):
        if line[:1] in '{"[0123456789-tfn':
            try:
                return json.loads(line)
            except ValueError:
                continue
    raise ValueError("no JSON value in %r" % "\n".join(lines[-3:])[:300])


def test_discovery(directory):
    run(NEW_FILE + "\n" + CARD_SCENE)
    data = value("result = card('Crate')")
    check("idea 311 card: type, world location, size, materials, modifiers, parent, collection",
          data["name"] == "Crate" and data["type"] == "MESH"
          and data["location"] == [2.0, 3.0, 0.5] and data["size"] == [2.0, 2.0, 2.0]
          and data["materials"] == ["Red"] and data["modifiers"] == ["BEVEL"]
          and data["parent"] == "Holder" and data["collections"] == ["Props"]
          and data["triangles"] > 0, repr(data))
    brief = value("result = card('Crate', detail=0)")
    check("idea 311 card: detail=0 keeps name, type and location only",
          sorted(brief) == ["location", "name", "type"], repr(brief))
    code, text = cli("run", "--quiet", "-c", "result = card('Missing')")
    check("idea 311 card: a name that is no object is an error",
          code != 0 and "card" in text, "%d %r" % (code, text[:120]))


CENSUS_SCENE = '''
clear(1)
add("cube", pbr("Red", "#c0392b"), "Crate", loc=(0, 0, 0.5))
add("sphere", pbr("Blue", "#2e6fd8"), "Ball", loc=(3, 0, 0.5))
light("SUN", "Sun", 3.0)
bpy.data.materials.new("UnusedM")
bpy.data.meshes.new("UnusedMesh")
result = census()
'''


def test_census(directory):
    run(NEW_FILE + "\n" + CENSUS_SCENE)
    data = value("result = census()")
    check("idea 312 census: counts objects by type and sums mesh triangles",
          data["objects"] == 3 and data["types"]["MESH"]["objects"] == 2
          and data["types"]["LIGHT"]["objects"] == 1
          and data["triangles"] == data["types"]["MESH"]["triangles"] > 0
          and data["materials"] == ["Blue", "Red"]
          and data["unused"].get("materials") == ["UnusedM"]
          and data["unused"].get("meshes") == ["UnusedMesh"], repr(data))
    only = value("result = census('LIGHT')")
    check("idea 312 census: kind limits the objects counted",
          only["objects"] == 1 and list(only["types"]) == ["LIGHT"] and only["triangles"] == 0,
          repr(only))
    code, text = cli("census")
    check("idea 312 census command: table with types, totals and unused data",
          code == 0 and "MESH" in text and "2 objects" in text and "triangles" in text
          and "unused materials: UnusedM" in text, "%d %r" % (code, text[:200]))
    code, text = cli("census", "--type", "LIGHT")
    check("idea 312 census command: --type keeps only that type",
          code == 0 and "LIGHT" in text and "MESH" not in text and "1 objects" in text,
          "%d %r" % (code, text[:200]))


LINEAGE_SCENE = '''
clear(1)
pbr("Red", "#c0392b")
add("cube", "Red", "Crate", loc=(0, 0, 0.5))
box = bpy.data.objects["Crate"]
props = bpy.data.collections.new("Props")
bpy.context.scene.collection.children.link(props)
for coll in list(box.users_collection):
    coll.objects.unlink(box)
props.objects.link(box)
holder = bpy.data.objects.new("Holder", None)
bpy.context.scene.collection.objects.link(holder)
root = bpy.data.objects.new("Root", None)
bpy.context.scene.collection.objects.link(root)
box.parent = holder
holder.parent = root
box.modifiers.new("Edge", "BEVEL")
box.modifiers.new("Copy", "ARRAY")
box.constraints.new("COPY_LOCATION").target = holder
result = lineage(box)
'''


def test_lineage(directory):
    run(NEW_FILE + "\n" + LINEAGE_SCENE)
    data = value("result = lineage('Crate')")
    check("idea 313 lineage: parent chain, collection, modifiers and constraint target",
          data["name"] == "Crate" and data["parents"] == ["Holder", "Root"]
          and data["collections"] == ["Props"]
          and [m["type"] for m in data["modifiers"]] == ["BEVEL", "ARRAY"]
          and data["constraints"] == [{"name": data["constraints"][0]["name"],
                                       "type": "COPY_LOCATION", "target": "Holder"}],
          repr(data))
    code, text = cli("run", "--quiet", "-c", "result = lineage('Holder')")
    check("idea 313 lineage: an empty parent has a chain but no modifiers",
          code == 0 and json.loads(text.strip())["parents"] == ["Root"], "%d %r" % (code, text[:120]))
    code, text = cli("run", "--quiet", "-c", "result = lineage('Missing')")
    check("idea 313 lineage: a name that is no object is an error",
          code != 0 and "lineage" in text, "%d %r" % (code, text[:120]))


MATERIAL_SCENE = '''
clear(1)
pbr("Red", "#c0392b", roughness=0.25, metallic=0.5)
flat("Glow", "#22aaff", strength=2.0)
bare = bpy.data.materials.new("NoTex")
bare.use_nodes = True
bare.use_fake_user = True
bare.node_tree.nodes.new("ShaderNodeTexImage")
result = materials_in_scene()
'''


def test_materials(directory):
    run(NEW_FILE + "\n" + MATERIAL_SCENE)
    data = value("result = materials_in_scene()")
    by_name = {row["name"]: row for row in data}
    red = by_name.get("Red", {})
    bare = by_name.get("NoTex", {})
    check("idea 314 materials_in_scene: Principled values, textures and missing images",
          [row["name"] for row in data] == sorted(by_name)
          and red.get("base_color") == [0.5271, 0.0409, 0.0242]
          and red.get("roughness") == 0.25 and red.get("metallic") == 0.5
          and red.get("users") == 0
          and len(bare.get("missing_textures", [])) == 1 and bare.get("users") == 1,
          repr(data)[:400])


def main():
    saved = {key: os.environ.get(key) for key in ("BLENDER_AI_FIRST_DIR",
                                                  "BLENDER_AI_FIRST_PORT")}
    try:
        blender = blender_path()
    except SystemExit:
        from harness import skip
        skip("ideas 311 to 330", "no Blender path and none on the PATH")
        return finish()
    if not os.path.exists(blender):
        from harness import skip
        skip("ideas 311 to 330", "no Blender at " + blender)
        return finish()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            process, _session = start(blender, directory)
            try:
                os.chdir(directory)
                try:
                    test_discovery(directory)
                    test_census(directory)
                    test_lineage(directory)
                    test_materials(directory)
                finally:
                    stop(process)
            finally:
                pass
        finally:
            for key, old in saved.items():
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
    return finish()


if __name__ == "__main__":
    sys.exit(main())
