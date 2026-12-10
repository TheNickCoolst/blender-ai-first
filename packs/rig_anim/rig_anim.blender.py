"""Wave 51 Rigging, Character Animation & Crowd helpers (Ideas 281-290)."""
import json
import random

REFERENCE = """\
  idle_motion(rig, style="breathing", frames=72, amplitude=1.0)                 loopable idle animation (breathing/nervous/hero)
  look_at_natural(rig, target, start=1, duration=18, head_weight=0.7)           eye-first, head-delayed look-at constraints
  hand_pose(rig, side="L", preset="open", frame=None)                           instant hand pose (open/fist/point/grip/wave)
  ragdoll(rig, trigger_frame=25, mass=1.0)                                      switch animated object/rig to rigid body physics at frame
  crowd(agent_obj, count=6, path=None, spacing=1.8, avoid=True, frames=72)      instanced crowd with avoidance and phase-shifted motion
  secondary_motion(rig, bone_chain, start=1, end=48, stiffness=0.4, damping=0.6) overlap/follow-through on a pose bone chain
  foot_lock(rig, bone_name, start=1, end=24, floor_z=0.0)                       pin foot pose bone to floor_z to remove foot-sliding
  motion_trail(obj, start=1, end=48, step=2, radius=0.015, name=None)           3D curve tracing world-space motion arcs
  pose_library(rig, action="save", name="default", blend=1.0, name_b=None)      save/apply/blend/list named poses inside .blend
  spring_bone(obj, target, start=1, end=60, freq=3.0, damp=0.35)                damped spring physics following a target object
"""


def _ra_resolve_obj(obj):
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None:
        raise ValueError("object not found: {!r}".format(obj))
    return ob


def _ra_find_bones(rig, keywords):
    if rig.type != "ARMATURE" or not rig.pose:
        return []
    hits = []
    for pb in rig.pose.bones:
        low = pb.name.lower()
        if any(k in low for k in keywords):
            hits.append(pb)
    return hits


def _ra_sample_world_pos(ref, frame):
    bpy.context.scene.frame_set(int(frame))
    if isinstance(ref, str) and ":" in ref:
        rig_name, bone_name = ref.split(":", 1)
        rig = _ra_resolve_obj(rig_name)
        pb = rig.pose.bones.get(bone_name)
        if pb is None:
            raise ValueError("bone '{}' not found on '{}'".format(bone_name, rig_name))
        return (rig.matrix_world @ pb.head).copy()
    ob = _ra_resolve_obj(ref)
    return ob.matrix_world.translation.copy()


