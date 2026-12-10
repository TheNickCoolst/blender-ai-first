"""Tests for what making a five-minute film of five scenes found: check takes the clouds
for no ground and fog for no wall, an animal stands before and after its walk, the camera
goes ahead of what it follows, a shot knows the front and the head of its subject, clothes
on a figure, mountains that meet the ground, music made here, scenes joined into one film,
and doctor names the GPU of Cycles.

    python3 tests/test_film.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it through client.py, the way an agent does.
Checked by numbers: places of cameras, angles of bones, faces by material, samples of sound,
frames of videos.
"""
import os
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_arrange import failed  # noqa: E402
from test_helpers import close, get, new_scene  # noqa: E402
from test_kit import collect, test_output  # noqa: E402
from test_qc import cli  # noqa: E402


def codes(text):
    """The codes check said: {"camera-under", "buried", ...}."""
    return {line.split(":")[0].split()[1] for line in text.splitlines()
            if line[:2] in ("E ", "W ") and ":" in line}


def test_sky_is_no_ground():
    new_scene(24)
    # A ground, a thing on it, a camera over it: and a layer of clouds 60 m over all of it.
    # check said the camera was under the ground "Clouds" and the box buried under it.
    get('add("plane", "#6d8a3a", "Ground", size=60)\n'
        'add("cube", "#c0392b", "Box", loc=(0, 0, 1))\n'
        'clouds(cover=0.4)\n'
        'light("SUN", "Sun", 3, rot=(50, 0, 30))\n'
        'shot("One", 1, 24, subject="Box", framing="full")')
    code, text = cli("check")
    found = codes(text)
    check("check under clouds(): the camera is not under a ground, nothing is buried",
          not found & {"camera-under", "buried"}, text.strip().replace("\n", " | ")[:300])
    tagged = get('result = bpy.data.objects["Clouds"].get("aif_sky")')
    check("clouds() marks its plane as sky", tagged == "clouds", str(tagged))
    # A camera that is under the real ground is still found, clouds or not.
    get('bpy.data.objects["Shot One"].location.z = -2.0')
    code, text = cli("check")
    check("a camera under the ground itself: still W camera-under, of the ground",
          "camera-under" in codes(text) and "under Ground" in text,
          text.strip().replace("\n", " | ")[:300])


def test_light_in_fog():
    new_scene()
    get('add("plane", "#6d8a3a", "Ground", size=40)\n'
        'add("cube", "#c0392b", "Box", loc=(0, 0, 1))\n'
        'light("POINT", "Lamp", 200, loc=(2, -2, 3))\n'
        'smoke(name="Smoke", at=(-3, 0, 0), size=1.0)\n'
        'light("POINT", "Glow", 50, loc=(-3, 0, 1.0))\n'
        'camera((8, -8, 4), (0, 0, 1))\n'
        'fog(distance=60)')
    code, text = cli("check")
    check("check: a lamp in fog() or in smoke() is not a light inside a closed object",
          "light-inside" not in codes(text), text.strip().replace("\n", " | ")[:300])
    # In a closed box it is still shut in.
    get('add("cube", "#888888", "Crate", loc=(6, 4, 1), scale=1.5)\n'
        'light("POINT", "Shut", 100, loc=(6, 4, 1))')
    code, text = cli("check")
    check("a lamp in a closed box: still W light-inside, of that lamp only",
          "light-inside" in codes(text) and "Shut in Crate" in text and
          "Lamp in" not in text and "Glow in" not in text,
          text.strip().replace("\n", " | ")[:300])


def test_gait_stands():
    new_scene(96)
    found = get('sc = bpy.context.scene\n'
                'dog = animal("dog", loc=(0, 0, 0))\n'
                'gait(dog, 3.3, frames=(13, 60))\n'
                'names = ("front_thigh.L", "front_shin.L", "back_thigh.R", "back_shin.R", '
                '"tail", "head")\n'
                'def pose(f):\n'
                '    sc.frame_set(f)\n'
                '    return max(dog.pose.bones[n].rotation_quaternion.angle for n in names)\n'
                'result = [round(pose(f), 4) for f in (13, 60, 90, 36, 30)]')
    ok = isinstance(found, list) and len(found) == 5
    check("gait: the animal stands at its first frame, at its last and after it (no leg left "
          "in the air)", ok and max(found[:3]) < 1e-3, str(found))
    check("between them it trots as before (a bone turns over 20 degrees)",
          ok and max(found[3:]) > 0.35, str(found))
    hen = get('sc = bpy.context.scene\n'
              'h = animal("chicken", loc=(4, 0, 0))\n'
              'gait(h, 1, frames=(1, 49))\n'
              'out = []\n'
              'for f in (1, 49, 25, 20):\n'
              '    sc.frame_set(f)\n'
              '    out.append(round(max(h.pose.bones[n].rotation_quaternion.angle '
              'for n in ("leg.L", "leg.R", "neck")), 4))\n'
              'result = out')
    check("a hen too stands before and after, and steps between",
          isinstance(hen, list) and max(hen[:2]) < 1e-3 and max(hen[2:]) > 0.2, str(hen))


