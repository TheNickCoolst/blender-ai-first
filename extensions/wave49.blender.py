# Wave 49 (ideas 261 to 270): character animation.
import math

REFERENCE = """\
  eye_track(eyes=None, target=None, max_angle=25.0)   idea 261: eye or head objects look at a target (Damped Track)
  idle_life(arm=None, frames=96, amount=1.0, seed=0)   idea 261: looping breathing, sway and head micro motion
  hand_pose(arm=None, side="L", pose="relaxed", frame=None)   idea 262: hand presets relaxed, fist, open, grip, point
  foot_lock(arm=None, side=None, frame_start=None, frame_end=None)   idea 263: IK target holds foot bones in place
  secondary_motion(ob=None, bone=None, frames=96, amount=0.06, frequency=2.0)   idea 264: looped wobble on a bone or object
  to_ragdoll(objects=None, frame=None, mass_scale=1.0, floor_z=0.0)   idea 265: active rigid bodies from a frame
  crowd_path(count=6, path=None, frames=96, speed=1.0, seed=0)   idea 266: walking crowd along a waypoint path
  arkit_rig(ob=None)   idea 267: the 52 ARKit blendshape shape keys on a mesh
  weather_system(kind="rain", area=30.0, amount=1.0, wind=(0, 0))   idea 268: rain, snow, storm or fog presets
  pour(emitter=None, at=None, domain=(3, 3, 2), frames=48, bake=False)   idea 269: Mantaflow FLIP liquid pour setup
  splash(at=(0, 0, 1.5), domain=(3, 3, 2), frames=36)   idea 269: falling drop splash setup
  pose_lib(action="list", name=None, arm=None, frame=None)   idea 270: save, list and apply reusable poses
"""
_ARKIT_KEYS = (
    "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
    "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "eyeBlinkLeft", "eyeBlinkRight",
    "eyeLookDownLeft", "eyeLookDownRight", "eyeLookInLeft", "eyeLookInRight",
    "eyeLookOutLeft", "eyeLookOutRight", "eyeLookUpLeft", "eyeLookUpRight",
    "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight", "jawForward",
    "jawLeft", "jawOpen", "jawRight", "mouthClose", "mouthDimpleLeft", "mouthDimpleRight",
    "mouthFrownLeft", "mouthFrownRight", "mouthFunnel", "mouthLeft", "mouthLowerDownLeft",
    "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight",
    "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
    "mouthSmileLeft", "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight",
    "mouthUpperUpLeft", "mouthUpperUpRight", "noseSneerLeft", "noseSneerRight", "tongueOut")


def _idea_armature(arm=None):
    """An armature from a name, an object (rig, body, child) or the first rig."""
    ob = _idea_named(arm)
    if ob is not None:
        if ob.type == 'ARMATURE':
            return ob
        if ob.parent is not None and ob.parent.type == 'ARMATURE':
            return ob.parent
        for modifier in getattr(ob, "modifiers", []):
            if modifier.type == 'ARMATURE' and modifier.object is not None:
                return modifier.object
    rigs = [item for item in bpy.data.objects if item.type == 'ARMATURE']
    if not rigs:
        raise ValueError("no armature in the scene: make one with figure(...) or add an "
                         "armature")
    return rigs[0]


def _idea_side_tag(rig, side):
    """The bone name ending of a side: '.L', '_L', 'Left', ... or '' when unsuffixed."""
    side = str(side).upper()
    for bone in rig.data.bones:
        lower = bone.name.lower()
        for left, right in ((".l", ".r"), ("_l", "_r"), ("-l", "-r"),
                            ("left", "right")):
            if lower.endswith(left):
                return left if side == "L" else right
    return ""


def _idea_pose_bone_names(rig, words, side=None):
    tag = _idea_side_tag(rig, side) if side else ""
    found = []
    for bone in rig.pose.bones:
        name = bone.name.lower()
        if not any(word in name for word in words):
            continue
        if tag and not name.endswith(tag.lower()):
            continue
        found.append(bone.name)
    return found