def idle_motion(rig, style="breathing", frames=72, amplitude=1.0):
    """Apply subtle, seamlessly loopable idle motion (breathing, nervous, hero)."""
    valid = ("breathing", "nervous", "hero")
    if style not in valid:
        raise ValueError("idle_motion: unknown style {!r} (use {})".format(style, ", ".join(valid)))
    ob = _ra_resolve_obj(rig)
    n_frames = max(8, int(frames))
    step = max(2, n_frames // 12)
    amp = float(amplitude)
    key_frames = list(range(1, n_frames, step)) + [n_frames]

    if ob.type == "ARMATURE" and ob.pose:
        spine_bones = _ra_find_bones(ob, ("chest", "spine", "torso")) or list(ob.pose.bones)[:1]
        head_bones = _ra_find_bones(ob, ("head", "neck"))
        freq_mult = 2.0 if style == "nervous" else 1.0
        tilt_amp = (0.04 if style == "breathing" else (0.07 if style == "nervous" else 0.03)) * amp
        for f in key_frames:
            phase = 2.0 * math.pi * ((f - 1) / float(n_frames - 1)) * freq_mult
            for pb in spine_bones:
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = (math.sin(phase) * tilt_amp, 0.0, math.cos(phase) * tilt_amp * 0.4)
                pb.keyframe_insert(data_path="rotation_euler", frame=f)
            for pb in head_bones:
                pb.rotation_mode = "XYZ"
                yaw = math.sin(phase * 1.0 + 0.6) * tilt_amp * (1.8 if style == "nervous" else 0.7)
                pb.rotation_euler = (math.cos(phase) * tilt_amp * 0.5, 0.0, yaw)
                pb.keyframe_insert(data_path="rotation_euler", frame=f)
        return {"rig": ob.name, "style": style, "bones": len(spine_bones) + len(head_bones), "frames": n_frames}

    base_z = ob.location.z
    bob = (0.03 if style == "breathing" else (0.05 if style == "nervous" else 0.02)) * amp
    for f in key_frames:
        phase = 2.0 * math.pi * ((f - 1) / float(n_frames - 1))
        ob.location.z = base_z + math.sin(phase) * bob
        ob.keyframe_insert(data_path="location", index=2, frame=f)
    return {"rig": ob.name, "style": style, "bones": 0, "frames": n_frames}


def look_at_natural(rig, target, start=1, duration=18, head_weight=0.7, eye_weight=1.0):
    """Animate realistic look-at where eyes lead and head follows with a natural delay."""
    ob = _ra_resolve_obj(rig)
    tgt = _ra_resolve_obj(target)
    f0 = int(start)
    dur = max(6, int(duration))
    eye_end = f0 + max(2, dur // 3)
    head_start = f0 + max(2, dur // 4)
    head_end = f0 + dur

    def _add_track(owner, name, weight, t0, t1):
        con = owner.constraints.new("TRACK_TO")
        con.name = name
        con.target = tgt
        con.track_axis = "TRACK_NEGATIVE_Z"
        con.up_axis = "UP_Y"
        con.influence = 0.0
        con.keyframe_insert(data_path="influence", frame=t0)
        con.influence = max(0.0, min(1.0, float(weight)))
        con.keyframe_insert(data_path="influence", frame=t1)
        return con.name

    added = []
    if ob.type == "ARMATURE" and ob.pose:
        for pb in _ra_find_bones(ob, ("eye",)):
            added.append(_add_track(pb, "LookAtEye", eye_weight, f0, eye_end))
        for pb in _ra_find_bones(ob, ("head", "neck")):
            added.append(_add_track(pb, "LookAtHead", head_weight, head_start, head_end))
    if not added:
        added.append(_add_track(ob, "LookAtObj", head_weight, f0, head_end))
    return {"rig": ob.name, "target": tgt.name, "constraints": added}


def hand_pose(rig, side="L", preset="open", frame=None):
    """Apply an instant hand pose preset (open, fist, point, grip, wave) to finger bones."""
    presets = {
        "open": {"thumb": 0.0, "index": 0.0, "middle": 0.0, "ring": 0.0, "pinky": 0.0},
        "fist": {"thumb": 0.65, "index": 1.35, "middle": 1.40, "ring": 1.40, "pinky": 1.35},
        "point": {"thumb": 0.55, "index": 0.05, "middle": 1.35, "ring": 1.35, "pinky": 1.35},
        "grip": {"thumb": 0.45, "index": 0.85, "middle": 0.90, "ring": 0.90, "pinky": 0.85},
        "wave": {"thumb": 0.10, "index": -0.05, "middle": -0.05, "ring": -0.05, "pinky": -0.05},
    }
    if preset not in presets:
        raise ValueError("hand_pose: unknown preset {!r} (use {})".format(
            preset, ", ".join(sorted(presets))
        ))
    ob = _ra_resolve_obj(rig)
    if ob.type != "ARMATURE" or not ob.pose:
        raise ValueError("hand_pose: '{}' is not an ARMATURE".format(ob.name))
    side_u = str(side).upper()
    side_tokens = (".l", "_l", "left") if side_u.startswith("L") else (".r", "_r", "right")
    curl_map = presets[preset]
    posed = []
    for pb in ob.pose.bones:
        low = pb.name.lower()
        if not any(tok in low for tok in side_tokens):
            continue
        for finger, angle in curl_map.items():
            if finger in low:
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = (angle, 0.0, 0.0)
                if frame is not None:
                    pb.keyframe_insert(data_path="rotation_euler", frame=int(frame))
                posed.append(pb.name)
                break
    return {"rig": ob.name, "side": side_u, "preset": preset, "bones_posed": posed}


def ragdoll(rig, trigger_frame=25, mass=1.0):
    """Switch an object or rig from kinematic animation to active rigid body physics at trigger_frame."""
    ob = _ra_resolve_obj(rig)
    sc = bpy.context.scene
    if sc.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()

    targets = [ob]
    if ob.type == "ARMATURE":
        mesh_children = [c for c in ob.children if c.type == "MESH"]
        if mesh_children:
            targets = mesh_children

    trig = max(2, int(trigger_frame))
    configured = []
    for tgt in targets:
        bpy.context.view_layer.objects.active = tgt
        tgt.select_set(True)
        if tgt.rigid_body is None:
            bpy.ops.rigidbody.object_add()
        rb = tgt.rigid_body
        rb.type = "ACTIVE"
        rb.mass = max(0.05, float(mass))
        rb.kinematic = True
        rb.keyframe_insert(data_path="kinematic", frame=trig - 1)
        rb.kinematic = False
        rb.keyframe_insert(data_path="kinematic", frame=trig)
        configured.append(tgt.name)
    return {"rig": ob.name, "trigger_frame": trig, "bodies": configured}


def crowd(agent_obj, count=6, path=None, spacing=1.8, avoid=True, frames=72, seed=42, name="Crowd"):
    """Generate a crowd of instanced agents with spacing avoidance and phase-shifted walk motion."""
    src = _ra_resolve_obj(agent_obj)
    n = max(1, int(count))
    rng = random.Random(int(seed))
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)

    pts = []
    cols = max(1, int(math.ceil(math.sqrt(n))))
    for idx in range(n):
        if path and len(path) >= 2:
            t = idx / float(max(1, n - 1))
            p0, p1 = path[0], path[-1]
            x = p0[0] + (p1[0] - p0[0]) * t + rng.uniform(-0.3, 0.3)
            y = p0[1] + (p1[1] - p0[1]) * t + rng.uniform(-0.3, 0.3)
            z = p0[2] + (p1[2] - p0[2]) * t
        else:
            row, col = divmod(idx, cols)
            x = col * float(spacing) + rng.uniform(-0.25, 0.25)
            y = row * float(spacing) + rng.uniform(-0.25, 0.25)
            z = src.location.z
        if avoid:
            for ox, oy, _oz in pts:
                dx, dy = x - ox, y - oy
                dist = math.hypot(dx, dy)
                if dist < float(spacing) * 0.65:
                    push = float(spacing) * 0.7 - dist
                    ang = math.atan2(dy, dx) if dist > 1e-4 else rng.uniform(0.0, 2.0 * math.pi)
                    x += math.cos(ang) * push
                    y += math.sin(ang) * push
        pts.append((x, y, z))

    members = []
    n_frames = max(8, int(frames))
    for idx, (x, y, z) in enumerate(pts):
        dup = src.copy()
        dup.name = "{}_{:02d}".format(name, idx + 1)
        dup.location = (x, y, z)
        dup.parent = root
        bpy.context.collection.objects.link(dup)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        speed = rng.uniform(0.85, 1.15)
        for f in (1, n_frames // 4, n_frames // 2, (3 * n_frames) // 4, n_frames):
            t = (f - 1) / float(max(1, n_frames - 1))
            dup.location = (x, y + t * 2.0 * speed, z + abs(math.sin(t * 4.0 * math.pi + phase)) * 0.06)
            dup.keyframe_insert(data_path="location", frame=f)
        members.append(dup.name)
    return {"root": root.name, "count": len(members), "members": members}


def secondary_motion(rig, bone_chain, start=1, end=48, stiffness=0.4, damping=0.6):
    """Bake spring-lagged follow-through rotation along a chain of pose bones."""
    ob = _ra_resolve_obj(rig)
    if ob.type != "ARMATURE" or not ob.pose:
        raise ValueError("secondary_motion: '{}' is not an ARMATURE".format(ob.name))
    bones = []
    for bname in bone_chain:
        pb = ob.pose.bones.get(bname)
        if pb is None:
            raise ValueError("secondary_motion: bone '{}' not found".format(bname))
        pb.rotation_mode = "XYZ"
        bones.append(pb)
    if not bones:
        raise ValueError("secondary_motion: bone_chain cannot be empty")

    f0, f1 = int(start), max(int(start) + 1, int(end))
    stiff = max(0.05, min(1.0, float(stiffness)))
    damp = max(0.05, min(0.98, float(damping)))
    prev_pos = _ra_sample_world_pos(ob, f0)
    angles = [0.0] * len(bones)
    vels = [0.0] * len(bones)

    for f in range(f0, f1 + 1):
        cur_pos = _ra_sample_world_pos(ob, f)
        vel_mag = (cur_pos - prev_pos).length
        prev_pos = cur_pos
        drive = min(0.6, vel_mag * 2.0)
        for idx, pb in enumerate(bones):
            target_ang = -drive * (1.0 + idx * 0.25)
            acc = (target_ang - angles[idx]) * stiff - vels[idx] * damp
            vels[idx] += acc
            angles[idx] += vels[idx]
            pb.rotation_euler = (angles[idx], 0.0, 0.0)
            pb.keyframe_insert(data_path="rotation_euler", frame=f)
    return {"rig": ob.name, "bones": [b.name for b in bones], "frames": f1 - f0 + 1}


def foot_lock(rig, bone_name, start=1, end=24, floor_z=0.0):
    """Pin a foot pose bone's Z to floor_z and hold horizontal contact position over start..end."""
    ob = _ra_resolve_obj(rig)
    if ob.type != "ARMATURE" or not ob.pose:
        raise ValueError("foot_lock: '{}' is not an ARMATURE".format(ob.name))
    pb = ob.pose.bones.get(bone_name)
    if pb is None:
        raise ValueError("foot_lock: bone '{}' not found".format(bone_name))
    f0, f1 = int(start), max(int(start), int(end))
    bpy.context.scene.frame_set(f0)
    anchor_loc = pb.location.copy()
    world_head = ob.matrix_world @ pb.head
    z_offset = float(floor_z) - world_head.z
    locked_loc = (anchor_loc.x, anchor_loc.y, anchor_loc.z + z_offset)
    for f in range(f0, f1 + 1):
        pb.location = locked_loc
        pb.keyframe_insert(data_path="location", frame=f)
    return {"rig": ob.name, "bone": pb.name, "frames": f1 - f0 + 1, "floor_z": float(floor_z)}


def motion_trail(obj, start=1, end=48, step=2, radius=0.015, name=None):
    """Create a 3D curve visualizing the motion arc of an object or 'Rig:Bone' over start..end."""
    f0 = int(start)
    f1 = max(f0 + 1, int(end))
    st = max(1, int(step))
    frames = list(range(f0, f1 + 1, st))
    if frames[-1] != f1:
        frames.append(f1)
    pts = [_ra_sample_world_pos(obj, f) for f in frames]

    trail_name = name or ("Trail_" + (obj if isinstance(obj, str) else obj.name).replace(":", "_"))
    curve = bpy.data.curves.new(trail_name + "_curve", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = float(radius)
    spline = curve.splines.new("POLY")
    spline.points.add(len(pts) - 1)
    for idx, p in enumerate(pts):
        spline.points[idx].co = (p.x, p.y, p.z, 1.0)
    ob = bpy.data.objects.new(trail_name, curve)
    bpy.context.collection.objects.link(ob)
    return ob


def pose_library(rig, action="save", name="default", blend=1.0, name_b=None, frame=None):
    """Save, apply, blend, or list named rig poses stored inside the .blend file."""
    ob = _ra_resolve_obj(rig)
    if ob.type != "ARMATURE" or not ob.pose:
        raise ValueError("pose_library: '{}' is not an ARMATURE".format(ob.name))
    raw = ob.get("aif_poses", "{}")
    try:
        lib = json.loads(raw) if isinstance(raw, str) else {}
    except Exception:
        lib = {}

    if action == "list":
        return sorted(lib.keys())

    if action == "save":
        snap = {}
        for pb in ob.pose.bones:
            pb.rotation_mode = "XYZ"
            snap[pb.name] = {
                "loc": [round(v, 5) for v in pb.location],
                "rot": [round(v, 5) for v in pb.rotation_euler],
                "scale": [round(v, 5) for v in pb.scale],
            }
        lib[str(name)] = snap
        ob["aif_poses"] = json.dumps(lib)
        return {"action": "save", "name": name, "bones": len(snap)}

    if action == "apply":
        if name not in lib:
            raise ValueError("pose_library: pose '{}' not found".format(name))
        snap = lib[name]
        w = max(0.0, min(1.0, float(blend)))
        for pb in ob.pose.bones:
            if pb.name not in snap:
                continue
            pb.rotation_mode = "XYZ"
            s = snap[pb.name]
            pb.location = [pb.location[i] * (1.0 - w) + s["loc"][i] * w for i in range(3)]
            pb.rotation_euler = [pb.rotation_euler[i] * (1.0 - w) + s["rot"][i] * w for i in range(3)]
            pb.scale = [pb.scale[i] * (1.0 - w) + s["scale"][i] * w for i in range(3)]
            if frame is not None:
                pb.keyframe_insert(data_path="location", frame=int(frame))
                pb.keyframe_insert(data_path="rotation_euler", frame=int(frame))
        return {"action": "apply", "name": name, "blend": w}

    if action == "blend":
        if name not in lib or name_b not in lib:
            raise ValueError("pose_library: both '{}' and '{}' must exist".format(name, name_b))
        a, b = lib[name], lib[name_b]
        w = max(0.0, min(1.0, float(blend)))
        for pb in ob.pose.bones:
            if pb.name not in a or pb.name not in b:
                continue
            pb.rotation_mode = "XYZ"
            pa, pb_data = a[pb.name], b[pb.name]
            pb.location = [pa["loc"][i] * (1.0 - w) + pb_data["loc"][i] * w for i in range(3)]
            pb.rotation_euler = [pa["rot"][i] * (1.0 - w) + pb_data["rot"][i] * w for i in range(3)]
            pb.scale = [pa["scale"][i] * (1.0 - w) + pb_data["scale"][i] * w for i in range(3)]
            if frame is not None:
                pb.keyframe_insert(data_path="location", frame=int(frame))
                pb.keyframe_insert(data_path="rotation_euler", frame=int(frame))
        return {"action": "blend", "from": name, "to": name_b, "blend": w}

    raise ValueError("pose_library: unknown action {!r} (use save/apply/blend/list)".format(action))


def spring_bone(obj, target, start=1, end=60, freq=3.0, damp=0.35):
    """Bake damped spring-oscillator motion on obj chasing target's world position."""
    ob = _ra_resolve_obj(obj)
    tgt = _ra_resolve_obj(target)
    f0 = int(start)
    f1 = max(f0 + 1, int(end))
    fps = float(bpy.context.scene.render.fps or 24)
    dt = 1.0 / fps
    omega = 2.0 * math.pi * max(0.1, float(freq))
    zeta = max(0.05, min(2.0, float(damp)))

    pos = _ra_sample_world_pos(ob, f0)
    vel = [0.0, 0.0, 0.0]
    p = [pos.x, pos.y, pos.z]
    for f in range(f0, f1 + 1):
        tpos = _ra_sample_world_pos(tgt, f)
        tvec = [tpos.x, tpos.y, tpos.z]
        for i in range(3):
            acc = (omega * omega) * (tvec[i] - p[i]) - 2.0 * zeta * omega * vel[i]
            vel[i] += acc * dt
            p[i] += vel[i] * dt
        ob.location = (p[0], p[1], p[2])
        ob.keyframe_insert(data_path="location", frame=f)
    return {"object": ob.name, "target": tgt.name, "frames": f1 - f0 + 1}