def test_chase_ahead():
    new_scene(48)
    found = get('sc = bpy.context.scene\n'
                'dog = animal("dog", loc=(0, 0, 0))\n'
                'gait(dog, 6, frames=(1, 48))\n'
                'cam = camera((0, -8, 2), (0, 0, 0))\n'
                'out = []\n'
                'for ahead in (False, True):\n'
                '    chase(dog, cam=cam, distance=4, height=1.0, ahead=ahead)\n'
                '    sc.frame_set(30)\n'
                '    to = dog.matrix_world.translation - cam.matrix_world.translation\n'
                '    view = cam.matrix_world.to_3x3() @ Vector((0, 0, -1))\n'
                '    out.append([round(to.x, 2), round(view.x, 2)])\n'
                'sc.frame_set(1)\n'
                'result = out')
    ok = isinstance(found, list) and len(found) == 2
    check("chase: behind a dog that walks along +x, 4 m back, looking the way it goes",
          ok and close([found[0][0]], [4.0], 0.3) and found[0][1] > 0.9, str(found))
    check("chase(ahead=True): 4 m before it, looking back at its face",
          ok and close([found[1][0]], [-4.0], 0.3) and found[1][1] < -0.9, str(found))
    # While it stands an animal's front is its +x: the camera was at its side (the -Y a
    # figure faces).
    stood = get('clear(24)\n'
                'dog = animal("dog", loc=(0, 0, 0))\n'
                'cam = camera((0, -8, 2), (0, 0, 0))\n'
                'chase(dog, cam=cam, distance=4, height=1.0)\n'
                'result = [round(c, 2) for c in cam.matrix_world.translation]')
    check("chase of an animal that stands: behind its back (-x), not at its side",
          isinstance(stood, list) and close(stood[:2], [-4.0, 0.0], 0.4), str(stood))


