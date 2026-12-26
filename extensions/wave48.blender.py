# Wave 48 (ideas 251 to 260): cinematics.
REFERENCE = """\
  check_axis_cross(a=None, b=None)   idea 251: 180-degree rule check, warnings "W axis-cross: ..."
  dialogue_shots(a=None, b=None, lines=2, lens=50, distance=2.4)   idea 252: over-the-shoulder shots for a dialogue
  phoneme_lipsync(ob=None, text=None, visemes=None, start=None, strength=1.0)   idea 253: viseme keyframes on the mouth shape key
  foley(kind="footsteps", path=None, seed=0, seconds=None)   idea 254: procedural foley sound as WAV
  dolly_zoom(subject=None, camera=None, factor=1.6, frame_start=None, frame_end=None)   idea 255: dolly zoom (Vertigo)
  match_cut(camera_a=None, subject_a=None, camera_b=None, subject_b=None)   idea 256: frame subject B like subject A
  cam_path(points=None, frames=48, lens=35, look_at=None, clearance=0.3)   idea 257: collision-free camera path
  cut_on_beat(file=None, bpm=None, name="Beat")   idea 258: timeline markers on beats
  pulse_on_beat(ob=None, file=None, beats=None, amount=0.08)   idea 258: scale pulses on beats
  animatic(frames=None, step=4, width=320, path=None, audio=None)   idea 259: low-res preview video of the timeline
  check_lead_room(subject=None, camera=None, margin=0.05, gaze=None)   idea 260: negative space / gaze room, "W lead-room: ..."
"""
_VISEME_OPEN = {"a": 1.0, "e": 0.6, "i": 0.3, "o": 0.8, "u": 0.5, "y": 0.35,
                "m": 0.0, "b": 0.0, "p": 0.0, "f": 0.15, "v": 0.15, "w": 0.3,
                "l": 0.45, "r": 0.4, "s": 0.2, "t": 0.3, "d": 0.3, "n": 0.25,
                "k": 0.4, "g": 0.4, "h": 0.6, "c": 0.25, "j": 0.35, "z": 0.2}


def _idea_wav_mono(path):
    """(samples as floats -1..1, sample rate) of a WAV file (first channel)."""
    import struct
    import wave
    with wave.open(os.path.abspath(path), "rb") as fh:
        rate = fh.getframerate()
        channels = fh.getnchannels()
        width = fh.getsampwidth()
        frames = fh.readframes(fh.getnframes())
    if width == 1:
        values = [(byte - 128) / 128.0 for byte in frames]
    elif width == 2:
        count = len(frames) // 2
        values = [v / 32768.0 for v in struct.unpack("<{:d}h".format(count), frames[:count * 2])]
    elif width == 4:
        count = len(frames) // 4
        values = [v / 2147483648.0
                  for v in struct.unpack("<{:d}i".format(count), frames[:count * 4])]
    else:
        raise ValueError("WAV with {:d} byte samples not supported".format(width))
    if channels > 1:
        values = values[::channels]
    return values, rate


def _idea_project(cam, point):
    """(u, v, depth) of a world point in the camera frame (u, v from the bottom left)."""
    from bpy_extras.object_utils import world_to_camera_view
    uv = world_to_camera_view(bpy.context.scene, cam, Vector(point))
    return float(uv[0]), float(uv[1]), float(uv[2])


def _idea_framing(cam, ob):
    """Screen rectangle of an object's bounding box in a camera: {u0, v0, u1, v1, depth}."""
    box = _ideas_bbox(ob)
    corners = [(x, y, z) for x in (box[0], box[3]) for y in (box[1], box[4])
               for z in (box[2], box[5])]
    us, vs, ds = [], [], []
    for corner in corners:
        u, v, depth = _idea_project(cam, corner)
        us.append(u)
        vs.append(v)
        ds.append(depth)
    return {"u0": min(us), "v0": min(vs), "u1": max(us), "v1": max(vs),
            "depth": sum(ds) / len(ds)}


