# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Wave 35, script to scene: a shot list (a camera and a cut per shot), criteria the scene
# must meet (kept in it, tested by every check), the shots read back and drawn as a
# storyboard. build reads both from a scene file: shots: and accept:.

# shot(): how much of the picture the subject fills, by the words of a shot list, and where the
# camera stands, seen from the subject (x right, y back, z up; the subject faces -Y).
_SHOT_FILL = {"wide": 0.3, "full": 0.55, "medium": 0.7, "close": 0.9, "extreme": 1.4}
_SHOT_SIDES = {"front": (0.0, -1.0, 0.12), "back": (0.0, 1.0, 0.12), "left": (-1.0, 0.0, 0.12),
               "right": (1.0, 0.0, 0.12), "three-quarter": (0.62, -0.78, 0.15),
               "three-quarter-left": (-0.62, -0.78, 0.15), "high": (0.0, -0.7, 0.75),
               "low": (0.0, -1.0, -0.25), "above": (0.0, -0.08, 1.0)}
_SHOT_MOVES = ("static", "push", "pull", "orbit", "crane", "handheld", "follow")


def _shot_subject(subject):
    """The objects a shot is of: names (one or a list), objects, None: the subjects frame()
    takes."""
    if subject is None:
        scene = bpy.context.scene
        return _subjects(scene, bpy.context.evaluated_depsgraph_get())
    items = [subject] if isinstance(subject, (str, bpy.types.Object)) else list(subject)
    return [_object_of(item, "subject") for item in items]


def shot(name, start, end, subject=None, framing="medium", side="front", move="static",
         focus=None, transition="cut", lens=50):
    """One shot of a shot list, frames start to end: a camera "Shot <name>" on the side of the
    subject (front back left right three-quarter three-quarter-left high low above) at the
    distance where it fills the picture as framing says (wide full medium close extreme, or a
    share: 0.5), aimed at it, cut to at start; move over the shot: static push pull orbit
    crane handheld follow; focus "auto" or a name: depth of field; transition "fade": through
    black from 6 frames before. Again: replaced. Returns the camera."""
    import numpy as np
    if end < start:
        raise ValueError("shot {:s}: it ends at {:d}, before it starts at {:d}".format(
            name, end, start))
    fill = framing if isinstance(framing, (int, float)) else _SHOT_FILL.get(framing)
    if fill is None or fill <= 0:
        raise ValueError("shot {:s}: framing is one of {:s} or a share of the picture, not "
                         "{!r}".format(name, " ".join(_SHOT_FILL), framing))
    if side not in _SHOT_SIDES:
        raise ValueError("shot {:s}: side is one of {:s}, not {!r}".format(
            name, " ".join(_SHOT_SIDES), side))
    if move not in _SHOT_MOVES:
        raise ValueError("shot {:s}: move is one of {:s}, not {!r}".format(
            name, " ".join(_SHOT_MOVES), move))
    if transition not in ("cut", "fade"):
        raise ValueError("shot {:s}: transition is cut or fade, not {!r}".format(
            name, transition))
    scene = bpy.context.scene
    objects = _shot_subject(subject)
    if not objects:
        raise ValueError("shot {:s}: nothing to film: give subject=".format(name))
    scene.frame_set((start + end) // 2)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = np.array([tuple(ob.matrix_world @ Vector(c)) for ob in
                        (o.evaluated_get(depsgraph) for o in objects) for c in ob.bound_box])
    low, high = corners.min(axis=0), corners.max(axis=0)
    middle = Vector((low + high) / 2)
    radius = max(0.05, float(np.linalg.norm(high - low)) / 2)
    way = Vector(_SHOT_SIDES[side]).normalized()
    # Far enough that a 50 mm lens takes it in at that fill; lens_for() then makes it exact.
    distance = max(radius * 1.2, radius / math.tan(math.atan(18.0 / lens)) / min(fill, 1.0))
    place = middle + way * distance
    floor = float(low[2])
    if place.z < floor + 0.15:
        place.z = floor + 0.15
    cam = camera(tuple(place), tuple(middle), lens=lens, name="Shot " + name)
    lens_for(objects, fill=fill, cam=cam)
    cam["aif_shot"] = {"start": start, "end": end, "framing": str(framing), "side": side,
                       "move": move, "subject": [ob.name for ob in objects]}
    # A marker of the shot's name bound to its camera; again: the old one goes.
    markers = scene.timeline_markers
    for marker in [m for m in markers if m.camera == cam or m.name == cam.name]:
        markers.remove(marker)
    marker = markers.new(cam.name, frame=start)
    marker.camera = cam
    if start <= scene.frame_start:
        scene.camera = cam
    frames = (start, end)
    if move == "push":
        dolly(0.25 * distance, frames=frames, cam=cam)
    elif move == "pull":
        dolly(-0.25 * distance, frames=frames, cam=cam)
    elif move == "orbit":
        orbit(30, frames=frames, cam=cam)
    elif move == "crane":
        crane(0.3 * distance, frames=frames, cam=cam)
    elif move == "handheld":
        handheld(1.0, cam=cam)
    elif move == "follow":
        target = bpy.data.objects.get(cam.name + " Target")
        if target is not None:
            con = target.constraints.get("Follow") or target.constraints.new('COPY_LOCATION')
            con.name = "Follow"
            con.target = objects[0]
    if focus is not None:
        globals()["focus"](cam, target=objects[0] if focus == "auto" else focus,
                           fstop="auto" if focus == "auto" else 2.8)
    if transition == "fade":
        view = scene.view_settings
        for frame, value in ((start - 6, view.exposure), (start, -10.0),
                             (start + 6, view.exposure)):
            if frame >= scene.frame_start:
                keep = view.exposure
                view.exposure = value
                # Through the scene: Blender 4.4 makes no path from the view settings.
                scene.keyframe_insert("view_settings.exposure", frame=frame)
                view.exposure = keep
    return cam


