# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Wave 9, animation: the F-curves of Blender 5 (they live in channelbags of slotted actions, so
# ob.animation_data.action.fcurves, which LLMs write from memory, fails), repeating motion and
# shaking without key after key.

def _anim_owner(ob, path):
    """(ID that holds the property, its path there): "data.energy" is on ob.data."""
    if path and path.startswith("data."):
        return ob.data, path[5:]
    return ob, path


def fcurves(ob, path=None):
    """The F-curves of ob (and of ob.data for paths "data.x"), Blender 5 slotted actions
    included; path filters them: "location", "rotation_euler", "data.energy". Returns a list."""
    import re
    # "location[2]" is one curve: its path and its index.
    match = re.fullmatch(r"(.+)\[(\d+)\]", path or "")
    name, index = (match.group(1), int(match.group(2))) if match else (path, None)
    found = []
    for owner, prefix in ((ob, ""), (getattr(ob, "data", None), "data.")):
        if owner is None:
            continue
        for curve in _fcurves(owner):
            full = prefix + curve.data_path
            if name is None or (full == name and index in (None, curve.array_index)):
                found.append(curve)
    return found


def _anim_curves(ob, path, need_keys=True):
    curves = fcurves(ob, path)
    if not curves and need_keys:
        raise ValueError("{:s} has no keys{:s}: key it first, key(ob, frame, ...)".format(
            ob.name, "" if path is None else " on " + path))
    return curves


def loop(ob, path=None, mode="REPEAT", offset=False):
    """The keys of ob repeat before and after them for ever: mode REPEAT, or MIRROR (there and
    back); offset: each round goes on from where the last ended (a walk). Returns the curves."""
    mode = mode.upper()
    if mode not in ("REPEAT", "MIRROR"):
        raise ValueError("mode is REPEAT or MIRROR, not {!r}".format(mode))
    curves = _anim_curves(ob, path)
    for curve in curves:
        cycles = next((m for m in curve.modifiers if m.type == 'CYCLES'), None) or \
            curve.modifiers.new('CYCLES')
        kind = ('REPEAT_OFFSET' if offset else 'REPEAT') if mode == "REPEAT" else 'MIRROR'
        cycles.mode_before = cycles.mode_after = kind
    return curves


def shake(ob, strength=0.1, scale=8.0, path="location", seed=0):
    """Random shaking on top of ob's motion: a camera in the hand, a rumble. strength in the
    units of path (meters, or degrees for rotation_euler), scale: frames between turns. Keys
    the current value first if path has none. Again: the shake is set anew. Returns the curves."""
    curves = fcurves(ob, path)
    if not curves:
        owner, name = _anim_owner(ob, path)
        owner.keyframe_insert(name, frame=bpy.context.scene.frame_start)
        curves = fcurves(ob, path)
    amount = math.radians(strength) if path.startswith("rotation_euler") else strength
    for index, curve in enumerate(curves):
        noise = next((m for m in curve.modifiers if m.type == 'NOISE'), None) or \
            curve.modifiers.new('NOISE')
        # REPLACE adds (noise - 0.5) * strength: around the value. ADD would add noise * strength,
        # which is never below the value, and the object would drift off to one side.
        noise.blend_type = 'REPLACE'
        noise.strength = 2 * amount
        noise.scale = scale
        noise.phase = 1 + 7.3 * (seed + index)
    return curves


def keys(ob, path=None):
    """The frames ob (or ob.data) has keys at, sorted: [1, 24, 48]."""
    frames = {round(point.co.x, 3) for curve in fcurves(ob, path)
              for point in curve.keyframe_points}
    return sorted(int(f) if f == int(f) else f for f in frames)


# -----------------------------------------------------------------------------
# Wave 32, motion: easing presets, a ball that bounces, a pop in and a fade. By hand each is
# a dozen keys with interpolation and easing set on each, and a fade a shader to rewire.

# ease(): the styles, as Blender's interpolation and easing from a key to the next.
_EASE_STYLES = {"linear": ('LINEAR', 'AUTO'), "constant": ('CONSTANT', 'AUTO'),
                "smooth": ('BEZIER', 'AUTO'), "in": ('CUBIC', 'EASE_IN'),
                "out": ('CUBIC', 'EASE_OUT'), "in-out": ('CUBIC', 'EASE_IN_OUT'),
                "back": ('BACK', 'EASE_OUT'), "bounce": ('BOUNCE', 'EASE_OUT'),
                "elastic": ('ELASTIC', 'EASE_OUT')}


def ease(ob, style="in-out", path=None):
    """How every key of ob (path: only those, "location", "data.energy" ...) goes on to the
    next: linear; in (starts slow), out (ends slow), in-out; smooth (through the keys without
    stopping); back (a little past the mark and back), bounce, elastic; constant (jumps).
    Returns the curves."""
    ob = _object_of(ob)
    if style not in _EASE_STYLES:
        raise ValueError("ease: style is {:s}, not {!r}".format(" ".join(_EASE_STYLES), style))
    curves = _anim_curves(ob, path)
    kind, easing = _EASE_STYLES[style]
    for curve in curves:
        for point in curve.keyframe_points:
            point.interpolation = kind
            point.easing = easing
            if kind == 'BEZIER':
                point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
        curve.update()
    return curves


