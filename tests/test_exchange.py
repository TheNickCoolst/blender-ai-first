"""Tests for wave 39, exchange: export reads back bones and the shape over the frames (glTF,
FBX, USD, Alembic with a rig), FBX takes, export --for unity unreal godot print, printable() of
good and broken meshes, library() of a folder of .blend files, models, texture sets and HDRIs.

    python3 tests/test_exchange.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Judged by the lines the commands and helpers return and by what is left in the scene.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402

# A column of 10 rings bound to two bones; the upper one bends 60 degrees over 24 frames.
RIG = '''
import bmesh
col = add("cylinder", pbr("Skin", "#c08060"), "Column", loc=(0, 0, 1), scale=(0.2, 0.2, 1))
bm = bmesh.new()
bm.from_mesh(col.data)
edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.5]
bmesh.ops.subdivide_edges(bm, edges=edges, cuts=8, use_grid_fill=True)
bm.to_mesh(col.data)
bm.free()
arm = rig(col, [("Low", (0, 0, 0), (0, 0, 1)), ("Up", (0, 0, 1), (0, 0, 2), "Low")])
pose(arm, "Up", frame=1, rot=(0, 0, 0))
pose(arm, "Up", frame=24, rot=(60, 0, 0))
'''

LEFT = 'result = [len(bpy.data.objects), len(bpy.data.actions), len(bpy.data.armatures), ' \
    'len(bpy.data.meshes), len(bpy.data.materials)]'


def test_roundtrip_rig():
    new_scene(24)
    get(RIG)
    for ending in ("glb", "fbx", "usdc", "abc"):
        code, text = cli("export", "out/rig." + ending)
        check("export out/rig.{:s}: bones and motion read back, the shape at 3 frames".format(
            ending), code == 0 and text.startswith(
                "out/rig.{:s}: 1 meshes, 320 points, 1 materials, 2 bones, moves; read back "
                "the same, the shape too at frames 1, 12, 24".format(ending)), text.strip())
    code, text = cli("export", "out/rig.obj")
    check("obj: the shape where it was written, no bones or motion, said",
          code == 0 and "read back the same (obj keeps no bones or motion)" in text,
          text.strip())
    found = get(LEFT)
    check("reading back leaves nothing: 2 objects, 1 action, 1 armature, 1 mesh, 1 material",
          found == [2, 1, 1, 1, 1], str(found))
    found = get('scene = bpy.context.scene\nresult = [scene.frame_start, scene.frame_end, '
                'scene.frame_current, scene.render.fps]')
    check("the scene's frames and rate as they were", found == [1, 24, 1, 24], str(found))


def test_takes():
    # An old action that fits the rig, as a step run again leaves one.
    get('arm = bpy.data.objects["Column Rig"]\nold = arm.animation_data.action.copy()\n'
        'old.name = "Old Bend"\nold.use_fake_user = True')
    code, text = cli("export", "out/takes.fbx")
    check("FBX: an old action goes along as a take, said; the one played is compared",
          code == 0 and "read back the same, the shape too" in text and
          "more actions went along as takes" in text, text.strip())


def test_motion_lost():
    new_scene(24)
    get('box = add("cube", pbr("Box", "#808080"), "Box", loc=(0, 0, 1))\n'
        'mod = box.modifiers.new("Twist", "SIMPLE_DEFORM")\nmod.deform_method = "TWIST"\n'
        'mod.angle = 0\nmod.keyframe_insert("angle", frame=1)\n'
        'mod.angle = math.radians(90)\nmod.keyframe_insert("angle", frame=24)')
    code, text = cli("export", "out/twist.glb")
    check("a motion the format does not keep (a keyed modifier in glTF): off, named, check it",
          code == 0 and "the shape is off by" in text and
          "the motion did not come back as it was: check it" in text, text.strip())


def test_engines():
    new_scene()
    get('box = add("cube", pbr("Crate", "#808080"), "Crate", loc=(0, 0, 1), scale=(2, 2, 2))\n'
        'im = bpy.data.images.new("Planks", 300, 200)\n'
        'mat = bpy.data.materials["Crate"]\n'
        'node = _aif["_nodes"](mat).nodes.new("ShaderNodeTexImage")\nnode.image = im\n'
        'box.data.uv_layers.remove(box.data.uv_layers[0])')
    code, text = cli("export", "out/crate.fbx", "--for", "unity")
    found = [line.split(":")[0] for line in text.splitlines()[1:]]
    check("--for unity: read back, then scale, no-uv, texture-size to fix",
          code == 0 and "read back the same" in text.splitlines()[0] and
          found == ["W scale", "E no-uv", "W texture-size"], text.strip())
    code, text = cli("export", "out/crate.glb", "--for", "unity")
    check("--for unity with .glb: unity reads .fbx, said", code == 1 and
          "unity reads .fbx, not .glb" in text, text.strip()[-120:])
    code, text = cli("export", "out/crate.glb", "--for", "godot")
    check("--for godot .glb: no texture-size line (Godot makes mip maps of any size)",
          code == 0 and "W texture-size" not in text and "W scale" in text, text.strip())
    get('op("object.transform_apply", bpy.data.objects["Crate"], scale=True)\n'
        'uv(bpy.data.objects["Crate"])\nbpy.data.images["Planks"].scale(256, 256)')
    code, text = cli("export", "out/crate.fbx", "--for", "unreal")
    check("all fixed: for unreal: nothing to fix", code == 0 and
          text.strip().endswith("for unreal: nothing to fix"), text.strip())
    code, text = cli("export", "out/crate.stl", "--for", "print")
    check("--for print: printable() of each mesh, too big at 1 unit = 1 m",
          code == 0 and "Crate: E too-big" in text, text.strip())


def test_printable():
    new_scene()
    get('m = pbr("Pla", "#d0d0d0")\nadd("cube", m, "Cube", loc=(0, 0, 0.01), size=0.02)')
    found = get('result = printable("Cube")')
    check("printable(): size, volume, grams, prints", found ==
          "Cube: 20 x 20 x 20 mm, 8.0 cm3, 10 g of PLA solid\n"
          "prints: closed, outside out, fits the bed", str(found))
    found = get('result = printable("Cube", height=300)')
    check("height= 300 mm: too big for the bed", isinstance(found, str) and
          "E too-big: 300 x 300 x 300 mm over a bed of 220 x 220 x 250 mm" in found, str(found))
    found = get('add("plane", m, "Plane", loc=(1, 0, 0), size=0.05)\n'
                'result = printable("Plane")')
    check("a plane: E holes", isinstance(found, str) and "E holes: 4 open edges" in found,
          str(found))
    found = get('add("cube", m, "Thin", loc=(2, 0, 0.01), scale=(0.03, 0.03, 0.0003))\n'
                'result = printable("Thin")')
    check("a plate 0.6 mm thick: W thin", isinstance(found, str) and "W thin" in found,
          str(found))
    found = get('add("sphere", m, "Ball", loc=(3, 0, 0.02), radius=0.02)\n'
                'result = printable("Ball")')
    check("a ball: W overhang, its lower half", isinstance(found, str) and
          "W overhang" in found and "E " not in found, str(found))
    found = get('import bmesh\nflip = add("cube", m, "Flip", loc=(5, 0, 0.01), size=0.02)\n'
                'bm = bmesh.new()\nbm.from_mesh(flip.data)\nbm.faces.ensure_lookup_table()\n'
                'bmesh.ops.reverse_faces(bm, faces=bm.faces[:2])\nbm.to_mesh(flip.data)\n'
                'bm.free()\nresult = [printable("Flip"), printable("Flip", fix=True)]')
    check("two faces turned in: E inside-out; fix=True turns them out, it prints",
          isinstance(found, list) and "E inside-out" in found[0] and
          "fixed: faces turned out" in found[1] and found[1].endswith("prints: closed, "
                                                                     "outside out, fits the bed"),
          str(found))
    found = get('holey = add("cube", m, "Holey", loc=(6, 0, 0.01), size=0.02)\n'
                'bm = bmesh.new()\nbm.from_mesh(holey.data)\nbm.faces.ensure_lookup_table()\n'
                'bmesh.ops.delete(bm, geom=[bm.faces[0]], context="FACES_ONLY")\n'
                'bm.to_mesh(holey.data)\nbm.free()\n'
                'result = [printable("Holey"), printable("Holey", fix=True)]')
    check("a face missing: E holes; fix=True fills it, 8 cm3 again",
          isinstance(found, list) and "E holes" in found[0] and "1 holes filled" in found[1] and
          "8.0 cm3" in found[1], str(found))
    found = get('two = add("cube", m, "Two", loc=(7, 0, 0.01), size=0.02)\n'
                'bm = bmesh.new()\nbm.from_mesh(two.data)\n'
                'bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.5, 0.5, 0.5)))\n'
                'bm.to_mesh(two.data)\nbm.free()\nresult = printable("Two", height=40)')
    check("two cubes through each other in one mesh: W intersect, W parts",
          isinstance(found, str) and "W intersect" in found and "W parts: 2 pieces" in found,
          str(found))
    code, text = cli("run", "--quiet", "-c", 'printable(bpy.data.objects["Camera"])'
                     if get('result = "Camera" in bpy.data.objects') else
                     'printable(bpy.data.objects.new("E", None))')
    check("printable() of what is no mesh: an error", code == 1 and "takes a mesh" in text,
          text.strip()[-100:])


def test_library(home):
    new_scene()
    lib = os.path.abspath(os.path.join("out", "lib"))
    get('lib = {!r}\nos.makedirs(os.path.join(lib, "wood"), exist_ok=True)\n'
        'os.makedirs(os.path.join(lib, "models"), exist_ok=True)\n'
        'add("cube", pbr("Oak Wood", "#8a5636"), "Chair Oak", size=0.5)\n'
        'add("cube", pbr("Brushed Steel", "#a0a0a8", 0.3, 1), "Table Metal", loc=(2, 0, 0))\n'
        'bpy.data.libraries.write(os.path.join(lib, "furniture.blend"), '
        '{{bpy.data.objects["Chair Oak"], bpy.data.objects["Table Metal"]}})\n'
        '_aif["aif_export"](os.path.join(lib, "models", "garden_chair.glb"), "Chair*")\n'
        'for name in ("Wood049_2K_Color.png", "Wood049_2K_NormalGL.png", '
        '"Wood049_2K_Roughness.png", "notes.png"):\n'
        '    im = bpy.data.images.new("t", 4, 4)\n'
        '    im.filepath_raw = os.path.join(lib, "wood", name)\n'
        '    im.file_format = "PNG"\n    im.save()\n    bpy.data.images.remove(im)\n'
        'im = bpy.data.images.new("h", 8, 4, float_buffer=True)\n'
        'im.filepath_raw = os.path.join(lib, "sunset_sky.hdr")\nim.file_format = "HDR"\n'
        'im.save()\nbpy.data.images.remove(im)'.format(lib))
    found = get('result = library()')
    check("library() with no folder: says how to add one", isinstance(found, str) and
          "library(add=" in found, str(found))
    found = get('result = library(add={!r})'.format(lib))
    check("library(add=): the folder kept, what it holds", isinstance(found, str) and
          lib + ": " in found and "1 hdris" in found and "1 models" in found and
          "1 textures" in found and "2 objects" in found and "2 materials" in found, str(found))
    with open(os.path.join(home, "library.json")) as f:
        kept = json.load(f)
    check("the folder is kept in library.json of the session folder",
          kept.get("folders") == [lib], str(kept))
    found = get('result = library("chair")')
    lines = found.splitlines() if isinstance(found, str) else []
    check("library(\"chair\"): the object and the model, each as the call that brings it in, "
          "no hair (a word of another letter)", len(lines) == 2 and any(
              line.startswith("append({!r}, 'objects', 'Chair Oak')".format(
                  os.path.join(lib, "furniture.blend"))) for line in lines) and any(
              line.startswith("load({!r})".format(os.path.join(lib, "models",
                                                               "garden_chair.glb")))
              for line in lines), str(found))
    found = get('result = library("oak", kind="material")')
    check("kind=material: only materials", isinstance(found, str) and found.startswith(
        "append(") and "'materials', 'Oak Wood'" in found and "objects" not in found, str(found))
    found = get('result = library("wood texture")')
    check("a texture set by its folder's maps: texture_set(mat, start of the names)",
          isinstance(found, str) and "texture_set(mat, {!r})".format(
              os.path.join(lib, "wood", "Wood049_2K")) in found, str(found))
    found = get('result = library("sky")')
    check("an HDRI: hdri(path)", isinstance(found, str) and found.startswith(
        "hdri({!r})".format(os.path.join(lib, "sunset_sky.hdr"))), str(found))
    found = get('result = library("stel")')
    check("a slip of the keys still finds: stel is steel", isinstance(found, str) and
          "Brushed Steel" in found, str(found))
    found = get('result = library("xyzzy")')
    check("nothing found: said", isinstance(found, str) and found.startswith("nothing for"),
          str(found))
    found = get('exec(library("chair", kind="object").split("  #")[0])\n'
                'result = "Chair Oak" in bpy.context.scene.objects')
    check("a hit's line runs as it is: the chair comes in", found is True, str(found))
    code, text = cli("run", "--quiet", "-c", 'library("x", kind="sofa")')
    check("a kind there is not: an error with the kinds", code == 1 and "hdri" in text,
          text.strip()[-120:])


def test_help():
    code, text = cli("help", "exchange")
    check("help exchange: printable, library, export --for",
          code == 0 and "printable(" in text and "library(" in text and "--for" in text,
          text[:200])
    code, text = cli("help", "export")
    check("help export: --for ENGINE", code == 0 and "--for ENGINE" in text, text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        os.environ.pop("BLENDER_AI_FIRST_LIBRARY", None)
        process, _session = start(blender, directory)
        lines, reader = collect(process)
        work = os.path.join(directory, "work")
        os.makedirs(os.path.join(work, "out"))
        os.chdir(work)
        try:
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            test_roundtrip_rig()
            test_takes()
            test_motion_lost()
            test_engines()
            test_printable()
            test_library(directory)
            test_help()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
