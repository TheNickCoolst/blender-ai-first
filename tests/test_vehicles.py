"""Tests for vehicle() and drive(): cars, vans, trucks, bikes and boats of their usual sizes,
wheels that roll without slipping.

    python3 tests/test_vehicles.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: boxes in the world, where a point of a wheel goes from frame to frame.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_arrange import BOX, failed  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402


# Whether every edge of an object's mesh joins two faces.
CLOSED = '''
import bmesh
def closed(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    found = bool(bm.faces) and all(e.is_manifold for e in bm.edges)
    bm.free()
    return found
'''


def test_sizes():
    new_scene()
    found = get(BOX + CLOSED + 'out = {}\ny = 0\n'
                'for kind, size in vehicle().items():\n'
                '    ob = vehicle(kind, loc=(0, y, 0.2))\n'
                '    y += 5\n'
                '    low, high = box(ob.name)\n'
                '    out[kind] = [size, [round(h - l, 3) for l, h in zip(low, high)], low[2], '
                'sorted(c.name for c in ob.children), closed(ob)]\n'
                'result = out')
    check("vehicle: each of the 5 kinds as big as its usual size (2 %)",
          isinstance(found, dict) and len(found) == 5 and all(
              all(abs(got - want) <= 0.02 * want for got, want in zip(made, size))
              for size, made, _low, _wheels, _closed in found.values()), str(found)[:500])
    check("each stands on loc (a boat on its keel), its body closed",
          isinstance(found, dict) and all(close([low], [0.2], 0.005) and closed
                                          for _s, _m, low, _w, closed in found.values()),
          str(found)[:400])
    wheels = {kind: len(row[3]) for kind, row in found.items()} if isinstance(
        found, dict) else found
    check("wheels: 4 for car and van, 6 for the truck, 2 for the bike, none for the boat",
          wheels == {"car": 4, "van": 4, "truck": 6, "bike": 2, "boat": 0}, str(wheels))
    check("named NAME wheel N", isinstance(found, dict) and found["bike"][3] == [
        "Bike wheel 1", "Bike wheel 2"], str(found)[:200])


def test_again_and_options():
    new_scene()
    found = get(BOX + 'vehicle("car", name="Taxi", paint="#f2c200", rot_z=90, length=5)\n'
                'vehicle("car", name="Taxi", paint="#f2c200", rot_z=90, length=5)\n'
                'low, high = box("Taxi")\n'
                'ob = bpy.data.objects["Taxi"]\n'
                'result = [round(high[0] - low[0], 2), round(high[1] - low[1], 2), '
                'sorted(o.name for o in bpy.data.objects), ob.material_slots[0].material.name]')
    check("run again: replaced, no wheel.001; length=5 turned 90 degrees lies along y; the "
          "paint a color", isinstance(found, list) and close(found[:2], [1.82, 5.0], 0.03) and
          found[2] == ["Taxi", "Taxi wheel 1", "Taxi wheel 2", "Taxi wheel 3",
                       "Taxi wheel 4"] and found[3] == "#f2c200", str(found))
    passed, text = failed('vehicle("bus")', "kinds: car van truck bike boat")
    check("a kind that is none: one line with all kinds", passed, text)
    passed, text = failed('vehicle("bkie")', "(bike?)")
    check("a misspelt kind: the one meant", passed, text)


def test_drive():
    new_scene(41)
    # A point of a wheel that touches the ground at frame 20.5 stays where it is (rolling, no
    # slipping); the top of the wheel moves twice as fast as the car.
    found = get('sc = bpy.context.scene\n'
                'ob = vehicle("car", name="Car", loc=(0, -5, 0), rot_z=90)\n'
                'drive(ob, 10, frames=(1, 41))\n'
                'w = bpy.data.objects["Car wheel 1"]\n'
                'r = w["aif_wheel"]\n'
                'sc.frame_set(20, subframe=0.5)\n'
                'm = w.matrix_world.copy()\n'
                'low = m.inverted() @ (m.translation + Vector((0, 0, -r)))\n'
                'high = m.inverted() @ (m.translation + Vector((0, 0, r)))\n'
                'def at(f, q):\n'
                '    sc.frame_set(f)\n'
                '    return w.matrix_world @ q\n'
                'moved = [(at(21, q) - at(20, q)).length for q in (low, high)]\n'
                'sc.frame_set(41)\n'
                'result = [[round(c, 3) for c in ob.location], round(w.rotation_euler.y, 3), '
                'round(10 / r, 3), [round(m, 4) for m in moved]]')
    check("drive 10 m: turned 90 degrees it ends 10 m along +y, the wheels turned 10 / radius",
          isinstance(found, list) and close(found[0], [0, 5, 0]) and
          close([found[1]], [found[2]]), str(found))
    check("the wheel rolls: its point on the ground stands still, its top goes 2x as fast",
          isinstance(found, list) and found[3][0] < 0.02 and abs(found[3][1] - 0.5) < 0.02,
          str(found))
    found = get('ob = bpy.data.objects["Car"]\n'
                'drive(ob, to=(3, 9), frames=(41, 61))\n'
                'bpy.context.scene.frame_set(61)\n'
                'result = [round(c, 3) for c in ob.location] + '
                '[round(math.degrees(ob.rotation_euler.z), 2)]')
    check("drive(to=(x, y)): there, on the ground it was on, facing where it went",
          isinstance(found, list) and close(found[:3], [3, 9, 0]) and
          close(found[3:], [53.13], 0.01), str(found))
    passed, text = failed('drive(bpy.data.objects["Car"])', "give distance")
    check("neither distance nor to: one line", passed, text)


def test_help():
    code, text = cli("help", "parts")
    check("help parts: vehicle and drive", code == 0 and all(
        "\n  {:s}(".format(name) in text for name in ("vehicle", "drive")), text[:200])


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
            get("import warnings\nwarnings.simplefilter('always')\n"
                "warnings.warn('aif-probe', DeprecationWarning)")
            for test in (test_sizes, test_again_and_options, test_drive, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