def _idea_center(ob):
    box = _ideas_bbox(ob)
    return Vector(((box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0, (box[2] + box[5]) / 2.0))


def _idea_named(value):
    return bpy.data.objects.get(value) if isinstance(value, str) else value


def _idea_largest_mesh(exclude=()):
    meshes = [ob for ob in _ideas_objs() if ob not in exclude]
    if not meshes:
        return None
    def volume(ob):
        box = _ideas_bbox(ob)
        return (box[3] - box[0]) * (box[4] - box[1]) * (box[5] - box[2])
    return max(meshes, key=volume)


def check_axis_cross(a=None, b=None):
    """Idea 251: 180-degree rule check. Looks at the cameras of the scene (or the active
    one) as they see the line from subject a to subject b: cameras that jump to the other
    side of that line cross the axis. Returns warning lines "W axis-cross: ..."."""
    first, second = _idea_named(a), _idea_named(b)
    if first is None or second is None:
        meshes = sorted(_ideas_objs(), key=lambda ob: ob.name)
        if len(meshes) < 2:
            return []
        first, second = meshes[0], meshes[1]
    p, q = _idea_center(first), _idea_center(second)
    line = Vector((q.x - p.x, q.y - p.y, 0.0))
    if line.length < 1e-6:
        return []
    line.normalize()
    cams = [ob for ob in bpy.context.scene.objects if ob.type == 'CAMERA']
    cams.sort(key=lambda ob: ob.name)
    scenes = [bpy.context.scene.camera] if bpy.context.scene.camera else []
    ordered = scenes + [cam for cam in cams if cam not in scenes]
    warnings = []
    last_side = None
    last_name = None
    for cam in ordered:
        if not cam:
            continue
        c = cam.matrix_world.translation
        side = line.x * (c.y - p.y) - line.y * (c.x - p.x)
        if abs(side) < 0.05:
            warnings.append("W axis-cross: camera {:s} sits on the line between {:s} and "
                            "{:s}".format(cam.name, first.name, second.name))
            continue
        sign = 1 if side > 0 else -1
        if last_side is not None and sign != last_side:
            warnings.append("W axis-cross: camera {:s} crosses the axis from {:s} "
                            "(line {:s} -> {:s})".format(cam.name, last_name, first.name,
                                                         second.name))
        last_side, last_name = sign, cam.name
    return warnings


def dialogue_shots(a=None, b=None, lines=2, lens=50, distance=2.4, frames_per_line=48,
                   name="Dialog", head=1.55):
    """Idea 252: automatic dialogue coverage. For each line one over-the-shoulder camera:
    behind the listener, looking at the speaker's head; the speaker alternates A / B.
    Adds timeline markers and keys nothing else. Returns {shots: [{camera, speaker,
    listener, frame}]}."""
    first, second = _idea_named(a), _idea_named(b)
    if first is None or second is None:
        meshes = sorted(_ideas_objs(), key=lambda ob: ob.name)
        if len(meshes) < 2:
            raise ValueError("dialogue_shots: give two objects a and b (or have two meshes)")
        first, second = meshes[0], meshes[1]
    scene = bpy.context.scene
    start = scene.frame_start
    shots = []
    for index in range(int(lines)):
        speaker, listener = (first, second) if index % 2 == 0 else (second, first)
        sp = _idea_center(speaker)
        li = _idea_center(listener)
        sp.z = (sp.z * 0.3) + head * ((_ideas_bbox(speaker)[5] or 0.0) / 1.8) * 0.7
        sp.z = max(_ideas_bbox(speaker)[2] + 0.5, min(_ideas_bbox(speaker)[5], head))
        li.z = max(_ideas_bbox(listener)[2] + 0.5, min(_ideas_bbox(listener)[5], head))
        toward = li - sp
        toward.z = 0.0
        if toward.length < 1e-6:
            toward = Vector((0.0, 1.0, 0.0))
        toward.normalize()
        side = Vector((-toward.y, toward.x, 0.0)) * (0.35 if index % 2 == 0 else -0.35)
        behind = li + toward * min(distance, 0.9) + Vector((0.0, 0.0, 0.12))
        loc = behind + side
        cam = camera(tuple(loc), tuple(sp), lens=lens, name="{:s}{:d}".format(name, index + 1))
        frame = start + index * int(frames_per_line)
        marker = scene.timeline_markers.new("{:s}{:d}".format(name, index + 1), frame=frame)
        marker.camera = cam
        shots.append({"camera": cam.name, "speaker": speaker.name,
                      "listener": listener.name, "frame": frame})
    if shots:
        scene.camera = bpy.data.objects.get(shots[0]["camera"]) or scene.camera
        scene.frame_end = max(scene.frame_end, start + len(shots) * int(frames_per_line) - 1)
    return {"shots": shots, "lines": len(shots)}


def phoneme_lipsync(ob=None, text=None, visemes=None, start=None, strength=1.0,
                    shape="open", frames_per_letter=1.4):
    """Idea 253: viseme lipsync. text ("Hallo Welt") or visemes [(seconds, openness)] are
    keyed as value of the mouth shape key `shape` (created on the mesh when missing).
    Letters map to mouth openness (a 1.0, e 0.6, i 0.3, o 0.8, u 0.5, m/b/p 0.0, space 0).
    Returns {object, shape, keys, frames}."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    target = _idea_named(ob)
    if target is None:
        meshes = [item for item in _ideas_objs() if item.data is not None]
        if not meshes:
            raise ValueError("phoneme_lipsync: no mesh object")
        target = meshes[0]
    holder = target
    keys = target.data.shape_keys if target.type == 'MESH' else None
    if keys is None or shape not in keys.key_blocks:
        owner = target.get("aif_face") or target.name.replace(" Rig", "")
        mouth = bpy.data.objects.get(owner + " Mouth")
        if mouth is not None and mouth.data.shape_keys and shape in mouth.data.shape_keys.key_blocks:
            holder = mouth
            keys = mouth.data.shape_keys
        elif target.type == 'MESH' and target.data is not None:
            holder = target
            if target.data.shape_keys is None:
                target.shape_key_add(name="Basis")
            keys = target.data.shape_keys
            if shape not in keys.key_blocks:
                target.shape_key_add(name=shape)
        else:
            raise ValueError("phoneme_lipsync: {:s} has no mouth shape key {!r}".format(
                target.name, shape))
    start = scene.frame_start if start is None else int(start)
    timeline = []
    if visemes is not None:
        for item in visemes:
            seconds, value = item[0], item[1]
            timeline.append((int(round(float(seconds) * fps)), float(value)))
    else:
        spoken = str(text or "Hallo")
        for index, letter in enumerate(spoken):
            openness = _VISEME_OPEN.get(letter.lower(), 0.3 if letter.isalpha() else 0.0)
            timeline.append((int(round(index * frames_per_letter)), openness))
        timeline.append((int(round(len(spoken) * frames_per_letter)) + 1, 0.0))
    block = keys.key_blocks[shape]
    for offset, openness in timeline:
        block.value = max(0.0, min(1.0, openness)) * float(strength)
        block.keyframe_insert("value", frame=start + offset)
    block.value = 0.0
    return {"object": holder.name, "shape": shape, "keys": len(timeline),
            "frames": [start, start + timeline[-1][0]]}


def _idea_foley_samples(kind, seconds, rate, rng):
    """Deterministic procedural samples for one foley kind."""
    import math
    total = int(rate * seconds)
    out = [0.0] * total

    def add_thud(at, length, pitch, gain):
        begin = int(at * rate)
        count = int(length * rate)
        for i in range(count):
            index = begin + i
            if index >= total or index < 0:
                continue
            t = i / float(rate)
            envelope = math.exp(-t * (28.0 / max(0.05, length)))
            tone = math.sin(6.283185307 * pitch * t)
            noise = rng.uniform(-1.0, 1.0)
            out[index] += gain * envelope * (0.75 * tone + 0.35 * noise)

    if kind in ("thud", "footsteps"):
        if kind == "thud":
            add_thud(0.01, min(seconds, 0.5), 68.0, 0.9)
        else:
            at = 0.0
            step = min(0.55, seconds / 3.0)
            while at + 0.15 < seconds:
                add_thud(at, 0.28, rng.uniform(55.0, 95.0), rng.uniform(0.55, 0.9))
                at += step * rng.uniform(0.85, 1.15)
    elif kind == "whoosh":
        smooth = 0.0
        for i in range(total):
            t = i / float(max(1, total - 1))
            envelope = math.sin(3.1415926535 * t) ** 2
            smooth = 0.86 * smooth + 0.14 * rng.uniform(-1.0, 1.0)
            out[i] = 0.8 * envelope * smooth * 3.0
    elif kind == "chime":
        for frequency, gain in ((523.25, 0.5), (659.25, 0.35), (783.99, 0.3), (1046.5, 0.2)):
            for i in range(total):
                t = i / float(rate)
                out[i] += gain * math.exp(-t * 3.5) * math.sin(6.283185307 * frequency * t)
    elif kind == "splash":
        for i in range(total):
            t = i / float(rate)
            envelope = (1.0 - math.exp(-t * 90.0)) * math.exp(-t * 8.0)
            out[i] = 0.75 * envelope * rng.uniform(-1.0, 1.0)
    elif kind == "rain":
        for i in range(total):
            out[i] = rng.uniform(-0.25, 0.25)
    else:
        raise ValueError("foley: kind thud, footsteps, whoosh, chime, splash or rain, "
                         "not {:r}".format(kind))
    peak = max(1e-6, max(abs(v) for v in out))
    return [max(-1.0, min(1.0, v / peak * 0.92)) for v in out]


def foley(kind="footsteps", path=None, seed=0, seconds=None, rate=22050):
    """Idea 254: procedural foley sounds (thud, footsteps, whoosh, chime, splash, rain)
    written as a 16-bit mono WAV, deterministic for a seed. Returns {path, kind,
    seconds, rate, bytes}."""
    import random as _random
    import struct
    import wave
    lengths = {"thud": 0.4, "footsteps": 1.6, "whoosh": 0.8, "chime": 0.9, "splash": 0.7,
               "rain": 2.0}
    kind = str(kind).lower()
    if kind not in lengths:
        raise ValueError("foley: kind thud, footsteps, whoosh, chime, splash or rain, "
                         "not {:r}".format(kind))
    seconds = float(lengths[kind] if seconds is None else seconds)
    samples = _idea_foley_samples(kind, seconds, int(rate), _random.Random(int(seed)))
    if path is None:
        path = os.path.join(_ideas_session_dir(), "foley", "{:s}-{:d}.wav".format(kind, int(seed)))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(os.path.abspath(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(int(rate))
        fh.writeframes(b"".join(struct.pack("<h", int(v * 32767)) for v in samples))
    return {"path": os.path.abspath(path), "kind": kind, "seconds": round(seconds, 2),
            "rate": int(rate), "bytes": os.path.getsize(os.path.abspath(path))}


def dolly_zoom(subject=None, camera=None, factor=1.6, frame_start=None, frame_end=None,
               name="DollyZoom"):
    """Idea 255: Vertigo effect: the camera moves back by factor while the lens grows by
    the same factor, so the subject keeps its size and the background stretches. Keys
    camera location and lens. Returns {camera, distance, lens, frames}."""
    scene = bpy.context.scene
    cam = _idea_named(camera) or scene.camera
    subj = _idea_named(subject) or _idea_largest_mesh(exclude=(cam,) if cam else ())
    if subj is None:
        raise ValueError("dolly_zoom: no subject object in the scene")
    if cam is None:
        cam = globals()["camera"]((0.0, -6.0, 1.5), (0.0, 0.0, 1.0), name=name)
        scene.camera = cam
    start = scene.frame_start if frame_start is None else int(frame_start)
    end = scene.frame_end if frame_end is None else int(frame_end)
    if end <= start:
        end = start + 48
    factor = float(factor)
    center = _idea_center(subj)
    place = cam.matrix_world.translation.copy()
    away = place - center
    distance = max(0.2, away.length)
    away.normalize()
    lens = float(cam.data.lens)
    cam.location = place
    cam.keyframe_insert("location", frame=start)
    cam.data.lens = lens
    cam.data.keyframe_insert("lens", frame=start)
    cam.location = center + away * (distance * factor)
    cam.keyframe_insert("location", frame=end)
    cam.data.lens = lens * factor
    cam.data.keyframe_insert("lens", frame=end)
    scene.frame_end = max(scene.frame_end, end)
    return {"camera": cam.name, "subject": subj.name,
            "distance": [round(distance, 3), round(distance * factor, 3)],
            "lens": [round(lens, 2), round(lens * factor, 2)], "frames": [start, end]}


def match_cut(camera_a=None, subject_a=None, camera_b=None, subject_b=None):
    """Idea 256: match cut. Camera B is moved, turned, shifted and zoomed so subject B
    appears at the same place and size in frame as subject A does in camera A. Returns
    {camera, subject, center: [u, v], size: [w, h]}."""
    scene = bpy.context.scene
    cam_a = _idea_named(camera_a) or scene.camera
    cams = [ob for ob in scene.objects if ob.type == 'CAMERA']
    if cam_a is None and cams:
        cam_a = cams[0]
    cam_b = _idea_named(camera_b)
    if cam_b is None:
        others = [ob for ob in cams if ob != cam_a]
        cam_b = others[0] if others else None
    if cam_a is None or cam_b is None:
        raise ValueError("match_cut: give two cameras (camera_a, camera_b)")
    subj_a = _idea_named(subject_a) or _idea_largest_mesh(exclude=(cam_a, cam_b))
    subj_b = _idea_named(subject_b) or _idea_largest_mesh(exclude=(cam_a, cam_b, subj_a))
    if subj_a is None or subj_b is None:
        raise ValueError("match_cut: give two subjects (subject_a, subject_b)")
    fa = _idea_framing(cam_a, subj_a)
    size_a = max(fa["u1"] - fa["u0"], fa["v1"] - fa["v0"], 1e-4)
    center_b = _idea_center(subj_b)
    place = cam_b.matrix_world.translation.copy()
    away = place - center_b
    dist = max(0.2, away.length)
    away.normalize()
    fb = _idea_framing(cam_b, subj_b)
    size_b = max(fb["u1"] - fb["u0"], fb["v1"] - fb["v0"], 1e-4)
    new_dist = max(0.2, min(500.0, dist * (size_b / size_a)))
    cam_b.location = center_b + away * new_dist
    direction = (center_b - cam_b.location).normalized()
    cam_b.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    aspect = scene.render.resolution_x / float(max(1, scene.render.resolution_y))
    cam_b.data.shift_x = 0.0
    cam_b.data.shift_y = 0.0
    bpy.context.view_layer.update()
    for _ in range(4):
        fb = _idea_framing(cam_b, subj_b)
        eu = (fb["u0"] + fb["u1"]) / 2.0 - 0.5
        ev = (fb["v0"] + fb["v1"]) / 2.0 - 0.5
        if abs(eu) < 0.01 and abs(ev) < 0.01:
            break
        cam_b.data.shift_x += eu
        cam_b.data.shift_y += ev / aspect
        bpy.context.view_layer.update()
    fb = _idea_framing(cam_b, subj_b)
    return {"camera": cam_b.name, "subject": subj_b.name,
            "center": [round((fb["u0"] + fb["u1"]) / 2.0, 3),
                       round((fb["v0"] + fb["v1"]) / 2.0, 3)],
            "size": [round(fb["u1"] - fb["u0"], 3), round(fb["v1"] - fb["v0"], 3)],
            "target_size": [round(fa["u1"] - fa["u0"], 3), round(fa["v1"] - fa["v0"], 3)]}


def cam_path(points=None, frames=48, lens=35, look_at=None, name="CamPath", clearance=0.3,
             start=None, interpolation="BEZIER"):
    """Idea 257: collision-free camera path. A camera (with a Track To target) flies
    through the waypoints over `frames` frames. Segments that hit a mesh get a raised
    waypoint above the hit. Returns {camera, points, adjusted, frames}."""
    scene = bpy.context.scene
    points = [Vector([float(v) for v in p]) for p in (points or
              [(-4.0, -6.0, 2.0), (0.0, -4.5, 2.4), (4.0, -6.0, 2.0)])]
    begin = scene.frame_start if start is None else int(start)
    last = begin + max(1, int(frames)) - 1
    depsgraph = bpy.context.evaluated_depsgraph_get()
    adjusted = False
    for _ in range(3):
        changed = False
        for index in range(len(points) - 1):
            a, b = points[index], points[index + 1]
            way = b - a
            length = way.length
            if length < 1e-4:
                continue
            direction = way / length
            hit, where, _normal, _index, ob, _matrix = scene.ray_cast(
                depsgraph, a, direction, distance=length)
            if hit and ob is not None:
                # Fly over the obstacle: one waypoint above the hit, one above its far side.
                box = _ideas_bbox(ob)
                top = box[5] + max(0.2, float(clearance) * 2.0)
                span = max(0.6, max((Vector((x, y, z)) - where).dot(direction)
                                    for x in (box[0], box[3]) for y in (box[1], box[4])
                                    for z in (box[2], box[5])) + 0.2)
                near = Vector((where.x, where.y, top))
                far = near + direction * span
                points.insert(index + 1, far)
                points.insert(index + 1, near)
                adjusted = True
                changed = True
                break
        if not changed:
            break
    cam = camera(tuple(points[0]), (0.0, 0.0, 1.0), lens=lens, name=name)
    target = _idea_named(look_at) if isinstance(look_at, (str, bpy.types.Object)) else None
    if target is None:
        if isinstance(look_at, (list, tuple)):
            spot = Vector([float(v) for v in look_at])
        else:
            spot = Vector((0.0, 0.0, 1.0))
        empty = bpy.data.objects.new(name + "_Target", None)
        empty.location = spot
        scene.collection.objects.link(empty)
        target = empty
    constraint = cam.constraints.new('TRACK_TO')
    constraint.target = target
    constraint.track_axis = 'TRACK_NEGATIVE_Z'
    constraint.up_axis = 'UP_Y'
    for index, point in enumerate(points):
        frame = begin + int(round((last - begin) * index / float(max(1, len(points) - 1))))
        cam.location = point
        cam.keyframe_insert("location", frame=frame)
    action = cam.animation_data.action if cam.animation_data else None
    if action is not None:
        try:
            curves = action.fcurves if hasattr(action, "fcurves") else []
            for layer in getattr(action, "layers", []):
                for strip in layer.strips:
                    for bag in strip.channelbags:
                        curves = list(curves) + list(bag.fcurves)
            for curve in curves:
                for key in curve.keyframe_points:
                    key.interpolation = interpolation
        except Exception:  # noqa: BLE001 - keep the default interpolation
            pass
    scene.frame_end = max(scene.frame_end, last)
    return {"camera": cam.name, "points": [[round(v, 3) for v in p] for p in points],
            "adjusted": adjusted, "frames": [begin, last], "look_at": target.name}


def _idea_beats(file=None, bpm=None, seconds=None, rate=None, tolerance=1.4, min_gap=0.18):
    """Beat times in seconds from a WAV file (energy onsets) or a bpm grid."""
    import math
    if file is None:
        if bpm is None:
            raise ValueError("cut_on_beat: give file or bpm")
        scene = bpy.context.scene
        fps = scene.render.fps / scene.render.fps_base
        length = seconds if seconds is not None else (scene.frame_end - scene.frame_start + 1) / fps
        return [index * 60.0 / float(bpm) for index in range(int(length * float(bpm) / 60.0) + 1)]
    if seconds is not None:
        return [index * 60.0 / float(bpm) for index
                in range(int(float(seconds) * float(bpm) / 60.0) + 1)]
    samples, rate = _idea_wav_mono(file)
    hop = max(1, int(rate * 0.01))
    env = []
    for begin in range(0, len(samples) - hop + 1, hop):
        piece = samples[begin:begin + hop]
        env.append(math.sqrt(sum(v * v for v in piece) / len(piece)))
    if len(env) < 3:
        return [0.0]
    starts = [env[i] - env[i - 1] for i in range(1, len(env))]
    mean = sum(starts) / len(starts)
    spread = math.sqrt(sum((v - mean) ** 2 for v in starts) / len(starts)) or 1e-6
    threshold = mean + float(tolerance) * spread
    peak = max(0.05, 0.25 * max(env))
    beats = []
    for index in range(1, len(env)):
        if starts[index - 1] > threshold and env[index] > peak:
            time = index * 0.01
            if not beats or time - beats[-1] >= float(min_gap):
                beats.append(round(time, 3))
    if bpm is not None and beats:
        rate_per = 60.0 / float(bpm)
        end = len(samples) / float(rate)
        grid = []
        time = beats[0] % rate_per
        while time < end:
            grid.append(round(time, 3))
            time += rate_per
        return grid
    return beats


def cut_on_beat(file=None, bpm=None, name="Beat", markers=True, tolerance=1.4,
                min_gap=0.18, seconds=None):
    """Idea 258: beat-synchronized cuts. Finds beats in a WAV file (energy onsets) or on a
    bpm grid, adds a timeline marker per beat (markers=False: only return them). Returns
    {beats, frames, count, bpm}."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    beats = _idea_beats(file, bpm, seconds, tolerance=tolerance, min_gap=min_gap)
    frames = [int(round(t * fps)) + scene.frame_start for t in beats]
    if markers:
        for old in [m for m in scene.timeline_markers if m.name.startswith(name)]:
            scene.timeline_markers.remove(old)
        for index, frame in enumerate(frames):
            scene.timeline_markers.new("{:s}{:d}".format(name, index + 1), frame=frame)
    tempo = None
    if len(beats) >= 2:
        gaps = sorted(b - a for a, b in zip(beats, beats[1:]))
        middle = gaps[len(gaps) // 2]
        tempo = round(60.0 / middle, 1) if middle > 0 else None
    return {"beats": beats, "frames": frames, "count": len(beats), "bpm": tempo}


def pulse_on_beat(ob=None, file=None, beats=None, amount=0.08, bpm=None, decay=3, name=None):
    """Idea 258: light or object pulses on the beats: scale keys up by amount on each beat
    and back after `decay` frames (linear). Returns {object, beats, keys}."""
    target = _idea_named(ob) or _idea_largest_mesh()
    if target is None:
        raise ValueError("pulse_on_beat: no object")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    if beats is None:
        beats = _idea_beats(file, bpm)
        frames = [int(round(t * fps)) + scene.frame_start for t in beats]
    else:
        frames = [int(v) for v in beats]
    base = tuple(target.scale)
    big = tuple(value * (1.0 + float(amount)) for value in base)
    for frame in frames:
        target.scale = big
        target.keyframe_insert("scale", frame=frame)
        target.scale = base
        target.keyframe_insert("scale", frame=frame + int(decay))
    target.scale = base
    return {"object": target.name, "beats": len(frames), "keys": len(frames) * 2,
            "frames": frames}


def animatic(frames=None, step=4, width=320, path=None, audio=None, quality="low"):
    """Idea 259: script to animatic timing: a fast low-resolution preview video of the
    timeline (every `step` frame) with optional sound under it. Returns {video, frames,
    folder}."""
    import shutil
    import tempfile
    scene = bpy.context.scene
    scene.frame_set(scene.frame_current)
    first, last = scene.frame_start, scene.frame_end
    picks = [int(f) for f in (frames if frames is not None else range(first, last + 1, max(1, int(step))))]
    if not picks:
        picks = [first]
    folder = tempfile.mkdtemp(prefix="aif-animatic-")
    aspect = scene.render.resolution_y / float(max(1, scene.render.resolution_x))
    width = max(16, int(width) // 2 * 2)
    for _step in range(16):
        if (int(width * aspect) // 2) * 2 == int(width * aspect) and width % 2 == 0:
            break
        width -= 2  # a video needs an even width and an even height
    try:
        for frame in picks:
            aif_look(os.path.join(folder, "{:04d}.png".format(frame)),
                     width=int(width), frame=frame, fast=True)
        if path is None:
            path = os.path.join(_ideas_session_dir(), "animatic.mp4")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        fps = max(1.0, (scene.render.fps / scene.render.fps_base) / max(1, int(step)))
        aif_encode(folder, os.path.abspath(path), fps=fps, quality=quality, audio=audio)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {"video": os.path.abspath(path), "frames": len(picks),
            "fps": round(fps, 2), "exists": os.path.exists(path)}


def check_lead_room(subject=None, camera=None, margin=0.05, gaze=None):
    """Idea 260: negative space and looking room check: the subjects (or all meshes) must
    stay inside the frame with `margin` free on every side; gaze "left" or "right" asks
    for double the margin on that side. Returns warning lines "W lead-room: ..."."""
    scene = bpy.context.scene
    cam = _idea_named(camera) or scene.camera
    if cam is None:
        return ["W lead-room: no camera, nothing to frame"]
    subjects = _ideas_objs(subject) or [ob for ob in _ideas_objs() if ob != cam]
    margin = float(margin)
    need = margin * 2.0 if gaze in ("left", "right") else margin
    warnings = []
    for ob in subjects:
        f = _idea_framing(cam, ob)
        sides = (("left", f["u0"], need), ("right", 1.0 - f["u1"], need),
                 ("bottom", f["v0"], margin), ("top", 1.0 - f["v1"], margin))
        for side, room, wanted in sides:
            if room < wanted:
                warnings.append("W lead-room: {:s} has {:.2f} room to the {:s} in {:s} "
                                "(needs {:.2f}{:s})".format(
                                    ob.name, room, side, cam.name, wanted,
                                    ", gaze " + str(gaze) if gaze in ("left", "right") else ""))
    return warnings
