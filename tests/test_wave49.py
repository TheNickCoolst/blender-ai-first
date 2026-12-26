"""Headless tests for Wave 49 lookdev_pro extension pack (Ideas 261-270).

    python3 tests/test_wave49.py /path/to/blender       # or a Python with the bpy module
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
PACK = os.path.join(ROOT, "packs", "lookdev_pro")


def client(*argv, extensions=None, directory=None):
    env = dict(os.environ)
    env.pop("BLENDER_AI_FIRST_EXTENSIONS", None)
    if extensions:
        env["BLENDER_AI_FIRST_EXTENSIONS"] = os.pathsep.join(extensions)
    if directory:
        env["BLENDER_AI_FIRST_DIR"] = directory
    done = subprocess.run([sys.executable, CLIENT, *argv], capture_output=True, text=True,
                          env=env, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_wave49_in_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        environ = dict(os.environ)
        os.environ["BLENDER_AI_FIRST_EXTENSIONS"] = PACK
        try:
            process, _session = start(blender, directory)
        finally:
            os.environ.clear()
            os.environ.update(environ)
        try:
            code, out, err = client("sky-preset", "golden", "--strength", "1.2",
                                    extensions=[PACK], directory=directory)
            ok_sky = code == 0 and json.loads(out).get("mood") == "golden"
            check("sky-preset CLI configures world and sun", ok_sky, out + err)

            code, out, err = client("ies-light", "wallwasher", "--kelvin", "3200", "--name", "Wash1",
                                    extensions=[PACK], directory=directory)
            check("ies-light CLI creates profiled spot light",
                  code == 0 and "Wash1" in out, out + err)

            code, out, err = client("color-harmony", "#3a86ff", "--scheme", "triadic",
                                    extensions=[PACK], directory=directory)
            ok_harm = False
            if code == 0:
                pal = json.loads(out)
                ok_harm = isinstance(pal, list) and len(pal) == 3 and all(c.startswith("#") for c in pal)
            check("color-harmony CLI returns 3 hex colors for triadic", ok_harm, out + err)

            helpers_code = """
import bmesh
m = bpy.data.meshes.new('TestMesh')
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
bm.to_mesh(m)
bm.free()
ob = bpy.data.objects.new('LookCube', m)
bpy.context.collection.objects.link(ob)

w_mat = weathering(ob, dirt=0.4, edge_wear=0.3, moss=0.25)
ao = next(n for n in w_mat.node_tree.nodes if n.type == 'AMBIENT_OCCLUSION')
mask = ao.outputs['AO'].links[0].to_node
dirt_range = (mask.type == 'MAP_RANGE' and
              abs(mask.inputs['To Min'].default_value - 0.6) < 1e-6 and
              mask.inputs['To Max'].default_value == 1.0 and
              mask.outputs['Result'].links[0].to_socket.name == 'Factor')
lookdev_triplanar(w_mat, scale=2.0, blend=0.3)
c_info = lookdev_caustics(ob, enable=True)

def white_emission(light):
    em = next(n for n in light.node_tree.nodes if n.type == 'EMISSION')
    return tuple(em.inputs['Color'].default_value[:3]) == (1.0, 1.0, 1.0)

light_data = bpy.data.objects['Wash1'].data
tint = tuple(light_data.color)
white_ies = white_emission(light_data)
g_light = gobo('Wash1', pattern='blinds', scale=5.0, contrast=0.9)
v_mat = material_variant(w_mat, hue_shift=0.1, roughness_delta=0.05, name='LookCubeVar')
sss_mat = subsurface_preset('jade', color='#808080', name='JadeMat')
metal_mat = anisotropic_metal('#cccccc', roughness=0.2, anisotropy=0.8, brush_axis='X', name='SteelMat')
pal = color_harmony('#e63946', scheme='complementary', apply_to='LookCube')

def has_color(mat, hex_color):
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    rgba = bsdf.inputs['Base Color'].default_value
    return all(abs(a - b) < 1e-6 for a, b in zip(rgba, col(hex_color)))

result = {
    'dirt_range': dirt_range,
    'single_tint': (tint[0] > tint[2] and tuple(g_light.data.color) == tint and
                    white_ies and white_emission(g_light.data)),
    'linear_hex': (pal[0] == '#e63946' and has_color(ob.active_material, pal[0]) and
                   has_color(sss_mat, '#808080') and has_color(metal_mat, '#cccccc')),
    'weathered_nodes': len(w_mat.node_tree.nodes),
    'caustics_enabled': c_info['enabled'],
    'gobo_light': g_light.name,
    'variant': v_mat.name,
    'sss': sss_mat.name,
    'metal': metal_mat.name,
    'palette_len': len(pal),
}
"""
            code, out, err = client("run", "-c", helpers_code, extensions=[PACK], directory=directory)
            data = json.loads(out) if code == 0 else {}
            check("AO limits dirt to the requested amount", data.get("dirt_range"), out + err)
            check("IES and gobo apply the light tint once", data.get("single_tint"), out + err)
            check("hex palettes stay sRGB and shader colors are linear", data.get("linear_hex"), out + err)
            check("all 10 Wave 49 helpers run cleanly in headless Blender",
                  data.get("weathered_nodes", 0) >= 6 and data.get("caustics_enabled") is True and
                  data.get("gobo_light") == "Wash1" and data.get("variant") == "LookCubeVar" and
                  data.get("sss") == "JadeMat" and data.get("metal") == "SteelMat" and
                  data.get("palette_len") == 2, out + err)
        finally:
            stop(process)


def main():
    blender = blender_path()
    test_wave49_in_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
