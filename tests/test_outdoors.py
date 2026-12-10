"""Tests for the environment helpers: building(), road(), town(), weather(), clouds(),
terrain_mat() and landscape() (help outdoors, help nature).

    python3 tests/test_outdoors.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: the box a shape fills, closed edges, where a ray hits, how many particles
fall, what the check of the scene says.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import close, error, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402
from test_shapes import MEASURE  # noqa: E402

# Where a ray from a point along a direction hits first: [x, y, z, name, material] or None.
RAY = '''
def ray(origin, direction):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, where, _normal, index, ob, _matrix = bpy.context.scene.ray_cast(
        depsgraph, origin, direction)
    if not hit:
        return None
    shown = ob.evaluated_get(depsgraph)
    slot = shown.data.polygons[index].material_index if ob.type == 'MESH' else 0
    mats = shown.data.materials
    return [round(c, 3) for c in where] + [ob.name, mats[slot].name if len(mats) > slot and
                                            mats[slot] else None]
'''


def failed(code, needle):
    """The step fails with one line on stderr that holds `needle`: (passed, text)."""
    exit_code, text = error(code)
    last = text.strip().split("\n")[-1]
    return exit_code == 1 and needle in last, last


def test_building():
    new_scene()
    step = 'b = building(4, 10, 8, roof="flat")\n'
    found = get(MEASURE + RAY + step + '''
facts = measure("Building")
by = [p.material_index for p in b.data.polygons]
result = [facts["closed"], facts["low"], facts["high"], [m.name for m in b.data.materials],
          by.count(1), by.count(3), ray((0, -10, 4.43), (0, 1, 0)),
          ray((-1.667, -10, 4.43), (0, 1, 0)), ray((0, 0, 30), (0, 0, -1))]''')
    ok = isinstance(found, list) and len(found) == 9
    check("building: one closed mesh 10 x 8 m, 4 storeys of 3 m on the ground",
          ok and found[0] and close(found[1], [-5, -4, 0]) and close(found[2], [5, 4, 12]),
          str(found)[:400])
    check("materials wall, glass, roof, door: 47 windows (3 bays on each side, 4 floors, the "
          "door in the place of one), the door 2 faces",
          ok and found[3] == ["#d8cdb8", "Window Glass", "Roof", "Door"] and found[4] == 47 and
          found[5] == 2, str(found and found[3:6]))
    check("a window is set 0.12 m into the wall, glass; between two windows the wall",
          ok and found[6] and close(found[6][1:2], [-3.88]) and found[6][4] == "Window Glass"
          and found[7] and close(found[7][1:2], [-4.0]) and found[7][4] == "#d8cdb8",
          str(found and found[6:8]))
    check("flat roof: the roof 0.4 m under the parapet", ok and found[8] and
          close(found[8][2:3], [11.6]) and found[8][4] == "Roof", str(found and found[8:]))
    found = get(MEASURE + step + 'b = building(2, 8, 10, roof="gable", loc=(20, 0, 0), '
                'rot_z=90, name="House")\nfacts = measure("House")\n'
                'result = [facts["closed"], facts["low"], facts["high"], '
                'sorted(o.name for o in bpy.data.objects)]')
    ok = isinstance(found, list) and len(found) == 4
    rise = 4 * 0.6248693519
    check("gable: the ridge along the longer side (y), 32 degrees, turned by rot_z, closed; "
          "run again: no copies",
          ok and found[0] and close(found[1], [15, -4, 0]) and close(found[2], [25, 4, 6 + rise])
          and found[3] == ["Building", "House"], str(found)[:400])
    passed, text = failed('building(0)', "floors")
    check("floors 0: one line", passed, text)
    passed, text = failed('building(roof="dome")', "flat")
    check("a roof there is not: one line with the kinds", passed, text)
    # On a ground plane: the floor of the door's opening is a step, not a face on the ground.
    get('add("plane", pbr("Lawn", "#4f7a3a"), name="Lawn", scale=(40, 40, 1))\n'
        'camera((3, -14, 2), (0, -4, 1))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))')
    _code, text = cli("check")
    check("check: a building on a ground plane does not flicker with it (no z-fight)",
          "z-fight" not in text, text.strip().replace("\n", " | ")[:300])


def test_road():
    new_scene()
    step = 'r = road([(0, 0, 0), (20, 0, 0)])\n'
    found = get(MEASURE + RAY + step + '''
facts = measure("Road")
result = [facts["closed"], facts["low"], facts["high"], r["aif_road_length"],
          [m.name for m in r.data.materials], ray((10, 0.5, 5), (0, 0, -1)),
          ray((10, 4, 5), (0, 0, -1)), facts["uv"]]''')
    ok = isinstance(found, list) and len(found) == 8
    check("road: a closed slab 20 m long, 6 m of road and 2 m of sidewalk each side",
          ok and found[0] and close(found[1], [0, -5, -0.27]) and close(found[2], [20, 5, 0.18])
          and found[3] == 20.0, str(found)[:400])
    # 3 cm over its points: a ground at their height is not in one plane with the asphalt.
    check("the road 3 cm over its points, of asphalt with lines, the sidewalk 0.15 m higher",
          ok and found[4] == ["Asphalt lines", "Sidewalk"] and found[5] and
          close(found[5][2:3], [0.03]) and found[5][4] == "Asphalt lines" and found[6] and
          close(found[6][2:3], [0.18]) and found[6][4] == "Sidewalk",
          str(found and found[4:7]))
    check("UVs", ok and found[7] == ["UVMap"], str(found and found[7:]))
    found = get(RAY + '''
ground = terrain(60, 6, seed=3, name="Hills")
road([(-25, -5, 0), (0, 5, 0), (25, -5, 0)], width=5, sidewalk=0, on=ground, name="Lane")
hits = [ray((x, y, 50), (0, 0, -1)) for x, y in ((-20, -4), (-10, 0), (0, 5), (12, 0), (20, -4))]
result = [h and h[3] for h in hits] + [bpy.data.objects["Lane"].dimensions.z > 1.0]''')
    check("on a ground the road follows it up and down and lies on it, no sidewalks",
          found == ["Lane"] * 5 + [True], str(found))
    passed, text = failed('road([(0, 0, 0)])', "2 points")
    check("one point: one line", passed, text)


def test_town():
    new_scene()
    step = 'h = town((2, 2), block=30, street=8, floors=(2, 4), seed=5)\n'
    probe = '''
kids = sorted((o for o in bpy.data.objects if o.parent == h), key=lambda o: o.name)
floors = [o["aif_floors"] for o in kids if "aif_floors" in o]
result = [len(kids), [o.name for o in kids][:3], min(floors), max(floors),
          [[round(c, 2) for c in o.matrix_world.translation] for o in kids][:12],
          [round(c, 2) for c in bpy.data.objects["Town Ground"].dimensions][:2],
          len([o for o in bpy.data.objects if o.name.startswith("Town")])]'''
    first = get(step + probe)
    again = get(step + probe)
    ok = isinstance(first, list) and len(first) == 7
    check("town: 2 x 2 blocks of 2 x 2 lots, ground and blocks, all children of the empty",
          ok and first[0] >= 1 + 4 + 16 and first[1][0].startswith("Town 1-1-1"),
          str(first)[:300])
    check("buildings of 2 to 4 floors; the ground 2 x 38 + 8 m square",
          ok and 2 <= first[2] <= first[3] <= 4 and first[5] == [84.0, 84.0], str(first)[:300])
    check("run again with the same seed: the same town, no copies", ok and first == again,
          str(again)[:300])
    found = get('town((1, 1), block=20, lots=1, parks=0, floors=(3, 3), seed=1, name="T", '
                'loc=(100, 0, 0))\nb = bpy.data.objects["T 1-1-1"]\n'
                'result = [b["aif_floors"], [round(c, 2) for c in b.matrix_world.translation]]')
    check("one lot: one building in the middle of its block, moved with loc",
          found == [3, [100.0, 0.0, 0.1]], str(found))
    passed, text = failed('town((0, 2))', "blocks")
    check("no blocks: one line", passed, text)
    # The check of the scene: no faces of two objects in one plane, no odd colors.
    get('camera((60, -70, 40), (0, 0, 0), lens=30)\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n'
        'render_setup(320, 180, samples=4, engine="CYCLES")')
    _code, text = cli("check")
    check("check: a town has no z-fight and no albedo warning", "z-fight" not in text and
          "albedo" not in text, text.strip().replace("\n", " | ")[:400])


WEATHER = '''
def falling(name):
    bpy.context.scene.frame_set(1)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ob = bpy.data.objects[name].evaluated_get(depsgraph)
    alive = [p for p in ob.particle_systems[0].particles if p.alive_state == 'ALIVE']
    zs = [p.location.z for p in alive]
    return [len(alive), round(min(zs), 2), round(max(zs), 2)]
'''


def test_weather():
    new_scene(48)
    found = get(WEATHER + '''
rain = weather("rain", area=10, amount=1, height=8, wind=(2, 0))
snow = weather("snow", area=10, amount=1, height=8, at=(30, 0, 0))
depsgraph = bpy.context.evaluated_depsgraph_get()
axis = None
for inst in depsgraph.object_instances:
    if inst.is_instance and inst.object.name == "Rain Drop":
        axis = list(inst.matrix_world.to_3x3().normalized().col[1])
        break
result = [falling("Rain"), falling("Snow"), [round(c, 2) for c in axis or ()],
          rain.hide_render, bpy.data.objects["Rain Drop"].hide_render,
          rain.show_instancer_for_render]''')
    ok = isinstance(found, list) and len(found) == 6
    check("rain: about 25 drops a square meter in the air at frame 1, from the ground up to 8 m",
          ok and 2200 <= found[0][0] <= 2800 and found[0][1] < 0.5 and found[0][2] > 7.5,
          str(found)[:300])
    check("snow: about 6 flakes a square meter, the air full at frame 1",
          ok and 480 <= found[1][0] <= 720 and found[1][1] < 1.0 and found[1][2] > 7.0,
          str(found)[:300])
    check("the streaks lie along the way the rain falls, aslant in the wind (2 m/s on 9)",
          ok and len(found[2]) == 3 and close([abs(c) for c in found[2]], [0.217, 0, 0.976],
                                              0.07), str(found and found[2]))
    check("the cloud plane and the drop do not render, only the drops falling",
          ok and found[4] and not found[5], str(found and found[3:]))
    found = get(WEATHER + 'weather("rain", area=10, amount=1, height=8, wind=(2, 0))\n'
                'result = [falling("Rain")[0] < 2800, sorted(o.name for o in bpy.data.objects '
                'if o.name.startswith("Rain"))]')
    check("run again: replaced, no copies", found == [True, ["Rain", "Rain Drop"]], str(found))
    passed, text = failed('weather("hail")', "rain")
    check("a kind there is not: one line", passed, text)
    # The cloud plane of the rain has no material: it does not render, check says nothing.
    get('camera((0, -20, 4), (0, 0, 4))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))\n'
        'render_setup(320, 180, samples=4, engine="CYCLES")')
    _code, text = cli("check")
    check("check: the rain's emitter, which does not render, needs no material",
          "no-material" not in text, text.strip().replace("\n", " | ")[:400])


def test_clouds():
    new_scene(48)
    found = get('c = clouds(cover=0.4, height=50, size=300, drift=(5, 0))\n'
                'tree = c.active_material.node_tree\n'
                'result = [round(c.location.z, 2), [round(d, 1) for d in c.dimensions][:2], '
                'c.active_material.name, tree.animation_data is not None, c.visible_shadow]')
    check("clouds: a layer 300 m square 50 m up, of a material moving with the wind, casting "
          "shadows", found == [50.0, [300.0, 300.0], "Clouds", True, True], str(found))
    found = get('clouds(cover=0.4, drift=(0, 0))\nresult = [sorted(o.name for o in '
                'bpy.data.objects), bpy.data.objects["Clouds"].active_material.node_tree'
                '.animation_data is None or not bpy.data.objects["Clouds"].active_material'
                '.node_tree.animation_data.action]')
    check("run again: replaced", isinstance(found, list) and found[0] == ["Clouds"], str(found))
    passed, text = failed('clouds(cover=2)', "cover")
    check("cover over 1: one line", passed, text)


def test_terrain_mat():
    new_scene()
    found = get('m = terrain_mat("G", snow="#ffffff", sand=1.0, heights=(0, 20))\n'
                'kinds = sorted(n.bl_idname for n in m.node_tree.nodes)\n'
                'result = [kinds.count("ShaderNodeMix"), "ShaderNodeNewGeometry" in kinds, '
                '"ShaderNodeBump" in kinds]')
    check("terrain_mat: height, rock, snow and sand mixed by the place in the world, a bump",
          found == [3, True, True], str(found))
    passed, text = failed('terrain_mat(heights=(5, 1))', "heights")
    check("heights the wrong way: one line", passed, text)


def test_landscape():
    new_scene()
    found = get('''
out = []
for i, kind in enumerate(("meadow", "forest", "alpine", "desert", "island")):
    g = landscape(kind, size=60, seed=4, name="L" + kind, loc=(i * 100, 0, 0))
    kids = [o for o in bpy.data.objects if o.parent == g]
    trees = [o for o in kids if " Tree " in o.name]
    rocks = [o for o in kids if " Rock " in o.name]
    water = [o for o in kids if o.name.endswith("Water")]
    out.append([kind, g["aif_landscape"], len(trees), len(rocks), len(water),
                g.active_material.name, round(g.location.x, 1)])
result = out''')
    ok = isinstance(found, list) and len(found) == 5
    rows = {row[0]: row for row in found} if ok else {}
    check("landscape: every kind a ground of its own material, moved to loc",
          ok and all(row[1] == row[0] and row[5] == "L" + row[0] + " Ground" for row in found)
          and [row[6] for row in found] == [0.0, 100.0, 200.0, 300.0, 400.0], str(found)[:400])
    check("forest: many trees; desert: none; island: a sea", ok and rows["forest"][2] >= 20 and
          rows["desert"][2] == 0 and rows["island"][4] == 1 and rows["meadow"][4] == 0,
          str(found)[:400])
    found = get('''
g = bpy.data.objects["Lisland"]
sea = bpy.data.objects["Lisland Water"].matrix_world.translation.z
trees = [o for o in bpy.data.objects if o.parent == g and " Tree " in o.name]
a = bpy.data.objects["Lalpine"]
tops = [v.co.z for v in a.data.vertices]
snow = min(tops) + 0.7 * (max(tops) - min(tops))
pines = [o for o in bpy.data.objects if o.parent == a and " Tree " in o.name]
result = [all(t.matrix_world.translation.z > sea + 0.9 for t in trees), len(trees) > 0,
          all(t.matrix_world.translation.z - a.location.z <= snow + 0.01 for t in pines)]''')
    check("trees on an island stand over the sea, pines in the mountains under the snow",
          found == [True, True, True], str(found))
    first = get('landscape("forest", size=60, seed=4, name="Lforest", loc=(100, 0, 0))\n'
                'result = sorted([o.name, [round(c, 2) for c in o.matrix_world.translation]] '
                'for o in bpy.data.objects if o.name.startswith("Lforest"))')
    again = get('landscape("forest", size=60, seed=4, name="Lforest", loc=(100, 0, 0))\n'
                'result = sorted([o.name, [round(c, 2) for c in o.matrix_world.translation]] '
                'for o in bpy.data.objects if o.name.startswith("Lforest"))')
    check("run again with the same seed: the same land, no copies",
          isinstance(first, list) and first == again and len(first) > 20, str(again)[:300])
    passed, text = failed('landscape("moon")', "meadow")
    check("a kind there is not: one line with the kinds", passed, text)


def test_help():
    code, text = cli("help", "outdoors")
    check("help outdoors: buildings, streets, a town, weather and clouds", code == 0 and all(
        name + "(" in text for name in ("building", "road", "town", "weather", "clouds")),
        text[:200])
    code, text = cli("help", "nature")
    check("help nature: landscape and terrain_mat", code == 0 and "landscape(" in text and
          "terrain_mat(" in text, text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        lines, reader = collect(process)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            # Python hides deprecations outside of __main__. Shown, they land in the output.
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            for test in (test_building, test_road, test_town, test_weather, test_clouds,
                         test_terrain_mat, test_landscape, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
