"""kit_50_light.py (kit part, loaded with the other kit_*.py parts).

Light rigs, aim, light linking, lens and focus (relief, lens_for, focus, lights).
"""

# -----------------------------------------------------------------------------
# Wave 8, light and camera: a light rig sized to its subject, aiming, depth of field, a
# turntable, following a path, and exposure from a test render. The agent guesses energies and
# Euler angles otherwise: a 500 W light is too dark for a house and burns a coin out.

# Lights of a style: (name, kind, azimuth, elevation, share of the key's irradiance, color).
# Azimuth in degrees around the subject, 0 the side the camera looks from, positive to its left.
_RIG = {
    "studio": (("Key", 'AREA', 45, 40, 1.0, "#fff4e8"), ("Fill", 'AREA', -60, 20, 0.35, "#e8f0ff"),
               ("Rim", 'AREA', 160, 45, 0.6, "#ffffff")),
    "product": (("Key", 'AREA', 30, 50, 1.0, "#ffffff"), ("Fill", 'AREA', -45, 25, 0.5, "#ffffff"),
                ("Top", 'AREA', 0, 89, 0.6, "#ffffff")),
    "outdoor": (("Sun", 'SUN', 35, 50, 1.0, "#fff1dc"), ("Sky Fill", 'AREA', -120, 60, 0.25,
                                                         "#bcd4ff")),
    "night": (("Moon", 'AREA', 60, 35, 0.35, "#9fb6ff"), ("Lamp", 'POINT', -40, 15, 0.6,
                                                          "#ffb46b")),
}
# Irradiance of the key on the subject, in W/m2: as bright as sun(3) in the Standard view.
_RIG_KEY = 3.0
# Lights stand this many radii of the subject away: far enough for even light, near for shadow.
_RIG_DISTANCE = 3.0


def _cam_bounds(objects):
    """(center, radius) of the world boxes of the objects (names too); None: the subjects that
    frame() takes."""
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    points = [ob.matrix_world @ Vector(corner)
              for ob in (o.evaluated_get(depsgraph) for o in objects) for corner in ob.bound_box]
    if not points:
        raise ValueError("no objects to light or frame: add some first")
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    return (low + high) / 2, max(1e-3, (high - low).length / 2)


def aim(ob, target):
    """Turn ob (camera, light, anything) so it looks at target, a point or an object: its -Z
    axis, as cameras and lights look. A tracking constraint moves its target instead."""
    ob = _named(ob)
    point = _aim_point(target)
    for con in ob.constraints:
        if con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute:
            if con.target.type == 'EMPTY':
                con.target.location = point
                bpy.context.view_layer.update()
                return ob
    bpy.context.view_layer.update()
    direction = point - ob.matrix_world.translation
    if direction.length < 1e-9:
        raise ValueError("{:s} is at the point it should look at".format(ob.name))
    ob.rotation_mode = 'XYZ'
    ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    # So that code right after reads the new direction in matrix_world.
    bpy.context.view_layer.update()
    return ob


# The world of a style while it is Blender's grey: a light blue sky by day, a dark blue night.
_RIG_SKY = {"outdoor": ("#9fb4c8", 0.6), "night": _NIGHT_SKY}


def _world_grey(scene):
    """True while the world is as Blender makes it: none, or a grey Background of strength 1
    and nothing else. One the agent set (world(), sky(), a color, a node) is not touched."""
    if scene.world is None:
        return True
    if not scene.world.node_tree:
        return True
    tree = scene.world.node_tree
    if sorted(n.type for n in tree.nodes) != ["BACKGROUND", "OUTPUT_WORLD"]:
        return False
    background = next(n for n in tree.nodes if n.type == 'BACKGROUND')
    color, strength = background.inputs["Color"], background.inputs["Strength"]
    return (not color.is_linked and not strength.is_linked and
            all(abs(c - 0.0509) < 0.002 for c in color.default_value[:3]) and
            abs(strength.default_value - 1.0) < 1e-6)