def eye_track(eyes=None, target=None, max_angle=25.0, bone=None):
    """Idea 261: eyes (objects with "eye" in the name, or the pose bones given in `bone`
    / `eyes` as bone names) follow a target object or point with a Damped Track
    constraint. max_angle is stored as limit hint. Returns {target, eyes, bones,
    max_angle}."""
    scene = bpy.context.scene
    spot = None
    holder = None
    if target is None:
        spot = Vector((0.0, 0.0, 1.6))
    elif isinstance(target, (list, tuple)):
        spot = Vector([float(v) for v in target])
    else:
        holder = _idea_named(target)
        if holder is None:
            raise ValueError("eye_track: no target object {!r}".format(target))
        spot = _idea_center(holder)
    empty = bpy.data.objects.new("EyeTarget", None)
    empty.location = spot
    scene.collection.objects.link(empty)
    if holder is not None:
        track_to = empty.constraints.new('COPY_LOCATION')
        track_to.target = holder
    tracked_objects, tracked_bones = [], []
    wanted = eyes if isinstance(eyes, (list, tuple)) else ([eyes] if eyes else None)
    if wanted:
        for item in wanted:
            ob = _idea_named(item)
            if ob is not None:
                tracked_objects.append(ob)
            elif bone is not None or True:
                rig = _idea_armature()
                pb = rig.pose.bones.get(str(item))
                if pb is not None:
                    constraint = pb.constraints.new('DAMPED_TRACK')
                    constraint.target = empty
                    constraint.track_axis = 'TRACK_NEGATIVE_Y'
                    tracked_bones.append(rig.name + ":" + pb.name)
    else:
        tracked_objects = sorted([ob for ob in scene.objects
                                  if ob.type in ('MESH', 'EMPTY') and "eye" in ob.name.lower()],
                                 key=lambda ob: ob.name)
    for ob in tracked_objects:
        constraint = ob.constraints.new('DAMPED_TRACK')
        constraint.target = empty
        constraint.track_axis = 'TRACK_NEGATIVE_Y'
        try:
            ob["aif_eye_limit"] = float(max_angle)
        except Exception:  # noqa: BLE001 - linked objects take no custom props
            pass
    if bone and not wanted:
        rig = _idea_armature()
        names = bone if isinstance(bone, (list, tuple)) else [bone]
        for name in names:
            pb = rig.pose.bones.get(str(name))
            if pb is None:
                continue
            constraint = pb.constraints.new('DAMPED_TRACK')
            constraint.target = empty
            constraint.track_axis = 'TRACK_NEGATIVE_Y'
            tracked_bones.append(rig.name + ":" + pb.name)
    return {"target": empty.name, "eyes": [ob.name for ob in tracked_objects],
            "bones": tracked_bones, "max_angle": float(max_angle)}


