# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Used by the commands of client.py

def _num(value):
    """2 decimals at most, no trailing zeros: 2.50 -> 2.5, 1.00 -> 1, -0.00 -> 0."""
    text = "{:.2f}".format(value).rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _vec(values):
    return "(" + ", ".join(_num(v) for v in values) + ")"


def _type_name(item):
    """"Ink (Solidify)" for a modifier or constraint, just the name when it says the type."""
    kind = item.bl_rna.properties["type"].enum_items[item.type].name
    return item.name if kind.startswith(item.name.split(".")[0]) else "{:s} ({:s})".format(
        item.name, kind)


def _animated(owner, prefix=""):
    """["location 1-24", ...]: the animated paths and the frames of their first and last key."""
    spans = {}
    for curve in _fcurves(owner) if hasattr(owner, "animation_data") else ():
        start, end = curve.range()
        low, high = spans.get(curve.data_path, (start, end))
        spans[curve.data_path] = (min(low, start), max(high, end))
    return [prefix + path + " " + _num(low) + ("" if high == low else "-" + _num(high))
            for path, (low, high) in spans.items()]


def _kind(ob):
    if ob.type == 'LIGHT':
        return "{:s} light, energy {:s},".format(ob.data.type.lower(), _num(ob.data.energy))
    if ob.type == 'CAMERA':
        data = ob.data
        kind = "scene camera" if bpy.context.scene.camera == ob else "camera"
        if data.type == 'PERSP':
            return "{:s} {:s} mm".format(kind, _num(data.lens))
        return "{:s} {:s} {:s}".format(kind, data.type.lower(), _num(data.ortho_scale))
    return ob.type.lower()


def _lowest_z(ob):
    """The lowest z in the world of the object as it renders (with its modifiers): what stands
    on the ground has 0 there."""
    import numpy as np
    shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    matrix = np.array(shown.matrix_world)
    if shown.type == 'MESH' and len(shown.data.vertices):
        points = np.empty(len(shown.data.vertices) * 3, dtype=np.float64)
        shown.data.vertices.foreach_get("co", points)
        points = points.reshape(-1, 3)
    else:
        points = np.array([tuple(corner) for corner in shown.bound_box])
    return float((points @ matrix[2, :3] + matrix[2, 3]).min())


def _facts(ob):
    """One to three lines about the object, what has its default value is left out. Where it is
    is said in the world, also for a child."""
    head = "{:s}: {:s} at {:s}".format(ob.name, _kind(ob), _vec(ob.matrix_world.translation))
    if len(ob.rotation_mode) == 3:
        rotation = ob.rotation_euler
    else:
        rotation = ob.matrix_basis.to_quaternion().to_euler()
    # A tracking constraint replaces the rotation, its own value would only mislead.
    if any(abs(a) > 1e-5 for a in rotation) and _aim(ob) is None:
        head += " rot " + _vec(math.degrees(a) for a in rotation)
    if any(abs(s - 1) > 1e-5 for s in ob.scale):
        head += " scale " + _vec(ob.scale)
    if ob.type in _GEOMETRY_TYPES and any(ob.dimensions):
        head += " size " + _vec(ob.dimensions) + " bottom z " + _num(_lowest_z(ob))
    if ob.parent:
        head += ", parent " + ob.parent.name
    details = []
    if ob.type == 'MESH':
        faces = len(ob.data.polygons)
        details.append("{:d} verts, {:d} face{:s}".format(
            len(ob.data.vertices), faces, "" if faces == 1 else "s"))
    if ob.material_slots:
        details.append("materials " + ", ".join(
            slot.material.name if slot.material else "(empty)" for slot in ob.material_slots))
    elif ob.type in _GEOMETRY_TYPES:
        details.append("no material")
    if ob.modifiers:
        details.append("modifiers " + ", ".join(
            _type_name(m) + ("" if m.show_render else " off") for m in ob.modifiers))
    if ob.constraints:
        details.append("constraints " + ", ".join(
            _type_name(c) + (" -> " + c.target.name if getattr(c, "target", None) else "") +
            (" muted" if c.mute else "") for c in ob.constraints))
    shown = ob.name in bpy.context.view_layer.objects and not ob.hide_get()
    hidden = [where for where, hide in (("render", ob.hide_render),
                                        ("viewport", ob.hide_viewport or not shown)) if hide]
    if hidden:
        details.append("hidden in " + " and ".join(hidden))
    lines = [head] + (["  " + "; ".join(details)] if details else [])
    paths = _animated(ob) + _animated(ob.data, "data.")
    if paths:
        lines.append("  animated " + ", ".join(paths[:6]) + (" ..." if len(paths) > 6 else ""))
    return lines


