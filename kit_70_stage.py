"""kit_70_stage.py (kit part, loaded with the other kit_*.py parts).

Surfaces by name, rigging, physics, film settings, compositing (post), assets in and out.
"""

# -----------------------------------------------------------------------------
# Surfaces by name: concrete, tiles, leather, asphalt, water and more, each a pbr() with the
# patterns and bumps that make it read as that stuff (noise, bricks, cells). By hand each is
# five nodes and numbers an agent guesses.

def _tiles(mat, scale):
    """Square tiles in a grid with thin grout: bricks() made square and not offset."""
    bricks(mat, 4 * scale, ("#f1f0ec", "#e4e2dc"), "#9d988f")
    bricks(mat, 4 * scale, into="bump")
    for node in mat.node_tree.nodes:
        if node.type == 'TEX_BRICK':
            node.offset = 0.0
            node.squash = 1.0
            node.inputs["Brick Width"].default_value = 0.5
            node.inputs["Row Height"].default_value = 0.5
            node.inputs["Mortar Size"].default_value = 0.025
    return mat


# Each kind: (base color, roughness, metallic, then a function of (material, scale)).
SURFACES = {
    "concrete": ("#8f8d88", 0.85, 0, lambda m, s: noise(noise(
        m, 6 * s, 3, ("#9b9994", "#7a7873")), 60 * s, 4, into="bump")),
    "brick": ("#a04a32", 0.8, 0, lambda m, s: bricks(bricks(m, 2.5 * s), 2.5 * s,
                                                     into="bump")),
    "tiles": ("#f1f0ec", 0.2, 0, lambda m, s: _tiles(m, s)),
    "asphalt": ("#3b3b3d", 0.9, 0, lambda m, s: noise(noise(
        m, 30 * s, 2, ("#454547", "#2f2f31")), 200 * s, 2, into="bump")),
    "leather": ("#6b3f24", 0.5, 0, lambda m, s: voronoi(m, 80 * s, into="bump")),
    "ceramic": ("#f4f2ee", 0.08, 0, lambda m, s: _coat(m, 0.8)),
    "rubber": ("#262626", 0.9, 0, lambda m, s: m),
    "paper": ("#f3f0e8", 0.95, 0, lambda m, s: noise(m, 120 * s, 3, into="bump")),
    "brushed_steel": ("#a19e99", 0.3, 1, lambda m, s: noise(m, 4 * s, 2, (0.22, 0.4),
                                                            into="roughness")),
    "rusty_iron": ("#5d5b59", 0.6, 1, lambda m, s: rust(m, 0.7, scale=3 * s)),
    "painted_metal": ("#2e5e8c", 0.4, 0, lambda m, s: rust(m, 0.12, scale=4 * s)),
    "terracotta": ("#b5603a", 0.85, 0, lambda m, s: noise(m, 8 * s, 2, ("#bd6a42",
                                                                         "#a35634"))),
    "marble": ("#f2efe9", 0.15, 0, lambda m, s: marble(m, s)),
    "wood": ("#a87a4f", 0.5, 0, lambda m, s: wood(m, 3 * s)),
    "grass": ("#4d7a2b", 0.9, 0, lambda m, s: noise(noise(
        m, 10 * s, 3, ("#5a8a32", "#3e6624")), 150 * s, 2, into="bump")),
    "sand": ("#d8c08f", 0.95, 0, lambda m, s: noise(noise(
        m, 3 * s, 2, ("#dcc595", "#c9ae7c")), 300 * s, 1, into="bump")),
    "snow": ("#f4f6f8", 0.55, 0, lambda m, s: noise(m, 15 * s, 3, into="bump")),
    "water": ("#2a5d7a", 0.02, 0, lambda m, s: noise(_clear(m, 1.33), 12 * s, 2,
                                                     into="bump")),
    "ice": ("#dfeef5", 0.15, 0, lambda m, s: noise(_clear(m, 1.31), 5 * s, 3,
                                                   into="roughness", colors=(0.05, 0.3))),
    "velvet": ("#6e1423", 1.0, 0, lambda m, s: _sheen(m)),
    "carpet": ("#8a7a68", 1.0, 0, lambda m, s: noise(_sheen(m), 400 * s, 1, into="bump")),
    "gold": ("#ffc356", 0.2, 1, lambda m, s: m),
}


def _coat(mat, amount):
    _principled(mat).inputs["Coat Weight"].default_value = amount
    return mat


def _sheen(mat):
    bsdf = _principled(mat)
    bsdf.inputs["Sheen Weight"].default_value = 1.0
    bsdf.inputs["Sheen Roughness"].default_value = 0.4
    return mat


def _clear(mat, ior):
    """See-through like glass(), with that index of refraction."""
    color = _principled(mat).inputs["Base Color"].default_value[:3]
    return glass(mat.name, _hex(color), _principled(mat).inputs["Roughness"].default_value,
                 ior)


def surface(kind=None, name=None, color=None, scale=1.0):
    """A material that reads as kind: concrete brick tiles asphalt leather ceramic rubber paper
    brushed_steel rusty_iron painted_metal terracotta marble wood grass sand snow water ice
    velvet carpet gold; surface() alone: the kinds. name: its name (None: the kind's,
    "Concrete"). color: another base color; scale: patterns finer (2) or coarser (0.5).
    Patterns sit on the object, per meter of its mesh. Made again: rebuilt in place. Returns
    the material."""
    if kind is None:
        return list(SURFACES)
    if not isinstance(kind, str) or kind not in SURFACES:
        import difflib
        close = difflib.get_close_matches(str(kind), SURFACES, 1)
        raise ValueError("surface: no kind {!r}{:s}; kinds: {:s}".format(
            kind, " (" + close[0] + "?)" if close else "", " ".join(SURFACES)))
    if not isinstance(scale, (int, float)) or not 0.001 <= scale <= 1000:
        raise ValueError("surface: scale is a number, 0.001 to 1000")
    if name is not None and (not isinstance(name, str) or not name):
        raise TypeError("surface: name is a text, not {!r}".format(name))
    base, roughness, metallic, finish = SURFACES[kind]
    mat = pbr(name or kind.replace("_", " ").capitalize(),
              base if color is None else color, roughness, metallic)
    mat = finish(mat, scale)
    mat["aif_surface"] = kind
    return mat

# -----------------------------------------------------------------------------
# Wave 10, rigging: an armature from a list of bones, the mesh bound to it with automatic
# weights, and poses keyed in degrees. Done by hand it takes edit mode, edit bones, a parent
# operator that needs a selection and an active object, and pose-bone rotation modes.

