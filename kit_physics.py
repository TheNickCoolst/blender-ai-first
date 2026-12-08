# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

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
    kind, shape = kind.upper(), shape.upper()
    if kind not in ("ACTIVE", "PASSIVE"):
        raise ValueError("kind is ACTIVE or PASSIVE, not {!r}".format(kind))
    _phys_world()
    if ob.rigid_body is None:
        op("rigidbody.object_add", ob, type=kind)
    body = ob.rigid_body
    body.type = kind
    body.collision_shape = shape
    body.mass = mass
    body.friction = friction
    body.restitution = bounce
    return ob


def collider(ob, friction=0.5, bounce=0.0):
    """ob stays where it is and stops what falls on it: a passive rigid body (exact shape) and a
    collision for cloth. Returns ob."""
    rigid(ob, "PASSIVE", shape="MESH", friction=friction, bounce=bounce)
    if not any(mod.type == 'COLLISION' for mod in ob.modifiers):
        ob.modifiers.new("Collision", 'COLLISION')
    ob.collision.cloth_friction = 5 + 20 * friction
    return ob


def cloth(ob, preset="cotton", pin=None, quality=5):
    """ob is cloth: it falls and drapes over colliders. preset cotton silk leather rubber denim;
    pin: a vertex group (name) whose vertices stay put. The mesh needs vertices to bend: a
    plane of 4 corners can not fold, subdivide it (add('grid', ...) or modifier SUBSURF before).
    Again: the settings change. Returns the Cloth modifier."""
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
    if world is not None:
        # Its cache reset: Blender 4.2 bakes on from frames it kept after a body changed.
        world.time_scale = world.time_scale
    now = scene.frame_current
    with bpy.context.temp_override(scene=scene):
        bpy.ops.ptcache.free_bake_all()
        bpy.ops.ptcache.bake_all(bake=True)
    scene.frame_set(now)
    return len(caches)