def test_shot_front_and_head():
    new_scene(24)
    found = get('dog = animal("dog", name="Rex", loc=(0, 0, 0))\n'
                'mesh, arm = figure("Ada", loc=(0, 0, 0))\n'
                'arm.rotation_euler.z = math.radians(90)\n'
                'arm.location.x = 10\n'
                'add("cube", "#888888", "Box", loc=(20, 0, 1))\n'
                'car = vehicle("car", name="Car", loc=(30, 0, 0), rot_z=180)\n'
                'bpy.context.view_layer.update()\n'
                'out = []\n'
                'for subject, at in (("Rex", 0), ("Ada", 10), ("Box", 20), ("Car", 30)):\n'
                '    cam = shot("S " + subject, 1, 24, subject=subject, framing="full", '
                'side="front")\n'
                '    p = cam.matrix_world.translation\n'
                '    out.append([round(p.x - at, 2), round(p.y, 2)])\n'
                'cam = shot("Back", 1, 24, subject="Rex", framing="full", side="back")\n'
                'out.append([round(cam.matrix_world.translation.x, 2), '
                'round(cam.matrix_world.translation.y, 2)])\n'
                'result = out')
    ok = isinstance(found, list) and len(found) == 5
    check('shot(side="front") of a dog along +x: the camera before its nose, on +x',
          ok and found[0][0] > 1.0 and abs(found[0][1]) < 0.05, str(found))
    check("of a figure turned 90 degrees (it faces +x now): before its face",
          ok and found[1][0] > 1.0 and abs(found[1][1]) < 0.05, str(found))
    check("of a cube, which has no front: from -Y of the world, as before",
          ok and abs(found[2][0]) < 0.05 and found[2][1] < -1.0, str(found))
    check("of a car turned to -x: before its hood, on -x",
          ok and found[3][0] < -1.0 and abs(found[3][1]) < 0.05, str(found))
    check('side="back" of the dog: behind its tail, on -x',
          ok and found[4][0] < -1.0 and abs(found[4][1]) < 0.05, str(found))
    new_scene(24)
    head = get('mesh, arm = figure("Ada", height=1.8)\n'
               'out = []\n'
               'for framing in ("close", "extreme", "medium"):\n'
               '    cam = shot("H " + framing, 1, 24, subject="Ada", framing=framing)\n'
               '    aim = bpy.data.objects[cam.name + " Target"].matrix_world.translation\n'
               '    out.append([round(aim.z, 3), round((cam.matrix_world.translation - '
               'aim).length, 2), round(cam.data.lens, 1)])\n'
               'result = out')
    ok = isinstance(head, list) and len(head) == 3
    check("shot(framing=\"close\") of a figure 1.8 m tall: aimed at its head (over 1.4 m), "
          "from under 2 m; it was the belly at 0.9 m",
          ok and 1.4 < head[0][0] < 1.75 and head[0][1] < 2.0, str(head))
    check("extreme: nearer than close, aimed higher (the face, not the chin)",
          ok and head[1][1] < head[0][1] and head[1][0] > head[0][0], str(head))
    check("medium is of the whole figure as before: aimed at its middle",
          ok and 0.7 < head[2][0] < 1.1, str(head))
    seen = get('cam = bpy.data.objects["Shot H close"]\n'
               'bpy.context.scene.camera = cam\n'
               'from bpy_extras.object_utils import world_to_camera_view as view\n'
               'ob = bpy.data.objects["Ada"].evaluated_get('
               'bpy.context.evaluated_depsgraph_get())\n'
               'top = max((ob.matrix_world @ v.co for v in ob.data.vertices), '
               'key=lambda p: p.z)\n'
               'result = [round(c, 3) for c in view(bpy.context.scene, cam, top)[:2]]')
    check("the top of the head is in the picture of the close shot (it was cut off)",
          isinstance(seen, list) and 0.0 < seen[0] < 1.0 and 0.5 < seen[1] < 1.0, str(seen))


