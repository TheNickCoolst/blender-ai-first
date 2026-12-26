"""kit_64_people.py (kit part, loaded with the other kit_*.py parts).

People and places in motion: walk_to, idle, gesture, crowd, chase, building, road, town, weather, landscape.
"""

# -----------------------------------------------------------------------------
# Characters in motion: a figure that walks to places with its feet on the ground, stands
# breathing, waves and nods; a crowd of them; a camera that follows one. By hand each is the
# armature turned about the wrong point, a walk that slides, hundreds of keys.

def _people_anchor(arm):
    """The point of the armature (its own space) a figure stands on: under its hips, else
    under the middle of its bones."""
    root = _walk_find(arm).get(("root", None))
    if root:
        head = arm.data.bones[root].head_local
        return Vector((head.x, head.y, 0.0))
    bones = list(arm.data.bones)
    if not bones:
        return Vector((0.0, 0.0, 0.0))
    middle = sum((b.head_local for b in bones), Vector()) / len(bones)
    return Vector((middle.x, middle.y, 0.0))


def _people_heading(direction):
    """The turn about Z (radians) that makes a figure facing -Y face direction (x, y)."""
    return math.atan2(direction[0], -direction[1])


def _people_place(arm, anchor, where, heading):
    """(location, rotation_euler) of arm so its anchor is over where (x, y), turned heading
    radians about Z, its height and tilt kept."""
    from mathutils import Euler
    rot = arm.rotation_euler.copy() if arm.rotation_mode == 'XYZ' else \
        arm.matrix_world.to_euler('XYZ')
    rot.z = heading
    offset = Euler(rot, 'XYZ').to_matrix() @ Vector((anchor.x * arm.scale.x,
                                                     anchor.y * arm.scale.y, 0.0))
    return (Vector((where[0] - offset.x, where[1] - offset.y, arm.location.z)), rot)


def _people_stands(arm, anchor):
    """(x, y) where the figure of arm stands now, and its heading in radians."""
    at = arm.matrix_world @ anchor
    front = arm.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))
    return (at.x, at.y), _people_heading(front)


def _people_keys(ob, path, rows, interp='LINEAR'):
    """Key ob's path at many frames at once: rows [(frame, value or (x, y, z))]. Faster than
    keyframe_insert frame by frame."""
    for frame, value in rows:
        setattr(ob, path, value)
        ob.keyframe_insert(path, frame=frame)
    for curve in _fcurves(ob):
        if curve.data_path == path:
            for point in curve.keyframe_points:
                point.interpolation = interp


def _people_bake(arm, paths, first, last, settle):
    """The looped curves of paths (walk_cycle's) become keys on every frame from first to last
    without the loop, then the bones go back to how they stand over settle frames and stay."""
    import numpy as np
    for curve in list(_fcurves(arm)):
        if curve.data_path not in paths:
            continue
        before = [tuple(p.co) for p in curve.keyframe_points if p.co.x < first - 0.5]
        rows = before + [(f, curve.evaluate(f)) for f in range(first, last + 1)]
        for mod in list(curve.modifiers):
            curve.modifiers.remove(mod)
        bone = curve.data_path.split('"')[1]
        if curve.data_path.endswith("location"):
            rest = 0.0
        else:
            rest = _walk_base(arm, bone)[curve.array_index]
        rows.append((last + settle, rest))
        curve.keyframe_points.clear()
        curve.keyframe_points.add(len(rows))
        curve.keyframe_points.foreach_set("co", np.array(rows, dtype=np.float32).ravel())
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        curve.keyframe_points[-2].interpolation = 'BEZIER'
        curve.update()