def rig(ob, bones, name=None, weights="AUTO"):
    """An armature for the mesh ob: bones [(name, head, tail), (name, head, tail, parent), ...]
    in world coordinates, a parent by its name; ob is bound to it, weights AUTO (bone heat;
    ENVELOPE where that fails), ENVELOPE, or NONE (vertex groups only, empty). The armature
    is named name or "<ob> Rig" and replaced when run again. Returns the armature."""
    ob = _named(ob, "mesh")
    weights = weights.upper()
    if weights not in ("AUTO", "ENVELOPE", "NONE"):
        raise ValueError("weights is AUTO, ENVELOPE or NONE, not {!r}".format(weights))
    if ob.type != 'MESH':
        raise ValueError("{:s} is no mesh: rig() binds a mesh".format(ob.name))
    rows = [tuple(row) for row in bones]
    names = [row[0] for row in rows]
    for row in rows:
        if len(row) not in (3, 4):
            raise ValueError("a bone is (name, head, tail) or (name, head, tail, parent), "
                             "not {!r}".format(row))
        if len(row) == 4 and row[3] is not None and row[3] not in names:
            raise ValueError("bone {:s}: no bone {!r} to be its parent, there are: {:s}".format(
                row[0], row[3], " ".join(names)))
    name = name or ob.name + " Rig"
    # Bound again: the old armature, its modifier and groups go first.
    for mod in [m for m in ob.modifiers if m.type == 'ARMATURE']:
        ob.modifiers.remove(mod)
    ob.vertex_groups.clear()
    world = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = world
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(arm)
    arm = _replace(name, arm)
    bpy.context.view_layer.update()
    with ctx(arm, "EDIT"):
        edit_bones = arm.data.edit_bones
        made = {}
        for row in rows:
            bone = edit_bones.new(row[0])
            bone.head, bone.tail = Vector(row[1]), Vector(row[2])
            if (bone.tail - bone.head).length < 1e-6:
                raise ValueError("bone {:s} has no length: head and tail are one point".format(
                    row[0]))
            made[row[0]] = bone
        for row in rows:
            if len(row) == 4 and row[3] is not None:
                made[row[0]].parent = made[row[3]]
                # A child that starts where its parent ends moves with it like a joint.
                made[row[0]].use_connect = (made[row[3]].tail - made[row[0]].head).length < 1e-4
    kind = {"AUTO": 'ARMATURE_AUTO', "ENVELOPE": 'ARMATURE_ENVELOPE',
            "NONE": 'ARMATURE_NAME'}[weights]
    with ctx([arm, ob]):
        bpy.ops.object.parent_set(type=kind, keep_transform=True)
    if weights == "AUTO" and not _rig_weighted(ob):
        # Bone heat finds no solution on meshes with holes or loose parts: envelopes then.
        ob.vertex_groups.clear()
        with ctx([arm, ob]):
            bpy.ops.object.parent_set(type='ARMATURE_ENVELOPE', keep_transform=True)
    if weights != "NONE":
        _rig_fill(ob, arm)
    return arm


def _rig_fill(ob, arm):
    """Vertices left without a weight (bone heat misses loose parts and the insides of pieces
    that overlap) go to the bone nearest them: else they stay behind when it moves. Returns
    how many."""
    import numpy as np
    empty = [v.index for v in ob.data.vertices if not any(g.weight > 0 for g in v.groups)]
    bones = [bone for bone in arm.data.bones if bone.use_deform]
    if not empty or not bones:
        return 0
    to_arm = arm.matrix_world.inverted() @ ob.matrix_world
    points = np.array([tuple(to_arm @ ob.data.vertices[i].co) for i in empty])
    far = []
    for bone in bones:
        head, tail = np.array(bone.head_local), np.array(bone.tail_local)
        axis = tail - head
        t = np.clip((points - head) @ axis / max(1e-12, float(axis @ axis)), 0.0, 1.0)
        far.append(np.linalg.norm(points - (head + t[:, None] * axis), axis=1))
    nearest = np.argmin(np.array(far), axis=0)
    for k, bone in enumerate(bones):
        chosen = [empty[i] for i in np.nonzero(nearest == k)[0]]
        if chosen:
            group = ob.vertex_groups.get(bone.name) or ob.vertex_groups.new(name=bone.name)
            group.add(chosen, 1.0, 'REPLACE')
    return len(empty)


def _rig_weighted(ob):
    """True when some vertex has a weight in a group."""
    return any(group.weight > 0 for vertex in ob.data.vertices for group in vertex.groups)