def aif_track(pattern, start=None, end=None, step=None, limit=24, csv=False):
    """Where objects are, frame by frame: world position, the lowest point of what renders
    (z), and the speed in units per second, for motion checked by numbers. csv: every frame
    (step 1 unless given), all objects, as comma separated rows. Returns [found, text]."""
    import fnmatch
    scene = bpy.context.scene
    obs = [ob for ob in scene.objects if fnmatch.fnmatchcase(ob.name, pattern)]
    if not obs:
        import difflib
        close = difflib.get_close_matches(pattern, [ob.name for ob in scene.objects], 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    if step is None:
        step = 1 if csv else max(1, math.ceil((end - start + 1) / 12))
    if csv:
        limit = None
    frames = list(range(start, end + 1, step))
    if frames[-1] != end:
        frames.append(end)
    fps = scene.render.fps / scene.render.fps_base
    now = scene.frame_current
    lines = ["object,frame,x,y,z,bottom,speed"] if csv else []
    try:
        for ob in obs if csv else obs[:4]:
            if not csv:
                lines.append("{:s}: frame x y z bottom speed".format(ob.name))
            last = None
            for number in frames[:limit]:
                scene.frame_set(number)
                place = ob.matrix_world.translation.copy()
                bottom = _lowest_z(ob)
                speed = "" if last is None else _num(
                    (place - last[1]).length / ((number - last[0]) / fps))
                if csv:
                    lines.append("{:s},{:d},{:.6g},{:.6g},{:.6g},{:s},{:s}".format(
                        '"{:s}"'.format(ob.name.replace('"', '""')) if "," in ob.name or
                        '"' in ob.name else ob.name, number, place.x, place.y, place.z,
                        "" if bottom is None else "{:.6g}".format(bottom), "" if last is None
                        else "{:.6g}".format((place - last[1]).length /
                                             ((number - last[0]) / fps))))
                else:
                    lines.append("  {:d} {:s} {:s} {:s} {:s} {:s}".format(
                        number, _num(place.x), _num(place.y), _num(place.z),
                        "-" if bottom is None else _num(bottom), speed).rstrip())
                last = (number, place)
    finally:
        scene.frame_set(now)
    if len(obs) > 4 and not csv:
        lines.append("... and {:d} more objects".format(len(obs) - 4))
    return [True, "\n".join(lines) + ("\n" if csv else "")]


def aif_import(path, size=None, ground=True, at=(0, 0, 0), name=None):
    """The import command: load(), then one line on what came in."""
    root = load(path, size, ground, at, name)
    obs = [ob for ob in _asset_tree(root) if ob is not root]
    low, _high = _asset_box(obs)
    return "{:s}: {:s}{:s}".format(root.name, _asset_facts(obs),
                                   ", on the ground" if ground else "")


def _asset_counts(obs, unit):
    """What an export must keep: mesh objects, points of the shape as rendered (places in the
    world, rounded to unit: formats split vertices at seams, glTF and FBX do, the shape stays),
    materials."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = [ob for ob in obs if ob.type == 'MESH']
    points = set()
    for ob in meshes:
        shown = ob.evaluated_get(depsgraph)
        mesh = shown.to_mesh()
        matrix = shown.matrix_world
        points.update(tuple(round(c / unit) for c in matrix @ v.co) for v in mesh.vertices)
        shown.to_mesh_clear()
    materials = {slot.material.name.split(".")[0] for ob in meshes for slot in ob.material_slots
                 if slot.material}
    return len(meshes), len(points), len(materials)


# What a format keeps of (meshes, points, materials): STL and PLY write one mesh without
# materials, Alembic keeps no materials.
_KEEPS = {".stl": (False, True, False), ".ply": (False, True, False),
          ".abc": (True, True, False)}


def aif_export(path, pattern=None, modifiers=True):
    """The export command: the objects (all, or those whose names match the pattern) into a
    file by its ending, then read back into the file and compared, and what was read removed
    again. Returns one line."""
    import fnmatch
    ending = os.path.splitext(path)[1].lower()
    if ending not in _EXPORT:
        raise ValueError("can not export {!r}: {:s}".format(ending, " ".join(sorted(_EXPORT))))
    scene = bpy.context.scene
    obs = [ob for ob in scene.objects if ob.type in {'MESH', 'CURVE', 'FONT', 'SURFACE', 'META',
                                                     'EMPTY', 'ARMATURE', 'LIGHT', 'CAMERA'}
           and (pattern is None or fnmatch.fnmatchcase(ob.name, pattern))]
    if pattern is not None:
        # The objects named and what hangs below them.
        obs = list({o for ob in obs for o in [ob] + list(ob.children_recursive)})
    if not any(ob.type == 'MESH' for ob in obs):
        raise ValueError("nothing to export{:s}: no mesh".format(
            "" if pattern is None else " matches " + pattern))
    operator, settings = _EXPORT[ending]
    settings = dict(settings)
    if not modifiers:
        for key in ("apply_modifiers", "use_mesh_modifiers", "export_apply"):
            if key in settings:
                settings[key] = False
    low, high = _asset_box(obs)
    unit = max(1e-6, (high - low).length * 1e-4)
    sent = _asset_counts(obs, unit)
    # Absolute: the USD and Alembic readers of Windows take a relative path from the drive's
    # root (C:\out\table.usdc), not from the working directory.
    full = os.path.abspath(path)
    with ctx(obs):
        _asset_op(operator)(filepath=full, **settings)
    # Read back: what came in is compared and removed, with its data.
    before = set(bpy.data.objects)
    datas = {kind: set(getattr(bpy.data, kind)) for kind in ("meshes", "materials", "images",
                                                            "cameras", "lights", "actions")}
    _object_mode()
    _asset_op(_IMPORT[ending][0])(filepath=full, **_IMPORT[ending][1])
    came = [ob for ob in bpy.data.objects if ob not in before]
    back = _asset_counts(came, unit)
    bpy.data.batch_remove(came)
    for kind, known in datas.items():
        extra = [d for d in getattr(bpy.data, kind) if d not in known and d.users == 0]
        if extra:
            bpy.data.batch_remove(extra)
    facts = "{:s}: {:d} meshes, {:d} points, {:d} materials".format(path, *sent)
    keeps = _KEEPS.get(ending, (True, True, True))
    if all(a == b for a, b, kept in zip(sent, back, keeps) if kept):
        lost = [what for what, kept in zip(("meshes", "points", "materials"), keeps) if not kept]
        return facts + "; read back the same" + (" ({:s} keeps no {:s})".format(
            ending[1:], " or ".join(m for m in lost if m == "materials") or "objects apart")
            if lost else "")
    return facts + "; read back {:d} meshes, {:d} points, {:d} materials: check it".format(*back)


def aif_deliver(path):
    """Pack the files the scene uses into the .blend, make the paths relative, save it: one
    file that opens anywhere. Returns one line with what it holds."""
    import bpy as _bpy
    with contextlib.suppress(RuntimeError):
        _bpy.ops.file.pack_all()
    _bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path), relative_remap=True)
    with contextlib.suppress(RuntimeError):
        _bpy.ops.file.make_paths_relative()
        _bpy.ops.wm.save_mainfile()
    packed = sum(1 for data in list(_bpy.data.images) + list(_bpy.data.fonts) +
                 list(_bpy.data.sounds) if getattr(data, "packed_file", None))
    return "{:s}: {:d} objects, {:d} files packed, {:.1f} MB".format(
        path, len(_bpy.data.objects), packed, os.path.getsize(path) / 1e6)


def _srgb_code(code):
    """The linear value whose sRGB byte is `code`: an object color that comes out of a Standard
    view as exactly that byte."""
    c = code / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def aif_visible(frame=None, width=160):
    """How much of the picture each object covers, by a flat render with one color per object:
    numbers instead of a picture. Objects in front of the camera that cover nothing are hidden
    behind others. Returns one line."""
    import tempfile
    import numpy as np
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    obs = [ob for ob in scene.objects if _has_surface(ob) and not ob.hide_render]
    if not obs:
        return "no objects"
    if len(obs) > 215:
        obs = obs[:215]
    codes = {}
    changes = [(ob, "color", None) for ob in obs]
    for index, ob in enumerate(obs):
        code = (40 + (index % 6) * 40, 40 + (index // 6 % 6) * 40, 40 + (index // 36) * 40)
        codes[code] = ob.name
        changes[index] = (ob, "color", tuple(_srgb_code(c) for c in code) + (1.0,))
    render = scene.render
    shading = scene.display.shading
    changes += [(render, "engine", 'BLENDER_WORKBENCH'), (shading, "light", 'FLAT'),
                (shading, "color_type", 'OBJECT'), (shading, "show_shadows", False),
                (shading, "show_cavity", False), (shading, "show_object_outline", False),
                (shading, "show_specular_highlight", False), (shading, "show_xray", False),
                (render, "film_transparent", True), (scene.display, "render_aa", 'OFF'),
                (scene.view_settings, "view_transform", 'Standard'),
                (scene.view_settings, "look", 'None'), (scene.view_settings, "exposure", 0.0),
                (scene.view_settings, "gamma", 1.0),
                (render, "resolution_percentage",
                 max(1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory, _png(render.image_settings):
        path = os.path.join(directory, "visible.png")
        changes.append((render, "filepath", path))
        now = scene.frame_current
        with _changed(changes):
            image = render.image_settings
            mode = image.color_mode
            image.color_mode = 'RGBA'
            try:
                scene.frame_set(now if frame is None else frame)
                _render_still()
            finally:
                image.color_mode = mode
                scene.frame_set(now)
        pixels = aif_pixels(path)
    total = pixels.shape[0] * pixels.shape[1]
    alpha = pixels[:, :, 3] > 0.5
    rgb = np.round(pixels[:, :, :3][alpha] * 255).astype(int)
    keys = np.array(list(codes), dtype=int)
    counts = {}
    if len(rgb):
        nearest = np.abs(rgb[:, None, :] - keys[None, :, :]).sum(axis=2).argmin(axis=1)
        for index, count in zip(*np.unique(nearest, return_counts=True)):
            counts[codes[tuple(keys[index])]] = int(count)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    camera = scene.camera.evaluated_get(depsgraph)
    hidden = sorted(ob.name for ob in obs if ob.name not in counts and
                    _aif_in_view(scene, camera, ob.evaluated_get(depsgraph)))
    parts = ["{:s} {:s}%".format(name, _num(100.0 * count / total))
             for name, count in sorted(counts.items(), key=lambda item: -item[1])[:8]]
    if len(counts) > 8:
        parts.append("{:d} more".format(len(counts) - 8))
    line = ", ".join(parts) or "nothing"
    line += "; background {:s}%".format(_num(100.0 * (total - int(alpha.sum())) / total))
    if hidden:
        line += "; in view but hidden behind others: " + ", ".join(hidden[:6])
    return line


def _aif_in_view(scene, camera, ob):
    """qc.py's test of the box against the view, when qc.py is loaded."""
    test = globals().get("_in_view")
    return True if test is None else test(scene, camera, ob)


# critique: the composition of a picture judged by rules of thumb, for an agent that cannot
# trust its own eye on a small preview. Each finding is a line: "-" to fix, with the fix, "+"
# holds, "~" a note. The score starts at 10 and loses the weight of each "-".
_CRITIQUE_WEIGHTS = {"small": 2, "cramped": 2, "placement": 1, "headroom": 1, "sky": 1,
                     "tilted": 1, "dark": 2, "bright": 2, "separation": 2, "room": 1,
                     "balance": 1}


def _critique_box(scene, camera, objects):
    """(left, right, bottom, top) on the picture, 0 to 1 and y up, of the objects' boxes, cut
    to the picture; None when nothing of them is in front of the camera and in the picture."""
    from bpy_extras.object_utils import world_to_camera_view
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [world_to_camera_view(scene, camera, shown.matrix_world @ Vector(corner))
              for shown in (ob.evaluated_get(depsgraph) for ob in objects)
              for corner in shown.bound_box]
    points = [p for p in points if p.z > 0]
    if not points:
        return None
    box = (max(0.0, min(p.x for p in points)), min(1.0, max(p.x for p in points)),
           max(0.0, min(p.y for p in points)), min(1.0, max(p.y for p in points)))
    return box if box[1] > box[0] and box[3] > box[2] else None


def _critique_thirds(value):
    """How a position 0 to 1 sits: "center", "third" or None, and the nearest of them."""
    for name, at, room in (("center", 0.5, 0.05), ("third", 1 / 3, 0.06), ("third", 2 / 3, 0.06)):
        if abs(value - at) <= room:
            return name
    return None


def aif_critique(path=None, frame=None, width=320):
    """Judge the composition of the camera's picture at frame: the picture in path, else a
    small render. Returns lines; the first has the score."""
    import os
    import tempfile
    import numpy as np
    scene = bpy.context.scene
    camera = scene.camera
    if camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    now = scene.frame_current
    frame = now if frame is None else int(frame)
    temp = None
    try:
        if frame != now:
            scene.frame_set(frame)
        if path is None:
            temp = os.path.join(tempfile.mkdtemp(prefix="aif-critique-"), "look.png")
            aif_look(temp, width=width, frame=frame)
        px = aif_pixels(os.path.abspath(path or temp))[:, :, :3]
        depsgraph = bpy.context.evaluated_depsgraph_get()
        subjects = _subjects(scene, depsgraph)
        box = _critique_box(scene, camera, subjects) if subjects else None
        # Where the subjects go: their box a few frames on (or back, at the end).
        later = None
        if box and scene.frame_end > scene.frame_start:
            other = frame + 4 if frame + 4 <= scene.frame_end else frame - 4
            if scene.frame_start <= other <= scene.frame_end:
                scene.frame_set(other)
                later = (other, _critique_box(scene, camera, subjects))
                scene.frame_set(frame)
        right = camera.matrix_world.to_3x3().col[0].normalized()
    finally:
        if scene.frame_current != now:
            scene.frame_set(now)
        if temp:
            with contextlib.suppress(OSError):
                os.remove(temp)
                os.rmdir(os.path.dirname(temp))
    height, wide = px.shape[:2]
    luma = px @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    found = []  # (sign, key, text)
    if box is None:
        found.append(("-", "small", "nothing in the picture: no subject in front of the camera; "
                                    "frame() them"))
    else:
        left, right_edge, bottom, top = box
        share = (right_edge - left) * (top - bottom)
        cut = [side for side, edge in (("left", left <= 0.0), ("right", right_edge >= 1.0),
                                       ("bottom", bottom <= 0.0), ("top", top >= 1.0)) if edge]
        if share < 0.04:
            found.append(("-", "small", "the subjects fill {:s}% of the picture: frame() them or "
                          "a longer lens".format(_num(100 * share))))
        elif share > 0.85 or len(cut) >= 2:
            found.append(("-", "cramped", "the subjects fill {:s}%{:s}: frame(margin=0.15)".format(
                _num(100 * share), ", cut at " + " and ".join(cut) if cut else "")))
        else:
            found.append(("+", "size", "the subjects fill {:s}% of the picture{:s}".format(
                _num(100 * share), ", cut at the " + cut[0] if cut else "")))
        cx, cy = (left + right_edge) / 2, (bottom + top) / 2
        x_at, y_at = _critique_thirds(cx), _critique_thirds(cy)
        where = "x {:s}, y {:s}".format(_num(cx), _num(cy))
        if x_at == "center" and y_at in ("center", None) and share < 0.6:
            found.append(("~", "placement", "centered ({:s}): calm and symmetric; on a third "
                          "(x 0.33 or 0.67) it reads livelier".format(where)))
        elif x_at or share >= 0.6:
            found.append(("+", "placement", "the subjects sit {:s}{:s}".format(
                where, " on a third" if x_at == "third" else "")))
        else:
            found.append(("-", "placement", "the subjects sit at {:s}: neither centered nor on a "
                          "third (x 0.33 or 0.67); aim the camera or move them".format(where)))
        if top >= 0.98 and bottom > 0.2:
            found.append(("-", "headroom", "no headroom: the top touches the edge while {:s}% "
                          "below is empty; aim the camera higher".format(_num(100 * bottom))))
        elif 1 - top > 0.5 and cy < 0.35:
            found.append(("-", "sky", "{:s}% of the picture is above the subjects: aim lower or "
                          "frame()".format(_num(100 * (1 - top)))))
        if later and later[1]:
            moved = (later[1][0] + later[1][1]) / 2 - cx
            if later[0] < frame:
                moved = -moved
            ahead = 1 - right_edge if moved > 0 else left
            if abs(moved) > 0.01 and ahead < 0.15:
                found.append(("-", "room", "no room ahead: the subjects move {:s} but {:s}% is "
                              "left in front of them; leave space where they go".format(
                                  "right" if moved > 0 else "left", _num(100 * ahead))))
        # Separation: the subjects against the rest of the picture.
        rows = slice(int((1 - top) * height), max(int((1 - bottom) * height),
                                                  int((1 - top) * height) + 1))
        cols = slice(int(left * wide), max(int(right_edge * wide), int(left * wide) + 1))
        inside = np.zeros(luma.shape, dtype=bool)
        inside[rows, cols] = True
        lit = float(luma[inside].mean())
        if share > 0.5 or lit < 0.1:
            pass  # Most of the picture, or too dark: inside and around say little.
        elif inside.any() and (~inside).any():
            a, b = float(luma[inside].mean()), float(luma[~inside].mean())
            hue = float(np.abs(px[inside].mean(axis=0) - px[~inside].mean(axis=0)).max())
            if abs(a - b) < 0.05 and hue < 0.08:
                found.append(("-", "separation", "the subjects ({:s}) hardly stand out from "
                              "around them ({:s}): a rim light, a darker background or a color "
                              "that differs".format(_num(a), _num(b))))
            else:
                found.append(("+", "separation", "subjects {:s}, around them {:s}".format(
                    _num(a), _num(b))))
    roll = math.degrees(math.asin(max(-1.0, min(1.0, right.z))))
    if 1.0 < abs(roll) < 45.0:
        found.append(("-", "tilted", "the horizon leans {:s} degrees: aim() the camera again "
                      "for a level picture".format(_num(roll))))
    # Exposure is judged on the subjects: a dark background is low key, no fault.
    mean = float(luma.mean())
    white = float((px.min(axis=2) > 0.98).mean())
    lit = lit if box is not None else mean
    if lit < 0.1:
        found.append(("-", "dark", "dark: the subjects {:s}, the picture {:s}; more light on "
                      "them, or exposure()".format(_num(lit), _num(mean))))
    elif white > 0.05 or lit > 0.85:
        found.append(("-", "bright", "bright: {:s}% clipped white, the subjects {:s}; less "
                      "light, or exposure()".format(_num(100 * white), _num(lit))))
    else:
        found.append(("+", "exposure", "subjects {:s}, the picture {:s}, {:s}% clipped".format(
            _num(lit), _num(mean), _num(100 * white))))
        if mean < 0.12:
            found.append(("~", "low key", "low key: a dark picture with lit subjects"))
    # Balance: where the detail is, by clear changes from pixel to pixel (not render noise).
    edges = np.abs(np.diff(luma, axis=1))[:-1, :] + np.abs(np.diff(luma, axis=0))[:, :-1]
    edges = edges * (edges > 0.03)
    if float(edges.sum()) > 0:
        weight_x = float((edges.sum(axis=0) * np.linspace(0, 1, edges.shape[1])).sum() /
                         edges.sum())
        if abs(weight_x - 0.5) > 0.22:
            found.append(("-", "balance", "the detail sits on the {:s} (x {:s}), the other side "
                          "is empty: move the camera or add something there".format(
                              "left" if weight_x < 0.5 else "right", _num(weight_x))))
    score = max(1, 10 - sum(_CRITIQUE_WEIGHTS.get(key, 1) for sign, key, _t in found
                            if sign == "-"))
    fixes = sum(1 for sign, _k, _t in found if sign == "-")
    head = "composition {:d}/10 at frame {:d} ({:d}x{:d}): {:s}".format(
        score, frame, wide, height, "{:d} to fix".format(fixes) if fixes else "nothing to fix")
    order = {"-": 0, "~": 1, "+": 2}
    return [head] + ["{:s} {:s}".format(sign, text)
                     for sign, _k, text in sorted(found, key=lambda f: order[f[0]])]


def aif_imgstats(path):
    """Numbers of a picture instead of looking at it. Returns one line."""
    import numpy as np
    px = aif_pixels(path)
    height, width = px.shape[:2]
    rgb = px[:, :, :3]
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    low, high = np.percentile(luma, [5, 95])
    saturation = (rgb.max(axis=2) - rgb.min(axis=2)).mean()
    return ("{:d}x{:d}: brightness {:s}, contrast {:s}, {:s}% white, {:s}% black, "
            "saturation {:s}".format(width, height, _num(float(luma.mean())),
                                     _num(float(high - low)),
                                     _num(100.0 * float((rgb.min(axis=2) > 0.98).mean())),
                                     _num(100.0 * float((rgb.max(axis=2) < 0.02).mean())),
                                     _num(float(saturation))))


def aif_diff(first, second, out=None):
    """What changed between two pictures of one size: the share of pixels, where, how much;
    out: a picture of the change (red where it changed). Returns one line."""
    import numpy as np
    a, b = aif_pixels(first)[:, :, :3], aif_pixels(second)[:, :, :3]
    if a.shape != b.shape:
        raise ValueError("the pictures differ in size: {:d}x{:d} and {:d}x{:d}".format(
            a.shape[1], a.shape[0], b.shape[1], b.shape[0]))
    change = np.abs(a - b).max(axis=2)
    moved = change > 0.05
    height, width = change.shape
    if out:
        picture = np.repeat(((a + b) / 4)[:, :, :1], 3, axis=2)
        picture[moved] = (1.0, 0.1, 0.1)
        aif_save_image(picture, out)
    if not moved.any():
        return "the same picture ({:d}x{:d})".format(width, height)
    rows, cols = np.nonzero(moved)
    return ("{:s}% of the pixels changed, by {:s} on average, at x {:d}-{:d} y {:d}-{:d} of "
            "{:d}x{:d} (y from the top)".format(
                _num(100.0 * float(moved.mean())), _num(float(change[moved].mean())),
                int(cols.min()), int(cols.max()), int(rows.min()), int(rows.max()), width, height))


def aif_measure(first, second):
    """How two objects stand to each other, by their boxes in the world: per axis the gap or the
    overlap, and the distance of their middles. Returns one line."""
    obs = []
    for name in (first, second):
        ob = bpy.data.objects.get(name)
        if ob is None:
            import difflib
            close = difflib.get_close_matches(name, bpy.data.objects.keys(), 3)
            raise ValueError("no object {:s}{:s}".format(
                name, ", close: " + ", ".join(close) if close else ""))
        obs.append(ob)
    boxes = [_asset_box([ob]) for ob in obs]
    parts = []
    for axis, letter in enumerate("xyz"):
        (low_a, high_a), (low_b, high_b) = [(box[0][axis], box[1][axis]) for box in boxes]
        gap = max(low_b - high_a, low_a - high_b)
        if gap > 1e-6:
            where = ""
            if letter == "z":
                where = " ({:s} above)".format(obs[1].name if low_b > high_a else obs[0].name)
            parts.append("{:s} gap {:s}{:s}".format(letter, _num(gap), where))
        elif gap > -1e-6:
            parts.append("{:s} touching".format(letter))
        else:
            parts.append("{:s} overlap {:s}".format(letter, _num(-gap)))
    middles = [(box[0] + box[1]) / 2 for box in boxes]
    return "{:s} to {:s}: {:s}; middles {:s} apart".format(
        obs[0].name, obs[1].name, ", ".join(parts), _num((middles[1] - middles[0]).length))


def aif_inspect(pattern, limit=8):
    """Facts about the objects whose names match the pattern (* and ? work).

    Returns [found, text]. Without a match the text is one line with names that come close.
    """
    import difflib
    import fnmatch
    import re
    scene = bpy.context.scene
    # The values of animated objects at the current frame, not the last ones keyed.
    scene.frame_set(scene.frame_current)
    names = sorted(ob.name for ob in scene.objects)
    matches = [name for name in names if fnmatch.fnmatchcase(name, pattern)]
    if not matches:
        close = difflib.get_close_matches(re.sub(r"[*?\[\]]", "", pattern), names, 3)
        return [False, "no object {:s}{:s}".format(
            pattern, ", close: " + ", ".join(close) if close else "")]
    lines = []
    for name in matches[:limit]:
        lines += _facts(scene.objects[name])
    if len(matches) > limit:
        lines.append("... and {:d} more".format(len(matches) - limit))
    return [True, "\n".join(lines)]


def aif_render_frame(frame, path):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.filepath = path
    _render_still()


def aif_pixels(path):
    """Image file -> array (height, width, 4), top row first, values as stored (0 to 1)."""
    import numpy as np
    image = bpy.data.images.load(path, check_existing=False)
    try:
        width, height = image.size
        data = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(data)
    finally:
        bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[::-1]


def aif_save_image(pixels, path, quality=85):
    """Array (height, width, 3 or 4), top row first -> JPEG or PNG file, by the file ending."""
    import numpy as np
    height, width = pixels.shape[:2]
    data = np.ones((height, width, 4), dtype=np.float32)
    data[:, :, :pixels.shape[2]] = pixels
    image = bpy.data.images.new("aif_save", width, height)
    try:
        image.pixels.foreach_set(data[::-1].ravel())
        image.file_format = 'PNG' if path.lower().endswith(".png") else 'JPEG'
        image.save(filepath=os.path.abspath(path), quality=quality)
    finally:
        bpy.data.images.remove(image)
    return [width, height]


def _shrink(pixels, width):
    """Nearest-neighbor resize to the given width, good enough for a preview. Never wider: the
    pixels would only repeat, and cost the agent more tokens to read than the picture is worth."""
    import numpy as np
    if width >= pixels.shape[1]:
        return pixels
    height_new = max(1, round(pixels.shape[0] * width / pixels.shape[1]))
    rows = (np.arange(height_new) * pixels.shape[0] / height_new).astype(int)
    cols = (np.arange(width) * pixels.shape[1] / width).astype(int)
    return pixels[rows][:, cols]


def _shader_color(mat):
    """The color of the shader at the material output, when it is a plain value."""
    tree = mat.node_tree
    for node in tree.nodes if tree else ():
        if node.type == 'OUTPUT_MATERIAL' and node.is_active_output and \
                node.inputs["Surface"].is_linked:
            shader = node.inputs["Surface"].links[0].from_node
            for name in ("Base Color", "Color"):
                socket = shader.inputs.get(name)
                if socket is not None and not socket.is_linked:
                    return tuple(socket.default_value)
    return None


def _fast_settings(scene):
    """Workbench in solid colors: the layout, in a fraction of the time of a real render."""
    shading = scene.display.shading
    changes = [(scene.render, "engine", 'BLENDER_WORKBENCH'), (scene.display, "render_aa", 'FXAA'),
               (shading, "light", 'STUDIO'), (shading, "color_type", 'MATERIAL'),
               (shading, "show_shadows", False), (shading, "show_cavity", False)]
    # Workbench shows the display color of a material. The color in its nodes is closer to
    # what the real render shows, where there is one.
    for mat in bpy.data.materials:
        color = _shader_color(mat)
        if color is not None:
            changes.append((mat, "diffuse_color", color))
    return changes + _hulls_hidden(scene)


def _hulls_hidden(scene):
    """Changes that leave the outlines (ink) out: hulls whose material culls back faces, else
    they cover the object. Workbench does not cull by material, nor read the shader that does
    it for Cycles."""
    changes = []
    for ob in scene.objects:
        slots = ob.material_slots
        for mod in ob.modifiers:
            if mod.type == 'SOLIDIFY' and mod.use_flip_normals and mod.show_render and slots:
                hull = slots[min(mod.material_offset, len(slots) - 1)].material
                if hull and hull.use_backface_culling:
                    changes.append((mod, "show_render", False))
    return changes


@contextlib.contextmanager
def _changed(changes):
    """Set (owner, name, value) for a while. Everything is put back, also after an error."""
    before = []
    try:
        for owner, name, value in changes:
            old = getattr(owner, name)
            # Arrays are views of the property, they would change along.
            keep = old is None or isinstance(old, (str, int, float, bpy.types.ID))
            before.append((owner, name, old if keep else tuple(old)))
            setattr(owner, name, value)
        yield
    finally:
        for owner, name, value in reversed(before):
            setattr(owner, name, value)


@contextlib.contextmanager
def _png(image):
    """PNG files for a while, whatever the scene writes otherwise: the commands that read the
    frames (look, video, sheet, check) read PNG only."""
    before = [(name, getattr(image, name)) for name in (
        "media_type", "file_format", "color_mode", "color_depth") if hasattr(image, name)]
    try:
        if hasattr(image, "media_type"):
            image.media_type = 'IMAGE'
        image.file_format = 'PNG'
        yield
    finally:
        # In this order: a file format exists for its media type only.
        for name, value in before:
            with contextlib.suppress(TypeError):
                setattr(image, name, value)


def _crop_settings(scene, name, width):
    """Render settings for a picture of the part of the frame an object fills, with a little
    room around it, at about `width` pixels: a detail without a big picture."""
    from bpy_extras.object_utils import world_to_camera_view
    ob = bpy.data.objects.get(name)
    if ob is None:
        import difflib
        close = difflib.get_close_matches(name, bpy.data.objects.keys(), 3)
        raise ValueError("no object {:s}{:s}".format(
            name, ", close: " + ", ".join(close) if close else ""))
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = ob.evaluated_get(depsgraph)
    points = [world_to_camera_view(scene, scene.camera, shown.matrix_world @ Vector(c))
              for c in shown.bound_box]
    points = [p for p in points if p.z > 0]
    if not points:
        raise ValueError("{:s} is behind the camera".format(name))
    room = 0.05
    x0 = max(0.0, min(p.x for p in points) - room)
    x1 = min(1.0, max(p.x for p in points) + room)
    y0 = max(0.0, min(p.y for p in points) - room)
    y1 = min(1.0, max(p.y for p in points) + room)
    if x1 - x0 < 0.01 or y1 - y0 < 0.01:
        raise ValueError("{:s} is not in the picture: frame() it first".format(name))
    render = scene.render
    percentage = max(1, min(100, math.ceil(100 * width / ((x1 - x0) * render.resolution_x))))
    return [(render, "use_border", True), (render, "use_crop_to_border", True),
            (render, "border_min_x", x0), (render, "border_max_x", x1),
            (render, "border_min_y", y0), (render, "border_max_y", y1),
            (render, "resolution_percentage", percentage)]


def aif_look(path, width=480, frame=None, fast=False, crop=None, views=False, shading=None):
    """Render one frame small, `fast` with Workbench; crop: only the part an object fills, in
    more detail; views: the camera's picture and three sides in one; shading: Workbench shaded
    for a question (_SHADINGS). Returns [width, height] of the picture, which is never wider
    than the render."""
    import tempfile
    if views:
        return aif_look_views(path, width, frame)
    scene = bpy.context.scene
    render = scene.render
    # The file path as it is: aif_render_frame() sets it, it is put back afterwards.
    changes = [(render, "filepath", render.filepath), (render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    frame_before = scene.frame_current
    with tempfile.TemporaryDirectory() as directory:
        png = os.path.join(directory, "look.png")
        try:
            extra = (_shading_settings(scene, shading) if shading else
                     _fast_settings(scene) if fast else []) + (
                _crop_settings(scene, crop, width) if crop else [])
            with _changed(changes + extra), _png(render.image_settings):
                aif_render_frame(frame_before if frame is None else frame, png)
        finally:
            scene.frame_set(frame_before)
        return aif_save_image(_shrink(aif_pixels(png)[:, :, :3], width), path)


_FRAME_FILE = re.compile(r"(-?\d+)\.png", re.IGNORECASE)


def _frames_of_scene(directory):
    """The files of the frames of the scene in the directory, as `render` names them (0001.png),
    in the order of their numbers. Other pictures, and frames past the end that an earlier,
    longer render left, are not part of the animation."""
    scene = bpy.context.scene
    first, last = scene.frame_start, scene.frame_end
    numbered = {}
    for name in os.listdir(directory):
        match = _FRAME_FILE.fullmatch(name)
        if match and first <= int(match.group(1)) <= last:
            numbered[int(match.group(1))] = name
    if not numbered:
        raise RuntimeError("No frames {:d}-{:d} in {:s}".format(first, last, directory))
    return [numbered[number] for number in sorted(numbered)]


def _picture_size(path):
    """(width, height) of a picture, from the head of a PNG file without loading it."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    image = bpy.data.images.load(path, check_existing=False)
    try:
        return tuple(image.size)
    finally:
        bpy.data.images.remove(image)


def aif_sheet(directory, path, count=8, columns=4, width=320, frames=None):
    """Several frames of an animation in one small picture; frames: those, in that order.
    Returns [width, height]."""
    import numpy as np
    names = _frames_of_scene(directory)
    if frames is not None:
        number = {int(_FRAME_FILE.fullmatch(name).group(1)): name for name in names}
        names = [number[frame] for frame in frames if frame in number]
        count = len(names)
    count = max(1, min(count, len(names)))
    columns = max(1, min(columns, count))
    picks = [names[round(i * (len(names) - 1) / max(1, count - 1))] for i in range(count)] \
        if frames is None else names
    paths = [os.path.join(directory, name) for name in picks]
    # No wider than the frames, and all as wide as the narrowest of them.
    width = min([width] + [_picture_size(p)[0] for p in paths])
    cells = [_shrink(aif_pixels(p)[:, :, :3], width) for p in paths]
    height = max(cell.shape[0] for cell in cells)
    rows = math.ceil(count / columns)
    sheet = np.zeros((rows * height, columns * width, 3), dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // columns) * height, (i % columns) * width
        sheet[y:y + cell.shape[0], x:x + width] = cell
    return aif_save_image(sheet, path)


# File formats of a still, by the ending of its name.
_STILL_FORMATS = {".png": 'PNG', ".jpg": 'JPEG', ".jpeg": 'JPEG', ".exr": 'OPEN_EXR',
                  ".webp": 'WEBP', ".tif": 'TIFF', ".tiff": 'TIFF'}


def aif_still(path, frame=None, transparent=False):
    """One frame at the full size of the render into path, the format by its ending: a picture
    to deliver, not to look at. Returns [width, height]."""
    ending = os.path.splitext(path)[1].lower()
    if ending not in _STILL_FORMATS:
        raise ValueError("a still is {:s}, not {!r}".format(
            " ".join(sorted(set(_STILL_FORMATS))), ending or path))
    scene = bpy.context.scene
    render = scene.render
    image = render.image_settings
    changes = []
    if hasattr(image, "media_type"):
        changes.append((image, "media_type", 'IMAGE'))
    changes += [(image, "file_format", _STILL_FORMATS[ending]), (render, "filepath", path),
                (render, "film_transparent", bool(transparent or render.film_transparent))]
    if render.engine == 'BLENDER_WORKBENCH':
        changes += _hulls_hidden(scene)
    now = scene.frame_current
    with _changed(changes):
        # Alpha where the format has it: a transparent PNG with RGB only would be black there.
        if _STILL_FORMATS[ending] in ('PNG', 'OPEN_EXR', 'WEBP', 'TIFF'):
            image.color_mode = 'RGBA' if render.film_transparent else 'RGB'
        else:
            image.color_mode = 'RGB'
        scene.frame_set(now if frame is None else frame)
        try:
            _render_still()
        finally:
            scene.frame_set(now)
    size = render.resolution_percentage / 100
    return [int(render.resolution_x * size), int(render.resolution_y * size)]


def aif_estimate(start=None, end=None, every=1, draft=False):
    """How long render would take: one frame in the middle, at a quarter of the size, timed,
    times 16 for the full size, times the frames. Returns [seconds a frame, frames]."""
    import tempfile
    import time
    scene = bpy.context.scene
    render = scene.render
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end
    frames = len(range(start, end + 1, every))
    with _changed(_draft_changes(scene) if draft else []):
        # The settings of the frames, not of the small one.
        key = _render_key(scene)
        with tempfile.TemporaryDirectory() as directory, _png(render.image_settings), _changed([
                (render, "filepath", os.path.join(directory, "estimate.png")),
                (render, "resolution_percentage", max(1, render.resolution_percentage // 4))]):
            now = scene.frame_current
            scene.frame_set((start + end) // 2)
            try:
                began = time.perf_counter()
                _render_still()
                took = time.perf_counter() - began
            finally:
                scene.frame_set(now)
    # Render time grows with the pixels, a quarter of the size is a 16th of them; a part of the
    # time does not grow (shaders, scene): an upper estimate, which the renders after earlier
    # estimates correct (_render_learned).
    raw = took * 16
    _render_log("estimate", key, raw)
    factor, learned = _render_learned(key[0])
    return [round(raw * factor, 2), frames, learned]


def aif_encode(directory, video, fps=None, quality="high", audio=None):
    """Cut the frames into a video inside Blender, in the size of the frames, with the titles of
    the scene over them (title_card, subtitles, lower_third, credits): .mp4 .mov .mkv H.264,
    .webm VP9 (see-through where the frames are), .gif (no sound, at most 640 wide by
    quality). Needs a Blender with FFmpeg, but for GIF. quality lossless high medium low;
    audio: a sound file underneath."""
    import tempfile
    rates = {"lossless": 'LOSSLESS', "high": 'HIGH', "medium": 'MEDIUM', "low": 'LOW'}
    if quality not in rates:
        raise ValueError("quality is {:s}, not {!r}".format(" ".join(rates), quality))
    ending = os.path.splitext(video)[1].lower()
    gif = ending == ".gif"
    if ending not in (".mp4", ".mov", ".mkv", ".webm", ".gif"):
        raise ValueError("a video is .mp4 .mov .mkv .webm or .gif, not {:s}".format(
            ending or "without an ending"))
    if not gif and not bpy.app.build_options.codec_ffmpeg:
        raise RuntimeError("This Blender was built without FFmpeg: video FILE.gif works without")
    if audio is not None and gif:
        raise ValueError("a GIF has no sound: .mp4 or .webm with --audio")
    if audio is not None and not os.path.isfile(audio):
        raise FileNotFoundError("no sound file {:s}".format(audio))
    if audio is not None and not bpy.app.build_options.audaspace:
        # The bpy module of Blender 4.2 has no sound.
        raise RuntimeError("this Blender has no sound (built without Audaspace): make the video "
                           "without --audio, then ffmpeg -i FILM -i SOUND -c:v copy -shortest OUT")
    source = bpy.context.scene
    names = _frames_of_scene(directory)
    width, height = _picture_size(os.path.join(directory, names[0]))
    if (width % 2 or height % 2) and not gif:
        # H.264 takes no odd size. Said here with the way out, before a scene is made for it.
        raise RuntimeError("frames are {:d}x{:d}, a video needs an even width and height: "
                           "render_setup() rounds them".format(width, height))
    rate = fps or source.render.fps / source.render.fps_base
    scene = bpy.data.scenes.new("Edit")
    try:
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        _set_fps(scene.render, rate)
        scene.frame_start = 1
        scene.frame_end = len(names)
        scene.view_settings.view_transform = 'Standard'
        editor = scene.sequence_editor_create()
        strip = _strips(editor).new_image("Frames", os.path.join(directory, names[0]), 1, 1)
        for name in names[1:]:
            strip.elements.append(name)
        _titles_into(scene, source, height)
        image = scene.render.image_settings
        if gif:
            with tempfile.TemporaryDirectory() as folder:
                if hasattr(image, "media_type"):
                    image.media_type = 'IMAGE'
                image.file_format = 'PNG'
                image.color_mode = 'RGB'
                scene.render.filepath = os.path.join(folder, "####")
                bpy.ops.render.render(animation=True, scene=scene.name)
                import numpy as np
                wide = min(width, _GIF_WIDTH[quality])
                frames = [np.clip(_shrink(aif_pixels(os.path.join(folder, name))[:, :, :3],
                                          wide) * 255 + 0.5, 0, 255).astype(np.uint8)
                          for name in sorted(os.listdir(folder)) if name.endswith(".png")]
            _gif_write(video, frames, rate)
            return len(names)
        _video_format(scene, video, rates[quality],
                      ending == ".webm" and _frames_alpha(os.path.join(directory, names[0])))
        if audio is not None:
            _strips(editor).new_sound("Sound", audio, 2, 1)
            scene.render.ffmpeg.audio_codec = 'AAC' if ending != ".webm" else 'OPUS'
        scene.render.filepath = video
        bpy.ops.render.render(animation=True, scene=scene.name)
    finally:
        bpy.data.scenes.remove(scene)
    return len(names)