def _unkey(ob, path, first, last, index=None):
    """Remove the keys of ob's path (one index of it) from frame first to last."""
    for curve in fcurves(ob, path):
        if index is not None and curve.array_index != index:
            continue
        for point in reversed(list(curve.keyframe_points)):
            if first - 0.01 <= point.co.x <= last + 0.01:
                curve.keyframe_points.remove(point)


def _key_set(ob, path, frame, value, kind, easing='AUTO', index=None):
    """Set ob's path (one index of it) to value and key it at frame, with that interpolation to
    the next key."""
    if index is None:
        setattr(ob, path, value)
    else:
        getattr(ob, path)[index] = value
    ob.keyframe_insert(path, index=-1 if index is None else index, frame=frame)
    for curve in fcurves(ob, path):
        if index is not None and curve.array_index != index:
            continue
        for point in curve.keyframe_points:
            if abs(point.co.x - frame) < 0.01:
                point.interpolation = kind
                point.easing = easing
                if kind == 'BEZIER':
                    point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'


def _rest_of(ob, name, now):
    """What ob was before a helper of this wave keyed it, kept in ob[name]; now the first time."""
    if name in ob and fcurves(ob, "scale" if name == "aif_size" else None):
        return tuple(ob[name])
    ob[name] = tuple(now)
    return tuple(now)