def lights(style="studio", target=None, strength=1.0, ratio=None):
    """Lights for the subject: placed around it by its size, aimed at it, as bright on it
    whatever its size. style studio (key, fill, rim), product (soft, from above), outdoor (a
    sun and the blue of the sky) or night. ratio: the key that many times as bright as the
    fill (2 soft, 4 dramatic, 8 low key); None: the style's own. Lights of the names of the
    style are replaced. outdoor and night set their sky too while the world is Blender's grey
    (a light blue, a dark blue night). Returns them."""
    if style not in _RIG:
        raise ValueError("no style {!r}, use: {:s}".format(style, " ".join(_RIG)))
    if ratio is not None:
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or ratio < 1:
            raise ValueError("lights: ratio is the key to the fill, 1 or more (2 soft, 4 "
                             "dramatic, 8 low key), not {!r}".format(ratio))
        if not any("Fill" in row[0] for row in _RIG[style]):
            raise ValueError("lights: style {:s} has no fill light to set a ratio to: {:s} "
                             "have one".format(style, " ".join(
                                 name for name, rig in _RIG.items()
                                 if any("Fill" in row[0] for row in rig))))
    center, radius = _cam_bounds(target)
    scene = bpy.context.scene
    if style in _RIG_SKY and _world_grey(scene):
        # Blender's grey around a night or outdoor scene reads as a grey wall: their sky.
        world(*_RIG_SKY[style])
    # The side the camera looks from, so the key comes from the front, not from behind.
    view = (scene.camera.matrix_world.translation - center) if scene.camera else Vector((0, -1, 0))
    front = math.atan2(view.y, view.x)
    distance = _RIG_DISTANCE * radius
    made = []
    for name, kind, azimuth, elevation, share, color in _RIG[style]:
        if ratio is not None and "Fill" in name:
            share = 1.0 / ratio
        turn, rise = front + math.radians(azimuth), math.radians(elevation)
        loc = center + distance * Vector((math.cos(turn) * math.cos(rise),
                                          math.sin(turn) * math.cos(rise), math.sin(rise)))
        irradiance = _RIG_KEY * share * strength
        if kind == 'SUN':
            # A sun is given as irradiance already.
            ob = light(kind, name, irradiance, loc=loc, color=color, target=center)
        elif kind == 'POINT':
            # A point light of P watts gives P / (4 pi d^2) at distance d.
            ob = light(kind, name, irradiance * 4 * math.pi * distance ** 2, loc=loc,
                       color=color, target=center, shadow_soft_size=0.2 * radius)
        else:
            # An area light of P watts gives about P / (pi d^2) in front of it.
            ob = light(kind, name, irradiance * math.pi * distance ** 2, loc=loc, color=color,
                       target=center, size=radius)
        made.append(ob)
    return made


def light_link(light, objects, mode="only", shadows=False):
    """Which objects a light lights: mode "only" lights the objects and nothing else, "exclude"
    everything but them. shadows=True: also only they (or all but them) cast its shadows. An
    object that glows can be the light too. objects None or []: it lights all again. Cycles
    (EEVEE from Blender 4.3 on). Returns the collection of the link, "Link Name"."""
    light = _object_of(light, "light")
    if mode not in ("only", "exclude"):
        raise ValueError("light_link: mode is \"only\" or \"exclude\", not {!r}".format(mode))
    name = "Link " + light.name
    links = light.light_linking
    if not objects:
        links.receiver_collection = None
        links.blocker_collection = None
        old = bpy.data.collections.get(name)
        if old is not None and not old.users:
            bpy.data.collections.remove(old)
        return None
    objects = [objects] if isinstance(objects, (str, bpy.types.Object)) else list(objects)
    objects = [_object_of(ob, "objects") for ob in objects]
    group = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    for ob in list(group.objects):
        group.objects.unlink(ob)
    for ob in objects:
        group.objects.link(ob)
    state = 'INCLUDE' if mode == "only" else 'EXCLUDE'
    for item in group.collection_objects:
        item.light_linking.link_state = state
    links.receiver_collection = group
    links.blocker_collection = group if shadows else None
    return group


def _lens_points(ob):
    """World points (n x 3) of an evaluated object: its vertices, else the corners of its box."""
    import numpy as np
    if ob.type == 'MESH' and len(ob.data.vertices):
        local = np.empty(len(ob.data.vertices) * 3, dtype=np.float64)
        ob.data.vertices.foreach_get("co", local)
        local = local.reshape(-1, 3)
    else:
        local = np.array([tuple(corner) for corner in ob.bound_box], dtype=np.float64)
    matrix = np.array(ob.matrix_world)
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def _lens_frame(cam, scene):
    """(width, height) of the camera's picture: in meters for an orthographic one, else as the
    tangent of the half angle, twice (meters per meter of depth)."""
    corners = cam.data.view_frame(scene=scene)
    width = max(c.x for c in corners) - min(c.x for c in corners)
    height = max(c.y for c in corners) - min(c.y for c in corners)
    if cam.data.type == 'ORTHO':
        return width, height
    depth = -corners[0].z
    return width / depth, height / depth