def _shot_frames(spec, fps):
    """Frames of a duration of a shot list: 48, "48 frames", "2 s", "2s", 2.5 (seconds when it
    has a fraction)."""
    if isinstance(spec, bool):
        raise ValueError("a duration is frames or seconds, not {!r}".format(spec))
    if isinstance(spec, int):
        return spec
    if isinstance(spec, float):
        return max(1, round(spec * fps))
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(s|sec|seconds?|f|frames?)?\s*", str(spec))
    if not found:
        raise ValueError("a duration is like 48, \"48 frames\" or \"2 s\", not {!r}".format(spec))
    value, unit = float(found.group(1)), found.group(2) or "f"
    return max(1, round(value * fps)) if unit.startswith("s") else max(1, round(value))


def shot_list(entries):
    """A shot list: [{name, for, subject, framing, from, move, focus, transition}, ...], each
    shot() after the last (for: "2 s" or frames); the scene's range ends with the last.
    Returns [(name, start, end)]."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start, made = scene.frame_start, []
    keys = {"name", "for", "subject", "framing", "from", "move", "focus", "transition", "lens"}
    for number, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError("shots[{:d}]: a shot is {{name:, for:, subject:, ...}}, not "
                             "{!r}".format(number, entry))
        wrong = [k for k in entry if k not in keys]
        if wrong:
            raise ValueError("shots[{:d}]: no {:s} in a shot; there are: {:s}".format(
                number, wrong[0], " ".join(sorted(keys))))
        length = _shot_frames(entry.get("for", "2 s"), fps)
        name = str(entry.get("name") or number + 1)
        try:
            shot(name, start, start + length - 1, subject=entry.get("subject"),
                 framing=entry.get("framing", "medium"), side=entry.get("from", "front"),
                 move=entry.get("move", "static"), focus=entry.get("focus"),
                 transition=entry.get("transition", "cut"), lens=entry.get("lens", 50))
        except Exception as exc:
            raise type(exc)("shots[{:d}]: {}".format(number, exc)) from None
        made.append((name, start, start + length - 1))
        start += length
    scene.frame_end = start - 1
    scene.frame_set(scene.frame_start)
    return made


# accept(): the forms of a criterion. WHEN: in shot N, at N, N-M, frames N-M, start, end.
_ACCEPT_WHEN = r"(?:\s+(?P<when>in shot \d+|at \d+|frames? \d+(?:-\d+)?|\d+(?:-\d+)?|start|end))?"
_ACCEPT_FORMS = (
    ("length", r"length (?P<value>\d+(?:\.\d+)?) ?(?P<unit>s|seconds?|frames?)"),
    ("shots", r"shots (?P<value>\d+)"),
    ("no", r"no (?P<code>[A-Za-z][\w-]*)"),
    ("fills", r"(?P<name>.+?) fills (?P<low>\d+(?:\.\d+)?)%(?P<more>\+)?"
     r"(?:-(?P<high>\d+(?:\.\d+)?)%)?" + _ACCEPT_WHEN),
    ("where", r"(?P<name>.+?) (?P<rel>left of|right of|above|below) (?P<other>.+?)" +
     _ACCEPT_WHEN),
    ("state", r"(?P<name>.+?) (?P<what>visible|hidden|moves|still)" + _ACCEPT_WHEN))
_ACCEPT_HELP = ("NAME visible|hidden|moves|still [WHEN]; NAME fills 10%+ or 10-40% [WHEN]; "
                "NAME left of|right of|above|below NAME [WHEN]; length 5 s; shots 3; no E, "
                "no W, no CODE; WHEN: in shot 2, at 24, 1-48, start, end")


def _accept_parse(line):
    """(form, its parts) of a criterion; ValueError with the forms when it is none."""
    text = " ".join(str(line).split())
    for form, pattern in _ACCEPT_FORMS:
        found = re.fullmatch(pattern, text, flags=re.IGNORECASE)
        if found:
            return form, {k: v for k, v in found.groupdict().items() if v is not None}
    raise ValueError("not a criterion: {!r}; the forms: {:s}".format(text, _ACCEPT_HELP))


def accept(*lines, clear=False):
    """Criteria the scene must meet, kept in it (saved with the .blend): every check tests them
    and says each that is not met as E accept, the met ones in one line. Forms: NAME visible
    (hidden, moves, still) [WHEN]; NAME fills 10%+ (or 10-40%) [WHEN]; NAME left of (right of,
    above, below) NAME [WHEN]; length 5 s; shots 3; no E (no W, no a check's code); WHEN: in
    shot 2, at 24, 1-48, start, end. Again: added, a line once; clear=True: none first.
    Returns them all."""
    scene = bpy.context.scene
    have = [] if clear else list(scene.get("aif_accept", []))
    flat = [line for item in lines for line in ([item] if isinstance(item, str) else item)]
    for line in flat:
        _accept_parse(line)
        text = " ".join(str(line).split())
        if text not in have:
            have.append(text)
    scene["aif_accept"] = have
    return have


def _shot_rows(scene):
    """[(number, name, camera, first, last)] of the shots of the scene, as check sees them."""
    rows = []
    for number, (cam, first, last) in enumerate(_qc32_shots(scene), 1):
        marker = next((m for m in scene.timeline_markers if m.camera == cam and
                       first <= m.frame <= last), None)
        name = cam.name[5:] if cam.name.startswith("Shot ") else (marker.name if marker else
                                                                   cam.name)
        rows.append((number, name, cam, first, last))
    return rows


def aif_shots():
    """The shot list of the scene, a line a shot: its number and name, frames and seconds, the
    camera and its lens, what it shows most of (the share of the picture) and how it moves."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    rows = _shot_rows(scene)
    if not rows:
        return ["no camera: no shots"]
    lines = []
    now, kept = scene.frame_current, scene.camera
    try:
        for number, name, cam, first, last in rows:
            scene.camera = cam
            places = []
            for frame in (first, (first + last) // 2, last):
                scene.frame_set(frame)
                places.append(cam.evaluated_get(
                    bpy.context.evaluated_depsgraph_get()).matrix_world.copy())
            depsgraph = bpy.context.evaluated_depsgraph_get()
            scene.frame_set((first + last) // 2)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            shares = []
            for ob in _subjects(scene, depsgraph):
                box = _qc35_box(scene, ob, depsgraph)
                if box is not None:
                    shares.append((max(box[1] - box[0], box[3] - box[2]), ob.name))
            shares.sort(reverse=True)
            moved = max((p.translation - places[0].translation).length for p in places)
            turned = max(math.degrees(p.to_quaternion().rotation_difference(
                places[0].to_quaternion()).angle) for p in places)
            how = cam.get("aif_shot", {}).get("move") if cam.get("aif_shot") else None
            how = how or ("moves {:.1f} m".format(moved) if moved > 0.01 else
                          "turns {:.0f}°".format(turned) if turned > 0.5 else "static")
            lens = "{:.0f} mm".format(cam.data.lens) if cam.data.type == 'PERSP' else \
                cam.data.type.lower()
            lines.append("{:d} {:s}  {:d}-{:d} ({:g} s)  {:s} {:s}  {:s}  {:s}".format(
                number, name, first, last, round((last - first + 1) / fps, 2), cam.name, lens,
                ", ".join("{:s} {:.0f} %".format(n, 100 * s) for s, n in shares[:2]) or
                "nothing in view", how))
    finally:
        scene.camera = kept
        scene.frame_set(now)
    return lines


def aif_storyboard(path, width=240, columns=4):
    """One fast picture of each shot, its middle frame, in one picture, shot after shot; and
    a line a shot to read it by. Returns ([width, height], lines)."""
    import tempfile
    scene = bpy.context.scene
    rows = _shot_rows(scene)
    if not rows:
        raise ValueError("storyboard: no camera, no shots")
    render = scene.render
    frames = [(first + last) // 2 for _n, _name, _cam, first, last in rows]
    changes = [(render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory:
        with _changed(changes + _fast_settings(scene)):
            _render_frames(frames, lambda frame: os.path.join(
                directory, "{:04d}.png".format(frame)))
        size = aif_sheet(directory, path, len(frames), min(columns, len(frames)), width,
                         frames=frames)
    lines = ["{:d} {:s}  {:d}-{:d}, frame {:d} shown".format(number, name, first, last, frame)
             for (number, name, _cam, first, last), frame in zip(rows, frames)]
    return size, lines


def aif_shot_frames(directory):
    """The first, middle and last frame of each shot that are rendered in directory, shot
    after shot: for sheet --shots."""
    scene = bpy.context.scene
    have = {int(_FRAME_FILE.fullmatch(name).group(1)) for name in _frames_of_scene(directory)}
    picks = []
    for _n, _name, _cam, first, last in _shot_rows(scene):
        for frame in (first, (first + last) // 2, last):
            if frame in have and frame not in picks:
                picks.append(frame)
    return picks