def test_outfit():
    new_scene()
    found = get('mesh, arm = figure("Ada")\n'
                'before = [m.name for m in mesh.data.materials]\n'
                'outfit(mesh, shirt="#c8553d", pants="#3a4a6a", shoes="#202020", '
                'hair="#6a3a1a")\n'
                'outfit("Ada Rig", shirt="#3b6ea5", pants="#3a4a6a", shoes="#202020", '
                'hair="#6a3a1a")\n'
                'slots = [m.name for m in mesh.data.materials]\n'
                'count = [0] * len(slots)\n'
                'for p in mesh.data.polygons:\n'
                '    count[p.material_index] += 1\n'
                'hair = bpy.data.objects["Ada Hair"]\n'
                'shirt = bpy.data.materials["Ada Shirt"]\n'
                'bsdf = next(n for n in shirt.node_tree.nodes if n.type == "BSDF_PRINCIPLED")\n'
                'result = [before, slots, count, hair.parent.name, hair.parent_bone, '
                'sorted(o.name for o in bpy.data.objects if "Hair" in o.name), '
                '[round(c, 2) for c in bsdf.inputs["Base Color"].default_value[:3]]]')
    ok = isinstance(found, list) and len(found) == 7
    check("outfit: the skin, then a material each for shirt, pants and shoes; run again: "
          "recolored, no second set",
          ok and found[1] == found[0] + ["Ada Shirt", "Ada Pants", "Ada Shoes"], str(found))
    check("each has faces: skin (head, hands), shirt, pants, shoes",
          ok and len(found[2]) == 4 and min(found[2]) > 0, str(found[2] if ok else found))
    check("the hair rides on the bone head, one object",
          ok and found[3:6] == ["Ada Rig", "head", ["Ada Hair"]], str(found[3:6] if ok else found))
    check("the second call's color is the shirt's (#3b6ea5 is more blue than red)",
          ok and found[6][2] > found[6][0], str(found[6] if ok else found))
    # Where each piece is: the shirt's faces above the pants', the shoes' lowest; the hair on
    # top of the head and with it when the head nods.
    where = get('mesh, arm = bpy.data.objects["Ada"], bpy.data.objects["Ada Rig"]\n'
                'z = {}\n'
                'for p in mesh.data.polygons:\n'
                '    z.setdefault(mesh.data.materials[p.material_index].name, []).append('
                'p.center.z)\n'
                'mean = {k: round(sum(v) / len(v), 2) for k, v in z.items()}\n'
                'hair = bpy.data.objects["Ada Hair"]\n'
                'bpy.context.view_layer.update()\n'
                'top = max((mesh.matrix_world @ v.co).z for v in mesh.data.vertices)\n'
                'rest = hair.matrix_world.translation.copy()\n'
                'pb = arm.pose.bones["head"]\n'
                'pb.rotation_mode = "XYZ"\n'
                'pb.rotation_euler.x = math.radians(40)\n'
                'bpy.context.view_layer.update()\n'
                'moved = (hair.matrix_world.translation - rest).length\n'
                'pb.rotation_euler.x = 0\n'
                'result = [mean, round(rest.z, 2), round(top, 2), round(moved, 3)]')
    ok = isinstance(where, list) and isinstance(where[0], dict)
    check("the shirt is over the pants, the pants over the shoes",
          ok and where[0]["Ada Shirt"] > where[0]["Ada Pants"] > where[0]["Ada Shoes"],
          str(where))
    check("the hair sits at the top of the head and moves when the head nods",
          ok and abs(where[1] - where[2]) < 0.12 and where[3] > 0.01, str(where))
    bare = get('outfit("Ada", shirt=None, pants="#3a4a6a", shoes=None, hair=None)\n'
               'mesh = bpy.data.objects["Ada"]\n'
               'used = sorted({mesh.data.materials[p.material_index].name '
               'for p in mesh.data.polygons})\n'
               'result = [used, "Ada Hair" in bpy.data.objects]')
    check("None: bare skin there, no hair",
          bare == [["Ada Pants", "Ada Skin"], False], str(bare))
    again = get('figure("Ada")\n'
                'result = sorted(o.name for o in bpy.data.objects if "Hair" in o.name)')
    check("figure() again: the hair of the old one is gone with it", again == [], str(again))
    passed, text = failed('outfit(add("cube", None, "Box"))', "no rigged figure")
    check("not a figure: one line", passed, text)
    code, text = cli("check")
    get('mesh, arm = figure("Ada")\noutfit(mesh)\n'
        'camera((0, -5, 1.5), (0, 0, 1))\nlight("SUN", "Sun", 3, rot=(50, 0, 30))')
    code, text = cli("check")
    check("check: the default clothes are colors real cloth has (no albedo)",
          "albedo" not in codes(text), text.strip().replace("\n", " | ")[:300])


def test_terrain_edge():
    new_scene()
    found = get('def border(ob):\n'
                '    xs = [v.co for v in ob.data.vertices]\n'
                '    half = max(abs(c.x) for c in xs) - 1e-6\n'
                '    rim = [c.z for c in xs if abs(c.x) >= half or abs(c.y) >= half]\n'
                '    return [round(max(rim), 4), round(max(c.z for c in xs), 3)]\n'
                'a = terrain(size=100, height=20, seed=3, name="Open")\n'
                'b = terrain(size=100, height=20, seed=3, name="Range", edge=0.3)\n'
                'c = terrain(size=100, height=20, seed=3, name="Same", edge=0.0)\n'
                'same = all((u.co - v.co).length < 1e-6 for u, v in zip(a.data.vertices, '
                'c.data.vertices))\n'
                'result = [border(a), border(b), same]')
    ok = isinstance(found, list) and len(found) == 3
    check("terrain(): its border is as high as the hills there (an open sheet from the side)",
          ok and found[0][0] > 1.0, str(found))
    check("terrain(edge=0.3): the border is on the ground all round, the middle still high",
          ok and abs(found[1][0]) < 1e-3 and found[1][1] > 8.0, str(found))
    check("edge=0 is the terrain as before", ok and found[2] is True, str(found))
    passed, text = failed('terrain(edge=2)', "edge is 0 to 1")
    check("edge out of range: one line", passed, text)