def relief(picture=None, wide=64):
    """How the camera's picture reads in depth: rays from the camera, `wide` across, give the
    distance at each point; the hits fall into near, middle and far thirds (on a log scale from
    the nearest to the farthest), the rest is sky. One depth only reads flat. picture: a gray
    depth picture, near light, far dark, sky black. Returns lines."""
    import numpy as np
    scene = bpy.context.scene
    cam = scene.camera
    if cam is None:
        raise RuntimeError("no camera: make one with camera(...)")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = cam.evaluated_get(depsgraph)
    matrix = shown.matrix_world
    corners = shown.data.view_frame(scene=scene)
    xs, ys = [c.x for c in corners], [c.y for c in corners]
    depth = -corners[0].z
    render = scene.render
    wide = max(8, int(wide))
    tall = max(4, round(wide * render.resolution_y * render.pixel_aspect_y /
                        (render.resolution_x * render.pixel_aspect_x)))
    ortho = shown.data.type == 'ORTHO'
    far = shown.data.clip_end
    found = np.full((tall, wide), np.inf, dtype=np.float32)
    for row in range(tall):
        y = max(ys) - (row + 0.5) / tall * (max(ys) - min(ys))
        for col in range(wide):
            x = min(xs) + (col + 0.5) / wide * (max(xs) - min(xs))
            if ortho:
                start = matrix @ Vector((x, y, 0.0))
                way = (matrix.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
            else:
                start = matrix.translation
                way = (matrix.to_3x3() @ Vector((x, y, -depth))).normalized()
            hit, place, _normal, _index, _ob, _m = scene.ray_cast(depsgraph, start, way,
                                                                  distance=far)
            if hit:
                found[row, col] = (place - start).length
    hits = found[np.isfinite(found)]
    if not len(hits):
        return "nothing in the picture: every ray reaches the sky; frame() the objects"
    near, farthest = float(hits.min()), float(hits.max())
    total = found.size
    sky = 1 - len(hits) / total
    lines = []
    if farthest / max(near, 1e-6) < 1.5:
        lines.append("depth {:s} to {:s} m: one depth{:s}".format(
            _num(near), _num(farthest), ", sky {:.0f}%".format(100 * sky) if sky > 0.005 else ""))
        lines.append("- the picture reads flat: put something in front (a frame, a branch) or "
                     "behind (a backdrop, far hills) of the subject")
    else:
        low, high = math.log(max(near, 1e-6)), math.log(farthest)
        cuts = [math.exp(low + (high - low) / 3), math.exp(low + 2 * (high - low) / 3)]
        shares = [float((hits < cuts[0]).sum()), float(((hits >= cuts[0]) & (hits < cuts[1])).sum()),
                  float((hits >= cuts[1]).sum())]
        lines.append("depth {:s} to {:s} m: near (to {:s} m) {:.0f}%, middle {:.0f}%, far (from "
                     "{:s} m) {:.0f}%{:s}".format(
                         _num(near), _num(farthest), _num(cuts[0]), 100 * shares[0] / total,
                         100 * shares[1] / total, _num(cuts[1]), 100 * shares[2] / total,
                         ", sky {:.0f}%".format(100 * sky) if sky > 0.005 else ""))
        layers = sum(1 for share in shares if share / total >= 0.05)
        lines.append("+ {:d} layers in depth: it reads deep".format(layers) if layers >= 2 else
                     "- most of it at one depth: a second layer in front or behind adds depth")
    if picture:
        shade = np.zeros((tall, wide), dtype=np.float32)
        if farthest > near:
            shade[np.isfinite(found)] = 1.0 - 0.8 * (np.log(found[np.isfinite(found)]) -
                                                       math.log(near)) / math.log(farthest / near)
        else:
            shade[np.isfinite(found)] = 1.0
        aif_save_image(np.repeat(shade[:, :, None], 3, axis=2), os.path.abspath(picture))
        lines.append("{:s}: near light, far dark, sky black".format(picture))
    return "\n".join(lines)


def lens_for(target=None, fill=0.6, cam=None):
    """Set the focal length at which target (an object, names, None: the subjects frame() takes)
    fills that share of the picture: of its height, or of its width where that is the tighter
    side; 1 fills it, more is a close-up past the edges. The camera is not moved nor turned:
    aim() or compose() first. An orthographic camera gets its scale. Returns the value set."""
    import numpy as np
    cam = _move_cam(cam)
    if isinstance(fill, bool) or not isinstance(fill, (int, float)) or not 0 < fill <= 4:
        raise ValueError("lens_for: fill is the share of the picture the target fills, over 0 "
                         "and at most 4, not {!r}".format(fill))
    data = cam.data
    if data.type not in {'PERSP', 'ORTHO'}:
        raise ValueError("lens_for: {:s} is panoramic, it has no lens to set".format(cam.name))
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if target is None:
        objects = _subjects(scene, depsgraph)
    else:
        objects = [target] if isinstance(target, (str, bpy.types.Object)) else list(target)
        objects = [_object_of(ob, "target") for ob in objects]
    if not objects:
        raise ValueError("lens_for: nothing to fill the picture with: add objects first")
    points = np.concatenate([_lens_points(ob.evaluated_get(depsgraph)) for ob in objects])
    to_camera = np.array(cam.evaluated_get(depsgraph).matrix_world.normalized().inverted())
    local = points @ to_camera[:3, :3].T + to_camera[:3, 3]
    width, height = _lens_frame(cam, scene)
    if data.type == 'PERSP':
        depth = -local[:, 2]
        if (depth <= data.clip_start).any():
            raise ValueError("lens_for: {:s} reaches behind the camera or around it, no lens "
                             "frames that: move the camera back".format(
                                 ", ".join(ob.name for ob in objects[:3])))
        x, y = local[:, 0] / depth, local[:, 1] / depth
    else:
        x, y = local[:, 0], local[:, 1]
    share = max((x.max() - x.min()) / width, (y.max() - y.min()) / height)
    if share <= 1e-9:
        raise ValueError("lens_for: the target has no size on the picture")
    # Seen through a lens twice as long, all is twice as big: one step is exact.
    if data.type == 'ORTHO':
        data.ortho_scale = max(1e-3, data.ortho_scale * share / fill)
        return round(data.ortho_scale, 4)
    data.lens = max(1.0, min(5000.0, data.lens * fill / share))
    return round(data.lens, 2)


def _focus_depth(cam, point):
    """How far in front of the camera a world point is, along its view: what the depth of field
    measures."""
    return -(cam.matrix_world.inverted() @ Vector(point)).z


def _focus_fstop(cam, distance, near, blur):
    """The f-stop at which what stands behind the focus distance blurs by `blur` of the
    picture's width: the nearest object whose middle is clearly farther (a fifth) and on the
    picture, not those in `near`; nothing behind: the far distance. A point at depth d, sharp at
    s, blurs on the sensor to a disk f * f / N * (d - s) / (d * (s - f)) wide."""
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    width, height = _lens_frame(cam, scene)
    focal = cam.data.lens / 1000.0
    if distance <= focal * 1.01:
        raise ValueError("focus: the focus distance {:.3g} m is inside the lens".format(distance))
    to_camera = cam.matrix_world.inverted()
    behind = []
    for ob in scene.objects:
        if ob in near or ob.hide_render or not _has_surface(ob):
            continue
        evaluated = ob.evaluated_get(depsgraph)
        corners = [to_camera @ (evaluated.matrix_world @ Vector(c)) for c in evaluated.bound_box]
        middle = sum(corners, Vector()) / 8.0
        depth = -middle.z
        if depth > 1.2 * distance and abs(middle.x / depth) < 0.6 * width and \
                abs(middle.y / depth) < 0.6 * height:
            behind.append(depth)
    spread = 1.0 if not behind else (min(behind) - distance) / min(behind)
    # The sensor's width is the picture's width in tangent units times the focal length.
    fstop = focal * spread / ((distance - focal) * blur * width)
    return max(0.1, min(128.0, float("{:.2g}".format(fstop))))


def focus(cam=None, target=None, fstop=2.8, blur=0.01):
    """Depth of field: cam (the scene camera by default) is sharp at target, an object or a
    distance in meters, and blurs what is nearer or farther; smaller fstop, more blur.
    fstop=None turns it off. fstop="auto": the f-stop at which what stands behind target (the
    nearest object clearly farther, else the far distance) blurs by blur, a share of the
    picture's width (0.01 is soft, 0.03 strong); cam.data.dof.aperture_fstop has it.
    Returns the camera."""
    cam = cam or bpy.context.scene.camera
    if isinstance(cam, str):
        cam = _object_of(cam, "camera")
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)")
    dof = cam.data.dof
    if fstop is None:
        dof.use_dof = False
        return cam
    auto = isinstance(fstop, str)
    if auto and fstop != "auto":
        raise ValueError("focus: fstop is a number, \"auto\" or None, not {!r}".format(fstop))
    if auto and (isinstance(blur, bool) or not isinstance(blur, (int, float)) or
                 not 0 < blur < 1):
        raise ValueError("focus: blur is a share of the picture's width, over 0 and under 1 "
                         "(0.01 soft, 0.03 strong), not {!r}".format(blur))
    if auto and cam.data.type != 'PERSP':
        raise ValueError("focus: fstop=\"auto\" needs a perspective camera, {:s} is {:s}".format(
            cam.name, cam.data.type))
    near = []
    if isinstance(target, (bpy.types.Object, str)):
        dof.focus_object = _object_of(target, "target") if isinstance(target, str) else target
        near = [dof.focus_object]
        bpy.context.view_layer.update()
        distance = _focus_depth(cam, dof.focus_object.matrix_world.translation)
    else:
        dof.focus_object = None
        if target is None:
            center, _radius = _cam_bounds(None)
            target = (center - cam.matrix_world.translation).length
            near = _subjects(bpy.context.scene, bpy.context.evaluated_depsgraph_get())
        dof.focus_distance = float(target)
        distance = float(target)
    dof.use_dof = True
    dof.aperture_fstop = _focus_fstop(cam, distance, near, blur) if auto else fstop
    return cam



