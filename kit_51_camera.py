"""kit_51_camera.py (kit part, loaded with the other kit_*.py parts).

Camera moves: dolly, orbit, crane, handheld, compose, exposure.
"""

# -----------------------------------------------------------------------------
# Wave 31, camera moves: a push in, an arc around the subject, a rise, a camera in the hand,
# and the subject placed on a third of the picture. By hand each is keys of a place that the
# agent works out with trigonometry, and a shake that turns a tracked camera does nothing.

def _move_cam(cam):
    """The camera a move works on: the one given (or its name), else the scene's."""
    cam = bpy.data.objects.get(cam) if isinstance(cam, str) else (cam or bpy.context.scene.camera)
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)")
    return cam


def _move_frames(frames):
    """(start, end) of a move: the frames given, else the scene's range."""
    scene = bpy.context.scene
    start, end = frames if frames is not None else (scene.frame_start, scene.frame_end)
    if not end > start:
        raise ValueError("frames: (start, end) with end after start, not {!r}; a still has "
                         "no move: clear(N) frames first".format((start, end)))
    return int(start), int(end)


def _move_tracker(cam):
    """The object a TRACK_TO or DAMPED_TRACK constraint keeps the camera looking at, or None."""
    for con in cam.constraints:
        if con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute and \
                con.influence > 0:
            return con.target
    return None


def _move_aim(cam):
    """The point the camera looks at: its target, else the middle of the subjects as far along
    its view."""
    tracker = _move_tracker(cam)
    if tracker is not None:
        return tracker.matrix_world.translation.copy()
    eye = cam.matrix_world.translation
    forward = cam.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    try:
        center, _radius = _cam_bounds(None)
        distance = max(0.1, (center - eye).dot(forward.normalized()))
    except ValueError:
        distance = 10.0
    return eye + forward.normalized() * distance


def _move_key(cam, frame, place, look, interp):
    """Key the camera at a place in the world at frame; one that no constraint aims turned to
    look at the point `look`."""
    parent = cam.parent
    cam.location = place if parent is None else \
        (parent.matrix_world @ cam.matrix_parent_inverse).inverted() @ place
    key(cam, frame, "location", interp=interp)
    if _move_tracker(cam) is None:
        turn = (look - place).to_track_quat('-Z', 'Y').to_euler('XYZ', cam.rotation_euler)
        cam.rotation_mode = 'XYZ'
        cam.rotation_euler = turn
        key(cam, frame, "rotation_euler", interp=interp)


def _move_apply(cam, frames, change, ease):
    """Key the camera on every frame from the start of the move to the last frame of the scene
    or of its keys: change(place, aim, t) is its new place, t the share of the move done there
    (eased: slow at both ends), 1 after it. So a move goes on top of the motion there is, and
    one after another adds up."""
    scene = bpy.context.scene
    start, end = _move_frames(frames)
    now = scene.frame_current
    last = max([end, scene.frame_end] + [int(point.co.x) for curve in fcurves(cam, "location")
                                         for point in curve.keyframe_points])
    path = []
    try:
        for frame in range(start, last + 1):
            scene.frame_set(frame)
            path.append((frame, cam.matrix_world.translation.copy(), _move_aim(cam)))
        places = []
        for frame, place, aim in path:
            t = min(1.0, (frame - start) / (end - start))
            places.append((frame, change(place, aim, t * t * (3.0 - 2.0 * t) if ease else t),
                           aim))
        for frame, place, aim in places:
            _move_key(cam, frame, place, aim, "LINEAR")
    finally:
        scene.frame_set(now)
    return cam