def pose(arm, bone, frame=None, rot=None, loc=None, scale=None):
    """Pose a bone of the armature: rot in degrees (x, y, z) around the bone's own axes, loc and
    scale as in bpy; with frame, keyed there. Returns the pose bone."""
    arm = _named(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("{:s} is no armature: make one with rig(...)".format(arm.name))
    if bone not in arm.pose.bones:
        import difflib
        close = difflib.get_close_matches(bone, arm.pose.bones.keys(), 3)
        raise ValueError("no bone {!r} in {:s}{:s}".format(bone, arm.name, (
            ", close: " + ", ".join(close)) if close else ", bones: " + " ".join(
                arm.pose.bones.keys())))
    pb = arm.pose.bones[bone]
    paths = []
    if rot is not None:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = _radians(rot)
        paths.append("rotation_euler")
    if loc is not None:
        pb.location = loc
        paths.append("location")
    if scale is not None:
        pb.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
        paths.append("scale")
    if frame is not None:
        for path in paths:
            pb.keyframe_insert(path, frame=frame)
        for curve in _fcurves(arm):
            if curve.data_path.startswith('pose.bones["{:s}"]'.format(bone)):
                for point in curve.keyframe_points:
                    if abs(point.co.x - frame) < 1e-3:
                        point.interpolation = 'BEZIER'
    bpy.context.view_layer.update()
    return pb


# -----------------------------------------------------------------------------
# Wave 11, physics: rigid bodies, colliders, cloth and baking. A simulation is computed frame
# after frame; a render or look that jumps to frame 60 shows it at its start unless it is baked.

# Cloth presets: (mass kg, tension and compression stiffness, bending, air damping).
_CLOTH = {"cotton": (0.3, 15, 0.5, 1.0), "silk": (0.15, 5, 0.05, 1.0),
          "leather": (0.4, 80, 150, 1.0), "rubber": (3.0, 15, 25, 1.0),
          "denim": (1.0, 40, 10, 1.0)}


def _phys_world():
    """The rigid body world of the scene, made if there is none, its cache over the film."""
    scene = bpy.context.scene
    if scene.rigidbody_world is None:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    if world.collection is None:
        world.collection = bpy.data.collections.new("RigidBodyWorld")
    world.point_cache.frame_start = scene.frame_start
    world.point_cache.frame_end = scene.frame_end
    return world


def rigid(ob, kind="ACTIVE", mass=1.0, shape="CONVEX_HULL", friction=0.5, bounce=0.1):
    """ob takes part in the rigid body simulation: kind ACTIVE (falls, collides) or PASSIVE
    (stays, others hit it); shape CONVEX_HULL, MESH (exact, for passive ground), BOX, SPHERE.
    Again: the settings change. Returns ob."""
    ob = _named(ob)
    kind, shape = kind.upper(), shape.upper()
    if kind not in ("ACTIVE", "PASSIVE"):
        raise ValueError("kind is ACTIVE or PASSIVE, not {!r}".format(kind))
    _phys_world()
    if ob.rigid_body is None:
        op("rigidbody.object_add", ob, type=kind)
    body = ob.rigid_body
    body.type = kind
    body.collision_shape = shape
    if shape in ("MESH", "CONVEX_HULL") and not body.use_margin:
        # Bullet's own margin of these is 4 cm outside the mesh: what rests on a collider at
        # the start is pushed out, jumps 10 to 20 cm and then floats 4 cm over it. 1 mm: none
        # to see, and steady. A margin the user turned on stays.
        body.use_margin = True
        body.collision_margin = 0.001
    body.mass = mass
    body.friction = friction
    body.restitution = bounce
    _rb_mesh_source(ob)
    return ob


# Modifiers that leave the mesh as it is: a rigid body shape of the base mesh is the same.
_RB_SAME_MESH = {'COLLISION'}


def _rb_mesh_source(ob):
    """The shape of a rigid body from the base mesh when its modifiers do not change it. Blender
    (seen in 5.3) reads the deformed mesh of an object for its shape while the depsgraph builds
    that mesh again on another thread: a Collision modifier re-evaluates it every frame, and a
    bake or a frame change of a collider with the default DEFORM source crashed now and then
    (Segmentation fault in rigidbody_validate_sim_shape). The base mesh is not rebuilt. A
    modifier that changes the mesh added later: DEFORM again, unless BASE was the user's."""
    body = ob.rigid_body
    if body is None or ob.type != 'MESH':
        return
    same = all(mod.type in _RB_SAME_MESH for mod in ob.modifiers)
    if same and body.mesh_source == 'DEFORM':
        body.mesh_source = 'BASE'
        ob["aif_rb_base"] = True
    elif not same and body.mesh_source == 'BASE' and ob.get("aif_rb_base"):
        body.mesh_source = 'DEFORM'
        del ob["aif_rb_base"]


def collider(ob, friction=0.5, bounce=0.0):
    """ob stays where it is and stops what falls on it: a passive rigid body (exact shape) and a
    collision for cloth. Returns ob."""
    ob = _named(ob)
    rigid(ob, "PASSIVE", shape="MESH", friction=friction, bounce=bounce)
    if not any(mod.type == 'COLLISION' for mod in ob.modifiers):
        ob.modifiers.new("Collision", 'COLLISION')
    _rb_mesh_source(ob)
    ob.collision.cloth_friction = 5 + 20 * friction
    return ob


def cloth(ob, preset="cotton", pin=None, quality=5):
    """ob is cloth: it falls and drapes over colliders. preset cotton silk leather rubber denim;
    pin: a vertex group (name) whose vertices stay put. The mesh needs vertices to bend: a
    plane of 4 corners can not fold, subdivide it (add('grid', ...) or modifier SUBSURF before).
    Again: the settings change. Returns the Cloth modifier."""
    ob = _named(ob)
    if preset not in _CLOTH:
        raise ValueError("no preset {!r}, use: {:s}".format(preset, " ".join(_CLOTH)))
    if ob.type != 'MESH':
        raise ValueError("{:s} is no mesh: cloth needs one".format(ob.name))
    mod = next((m for m in ob.modifiers if m.type == 'CLOTH'), None) or \
        ob.modifiers.new("Cloth", 'CLOTH')
    mass, stiffness, bending, air = _CLOTH[preset]
    settings = mod.settings
    settings.quality = quality
    settings.mass = mass
    settings.tension_stiffness = settings.compression_stiffness = stiffness
    settings.bending_stiffness = bending
    settings.air_damping = air
    mod.collision_settings.use_self_collision = False
    if pin is not None:
        if pin not in ob.vertex_groups:
            raise ValueError("no vertex group {!r} on {:s} to pin, there are: {:s}".format(
                pin, ob.name, " ".join(ob.vertex_groups.keys()) or "none"))
        settings.vertex_group_mass = pin
    scene = bpy.context.scene
    mod.point_cache.frame_start = scene.frame_start
    mod.point_cache.frame_end = scene.frame_end
    return mod


def _phys_caches(scene):
    """(owner name, point cache) of every simulation of the scene."""
    caches = []
    if scene.rigidbody_world is not None and scene.rigidbody_world.enabled:
        caches.append(("rigid bodies", scene.rigidbody_world.point_cache))
    for ob in scene.objects:
        for mod in ob.modifiers:
            cache = getattr(mod, "point_cache", None)
            if cache is not None and mod.show_render:
                caches.append((ob.name, cache))
        for system in getattr(ob, "particle_systems", ()):
            # Hair without dynamics (hair(), fur) stands as grown: nothing to simulate or bake.
            if system.settings.type == 'HAIR' and not system.use_hair_dynamics:
                continue
            caches.append((ob.name, system.point_cache))
    return caches


def bake():
    """Compute every simulation of the scene over its frames and keep it: then any frame, in
    any order (look --frame, render --every), shows the right state. Run again after changing
    the scene. Returns the number of simulations baked."""
    scene = bpy.context.scene
    caches = _phys_caches(scene)
    if not caches:
        raise ValueError("nothing to bake: no rigid body, cloth or particles in the scene")
    for _owner, cache in caches:
        cache.frame_start = scene.frame_start
        cache.frame_end = scene.frame_end
    world = scene.rigidbody_world
    if world is not None and world.collection is not None:
        # Modifiers added after rigid(): the shape source again (see _rb_mesh_source).
        for ob in world.collection.objects:
            _rb_mesh_source(ob)
    if world is not None:
        # Its cache reset: Blender 4.2 bakes on from frames it kept after a body changed.
        world.time_scale = world.time_scale
    now = scene.frame_current
    import time
    total = scene.frame_end - scene.frame_start + 1
    began = time.time()
    most = [0]

    def baked(scene, *rest):
        # The agent sees how far it is while it runs: "120/400 frames baked, about 60 s left".
        # Blender goes back to the first frame at the end: the count only grows.
        done = most[0] = max(most[0], min(total, scene.frame_current - scene.frame_start + 1))
        left = (time.time() - began) * (total - done) / done if done else 0
        try:
            long = time.time() - began + left > 60
            progress(done, total, "frames baked" + (", about {:.0f} s left".format(left)
                                                    if left >= 1 else "") +
                     (" (simulate --detach: in the background)" if long else ""))
        except BaseException:
            # A time limit that ends here cannot stop the bake: Blender prints what a handler
            # raises and bakes on. The bake runs to its end and is kept.
            pass
    bpy.app.handlers.frame_change_post.append(baked)
    try:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.ptcache.free_bake_all()
            bpy.ops.ptcache.bake_all(bake=True)
    finally:
        bpy.app.handlers.frame_change_post.remove(baked)
    scene.frame_set(now)
    return len(caches)


# -----------------------------------------------------------------------------
# Wave 12, output: film settings in one call, the GPU when there is one. The commands still,
# render --estimate and video --fps/--quality/--audio use the functions at the end of the file.

def film(transparent=None, motion_blur=None, time_limit=None, denoise=None):
    """Settings of the picture, each left as it is when None: transparent background (PNG,
    EXR and a .webm video keep it; an .mp4 shows black there), motion_blur, time_limit seconds
    a frame may take (0: none; Cycles, EEVEE from Blender 5.3), denoise (Cycles; "accurate":
    slower, for noisy albedo such as depth of field at few samples). Returns them as they are
    now."""
    scene = bpy.context.scene
    render = scene.render
    if transparent is not None:
        render.film_transparent = bool(transparent)
    if motion_blur is not None:
        render.use_motion_blur = bool(motion_blur)
    if time_limit is not None:
        for engine in (scene.eevee, getattr(scene, "cycles", None)):
            if engine is not None and hasattr(engine, "time_limit"):
                engine.time_limit = float(time_limit)
    if denoise is not None and hasattr(scene, "cycles"):
        # "accurate": the guiding passes cleaned the slow, careful way (noisy albedo, depth of
        # field at few samples); "fast": the default of render_setup.
        kind = str(denoise).lower() if isinstance(denoise, str) else None
        if kind is not None and kind not in ("accurate", "fast"):
            raise ValueError("denoise is True, False, \"fast\" or \"accurate\", not {!r}"
                             .format(denoise))
        scene.cycles.use_denoising = bool(denoise)
        if kind:
            scene.cycles.denoising_prefilter = kind.upper()
    # EEVEE has a time limit from Blender 5.3 on, Cycles before.
    limits = [engine.time_limit for engine in (scene.eevee, getattr(scene, "cycles", None))
              if engine is not None and hasattr(engine, "time_limit")]
    return {"transparent": render.film_transparent, "motion_blur": render.use_motion_blur,
            "time_limit": limits[0] if limits else None,
            "denoise": scene.cycles.use_denoising if hasattr(scene, "cycles") else None}


def use_gpu():
    """Cycles on the GPU when the machine has one (OPTIX CUDA HIP METAL ONEAPI), else on the
    CPU. Returns the kind used: "CUDA", or "CPU"."""
    scene = bpy.context.scene
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is not None:
        prefs = addon.preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            devices = [device for device in prefs.devices if device.type == kind]
            if devices:
                for device in devices:
                    device.use = True
                scene.cycles.device = 'GPU'
                return kind
        prefs.compute_device_type = 'NONE'
    if hasattr(scene, "cycles"):
        scene.cycles.device = 'CPU'
    return "CPU"


# -----------------------------------------------------------------------------
# Wave 13, compositing: effects on every rendered picture in one call, built from the node
# groups Blender ships, as a compositor effect of Blender 5 (the scene's node tree of 4.x is
# deprecated there). Done by hand: an empty node group, its interface, group nodes, links.

_POST = "AI Post"
# The effects in the order they work on the picture: (argument, node group, its input).
_POST_STEPS = (("bloom", "Bloom", "Strength"), ("aberration", "Chromatic Aberration", "Factor"),
               ("contrast", "Tune Image", "Contrast"), ("vignette", "Vignette", "Factor"),
               ("grain", "Film Grain", "Factor"))
# What is done to the picture, in this order: the photo behind it first (it blurs and glows with
# the rest), the color of each shot before the film's own contrast, vignette and grain.
_POST_ORDER = ("backdrop", "defocus", "bloom", "flare", "aberration", "color", "contrast",
               "vignette", "grain")


def post(bloom=0, vignette=0, grain=0, contrast=0, aberration=0, flare=0, defocus=0):
    """Effects on the rendered picture, in every frame, look and still: bloom (a glow around
    bright parts, 1 is clear), vignette (darker corners, 0 to 1), grain (film grain, 0 to 1),
    contrast (-1 to 1), aberration (color fringes, 0 to 1), flare (streaks and ghosts of the
    brightest parts, as a lens makes them, 0 to 1), defocus (depth of field from the render's
    depth: the f-stop, 1.4 strong, 8 weak; sharp at the camera's focus, focus()). All 0: no
    effects. Again: the effects are set anew; backdrop() and shot_color() stay. Returns the
    compositor node tree, or None."""
    scene = bpy.context.scene
    amounts = {"bloom": bloom, "aberration": aberration, "contrast": contrast,
               "vignette": vignette, "grain": grain, "flare": flare, "defocus": defocus}
    for key, value in amounts.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("post({:s}=) is a number, not {!r}".format(key, value))
        if value < 0 and key != "contrast":
            raise ValueError("post({:s}=) is 0 or more, not {!r}".format(key, value))
    if defocus and scene.camera is None:
        raise ValueError("post(defocus=) blurs by the camera's focus: the scene has no camera")
    _post_own(scene)
    scene["aif_post"] = {key: float(value) for key, value in amounts.items() if value}
    return _post_build(scene)


def _post_own(scene):
    """Blender 5.0 to 5.2: a compositing node group of the scene's own (not post()'s) is not
    replaced: an error says how to free it."""
    if getattr(scene, "compositor_effects", None) is None and \
            hasattr(scene, "compositing_node_group"):
        old = scene.compositing_node_group
        if old is not None and old.name != _POST:
            raise ValueError("the scene has a compositing node group of its own, {!r}: post() "
                             "would replace it; scene.compositing_node_group = None "
                             "first".format(old.name))


def _post_kept(scene):
    """What post(), backdrop() and shot_color() keep in the scene: (amounts, photo, colors)."""
    amounts = {key: float(value) for key, value in dict(scene.get("aif_post", {})).items()}
    photo = scene.get("aif_backdrop")
    colors = sorted([float(v) for v in row] for row in scene.get("aif_shot_color", []))
    return amounts, (dict(photo) if photo else None), colors


def _post_build(scene):
    """The scene's compositor anew from what post(), backdrop() and shot_color() keep in it: the
    photo behind, depth of field, glow and flare, fringes, the color of each shot, contrast,
    vignette, grain, in this order. Effects of Blender 5.3, the scene's node group of 5.0 to
    5.2, the scene's node tree before. Nothing kept: none. Returns the node tree, or None."""
    amounts, photo, colors = _post_kept(scene)
    wanted = bool(any(amounts.values()) or photo or colors)
    if amounts.get("defocus"):
        # The depth of each pixel, which the blur is measured by.
        bpy.context.view_layer.use_pass_z = True
    effects = getattr(scene, "compositor_effects", None)
    # Blender 5.0 to 5.2 have no effects: the scene's compositing node group, which takes the
    # picture from a Render Layers node.
    legacy = effects is None
    if legacy and not hasattr(scene, "compositing_node_group"):
        return _post_scene_nodes(scene, amounts, photo, colors)
    _post_own(scene)
    old = scene.compositing_node_group if legacy else effects.get(_POST)
    if not wanted:
        if old is not None and legacy:
            scene.compositing_node_group = None
        elif old is not None:
            effects.remove(old)
        return None
    tree = bpy.data.node_groups.get(_POST)
    if tree is None or tree.bl_idname != 'CompositorNodeTree':
        tree = bpy.data.node_groups.new(_POST, 'CompositorNodeTree')
    tree.nodes.clear()
    tree.interface.clear()
    tree.animation_data_clear()
    if not legacy:
        tree.interface.new_socket("Image", in_out='INPUT', socket_type='NodeSocketColor')
    tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    begin = tree.nodes.new("CompositorNodeRLayers" if legacy else "NodeGroupInput")
    end = tree.nodes.new("NodeGroupOutput")
    socket = begin.outputs["Image"] if legacy else begin.outputs[0]
    layers = [begin if legacy else None]
    place = [0]

    def add(kind, label):
        node = tree.nodes.new(kind)
        node.name = node.label = label
        place[0] += 1
        node.location = (200 * place[0], 0)
        return node

    def depth():
        if layers[0] is None:
            # An effect of 5.3 gets the picture alone: the depth from the render's layers.
            layers[0] = tree.nodes.new("CompositorNodeRLayers")
            layers[0].location = (0, -300)
        return layers[0].outputs["Depth"]

    shipped = {item for names in _shape_assets().values() for item in names}
    groups = {argument: (group, setting) for argument, group, setting in _POST_STEPS}
    for step in _POST_ORDER:
        if step == "backdrop":
            if photo:
                socket = _post_photo(tree, add, socket, photo)
        elif step == "defocus":
            if amounts.get("defocus"):
                socket = _post_defocus(tree, add, socket, depth(), scene, amounts["defocus"])
        elif step == "flare":
            if amounts.get("flare"):
                socket = _post_flare(tree, add, socket, amounts["flare"])
        elif step == "color":
            if colors:
                socket = _post_color(tree, add, socket, colors, scene)
        elif amounts.get(step):
            group, setting = groups[step]
            if group == "Bloom" and group not in shipped:
                # Blender 5.2 ships no Bloom group: the bloom of the Glare node is what it is
                # made of.
                node = add("CompositorNodeGlare", group)
                node.inputs["Type"].default_value = "Bloom"
                node.inputs["Strength"].default_value = amounts[step]
            else:
                node = essentials(group, tree, **{setting: amounts[step]})
                place[0] += 1
                node.location = (200 * place[0], 0)
            tree.links.new(socket, node.inputs[0])
            socket = node.outputs[0]
    end.location = (200 * (place[0] + 1), 0)
    tree.links.new(socket, end.inputs[0])
    if legacy:
        scene.compositing_node_group = tree
        scene.render.use_compositing = True
        return tree
    effect = old or effects.new(name=_POST)
    effect.node_group = tree
    effect.enable_for_render = True
    return tree


def _post_photo(tree, add, socket, photo):
    """The photo of backdrop() behind the picture: at the render's size, the picture over it.
    Returns the socket of the two."""
    node = add("CompositorNodeImage", "Backdrop")
    node.image = bpy.data.images.load(photo["path"], check_existing=True)
    size = add("CompositorNodeScale", "Backdrop Size")
    fit = photo.get("fit", "cover")
    if "Type" in size.inputs:
        size.inputs["Type"].default_value = "Render Size"
        size.inputs["Frame Type"].default_value = _BACKDROP_FITS[fit].title()
    else:
        size.space = 'RENDER_SIZE'
        size.frame_method = _BACKDROP_FITS[fit]
    tree.links.new(node.outputs["Image"], size.inputs[0])
    over = add("CompositorNodeAlphaOver", "Backdrop Over")
    # Blender 5: Background and Foreground; before: two inputs named Image, back first.
    back = over.inputs["Background"] if "Background" in over.inputs else over.inputs[1]
    front = over.inputs["Foreground"] if "Foreground" in over.inputs else over.inputs[2]
    tree.links.new(size.outputs[0], back)
    tree.links.new(socket, front)
    return over.outputs[0]


def _post_defocus(tree, add, socket, depth, scene, fstop):
    """Depth of field by the scene camera's lens and focus, at this f-stop. Returns its
    socket."""
    node = add("CompositorNodeDefocus", "Defocus")
    node.scene = scene
    node.use_zbuffer = True
    node.f_stop = float(fstop)
    node.blur_max = 64.0
    tree.links.new(socket, node.inputs["Image"])
    tree.links.new(depth, node.inputs["Z"])
    return node.outputs[0]


def _post_glare(node, kind, strength, **settings):
    """A Glare node of a kind (BLOOM GHOSTS STREAKS ...) at a strength: inputs of Blender 5,
    properties and inputs of 4.4 and 4.5, properties and mix of 4.2."""
    if "Type" in node.inputs:
        node.inputs["Type"].default_value = kind.title()
        node.inputs["Quality"].default_value = "High"
    else:
        node.glare_type = kind
        node.quality = 'HIGH'
    names = {"threshold": "Threshold", "streaks": "Streaks", "fade": "Fade",
             "angle_offset": "Streaks Angle"}
    for key, value in settings.items():
        if names[key] in node.inputs:
            node.inputs[names[key]].default_value = value
        else:
            setattr(node, key, value)
    if "Strength" in node.inputs:
        node.inputs["Strength"].default_value = strength
    else:
        # 4.2: mix -1 is the picture alone, 1 the glare alone.
        node.mix = max(-0.95, min(0.5, -1.0 + 0.2 * strength))


def _post_flare(tree, add, socket, amount):
    """Ghosts (bright copies along the lens's axis) and six streaks of the brightest parts.
    Returns the socket after them."""
    ghosts = add("CompositorNodeGlare", "Flare Ghosts")
    _post_glare(ghosts, "GHOSTS", 0.25 * amount, threshold=2.0)
    tree.links.new(socket, ghosts.inputs[0])
    streaks = add("CompositorNodeGlare", "Flare Streaks")
    _post_glare(streaks, "STREAKS", 0.4 * amount, threshold=2.0, streaks=6, fade=0.9,
                angle_offset=0.2)
    tree.links.new(ghosts.outputs[0], streaks.inputs[0])
    return streaks.outputs[0]


def _post_multiply(add, label):
    """A node that multiplies the picture by a color: (node, picture in, color in, out). Mix RGB
    before Blender 5, the Mix node of shaders from 5 on."""
    if hasattr(bpy.types, "CompositorNodeMixRGB"):
        node = add("CompositorNodeMixRGB", label)
        node.blend_type = 'MULTIPLY'
        node.inputs[0].default_value = 1.0
        return node, node.inputs[1], node.inputs[2], node.outputs[0]
    node = add("ShaderNodeMix", label)
    node.data_type = 'RGBA'
    node.blend_type = 'MULTIPLY'

    def find(sockets, key):
        return next(s for s in sockets if s.identifier == key)
    find(node.inputs, "Factor_Float").default_value = 1.0
    return (node, find(node.inputs, "A_Color"), find(node.inputs, "B_Color"),
            find(node.outputs, "Result_Color"))


def _shot_tint(warmth):
    """The color the picture is multiplied by for a warmth from -1 (blue) to 1 (orange): a
    black body from 13000 K to 3250 K against 6500 K, its brightness kept."""
    if not warmth:
        return (1.0, 1.0, 1.0)
    rgb = [c / w for c, w in zip(_kelvin_linear(6500.0 * 2.0 ** -warmth),
                                 _kelvin_linear(6500.0))]
    luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return tuple(c / luma for c in rgb)


def _post_color(tree, add, socket, colors, scene):
    """The color of each shot: exposure, saturation, warmth, keyed where each starts, held
    (constant) to the next. Returns the socket after them."""
    exposure = add("CompositorNodeExposure", "Shot Exposure")
    saturation = add("CompositorNodeHueSat", "Shot Saturation")
    _node, picture, tint, out = _post_multiply(add, "Shot Warmth")
    tree.links.new(socket, exposure.inputs["Image"])
    tree.links.new(exposure.outputs[0], saturation.inputs["Image"])
    tree.links.new(saturation.outputs[0], picture)
    targets = (exposure.inputs["Exposure"], saturation.inputs["Saturation"], tint)
    rows = [list(row) for row in colors]
    if rows[0][0] > scene.frame_start:
        # Before the first shot with a color: the picture as it is.
        rows.insert(0, [scene.frame_start, 0.0, 1.0, 0.0])
    for start, stops, amount, warmth in rows:
        targets[0].default_value = stops
        targets[1].default_value = amount
        targets[2].default_value = _shot_tint(warmth) + (1.0,)
        if len(rows) > 1:
            for target in targets:
                target.keyframe_insert("default_value", frame=int(start))
    for curve in _fcurves(tree):
        if "Shot " in curve.data_path:
            for point in curve.keyframe_points:
                point.interpolation = 'CONSTANT'
    return out


def _post_scene_nodes(scene, amounts, photo=None, colors=()):
    """post() before Blender 5: nodes in the scene's own compositing tree, between its Render
    Layers and Composite node, all named "{_POST} ...". No grain there (no noise node)."""
    scene.use_nodes = True
    tree = scene.node_tree
    for node in [node for node in tree.nodes if node.name.startswith(_POST)]:
        tree.nodes.remove(node)
    curves = _fcurves(tree)
    for curve in [c for c in curves if '"' + _POST in c.data_path]:
        curves.remove(curve)

    def first(kind):
        return next((n for n in tree.nodes if n.bl_idname == kind), None) or tree.nodes.new(kind)

    layers = first("CompositorNodeRLayers")
    composite = first("CompositorNodeComposite")
    socket = layers.outputs["Image"]

    def add(kind, label):
        node = tree.nodes.new(kind)
        node.name = _POST + " " + label
        node.label = label
        node.location = (200 * (len(tree.nodes) - 2), 0)
        return node

    def chain(node, into=0):
        tree.links.new(socket, node.inputs[into])
        return node.outputs[0]

    if photo:
        socket = _post_photo(tree, add, socket, photo)
    if amounts.get("defocus"):
        socket = _post_defocus(tree, add, socket, layers.outputs["Depth"], scene,
                               amounts["defocus"])
    if amounts.get("bloom"):
        glare = add("CompositorNodeGlare", "Bloom")
        # The strength of 4.2's mix matches the one of 4.5 (measured from 0.5 to 3).
        _post_glare(glare, "BLOOM", amounts["bloom"], threshold=1.0)
        socket = chain(glare)
    if amounts.get("flare"):
        socket = _post_flare(tree, add, socket, amounts["flare"])
    if amounts.get("aberration"):
        lens = add("CompositorNodeLensdist", "Aberration")
        lens.inputs["Dispersion"].default_value = 0.1 * min(1.0, amounts["aberration"])
        socket = chain(lens)
    if colors:
        socket = _post_color(tree, add, socket, colors, scene)
    if amounts.get("contrast"):
        bright = add("CompositorNodeBrightContrast", "Contrast")
        bright.inputs["Contrast"].default_value = 50.0 * amounts["contrast"]
        socket = chain(bright)
    if amounts.get("vignette"):
        ellipse = add("CompositorNodeEllipseMask", "Vignette Mask")
        ellipse.width = ellipse.height = 0.95
        ellipse.inputs["Value"].default_value = 1.0
        blur = add("CompositorNodeBlur", "Vignette Blur")
        blur.use_relative = True
        blur.factor_x = blur.factor_y = 30.0
        tree.links.new(ellipse.outputs[0], blur.inputs[0])
        mix = add("CompositorNodeMixRGB", "Vignette")
        mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = min(1.0, amounts["vignette"])
        tree.links.new(blur.outputs[0], mix.inputs[2])
        socket = chain(mix, 1)
    if amounts.get("grain"):
        print("post(): no grain before Blender 5, the rest is set")
    tree.links.new(socket, composite.inputs["Image"])
    scene.render.use_compositing = True
    return tree if (any(amounts.values()) or photo or colors) else None


# backdrop(fit=): how the photo meets the picture's size, as the Scale node says it.
_BACKDROP_FITS = {"cover": "CROP", "stretch": "STRETCH"}


def backdrop(path=None, fit="cover"):
    """A photo behind what renders, in every frame, look and still: the film is transparent,
    the picture goes over the photo in the compositor. fit: cover (fills the picture, its
    edges cut) or stretch (all of it, out of shape). The view transform works on the photo too:
    tone(transform="Standard") shows it as it is. A shadow on it: shadow_catcher(ground).
    None: no photo, the film as it was. Returns one line."""
    scene = bpy.context.scene
    # A copy: what the scene keeps is gone (freed) once deleted.
    old = scene.get("aif_backdrop")
    old = dict(old) if old else None
    if path is None:
        if old:
            del scene["aif_backdrop"]
            # Transparent as it was, or for a shadow catcher's shadows.
            scene.render.film_transparent = bool(old.get("transparent")) or bool(
                _catchers(scene))
        _post_build(scene)
        return "no backdrop"
    if fit not in _BACKDROP_FITS:
        raise ValueError("fit is one of {:s}, not {!r}".format(" ".join(_BACKDROP_FITS), fit))
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    _post_own(scene)
    image = bpy.data.images.load(full, check_existing=True)
    width, height = image.size
    if not width:
        raise ValueError("{:s} is no picture Blender reads".format(path))
    # The film as it was before a backdrop or a shadow catcher made it transparent.
    before = old["transparent"] if old else scene.get("aif_catcher_transparent",
                                                      scene.render.film_transparent)
    scene["aif_backdrop"] = {"path": full, "fit": fit, "transparent": bool(before)}
    scene.render.film_transparent = True
    _post_build(scene)
    view = scene.view_settings.view_transform
    return "{:s} ({:d}x{:d}) behind the picture, {:s}{:s}".format(
        os.path.basename(full), width, height, fit, "" if view == "Standard" else
        "; the view transform {:s} changes its colors too: tone(transform=\"Standard\") keeps "
        "them".format(view))


def _catchers(scene):
    """The objects of the scene that catch shadows. (Lights have the flag on, it means nothing
    there.)"""
    return [ob for ob in scene.objects if ob.is_shadow_catcher and _has_surface(ob)]


def shadow_catcher(ob=None):
    """ob (an object, its name, or a list) shows only the shadows that fall on it: transparent
    but for them, the ground of a photo behind (backdrop()) or of a film to lay over. Cycles
    only: the engine becomes Cycles, the film transparent. None: no object catches shadows.
    Returns one line."""
    scene = bpy.context.scene
    if ob is None:
        names = [each.name for each in _catchers(scene)]
        for name in names:
            scene.objects[name].is_shadow_catcher = False
        if "aif_catcher_transparent" in scene:
            if not scene.get("aif_backdrop"):
                # The film as it was before the first catcher.
                scene.render.film_transparent = bool(scene["aif_catcher_transparent"])
            del scene["aif_catcher_transparent"]
        return "no shadow catcher" + (" ({:s} renders again)".format(", ".join(names))
                                      if names else "")
    obs = [bpy.data.objects[each] if isinstance(each, str) else each
           for each in (ob if isinstance(ob, (list, tuple)) else [ob])]
    flat = [each.name for each in obs if not _has_surface(each)]
    if flat:
        raise ValueError("{:s} has no surface to catch shadows on".format(flat[0]))
    for each in obs:
        each.is_shadow_catcher = True
    if "aif_catcher_transparent" not in scene:
        photo = scene.get("aif_backdrop")
        scene["aif_catcher_transparent"] = bool(
            photo["transparent"] if photo else scene.render.film_transparent)
    scene.render.film_transparent = True
    engine = scene.render.engine
    scene.render.engine = 'CYCLES'
    # A material that takes no light (flat(), an emission) gets no shadow to show.
    unlit = [each.name for each in obs if each.material_slots and not any(
        slot.material and slot.material.node_tree and any(
            node.type.startswith("BSDF") for node in slot.material.node_tree.nodes)
        for slot in each.material_slots)]
    return "{:s} {:s} the shadows, the film is transparent{:s}{:s}".format(
        ", ".join(each.name for each in obs), "catch" if len(obs) > 1 else "catches",
        "" if engine == 'CYCLES' else "; the engine is Cycles now ({:s} has no shadow "
        "catcher)".format(engine.replace("BLENDER_", "").replace("_NEXT", "")),
        "; {:s}: its material takes no light, no shadow shows: pbr()".format(
            ", ".join(unlit)) if unlit else "")


# shot_color(look=): a grade by name: (exposure in stops, saturation, warmth -1 to 1).
_SHOT_LOOKS = {"neutral": (0.0, 1.0, 0.0), "warm": (0.0, 1.05, 0.5), "cool": (0.0, 0.95, -0.5),
               "golden": (0.2, 1.15, 0.8), "night": (-1.0, 0.6, -0.7),
               "bleach": (0.15, 0.45, 0.0), "vivid": (0.0, 1.4, 0.0), "noir": (0.0, 0.0, 0.0),
               "dark": (-0.7, 1.0, 0.0), "bright": (0.5, 1.0, 0.0)}


def shot_color(start=None, look=None, exposure=None, saturation=None, warmth=None):
    """The color of the picture from frame start on (a frame, or a shot's name: its first) to
    the next shot_color: look neutral warm cool golden night bleach vivid noir dark bright,
    exposure (stops), saturation (1 as it is, 0 gray), warmth (-1 blue to 1 orange); numbers
    given go over the look's. In the compositor: every frame, look, still. start None: from
    the first frame. No look nor number: that one goes; shot_color(): all go. Returns
    [(start, exposure, saturation, warmth)]."""
    scene = bpy.context.scene
    given = (exposure, saturation, warmth)
    nothing = look is None and all(value is None for value in given)
    everything = nothing and start is None
    if start is None:
        start = scene.frame_start
    elif isinstance(start, str):
        cam = bpy.data.objects.get(start) or bpy.data.objects.get("Shot " + start)
        if cam is None or "aif_shot" not in cam:
            shots = sorted(ob.name[5:] for ob in bpy.data.objects if "aif_shot" in ob)
            raise ValueError("no shot {:s}{:s}".format(start, ": shots " + ", ".join(shots)
                                                       if shots else ", no shot()"))
        start = int(cam["aif_shot"]["start"])
    elif isinstance(start, bool) or not isinstance(start, int):
        raise ValueError("start is a frame or a shot's name, not {!r}".format(start))
    if look is not None and look not in _SHOT_LOOKS:
        raise ValueError("look is one of {:s}, not {!r}".format(" ".join(_SHOT_LOOKS), look))
    _post_own(scene)
    rows = [list(row) for row in scene.get("aif_shot_color", [])
            if not everything and int(row[0]) != start]
    if not nothing:
        values = list(_SHOT_LOOKS[look or "neutral"])
        for index, value in enumerate(given):
            if value is not None:
                values[index] = float(value)
        values[1] = max(0.0, values[1])
        values[2] = max(-1.0, min(1.0, values[2]))
        rows.append([float(start)] + values)
    rows.sort()
    if rows:
        scene["aif_shot_color"] = rows
    elif "aif_shot_color" in scene:
        del scene["aif_shot_color"]
    _post_build(scene)
    return [(int(row[0]), row[1], row[2], row[3]) for row in rows]


# -----------------------------------------------------------------------------
# Wave 14, assets: files in and out. Import operators of Blender 5 have new names (wm.obj_import,
# not import_scene.obj), imported models come at any scale, and an export that leaves things
# out (selection, modifiers) says nothing. load() and the commands import, export and deliver
# put each in one call that also says what came in or went out.

# Importer and exporter by the ending of a file: (operator, keywords) of bpy.ops.
_IMPORT = {".obj": ("wm.obj_import", {}), ".stl": ("wm.stl_import", {}),
           ".ply": ("wm.ply_import", {}), ".fbx": ("import_scene.fbx", {}),
           # No sphere object for each bone to show it by.
           ".glb": ("import_scene.gltf", {"disable_bone_shape": True}),
           ".gltf": ("import_scene.gltf", {"disable_bone_shape": True}),
           # The scene keeps its frames: USD and Alembic readers set them to the file's (0-0).
           ".usd": ("wm.usd_import", {"set_frame_range": False}),
           ".usda": ("wm.usd_import", {"set_frame_range": False}),
           ".usdc": ("wm.usd_import", {"set_frame_range": False}),
           ".usdz": ("wm.usd_import", {"set_frame_range": False}),
           ".abc": ("wm.alembic_import", {"set_frame_range": False}),
           # Motion capture: an armature with its motion, the scene's frames and fps kept.
           ".bvh": ("import_anim.bvh", {"update_scene_fps": False,
                                        "update_scene_duration": False})}
_EXPORT = {".obj": ("wm.obj_export", {"export_selected_objects": True,
                                       "apply_modifiers": True}),
           ".stl": ("wm.stl_export", {"export_selected_objects": True, "apply_modifiers": True}),
           ".ply": ("wm.ply_export", {"export_selected_objects": True, "apply_modifiers": True}),
           # No end bone added to each chain of bones. glTF: the action each object plays, not
           # every action of the file (a step run again leaves old ones).
           ".fbx": ("export_scene.fbx", {"use_selection": True, "use_mesh_modifiers": True,
                                         "add_leaf_bones": False}),
           ".glb": ("export_scene.gltf", {"use_selection": True, "export_format": 'GLB',
                                          "export_apply": True,
                                          "export_animation_mode": 'ACTIVE_ACTIONS'}),
           ".gltf": ("export_scene.gltf", {"use_selection": True,
                                           "export_format": 'GLTF_SEPARATE', "export_apply": True,
                                           "export_animation_mode": 'ACTIVE_ACTIONS'}),
           ".usd": ("wm.usd_export", {"selected_objects_only": True}),
           ".usdc": ("wm.usd_export", {"selected_objects_only": True}),
           ".usda": ("wm.usd_export", {"selected_objects_only": True}),
           ".usdz": ("wm.usd_export", {"selected_objects_only": True}),
           ".abc": ("wm.alembic_export", {"selected": True})}


@contextlib.contextmanager
def _frames_kept(always=True):
    """The scene's frames (range, current, rate) as they were after an importer: the USD and
    Alembic readers set the range of the file, 0-0 for a model without motion, and a render or
    video of the scene then finds no frames. always False: only a range of one frame goes back,
    the range of a file with motion stays."""
    scene = bpy.context.scene
    names = ("frame_start", "frame_end", "frame_current")
    before = [getattr(scene, name) for name in names]
    rate = (scene.render.fps, scene.render.fps_base)
    try:
        yield
    finally:
        if always or scene.frame_end <= scene.frame_start:
            # End first: a start past the old end would move the end along.
            scene.frame_end = max(before[1], scene.frame_start)
            for name, value in zip(names, before):
                setattr(scene, name, value)
            scene.render.fps, scene.render.fps_base = rate


def _asset_op(name):
    module, _dot, op_name = name.partition(".")
    return getattr(getattr(bpy.ops, module), op_name)


def _asset_box(obs):
    """(low, high) corners of the world boxes of the objects as they render."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [ob.matrix_world @ Vector(corner) for ob in (o.evaluated_get(depsgraph) for o in obs)
              for corner in ob.bound_box if _has_surface(ob)]
    if not points:
        return Vector(), Vector()
    return (Vector([min(p[i] for p in points) for i in range(3)]),
            Vector([max(p[i] for p in points) for i in range(3)]))


def _asset_facts(obs):
    """Objects, faces, materials and size of what came in or goes out, in one short line."""
    meshes = [ob for ob in obs if ob.type == 'MESH']
    faces = sum(len(ob.data.polygons) for ob in meshes)
    materials = {slot.material.name for ob in obs for slot in ob.material_slots if slot.material}
    low, high = _asset_box(obs)
    size = high - low
    return "{:d} objects, {:s} faces, {:d} materials, {:s} x {:s} x {:s}".format(
        len(obs), "{:.1f}k".format(faces / 1000) if faces >= 10000 else str(faces),
        len(materials), _num(size.x), _num(size.y), _num(size.z))


def load(path, size=None, ground=True, at=(0, 0, 0), name=None):
    """Bring a model file in: obj stl ply fbx glb gltf usd usdz abc, motion capture (bvh: an
    armature with its motion, for retarget()), or the objects of a .blend.
    Its objects go under an empty named name (the file's name), scaled so the largest side is
    size (None: as it came), its middle over `at`, standing on z = at's z when ground. A name
    that exists is replaced, with what came in under it. Returns the empty."""
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    ending = os.path.splitext(full)[1].lower()
    if ending != ".blend" and ending not in _IMPORT:
        raise ValueError("can not import {!r}: {:s} .blend".format(
            ending, " ".join(sorted(_IMPORT))))
    _object_mode()
    before = set(bpy.data.objects)
    if ending == ".blend":
        with bpy.data.libraries.load(full, link=False) as (source, into):
            into.objects = list(source.objects)
        for ob in into.objects:
            if ob is not None and ob.name not in bpy.context.collection.objects:
                bpy.context.collection.objects.link(ob)
    else:
        import io
        operator, settings = _IMPORT[ending]
        # Importers print their progress: it says nothing the result does not.
        with contextlib.redirect_stdout(io.StringIO()), _frames_kept(always=False):
            _asset_op(operator)(filepath=full, **settings)
    new = [ob for ob in bpy.data.objects if ob not in before]
    if not new:
        raise RuntimeError("{:s} brought no objects in".format(path))
    name = name or os.path.splitext(os.path.basename(full))[0]
    old = bpy.data.objects.get(name)
    if old is not None and old not in before:
        # It came in with the file, with the name the empty takes: it stays, named apart.
        old.name = "{:s} {:s}".format(name, old.type.lower())
    elif old is not None:
        # An earlier load of that name: what came in then goes with it, else it would stay
        # under the new empty, a second model in the same place.
        _remove(list(old.children_recursive))
        for ob in new:
            # Named as the file while the old empty had that name: as the first load names it.
            if re.fullmatch(re.escape(name) + r"\.\d{3}", ob.name):
                ob.name = "{:s} {:s}".format(name, ob.type.lower())
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root = _replace(name, root)
    bpy.context.view_layer.update()
    for ob in new:
        if ob.parent is None:
            world = ob.matrix_world.copy()
            ob.parent = root
            ob.matrix_world = world
    bpy.context.view_layer.update()
    low, high = _asset_box(new)
    side = max(high - low)
    if size and side > 0:
        root.scale = (size / side,) * 3
    bpy.context.view_layer.update()
    low, high = _asset_box(new)
    middle = (low + high) / 2
    goal = Vector(at)
    root.location += Vector((goal.x - middle.x, goal.y - middle.y,
                             (goal.z - low.z) if ground else 0.0))
    bpy.context.view_layer.update()
    return root


def _asset_tree(root):
    """root and everything below it."""
    return [root] + list(root.children_recursive)