def turntable(objects=None, turns=1, cam=None, height=0.3, lens=50):
    """The camera goes around the objects (None: the subjects of frame()) once per `turns`
    over the frame range, at the same speed, with no frame twice where it loops. The camera
    rides on an empty "Turntable" at their middle; without one a camera is made that frames
    them. Returns the camera."""
    scene = bpy.context.scene
    center, radius = _cam_bounds(objects)
    if cam is None:
        cam = scene.camera
    if cam is None:
        distance = 2.5 * radius / math.tan(math.radians(25))
        cam = camera(center + Vector((0, -distance, distance * height)), center, lens=lens)
        frame(objects, cam)
    pivot = bpy.data.objects.new("Turntable", None)
    bpy.context.collection.objects.link(pivot)
    pivot = _replace("Turntable", pivot)
    pivot.location = center
    bpy.context.view_layer.update()
    world = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    cam.matrix_world = world
    frames = scene.frame_end - scene.frame_start + 1
    # The last frame stops one step before the first again: a loop shows no frame twice.
    end = 2 * math.pi * turns * (frames - 1) / max(1, frames)
    key(pivot, scene.frame_start, rotation_euler=(0, 0, 0))
    key(pivot, scene.frame_end, rotation_euler=(0, 0, end))
    return cam


def follow(ob, path, frames=None, turn=True):
    """ob goes along the curve path (an object or name) from its start to its end over the
    frames (start, end), the scene's range by default, at even speed; turn: its Y axis points
    where it goes, Z up. Returns ob."""
    ob = _named(ob)
    scene = bpy.context.scene
    path = _named(path, "path")
    if path.type != 'CURVE':
        raise ValueError("{:s} is no curve: make one with curve(...)".format(path.name))
    start, end = frames or (scene.frame_start, scene.frame_end)
    con = next((c for c in ob.constraints if c.type == 'FOLLOW_PATH'), None) or \
        ob.constraints.new('FOLLOW_PATH')
    con.target = path
    con.use_fixed_location = True
    con.use_curve_follow = turn
    con.forward_axis = 'FORWARD_Y'
    con.up_axis = 'UP_Z'
    path.data.use_path = True
    # The constraint adds the path's place to ob's own: ob starts at the origin.
    ob.location = (0, 0, 0)
    con.offset_factor = 0.0
    con.keyframe_insert("offset_factor", frame=start)
    con.offset_factor = 1.0
    con.keyframe_insert("offset_factor", frame=end)
    for fcurve in _fcurves(ob):
        if fcurve.data_path.endswith("offset_factor"):
            for point in fcurve.keyframe_points:
                point.interpolation = 'LINEAR'
    return ob