def dolly(distance=2.0, frames=None, cam=None, ease=True):
    """The camera moves distance meters toward what it looks at (negative: away), over frames
    (start, end), the scene's range by default; ease: it starts and stops softly. On top of the
    motion it has. Returns it."""
    cam = _move_cam(cam)
    start, _end = _move_frames(frames)
    scene = bpy.context.scene
    now = scene.frame_current
    scene.frame_set(start)
    eye, aim = cam.matrix_world.translation.copy(), _move_aim(cam)
    scene.frame_set(now)
    if distance >= (aim - eye).length:
        raise ValueError("dolly: the camera is {:.3g} m from what it looks at, {:g} m would go "
                         "through it".format((aim - eye).length, distance))
    return _move_apply(cam, frames, lambda place, aim, t: place + (aim - place).normalized() *
                       distance * t, ease)


def orbit(degrees=90, frames=None, cam=None, target=None, ease=True):
    """The camera goes degrees around target (a point, an object; None: what it looks at) on a
    level circle, counterclockwise seen from above, over frames (start, end), the scene's range
    by default, looking at what it looks at. On top of the motion it has. Returns it."""
    cam = _move_cam(cam)
    fixed = _aim_point(target) if target is not None else None

    def change(place, aim, t):
        center = fixed if fixed is not None else aim
        turn = Matrix.Rotation(math.radians(degrees) * t, 3, 'Z')
        middle = Vector((center.x, center.y, place.z))
        return middle + turn @ (place - middle)
    return _move_apply(cam, frames, change, ease)


def crane(height=3.0, frames=None, cam=None, ease=True):
    """The camera rises height meters (negative: sinks) over frames (start, end), the scene's
    range by default, still looking at what it looks at. On top of the motion it has. Returns
    it."""
    cam = _move_cam(cam)
    return _move_apply(cam, frames, lambda place, aim, t: place + Vector((0.0, 0.0, height * t)),
                       ease)


# handheld(): a hand sways the view up to about a degree, mostly less, one and a half times a
# second; the body moves it a centimeter or two, slower.
_HANDHELD = (1.0, 1.5, 0.02, 0.7)


def handheld(strength=1.0, cam=None, seed=0):
    """The camera held in the hand: the view sways a little, slowly, on top of its motion.
    strength 1 a steady hand, 3 walking; 0 takes it away. A camera that aims at a target sways
    by its target. Returns it."""
    cam = _move_cam(cam)
    scene = bpy.context.scene
    tracker = _move_tracker(cam)
    for owner, path in ((cam, "location"), (cam, "rotation_euler"), (tracker, "location")):
        if owner is None:
            continue
        for curve in fcurves(owner, path):
            for mod in [m for m in curve.modifiers if m.type == 'NOISE']:
                curve.modifiers.remove(mod)
    if not strength:
        return cam
    fps = scene.render.fps / scene.render.fps_base
    angle, sway, drift, slow = _HANDHELD
    if tracker is not None:
        bpy.context.view_layer.update()
        distance = (tracker.matrix_world.translation - cam.matrix_world.translation).length
        shake(tracker, distance * math.tan(math.radians(angle * strength)), fps / sway,
              "location", seed)
    else:
        shake(cam, angle * strength, fps / sway, "rotation_euler", seed)
    shake(cam, drift * strength, fps / slow, "location", seed + 3)
    return cam


# compose(): where the middle of the subject goes on the picture, (x, y) from the bottom left.
_COMPOSE = {"thirds": ((1 / 3, 1 / 3), (2 / 3, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 2 / 3)),
            "golden": ((0.382, 0.382), (0.618, 0.382), (0.382, 0.618), (0.618, 0.618)),
            "center": ((0.5, 0.5),)}


def _compose_place(cam, scene, point, matrix):
    """(x, y) of a world point on the picture of the camera at the matrix, 0 to 1."""
    corners = cam.data.view_frame(scene=scene)
    xs, ys = [c.x for c in corners], [c.y for c in corners]
    depth = -corners[0].z
    local = matrix.inverted() @ point
    if cam.data.type == 'ORTHO':
        x, y = local.x, local.y
    else:
        if local.z >= -1e-6:
            return None
        x, y = local.x * depth / -local.z, local.y * depth / -local.z
    return ((x - min(xs)) / (max(xs) - min(xs)), (y - min(ys)) / (max(ys) - min(ys)))