def idle_life(arm=None, frames=96, amount=1.0, seed=0, start=None):
    """Idea 261: procedural micro motion that loops: hips sway, spine and chest breathing,
    head look-around, slight arm swing. Keys bone rotation_euler every 8 frames from the
    pose the bones have now. Returns {armature, bones, frames, keys}."""
    import random as _random
    scene = bpy.context.scene
    rig = _idea_armature(arm)
    rng = _random.Random(int(seed))
    begin = scene.frame_start if start is None else int(start)
    total = max(8, int(frames))
    end = begin + total
    plans = (
        (("hips", "pelvis"), 0.006, 0.004),
        (("spine",), 0.010, 0.004),
        (("chest",), 0.012, 0.006),
        (("head",), 0.016, 0.020),
        (("upper_arm.L", "upper_arm"), 0.010, 0.004),
    )
    keyed = []
    phases = {}
    for words, amp_x, amp_y in plans:
        for name in _idea_pose_bone_names(rig, words):
            pb = rig.pose.bones.get(name)
            if pb is None:
                continue
            if pb.rotation_mode != 'XYZ':
                pb.rotation_mode = 'XYZ'
            base = pb.rotation_euler.copy()
            phase = phases.setdefault(name, rng.uniform(0.0, 6.283185))
            for step in range(0, total + 1, 8):
                t = 6.283185 * step / float(total)
                delta_x = amp_x * float(amount) * math.sin(t + phase)
                delta_y = amp_y * float(amount) * math.sin(2.0 * t + phase)
                pb.rotation_euler = (base.x + delta_x, base.y + delta_y,
                                     base.z + 0.5 * delta_x)
                pb.keyframe_insert("rotation_euler", frame=begin + step)
            pb.rotation_euler = base
            keyed.append(pb.name)
    if not keyed:
        raise ValueError("idle_life: no hips, spine, chest, head or arm bones on {:s}".format(
            rig.name))
    scene.frame_end = max(scene.frame_end, end)
    return {"armature": rig.name, "bones": keyed, "frames": [begin, end],
            "keys": len(keyed) * (total // 8 + 1)}


def hand_pose(arm=None, side="L", pose="relaxed", frame=None, strength=1.0):
    """Idea 262: hand and finger pose presets: relaxed, fist, open, grip, point. Rotates
    the finger bones (index, middle, ring, pinky, thumb) of the side; with a rig that has
    only a hand bone it bends that hand. frame=None sets the pose now, a frame keys it.
    Returns {armature, side, pose, bones}."""
    rig = _idea_armature(arm)
    pose_name = str(pose).lower()
    curls = {"relaxed": 14.0, "fist": 78.0, "open": 0.0, "grip": 62.0, "point": 78.0}
    if pose_name not in curls:
        raise ValueError("hand_pose: pose relaxed, fist, open, grip or point, not {:r}".format(
            pose))
    side = str(side).upper()
    fingers = {"index": ("index", "index_finger", "f_index"), "middle": ("middle",),
               "ring": ("ring",), "pinky": ("pinky", "little"), "thumb": ("thumb",)}
    finger_words = [word for group in fingers.values() for word in group]
    found = _idea_pose_bone_names(rig, finger_words, side)
    changed = []
    if found:
        for name in found:
            lower = name.lower()
            curl = curls[pose_name]
            if pose_name == "point":
                curl = 0.0 if "index" in lower else curls["point"]
            if "thumb" in lower:
                curl = curl * 0.45
            pb = rig.pose.bones[name]
            if pb.rotation_mode != 'XYZ':
                pb.rotation_mode = 'XYZ'
            base = pb.rotation_euler.copy()
            pb.rotation_euler = (base.x + math.radians(curl * float(strength)),
                                 base.y, base.z)
            if frame is not None:
                pb.keyframe_insert("rotation_euler", frame=int(frame))
            changed.append(name)
    else:
        hands = _idea_pose_bone_names(rig, ("hand", "wrist"), side) or _idea_pose_bone_names(
            rig, ("hand", "wrist"))
        if not hands:
            raise ValueError("hand_pose: no hand or finger bones on {:s} (side {:s})".format(
                rig.name, side))
        bend = {"relaxed": 8.0, "fist": 0.0, "open": -6.0, "grip": 16.0,
                "point": 18.0}[pose_name]
        for name in hands:
            pb = rig.pose.bones[name]
            if pb.rotation_mode != 'XYZ':
                pb.rotation_mode = 'XYZ'
            base = pb.rotation_euler.copy()
            pb.rotation_euler = (base.x + math.radians(bend * float(strength)),
                                 base.y, base.z)
            if frame is not None:
                pb.keyframe_insert("rotation_euler", frame=int(frame))
            changed.append(name)
    return {"armature": rig.name, "side": side, "pose": pose_name,
            "bones": changed, "framed": frame is not None}


def foot_lock(arm=None, side=None, frame_start=None, frame_end=None, name="FootLock"):
    """Idea 263: IK foot locking against foot sliding. For each foot bone an empty is put
    at the foot's world position at frame_start and an IK constraint on the shin (or the
    foot) holds the foot there through frame_end. Returns {armature, targets, ik,
    frames}."""
    scene = bpy.context.scene
    rig = _idea_armature(arm)
    begin = scene.frame_current if frame_start is None else int(frame_start)
    end = int(frame_end) if frame_end is not None else max(begin, int(scene.frame_end))
    words = ("foot", "ankle")
    found = _idea_pose_bone_names(rig, words, side) or _idea_pose_bone_names(rig, words)
    if not found:
        raise ValueError("foot_lock: no foot bones on {:s}".format(rig.name))
    scene.frame_set(begin)
    bpy.context.view_layer.update()
    targets, iks = [], []
    matrix = rig.matrix_world
    for name_bone in found:
        pb = rig.pose.bones[name_bone]
        where = matrix @ pb.head
        empty = bpy.data.objects.new("{:s}_{:s}".format(name, name_bone), None)
        empty.location = where
        scene.collection.objects.link(empty)
        empty.keyframe_insert("location", frame=begin)
        if end > begin:
            empty.location = where
            empty.keyframe_insert("location", frame=end)
        holder = pb
        parent = pb.parent
        if parent is not None and ("shin" in parent.name.lower() or
                                   "leg" in parent.name.lower() or
                                   "calf" in parent.name.lower()):
            holder = parent
            chain = 2
        else:
            chain = 1
        constraint = holder.constraints.new('IK')
        constraint.name = "Lock_" + name_bone
        constraint.target = empty
        constraint.chain_count = chain
        constraint.use_tail = True
        targets.append(empty.name)
        iks.append(holder.name)
    scene.frame_set(begin)
    return {"armature": rig.name, "targets": targets, "ik": iks,
            "frames": [begin, end]}


def secondary_motion(ob=None, bone=None, frames=96, amount=0.06, frequency=2.0, phase=0.0,
                     start=None, arm=None):
    """Idea 264: automatic secondary motion: keys a smooth looped wobble (sine on two
    axes with a phase shift) on a pose bone (armature + bone) or on an object's
    rotation_euler. Returns {object, bone, keys, frames}."""
    scene = bpy.context.scene
    begin = scene.frame_start if start is None else int(start)
    total = max(4, int(frames))
    amplitude = float(amount)
    f = float(frequency)
    if bone is not None:
        rig = _idea_armature(arm or ob)
        pb = rig.pose.bones.get(str(bone))
        if pb is None:
            raise ValueError("secondary_motion: no bone {!r} on {:s}".format(bone, rig.name))
        if pb.rotation_mode != 'XYZ':
            pb.rotation_mode = 'XYZ'
        base = pb.rotation_euler.copy()
        for step in range(0, total + 1, 4):
            t = step / 24.0
            a = amplitude * math.sin(6.283185 * f * t + phase)
            b = amplitude * 0.6 * math.cos(6.283185 * f * t * 1.31 + phase)
            pb.rotation_euler = (base.x + a, base.y + b, base.z)
            pb.keyframe_insert("rotation_euler", frame=begin + step)
        pb.rotation_euler = base
        name = rig.name
    else:
        target = _idea_named(ob) or _idea_largest_mesh()
        if target is None:
            raise ValueError("secondary_motion: give an object or a bone")
        base = target.rotation_euler.copy()
        for step in range(0, total + 1, 4):
            t = step / 24.0
            a = amplitude * math.sin(6.283185 * f * t + phase)
            b = amplitude * 0.6 * math.cos(6.283185 * f * t * 1.31 + phase)
            target.rotation_euler = (base.x + a, base.y + b, base.z)
            target.keyframe_insert("rotation_euler", frame=begin + step)
        target.rotation_euler = base
        name = target.name
    scene.frame_end = max(scene.frame_end, begin + total)
    return {"object": name, "bone": bone, "keys": total // 4 + 1,
            "frames": [begin, begin + total]}


def to_ragdoll(objects=None, frame=None, mass_scale=1.0, floor_z=0.0):
    """Idea 265: ragdoll transition: the objects become active rigid bodies (box shape,
    mass from their volume) from `frame` on, and a passive floor plane holds them at
    floor_z. Returns {objects, frame, floor, solver}."""
    scene = bpy.context.scene
    chosen = _ideas_objs(objects)
    if not chosen:
        chosen = [ob for ob in _ideas_objs()
                  if not any(word in ob.name.lower() for word in ("floor", "ground"))]
    if not chosen:
        raise ValueError("to_ragdoll: no mesh objects")
    if scene.rigidbody_world is None:
        try:
            bpy.ops.rigidbody.world_add()
        except Exception as ex:  # noqa: BLE001 - no context for the operator
            raise RuntimeError("to_ragdoll: cannot add a rigid body world: {!s}".format(ex))
    world = scene.rigidbody_world
    floor = None
    for ob in _ideas_objs():
        if any(word in ob.name.lower() for word in ("floor", "ground")):
            floor = ob
            break
    if floor is None:
        floor = _ideas_box("RagdollFloor", _ideas_mat("RagdollFloor_M", "#777777"),
                           (0.0, 0.0, float(floor_z) - 0.05), (30.0, 30.0, 0.1))
    for item in [floor] + chosen:
        for other in bpy.context.view_layer.objects:
            other.select_set(False)
        item.select_set(True)
        bpy.context.view_layer.objects.active = item
        if item.rigid_body is None:
            bpy.ops.rigidbody.object_add()
        if item == floor:
            item.rigid_body.type = 'PASSIVE'
            item.rigid_body.collision_shape = 'BOX'
        else:
            body = item.rigid_body
            body.type = 'ACTIVE'
            body.collision_shape = 'BOX'
            box = _ideas_bbox(item)
            volume = max(1e-4, (box[3] - box[0]) * (box[4] - box[1]) * (box[5] - box[2]))
            body.mass = max(0.2, volume * 300.0 * float(mass_scale))
            body.friction = 0.6
            body.restitution = 0.15
    if frame is not None:
        try:
            world.point_cache.frame_start = int(frame)
        except Exception:  # noqa: BLE001 - cache settings differ per version
            pass
    solver = getattr(world, "solver", "?")
    return {"objects": [ob.name for ob in chosen], "frame": frame, "floor": floor.name,
            "solver": solver}


def crowd_path(count=6, path=None, frames=96, speed=1.0, spacing=1.0, seed=0,
               name="Walker"):
    """Idea 266: a walking crowd with path following: `count` figures walk along the
    polyline `path` at `speed` m/s, each one `spacing` m behind the one before with a
    small sideways offset. Location keys every few frames. Returns {walkers, path,
    frames}."""
    import random as _random
    scene = bpy.context.scene
    rng = _random.Random(int(seed))
    waypoints = [Vector((float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0))
                 for p in (path or [(-6.0, -2.0, 0.0), (0.0, -2.0, 0.0), (6.0, -2.0, 0.0)])]
    if len(waypoints) < 2:
        raise ValueError("crowd_path: give at least two waypoints")
    segments = [(a, b, (b - a).length) for a, b in zip(waypoints, waypoints[1:])]
    total_length = sum(item[2] for item in segments)
    fps = scene.render.fps / scene.render.fps_base
    begin = scene.frame_start
    colors = ["#c0392b", "#2980b9", "#27ae60", "#8e44ad", "#d35400", "#7f8c8d"]

    def place(distance, lateral):
        remaining = max(0.0, min(total_length, distance))
        for a, b, length in segments:
            if remaining <= length or length <= 0:
                t = remaining / length if length > 0 else 0.0
                point = a + (b - a) * min(1.0, t)
                way = (b - a)
                if way.length > 0:
                    way.z = 0.0
                    way.normalize()
                    point = point + Vector((-way.y, way.x, 0.0)) * lateral
                return point
            remaining -= length
        return waypoints[-1].copy()

    walkers = []
    steps = list(range(0, int(frames) + 1, max(1, int(frames) // 12)))
    for index in range(int(count)):
        start = place(index * float(spacing) * 0.8, rng.uniform(-0.7, 0.7))
        body = figure(name="{:s}{:d}".format(name, index + 1),
                      height=rng.uniform(1.6, 1.86), color=rng.choice(colors),
                      loc=tuple(start))[0]
        lateral = rng.uniform(-0.7, 0.7)
        lead = index * float(spacing) + rng.uniform(0.0, 0.3)
        for step in steps:
            point = place(lead + float(speed) * (step / fps), lateral)
            body.location = point
            body.keyframe_insert("location", frame=begin + step)
        walkers.append(body.name)
    scene.frame_end = max(scene.frame_end, begin + int(frames))
    return {"walkers": walkers, "frames": [begin, begin + int(frames)],
            "path": [[round(v, 3) for v in p] for p in waypoints]}


def arkit_rig(ob=None, name=None):
    """Idea 267: the ARKit 52 blendshape standard: adds all 52 shape keys (browDownLeft ...
    tongueOut) to the mesh (a mesh, a rig or its child). Missing keys are created,
    existing ones are kept. Returns {object, keys, created, existing}."""
    target = _idea_named(ob)
    if target is None:
        meshes = _ideas_objs()
        target = meshes[0] if meshes else None
    elif target.type == 'ARMATURE' or target.type == 'EMPTY':
        children = [item for item in bpy.data.objects
                    if item.type == 'MESH' and (item.parent == target)]
        target = children[0] if children else (_ideas_objs() or [None])[0]
    if target is None or target.type != 'MESH' or target.data is None:
        raise ValueError("arkit_rig: give a mesh object (or a rig with a mesh child)")
    if target.data.shape_keys is None:
        target.shape_key_add(name="Basis")
    keys = target.data.shape_keys.key_blocks
    created = []
    for key_name in _ARKIT_KEYS:
        if key_name not in keys:
            target.shape_key_add(name=key_name)
            created.append(key_name)
    return {"object": target.name, "keys": len(_ARKIT_KEYS), "created": len(created),
            "existing": len(_ARKIT_KEYS) - len(created)}


def weather_system(kind="rain", area=30.0, amount=1.0, height=15.0, at=(0.0, 0.0, 0.0),
                   wind=(0.0, 0.0), seed=0, name=None):
    """Idea 268: weather presets on top of weather(): rain, snow, storm (heavy rain with
    strong wind and a dark sky) or fog (volume box with scatter). Returns {kind,
    objects, notes}."""
    kind = str(kind).lower()
    made = []
    notes = []
    if kind in ("rain", "snow"):
        plane = weather(kind, area=area, amount=amount, height=height, at=at, wind=wind,
                        seed=seed, name=name)
        made.append(plane.name)
    elif kind == "storm":
        plane = weather("rain", area=area, amount=float(amount) * 2.2, height=height,
                        at=at, wind=(float(wind[0]) + 9.0, float(wind[1]) + 4.0),
                        seed=seed, name=name)
        made.append(plane.name)
        try:
            world("#3a3f47", 0.55)
            notes.append("dark storm sky")
        except Exception:  # noqa: BLE001 - world helper unavailable
            pass
    elif kind == "fog":
        mat = bpy.data.materials.new("FogVolume")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        for node in list(nodes):
            nodes.remove(node)
        output = nodes.new("ShaderNodeOutputMaterial")
        scatter = nodes.new("ShaderNodeVolumeScatter")
        scatter.inputs["Density"].default_value = 0.02 * float(amount)
        mat.node_tree.links.new(scatter.outputs["Volume"], output.inputs["Volume"])
        box = _ideas_box(name or "FogBox", mat, (float(at[0]), float(at[1]),
                        float(at[2]) + float(height) / 2.0),
                         (float(area), float(area), float(height)))
        box.display_type = 'WIRE'
        made.append(box.name)
        try:
            world("#b8c0c8", 0.9)
        except Exception:  # noqa: BLE001
            pass
        notes.append("volume scatter density {:.3f}, not baked".format(0.02 * float(amount)))
    else:
        raise ValueError("weather_system: kind rain, snow, storm or fog, not {:r}".format(kind))
    return {"kind": kind, "objects": made, "notes": notes}


def _idea_fluid_setup(domain, frames, label):
    """A Mantaflow liquid domain box at the origin floor; returns (domain object, info)."""
    scene = bpy.context.scene
    dx, dy, dz = [float(v) for v in domain]
    box = _ideas_box(label + "Domain", _ideas_mat(label + "Domain_M", "#8fb6d9"),
                     (0.0, 0.0, dz / 2.0), (dx, dy, dz))
    box.display_type = 'WIRE'
    modifier = box.modifiers.new("Fluid", 'FLUID')
    modifier.fluid_type = 'DOMAIN'
    settings = modifier.domain_settings
    settings.domain_type = 'LIQUID'
    settings.resolution_max = 64
    start = int(scene.frame_start)
    end = start + int(frames) - 1
    settings.cache_frame_start = start
    settings.cache_frame_end = end
    cache = os.path.join(_ideas_session_dir(), "fluid", label)
    try:
        settings.cache_directory = cache
        settings.cache_type = 'ALL'
    except Exception:  # noqa: BLE001 - older cache settings names
        pass
    return box, settings, start, end, cache


def _idea_fluid_bake(settings):
    try:
        bpy.ops.fluid.bake_all()
        return True
    except Exception:  # noqa: BLE001 - baking needs time and a valid domain
        return False


def pour(emitter=None, at=None, size=(0.5, 0.5, 0.5), domain=(3.0, 3.0, 2.0), frames=48,
         bake=False):
    """Idea 269: FLIP liquid pour preset: a Mantaflow liquid domain and an inflow emitter
    (a box above, or the given object) with liquid flow. bake=True runs the bake (slow).
    Returns {domain, flow, frames, baked, cache}."""
    box, settings, start, end, cache = _idea_fluid_setup(domain, frames, "Pour")
    flow_ob = _idea_named(emitter)
    made_flow = False
    if flow_ob is None:
        place = at if at is not None else (0.0, 0.0, float(domain[2]) * 0.6)
        flow_ob = _ideas_box("PourFlow", _ideas_mat("PourFlow_M", "#5f9bd1"),
                             (float(place[0]), float(place[1]), float(place[2])),
                             (float(size[0]), float(size[1]), float(size[2])))
        made_flow = True
    modifier = flow_ob.modifiers.new("Fluid", 'FLUID')
    modifier.fluid_type = 'FLOW'
    flow_settings = modifier.flow_settings
    flow_settings.flow_type = 'LIQUID'
    flow_settings.flow_behavior = 'INFLOW'
    if not bake:
        baked = False
        note = "domain and flow set; bake with Blender's Fluid Bake or pour(..., bake=True)"
    else:
        baked = _idea_fluid_bake(settings)
        note = "baked" if baked else "bake failed"
    return {"domain": box.name, "flow": flow_ob.name, "flow_created": made_flow,
            "frames": [start, end], "baked": baked, "cache": cache, "note": note}


def splash(at=(0.0, 0.0, 1.5), size=0.5, domain=(3.0, 3.0, 2.0), frames=36,
           velocity=(0.0, 0.0, -2.0), bake=False):
    """Idea 269: FLIP splash preset: a sphere drop (flow geometry with initial velocity)
    above a Mantaflow liquid domain. Returns {domain, flow, frames, baked, cache}."""
    box, settings, start, end, cache = _idea_fluid_setup(domain, frames, "Splash")
    drop = add("sphere", _ideas_mat("SplashDrop_M", "#5f9bd1"), "SplashDrop",
               loc=(float(at[0]), float(at[1]), float(at[2])),
               scale=(float(size), float(size), float(size)))
    modifier = drop.modifiers.new("Fluid", 'FLUID')
    modifier.fluid_type = 'FLOW'
    flow_settings = modifier.flow_settings
    flow_settings.flow_type = 'LIQUID'
    try:
        flow_settings.flow_behavior = 'GEOMETRY'
        flow_settings.use_initial_velocity = True
        flow_settings.velocity_coord = tuple(float(v) for v in velocity)
    except Exception:  # noqa: BLE001 - property names differ between versions
        flow_settings.flow_behavior = 'INFLOW'
    baked = _idea_fluid_bake(settings) if bake else False
    return {"domain": box.name, "flow": drop.name, "frames": [start, end],
            "baked": baked, "cache": cache, "kind": "splash"}


def pose_lib(action="list", name=None, arm=None, frame=None, path=None):
    """Idea 270: reusable pose library stored in <session>/poses.json. action "save"
    (name, arm) stores the bone rotations of the current pose; "list" returns names;
    "apply" (name, arm) sets the pose and keys it at frame when given. Returns {action,
    name, poses, bones}."""
    import json
    path = path or os.path.join(_ideas_session_dir(), "poses.json")
    try:
        with open(path, encoding="utf-8") as fh:
            library = json.load(fh)
        if not isinstance(library, dict):
            library = {}
    except (OSError, ValueError):
        library = {}
    action = str(action).lower()
    if action == "list":
        return {"action": action, "poses": sorted(library), "path": path}
    if name is None:
        raise ValueError("pose_lib: {:s} needs a name".format(action))
    if action == "save":
        rig = _idea_armature(arm)
        pose = {}
        for pb in rig.pose.bones:
            if pb.rotation_mode == 'QUATERNION':
                euler = pb.rotation_quaternion.to_euler()
            else:
                euler = pb.rotation_euler
            pose[pb.name] = [round(float(v), 5) for v in euler]
        library[str(name)] = {"armature": rig.name, "bones": pose}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(library, fh, indent=1, sort_keys=True)
        return {"action": action, "name": str(name), "poses": sorted(library),
                "bones": len(pose), "path": path}
    if action == "apply":
        entry = library.get(str(name))
        if entry is None:
            raise ValueError("pose_lib: no pose {!r}; have: {:s}".format(
                name, " ".join(sorted(library)) or "none"))
        rig = _idea_armature(arm or entry.get("armature"))
        applied = []
        for bone_name, values in entry["bones"].items():
            pb = rig.pose.bones.get(bone_name)
            if pb is None:
                continue
            if pb.rotation_mode != 'XYZ':
                pb.rotation_mode = 'XYZ'
            pb.rotation_euler = (float(values[0]), float(values[1]), float(values[2]))
            if frame is not None:
                pb.keyframe_insert("rotation_euler", frame=int(frame))
            applied.append(bone_name)
        return {"action": action, "name": str(name), "applied": len(applied),
                "bones": applied, "path": path}
    raise ValueError("pose_lib: action save, list or apply, not {:r}".format(action))