def walk_to(arm, points, start=None, stride=0.5, frames=24, lift=0.15):
    """The figure of arm (figure(), auto_rig(), any armature walk_cycle() walks) walks from
    where it stands through points [(x, y), ...] to the last one, facing where it goes and
    turning at the corners, from frame start (the scene's) at the speed of its steps, so the
    feet do not slide (the steps a little shorter or longer to end on a whole step), then
    stands. The armature is moved and turned about the point under its hips. Again: replaced
    from start on. Returns the frame it arrives at: clear() enough frames."""
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("walk_to: {:s} is no armature: figure() or rig() one".format(arm.name))
    try:
        points = [(float(p[0]), float(p[1])) for p in points]
    except (TypeError, ValueError, IndexError):
        raise ValueError("walk_to: points are [(x, y), ...], not {!r}".format(points)) from None
    if not points:
        raise ValueError("walk_to: points are [(x, y), ...], at least one")
    scene = bpy.context.scene
    # Where the agent is in time stays: the keys are made at other frames.
    frame_before = scene.frame_current
    start = scene.frame_start if start is None else int(start)
    anchor = _people_anchor(arm)
    bones = _walk_find(arm)
    paths = {'pose.bones["{:s}"].rotation_euler'.format(bones[key]) for key in bones
             if key[0] != "root"}
    if ("root", None) in bones:
        paths.add('pose.bones["{:s}"].location'.format(bones[("root", None)]))
    # Again: it starts where it stood at start, then everything keyed from start on goes.
    scene.frame_set(start)
    here, _heading = _people_stands(arm, anchor)
    for path in paths | {"location", "rotation_euler"}:
        _unkey(arm, path, start - 0.5, 1e9)
    route = [Vector(here)]
    for point in points:
        if (Vector(point) - route[-1]).length > 1e-3:
            route.append(Vector(point))
    lengths = [(b - a).length for a, b in zip(route, route[1:])]
    total = sum(lengths)
    if total < 1e-3:
        raise ValueError("walk_to: the figure stands at {:s} already".format(
            "({:.2f}, {:.2f})".format(*here)))
    steps = max(1, round(total / stride))
    speed = walk_cycle(arm, frames, total / steps, lift, start)
    fps = scene.render.fps / scene.render.fps_base
    end = start + max(1, round(total / speed * fps))
    _people_bake(arm, paths, start, end, max(4, frames // 3))
    headings = [_people_heading(b - a) for a, b in zip(route, route[1:])]
    for i in range(1, len(headings)):
        # The short way round.
        while headings[i] - headings[i - 1] > math.pi:
            headings[i] -= 2 * math.pi
        while headings[i] - headings[i - 1] < -math.pi:
            headings[i] += 2 * math.pi
    corners = [sum(lengths[:i]) for i in range(1, len(lengths))]
    blend = min(0.75, max(0.25, total / steps))
    rows_loc, rows_rot = [], []
    for frame in range(start, end + 1):
        done = total * (frame - start) / (end - start)
        k, walked = 0, done
        while k < len(lengths) - 1 and walked > lengths[k]:
            walked -= lengths[k]
            k += 1
        where = route[k] + (route[k + 1] - route[k]) * min(1.0, walked / lengths[k])
        heading = headings[0]
        for i, corner in enumerate(corners):
            t = max(0.0, min(1.0, (done - corner + blend) / (2 * blend)))
            heading += (headings[i + 1] - headings[i]) * t * t * (3 - 2 * t)
        loc, rot = _people_place(arm, anchor, where, heading)
        rows_loc.append((frame, loc))
        rows_rot.append((frame, rot))
    arm.rotation_mode = 'XYZ'
    _people_keys(arm, "location", rows_loc)
    _people_keys(arm, "rotation_euler", rows_rot)
    scene.frame_set(frame_before)
    return end


def idle(arm, frames=96, amount=1.0, start=None, seed=0):
    """The figure of arm stands alive: it breathes (spine and chest), its hips sway from foot
    to foot a little, a loop of frames from start (the scene's), repeating. amount 0.5 calm,
    2 restless; seed: another figure, another rhythm. Arms and head stay free for gesture().
    Again, or after walk_cycle(): replaced. Returns arm."""
    import random as _random
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("idle: {:s} is no armature: figure() or rig() one".format(arm.name))
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 24:
        raise ValueError("idle: frames is a whole number, 24 or more, not {!r}".format(frames))
    if not 0.0 <= amount <= 5.0:
        raise ValueError("idle: amount is 0 to 5, not {!r}".format(amount))
    scene = bpy.context.scene
    start = scene.frame_start if start is None else int(start)
    shift = _random.Random(seed).random()
    found = _walk_find(arm)
    root = found.get(("root", None))
    chest = [b.name for b in arm.data.bones if b.name != root and any(
        word in b.name.lower() for word in ("chest", "spine", "torso"))]
    if not root and not chest:
        raise ValueError("idle: no hips, spine or chest among the bones: {:s}".format(
            " ".join(b.name for b in arm.data.bones)))
    keyed = []
    breaths = max(1, round(frames / scene.render.fps * 0.25))
    steps = 8 * breaths
    for name in chest:
        bone = arm.pose.bones[name]
        path = 'pose.bones["{:s}"].rotation_euler'.format(name)
        _unkey(arm, path, -1e9, 1e9)
        base = _walk_base(arm, name, keep=True)
        axis, sign = _walk_axis(arm, name, Vector((0.0, -1.0, 0.0)))
        bone.rotation_mode = 'XYZ'
        for i in range(steps + 1):
            # Breathing in lifts the chest back a little, out lets it sink forward.
            phase = i / steps
            angle = base.copy()
            angle[axis] -= sign * math.radians(1.2 * amount) * math.sin(
                2 * math.pi * (breaths * phase + shift))
            bone.rotation_euler = angle
            bone.keyframe_insert("rotation_euler", frame=start + phase * frames)
        keyed.append(path)
    if root:
        bone = arm.pose.bones[root]
        path = 'pose.bones["{:s}"].location'.format(root)
        _unkey(arm, path, -1e9, 1e9)
        to_bone = arm.data.bones[root].matrix_local.to_3x3().inverted()
        side, up = to_bone @ Vector((1.0, 0.0, 0.0)), to_bone @ Vector((0.0, 0.0, 1.0))
        for i in range(9):
            phase = i / 8
            sway = math.sin(2 * math.pi * (phase + shift))
            # The weight on one foot, the hip a little lower as it passes the middle.
            bone.location = side * 0.012 * amount * sway - up * 0.004 * amount * (
                1 - abs(sway))
            bone.keyframe_insert("location", frame=start + phase * frames)
        keyed.append(path)
    for curve in _fcurves(arm):
        if curve.data_path in keyed:
            for point in curve.keyframe_points:
                point.interpolation = 'BEZIER'
                point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
            cycles = next((m for m in curve.modifiers if m.type == 'CYCLES'), None) or \
                curve.modifiers.new('CYCLES')
            cycles.mode_before = cycles.mode_after = 'REPEAT'
            curve.update()
    scene.frame_set(scene.frame_current)
    return arm


_GESTURES = {"wave": 36, "point": 30, "cheer": 32, "nod": 20, "shake": 24}


def _gesture_bone(arm, words, side=None):
    """The name of the first bone whose name has one of words (and the side), or None."""
    for word in words:
        hits = [b.name for b in arm.data.bones if word in b.name.lower() and
                (side is None or _walk_side(b.name) == side)]
        if hits:
            return min(hits, key=len)
    return None


def _gesture_aim(pb, direction):
    """The Euler (XYZ) that turns the pose bone pb so it points along direction (armature
    space), its parent as posed now."""
    if pb.parent is not None:
        frame = pb.parent.matrix.to_3x3() @ (pb.parent.bone.matrix_local.to_3x3().inverted() @
                                             pb.bone.matrix_local.to_3x3())
    else:
        frame = pb.bone.matrix_local.to_3x3()
    want = (frame.inverted() @ Vector(direction)).normalized()
    return Vector((0.0, 1.0, 0.0)).rotation_difference(want).to_euler('XYZ')


def gesture(arm, kind="wave", frame=None, frames=None, side="R"):
    """The figure of arm makes a gesture from frame (the current one) on and comes back to
    how it stood: wave (the hand of side up, waving), point (forward), cheer (both arms up),
    nod (yes), shake (no). frames: how long (36 wave, 30 point, 32 cheer, 20 nod, 24 shake at
    24 fps). Bones looped by walk_cycle() are refused; idle() leaves arms and head free.
    Returns the frame it ends at."""
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("gesture: {:s} is no armature: figure() or rig() one".format(
            arm.name))
    if kind not in _GESTURES:
        raise ValueError("gesture: kind is {:s}, not {!r}".format(" ".join(_GESTURES), kind))
    side = str(side).upper()[:1]
    if side not in ("L", "R"):
        raise ValueError("gesture: side is L or R, not {!r}".format(side))
    scene = bpy.context.scene
    # Where the agent is in time stays: the keys are made at other frames.
    frame_before = scene.frame_current
    fps = scene.render.fps / scene.render.fps_base
    frame = scene.frame_current if frame is None else int(frame)
    length = int(frames) if frames is not None else max(8, round(_GESTURES[kind] * fps / 24))
    if length < 8:
        raise ValueError("gesture: frames is 8 or more, not {!r}".format(frames))
    if kind in ("nod", "shake"):
        head = _gesture_bone(arm, ("head",)) or _gesture_bone(arm, ("neck",))
        if head is None:
            raise ValueError("gesture: no head or neck bone for {:s}".format(kind))
        names = [head]
    else:
        sides = ("L", "R") if kind == "cheer" else (side,)
        names = []
        for s in sides:
            upper = _walk_find(arm).get(("arm", s))
            lower = _gesture_bone(arm, ("forearm", "lower_arm", "lowerarm", "elbow"), s)
            if upper is None or lower is None:
                raise ValueError("gesture: {:s} needs an upper arm and a forearm on side {:s}; "
                                 "bones: {:s}".format(kind, s, " ".join(
                                     b.name for b in arm.data.bones)))
            names += [upper, lower]
    for curve in _fcurves(arm):
        if any(curve.data_path == 'pose.bones["{:s}"].rotation_euler'.format(n)
               for n in names) and any(m.type == 'CYCLES' for m in curve.modifiers):
            raise ValueError("gesture: {:s} is looped by walk_cycle(); a gesture needs it "
                             "free: on a figure that stands or idle()s".format(
                                 curve.data_path.split('"')[1]))
    scene.frame_set(frame)
    for name in names:
        arm.pose.bones[name].rotation_mode = 'XYZ'
    base = {name: arm.pose.bones[name].rotation_euler.copy() for name in names}
    for name in names:
        _unkey(arm, 'pose.bones["{:s}"].rotation_euler'.format(name), frame + 0.5,
               frame + length + 0.5)
    poses = []   # (share of the gesture, {bone: Euler})

    def at(share, **directions):
        pose = {}
        for name, direction in directions.items():
            pb = arm.pose.bones[name]
            pb.rotation_euler = _gesture_aim(pb, direction)
            bpy.context.view_layer.update()
            pose[name] = pb.rotation_euler.copy()
        for name in directions:
            arm.pose.bones[name].rotation_euler = base[name]
        bpy.context.view_layer.update()
        poses.append((share, pose))

    def armdir(s):
        return 1.0 if arm.data.bones[_walk_find(arm)[("arm", s)]].head_local.x >= \
            _people_anchor(arm).x else -1.0

    if kind == "wave":
        upper, lower = names
        out = armdir(side)
        for name in names:
            arm.pose.bones[name].rotation_euler = base[name]
        bpy.context.view_layer.update()
        pb_u = arm.pose.bones[upper]
        raised = _gesture_aim(pb_u, (out, -0.15, 0.35))
        pb_u.rotation_euler = raised
        bpy.context.view_layer.update()
        rows = [(0.22, (out * 0.1, -0.2, 1.0))]
        for k, share in enumerate((0.34, 0.46, 0.58, 0.7, 0.8)):
            rows.append((share, (out * (0.55 if k % 2 == 0 else -0.25), -0.2, 1.0)))
        lowers = []
        for share, direction in rows:
            pb = arm.pose.bones[lower]
            pb.rotation_euler = _gesture_aim(pb, direction)
            lowers.append((share, pb.rotation_euler.copy()))
        pb_u.rotation_euler = base[upper]
        arm.pose.bones[lower].rotation_euler = base[lower]
        bpy.context.view_layer.update()
        poses = [(0.22, {upper: raised}), (0.8, {upper: raised})] + \
            [(share, {lower: angle}) for share, angle in lowers]
    elif kind == "point":
        upper, lower = names
        out = armdir(side)
        at(0.3, **{upper: (out * 0.25, -1.0, 0.15)})
        pose = poses[-1][1]
        arm.pose.bones[upper].rotation_euler = pose[upper]
        bpy.context.view_layer.update()
        at(0.3, **{lower: (out * 0.2, -1.0, 0.2)})
        arm.pose.bones[upper].rotation_euler = base[upper]
        bpy.context.view_layer.update()
        both = {**poses[0][1], **poses[1][1]}
        poses = [(0.3, both), (0.72, both)]
    elif kind == "cheer":
        rows = {}
        for k in range(0, len(names), 2):
            upper, lower = names[k], names[k + 1]
            out = armdir(_walk_side(upper))
            pb = arm.pose.bones[upper]
            # Up, the elbows down once (a pump), up again.
            for share, lift in ((0.2, 1.0), (0.4, 0.2), (0.6, 1.0), (0.78, 1.0)):
                pb.rotation_euler = _gesture_aim(pb, (out * (0.4 if lift > 0.5 else 0.9), -0.1,
                                                      lift))
                bpy.context.view_layer.update()
                low = arm.pose.bones[lower]
                low.rotation_euler = _gesture_aim(low, (out * 0.25, -0.1, 1.0))
                rows.setdefault(share, {})[upper] = pb.rotation_euler.copy()
                rows[share][lower] = low.rotation_euler.copy()
                low.rotation_euler = base[lower]
            pb.rotation_euler = base[upper]
            bpy.context.view_layer.update()
        poses = sorted(rows.items())
    else:
        head = names[0]
        if kind == "nod":
            axis, sign = _walk_axis(arm, head, Vector((0.0, -1.0, 0.0)))
            moves = ((0.25, 16.0), (0.5, -3.0), (0.75, 12.0))
        else:
            # Shaking the head: about its own length, the axis that points up.
            axis, sign = 1, 1
            moves = ((0.17, 22.0), (0.42, -22.0), (0.67, 16.0), (0.85, -8.0))
        for share, degrees in moves:
            angle = base[head].copy()
            angle[axis] += sign * math.radians(degrees)
            poses.append((share, {head: angle}))
    end = frame + length
    for name in names:
        pb = arm.pose.bones[name]
        rows = [(frame, base[name])] + [(frame + share * length, pose[name])
                                       for share, pose in poses if name in pose] + \
            [(end, base[name])]
        for f, angle in rows:
            pb.rotation_euler = angle
            pb.keyframe_insert("rotation_euler", frame=f)
        pb.rotation_euler = base[name]
    for curve in _fcurves(arm):
        if any(curve.data_path == 'pose.bones["{:s}"].rotation_euler'.format(n) for n in names):
            for point in curve.keyframe_points:
                if frame - 0.01 <= point.co.x <= end + 0.01:
                    point.interpolation = 'BEZIER'
                    point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
            curve.update()
    scene.frame_set(frame_before)
    return end


_CROWD_COLORS = ("#8d5a3b", "#c68642", "#e0ac69", "#f1c27d", "#ffdbac", "#5c3a21",
                 "#a86b4c", "#d9a27a")


def crowd(count=12, area=(8.0, 8.0), at=(0, 0, 0), motion="idle", seed=0, name="Crowd",
          variants=3, spacing=0.9, facing=None, on=None):
    """count people of figure() on the ground in an area (x, y) around at, none closer than
    spacing, of variants bodies (heights 1.55 to 1.95 m, builds, skin tones; copies share
    their meshes, so a hundred are cheap), each turned at random (facing: degrees, all one
    way, 0 facing -Y), with motion: idle (breathing, each its own rhythm), walk (to and fro
    across the area over the scene's frames, turning round at its border, each its own pace
    and step), stand. on: a ground (terrain()) they stand and walk on, else at's height.
    Without faces. Again with the name: replaced. Returns their armatures."""
    import random as _random
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 500:
        raise ValueError("crowd: count is 1 to 500, not {!r}".format(count))
    if motion not in ("idle", "walk", "stand"):
        raise ValueError("crowd: motion is idle, walk or stand, not {!r}".format(motion))
    if not isinstance(variants, int) or not 1 <= variants <= 12:
        raise ValueError("crowd: variants is 1 to 12, not {!r}".format(variants))
    width, depth = float(area[0]), float(area[1])
    if width <= 0 or depth <= 0:
        raise ValueError("crowd: area is (x, y), both over 0, not {!r}".format(area))
    rng = _random.Random(seed)
    scene = bpy.context.scene
    ground = _object_of(on, "ground") if on is not None else None
    if ground is not None and ground.get("aif_crowd") == name:
        raise ValueError("crowd: on is the ground they stand on, not one of them")
    _remove([ob for ob in scene.objects if ob.get("aif_crowd") == name])
    for mesh in [m for m in bpy.data.meshes if m.users == 0 and m.get("aif_crowd") == name]:
        bpy.data.meshes.remove(mesh)
    # Where they stand: darts thrown at the area, kept if far enough from the others.
    spots = []
    tries = 0
    while len(spots) < count and tries < count * 200:
        tries += 1
        spot = (at[0] + (rng.random() - 0.5) * width, at[1] + (rng.random() - 0.5) * depth)
        if all((spot[0] - x) ** 2 + (spot[1] - y) ** 2 >= spacing ** 2 for x, y in spots):
            spots.append(spot)
    if len(spots) < count:
        raise ValueError("crowd: {:d} people {:.2g} m apart do not fit in {:g} x {:g} m, only "
                         "{:d}: a bigger area or less spacing".format(
                             count, spacing, width, depth, len(spots)))
    # One who walks stays in the area: how far it gets from spot along a direction (x, y)
    # before the border, a step short of it.
    margin = min(0.3, width / 4, depth / 4)

    def room(spot, direction):
        best = float("inf")
        for axis, half in ((0, width / 2 - margin), (1, depth / 2 - margin)):
            if abs(direction[axis]) > 1e-9:
                edge = at[axis] + (half if direction[axis] > 0 else -half)
                best = min(best, (edge - spot[axis]) / direction[axis])
        return max(0.0, best)

    def across(spot, heading):
        ahead = (math.sin(heading), -math.cos(heading))
        return room(spot, ahead) + room(spot, (-ahead[0], -ahead[1]))
    bases = []
    for k in range(min(variants, count)):
        body, arm = figure("{:s} {:d}".format(name, k + 1), height=rng.uniform(1.55, 1.95),
                           build=rng.uniform(0.85, 1.25), color=rng.choice(_CROWD_COLORS),
                           loc=(0.0, 0.0, at[2]), face=False)
        body.data["aif_crowd"] = name
        bases.append((body, arm))
    rigs = []
    for i in range(count):
        if i < len(bases):
            body, arm = bases[i]
        else:
            source_body, source_arm = bases[i % len(bases)]
            arm = source_arm.copy()
            arm.animation_data_clear()
            arm.name = "{:s} {:d} Rig".format(name, i + 1)
            scene.collection.objects.link(arm)
            body = source_body.copy()
            body.name = "{:s} {:d}".format(name, i + 1)
            scene.collection.objects.link(body)
            body.parent = arm
            for mod in body.modifiers:
                if mod.type == 'ARMATURE':
                    mod.object = arm
            # Its own skin tone on a mesh it shares.
            if body.material_slots:
                body.material_slots[0].link = 'OBJECT'
                body.material_slots[0].material = pbr(
                    "{:s} Skin {:d}".format(name, i % len(_CROWD_COLORS) + 1),
                    _CROWD_COLORS[(i * 5 + seed) % len(_CROWD_COLORS)], roughness=0.6)
        body["aif_crowd"] = arm["aif_crowd"] = name
        heading = math.radians(facing if facing is not None else rng.uniform(-180.0, 180.0))
        if motion == "walk" and facing is None:
            # Not straight at the border next to it: of four ways the one with most room,
            # toward the border that is farther.
            ways = [heading] + [math.radians(rng.uniform(-180.0, 180.0)) for _ in range(3)]
            heading = max(ways, key=lambda turned: across(spots[i], turned))
            ahead = (math.sin(heading), -math.cos(heading))
            if room(spots[i], ahead) < room(spots[i], (-ahead[0], -ahead[1])):
                heading += math.pi
        anchor = _people_anchor(arm)
        arm.location, arm.rotation_euler = _people_place(arm, anchor, spots[i], heading)
        rigs.append(arm)
    depsgraph = bpy.context.evaluated_depsgraph_get() if ground is not None else None

    def stand_on(arm, x, y, reach=0.15):
        # No foot in the ground: the highest ground about the feet under (x, y) (reach m: a
        # step for one who walks), so on a slope the lower foot is a little over it; off its
        # edge at's height.
        heights = [_env_ground(ground, x + dx * reach, y + dy * reach, depsgraph)
                   for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]
        heights = [z for z in heights if z is not None]
        return max(heights) if heights else at[2]
    if ground is not None:
        for arm, spot in zip(rigs, spots):
            arm.location.z = stand_on(arm, *spot)
    bpy.context.view_layer.update()
    first, last = scene.frame_start, scene.frame_end
    fps = scene.render.fps / scene.render.fps_base
    for i, arm in enumerate(rigs):
        if motion == "idle":
            idle(arm, frames=rng.randint(80, 120), amount=rng.uniform(0.7, 1.3),
                 seed=seed * 1000 + i)
        elif motion == "walk":
            anchor = _people_anchor(arm)
            _stands, heading = _people_stands(arm, anchor)
            spot = Vector(spots[i])
            ahead = Vector((math.sin(heading), -math.cos(heading)))
            fore, back = room(spot, ahead), room(spot, -ahead)
            if fore + back < 1.0:
                # No room for a step in an area this small: it stands and breathes.
                idle(arm, frames=rng.randint(80, 120), amount=rng.uniform(0.7, 1.3),
                     seed=seed * 1000 + i)
                continue
            cycle = rng.randint(22, 28)
            speed = walk_cycle(arm, frames=cycle, stride=rng.uniform(0.42, 0.58),
                               start=first - rng.randint(0, cycle - 1))
            _unkey(arm, "location", -1e9, 1e9)
            pace = speed / fps
            turn = max(2, round(0.5 * fps))
            rows, turns = [], []

            def put(frame, along, angle):
                point = spot + ahead * along
                where, turned = _people_place(arm, anchor, point, angle)
                if ground is not None:
                    where.z = stand_on(arm, point.x, point.y, reach=0.3)
                rows.append((frame, where))
                turns.append((frame, turned))
            # To the border of the area, round on the spot, back to the other border, and so
            # on: straight ahead for the length of the scene they left the area after seconds,
            # through walls and out of the picture. On a ground a key each half meter at most.
            frame, along, sign, angle = float(first), 0.0, 1.0, heading
            put(frame, along, angle)
            while frame < last - 1e-6:
                reach = min(fore - along if sign > 0 else along + back, (last - frame) * pace)
                steps = max(1, int(math.ceil(reach / 0.5))) if ground is not None else 1
                for step in range(1, steps + 1):
                    put(frame + reach / pace * step / steps,
                        along + sign * reach * step / steps, angle)
                frame += reach / pace
                along += sign * reach
                if frame >= last - 1e-6:
                    break
                frame = min(frame + turn, float(last))
                angle += math.pi
                sign = -sign
                put(frame, along, angle)
            _people_keys(arm, "location", rows)
            if len(turns) > 1 and abs(turns[-1][1].z - turns[0][1].z) > 1e-6:
                _unkey(arm, "rotation_euler", -1e9, 1e9)
                _people_keys(arm, "rotation_euler", turns)
            for curve in _fcurves(arm):
                if curve.data_path == "location":
                    curve.extrapolation = 'LINEAR'
    scene.frame_set(scene.frame_current)
    return rigs


def chase(target, cam=None, distance=5.0, height=1.6, side=0.0, lag=0.5, frames=None,
          look=1.0, ahead=False):
    """The camera follows target (a figure's armature, a car, an animal, anything that moves)
    from behind: distance m back, height m up, side m to the right, looking at the point look
    m above it, frame by frame over frames (start, end), the scene's. ahead: it goes before
    the target instead, distance m in front, looking back at its face (a walk-and-talk). It
    turns with the way the target goes, lag seconds behind (0: at once), so a corner is a
    smooth swing; while the target stands, behind its back (ahead: before its face). Keys the
    camera's location and rotation in those frames; a Track To of the camera is muted (it
    aims itself). Returns the camera."""
    target = _object_of(target)
    cam = _move_cam(cam)
    if target == cam:
        raise ValueError("chase: the camera cannot follow itself")
    if distance <= 0 or lag < 0:
        raise ValueError("chase: distance over 0 and lag 0 or more, not {!r}, {!r}".format(
            distance, lag))
    scene = bpy.context.scene
    start, end = _move_frames(frames)
    fps = scene.render.fps / scene.render.fps_base
    anchor = _people_anchor(target) if target.type == 'ARMATURE' else Vector()
    # Where it faces while it stands: its front if it knows one (animal(), vehicle(), prop()),
    # else -Y as figure() does.
    faces = _front_axis(target) or Vector((0.0, -1.0, 0.0))
    keep = scene.frame_current
    places, fronts = [], []
    for f in range(start, end + 1):
        scene.frame_set(f)
        world = target.matrix_world
        places.append((world @ anchor).copy())
        front = world.to_3x3() @ faces
        fronts.append(Vector((front.x, front.y, 0.0)))
    scene.frame_set(keep)
    alpha = 1.0 if lag <= 0 else 1.0 - math.exp(-1.0 / (lag * fps))
    way = None
    rows_loc, rows_rot = [], []
    _unkey(cam, "location", start - 0.5, end + 0.5)
    _unkey(cam, "rotation_euler", start - 0.5, end + 0.5)
    for i, place in enumerate(places):
        before, after = places[max(0, i - 1)], places[min(len(places) - 1, i + 1)]
        moving = Vector((after.x - before.x, after.y - before.y, 0.0))
        want = moving if moving.length > 0.2 / fps else (
            fronts[i] if fronts[i].length > 1e-6 else Vector((0.0, -1.0, 0.0)))
        want.normalize()
        if way is None:
            way = want
        else:
            way = way.lerp(want, alpha)
            if way.length < 1e-6:
                way = want
            way.normalize()
        right = Vector((way.y, -way.x, 0.0))
        spot = place + way * (distance if ahead else -distance) + \
            Vector((0.0, 0.0, height)) + right * side
        aim = place + Vector((0.0, 0.0, look))
        rows_loc.append((start + i, spot))
        rows_rot.append((start + i, (aim - spot).to_track_quat('-Z', 'Y').to_euler('XYZ')))
    for con in cam.constraints:
        if con.type in {'TRACK_TO', 'DAMPED_TRACK', 'LOCKED_TRACK'}:
            con.mute = True
    cam.rotation_mode = 'XYZ'
    # Euler angles that do not jump by a whole turn between frames.
    for k in range(1, len(rows_rot)):
        rows_rot[k][1].make_compatible(rows_rot[k - 1][1])
    _people_keys(cam, "location", rows_loc)
    _people_keys(cam, "rotation_euler", rows_rot)
    scene.frame_set(keep)
    return cam


# Environments: buildings, streets and a town of blocks; weather and clouds; a whole landscape
# with its ground colored by height and slope. An agent asked for "a street at dusk" or "an
# alpine valley" otherwise builds every wall, window and tree by hand.

# Materials the environment helpers make when none is given: name, color, roughness, metallic.
_ENV_MATERIALS = {
    "glass": ("Window Glass", "#2c3a46", 0.05, 0.0), "door": ("Door", "#4a3a30", 0.6, 0.0),
    "roof": ("Roof", "#5a4a44", 0.8, 0.0), "sidewalk": ("Sidewalk", "#a8a49c", 0.85, 0.0)}
# The walls of town(): plaster, brick, stone and concrete.
_TOWN_WALLS = ("#d8cdb8", "#c9a98a", "#b8775a", "#9e9a94", "#e3dfd4", "#c4b49a", "#8f6f5c",
               "#d2c2a0")


def _env_mat(mat, kind):
    """The material mat stands for (as add() takes it), or the environment's own of that
    kind, made once."""
    if mat is not None:
        return _mat(mat)
    name, color, roughness, metallic = _ENV_MATERIALS[kind]
    found = bpy.data.materials.get(name)
    return found if found is not None else pbr(name, color, roughness=roughness,
                                               metallic=metallic)


def _env_children_remove(name):
    """Remove what a helper made for the object of this name before: its children marked as
    made by it (run again: replaced, no copies)."""
    _remove([ob for ob in bpy.data.objects if ob.get("aif_made_by") == name])


def _facade(bm, start, along, length, floors, storey, window, bay, door):
    """One wall of building() in bm: a grid of faces from start along the direction along
    (outward is along x up), its window faces and door faces returned as lists."""
    up = Vector((0.0, 0.0, 1.0))
    bays = max(1, int(length / bay + 0.5))
    wide = length / bays
    win_w = min(window[0], wide * 0.8)
    win_h = min(window[1], storey * 0.8)
    sill = max(0.1, (storey - win_h) * 0.45)
    us = []
    for b in range(bays):
        us += [b * wide, b * wide + (wide - win_w) / 2, b * wide + (wide + win_w) / 2]
    us.append(length)
    vs = []
    for f in range(floors):
        vs += [f * storey, f * storey + sill, f * storey + sill + win_h]
    vs.append(floors * storey)
    grid = [[bm.verts.new(start + along * u + up * v) for u in us] for v in vs]
    windows, doors = [], []
    middle = 3 * (bays // 2) + 1
    for j in range(len(vs) - 1):
        for i in range(len(us) - 1):
            face = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            if i % 3 != 1:
                continue
            if door and i == middle and j in (0, 1):
                doors.append(face)
            elif j % 3 == 1:
                windows.append(face)
    return windows, doors, grid[0], grid[-1]


def building(floors=4, width=10.0, depth=8.0, storey=3.0, roof="flat", window=(1.4, 1.6),
             bay=3.0, door=True, wall="#d8cdb8", glass=None, roof_mat=None, name="Building",
             loc=(0, 0, 0), rot_z=0):
    """A building width (x) by depth (y) meters, floors storeys of storey meters, standing on
    loc: walls with rows of windows (w, h meters) set in, one each bay meters along a wall, a
    door in the middle of the front (-y) unless door=False; roof "flat" (a parapet round it)
    or "gable" (the ridge along the longer side). One closed mesh; materials wall, glass,
    roof_mat (None: made once) and a door. Again: replaced. Returns it."""
    import bmesh
    if not isinstance(floors, int) or not 1 <= floors <= 200:
        raise ValueError("building: floors is a whole number 1 to 200, not {!r}".format(floors))
    if width <= 1 or depth <= 1 or storey < 2.2 or bay < 1:
        raise ValueError("building: width and depth over 1 m, storey 2.2 m or more, bay 1 m or "
                         "more, not {!r}, {!r}, {!r}, {!r}".format(width, depth, storey, bay))
    if roof not in ("flat", "gable"):
        raise ValueError("building: roof is \"flat\" or \"gable\", not {!r}".format(roof))
    if len(window) != 2 or min(window) <= 0:
        raise ValueError("building: window is (width, height) in meters, not {!r}".format(window))
    w, d, top = width / 2, depth / 2, floors * storey
    bm = bmesh.new()
    corners = [Vector((-w, -d, 0)), Vector((w, -d, 0)), Vector((w, d, 0)), Vector((-w, d, 0))]
    windows, doors, low, high = [], [], [], []
    for side in range(4):
        start, end = corners[side], corners[(side + 1) % 4]
        made = _facade(bm, start, (end - start).normalized(), (end - start).length, floors,
                       storey, window, bay, door and side == 0)
        windows += made[0]
        doors += made[1]
        # The rows at the foot and the top, each corner once: the floor and the roof meet
        # every vertex of the walls there, no edge ends on the middle of another.
        low.append(made[2][:-1])
        high.append([v.co.copy() for v in made[3]])
    bm.faces.new([v for row in reversed(low) for v in reversed(row)])
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
    at = {tuple(round(c, 4) for c in v.co): v for v in bm.verts if v.co.z > top - 1e-4}
    high = [[at[tuple(round(c, 4) for c in co)] for co in row] for row in high]
    roofs = []
    if roof == "flat":
        cap = bm.faces.new([v for row in high for v in row[:-1]])
        bmesh.ops.inset_region(bm, faces=[cap], thickness=min(0.3, w / 4, d / 4), depth=0.0)
        bmesh.ops.translate(bm, verts=list(cap.verts), vec=(0.0, 0.0, -0.4))
        roofs.append(cap)
    else:
        # The ridge along the longer side: the walls there carry the slopes, the others gables.
        first = 0 if width >= depth else 1
        half = d if first == 0 else w
        rise = half * math.tan(math.radians(32))
        ridge = []
        for side in (first + 1, (first + 3) % 4):
            row = high[side]
            middle = (row[0].co + row[-1].co) / 2
            ridge.append(bm.verts.new(middle + Vector((0.0, 0.0, rise))))
        # Slopes: the wall's top row and the ridge back; gables: the wall's top row and its
        # ridge point.
        roofs.append(bm.faces.new(high[first] + [ridge[0], ridge[1]]))
        roofs.append(bm.faces.new(high[(first + 2) % 4] + [ridge[1], ridge[0]]))
        bm.faces.new(high[first + 1] + [ridge[0]])
        bm.faces.new(high[(first + 3) % 4] + [ridge[1]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # Out, also where the n-gons of a gable fooled the guess of recalc.
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    # The windows and the door set into the wall: their faces pushed in, the reveals wall.
    if windows:
        bmesh.ops.inset_individual(bm, faces=windows, thickness=0.0, depth=-0.12)
    if doors:
        bmesh.ops.inset_region(bm, faces=doors, thickness=0.0, depth=-0.15)
        # A step up to the door: the floor of its opening is no face on the ground under the
        # building, which would flicker with it.
        for vert in {vert for face in doors for vert in face.verts if vert.co.z < 1e-4}:
            vert.co.z = 0.03
    for face in windows:
        face.material_index = 1
    for face in roofs:
        face.material_index = 2
    for face in doors:
        face.material_index = 3
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    ob = _shape_object(name, data, wall if wall is not None else "#d8cdb8", loc,
                       (0, 0, rot_z))
    for mat in (_env_mat(glass, "glass"), _env_mat(roof_mat, "roof"), _env_mat(None, "door")):
        data.materials.append(mat)
    ob["aif_floors"] = floors
    ob["front"] = "-Y"
    return ob


def _env_ground(on, x, y, depsgraph):
    """The height of the surface of the object on under (x, y) in the world, or None."""
    shown = on.evaluated_get(depsgraph)
    inverse = on.matrix_world.inverted()
    top = max((on.matrix_world @ Vector(c)).z for c in shown.bound_box) + 10.0
    origin = inverse @ Vector((x, y, top))
    direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    hit, where, _normal, _index = shown.ray_cast(origin, direction)
    return (on.matrix_world @ where).z if hit else None


def road(points, width=6.0, sidewalk=2.0, curb=0.15, smooth=True, lines=True, on=None,
         mat=None, side_mat=None, name="Road"):
    """A street along the points [(x, y, z), ...] or a curve object: a road width meters wide
    (a dashed white middle line unless lines=False), sidewalks sidewalk meters wide on both
    sides (0: none) curb meters higher; smooth: round bends through the points. on: a ground
    (terrain()) it follows, else the points' height. One closed mesh, UVs in meters (u
    across, v along). Again: replaced. Returns it."""
    import bmesh
    if width <= 0 or sidewalk < 0 or curb < 0:
        raise ValueError("road: width over 0, sidewalk and curb 0 or more, not {!r}, {!r}, "
                         "{!r}".format(width, sidewalk, curb))
    if isinstance(points, bpy.types.Object):
        if points.type != 'CURVE' or not points.data.splines:
            raise ValueError("road: {:s} is no curve with a spline".format(points.name))
        bpy.context.view_layer.update()
        place = points.matrix_world.copy()
        samples = [place @ Vector(p) for p in _shape_samples(points.data.splines[0])[0]]
    else:
        data = bpy.data.curves.new(".aif-path", 'CURVE')
        try:
            samples = _shape_samples(_shape_spline(data, points, False, smooth))[0]
        finally:
            bpy.data.curves.remove(data)
    path = []
    for point in samples:
        point = Vector(point)
        if not path or (point.xy - path[-1].xy).length > 1e-6:
            path.append(point)
    if len(path) < 2:
        raise ValueError("road: the path has no length")
    ground = _object_of(on, "ground") if on is not None else None
    if ground is not None:
        # On a ground a cross section each meter at most, so no hill shows between two.
        fine = [path[0]]
        for point in path[1:]:
            steps = max(1, int(math.ceil((point.xy - fine[-1].xy).length / 1.0)))
            start = fine[-1]
            fine += [start.lerp(point, s / steps) for s in range(1, steps + 1)]
        path = fine
    depsgraph = bpy.context.evaluated_depsgraph_get() if ground is not None else None
    half, outer = width / 2, width / 2 + sidewalk
    # The cross section from left to right: (across, up); the road's top at 0.
    if sidewalk:
        profile = [(-outer, -0.3), (-outer, curb), (-half, curb), (-half, 0.0), (half, 0.0),
                   (half, curb), (outer, curb), (outer, -0.3)]
    else:
        profile = [(-half, -0.3), (-half, 0.0), (half, 0.0), (half, -0.3)]
    count = len(profile)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    rings, distance = [], [0.0]
    for i, point in enumerate(path):
        if i:
            distance.append(distance[-1] + (point.xy - path[i - 1].xy).length)
        ahead = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)])
        ahead = Vector((ahead.x, ahead.y, 0.0)).normalized()
        left = Vector((-ahead.y, ahead.x, 0.0))
        # 3 cm over its points or its ground: a ground at the height of the points lay in
        # one plane with the asphalt, and the two flickered through each other.
        z = point.z
        if ground is not None:
            heights = [_env_ground(ground, *(point + left * s).xy, depsgraph)
                       for s in (-outer, -outer / 2, 0.0, outer / 2, outer)]
            heights = [h for h in heights if h is not None]
            z = max(heights) if heights else z
        z += 0.03
        base = Vector((point.x, point.y, z))
        # Mitered: as wide across a bend as on the straight.
        before = path[i] - path[i - 1] if i else path[1] - path[0]
        miter = max(0.5, abs(Vector((before.x, before.y, 0.0)).normalized().dot(ahead)))
        rings.append([bm.verts.new(base - left * (s / miter) + Vector((0, 0, h)))
                      for s, h in profile])
    faces = []
    for i in range(len(rings) - 1):
        for k in range(count - 1):
            face = bm.faces.new((rings[i][k], rings[i + 1][k], rings[i + 1][k + 1],
                                 rings[i][k + 1]))
            face.material_index = 0 if k == (3 if sidewalk else 1) else 1
            for loop, (row, col_) in zip(face.loops, ((i, k), (i + 1, k), (i + 1, k + 1),
                                                      (i, k + 1))):
                loop[uv].uv = (profile[col_][0], distance[row])
            faces.append(face)
        bottom = bm.faces.new((rings[i][count - 1], rings[i + 1][count - 1], rings[i + 1][0],
                               rings[i][0]))
        bottom.material_index = 1
        faces.append(bottom)
    faces.append(bm.faces.new(rings[0]))
    faces.append(bm.faces.new(list(reversed(rings[-1]))))
    for face in faces[-2:]:
        face.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    if mat is None:
        mat = bpy.data.materials.get("Asphalt" if not lines else "Asphalt lines")
        if mat is None:
            mat = _road_material("Asphalt lines" if lines else "Asphalt", lines)
    ob = _shape_object(name, data, mat)
    data.materials.append(_env_mat(side_mat, "sidewalk"))
    ob["aif_road_length"] = round(distance[-1], 3)
    return ob


def _road_material(name, lines):
    """Dark asphalt, rough, with a fine grain; lines: a dashed white line 0.15 m wide down
    the middle (u 0 in the UVs of road()), 3 m of line, 3 m of gap."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    text = '''
coords = Coords()
grain = Noise(coords.Object, Scale=40, Detail=6)
dark = ColorRamp(grain.Fac, stops=[(0.3, "#2a2a2c"), (0.7, "#3c3b3a")])
'''
    if lines:
        text += '''
uvs = SeparateXYZ(coords.UV)
off = Math(uvs.X, operation="ABSOLUTE")
thin = Math(off, 0.075, operation="LESS_THAN")
dash = Math(uvs.Y, 6.0, operation="FLOORED_MODULO")
on = Math(dash, 3.0, operation="LESS_THAN")
paint = Math(thin, on, operation="MULTIPLY")
color = Mix(paint, dark, "#e8e6df", data_type="RGBA")
rough = MapRange(paint, To_Min=0.9, To_Max=0.6)
surface = Principled(Base_Color=color, Roughness=rough)
'''
    else:
        text += "surface = Principled(Base_Color=dark, Roughness=0.9)\n"
    nodes(mat, text + "Output(Surface=surface)\n")
    return mat


def town(blocks=(3, 3), block=40.0, street=10.0, floors=(2, 8), lots=2, parks=0.15, seed=0,
         name="Town", loc=(0, 0, 0)):
    """A town of blocks (columns, rows) of block meters square with streets street meters wide
    between and round them, centered on loc: each block a raised sidewalk of lots x lots lots,
    on each a building() of floors (lowest, highest) storeys, of a random wall and roof; a
    share parks of the lots a lawn with a tree. One ground of asphalt; everything a child of
    the empty returned. The same seed the same town. Again: replaced."""
    if len(blocks) != 2 or min(blocks) < 1 or blocks[0] * blocks[1] > 400:
        raise ValueError("town: blocks is (columns, rows), 1 or more each, 400 blocks at most, "
                         "not {!r}".format(blocks))
    if block < 8 or street < 3:
        raise ValueError("town: block 8 m or more, street 3 m or more, not {!r}, {!r}".format(
            block, street))
    if not isinstance(lots, int) or not 1 <= lots <= 6:
        raise ValueError("town: lots is 1 to 6 a side, not {!r}".format(lots))
    if len(floors) != 2 or not 1 <= floors[0] <= floors[1] <= 200:
        raise ValueError("town: floors is (lowest, highest), 1 to 200, not {!r}".format(floors))
    rng = random.Random(seed)
    _env_children_remove(name)
    holder = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(holder)
    _replace(name, holder)
    holder.empty_display_size = block / 4
    made = []
    columns, rows = blocks
    pitch = block + street
    size_x, size_y = columns * pitch + street, rows * pitch + street
    ground = add("plane", _road_material("Asphalt", False), name + " Ground",
                 scale=(size_x, size_y, 1), size=1)
    made.append(ground)
    walk = _env_mat(None, "sidewalk")
    lawn = bpy.data.materials.get("Lawn") or pbr("Lawn", "#4f7a32", roughness=0.9)
    tree = None
    curb, lot = 0.15, block / lots
    for i in range(columns):
        for j in range(rows):
            cx = (i - (columns - 1) / 2) * pitch
            cy = (j - (rows - 1) / 2) * pitch
            slab = add("cube", walk, "{:s} Block {:d}-{:d}".format(name, i + 1, j + 1),
                       loc=(cx, cy, curb / 2), scale=(block, block, curb), size=1)
            made.append(slab)
            for a in range(lots):
                for b in range(lots):
                    lx = cx + (a - (lots - 1) / 2) * lot
                    ly = cy + (b - (lots - 1) / 2) * lot
                    label = "{:s} {:d}-{:d}-{:d}".format(name, i + 1, j + 1, a * lots + b + 1)
                    if rng.random() < parks:
                        park = add("cube", lawn, label + " Park", loc=(lx, ly, curb + 0.01),
                                   scale=(lot - 2.0, lot - 2.0, 0.04), size=1)
                        made.append(park)
                        if tree is None:
                            tree = plant(min(9.0, lot * 0.6), seed=seed, name=name + " Tree",
                                         loc=(lx, ly, curb + 0.03))
                            made.append(tree)
                        else:
                            copy = dup(tree, loc=(lx, ly, curb + 0.03), rot=(0, 0, rng.uniform(
                                0, 360)), name=label + " Tree")
                            made.append(copy)
                        continue
                    count = rng.randint(floors[0], floors[1])
                    # The front to the street: the south row to -y, the north row to +y (more
                    # than two lots a side: any way, the inner ones have no street).
                    face = rng.choice((0, 90, 180, 270)) if lots > 2 else \
                        (180 if b == lots - 1 and lots > 1 else 0)
                    wide = lot - rng.uniform(2.0, 4.0)
                    deep = lot - rng.uniform(2.0, 4.0)
                    made.append(building(
                        count, wide, deep, storey=rng.choice((3.0, 3.2, 3.5)),
                        roof="gable" if count <= 3 and rng.random() < 0.6 else "flat",
                        wall=rng.choice(_TOWN_WALLS), name=label, loc=(lx, ly, curb - 0.05),
                        rot_z=face))
    for ob in made:
        ob["aif_made_by"] = name
        ob.parent = holder
    holder.location = loc
    bpy.context.view_layer.update()
    return holder


def weather(kind="rain", area=30.0, amount=1.0, height=15.0, at=(0, 0, 0), wind=(0.0, 0.0),
            seed=0, name=None):
    """Rain or snow falling over an area x area meters square centered on at, from height
    meters above it: kind "rain" (streaks at 9 m/s) or "snow" (flakes at 1 m/s, drifting);
    amount 1 a steady fall (0.2 light, 3 a downpour); wind (x, y) m/s blows it aslant. Full
    from the first frame (it starts falling before), particles from a hidden cloud plane:
    bake() keeps them for render --every. Again: replaced. Returns the plane."""
    import bmesh
    if kind not in ("rain", "snow"):
        raise ValueError("weather: kind is \"rain\" or \"snow\", not {!r}".format(kind))
    if area <= 0 or amount <= 0 or height <= 0:
        raise ValueError("weather: area, amount and height over 0, not {!r}, {!r}, {!r}".format(
            area, amount, height))
    name = _name_text(name or kind.capitalize(), "weather", "Rain")
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    speed, per_square, size = (9.0, 25.0, 0.3) if kind == "rain" else (1.0, 6.0, 0.025)
    _remove([ob for ob in (bpy.data.objects.get(name),) if ob is not None])
    data = bpy.data.meshes.new(name)
    half = area / 2
    data.from_pydata([(-half, -half, 0), (-half, half, 0), (half, half, 0), (half, -half, 0)],
                     [], [(0, 1, 2, 3)])
    sky = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(sky)
    sky.location = (at[0], at[1], at[2] + height)
    sky.display_type = 'WIRE'
    sky.show_instancer_for_render = sky.show_instancer_for_viewport = False
    # The drop or flake the particles show, far below and out of the render.
    bit_name = name + " Drop" if kind == "rain" else name + " Flake"
    bit = bpy.data.objects.get(bit_name)
    if bit is None:
        mesh = bpy.data.meshes.new(bit_name)
        bm = bmesh.new()
        if kind == "rain":
            # 1 long along Y, the axis particles turn along their velocity ('VEL'); 4 cm
            # thick, a streak 0.3 m long once scaled, as a falling drop looks in a frame.
            made = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.02,
                                         radius2=0.02, depth=1.0)
            bmesh.ops.rotate(bm, verts=made["verts"], cent=(0, 0, 0),
                             matrix=Matrix.Rotation(math.pi / 2, 3, 'X'))
        else:
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.5)
        bm.to_mesh(mesh)
        bm.free()
        bit = bpy.data.objects.new(bit_name, mesh)
        scene.collection.objects.link(bit)
    if kind == "rain":
        look = bpy.data.materials.get("Rain") or pbr("Rain", "#cfd8e0", roughness=0.15)
        bsdf = look.node_tree.nodes.get("Principled BSDF") if look.node_tree else None
        if bsdf is not None and "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = 0.5
    else:
        look = bpy.data.materials.get("Snow") or pbr("Snow", "#f4f6f8", roughness=0.7)
    bit.data.materials.clear()
    bit.data.materials.append(look)
    bit.location = (0.0, 0.0, -1e4)
    bit.hide_render = True
    mod = sky.modifiers.new(name + " Particles", 'PARTICLE_SYSTEM')
    system = mod.particle_system
    system.seed = int(seed)
    settings = system.settings
    settings.name = name + " Particles"
    fall = (height / speed) * fps
    lifetime = fall * 1.05 + 2
    first = scene.frame_start - lifetime
    span = scene.frame_end - first
    shown = per_square * amount * area * area
    count = int(shown * span / lifetime)
    if count > 200000:
        import warnings
        warnings.warn("weather: {:d} particles would fall, 200000 do: amount or area less"
                      .format(count), stacklevel=2)
        count = 200000
    settings.count = max(1, count)
    settings.frame_start, settings.frame_end = first, float(scene.frame_end)
    settings.lifetime = lifetime
    settings.emit_from = 'FACE'
    settings.use_emit_random = True
    settings.normal_factor = 0.0
    settings.object_align_factor = (float(wind[0]), float(wind[1]), -speed)
    settings.factor_random = 0.05 * speed
    settings.effector_weights.gravity = 0.0
    if kind == "snow":
        settings.brownian_factor = 0.4
    settings.render_type = 'OBJECT'
    settings.instance_object = bit
    settings.particle_size = size
    settings.size_random = 0.4
    # Streaks along the way they fall: the drop's long axis (Y) turned to the velocity.
    settings.use_rotations = True
    settings.rotation_mode = 'VEL' if kind == "rain" else 'NONE'
    if kind == "rain":
        settings.phase_factor = 0.0
    system.point_cache.frame_start = int(math.floor(first))
    system.point_cache.frame_end = scene.frame_end
    sky["aif_weather"] = kind
    bpy.context.view_layer.update()
    return sky


def clouds(cover=0.5, height=60.0, size=800.0, scale=80.0, color="#f0f0f0", drift=(3.0, 0.0),
           seed=0, name="Clouds"):
    """A layer of clouds height meters up, size meters square: soft-edged white puffs about
    scale meters across over a share cover (0 to 1) of the sky, moving drift (x, y) m/s (keyed
    over the frame range). They cast shadows from the sun. A plane, no volume: fast in EEVEE
    and Cycles. Again: replaced. Returns it."""
    if not 0 <= cover <= 1 or height <= 0 or size <= 0 or scale <= 0:
        raise ValueError("clouds: cover 0 to 1, height, size and scale over 0, not {!r}, {!r}, "
                         "{!r}, {!r}".format(cover, height, size, scale))
    _name_text(name, "clouds", "Clouds")
    _remove([ob for ob in (bpy.data.objects.get(name),) if ob is not None])
    half = size / 2
    data = bpy.data.meshes.new(name)
    data.from_pydata([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)],
                     [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    ob.location = (0.0, 0.0, height)
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    rng = random.Random(seed)
    # The noise in meters (object space), one puff about `scale` across; the threshold from the
    # cover: more cover, more of the noise counts as cloud.
    low = 0.62 - 0.32 * cover
    found = nodes(mat, '''
coords = Coords()
move = Mapping(coords.Object, Location=({ox}, {oy}, 0), Scale=({s}, {s}, {s}))
puff = Noise(move, Scale=1.0, Detail=6, Roughness=0.55)
alpha = MapRange(puff.Fac, From_Min={low}, From_Max={high})
surface = Principled(Base_Color="{color}", Roughness=1.0, Alpha=alpha,
                     Emission_Color="{color}", Emission_Strength=0.5)
Output(Surface=surface)
'''.format(ox=rng.uniform(-500, 500), oy=rng.uniform(-500, 500), s=1.0 / scale, low=low,
           high=low + 0.12, color=color))
    ob.data.materials.append(mat)
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    span = max(1, scene.frame_end - scene.frame_start)
    move = found["move"]
    start = Vector(move.inputs["Location"].default_value)
    if drift[0] or drift[1]:
        for frame, seconds in ((scene.frame_start, 0.0), (scene.frame_end, span / fps)):
            # Moving the noise back moves the clouds forward.
            move.inputs["Location"].default_value = (start.x - drift[0] * seconds,
                                                     start.y - drift[1] * seconds, 0.0)
            move.inputs["Location"].keyframe_insert("default_value", frame=frame)
        for curve in _fcurves(mat.node_tree):
            for point in curve.keyframe_points:
                point.interpolation = 'LINEAR'
            curve.extrapolation = 'LINEAR'
    ob.visible_shadow = True
    # No ground: check does not say the cameras and all the rest are under it.
    ob["aif_sky"] = "clouds"
    return ob


def terrain_mat(name="Ground", low="#567d38", high="#7d776c", steep="#6b6052", snow=None,
                sand=None, heights=(0.0, 10.0), slope=35):
    """A material for ground (terrain(), from_heightmap()) colored by where it is in the world:
    low at heights[0] to high at heights[1] meters, broken up by noise; steep (rock) where it
    tilts more than slope degrees; snow: a color on the flatter parts over 80 % of the way up;
    sand: a height in meters, sand colored below it (a beach). A fine bump. Again: rebuilt.
    Returns it."""
    if heights[1] <= heights[0]:
        raise ValueError("terrain_mat: heights is (low, high) meters, high over low, not "
                         "{!r}".format(heights))
    if not 0 < slope < 90:
        raise ValueError("terrain_mat: slope is 0 to 90 degrees, not {!r}".format(slope))
    _name_text(name, "terrain_mat", "Ground")
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    h0, h1 = float(heights[0]), float(heights[1])
    span = h1 - h0
    text = '''
geo = ShaderNodeNewGeometry()
pos = SeparateXYZ(geo.Position)
grain = Noise(geo.Position, Scale=0.4, Detail=4)
jitter = MapRange(grain.Fac, To_Min={j0}, To_Max={j1})
z = Math(pos.Z, jitter, operation="ADD")
t = MapRange(z, From_Min={h0}, From_Max={h1})
base = ColorRamp(t, stops=[(0.0, "{low}"), (1.0, "{high}")])
up = SeparateXYZ(geo.Normal)
rock = MapRange(up.Z, From_Min={c0}, From_Max={c1})
rocky = Mix(rock, base, "{steep}", data_type="RGBA")
'''.format(j0=-0.12 * span, j1=0.12 * span, h0=h0, h1=h1, low=low, high=high,
           c0=math.cos(math.radians(slope - 5)), c1=math.cos(math.radians(slope + 5)),
           steep=steep)
    if snow is not None:
        text += '''
cold = MapRange(z, From_Min={s0}, From_Max={s1})
flat = Math(1.0, rock, operation="SUBTRACT")
white = Math(cold, flat, operation="MULTIPLY")
snowy = Mix(white, rocky, "{snow}", data_type="RGBA")
'''.format(s0=h0 + 0.75 * span, s1=h0 + 0.85 * span, snow=snow)
    if sand is not None:
        text += '''
beach = MapRange(z, From_Min={b1}, From_Max={b0})
sandy = Mix(beach, {last}, "#d6c49a", data_type="RGBA")
'''.format(b0=float(sand), b1=float(sand) + 0.4,
           last="snowy" if snow is not None else "rocky")
    text += '''
fine = Noise(geo.Position, Scale=6.0, Detail=8)
bump = Bump(Strength=0.25, Height=fine.Fac)
surface = Principled(Base_Color={last}, Roughness=0.92, Normal=bump)
Output(Surface=surface)
'''.format(last="sandy" if sand is not None else "snowy" if snow is not None else "rocky")
    nodes(mat, text)
    return mat


# The kinds of landscape(): terrain height and roughness; ground colors (low, high, steep,
# snow, sand); trees (count per hectare, kinds); rocks per hectare; sea level as a share of
# the height (None: no water).
_LANDSCAPES = {
    "meadow": (4.0, 0.35, ("#5a8a3a", "#7c8f4a", "#6b6052", None), 6, ("leafy",), 2, None),
    "forest": (6.0, 0.45, ("#3f6b2c", "#56703a", "#5e5446", None), 80, ("pine", "leafy"), 3,
               None),
    "alpine": (26.0, 0.5, ("#4f7a34", "#77736a", "#6a6258", "#f2f4f6"), 15, ("pine",), 4,
               None),
    "desert": (6.0, 0.2, ("#d8b47a", "#c99a62", "#a4704a", None), 0, (), 1, None),
    "island": (8.0, 0.45, ("#4f8a36", "#6d7f44", "#6b6052", None), 8, ("leafy",), 2, 0.3)}


def landscape(kind="meadow", size=80.0, seed=0, trees=None, rocks=None, detail=96,
              name="Landscape", loc=(0, 0, 0)):
    """A whole landscape size meters square centered on loc: kind "meadow", "forest",
    "alpine" (snow on the peaks), "desert" (dunes) or "island" (a sea round it, a beach):
    terrain() with terrain_mat(), trees (plant()) and rocks on the flatter ground; trees,
    rocks: how many (None: as the kind has them). The same seed the same land. Children of
    the ground: "NAME Tree N", "NAME Rock N", "NAME Water". Again: replaced. Returns the
    ground."""
    if kind not in _LANDSCAPES:
        raise ValueError("landscape: kind is one of {:s}, not {!r}".format(
            ", ".join(_LANDSCAPES), kind))
    if size <= 0:
        raise ValueError("landscape: size is meters over 0, not {!r}".format(size))
    height, rough, colors, tree_rate, kinds, rock_rate, sea = _LANDSCAPES[kind]
    height *= max(0.5, min(2.0, size / 80.0))
    hectares = size * size / 10000.0
    trees = int(round(tree_rate * hectares)) if trees is None else int(trees)
    rocks = int(round(rock_rate * hectares * 4)) if rocks is None else int(rocks)
    rng = random.Random(seed)
    _env_children_remove(name)
    grass = bpy.data.materials.get("Grass")
    ground = terrain(size, height, seed=seed, detail=detail, roughness=rough, name=name,
                     loc=(0, 0, 0))
    level = None
    mesh = ground.data
    if kind == "desert":
        # Dunes: long ridges across the wind, on the rolling ground.
        offset = rng.uniform(0, 2 * math.pi)
        for vert in mesh.vertices:
            x, y = vert.co.x, vert.co.y
            vert.co.z += height * 0.35 * abs(math.sin(x / size * 9.0 + 0.6 * math.sin(
                y / size * 5.0) + offset))
    if sea is not None:
        # An island: the land falls toward the edges below the sea.
        level = sea * height
        for vert in mesh.vertices:
            far = Vector((vert.co.x, vert.co.y)).length / (size / 2)
            fall = max(0.0, min(1.0, 1.25 - far))
            vert.co.z = vert.co.z * fall + (fall - 1.0) * height * 0.6
    mesh.update()
    top = max(v.co.z for v in mesh.vertices)
    bottom = min(v.co.z for v in mesh.vertices)
    low_c, high_c, steep_c, snow_c = colors
    mat = terrain_mat(name + " Ground", low_c, high_c, steep_c, snow=snow_c,
                      sand=level + 0.6 if level is not None else None,
                      heights=(bottom if level is None else level, top),
                      slope=30 if kind == "alpine" else 35)
    mesh.materials.clear()
    mesh.materials.append(mat)
    if grass is None and "Grass" in bpy.data.materials and not bpy.data.materials["Grass"].users:
        bpy.data.materials.remove(bpy.data.materials["Grass"])  # terrain()'s, not used here
    made = []
    if level is not None:
        sea_ob = water(name + " Water", size=size * 3, waves=0.15, choppy=0.5,
                       at=(0, 0, level))
        made.append(sea_ob)
    # Places for trees and rocks: on the ground, not too steep, over the sea and under the
    # snow, apart from each other.
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    snowline = bottom + 0.7 * (top - bottom) if snow_c else None

    def spots(count, gap, steepest):
        found, tries = [], 0
        while len(found) < count and tries < count * 60:
            tries += 1
            x = rng.uniform(-size * 0.46, size * 0.46)
            y = rng.uniform(-size * 0.46, size * 0.46)
            hit, where, normal, _index = ground.ray_cast(Vector((x, y, top + 10.0)),
                                                         Vector((0.0, 0.0, -1.0)),
                                                         depsgraph=depsgraph)
            if not hit or normal.z < math.cos(math.radians(steepest)):
                continue
            if level is not None and where.z < level + 1.0:
                continue
            if snowline is not None and where.z > snowline:
                continue
            if any((where.xy - other.xy).length < gap for other in found):
                continue
            found.append(where)
        return found
    if trees:
        masters = {}
        for i, where in enumerate(spots(trees, 3.0, 25), 1):
            plant_kind = kinds[(i - 1) % len(kinds)]
            label = "{:s} Tree {:d}".format(name, i)
            tall = rng.uniform(5.0, 11.0) if plant_kind == "pine" else rng.uniform(4.0, 8.0)
            if plant_kind not in masters:
                masters[plant_kind] = plant(tall, plant_kind, seed=seed + i, name=label,
                                            loc=where)
                made.append(masters[plant_kind])
                continue
            base = masters[plant_kind]
            factor = tall / base.dimensions.z if base.dimensions.z else 1.0
            made.append(dup(base, loc=where, rot=(0, 0, rng.uniform(0, 360)),
                            scale=(factor,) * 3, name=label))
    if rocks:
        stone = bpy.data.materials.get("Stone") or pbr("Stone", "#7a756c", roughness=0.85)
        first = None
        for i, where in enumerate(spots(rocks, 1.5, 40), 1):
            label = "{:s} Rock {:d}".format(name, i)
            size_r = rng.uniform(0.4, 1.6)
            if first is None or i <= 3:
                made.append(rock(size_r, seed=seed + i, mat=stone, name=label,
                                 loc=where - Vector((0, 0, 0.1 * size_r))))
                first = made[-1]
                continue
            made.append(dup(first, loc=where - Vector((0, 0, 0.1 * size_r)),
                            rot=(0, 0, rng.uniform(0, 360)),
                            scale=(size_r / max(first.dimensions),) * 3, name=label))
    for ob in made:
        ob["aif_made_by"] = name
        parent(ob, ground)
    ground.location = loc
    ground["aif_landscape"] = kind
    return ground