def compose(rule="thirds", target=None, at=None, cam=None):
    """Turn the camera (no roll, the horizon stays level) so the middle of target (None: the
    subjects) lies on a point of the rule: thirds (where the lines of thirds cross), golden, or
    center. at: "left", "right", "top", "bottom", "top left" ...; None: the point nearest to
    where it is now. A camera aimed at a target gets its target moved. Returns (x, y) where the
    middle is now, from the bottom left, 0 to 1."""
    cam = _move_cam(cam)
    scene = bpy.context.scene
    if rule not in _COMPOSE:
        raise ValueError("compose: rule is {:s}, not {!r}".format(" ".join(_COMPOSE), rule))
    if target is None or isinstance(target, (str, bpy.types.Object)) or (
            isinstance(target, (list, tuple)) and target and
            isinstance(target[0], (str, bpy.types.Object))):
        center, _radius = _cam_bounds(target)
    else:
        center = Vector(target)
    bpy.context.view_layer.update()
    eye = cam.matrix_world.translation.copy()
    points = list(_COMPOSE[rule])
    if at:
        words = str(at).lower().split()
        wanted = {"left": lambda p: p[0] < 0.5, "right": lambda p: p[0] > 0.5,
                  "top": lambda p: p[1] > 0.5, "bottom": lambda p: p[1] < 0.5}
        unknown = [w for w in words if w not in wanted]
        if unknown:
            raise ValueError("compose: at is left right top bottom or two of them, not "
                             "{!r}".format(at))
        points = [p for p in points if all(wanted[w](p) for w in words)] or points
    now = _compose_place(cam, scene, center, cam.matrix_world) or (0.5, 0.5)
    goal = min(points, key=lambda p: (p[0] - now[0]) ** 2 + (p[1] - now[1]) ** 2)

    def matrix(yaw, pitch):
        forward = Vector((math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw),
                          math.sin(pitch)))
        return Matrix.Translation(eye) @ forward.to_track_quat('-Z', 'Y').to_matrix().to_4x4()

    direction = (center - eye).normalized()
    yaw, pitch = math.atan2(direction.y, direction.x), math.asin(max(-1.0, min(1.0,
                                                                             direction.z)))
    step = 1e-4
    for _round in range(30):
        place = _compose_place(cam, scene, center, matrix(yaw, pitch))
        if place is None:
            break
        error = (goal[0] - place[0], goal[1] - place[1])
        if abs(error[0]) < 1e-5 and abs(error[1]) < 1e-5:
            break
        # Newton: how far the place moves for a small turn each way.
        right = _compose_place(cam, scene, center, matrix(yaw + step, pitch))
        up = _compose_place(cam, scene, center, matrix(yaw, pitch + step))
        a, b = (right[0] - place[0]) / step, (up[0] - place[0]) / step
        c, d = (right[1] - place[1]) / step, (up[1] - place[1]) / step
        det = a * d - b * c
        if abs(det) < 1e-12:
            break
        yaw += (d * error[0] - b * error[1]) / det
        pitch += (a * error[1] - c * error[0]) / det
        pitch = max(-1.55, min(1.55, pitch))
    final = matrix(yaw, pitch)
    tracker = _move_tracker(cam)
    if tracker is not None:
        forward = final.to_3x3() @ Vector((0.0, 0.0, -1.0))
        tracker.location = eye + forward * (center - eye).length if tracker.parent is None else \
            tracker.parent.matrix_world.inverted() @ (eye + forward * (center - eye).length)
        if fcurves(tracker, "location"):
            key(tracker, scene.frame_current, "location")
    else:
        cam.rotation_mode = 'XYZ'
        cam.rotation_euler = final.to_euler('XYZ', cam.rotation_euler)
        if fcurves(cam, "rotation_euler"):
            key(cam, scene.frame_current, "rotation_euler")
    bpy.context.view_layer.update()
    place = _compose_place(cam, scene, center, cam.matrix_world) or (0.5, 0.5)
    return round(place[0], 3), round(place[1], 3)