def test_music():
    new_scene(48)
    found = get('result = [music("out/a.wav"), '
                'music("out/b.wav", ["sad+rain", ("happy+birds", 2), "+wind"], seconds=8), '
                'music("out/c.wav", "night", seconds=3, seed=1), '
                'music("out/d.wav", "night", seconds=3, seed=2)]')
    check("music(): as long as the scene (2 s), as asked (8 s)",
          found == [2.0, 8.0, 3.0, 3.0], str(found))
    facts = []
    for name in "abcd":
        try:
            with wave.open(os.path.join("out", name + ".wav"), "rb") as sound:
                raw = sound.readframes(sound.getnframes())
                facts.append([sound.getnchannels(), sound.getframerate(), sound.getsampwidth(),
                              round(sound.getnframes() / sound.getframerate(), 2), raw])
        except (OSError, wave.Error) as ex:
            facts.append(str(ex))
    ok = all(isinstance(row, list) for row in facts)
    check("each a WAV, 44.1 kHz, 16 bit, stereo",
          ok and all(row[:3] == [2, 44100, 2] for row in facts) and
          [row[3] for row in facts] == [2.0, 8.0, 3.0, 3.0],
          str([row[:4] if isinstance(row, list) else row for row in facts]))

    def peak(raw):
        return max(abs(int.from_bytes(raw[i:i + 2], "little", signed=True))
                   for i in range(0, len(raw), 2 * 97))

    check("with sound in it, at the volume asked (peak about 0.8), and not clipped",
          ok and all(0.5 * 32767 < peak(row[4]) <= 0.81 * 32767 for row in facts),
          str([peak(row[4]) for row in facts]) if ok else "")
    check("another seed is another tune, the same seed the same file",
          ok and facts[2][4] != facts[3][4] and
          get('music("out/e.wav", "night", seconds=3, seed=1)') == 3.0 and
          open(os.path.join("out", "e.wav"), "rb").read() ==
          open(os.path.join("out", "c.wav"), "rb").read())
    passed, text = failed('music("out/x.wav", "jolly")', "a mood is one of")
    check("an unknown mood: one line with the moods", passed, text)
    passed, text = failed('music("out/x.wav", "calm+traffic")', "an ambience is one of")
    check("an unknown ambience: one line", passed, text)
    passed, text = failed('music("out/x.mp3")', "a .wav file")
    check("not a .wav: one line", passed, text)


def test_join():
    new_scene(6)
    get('render_setup(160, 90, samples=1)\n'
        'add("cube", flat("Red", "#c0392b"), "Box")\n'
        'camera((4, -4, 3), (0, 0, 0))\n'
        'title_card("ONE", start=1, length=6, fade=0)')
    code, text = cli("render", "out/a", "--wait")
    check("frames of a first scene", code == 0, text[-200:])
    code, text = cli("video", "out/a", "out/a.mp4")
    check("its video", code == 0 and os.path.exists("out/a.mp4"), text[-200:])
    get('clear(9)\nrender_setup(160, 90, samples=1)\n'
        'add("sphere", flat("Blue", "#2f5d9a"), "Ball")\n'
        'camera((4, -4, 3), (0, 0, 0))\n'
        'result = music("out/m.wav", "calm", seconds=2)')
    code, text = cli("render", "out/b", "--wait")
    code, text = cli("video", "out/b", "out/b.mp4")
    check("a second scene, 9 frames", code == 0 and os.path.exists("out/b.mp4"), text[-200:])
    if not get('result = bool(bpy.app.build_options.codec_ffmpeg)'):
        return
    # With Blender's sequencer, and with an ffmpeg program where there is one (the default
    # then: a film of five minutes in seconds, not in more minutes than a step may take).
    import shutil
    rounds = [("0", "Blender")] + ([(None, "ffmpeg")] if shutil.which("ffmpeg") else [])
    for value, by in rounds:
        get('os.environ.pop("BLENDER_AI_FIRST_FFMPEG", None)' if value is None else
            'os.environ["BLENDER_AI_FIRST_FFMPEG"] = {!r}'.format(value))
        for name in ("out/film.mp4", "out/sound.mp4"):
            if os.path.exists(name):
                os.remove(name)
        code, text = cli("concat", "out/a.mp4", "out/b.mp4", "out/film.mp4")
        check("concat by " + by + ": one film of both, 15 frames, said in one line",
              code == 0 and "out/film.mp4, 15 frames" in text and "from 2 videos" in text, text)
        facts = get('clip = bpy.data.movieclips.load(os.path.abspath("out/film.mp4"))\n'
                    'result = [clip.frame_duration, list(clip.size), round(clip.fps, 2)]\n'
                    'bpy.data.movieclips.remove(clip)')
        check(by + ": the file has 15 frames in the size and at the rate of the first",
              facts == [15, [160, 90], 24.0], str(facts))
        left = get('result = [s.name for s in bpy.data.scenes]')
        check(by + ": no scene it cut in is left", isinstance(left, list) and len(left) == 1,
              str(left))
        if get('result = bool(getattr(bpy.app.build_options, "audaspace", True))'):
            code, text = cli("concat", "out/a.mp4", "out/b.mp4", "out/sound.mp4", "--audio",
                             "out/m.wav", "--fade", "0.1")
            plain = os.path.getsize("out/film.mp4")
            check(by + ": --audio --fade, the film with the music under it (a bigger file)",
                  code == 0 and os.path.exists("out/sound.mp4") and
                  os.path.getsize("out/sound.mp4") > plain, text)
            dark = get('import tempfile\n'
                       'with tempfile.TemporaryDirectory() as d:\n'
                       '    paths, n = _aif["_video_stills"](os.path.abspath("out/sound.mp4"), '
                       '[1, 4], d)\n'
                       '    result = [n] + [round(float(_aif["aif_pixels"](p)[:, :, :3].mean()), '
                       '3) for p in paths]')
            check(by + ": --fade, its first frame is black, the middle of the part is not",
                  isinstance(dark, list) and dark[0] == 15 and dark[1] < 0.02 < dark[2], str(dark))
    get('os.environ.pop("BLENDER_AI_FIRST_FFMPEG", None)')
    code, text = cli("concat", "out/a.mp4", "out/none.mp4", "out/x.mp4")
    check("a video that is not there: one line, no film", code == 1 and
          "no video out/none.mp4" in text and not os.path.exists("out/x.mp4"), text)
    code, text = cli("concat", "out/a.mp4")
    check("one name alone: how to call it", code == 1 and "VIDEO" in text, text)
    code, text = cli("concat", "out/a.mp4", "out/b.mp4", "out/a.mp4")
    check("the film may not be one of its parts", code == 1 and "another name" in text, text)