def bounce(ob, height=2.0, bounces=3, frames=None, squash=0.2):
    """ob falls from height meters above where it is (its first time) onto that place and
    bounces, each bounce half as high, squashed by squash (a share of its height) where it
    lands. frames None: from the scene's start, as fast as things fall; (start, end): the fall
    and the bounces fit in. Keys location z and scale; again: replaced; move it sideways
    yourself. Returns the frames it lands at, the last where it rests."""
    ob = _object_of(ob)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or height <= 0:
        raise ValueError("bounce: height is in meters, over 0, not {!r}".format(height))
    if not isinstance(bounces, int) or isinstance(bounces, bool) or not 0 <= bounces <= 20:
        raise ValueError("bounce: bounces is a whole number, 0 to 20, not {!r}".format(bounces))
    if not 0 <= squash < 0.9:
        raise ValueError("bounce: squash is a share of the height, 0 to 0.9, not {!r}".format(
            squash))
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    rest = _rest_of(ob, "aif_bounce", (ob.location.z, *ob.scale))
    ground, size = rest[0], Vector(rest[1:])
    # How far its origin is above its lowest point: squashed, it must still touch the ground.
    bpy.context.view_layer.update()
    corners = [ob.matrix_world @ Vector(corner) for corner in ob.bound_box]
    lift = max(0.0, ob.matrix_world.translation.z - min(c.z for c in corners)) * \
        (size.z / ob.scale.z if ob.scale.z else 1.0)
    # The times of falling and of each bounce, as with gravity: t = sqrt(2 h / g).
    tops = [height * 0.5 ** k for k in range(bounces + 1)]
    times = [math.sqrt(2.0 * tops[0] / 9.81)]
    for top in tops[1:]:
        times += [math.sqrt(2.0 * top / 9.81)] * 2
    if frames is None:
        start, scale = scene.frame_start, fps
    else:
        start, end = _move_frames(frames)
        scale = (end - start) / sum(times)
    events, t = [start], 0.0
    for span in times:
        t += span
        events.append(start + round(t * scale))
    # Bounces too short to see (under a frame up or down) are left out: it rests there.
    for i in range(1, len(events)):
        if events[i] <= events[i - 1]:
            if i == 1:
                raise ValueError("bounce: the fall is shorter than a frame: more height or "
                                 "more frames")
            # A landing too soon: it rests at the one before; a top too soon: at its landing.
            events = events[:i - 1 if i % 2 else i]
            break
    landings = events[1::2]
    last = events[-1] + 3
    # Keys of an earlier run go, from its first to its last.
    before = tuple(ob.get("aif_bounce_frames", (start, last)))
    _unkey(ob, "location", min(start, before[0]), max(last, before[1]), index=2)
    _unkey(ob, "scale", min(start, before[0]), max(last, before[1]))
    ob["aif_bounce_frames"] = (start, last)
    for i, frame in enumerate(events):
        if i % 2 == 0:
            # A top: from here it falls faster and faster.
            _key_set(ob, "location", frame, ground + tops[i // 2], 'QUAD', 'EASE_IN', index=2)
            _key_set(ob, "scale", frame, size, 'LINEAR')
            continue
        # A landing: squashed as hard as it hits, then up, slower and slower.
        hit = squash * math.sqrt(tops[i // 2] / tops[0])
        gap = min(frame - events[i - 1], events[i + 1] - frame if i + 1 < len(events) else 9)
        if hit < 0.01 or gap < 4:
            hit = 0.0
        _key_set(ob, "location", frame, ground - lift * hit, 'QUAD', 'EASE_OUT', index=2)
        if hit:
            wide = 1.0 / math.sqrt(1.0 - hit)
            if frame - 1 > events[i - 1]:
                _key_set(ob, "scale", frame - 1, size, 'LINEAR')
            _key_set(ob, "scale", frame, Vector((size.x * wide, size.y * wide,
                                                 size.z * (1.0 - hit))), 'LINEAR')
            _key_set(ob, "scale", frame + 2, size, 'LINEAR')
            if i == len(events) - 1:
                _key_set(ob, "location", frame + 2, ground, 'LINEAR', index=2)
    ob.location.z, ob.scale = ground, size
    scene.frame_set(scene.frame_current)
    return landings


def pop(ob, frame=1, frames=8, overshoot=0.15, out=False):
    """ob grows from nothing to its size (its first time) from frame on, over frames, a little
    past it first (overshoot, a share); out=True: it swells a little and shrinks away to
    nothing. Keys scale; again at that frame: replaced. Returns ob."""
    ob = _object_of(ob)
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 2:
        raise ValueError("pop: frames is a whole number, 2 or more, not {!r}".format(frames))
    if not 0 <= overshoot <= 1:
        raise ValueError("pop: overshoot is a share of the size, 0 to 1, not {!r}".format(
            overshoot))
    size = Vector(_rest_of(ob, "aif_size", ob.scale))
    if min(abs(v) for v in size) < 1e-6:
        raise ValueError("pop: {:s} has no size, scale it first".format(ob.name))
    # Not 0: a matrix without an inverse breaks what measures the object.
    gone = size * 1e-3
    _unkey(ob, "scale", frame, frame + frames)
    over = size * (1.0 + overshoot)
    if out:
        steps = [(frame, size), (frame + round(0.4 * frames), over), (frame + frames, gone)]
    else:
        steps = [(frame, gone), (frame + round(0.6 * frames), over), (frame + frames, size)]
    if not overshoot:
        steps = [steps[0], steps[2]]
    for number, value in steps:
        _key_set(ob, "scale", number, value, 'BEZIER')
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return ob


def _fade_material(mat):
    """Put a mix with transparent, by the alpha of the object's color, before every Material
    Output of mat; once."""
    tree = mat.node_tree
    if tree is None:
        raise ValueError("fade: the material {:s} has no nodes".format(mat.name))
    for output in [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL']:
        surface = output.inputs["Surface"]
        if not surface.is_linked or surface.links[0].from_node.name.startswith("aif_fade"):
            continue
        source = surface.links[0].from_socket
        info = tree.nodes.new("ShaderNodeObjectInfo")
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        mix = tree.nodes.new("ShaderNodeMixShader")
        mix.name = "aif_fade"
        x, y = output.location
        info.location, clear.location, mix.location = (x - 400, y + 150), (x - 400, y), (x - 200, y)
        tree.links.new(info.outputs["Alpha"], mix.inputs[0])
        tree.links.new(clear.outputs[0], mix.inputs[1])
        tree.links.new(source, mix.inputs[2])
        tree.links.new(mix.outputs[0], surface)
    # EEVEE: its shadow fades too.
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True


def fade(ob, frame=1, frames=12, out=False):
    """ob fades in from frame on, over frames (out=True: away): its materials mix to transparent
    by the alpha of its object color (ob.color), keyed, so other objects with the same
    materials stay as they are. EEVEE and Cycles; Workbench (look --fast) shows it whole.
    Returns ob."""
    ob = _object_of(ob)
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 1:
        raise ValueError("fade: frames is a whole number, 1 or more, not {!r}".format(frames))
    materials = {slot.material for slot in ob.material_slots if slot.material}
    if not materials:
        raise ValueError("fade: {:s} has no material to fade, give it one first".format(ob.name))
    for mat in materials:
        _fade_material(mat)
    _unkey(ob, "color", frame, frame + frames, index=3)
    ends = (1.0, 0.0) if out else (0.0, 1.0)
    _key_set(ob, "color", frame, ends[0], 'LINEAR', index=3)
    _key_set(ob, "color", frame + frames, ends[1], 'LINEAR', index=3)
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return ob


# -----------------------------------------------------------------------------
# Wave 33, animation tools: a walk, time stretched, layers of keys, a change of shape, the
# beats of a sound, and a camera that shakes as cameras do. By hand each is many keys put
# with numbers worked out, bone axes tried, NLA strips and slots, or samples of a sound.

def _action_curves(action):
    """Every F-curve of an action: of all its slots (Blender 4.4 on), else its list."""
    layers = getattr(action, "layers", None)
    if layers is not None and len(layers):
        return [curve for layer in layers for strip in layer.strips
                for bag in strip.channelbags for curve in bag.fcurves]
    return list(getattr(action, "fcurves", ()))


def _time_owners(objects):
    """The data blocks that carry the animation of the objects: they, their data, shape keys,
    materials and their node trees."""
    owners = []
    for ob in objects:
        materials = [slot.material for slot in ob.material_slots if slot.material]
        owners += [ob, ob.data, getattr(ob.data, "shape_keys", None), *materials,
                   *(mat.node_tree for mat in materials)]
    return [owner for owner in dict.fromkeys(owners) if owner is not None]


def retime(factor=None, frames=None, to=None, objects=None):
    """Make the animation slower or faster: factor 2 takes twice as long, from the scene's start
    on; or frames (a, b) to (c, d): what happens from a to b happens from c to d, the rest
    moved alike. Keys with their handles, NLA strips, shakes; objects None: all of the scene,
    the markers and the frame range too. Returns the frame range (start, end)."""
    scene = bpy.context.scene
    if factor is not None:
        if frames is not None or to is not None:
            raise ValueError("retime: factor or frames and to, not both")
        if isinstance(factor, bool) or not isinstance(factor, (int, float)) or factor <= 0:
            raise ValueError("retime: factor is over 0, 2 twice as slow, not {!r}".format(factor))
        frames = (scene.frame_start, scene.frame_start + 1)
        to = (scene.frame_start, scene.frame_start + factor)
    elif frames is None or to is None:
        raise ValueError("retime: give factor=2, or frames=(1, 48) and to=(1, 96)")
    (a, b), (c, d) = frames, to
    if b == a or d == c:
        raise ValueError("retime: frames and to are (start, end) with end after start")
    scale = (d - c) / (b - a)

    def move(x):
        return c + (x - a) * scale

    if objects is None:
        actions = [action for action in bpy.data.actions if action.users]
        curves = [curve for action in actions for curve in _action_curves(action)]
        owners = [ob for ob in scene.objects] + [ob.data for ob in scene.objects if ob.data]
    else:
        objects = [objects] if isinstance(objects, (str, bpy.types.Object)) else objects
        owners = _time_owners([_object_of(ob) for ob in objects])
        curves = [curve for owner in owners for curve in _fcurves(owner)]
    for curve in dict.fromkeys(curves):
        # From the last key on when it grows, else from the first: no key passes another.
        points = sorted(curve.keyframe_points, key=lambda p: p.co.x, reverse=scale > 1)
        for point in points:
            for handle in (point.handle_left, point.handle_right):
                handle.x = move(handle.x)
            point.co.x = move(point.co.x)
        for mod in curve.modifiers:
            if mod.type == 'NOISE':
                mod.scale *= scale
            if mod.use_restricted_range:
                mod.frame_start, mod.frame_end = move(mod.frame_start), move(mod.frame_end)
        curve.update()
    for owner in owners:
        anim = getattr(owner, "animation_data", None)
        for track in anim.nla_tracks if anim else ():
            for strip in sorted(track.strips, key=lambda s: s.frame_start, reverse=scale > 1):
                start, end = move(strip.frame_start), move(strip.frame_end)
                strip.scale *= scale
                strip.frame_start, strip.frame_end = start, end
    if objects is None:
        for marker in scene.timeline_markers:
            marker.frame = round(move(marker.frame))
        start, end = round(move(scene.frame_start)), round(move(scene.frame_end))
        scene.frame_end = max(scene.frame_start, end)
        scene.frame_start = start
        scene.frame_end = max(start, end)
    scene.frame_set(scene.frame_current)
    return scene.frame_start, scene.frame_end


def layer(ob, name=None, blend="REPLACE"):
    """Put ob's keys now on a layer of their own (an NLA track) and start empty on top: keys made
    after go on the new layer and REPLACE what is below where they key, or ADD to it (a bob
    on top of a walk). Returns the names of its layers, the lowest first."""
    ob = _object_of(ob)
    blend = blend.upper()
    if blend not in ("REPLACE", "ADD", "SUBTRACT", "MULTIPLY", "COMBINE"):
        raise ValueError("layer: blend is REPLACE ADD SUBTRACT MULTIPLY or COMBINE, not "
                         "{!r}".format(blend))
    anim = ob.animation_data
    if anim is None or anim.action is None:
        raise ValueError("layer: {:s} has no keys to put on a layer: key() it first".format(
            ob.name))
    action = anim.action
    first = action.frame_range[0]
    track = anim.nla_tracks.new()
    track.name = name or action.name
    strip = track.strips.new(action.name, int(first), action)
    if getattr(anim, "action_slot", None) is not None and hasattr(strip, "action_slot"):
        strip.action_slot = anim.action_slot
    strip.blend_type = anim.action_blend_type
    anim.action = None
    anim.action_blend_type = blend
    return [t.name for t in anim.nla_tracks]


def morph(ob, target, frame=1, frames=24):
    """ob changes its shape into target's, a mesh with as many vertices (a copy of it reshaped),
    from frame on over frames: a shape key named after target, keyed 0 to 1; target is hidden.
    Again: replaced. Returns the shape key."""
    ob, target = _object_of(ob), _object_of(target, "target")
    if ob.type != 'MESH' or target.type != 'MESH':
        raise ValueError("morph: both are meshes, {:s} is {:s}, {:s} is {:s}".format(
            ob.name, ob.type, target.name, target.type))
    if len(ob.data.vertices) != len(target.data.vertices):
        raise ValueError("morph: {:s} has {:d} vertices, {:s} {:d}: make target from a copy of "
                         "it".format(ob.name, len(ob.data.vertices), target.name,
                                     len(target.data.vertices)))
    import numpy as np
    if ob.data.shape_keys is None:
        ob.shape_key_add(name="Basis", from_mix=False)
    keys = ob.data.shape_keys.key_blocks
    shape = keys.get(target.name) or ob.shape_key_add(name=target.name, from_mix=False)
    coords = np.empty(len(target.data.vertices) * 3, dtype=np.float32)
    target.data.vertices.foreach_get("co", coords)
    shape.data.foreach_set("co", coords)
    shape.slider_max = max(shape.slider_max, 1.0)
    _unkey(ob.data.shape_keys, "key_blocks[\"{:s}\"].value".format(target.name), frame,
           frame + frames)
    for number, value in ((frame, 0.0), (frame + frames, 1.0)):
        shape.value = value
        shape.keyframe_insert("value", frame=number)
    target.hide_render = target.hide_viewport = True
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return shape


# walk_cycle(): the words bone names are found by, per part; a side by .L _L Left, .R _R Right.
_WALK_BONES = {"thigh": ("thigh", "upper_leg", "upperleg", "upleg", "leg_upper", "hip"),
               "shin": ("shin", "lower_leg", "lowerleg", "calf", "leg_lower", "knee", "leg"),
               "arm": ("upper_arm", "upperarm", "arm_upper", "shoulder", "arm"),
               "root": ("hips", "pelvis", "root", "spine", "torso", "body")}


def _walk_side(name):
    """"L", "R" or None: the side a bone's name says."""
    import re
    lowered = name.lower()
    if re.search(r"([._\-\s]l|left)$", lowered) or re.match(r"(l[._\-]|left)", lowered):
        return "L"
    if re.search(r"([._\-\s]r|right)$", lowered) or re.match(r"(r[._\-]|right)", lowered):
        return "R"
    return None


def _walk_find(arm):
    """{(part, side): bone name} of the armature by the words of _WALK_BONES: the first word
    that names a bone wins, so "thigh" before "hip"."""
    found = {}
    names = [bone.name for bone in arm.data.bones]
    for part, words in _WALK_BONES.items():
        for side in (("L", "R") if part != "root" else (None,)):
            for word in words:
                hits = [n for n in names if word in n.lower().replace(" ", "_") and
                        _walk_side(n) == side and n not in found.values()]
                if hits:
                    found[(part, side)] = min(hits, key=len)
                    break
    return found


def _walk_base(arm, name, keep=False):
    """The rotation (XYZ Euler) the bone stands in when it does not walk: its pose the first
    time walk_cycle() keys it (an arm hanging down), kept in the bone as aif_base (keep); rest
    when other keys move it then."""
    from mathutils import Euler
    bone = arm.pose.bones[name]
    if "aif_base" in bone:
        return Euler(tuple(bone["aif_base"]), 'XYZ')
    keyed = any(curve.data_path.startswith('pose.bones["{:s}"].rotation'.format(name))
                for curve in _fcurves(arm))
    bone.rotation_mode = 'XYZ'
    base = Euler((0.0, 0.0, 0.0), 'XYZ') if keyed else bone.rotation_euler.copy()
    if keep:
        bone["aif_base"] = tuple(base)
    return base


def _walk_sign(arm, name, axis, want):
    """How far (a share of its length, signed) its tail moves along want (armature space) when
    one of its Euler angles (0 x, 1 y, 2 z) grows by 10 degrees from where it stands."""
    bone = arm.pose.bones[name]
    base = _walk_base(arm, name)
    keep = (bone.rotation_mode, bone.rotation_euler.copy())
    bone.rotation_mode = 'XYZ'
    bone.rotation_euler = base
    bpy.context.view_layer.update()
    before = bone.tail.copy()
    turn = base.copy()
    turn[axis] += math.radians(10.0)
    bone.rotation_euler = turn
    bpy.context.view_layer.update()
    moved = (bone.tail - before).dot(want)
    bone.rotation_mode, bone.rotation_euler = keep
    bpy.context.view_layer.update()
    return moved / (bone.length or 1.0)


def _walk_axis(arm, name, want):
    """(axis, sign) of the Euler angle of the bone that swings its tail most along want: X or Z
    at rest, Y too for a bone turned already (an arm hanging down)."""
    axis, moved = max(((axis, _walk_sign(arm, name, axis, want)) for axis in (0, 1, 2)),
                      key=lambda pair: abs(pair[1]))
    return (axis, 1 if moved >= 0 else -1) if abs(moved) > 0.02 else (0, 1)


def walk_cycle(arm, frames=24, stride=0.5, lift=0.15, start=None):
    """A walk on the spot for an armature facing -Y: its leg bones are found by their names
    (thigh/upper_leg, shin/lower_leg/calf, .L .R _l _r Left Right; arms and hips too if there
    are): the legs swing by stride (meters a step), the knee lifts the foot by lift on the way
    forward, the hips bob twice a cycle, the arms swing against the legs, all on top of the pose
    they stand in (arms down). One cycle of frames from start (the scene's), looped. Again:
    replaced. Returns its speed, meters a second: key
    the armature's location to go forward (or follow() a path)."""
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("walk_cycle: {:s} is no armature: rig() one".format(arm.name))
    bones = _walk_find(arm)
    legs = [bones.get(("thigh", side)) for side in "LR"] + \
        [bones.get(("shin", side)) for side in "LR"]
    if not all(legs):
        raise ValueError("walk_cycle: needs a thigh and a shin on each side, found {:s}; bones: "
                         "{:s}; names with thigh or upper_leg, shin or lower_leg, and .L/.R"
                         .format(", ".join(" ".join(filter(None, k)) for k in bones) or "none",
                                 " ".join(b.name for b in arm.data.bones)))
    if not isinstance(frames, int) or isinstance(frames, bool) or frames < 8:
        raise ValueError("walk_cycle: frames is a whole number, 8 or more, not {!r}".format(
            frames))
    scene = bpy.context.scene
    start = scene.frame_start if start is None else int(start)
    fps = scene.render.fps / scene.render.fps_base
    thigh, shin = arm.data.bones[legs[0]], arm.data.bones[legs[2]]
    leg = thigh.length + shin.length
    if stride <= 0 or stride >= 1.6 * leg:
        raise ValueError("walk_cycle: stride is over 0 and under {:.2g} m for legs {:.2g} m "
                         "long, not {!r}".format(1.6 * leg, leg, stride))
    swing = math.degrees(math.asin(min(0.8, stride / 2.0 / leg)))
    # The knee bends as much as it takes to lift the foot by lift, and a little at contact.
    bend = math.degrees(math.acos(max(-1.0, min(1.0, 1.0 - lift / max(1e-6, shin.length)))))
    bend = max(5.0, min(65.0, 1.6 * bend))
    forward, back = Vector((0.0, -1.0, 0.0)), Vector((0.0, 1.0, 0.0))
    # Phases of one cycle, 0 to 1, as people walk: the left foot lands forward at 0 and stays
    # down while the body passes over it, back at 0.6; it swings forward in a quarter of the
    # cycle, the knee most bent at 0.73. The knee gives a little as the foot takes the weight.
    swing_keys = [(0.0, 1.0), (0.6, -1.0), (0.87, 1.05), (1.0, 1.0)]
    knee_keys = [(0.0, 0.05), (0.15, 0.15), (0.4, 0.05), (0.6, 0.6), (0.73, 1.0), (0.9, 0.15),
                 (1.0, 0.05)]
    arm_keys = [(0.0, 1.0), (0.5, -1.0), (1.0, 1.0)]
    keyed = []

    def put(name, axis, sign, keys, amount, shift):
        bone = arm.pose.bones[name]
        path = 'pose.bones["{:s}"].rotation_euler'.format(name)
        _unkey(arm, path, start - 0.5, start + 2 * frames + 0.5)
        base = _walk_base(arm, name, keep=True)
        bone.rotation_mode = 'XYZ'
        # One whole cycle keyed from its shift on: the Cycles modifier repeats it both ways, so
        # it starts anywhere in the cycle.
        rows = [(phase + shift % 1.0, value) for phase, value in keys]
        for phase, value in rows:
            angle = base.copy()
            angle[axis] += math.radians(sign * amount * value)
            bone.rotation_euler = angle
            bone.keyframe_insert("rotation_euler", frame=start + phase * frames)
        keyed.append(path)

    for index, side in enumerate("LR"):
        shift = 0.5 * index
        axis, sign = _walk_axis(arm, legs[index], forward)
        put(legs[index], axis, sign, swing_keys, swing, shift)
        axis, sign = _walk_axis(arm, legs[2 + index], back)
        put(legs[2 + index], axis, sign, knee_keys, bend, shift)
        upper = bones.get(("arm", side))
        if upper:
            axis, sign = _walk_axis(arm, upper, forward)
            # Against the leg of its side.
            put(upper, axis, sign, arm_keys, 0.6 * swing, shift + 0.5)
    root = bones.get(("root", None))
    if root:
        bone = arm.pose.bones[root]
        path = 'pose.bones["{:s}"].location'.format(root)
        _unkey(arm, path, start - 0.5, start + frames + 0.5)
        # Where a foot lands the legs reach forward and back: the hips go down until the
        # lower foot is as low as standing, and up again as the legs pass under them.
        bone.location = (0.0, 0.0, 0.0)
        scene.frame_set(start)
        rest = min(arm.data.bones[name].tail_local.z for name in legs[2:])
        drop = max(0.0, min(arm.pose.bones[name].tail.z for name in legs[2:]) - rest)
        up = (arm.data.bones[root].matrix_local.to_3x3().inverted() @ Vector((0, 0, 1)))
        for phase, height in ((0.0, -1.0), (0.25, 0.0), (0.5, -1.0), (0.75, 0.0), (1.0, -1.0)):
            bone.location = up * drop * height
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
    return round(2.0 * stride * fps / frames, 3)


def _sound_samples(path):
    """(mono samples as floats -1 to 1, sample rate) of a sound file: WAV read here, other
    formats decoded by ffmpeg when there is one."""
    import numpy as np
    import shutil
    import subprocess
    import wave
    path = bpy.path.abspath(path)
    if not os.path.exists(path):
        raise FileNotFoundError("no sound file {:s}".format(path))
    try:
        with wave.open(path, "rb") as sound:
            width, channels = sound.getsampwidth(), sound.getnchannels()
            rate, raw = sound.getframerate(), sound.readframes(sound.getnframes())
    except (wave.Error, EOFError):
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise ValueError("beats: {:s} is no WAV file and there is no ffmpeg to read it: "
                             "make a WAV of it".format(os.path.basename(path)))
        rate = 22050
        raw = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-ac", "1", "-ar", str(rate),
                              "-f", "s16le", "-"], capture_output=True, check=True,
                             timeout=120).stdout
        return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0, rate
    if width == 3:
        data = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        data = (data[:, 0].astype(np.int32) | data[:, 1].astype(np.int32) << 8 |
                data[:, 2].astype(np.int32) << 16)
        data = np.where(data >= 1 << 23, data - (1 << 24), data).astype(np.float32) / (1 << 23)
    else:
        kind = {1: np.uint8, 2: "<i2", 4: "<i4"}[width]
        data = np.frombuffer(raw, dtype=kind).astype(np.float32)
        data = (data - 128.0) / 128.0 if width == 1 else data / float(1 << (8 * width - 1))
    return data.reshape(-1, channels).mean(axis=1), rate


def beats(file, fps=None):
    """The beats of a sound file (WAV; other formats through ffmpeg): (bpm, frames). frames:
    where the sound gets loud at once (a drum, a click), as frames of the scene from its start;
    bpm: the tempo from the distances between them. Key on them: for f in beats(...)[1]."""
    import numpy as np
    scene = bpy.context.scene
    fps = fps or scene.render.fps / scene.render.fps_base
    samples, rate = _sound_samples(file)
    hop = max(1, rate // 200)
    count = len(samples) // hop
    if count < 20:
        raise ValueError("beats: the sound is too short, {:.2f} s".format(len(samples) / rate))
    # Loudness every 5 ms, and how much it rises: the start of a sound rises at once.
    energy = (samples[:count * hop].reshape(count, hop) ** 2).mean(axis=1)
    loud = np.log10(energy + 1e-10)
    rise = np.maximum(0.0, np.diff(loud, prepend=loud[0]))
    threshold = max(0.5, rise.mean() + 3.0 * rise.std())
    peaks, last = [], -10 ** 9
    for i in np.nonzero(rise > threshold)[0]:
        # One onset per sound: none closer than 100 ms to the last.
        if i - last >= 20:
            peaks.append(i)
            last = i
        elif rise[i] > rise[peaks[-1]]:
            peaks[-1] = last = i
    times = [i * hop / rate for i in peaks]
    if len(times) < 2:
        return None, [scene.frame_start + round(t * fps) for t in times]
    gaps = np.diff(times)
    gap = float(np.median(gaps))
    bpm = 60.0 / gap
    while bpm > 200:
        bpm /= 2.0
    while bpm < 60:
        bpm *= 2.0
    return round(bpm, 1), [scene.frame_start + round(t * fps) for t in times]


def on_beat(ob, file, scale=1.15, frames=4):
    """ob pulses on every beat of the sound file: scale times its size (its first time) on the
    beat, back within frames. Put the sound in the video with video --audio FILE. Returns the
    frames of the beats."""
    ob = _object_of(ob)
    _bpm, hits = beats(file)
    if not hits:
        raise ValueError("on_beat: no beats found in {:s}".format(os.path.basename(file)))
    size = Vector(_rest_of(ob, "aif_size", ob.scale))
    _unkey(ob, "scale", hits[0] - frames, hits[-1] + frames)
    gaps = [b - a for a, b in zip(hits, hits[1:])] or [frames + 2]
    back = max(1, min(frames, min(gaps) - 1))
    for hit in hits:
        _key_set(ob, "scale", hit - 1, size, 'BEZIER')
        _key_set(ob, "scale", hit, size * scale, 'BEZIER')
        _key_set(ob, "scale", hit + back, size, 'BEZIER')
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    return hits


# camera_shake(): presets, as layers (degrees of turn, Hz) and a sway of the place (meters,
# Hz); seconds it dies away in (None: it goes on). A hand sways slowly and trembles a little,
# steps shake twice a second, an engine fast, the ground in a quake in between.
_SHAKES = {"handheld": ([(0.6, 1.2), (0.12, 6.0)], (0.01, 0.5), None),
           "walk": ([(1.0, 2.0), (0.25, 8.0)], (0.02, 2.0), None),
           "run": ([(2.2, 3.0), (0.5, 10.0)], (0.04, 3.0), None),
           "car": ([(0.25, 1.0), (0.2, 10.0)], (0.01, 10.0), None),
           "quake": ([(1.5, 3.0), (0.6, 9.0)], (0.06, 3.0), None),
           "hit": ([(3.0, 10.0), (1.0, 18.0)], (0.03, 10.0), 0.5)}
# Blender's NOISE modifier turns about 0.75 times per `scale` frames.
_NOISE_TURNS = 0.75


def _shake_layer(curve, amount, hertz, fps, seed, span=None):
    """A NOISE layer on the curve: about amount each way, hertz turns a second; span (first,
    last, fade): only then, dying away over the last `fade` frames."""
    noise = curve.modifiers.new('NOISE')
    noise.blend_type = 'REPLACE'
    noise.strength = 3.0 * amount
    # Faster than 0.4 times the frame rate the frames can not show it: it would alias.
    noise.scale = _NOISE_TURNS * fps / min(hertz, 0.4 * fps)
    noise.phase = 1 + 7.3 * seed
    if span is not None:
        noise.use_restricted_range = True
        noise.frame_start, noise.frame_end = span[0], span[1]
        noise.blend_in, noise.blend_out = 0.0, span[2]
    return noise


def camera_shake(preset="handheld", strength=1.0, cam=None, frame=None, frames=None, seed=0):
    """Shake the camera as it shakes for real: handheld, walk, run, car, quake, hit (a blow that
    dies away in half a second); layers of a slow sway and a fast tremble at their frequencies,
    by the frame rate. strength scales it; frame (and frames): only from then on, for that
    long. Again: replaced, strength 0 takes it away. A camera aimed at a target shakes by its
    target. Returns the camera."""
    cam = _move_cam(cam)
    if preset not in _SHAKES:
        raise ValueError("camera_shake: preset is {:s}, not {!r}".format(" ".join(_SHAKES),
                                                                        preset))
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    tracker = _move_tracker(cam)
    owners = [(cam, "location"), (cam, "rotation_euler")] + \
        ([(tracker, "location")] if tracker is not None else [])
    for owner, path in owners:
        for curve in fcurves(owner, path):
            for mod in [m for m in curve.modifiers if m.type == 'NOISE']:
                curve.modifiers.remove(mod)
    if not strength:
        return cam
    turns, sway, fade = _SHAKES[preset]
    span = None
    if frame is not None or fade is not None:
        first = scene.frame_start if frame is None else int(frame)
        length = frames if frames is not None else (round(fade * fps) if fade else
                                                    scene.frame_end - first + 1)
        span = (first, first + length, round(fade * fps) if fade else min(6, length // 4))

    def curves_of(owner, path):
        found = fcurves(owner, path)
        if not found:
            owner.keyframe_insert(path, frame=scene.frame_start)
            found = fcurves(owner, path)
        return found

    if tracker is not None:
        bpy.context.view_layer.update()
        distance = (tracker.matrix_world.translation - cam.matrix_world.translation).length
        targets = curves_of(tracker, "location")
        scale = distance * math.tan(math.radians(1.0)) * strength
    else:
        cam.rotation_mode = 'XYZ'
        targets = curves_of(cam, "rotation_euler")
        scale = math.radians(1.0) * strength
    for index, curve in enumerate(targets):
        for layer, (degrees, hertz) in enumerate(turns):
            # Roll a third of the rest: a hand turns the view more than it tilts the horizon.
            share = 0.35 if tracker is None and index == 1 else 1.0
            _shake_layer(curve, degrees * scale * share, hertz, fps, seed + 3 * index + layer,
                         span)
    meters, hertz = sway
    for index, curve in enumerate(curves_of(cam, "location")):
        _shake_layer(curve, meters * strength, hertz, fps, seed + 11 + index, span)
    return cam