def exposure(target=0.45, width=48, every=None):
    """Set the exposure of the view so the picture's mean brightness is about target (0 to 1):
    renders it small with the scene's engine a few times. every=N: measured on every Nth frame
    of the range (and the last) and keyed there, so the brightness stays as the light changes,
    as an eye adapts; frames too dark to measure take their neighbors'. Again: replaced.
    Returns the exposure in stops, with every a list of (frame, stops)."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    view = scene.view_settings
    keep = (render.filepath, render.resolution_percentage)
    now = scene.frame_current
    # Keys of the exposure from before would set it back at every frame.
    for curve in list(_fcurves(scene)):
        if curve.data_path == "view_settings.exposure":
            _exposure_unkey(scene, curve)
    before = view.exposure
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "exposure.png")
        try:
            render.resolution_percentage = max(1, min(100, math.ceil(
                100 * width / render.resolution_x)))
            if every is None:
                stops, mean = _exposure_find(scene, png, target, before)
                if mean < 0.5 * target:
                    # Black, or nearly: more stops only make noise bright. Put it back.
                    view.exposure = before
                    raise RuntimeError("too little light to expose: the picture stays at {:.3f} "
                                       "even at {:+g} stops, add lights".format(mean, stops))
                return stops
            if not isinstance(every, int) or every < 1:
                raise ValueError("exposure: every is a number of frames, 1 or more, not "
                                 "{!r}".format(every))
            frames = list(range(scene.frame_start, scene.frame_end + 1, every))
            if frames[-1] != scene.frame_end:
                frames.append(scene.frame_end)
            found, stops = [], before
            for frame in frames:
                scene.frame_set(frame)
                stops, mean = _exposure_find(scene, png, target, stops)
                if mean >= 0.5 * target:
                    found.append((frame, round(stops, 3)))
                else:
                    stops = found[-1][1] if found else before
            if not found:
                view.exposure = before
                raise RuntimeError("too little light to expose in any frame measured: add "
                                   "lights")
            for frame, value in found:
                view.exposure = value
                scene.keyframe_insert("view_settings.exposure", frame=frame)
            for curve in _fcurves(scene):
                if curve.data_path == "view_settings.exposure":
                    for point in curve.keyframe_points:
                        point.interpolation = 'LINEAR'
            return found
        finally:
            render.filepath, render.resolution_percentage = keep
            scene.frame_set(now)


def _exposure_unkey(scene, curve):
    """Remove an F-curve of the scene's action (in its channelbag from Blender 4.4 on)."""
    anim = scene.animation_data
    if hasattr(anim, "action_slot"):
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(anim.action, anim.action_slot)
        bag.fcurves.remove(curve)
    else:
        anim.action.fcurves.remove(curve)


def _exposure_find(scene, png, target, stops):
    """(stops, mean): the exposure at which the current frame's mean brightness is about target,
    from stops on, a few small renders; the mean last measured."""
    import numpy as np
    view = scene.view_settings
    render = scene.render
    mean = 0.0
    for _round in range(4):
        view.exposure = stops
        with _png(render.image_settings):
            render.filepath = png
            _render_still()
        pixels = aif_pixels(png)[:, :, :3]
        mean = float((pixels @ np.array([0.2126, 0.7152, 0.0722], np.float32)).mean())
        if abs(mean - target) < 0.02 or mean <= 0.0:
            break
        # The view's curve is about a power of 1 / 2.2: twice the light is about 1.37 times
        # the brightness. Steps are capped, a nearly black start overshoots else.
        step = 2.2 * math.log2(target / mean)
        stops = max(-10.0, min(10.0, stops + max(-3.0, min(3.0, step))))
    view.exposure = stops
    return stops, mean



