"""Tests for light and camera (wave 8): lights(), aim(), focus(), turntable(), follow(),
exposure() and frame(frames="all").

    python3 tests/test_light_camera.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does. Light is
judged by small Cycles renders (the mean brightness of the picture), motion by where things are
at each frame.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

# The mean brightness of the picture, rendered small with Cycles.
BRIGHTNESS = '''
import numpy as np
path = os.path.join(os.getcwd(), "bright.png")
scene = bpy.context.scene
scene.render.filepath = path
bpy.ops.render.render(write_still=True)
px = aif_pixels(path)[:, :, :3]
result = round(float((px @ np.array([0.2126, 0.7152, 0.0722], np.float32)).mean()), 3)
'''

# A grey ball of the given size on a ground, a camera that frames it, no light at all.
BALL = '''
size = {size}
add("plane", pbr("Ground", "#808080", 0.8), "Ground", size=size * 20)
add("sphere", pbr("Ball", "#b0b0b0", 0.5), "Ball", loc=(0, 0, size), radius=size)
world("#000000", 0)
camera((0, -size * 6, size * 2.5), bpy.data.objects["Ball"])
frame("Ball", margin=0.25)
render_setup(48, 48, engine="CYCLES", samples=4)
'''


def brightness():
    return get(BRIGHTNESS)


def test_lights():
    found = {}
    for size in (0.1, 10.0):
        new_scene()
        get(BALL.format(size=size))
        dark = brightness()
        made = get('result = [ob.name for ob in lights("studio", "Ball")]')
        found[size] = (dark, made, brightness())
    small, big = found[0.1], found[10.0]
    check("lights('studio'): key, fill and rim, aimed at the subject",
          small[1] == ["Key", "Fill", "Rim"], str(small[1]))
    check("a subject of 10 cm and one of 10 m are lit about as bright: the rig scales with it",
          all(isinstance(f[2], float) and 0.15 < f[2] < 0.75 for f in (small, big)) and
          abs(small[2] - big[2]) < 0.12 and small[0] < 0.02,
          "dark {}, lit 10 cm {}, lit 10 m {}".format(small[0], small[2], big[2]))
    found = get('lights("studio", "Ball")\nresult = sorted(ob.name for ob in bpy.data.objects '
                'if ob.type == "LIGHT")')
    check("lights() again replaces its lights: no Key.001", found == ["Fill", "Key", "Rim"],
          str(found))
    found = get('ball = bpy.data.objects["Ball"]\nkey_ = bpy.data.objects["Key"]\n'
                'd = (ball.matrix_world.translation - key_.matrix_world.translation).normalized()\n'
                'result = round((key_.matrix_world.to_3x3() @ Vector((0, 0, -1))).dot(d), 4)')
    check("the key light looks at the ball", isinstance(found, float) and found > 0.999,
          str(found))
    for style in ("product", "outdoor", "night"):
        new_scene()
        get(BALL.format(size=1.0))
        get('lights({!r}, "Ball")'.format(style))
        lit = brightness()
        check("lights({!r}): the ball is lit, not black, not blown out".format(style),
              isinstance(lit, float) and 0.03 < lit < 0.8, str(lit))
    sky = ('bg = next(n for n in bpy.context.scene.world.node_tree.nodes '
           'if n.type == "BACKGROUND")\n'
           'result = [round(c, 3) for c in bg.inputs["Color"].default_value[:3]] + '
           '[round(bg.inputs["Strength"].default_value, 2)]')
    found = []
    for code in ('lights("studio")', 'lights("night")', 'lights("outdoor")',
                 'world("#000000", 0)\nlights("outdoor")'):
        new_scene()
        get('add("sphere", "#b0b0b0", "Ball", loc=(0, 0, 1))\n' + code)
        found.append(get(sky))
    check("lights night and outdoor: their sky while the world is Blender's grey; studio and "
          "a world the agent set stay as they are",
          found[0] == [0.051, 0.051, 0.051, 1.0] and found[1][3] == 0.08 and
          found[1][2] > found[1][0] and found[2][3] == 0.6 and found[3] == [0, 0, 0, 0],
          str(found))
    code, text = cli("run", "--quiet", "-c", 'lights("disco")')
    check("a style that is not there: one line with those there are",
          code == 1 and "no style 'disco', use: studio product outdoor night" in text,
          text.strip()[-100:])


def test_aim_and_focus():
    new_scene()
    found = get('lamp = light("SPOT", "Spot", 500, loc=(3, -2, 4))\n'
                'add("cube", pbr("Box", "#ffffff"), "Box", loc=(-1, 2, 0.5))\n'
                'aim(lamp, bpy.data.objects["Box"])\n'
                'd = (Vector((-1, 2, 0.5)) - lamp.matrix_world.translation).normalized()\n'
                'result = round((lamp.matrix_world.to_3x3() @ Vector((0, 0, -1))).dot(d), 4)')
    check("aim(light, object): its -Z points at the object", found == 1.0, str(found))
    found = get('cam = camera((0, -8, 2), (0, 0, 0))\naim(cam, (4, 0, 0))\n'
                'bpy.context.view_layer.update()\n'
                'd = (Vector((4, 0, 0)) - cam.matrix_world.translation).normalized()\n'
                'result = [round((cam.matrix_world.to_3x3() @ Vector((0, 0, -1))).dot(d), 4), '
                'list(bpy.data.objects["Camera Target"].location)]')
    check("aim() of a camera that tracks a target moves the target there",
          isinstance(found, list) and found[0] == 1.0 and close(found[1], (4, 0, 0)), str(found))
    # A mug turned by lathe() has its origin at its base: camera(target=mug) aimed there, the
    # mug sat above the middle of the picture and frame(margin=0.25) left it at 2.8 %.
    found = get('mug = lathe("Mug", [(0, 0), (0.42, 0), (0.45, 0.05), (0.45, 1.0), (0.4, 1.0), '
                '(0.4, 0.08), (0, 0.08)], loc=(6, 0, 0))\n'
                'cam = camera((8.6, -3.4, 1.6), mug, lens=70, name="Mug Cam")\n'
                'result = [round(c, 3) for c in bpy.data.objects["Mug Cam Target"].location]')
    check("camera(target=object): aimed at the middle of its box, not at its origin",
          isinstance(found, list) and close(found, (6, 0, 0.5), 0.01), str(found))
    get('for o in [o for o in bpy.data.objects if o.name.startswith(("Mug", "Mug Cam"))]:\n'
        '    bpy.data.objects.remove(o)\n'
        'bpy.context.scene.camera = bpy.data.objects["Camera"]')
    found = get('cam = focus(target="Box", fstop=1.4)\n'
                'result = [cam.data.dof.use_dof, cam.data.dof.focus_object.name, '
                'cam.data.dof.aperture_fstop]')
    check("focus(target=object): depth of field on, sharp at the object, the f-stop set",
          found == [True, "Box", 1.4], str(found))
    found = get('cam = focus(target=5)\nresult = [cam.data.dof.focus_object, '
                'cam.data.dof.focus_distance]')
    check("focus(target=5): sharp at 5 m", found == [None, 5.0], str(found))
    found = get('result = focus(fstop=None).data.dof.use_dof')
    check("focus(fstop=None) turns it off", found is False, str(found))


def test_turntable():
    new_scene(24)
    found = get('add("monkey", pbr("Head", "#c0a080"), "Head", loc=(1, 2, 1))\n'
                'cam = turntable("Head")\nscene = bpy.context.scene\nc = Vector((1, 2, 1))\n'
                'out = []\n'
                'for f in (1, 7, 13, 24):\n'
                '    scene.frame_set(f)\n'
                '    p = cam.matrix_world.translation\n'
                '    out.append([round((p - c).length, 3), round(math.degrees(math.atan2('
                'p.y - c.y, p.x - c.x)), 1)])\n'
                'scene.frame_set(1)\nresult = out')
    distances = [d for d, _a in found] if isinstance(found, list) else []
    angles = [a for _d, a in found] if isinstance(found, list) else []
    steps = [(angles[i + 1] - angles[i]) % 360 for i in range(len(angles) - 1)]
    check("turntable(): the camera goes around the subject at one distance",
          len(distances) == 4 and max(distances) - min(distances) < 0.01, str(found))
    check("at the same speed, and the last frame is not the first again (a clean loop)",
          len(steps) == 3 and abs(steps[0] - 90) < 1 and abs(steps[1] - 90) < 1 and
          abs(steps[2] - 165) < 1, str(steps))
    code, text = cli("check")
    check("the quality gate finds nothing: the head stays in view all the way round",
          code == 0 and "leaves-view" not in text and "cut-off" not in text, text.strip())


def test_follow():
    new_scene(20)
    found = get('curve("Road", [(0, 0, 0), (4, 0, 0), (4, 4, 0), (8, 4, 0)], smooth=False)\n'
                'car = add("cube", pbr("Car", "#d03030"), "Car", size=0.5)\n'
                'follow(car, "Road")\nscene = bpy.context.scene\nout = []\n'
                'for f in (1, 20):\n'
                '    scene.frame_set(f)\n'
                '    out.append([round(v, 2) for v in car.matrix_world.translation])\n'
                'scene.frame_set(1)\nresult = out')
    check("follow(ob, curve): at the first frame at the start of the curve, at the last at its end",
          isinstance(found, list) and close(found[0], (0, 0, 0), 0.05) and
          close(found[1], (8, 4, 0), 0.05), str(found))
    code, text = cli("run", "--quiet", "-c", 'follow(bpy.data.objects["Car"], "Car")')
    check("follow() along something that is no curve: one line",
          code == 1 and "Car is no curve: make one with curve(...)" in text, text.strip()[-80:])


def test_exposure():
    new_scene()
    get(BALL.format(size=1.0))
    get('light("SUN", "Dim", 0.15, rot=(40, 0, 30))')
    before = brightness()
    stops = get('result = round(exposure(0.45), 2)')
    after = brightness()
    check("exposure(): a dim scene is brought to a mean brightness of about 0.45",
          isinstance(before, float) and before < 0.2 and isinstance(after, float) and
          0.35 < after < 0.55 and isinstance(stops, float) and stops > 0,
          "before {}, after {} with {} stops".format(before, after, stops))
    found = get('scene = bpy.context.scene\nresult = [scene.render.resolution_percentage, '
                'scene.render.filepath.endswith("bright.png")]')
    check("and it puts the render size and output path back", found == [100, True], str(found))
    get('world("#000000", 0)\nfor ob in [o for o in bpy.data.objects if o.type == "LIGHT"]:\n'
        '    bpy.data.objects.remove(ob)')
    code, text = cli("run", "--quiet", "-c", "exposure()")
    check("exposure() of a black picture: one line that says to add light, exposure kept",
          code == 1 and "too little light to expose" in text and
          get("result = round(bpy.context.scene.view_settings.exposure, 2)") == stops,
          text.strip()[-120:])


def test_frame_all():
    new_scene(20)
    found = get('add("sphere", pbr("Ball", "#3070d0"), "Ball", loc=(-6, 0, 1))\n'
                'key(bpy.data.objects["Ball"], 1, location=(-6, 0, 1))\n'
                'key(bpy.data.objects["Ball"], 20, location=(6, 0, 1))\n'
                'camera((0, -6, 2), (0, 0, 1))\nbpy.context.scene.frame_set(10)\n'
                'frame("Ball")\nresult = round(bpy.data.objects["Camera"].location.y, 2)')
    code, text = cli("check")
    check("frame() at one frame: the ball leaves the picture at the ends (the gate says so)",
          "leaves-view" in text or "cut-off" in text, "camera y {}; {}".format(found, text.strip()))
    found = get('frame("Ball", frames="all")\nresult = round(bpy.data.objects["Camera"].location.y, 2)')
    code, text = cli("check")
    check("frame(frames='all'): the ball stays in the picture from the first to the last frame",
          code == 0 and "leaves-view" not in text and "cut-off" not in text,
          "camera y {}; {}".format(found, text.strip()))


MATCH = '''
render_setup(320, 180, engine="WORKBENCH")
add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1))
add("monkey", pbr("Red", "#c0392b"), "Head", loc=(2, 1, 1))
camera((0, -9, 2), (1, 0, 1))
'''


def test_match_camera():
    new_scene()
    get(MATCH)
    get("film(transparent=True)")
    cli("still", "out/ref.png")
    get('bpy.data.objects["Camera Target"].location = (2.5, 0, 2.2)')
    found = get('result = [match_camera("out/ref.png", ["Box", "Head"]), '
                '[round(v, 2) for v in bpy.data.objects["Camera Target"].location]]')
    check("match_camera: the target moved back, the outlines nearly the same, said in a line",
          isinstance(found, list) and found[0].startswith("camera turned ") and
          float(found[0].rsplit("-> ", 1)[1]) > 0.9 and
          all(abs(a - b) < 0.35 for a, b in zip(found[1], (1, 0, 1))), str(found))
    found = get('c = bpy.context.scene.camera\nbpy.context.view_layer.update()\n'
                'm = c.matrix_world.copy()\nc.constraints.clear()\nc.matrix_world = m\n'
                'bpy.context.view_layer.update()\nc.rotation_euler.z += math.radians(8)\n'
                'c.rotation_euler.x -= math.radians(5)\n'
                'result = [match_camera("out/ref.png"), list(c.location)]')
    check("a camera without a target: turned itself, where it stands kept",
          isinstance(found, list) and float(found[0].rsplit("-> ", 1)[1]) > 0.9 and
          all(abs(a - b) < 1e-4 for a, b in zip(found[1], (0, -9, 2))), str(found))
    found = get('result = match_camera("out/ref.png")')
    check("matched already: the camera stays", isinstance(found, str) and
          found.startswith("the camera stays: overlap of the outlines 0.9"), str(found))
    get("film(transparent=False)")
    get('world("#000000", 0)')
    cli("still", "out/plain.png")
    get('bpy.data.objects["Box"].hide_render = True\nbpy.data.objects["Head"].hide_render = True')
    cli("still", "out/empty.png")
    get('bpy.data.objects["Box"].hide_render = False\nbpy.data.objects["Head"].hide_render = False')
    found = get('result = match_camera("out/plain.png")')
    check("a reference on a plain background works too", isinstance(found, str) and
          float(found.rsplit(" ", 1)[1]) > 0.9, str(found))
    found = get('match_camera("out/empty.png")')
    check("a reference without an outline: one line", "no outline in out/empty.png" in found,
          found)


def test_reference():
    new_scene()
    get(MATCH)
    get("film(transparent=True)")
    cli("still", "out/ref.png")
    found = get('result = reference("out/ref.png")')
    check("reference: the same view, overlap near 1, placed and sized like it",
          isinstance(found, str) and float(found.split()[2]) > 0.9 and
          "+ placed and sized like the reference" in found, str(found))
    get('bpy.data.objects["Camera"].location = (0, -14, 2)\n'
        'bpy.data.objects["Camera Target"].location = (2.5, 0, 1)')
    found = get('result = reference("out/ref.png", picture="out/ref_over.png")')
    check("from further away, aimed to the right: lower overlap, the reference sits further right "
          "and is bigger, what to do, and the picture written",
          isinstance(found, str) and float(found.split()[2]) < 0.7 and
          "further right: pan the camera left" in found and "x as big: come closer" in found and
          os.path.exists("out/ref_over.png"), str(found))
    get('bpy.data.objects["Camera"].location = (0, -9, 2)\n'
        'bpy.data.objects["Camera Target"].location = (1, 0, 1)')
    get('bpy.data.objects["Box"].hide_render = True\nbpy.data.objects["Head"].hide_render = True')
    cli("still", "out/none.png")
    get('bpy.data.objects["Box"].hide_render = False\nbpy.data.objects["Head"].hide_render = False')
    found = get('reference("out/none.png")')
    check("a reference without an outline: one line", "no outline in out/none.png" in str(found),
          str(found))
    get("film(transparent=False)")


def test_relief():
    new_scene()
    get('add("plane", pbr("Back", "#888888"), "Wall", loc=(0, 3, 2), rot=(90, 0, 0), size=10)\n'
        'camera((0, -6, 1.5), (0, 0, 1.5))')
    found = get('result = relief()')
    check("relief: a wall alone is one depth, it says the picture reads flat and what to add",
          isinstance(found, str) and ": one depth" in found and "reads flat" in found, str(found))
    get('add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1))\n'
        'add("plane", pbr("Floor", "#888888"), "Floor", size=60)\n'
        'add("cone", pbr("Green", "#22aa66"), "Tree", loc=(-1.2, -3.5, 0.6))')
    found = get('result = relief(picture="out/relief.png")')
    check("a thing in front, the subject, the wall behind: three layers, deep; the picture "
          "written", isinstance(found, str) and "near (to " in found and
          "+ 3 layers in depth" in found and os.path.exists("out/relief.png"), str(found))
    get('for ob in list(bpy.data.objects):\n    if ob.type == "MESH": bpy.data.objects.remove(ob)')
    found = get('result = relief()')
    check("nothing in the picture: one line", isinstance(found, str) and
          found.startswith("nothing in the picture"), str(found))


def test_silhouette():
    new_scene()
    get('add("plane", pbr("Back", "#888888"), "Ground", size=40)\n'
        'add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 1))\n'
        'camera((0, -8, 1.5), (0, 0, 1))')
    found = get('result = silhouette()')
    check("silhouette: a box seen square on reads as a blob, says what to change; the ground "
          "is not the subject", isinstance(found, str) and "solid 1.00" in found and
          "reads as a blob" in found and "cut off" not in found, repr(found))
    get('bpy.data.objects.remove(bpy.data.objects["Box"])\n'
        'add("torus", pbr("Red", "#c0392b"), "Ring", loc=(0, 0, 1.2), rot=(90, 0, 0))\n'
        'add("cube", pbr("Red", "#c0392b"), "Arm", loc=(1.6, 0, 1.5), scale=(0.6, 0.1, 0.1))')
    found = get('result = silhouette(picture="out/outline.png")')
    check("a ring with an arm: a clear shape, the gap through it found, the picture written",
          isinstance(found, str) and "1 gap through it" in found and "+ a clear shape" in found
          and os.path.exists("out/outline.png"), repr(found))
    get('bpy.data.objects["Arm"].location.x = 4.5')
    found = get('result = silhouette(["Ring", "Arm"])')
    check("the arm past the picture's edge: cut off at the right", isinstance(found, str) and
          "cut off at the right edge" in found, repr(found))


def test_help():
    code, text = cli("help", "camera")
    check("help camera: aim, focus, turntable, follow and frame with frames",
          code == 0 and all("\n  {:s}(".format(n) in text for n in (
              "aim", "focus", "turntable", "follow")) and 'frames=None' in text, text[:200])
    code, text = cli("help", "light")
    check("help light: lights()", code == 0 and "\n  lights(" in text, text[:200])
    code, text = cli("help", "shots")
    check("help shots: exposure()", code == 0 and "\n  exposure(" in text, text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            for test in (test_lights, test_aim_and_focus, test_turntable, test_follow,
                         test_exposure, test_frame_all, test_match_camera, test_reference,
                         test_relief,
                         test_silhouette, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
