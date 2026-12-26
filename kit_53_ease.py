"""kit_53_ease.py (kit part, loaded with the other kit_*.py parts).

Motion presets: ease, bounce, pop, fade.
"""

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


