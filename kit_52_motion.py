"""kit_52_motion.py (kit part, loaded with the other kit_*.py parts).

F-curves, loops, shake, keys.
"""

# -----------------------------------------------------------------------------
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
    ob = _named(ob)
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
    ob = _named(ob)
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
    ob = _named(ob)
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


