# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Wave 30: the sun by the clock and fog in meters. An agent guesses the sun's angles for "late
# afternoon" and a volume density for "light mist"; these take the hour and the distance at
# which things fade.

# Below this elevation of the sun (degrees) the sky is dark: civil twilight ends.
_NIGHT = -6.0
# The world at night: a dark blue that lights a little.
_NIGHT_SKY = ("#0b1430", 0.08)


def time_of_day(hour, latitude=48.0, day=172, north=0.0, strength=1.0):
    """The sky of an hour of the day (0 to 24, solar time): the sun where it stands at that
    latitude (degrees, north +) on that day of the year (172: midsummer, 355: midwinter);
    north: degrees north is turned clockwise from +Y. After dusk a dark blue night sky:
    add lights("night"). Returns (elevation, rotation) of the sun in degrees, as sky() takes."""
    if not 0 <= hour <= 24:
        raise ValueError("time_of_day: hour is 0 to 24, not {!r}".format(hour))
    if not -90 <= latitude <= 90:
        raise ValueError("time_of_day: latitude is -90 to 90, not {!r}".format(latitude))
    lat = math.radians(latitude)
    tilt = math.radians(23.44) * math.sin(2 * math.pi * (day - 81) / 365.0)
    angle = math.radians(15.0 * (hour - 12.0))
    rise = math.asin(max(-1.0, min(1.0, math.sin(lat) * math.sin(tilt) +
                                   math.cos(lat) * math.cos(tilt) * math.cos(angle))))
    # Azimuth clockwise from north: 90 east, 180 south.
    azimuth = math.degrees(math.atan2(math.sin(angle), math.cos(angle) * math.sin(lat) -
                                      math.tan(tilt) * math.cos(lat))) + 180.0
    elevation = math.degrees(rise)
    rotation = (azimuth + north) % 360.0
    if elevation < _NIGHT:
        _sky_world()
        world(_NIGHT_SKY[0], _NIGHT_SKY[1] * strength)
    else:
        sky(elevation, rotation, strength)
    return round(elevation, 1), round(rotation, 1)


def _fog_remove():
    """Take away the fog that fog() made: its box, and its mesh and material once unused."""
    box = bpy.data.objects.get("Fog")
    if box is not None and box.get("aif_fog"):
        data = box.data
        bpy.data.objects.remove(box)
        if data is not None and not data.users:
            bpy.data.meshes.remove(data)


def fog(distance=50.0, color="#dde3ea", height=None):
    """Fog: what is distance meters away fades to 5 % of its color (mist 200, fog 30, thick
    10). A box "Fog" of it holds the scene and the camera; height: only a layer that many
    meters deep over the lowest point of the scene. The sky shows through, faded at the
    horizon. Again: replaced; None or 0 takes it away. Cycles and EEVEE, not look --fast.
    Returns the box."""
    scene = bpy.context.scene
    _fog_remove()
    if not distance:
        return None
    if distance < 0:
        raise ValueError("fog: distance is meters, more than 0, not {!r}".format(distance))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [ob.matrix_world @ Vector(corner) for ob in scene.objects if _has_surface(ob)
              for corner in ob.evaluated_get(depsgraph).bound_box]
    if not points:
        raise ValueError("fog: the fog fills the space of the scene: add objects first")
    eye = scene.camera.matrix_world.translation.copy() if scene.camera else None
    around = points + ([eye] if eye is not None and height is None else [])
    low = Vector([min(p[i] for p in around) for i in range(3)])
    high = Vector([max(p[i] for p in around) for i in range(3)])
    pad = 0.1 * max(high.x - low.x, high.y - low.y, 1.0)
    x0, y0, x1, y1 = low.x - pad, low.y - pad, high.x + pad, high.y + pad
    z0 = min(p.z for p in points)
    z1 = z0 + float(height) if height is not None else high.z + pad
    if z1 <= z0:
        raise ValueError("fog: height is meters over the ground, more than 0, not "
                         "{!r}".format(height))
    data = bpy.data.meshes.new("Fog")
    data.from_pydata([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                      (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [],
                     [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                      (3, 0, 4, 7)])
    mat, tree = material("Fog")
    node = tree.nodes.new("ShaderNodeVolumePrincipled")
    node.inputs["Color"].default_value = (*col(color), 1.0)
    # Light that goes d meters through it keeps exp(-density d): 5 % at the distance.
    node.inputs["Density"].default_value = math.log(20.0) / distance
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs[0], out.inputs["Volume"])
    box = bpy.data.objects.new("Fog", data)
    bpy.context.collection.objects.link(box)
    box["aif_fog"] = True
    data.materials.append(mat)
    # look --fast (Workbench) would show it as a solid box, and frame() would fit it.
    box.display_type = 'WIRE'
    box.hide_select = True
    # EEVEE draws volumes only up to volumetric_end from the camera: as far as the box goes.
    if eye is not None:
        corners = [Vector((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        far = max((corner - eye).length for corner in corners)
        eevee = scene.eevee
        if hasattr(eevee, "volumetric_end") and far > eevee.volumetric_end:
            eevee.volumetric_end = far
    return box


def _volume_only(ob):
    """True for a mesh that is only a volume, fog or smoke: its materials have no surface."""
    materials = [slot.material for slot in ob.material_slots]
    if not materials or None in materials:
        return False
    for mat in materials:
        tree = mat.node_tree
        outputs = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL'] if tree else []
        if not outputs or any(out.inputs["Surface"].is_linked for out in outputs) or \
                not any(out.inputs["Volume"].is_linked for out in outputs):
            return False
    return True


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


def lights(style="studio", target=None, strength=1.0, ratio=None):
    """Lights for the subject: placed around it by its size, aimed at it, as bright on it
    whatever its size. style studio (key, fill, rim), product (soft, from above), outdoor (a
    sun and the blue of the sky) or night. ratio: the key that many times as bright as the
    fill (2 soft, 4 dramatic, 8 low key); None: the style's own. Lights of the names of the
    style are replaced. Returns them."""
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
    scene = bpy.context.scene
    path = bpy.data.objects[path] if isinstance(path, str) else path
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
