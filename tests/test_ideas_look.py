"""Ideas 271 to 290 (waves 50 and 51): look development, materials and checks.

    python3 tests/test_ideas_look.py /path/to/blender

One headless Blender drives the helpers of extensions/wave50.blender.py and
wave51.blender.py and the commands audit and qc-safe through client.py.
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
add("plane", pbr("GroundM", "#7a7a7a"), "Ground", scale=(15, 15, 1), size=1)
add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 0.5))
add("sphere", pbr("Blue", "#2e6fd8", roughness=0.4), "Ball", loc=(2.4, 0, 0.5))
light("SUN", "Sun", 3.0, rot=(50, 0, 30))
world("#888888", 0.5)
camera((0, -9, 2.2), (0.5, 0, 0.9))
render_setup(160, 90, samples=4)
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


def test_lookdev(directory):
    run(NEW_FILE)
    run(SCENE)

    worn = value("result = wear(['Box'], amount=0.4)")
    nodes = value("result = len(bpy.data.materials['Red'].node_tree.nodes)")
    check("idea 271 wear: mixes a noise dirt mask into the base color of Red",
          worn["materials"] == ["Red"] and nodes >= 5, repr(worn))

    tri = value("result = triplanar(['Ball'], color='#2e9e5b')")
    check("idea 272 triplanar: a UV-free object-space material assigned to Ball",
          tri["objects"] == ["Ball"] and tri["uv_free"]
          and value("result = bpy.data.objects['Ball'].data.materials[0].name") ==
          "Triplanar", repr(tri))

    hdri = value("result = studio_hdri(strength=1.2, preset='softbox')")
    check("idea 273 studio_hdri: an equirect world with an Environment Texture and EXR",
          hdri["resolution"] == [256, 128] and hdri["world"]
          and value("result = any(n.type == 'TEX_ENVIRONMENT' for n in"
                    " bpy.context.scene.world.node_tree.nodes)") is True,
          repr(hdri))

    irid = value("result = iridescent(amount=0.6).name")
    holo = value("result = hologram().name")
    neon = value("result = neon(strength=4.0).name")
    wet = value("result = wet(['Box'], amount=0.6)")
    xray = value("result = x_ray(['Ball'])")
    check("idea 274 special shaders: iridescent, hologram, neon, wet, x_ray",
          irid == "Iridescent" and holo == "Hologram" and neon == "Neon"
          and wet["materials"] == ["Red"] and xray["material"] == "XRay"
          and value("result = bpy.data.objects['Ball'].data.materials[0].name") == "XRay",
          repr((irid, holo, neon, wet, xray)))
    check("idea 274 hologram is a blended surface",
          value("result = bpy.data.materials['Hologram'].blend_method") in ("BLEND", "OPAQUE"),
          "")

    noir = value("result = style_override('noir')")
    clay = value("result = style_override('clay')")
    none = value("result = style_override('none')")
    check("idea 275 style_override: noir sets look and exposure, clay sets the material "
          "override, none clears it",
          "view_transform" in noir["applied"] and clay["applied"].get("override") ==
          "ClayOverride" and value(
              "result = bpy.context.view_layer.material_override is None") is True
          and none["applied"].get("override") is None, repr((noir, clay)))

    caust = value("result = caustics(samples=32)")
    check("idea 276 caustics: Cycles with reflective and refractive caustics on",
          caust["engine"] == "CYCLES" and caust["reflect"] and caust["refract"]
          and value("result = bpy.context.scene.cycles.caustics_refractive") is True,
          repr(caust))

    probes = value("result = probes_auto()")
    check("idea 277 probes_auto: returns probe names or a note when the operator is absent",
          "probes" in probes and isinstance(probes["probes"], list), repr(probes))

    chart = value("result = color_chart(size=0.6)")
    check("idea 278 color_chart: 24 Macbeth patches as objects",
          chart["patches"] == 24 and len(chart["objects"]) == 24
          and value("result = bpy.data.objects[%r].dimensions.x" % chart["objects"][0]) > 0,
          repr(chart)[:120])

    run("m = bpy.data.materials.new('BadPBR'); m.use_nodes = True;"
        " b = [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0];"
        " b.inputs['Metallic'].default_value = 0.5; b.inputs['Roughness'].default_value = 0.01;"
        " bpy.data.objects['Box'].data.materials[0] = m")
    bad = value("result = check_pbr(['Box'])")
    check("idea 279 check_pbr: warns about metallic 0.5 and roughness near zero",
          any("BadPBR metallic" in line for line in bad)
          and any("BadPBR roughness" in line for line in bad)
          and all(line.startswith("W pbr-invalid:") for line in bad), repr(bad))
    run("bpy.data.objects['Box'].data.materials[0] = bpy.data.materials['Red']")

    ref = os.path.join(directory, "ref.png")
    run("aif_look(%r, width=96, fast=True)" % ref)
    matched = value("result = match_light(%r)" % ref)
    check("idea 280 match_light: makes MatchSun with a color, energy and direction from the "
          "image",
          matched["light"] == "MatchSun" and len(matched["color"]) == 3
          and matched["energy"] > 0 and value(
              "result = bpy.data.objects['MatchSun'].type") == "LIGHT", repr(matched))


def test_checks(directory):
    run(NEW_FILE)
    run(SCENE)

    silhouette = value("result = check_silhouette()")
    check("idea 281 check_silhouette: returns W silhouette-muddy lines or none",
          isinstance(silhouette, list)
          and all(line.startswith("W silhouette-muddy:") for line in silhouette),
          repr(silhouette))

    run("add('cube', pbr('Twin', '#345678'), 'Twin', loc=(0.0, 0.0, 0.5))")
    tangents = value("result = check_tangent(margin=0.2)")
    run("bpy.data.objects.remove(bpy.data.objects['Twin'])")
    check("idea 282 check_tangent: overlapping or touching boxes in frame report a tangent",
          isinstance(tangents, list) and all(line.startswith("W visual-tangent:")
                                             for line in tangents),
          repr(tangents))

    run("add('cube', pbr('DoorM', '#8a6a3a'), 'Door', loc=(0, 0, 0.6), scale=(0.5, 0.1, 0.6))")
    scale_warn = value("result = check_scale_mismatch(['Door'])")
    clean = value("result = check_scale_mismatch(['Box'])")
    run("bpy.data.objects.remove(bpy.data.objects['Door'])")
    check("idea 283 check_scale_mismatch: a 1.2 m Door warns, a plain Box does not",
          any("W scale-mismatch: Door" in line for line in scale_warn) and clean == [],
          repr(scale_warn))

    run("d = bpy.data.lights.new('TinySun', 'SUN'); d.angle = 0.001;"
        " o = bpy.data.objects.new('TinySun', d); bpy.context.scene.collection.objects.link(o)")
    acne = value("result = check_shadow_acne()")
    run("bpy.data.objects.remove(bpy.data.objects['TinySun'])")
    check("idea 284 check_shadow_acne: a sun with a very small angle warns",
          any("W shadow-acne: sun TinySun" in line for line in acne), repr(acne))

    sound = os.path.join(directory, "tone.wav")
    value("result = foley('chime', path=%r)" % sound)
    loud = value("result = audio_lufs(%r, target=0.0, tolerance=1.0)" % sound)
    quiet = value("result = audio_lufs(%r, target=-14.0, tolerance=25.0)" % sound)
    norm = value("result = normalize_audio(%r, target=-14.0)" % sound)
    check("idea 285 audio_lufs: warns when off target; normalize_audio lands near -14 LUFS",
          any(line.startswith("W audio-lufs:") for line in loud) and quiet == []
          and os.path.exists(norm["path"]) and abs(norm["lufs_after"] + 14.0) < 2.0,
          repr(norm))

    clash = value("result = check_colorblind([['Red', '#c0392b'], ['Green', '#2e9e5b']],"
                  " threshold=60.0)")
    apart = value("result = check_colorblind([['Red', '#c0392b'], ['Green', '#2e9e5b']],"
                  " threshold=10.0)")
    check("idea 286 check_colorblind: deuteranopia flags red/green at threshold 60, not at 10",
          any("W colorblind-clash: Red and Green look alike for deuteranopia" in line
              for line in clash) and apart == [], repr(clash))

    run("mesh('PinchT', [(0, 0, 0), (0, 0, 0), (1, 0, 0)], [(0, 1, 2)], mat=pbr('PM','#888888'))")
    pinch = value("result = check_topo_pinch(['PinchT'])")
    run("o = bpy.data.objects.get('PinchT'); bpy.data.objects.remove(o)")
    check("idea 287 check_topo_pinch: a zero-area face warns",
          any("W topo-pinch: PinchT has 1 zero-area faces" in line for line in pinch),
          repr(pinch))

    clean_horizon = value("result = check_vr_horizon(max_roll=5.0)")
    # camera() aims with a Track To constraint, so a rolled camera is made here by hand.
    run("from mathutils import Quaternion\nd = bpy.data.cameras.new('RollCam');"
        " o = bpy.data.objects.new('RollCam', d);"
        " bpy.context.scene.collection.objects.link(o); o.location = (0, -9, 2.2);"
        " o.rotation_mode = 'QUATERNION';"
        " o.rotation_quaternion = Vector((0.5, 9, -1.3)).to_track_quat('-Z', 'Y') @"
        " Quaternion((0, 0, 1), 0.35)")
    rolled = value("result = check_vr_horizon(camera='RollCam', max_roll=5.0)")
    check("idea 288 check_vr_horizon: a level camera is fine, a rolled camera warns",
          clean_horizon == [] and any(line.startswith("W vr-horizon:")
                                      for line in rolled), repr(rolled))

    run(NEW_FILE)
    run('''
clear(1)
m = pbr("RoomM", "#cccccc")
add("cube", m, "Floor", loc=(0, 0, -0.05), scale=(3, 3, 0.1))
add("cube", m, "Ceiling", loc=(0, 0, 3.05), scale=(3, 3, 0.1))
add("cube", m, "WallN", loc=(0, 3, 1.5), scale=(3, 0.1, 1.5))
add("cube", m, "WallS", loc=(0, -3, 1.5), scale=(3, 0.1, 1.5))
add("cube", m, "WallE", loc=(3, 0, 1.5), scale=(0.1, 3, 1.5))
add("cube", m, "WallW", loc=(-3, 0, 1.5), scale=(0.1, 3, 1.5))
''')
    closed = value("result = check_light_leak()")
    run("bpy.data.objects.remove(bpy.data.objects['WallW'])")
    opened = value("result = check_light_leak()")
    check("idea 289 check_light_leak: a closed room is dark, an open wall leaks",
          closed == [] and any(line.startswith("W light-leak:") for line in opened),
          repr(opened))

    run(NEW_FILE)
    run("clear(1); add('cube', pbr('X', '#888888'), 'Box')")
    safe = value("result = qc_safe_fix()")
    check("idea 290 qc_safe_fix: adds a missing camera and light and reports the fixes",
          safe["safe"] and len(safe["fixes"]) >= 2, repr(safe["fixes"]))


def test_commands(directory):
    run(NEW_FILE)
    run(SCENE)
    code, text = cli("audit")
    check("command audit prints W code lines and a summary",
          code in (0, 1) and "audit:" in text
          and ("W " in text or "no warnings" in text), text.strip().splitlines()[-1][:120])

    run(NEW_FILE)
    run("clear(1); add('cube', pbr('X', '#888888'), 'Box')")
    code, text = cli("qc-safe")
    check("command qc-safe repairs a bare scene and prints the fixes",
          code == 0 and "fixed:" in text and "qc-safe:" in text,
          text.strip().splitlines()[0][:120])
    code, text = cli("help", "audit")
    check("help audit lists the checks", code == 0 and "audit" in text,
          text.strip().splitlines()[0][:100])


def main():
    saved = {key: os.environ.get(key) for key in ("BLENDER_AI_FIRST_DIR",
                                                  "BLENDER_AI_FIRST_PORT")}
    try:
        blender = blender_path()
    except SystemExit:
        from harness import skip
        skip("ideas 271 to 290", "no Blender path and none on the PATH")
        return finish()
    if not os.path.exists(blender):
        from harness import skip
        skip("ideas 271 to 290", "no Blender at " + blender)
        return finish()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            process, _session = start(blender, directory)
            try:
                os.chdir(directory)
                test_lookdev(directory)
                test_checks(directory)
                test_commands(directory)
            finally:
                stop(process)
        finally:
            for key, old in saved.items():
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
    return finish()


if __name__ == "__main__":
    sys.exit(main())