def test_doctor_devices(blender):
    # What Cycles can render on, asked the way use_gpu() asks; doctor must name the same. On
    # a Mac with Metal it said "no GPU device": it read the kinds from an enum Blender fills
    # only when asked.
    want = get('prefs = bpy.context.preferences.addons["cycles"].preferences\n'
               'before = prefs.compute_device_type\n'
               'out = []\n'
               'for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):\n'
               '    try:\n'
               '        prefs.compute_device_type = kind\n'
               '    except TypeError:\n'
               '        continue\n'
               '    prefs.get_devices()\n'
               '    out += [kind + " " + d.name for d in prefs.devices if d.type == kind]\n'
               'try:\n'
               '    prefs.compute_device_type = before\n'
               'except TypeError:\n'
               '    pass\n'
               'result = sorted(set(out))')
    code, text = cli("doctor", "--blender", blender)
    line = next((row for row in text.splitlines() if " cycles: " in row), "")
    if not isinstance(want, list):
        check("the devices of Cycles can be asked", False, str(want))
    elif want:
        check("doctor names the GPU Cycles has here: " + ", ".join(want),
              all(name in line for name in want), line or text[-300:])
    else:
        check("doctor: no GPU device for Cycles here, as Blender says",
              "no GPU device" in line or "devices not known" in line or
              "does not render" in line, line or text[-300:])


def test_help():
    code, text = cli("help", "output")
    check("help output: concat", code == 0 and "\n  concat VIDEO ... FILE" in text, text[:200])
    for name, start_ in (("outfit", "outfit(fig"), ("music", "music(path"),
                         ("chase", "chase(target"), ("terrain", "terrain(size")):
        code, text = cli("help", name)
        check("help " + name, code == 0 and text.startswith(start_), text[:200])
    code, text = cli("help", "chase")
    check("help chase says ahead", "ahead" in text, text)
    code, text = cli("help", "terrain")
    check("help terrain says edge", "edge" in text, text)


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
            for test in (test_sky_is_no_ground, test_light_in_fog, test_gait_stands,
                         test_chase_ahead, test_shot_front_and_head, test_outfit,
                         test_terrain_edge, test_music, test_join, test_help):
                test()
            test_doctor_devices(blender)
        finally:
            os.chdir(HERE)
            stop(process)
            reader.join(10)
        test_output(lines)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
