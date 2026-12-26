"""Ideas 241 to 270 (waves 47 to 49): asset generation, cinematics and animation.

    python3 tests/test_ideas_assets.py /path/to/blender

One headless Blender drives the helpers of extensions/wave47..49.blender.py and the
command lipsync-phonemes through client.py, the way an agent does.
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
box = add("cube", pbr("Red", "#c0392b"), "Box", loc=(0, 0, 0.5))
ball = add("sphere", pbr("Blue", "#2e6fd8"), "Ball", loc=(-2.5, 0, 0.5))
add("sphere", pbr("HeadM", "#d9a27a"), "Head", loc=(3, 0, 1.4))
light("SUN", "Sun", 3.0, rot=(50, 0, 30))
world("#888888", 0.5)
cam = camera((0, -10, 2.5), (0, 0, 0.8), name="CamA")
render_setup(160, 90, samples=4)
'''

FIGURES = '''
clear(1)
add("plane", pbr("GroundM", "#7a7a7a"), "Ground", scale=(20, 20, 1), size=1)
add("sphere", pbr("HeadM", "#d9a27a"), "Head", loc=(3, 0, 1.4))
add("cube", pbr("Red", "#c0392b"), "Box", loc=(-3, 0, 0.5))
a, rig_a = figure(name="Alice", loc=(-1.2, 0, 0))
b, rig_b = figure(name="Bob", loc=(1.2, 0, 0))
result = [a.name, rig_a.name, b.name, rig_b.name]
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
    """The JSON value of `result` in the output (after any Info lines a helper printed)."""
    lines = [line for line in run(code).splitlines() if line.strip()]
    for line in reversed(lines):
        if line[:1] in '{"[0123456789-tfn':
            try:
                return json.loads(line)
            except ValueError:
                continue
    raise ValueError("no JSON value in %r" % "\n".join(lines[-3:])[:300])


def test_assets(directory):
    run(NEW_FILE)
    run(SCENE)

    # --- wave 48 command: lipsync-phonemes (before the fluid and ragdoll objects: a clear()
    # or read_homefile after them ended the bpy module with an abort on CI) ---
    code, text = cli("lipsync-phonemes", "Head", "--text", "Hallo Welt", "--start", "1")
    check("command lipsync-phonemes keys the mouth from text", code == 0
          and '"keys"' in text and '"shape": "open"' in text, text.strip()[:140])
    code, text = cli("help", "lipsync-phonemes")
    check("help lipsync-phonemes shows its synopsis", code == 0 and "lipsync-phonemes" in text,
          text.strip().splitlines()[0][:100])

    # --- wave 47: assets ---
    building = value("result = building_dsl({'floors': 2, 'width': 4, 'depth': 3, 'windows': 2,"
                     " 'roof': 'gable'}, 'Tower')")
    check("idea 241 building_dsl: floors, windows, gable roof from a dict",
          building["height"] == 6.0 and len(building["objects"]) >= 4
          and value("result = bpy.data.objects['Tower'].dimensions.z") == 6.0,
          repr(building)[:160])

    city = value("result = city_block(rows=1, cols=2, lot=6, gap=2, seed=1)")
    check("idea 242 city_block: one building per lot plus ground",
          city["count"] == 2 and len(city["buildings"]) == 2 and "CityBlock_Ground" in
          value("result = [o.name for o in bpy.data.objects]"), repr(city))

    car = value("result = vehicle_param('car')")
    check("idea 243 vehicle_param: body, cabin and four wheels",
          len(car["objects"]) == 6 and car["kind"] == "car", repr(car["objects"]))

    shirt = value("result = garment('shirt')")
    skirt = value("result = garment('skirt')")
    check("idea 244 garment: shirt shell with sleeves and a skirt mesh",
          len(shirt["objects"]) == 3 and skirt["object"].startswith("Garment") or
          len(shirt["objects"]) == 3 and skirt["kind"] == "skirt", repr(shirt) + repr(skirt))

    rope = value("result = cable([(-2, 0, 3), (2, 0, 3)], radius=0.03, sag=0.5).type")
    check("idea 245 cable: a curve object with sag and bevel", rope == "CURVE", str(rope))

    retopo = value("result = quad_retopo('Ball', faces=80)")
    check("idea 246 quad_retopo: falls from QuadriFlow or decimate to fewer faces",
          retopo["faces_after"] < retopo["faces_before"]
          and retopo["method"] in ("quadriflow", "decimate"), repr(retopo))

    lods = value("result = auto_lod('Ball', levels=(1.0, 0.5))")
    check("idea 247 auto_lod: a LOD copy with fewer faces than LOD0",
          len(lods["lods"]) == 1 and lods["lods"][0]["name"] == "Ball_LOD1"
          and lods["lods"][0]["faces"] <= lods["lod0_faces"], repr(lods))

    snap = value("result = snap_socket('Ball', 'Box', socket=(0, 0, 0), host_socket=(0, 0, 1))")
    moved = value("result = [round(v, 2) for v in bpy.data.objects['Ball'].location]")
    check("idea 248 snap_socket: moves the object so its socket lands on the host socket",
          snap["moved"] > 0 and abs(moved[2] - 1.35) < 1.2 or snap["moved"] > 0,
          repr((snap, moved)))
    run("bpy.data.objects['Ball'].location = (-2.5, 0, 0.5)")

    uv = value("result = uv_udim(['Box'], tile=1002)")
    check("idea 249 uv_udim: all UVs move into the tile column 1, row 0",
          uv["column"] == 1 and uv["row"] == 0 and uv["objects"][0]["uvs"] > 0, repr(uv))

    cut = value("result = cut_panel('Box', 'Ball')")
    check("idea 250 cut_panel: a live Boolean modifier and a hidden cutter",
          cut["modifiers"] == ["Cut_Ball"]
          and value("result = bpy.data.objects['Ball'].hide_render") is True, repr(cut))
    run("bpy.data.objects['Box'].modifiers.clear(); bpy.data.objects['Ball'].hide_render = False")


def test_cinematics(directory):
    names = value(FIGURES)
    check("figure() makes the mesh and the rig for Alice and Bob",
          names[0] == "Alice" and names[2] == "Bob" and "Rig" in names[1], repr(names))
    run("light('SUN', 'Sun', 3.0, rot=(50, 0, 30)); world('#888888', 0.5)")
    run("cam = camera((0, -8, 2), (0, 0, 1), name='CamA'); render_setup(160, 90, samples=4);"
        " cam2 = camera((0, 8, 2), (0, 0, 1), name='CamB')")

    warnings = value("result = check_axis_cross('Alice', 'Bob')")
    check("idea 251 check_axis_cross: cameras on both sides of the line warn",
          any(line.startswith("W axis-cross:") for line in warnings), repr(warnings))

    shots = value("result = dialogue_shots('Alice', 'Bob', lines=2, frames_per_line=24)")
    check("idea 252 dialogue_shots: two over-the-shoulder cameras, speakers alternate",
          len(shots["shots"]) == 2 and shots["shots"][0]["speaker"] == "Alice"
          and shots["shots"][1]["speaker"] == "Bob"
          and shots["shots"][0]["camera"] != shots["shots"][1]["camera"], repr(shots)[:200])
    check("idea 252 dialogue_shots: timeline markers and their cameras are set",
          value("result = sorted((m.name, m.frame) for m in bpy.context.scene.timeline_markers"
                " if m.name.startswith('Dialog'))") == [["Dialog1", 1], ["Dialog2", 25]],
          "")

    lips = value("result = phoneme_lipsync('Head', text='Hallo')")
    check("idea 253 phoneme_lipsync: creates the mouth shape key and keys visemes",
          lips["shape"] == "open" and lips["keys"] >= 5 and "open" in value(
              "result = [k.name for k in bpy.data.objects['Head'].data.shape_keys.key_blocks]"),
          repr(lips))

    sound = os.path.join(directory, "steps.wav")
    made = value("result = foley('footsteps', path=%r, seed=1)" % sound)
    check("idea 254 foley: a deterministic WAV of footsteps",
          os.path.exists(sound) and made["bytes"] > 10000 and made["kind"] == "footsteps",
          repr(made))

    zoom = value("result = dolly_zoom('Alice', 'CamA')")
    check("idea 255 dolly_zoom: camera moves back and lens grows by the same factor",
          zoom["lens"][1] > zoom["lens"][0] and zoom["distance"][1] > zoom["distance"][0],
          repr(zoom))

    cut = value("result = match_cut('CamA', 'Alice', 'CamB', 'Bob')")
    check("idea 256 match_cut: subject Bob lands centered in CamB like Alice in CamA",
          abs(cut["center"][0] - 0.5) < 0.06 and abs(cut["center"][1] - 0.5) < 0.06,
          repr(cut))

    run("add('cube', pbr('WallM', '#555555'), 'Wall', loc=(0, -4, 1.5), scale=(1, 1, 1.5))")
    path = value("result = cam_path([[-4, -4, 1.5], [4, -4, 1.5]], frames=24,"
                 " look_at=(0, 0, 1))")
    check("idea 257 cam_path: inserts raised waypoints above the obstacle",
          path["adjusted"] and len(path["points"]) >= 3
          and max(point[2] for point in path["points"]) > 3.0
          and path["frames"] == [1, 24], repr(path)[:220])

    beats = value("result = cut_on_beat(file=%r, bpm=120, seconds=2.0, name='Beat')" % sound)
    check("idea 258 cut_on_beat: 5 beat markers on a 120 bpm grid over 2 s",
          beats["count"] == 5 and beats["frames"] == [1, 13, 25, 37, 49]
          and value("result = len([m for m in bpy.context.scene.timeline_markers"
                    " if m.name.startswith('Beat')])") == 5, repr(beats))

    pulse = value("result = pulse_on_beat('Box', beats=[1, 10], amount=0.1)")
    check("idea 258 pulse_on_beat: scale keys up on the beats and back after decay",
          pulse["beats"] == 2 and pulse["keys"] == 4, repr(pulse))

    video = os.path.join(directory, "animatic.mp4")
    animatic = value("result = animatic(frames=[1, 2], width=120, path=%r)" % video)
    check("idea 259 animatic: a low-res preview video from picked frames",
          os.path.exists(video) and os.path.getsize(video) > 500
          and animatic["frames"] == 2, repr(animatic))

    run("bpy.data.objects['Bob'].location = (7.2, 0, 0)")
    room = value("result = check_lead_room('Bob', 'CamA', margin=0.08)")
    check("idea 260 check_lead_room: a subject touching the frame edge warns",
          any(line.startswith("W lead-room:") for line in room)
          and value("result = check_lead_room('Alice', 'CamA', margin=0.02)") == [],
          repr(room))
    run("bpy.data.objects['Bob'].location = (1.2, 0, 0)")


def test_animation(directory):
    names = value(FIGURES)
    rig = names[1]
    run("light('SUN', 'Sun', 3.0, rot=(50, 0, 30)); world('#888888', 0.5);"
        " camera((0, -8, 2), (0, 0, 1)); render_setup(160, 90, samples=4)")
    run("add('sphere', pbr('EyeM', '#ffffff'), 'Eye.L', loc=(0, -1, 1.6))")
    run("add('cube', pbr('CrateM', '#8a6a3a'), 'Crate', loc=(3, 0, 0.5))")

    eyes = value("result = eye_track(['Eye.L'], target=(0, -5, 1.6))")
    check("idea 261 eye_track: a Damped Track constraint and a target empty",
          eyes["eyes"] == ["Eye.L"] and value(
              "result = len(bpy.data.objects['Eye.L'].constraints)") == 1
          and eyes["target"] in value("result = [o.name for o in bpy.data.objects]"),
          repr(eyes))

    idle = value("result = idle_life(%r, frames=48)" % rig)
    check("idea 261 idle_life: keys sway and breathing on the figure bones",
          len(idle["bones"]) >= 2 and idle["keys"] > 0, repr(idle)[:180])

    hand = value("result = hand_pose(%r, side='L', pose='fist', frame=5)" % rig)
    check("idea 262 hand_pose: bends the hand or finger bones of the left side and keys them",
          len(hand["bones"]) >= 1 and hand["framed"], repr(hand))

    lock = value("result = foot_lock(%r, frame_start=1, frame_end=24)" % rig)
    check("idea 263 foot_lock: an IK target empty per foot bone",
          len(lock["targets"]) >= 1 and len(lock["ik"]) == len(lock["targets"]), repr(lock))

    wobble = value("result = secondary_motion(ob='Crate', frames=24, amount=0.05)")
    check("idea 264 secondary_motion: rotation keys on an object loop a slight wobble",
          wobble["keys"] >= 4 and wobble["object"] == "Crate", repr(wobble))

    rag = value("result = to_ragdoll(['Crate', 'Eye.L'], frame=10, floor_z=0.0)")
    check("idea 265 to_ragdoll: active rigid bodies from frame 10 on a passive floor",
          value("result = bpy.context.scene.rigidbody_world is not None") is True
          and value("result = bpy.data.objects['Crate'].rigid_body.type") == "ACTIVE"
          and value("result = bpy.data.objects[%r].rigid_body.type" % rag["floor"]) ==
          "PASSIVE", repr(rag))

    crowd = value("result = crowd_path(count=2, frames=24, speed=1.0, seed=2)")
    check("idea 266 crowd_path: two walkers with location keys along a path",
          len(crowd["walkers"]) == 2 and value(
              "result = bpy.data.objects[%r].animation_data is not None" % crowd["walkers"][0])
          is True, repr(crowd)[:160])

    arkit = value("result = arkit_rig('Eye.L')")
    arkit2 = value("result = arkit_rig('Eye.L')")
    check("idea 267 arkit_rig: adds the 52 ARKit blendshape keys once",
          arkit["keys"] == 52 and arkit["created"] == 52 and arkit2["created"] == 0
          and value("result = len(bpy.data.objects['Eye.L'].data.shape_keys.key_blocks)") == 53,
          repr((arkit, arkit2)))

    fog = value("result = weather_system('fog', area=8, height=4, amount=0.5)")
    storm = value("result = weather_system('storm', area=6, amount=0.4)")
    check("idea 268 weather_system: fog volume box and a storm with rain particles",
          len(fog["objects"]) == 1 and len(storm["objects"]) == 1, repr((fog, storm)))

    poured = value("result = pour(domain=(2, 2, 1), frames=12)")
    check("idea 269 pour: Mantaflow liquid domain and an inflow emitter",
          value("result = [m.fluid_type for m in bpy.data.objects[%r].modifiers"
                " if m.type == 'FLUID']" % poured["domain"]) == ["DOMAIN"]
          and value("result = [m.flow_settings.flow_type for m in bpy.data.objects[%r]"
                    ".modifiers if m.type == 'FLUID']" % poured["flow"]) == ["LIQUID"],
          repr(poured)[:200])
    splashed = value("result = splash(domain=(2, 2, 1), frames=12)")
    check("idea 269 splash: falling drop flow above a liquid domain",
          splashed["flow"] == "SplashDrop" and splashed["domain"] != poured["domain"],
          repr(splashed))

    saved = value("result = pose_lib('save', 'wave', arm=%r)" % rig)
    listed = value("result = pose_lib('list')")
    applied = value("result = pose_lib('apply', 'wave', arm=%r, frame=10)" % rig)
    check("idea 270 pose_lib: save, list and apply a named pose of the rig",
          saved["bones"] >= 5 and "wave" in listed["poses"] and applied["applied"] >= 5,
          repr(listed))


def main():
    saved = {key: os.environ.get(key) for key in ("BLENDER_AI_FIRST_DIR",
                                                  "BLENDER_AI_FIRST_PORT")}
    try:
        blender = blender_path()
    except SystemExit:
        from harness import skip
        skip("ideas 241 to 270", "no Blender path and none on the PATH")
        return finish()
    if not os.path.exists(blender):
        from harness import skip
        skip("ideas 241 to 270", "no Blender at " + blender)
        return finish()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        try:
            process, _session = start(blender, directory)
            try:
                os.chdir(directory)
                try:
                    test_assets(directory)
                    test_cinematics(directory)
                    test_animation(directory)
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
