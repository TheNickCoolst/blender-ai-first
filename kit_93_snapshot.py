"""kit_93_snapshot.py (kit part, loaded with the other kit_*.py parts).

snapshot: the whole scene as deterministic text for git, and loading it back (idea 210).
"""

_SNAPSHOT_FORMAT = "blender-ai-first snapshot 2"
# The formats `snapshot --load` reads: 1 (no UVs, curves, animation, modifier parameters)
# and 2 (this writer).
_SNAPSHOT_FORMATS = ("blender-ai-first snapshot 1", "blender-ai-first snapshot 2")
# What a snapshot entry keeps of an object, by its type; other types are listed as empty.
_SNAPSHOT_DATA_TYPES = ("MESH", "LIGHT", "CAMERA", "CURVE", "FONT", "ARMATURE")
# Modifier fields that are kept, and the parameters format 2 keeps of the common modifiers.
_SNAPSHOT_MODIFIER_KEYS = ("name", "type", "show_render", "show_viewport")
_SNAPSHOT_MODIFIER_PROPS = {
    "SUBSURF": ("levels", "render_levels", "subdivision_type", "quality", "uv_smooth",
                "boundary_smooth", "use_creases", "use_custom_normals"),
    "BEVEL": ("width", "segments", "profile", "limit_method", "affect", "offset_type",
              "use_clamp_overlap", "angle_limit", "miter_outer", "miter_inner", "spread",
              "loop_slide", "harden_normals"),
    "MIRROR": ("use_axis", "use_bisect_axis", "use_bisect_flip_axis", "use_mirror_merge",
               "merge_threshold", "mirror_object", "use_clip", "use_bisect_edges"),
    "ARRAY": ("count", "use_relative_offset", "relative_offset_displace",
              "use_constant_offset", "constant_offset_displace", "use_object_offset",
              "offset_object", "fit_type", "curve", "fit_length"),
    "SOLIDIFY": ("thickness", "offset", "use_rim", "use_rim_only", "use_even_offset",
                 "use_quality_normals", "material_offset", "material_offset_rim",
                 "use_flat_faces", "thickness_clamp"),
    "WELD": ("merge_threshold", "mode"),
    "TRIANGULATE": ("quad_method", "ngon_method", "min_vertices", "keep_custom_normals"),
    "ARMATURE": ("object", "use_vertex_groups", "use_bone_envelopes",
                 "use_deform_preserve_volume", "use_multi_modifier", "vertex_group",
                 "invert_vertex_group"),
}
# Modifier parameters that point to an object, by that object's name in the snapshot.
_SNAPSHOT_MODIFIER_OBJECTS = ("mirror_object", "offset_object", "curve", "object")
# Extra fields of an armature bone kept beside head, tail, roll, parent and the two
# use_connect/use_deform flags.
_SNAPSHOT_BONE_KEYS = ("use_inherit_rotation", "use_local_location", "use_envelope_multiply",
                       "envelope_distance", "envelope_weight", "head_radius", "tail_radius")
# Pose bone constraint fields that are kept (the basics around the target).
_SNAPSHOT_CONSTRAINT_KEYS = ("name", "type", "influence", "mute", "target", "subtarget",
                             "owner_space", "target_space")
# Fields of curve data that are kept.
_SNAPSHOT_CURVE_KEYS = ("dimensions", "resolution_u", "render_resolution_u", "bevel_depth",
                        "bevel_resolution", "bevel_mode", "extrude", "offset", "fill_mode",
                        "use_fill_caps", "use_path", "bevel_factor_start", "bevel_factor_end")
# Fields of a text object's data (TextCurve) that are kept; the body is its own string.
_SNAPSHOT_TEXT_KEYS = ("size", "extrude", "align_x", "align_y", "space_character",
                       "space_word", "space_line", "offset", "bevel_depth", "bevel_resolution",
                       "bevel_mode", "resolution_u", "shear", "use_fill_caps", "use_path",
                       "small_caps_scale", "fill_mode")
# Material node types that are shown in a snapshot as a fact of the file.
_SNAPSHOT_LIGHT_KEYS = ("energy", "color", "use_shadow", "angle", "shadow_soft_size",
                        "spot_size", "spot_blend", "shape", "size", "size_y")
_SNAPSHOT_CAMERA_KEYS = ("type", "lens", "sensor_width", "sensor_height", "sensor_fit",
                         "ortho_scale", "clip_start", "clip_end", "shift_x", "shift_y")


def _snap_round(value, digits=6):
    """A float for the text: rounded, -0.0 as 0.0."""
    number = round(float(value), digits)
    return 0.0 if number == 0.0 else number


def _snap_vec(values, digits=6):
    return [_snap_round(value, digits) for value in values]


def _snap_color(color):
    values = [float(value) for value in color]
    while len(values) < 4:
        values.append(1.0)
    return _snap_vec(values[:4])


def _snap_write(value, level=0):
    """Canonical JSON text: object keys sorted, lists of plain values on one line, other lists
    one item a line. The same values give the same bytes on every machine."""
    import json
    pad = "  " * level
    if isinstance(value, dict):
        if not value:
            return "{}"
        keys = sorted(value)
        lines = ["{"]
        for index, key in enumerate(keys):
            lines.append("{:s}  {:s}: {:s}{:s}".format(
                pad, json.dumps(str(key), ensure_ascii=False),
                _snap_write(value[key], level + 1),
                "," if index + 1 < len(keys) else ""))
        lines.append(pad + "}")
        return "\n".join(lines)
    if isinstance(value, list):
        if not value:
            return "[]"
        if all(not isinstance(item, (dict, list)) for item in value):
            return "[" + ", ".join(_snap_scalar(item) for item in value) + "]"
        lines = ["["]
        for index, item in enumerate(value):
            lines.append("{:s}  {:s}{:s}".format(
                pad, _snap_write(item, level + 1),
                "," if index + 1 < len(value) else ""))
        lines.append(pad + "]")
        return "\n".join(lines)
    return _snap_scalar(value)


def _snap_scalar(value):
    import json
    if value is None or isinstance(value, (bool, int, float, str)):
        return json.dumps(value, ensure_ascii=False)
    raise TypeError("not a snapshot value: {!r}".format(value))


def _snap_material(mat):
    """A material for the text: its shader and its numbers, its linked inputs, node types and
    images. The node graph itself is only summarised (the nodes and links as facts)."""
    import os
    tree = mat.node_tree if bpy.app.version >= (5, 0, 0) or mat.use_nodes else None
    nodes = sorted({node.type for node in tree.nodes}) if tree else []
    images = sorted({(os.path.basename(node.image.filepath) or node.image.name)
                     if node.image is not None else ""
                     for node in tree.nodes if node.type == 'TEX_IMAGE'}) if tree else []
    principled = next((node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED'),
                      None) if tree else None
    emission = next((node for node in tree.nodes if node.type == 'EMISSION'),
                    None) if tree else None
    info = {"nodes": nodes, "images": images}
    if principled is not None:
        def number(name, default=0.0):
            socket = principled.inputs.get(name)
            return _snap_round(socket.default_value) if socket is not None else default
        base = principled.inputs.get("Base Color")
        glow = principled.inputs.get("Emission Color")
        info.update({
            "shader": "principled",
            "color": _snap_color(base.default_value if base is not None else mat.diffuse_color),
            "roughness": number("Roughness", 0.5),
            "metallic": number("Metallic", 0.0),
            "alpha": number("Alpha", 1.0),
            "emission": number("Emission Strength", 0.0),
            "emission_color": _snap_color(glow.default_value if glow is not None
                                          else (0.0, 0.0, 0.0, 1.0)),
            "linked": sorted(socket.name for socket in principled.inputs if socket.is_linked),
        })
        return info
    if emission is not None:
        info.update({
            "shader": "emission",
            "color": _snap_color(emission.inputs["Color"].default_value),
            "strength": _snap_round(emission.inputs["Strength"].default_value),
        })
        return info
    info.update({"shader": "other", "color": _snap_color(mat.diffuse_color)})
    return info


def _snap_mesh(mesh, geometry):
    """A mesh for the text: materials, counts, hashes of its shape and UV maps, and with
    geometry every vertex, face and UV coordinate one a line."""
    import hashlib
    import json
    coords = [0.0] * (len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", coords)
    rounded = [_snap_vec(coords[at:at + 3]) for at in range(0, len(coords), 3)]
    # Canonical order, not the mesh's own: the same shape made in another order, or by
    # another version, gives the same list. Vertices by place, faces by their vertex numbers
    # (each turned to start at its lowest, the winding stays).
    order = sorted(range(len(rounded)), key=lambda at: (rounded[at][0], rounded[at][1],
                                                       rounded[at][2], at))
    remap = {old: new for new, old in enumerate(order)}
    vertices = [rounded[old] for old in order]
    shape_keys = _snap_shape_keys(mesh, order, geometry)
    layers = []
    if len(mesh.uv_layers):
        active = getattr(getattr(mesh.uv_layers, "active", None), "name", None)
        active_render = getattr(getattr(mesh.uv_layers, "active_render", None), "name", None)
        for layer in sorted(list(mesh.uv_layers), key=lambda item: item.name):
            flat = [0.0] * (len(mesh.loops) * 2)
            layer.data.foreach_get("uv", flat)
            layers.append((layer, flat, layer.name == active,
                           layer.name == active_render))
    records = []
    for poly in mesh.polygons:
        corners = [remap[index] for index in poly.vertices]
        start = 0
        if corners:
            start = corners.index(min(corners))
            corners = corners[start:] + corners[:start]
        loops = list(range(poly.loop_start, poly.loop_start + poly.loop_total))
        if start and loops:
            loops = loops[start:] + loops[:start]
        uvs = tuple(tuple((_snap_round(flat[at * 2]), _snap_round(flat[at * 2 + 1]))
                          for at in loops) for _layer, flat, _a, _r in layers)
        records.append((tuple(corners), int(poly.material_index),
                        bool(poly.use_smooth), uvs))
    records.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    faces = [list(item[0]) for item in records]
    indices = [item[1] for item in records]
    smooth = [item[2] for item in records]
    digest = hashlib.sha256(json.dumps(
        {"vertices": vertices, "faces": faces, "material_indices": indices, "smooth": smooth},
        sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    uv_info = {}
    for position, (layer, _flat, active, active_render) in enumerate(layers):
        rows = [[list(uv) for uv in item[3][position]] for item in records]
        uv_digest = hashlib.sha256(json.dumps(
            rows, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        entry = {"active": bool(active), "active_render": bool(active_render),
                 "uv_sha256": uv_digest}
        if geometry:
            entry["uvs"] = rows
        uv_info[layer.name] = entry
    info = {
        "materials": [mat.name if mat is not None else None for mat in mesh.materials],
        "vertex_count": len(vertices),
        "face_count": len(faces),
        "geometry_sha256": digest,
        "material_indices": indices if any(indices) else [],
        "smooth": smooth if any(smooth) else [],
        "uv_layers": uv_info,
    }
    if shape_keys is not None:
        info["shape_keys"] = shape_keys
    if geometry:
        info["vertices"] = vertices
        info["faces"] = faces
    return info


def _snap_shape_keys(mesh, order, geometry):
    """mesh.shape_keys: reference block, relative keys with value, slider range, vertex
    group, relative key, interpolation and vertex deltas (canonical vertex order), plus the
    keyframe animation of key_blocks[...].value."""
    import hashlib
    import json
    keys = mesh.shape_keys
    if keys is None or not len(keys.key_blocks):
        return None
    reference = keys.reference_key if keys.reference_key is not None else keys.key_blocks[0]

    def coords(block):
        flat = [0.0] * (len(mesh.vertices) * 3)
        block.data.foreach_get("co", flat)
        return [flat[at:at + 3] for at in range(0, len(flat), 3)]

    base = coords(reference)
    blocks = {}
    for block in sorted(keys.key_blocks, key=lambda item: item.name):
        entry = {
            "value": _snap_round(block.value),
            "slider_min": _snap_round(getattr(block, "slider_min", 0.0)),
            "slider_max": _snap_round(getattr(block, "slider_max", 1.0)),
            "vertex_group": str(getattr(block, "vertex_group", "") or ""),
            "relative_key": (block.relative_key.name
                             if getattr(block, "relative_key", None) is not None else None),
            "mute": bool(getattr(block, "mute", False)),
        }
        if hasattr(block, "interpolation"):
            entry["interpolation"] = block.interpolation
        if block.name != reference.name:
            points = coords(block)
            deltas = [[_snap_round(points[old][0] - base[old][0]),
                       _snap_round(points[old][1] - base[old][1]),
                       _snap_round(points[old][2] - base[old][2])] for old in order]
            entry["delta_sha256"] = hashlib.sha256(json.dumps(
                deltas, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
            if geometry:
                entry["deltas"] = deltas
        blocks[block.name] = entry
    info = {"reference": reference.name,
            "use_relative": bool(getattr(keys, "use_relative", True)),
            "keys": blocks}
    animation = _snap_curves(keys)
    if animation:
        info["animation"] = animation
    return info


def _snap_font(data):
    """TextCurve for the text: its body, shape settings and materials."""
    info = {"body": str(data.body),
            "materials": [mat.name if mat is not None else None for mat in data.materials]}
    for key in _SNAPSHOT_TEXT_KEYS:
        if not hasattr(data, key):
            continue
        value = getattr(data, key)
        if isinstance(value, bool):
            info[key] = bool(value)
        elif isinstance(value, int):
            info[key] = int(value)
        elif isinstance(value, float):
            info[key] = _snap_round(value)
        elif isinstance(value, str):
            info[key] = value
    return info


def _snap_modifier(mod):
    """A modifier for the text: name, type, show flags and the parameters of the common types
    (object pointers by name)."""
    info = {"name": mod.name, "type": mod.type,
            "show_render": bool(mod.show_render),
            "show_viewport": bool(mod.show_viewport)}
    params = {}
    properties = mod.bl_rna.properties
    for key in _SNAPSHOT_MODIFIER_PROPS.get(mod.type, ()):
        prop = properties.get(key)
        if prop is None:
            continue
        value = getattr(mod, key, None)
        if prop.type == 'POINTER':
            params[key] = value.name if value is not None and \
                getattr(value, "name", None) else None
        elif getattr(prop, "is_array", False):
            if prop.type == 'BOOLEAN':
                params[key] = [bool(item) for item in value]
            elif prop.type == 'INT':
                params[key] = [int(item) for item in value]
            else:
                params[key] = _snap_vec(value)
        elif prop.type == 'BOOLEAN':
            params[key] = bool(value)
        elif prop.type == 'INT':
            params[key] = int(value)
        elif prop.type == 'FLOAT':
            params[key] = _snap_round(value)
        elif isinstance(value, str):
            params[key] = value
    info["params"] = params
    return info


def _snap_point(point):
    """A keyframe: frame, value, interpolation and its handles (what a curve stores)."""
    info = {"frame": _snap_round(point.co.x, 4), "value": _snap_round(point.co.y),
            "interpolation": point.interpolation, "easing": point.easing}
    for key in ("handle_left_type", "handle_right_type"):
        if hasattr(point, key):
            info[key] = getattr(point, key)
    for key in ("handle_left", "handle_right"):
        if hasattr(point, key):
            info[key] = _snap_vec(getattr(point, key))
    for key in ("type", "amplitude", "back", "period"):
        if hasattr(point, key):
            value = getattr(point, key)
            info[key] = value if isinstance(value, str) else _snap_round(value)
    return info


def _snap_curves(owner):
    """The keyframe animation of an ID (object, light, camera, curve data) as curves sorted
    by path and index."""
    curves = []
    try:
        found = list(_fcurves(owner)) if getattr(owner, "animation_data", None) else []
    except (AttributeError, TypeError):
        found = []
    for curve in found:
        keys = [_snap_point(point) for point in curve.keyframe_points]
        if not keys:
            continue
        keys.sort(key=lambda item: item["frame"])
        curves.append({"path": curve.data_path, "index": int(curve.array_index),
                       "extrapolation": curve.extrapolation, "keys": keys})
    curves.sort(key=lambda item: (item["path"], item["index"]))
    return curves


def _snap_spline(spline):
    """A spline for the text; a cyclic one starts at its first point by coordinates."""
    kind = spline.type
    info = {"type": kind, "use_cyclic_u": bool(getattr(spline, "use_cyclic_u", False)),
            "resolution_u": int(getattr(spline, "resolution_u", 12)),
            "material_index": int(getattr(spline, "material_index", 0))}
    if kind == 'NURBS':
        # Only NURBS uses these; on a Bezier, setting order_u clamps it to the point count.
        info["order_u"] = int(getattr(spline, "order_u", 4))
        info["use_endpoint_u"] = bool(getattr(spline, "use_endpoint_u", True))
    if kind == 'BEZIER':
        points = []
        for point in spline.bezier_points:
            points.append({"co": _snap_vec(point.co),
                           "handle_left": _snap_vec(point.handle_left),
                           "handle_right": _snap_vec(point.handle_right),
                           "handle_left_type": point.handle_left_type,
                           "handle_right_type": point.handle_right_type,
                           "tilt": _snap_round(getattr(point, "tilt", 0.0)),
                           "radius": _snap_round(getattr(point, "radius", 1.0))})
        if info["use_cyclic_u"] and points:
            start = min(range(len(points)), key=lambda at: (
                points[at]["co"], points[at]["handle_left"], points[at]["handle_right"], at))
            points = points[start:] + points[:start]
        info["points"] = points
    else:
        points = []
        for point in spline.points:
            co = list(point.co)
            while len(co) < 4:
                co.append(1.0)
            points.append({"co": _snap_vec(co[:4]),
                           "tilt": _snap_round(getattr(point, "tilt", 0.0)),
                           "radius": _snap_round(getattr(point, "radius", 1.0)),
                           "weight": _snap_round(getattr(point, "weight", 1.0))})
        if info["use_cyclic_u"] and points:
            start = min(range(len(points)), key=lambda at: (points[at]["co"], at))
            points = points[start:] + points[:start]
        info["points"] = points
    return info


def _snap_curve(data):
    """Curve data for the text: shape settings, materials and its splines."""
    info = {"materials": [mat.name if mat is not None else None for mat in data.materials]}
    for key in _SNAPSHOT_CURVE_KEYS:
        if not hasattr(data, key):
            continue
        value = getattr(data, key)
        if isinstance(value, bool):
            info[key] = bool(value)
        elif isinstance(value, int):
            info[key] = int(value)
        elif isinstance(value, float):
            info[key] = _snap_round(value)
        elif isinstance(value, str):
            info[key] = value
    splines = [_snap_spline(spline) for spline in data.splines]
    splines.sort(key=lambda item: (item["type"], item["use_cyclic_u"], item["material_index"],
                                   [(point["co"], point.get("handle_left"),
                                     point.get("handle_right")) for point in item["points"]]))
    info["splines"] = splines
    return info


def _snap_light(data):
    info = {"type": data.type}
    for key in _SNAPSHOT_LIGHT_KEYS:
        if key == "type" or key == "color" or not hasattr(data, key):
            continue
        value = getattr(data, key)
        if key in ("angle", "shadow_soft_size", "spot_size", "spot_blend", "size", "size_y"):
            info[key] = _snap_round(value)
        elif key == "energy":
            info[key] = _snap_round(value, 4)
        else:
            info[key] = value if isinstance(value, str) else bool(value)
    info["color"] = _snap_vec(data.color[:3])
    return info


def _snap_camera(data):
    info = {}
    for key in _SNAPSHOT_CAMERA_KEYS:
        value = getattr(data, key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            info[key] = _snap_round(value)
        else:
            info[key] = value
    return info


def _snap_armature(data):
    """Armature data: its bones sorted by name with rest head, tail, roll, parent and flags."""
    bones = {}
    for bone in sorted(data.bones, key=lambda item: item.name):
        roll = 0.0
        if hasattr(bpy.types.Bone, "AxisRollFromMatrix"):
            try:
                roll = float(bpy.types.Bone.AxisRollFromMatrix(
                    bone.matrix_local.to_3x3())[1])
            except (AttributeError, TypeError, ValueError):
                roll = 0.0
        entry = {
            "head": _snap_vec(bone.head_local),
            "tail": _snap_vec(bone.tail_local),
            "roll": _snap_round(roll),
            "parent": bone.parent.name if bone.parent is not None else None,
            "use_connect": bool(getattr(bone, "use_connect", False)),
            "use_deform": bool(getattr(bone, "use_deform", True)),
        }
        for key in _SNAPSHOT_BONE_KEYS:
            if not hasattr(bone, key):
                continue
            value = getattr(bone, key)
            entry[key] = bool(value) if isinstance(value, bool) else _snap_round(value)
        if hasattr(bone, "inherit_scale"):
            entry["inherit_scale"] = str(bone.inherit_scale)
        bones[bone.name] = entry
    return {"bones": bones}


def _snap_pose(ob):
    """Pose bones that differ from rest or carry constraints, with their transforms and basic
    constraint fields; animations on pose.bones[...] go through the object's animation."""
    if ob.pose is None:
        return None
    posed = {}
    for pb in sorted(ob.pose.bones, key=lambda item: item.name):
        entry = {}
        location = _snap_vec(pb.location)
        if location != [0.0, 0.0, 0.0]:
            entry["location"] = location
        if pb.rotation_mode != 'QUATERNION':
            entry["rotation_mode"] = str(pb.rotation_mode)
        quaternion = _snap_vec(pb.rotation_quaternion)
        if quaternion != [1.0, 0.0, 0.0, 0.0]:
            entry["rotation_quaternion"] = quaternion
        euler = _snap_vec(pb.rotation_euler)
        if euler != [0.0, 0.0, 0.0]:
            entry["rotation_euler"] = euler
        axis_angle = _snap_vec(pb.rotation_axis_angle)
        if axis_angle != [0.0, 0.0, 1.0, 0.0]:
            entry["rotation_axis_angle"] = axis_angle
        scale = _snap_vec(pb.scale)
        if scale != [1.0, 1.0, 1.0]:
            entry["scale"] = scale
        constraints = []
        for con in pb.constraints:
            item = {}
            for key in _SNAPSHOT_CONSTRAINT_KEYS:
                if key == "type":
                    item[key] = str(con.type)
                    continue
                if not hasattr(con, key):
                    continue
                value = getattr(con, key)
                if key == "target":
                    item[key] = value.name if value is not None else None
                elif key == "influence":
                    item[key] = _snap_round(value)
                elif key == "mute":
                    item[key] = bool(value)
                elif isinstance(value, str):
                    item[key] = value
            constraints.append(item)
        if constraints:
            entry["constraints"] = constraints
        if entry:
            posed[pb.name] = entry
    return posed


def _snap_vertex_groups(ob, geometry):
    """The object's vertex groups with their weights per vertex in canonical mesh vertex order.
    with_geometry=False keeps the groups and a weights_sha256 only."""
    import hashlib
    import json
    if ob.type != 'MESH' or ob.data is None or not len(ob.vertex_groups):
        return None
    mesh = ob.data
    coords = [0.0] * (len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", coords)
    rounded = [_snap_vec(coords[at:at + 3]) for at in range(0, len(coords), 3)]
    order = sorted(range(len(rounded)), key=lambda at: (rounded[at][0], rounded[at][1],
                                                       rounded[at][2], at))
    canonical = {old: new for new, old in enumerate(order)}
    groups = {}
    for vg in sorted(ob.vertex_groups, key=lambda item: item.name):
        weights = []
        for old in order:
            for membership in mesh.vertices[old].groups:
                if membership.group == vg.index:
                    weights.append([canonical[old], _snap_round(membership.weight)])
        entry = {"weights_sha256": hashlib.sha256(json.dumps(
            weights, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()}
        if geometry:
            entry["weights"] = weights
        groups[vg.name] = entry
    return groups


def _snap_object(ob, master=None, geometry=True):
    info = {
        "type": ob.type,
        "data": ob.data.name if ob.type in _SNAPSHOT_DATA_TYPES and ob.data is not None
        else None,
        "location": _snap_vec(ob.location),
        "rotation_mode": ob.rotation_mode,
        "scale": _snap_vec(ob.scale),
        "parent": ob.parent.name if ob.parent is not None else None,
        "parent_inverse": ([_snap_vec(row) for row in ob.matrix_parent_inverse]
                           if ob.parent is not None else None),
        # The scene's master collection is where an object without a collection sits.
        "collections": sorted(coll.name for coll in ob.users_collection
                              if coll is not master),
        "hide_render": bool(ob.hide_render),
        "hide_viewport": bool(ob.hide_viewport),
        "modifiers": [_snap_modifier(mod) for mod in ob.modifiers],
    }
    if ob.rotation_mode == 'QUATERNION':
        info["rotation_quaternion"] = _snap_vec(ob.rotation_quaternion)
    else:
        # Four decimals: a float32 turn of 30 degrees is 30.000001, a tenth of a degree is
        # plenty in a diff.
        info["rotation"] = _snap_vec(
            (math.degrees(angle) for angle in ob.rotation_euler), 4)
    if ob.type == 'MESH':
        groups = _snap_vertex_groups(ob, geometry)
        if groups is not None:
            info["vertex_groups"] = groups
    if ob.type == 'ARMATURE':
        pose = _snap_pose(ob)
        if pose:
            info["pose"] = pose
    return info


def _snap_world(scene):
    world = scene.world
    if world is None:
        return None
    tree = world.node_tree if bpy.app.version >= (5, 0, 0) or world.use_nodes else None
    background = next((node for node in tree.nodes if node.type == 'BACKGROUND'),
                      None) if tree else None
    if background is not None:
        return {"color": _snap_color(background.inputs["Color"].default_value),
                "strength": _snap_round(background.inputs["Strength"].default_value)}
    return {"color": _snap_vec((*world.color, 1.0)), "strength": 1.0}


def _snap_scene(scene):
    render = scene.render
    scene_info = {
        "frames": [int(scene.frame_start), int(scene.frame_end)],
        "current": int(scene.frame_current),
        "fps": _snap_round(render.fps / render.fps_base, 3),
        "camera": scene.camera.name if scene.camera is not None else None,
    }
    render_info = {
        "engine": render.engine,
        "resolution": [int(render.resolution_x), int(render.resolution_y)],
        "percentage": int(render.resolution_percentage),
        "film_transparent": bool(render.film_transparent),
        "view": {
            "transform": scene.view_settings.view_transform,
            "look": scene.view_settings.look,
            "exposure": _snap_round(scene.view_settings.exposure),
            "gamma": _snap_round(scene.view_settings.gamma),
        },
    }
    return scene_info, render_info


def _scene_snapshot_data(with_geometry=True):
    """The snapshot of the scene as plain data: sorted by name in every section."""
    scene = bpy.context.scene
    objs = sorted(scene.objects, key=lambda ob: ob.name)
    mesh_names = sorted({ob.data.name for ob in objs
                         if ob.type == 'MESH' and ob.data is not None})
    light_names = sorted({ob.data.name for ob in objs
                          if ob.type == 'LIGHT' and ob.data is not None})
    camera_names = sorted({ob.data.name for ob in objs
                           if ob.type == 'CAMERA' and ob.data is not None})
    curve_names = sorted({ob.data.name for ob in objs
                          if ob.type == 'CURVE' and ob.data is not None})
    font_names = sorted({ob.data.name for ob in objs
                         if ob.type == 'FONT' and ob.data is not None})
    armature_names = sorted({ob.data.name for ob in objs
                             if ob.type == 'ARMATURE' and ob.data is not None})
    meshes = {name: _snap_mesh(bpy.data.meshes[name], with_geometry) for name in mesh_names}
    lights = {name: _snap_light(bpy.data.lights[name]) for name in light_names}
    cameras = {name: _snap_camera(bpy.data.cameras[name]) for name in camera_names}
    curves = {name: _snap_curve(bpy.data.curves[name]) for name in curve_names}
    fonts = {name: _snap_font(bpy.data.curves[name]) for name in font_names}
    armatures = {name: _snap_armature(bpy.data.armatures[name]) for name in armature_names}
    material_names = set()
    for name in mesh_names:
        material_names.update(mat.name for mat in bpy.data.meshes[name].materials
                              if mat is not None)
    for name in curve_names + font_names:
        material_names.update(mat.name for mat in bpy.data.curves[name].materials
                              if mat is not None)
    for ob in objs:
        if ob.type != 'MESH':
            material_names.update(slot.material.name for slot in ob.material_slots
                                  if slot.material is not None)
    materials = {name: _snap_material(bpy.data.materials[name])
                 for name in sorted(material_names)}
    scene_info, render_info = _snap_scene(scene)
    objects = {}
    for ob in objs:
        info = _snap_object(ob, scene.collection, with_geometry)
        animation = _snap_curves(ob)
        if animation:
            info["animation"] = animation
        if ob.data is not None:
            data_animation = _snap_curves(ob.data)
            if data_animation:
                info["data_animation"] = data_animation
        objects[ob.name] = info
    data = {
        "format": _SNAPSHOT_FORMAT,
        "scene": scene_info,
        "render": render_info,
        "world": _snap_world(scene),
        "materials": materials,
        "meshes": meshes,
        "lights": lights,
        "cameras": cameras,
        "curves": curves,
        "objects": objects,
    }
    # Only present when the scene has them; older format 2 snapshots stay byte-identical.
    if fonts:
        data["fonts"] = fonts
    if armatures:
        data["armatures"] = armatures
    return data


def scene_snapshot(with_geometry=True):
    """The whole scene as deterministic text for git, format 2: the render and scene settings,
    world, materials, meshes, lights, cameras, curves, text and objects, sorted by name.
    Every transform, mesh vertex, face, UV map, shape key and vertex group weight, material
    number, light and camera setting, curve spline, text body and settings, armature bone,
    pose and keyframe is in it; the same scene gives the same bytes. with_geometry=False
    leaves mesh vertices, faces, UV coordinates, shape key deltas and vertex group weights
    out (their counts and hashes stay), for a short file. A snapshot load reads format 1
    and 2:
    - format 2 adds UV maps (layers with coordinates, active flags), curve data and splines
      (POLY, NURBS, BEZIER with handles), keyframe animation of objects, their data and
      pose bones (curves of the actions, keys with interpolation and handles), the
      parameters of the common modifiers (Subsurf, Bevel, Mirror, Array, Solidify, Weld,
      Triangulate, Armature; object pointers like mirror_object and armature object by
      name), shape keys of meshes (reference block, relative keys with value, slider range,
      vertex group, relative key and vertex deltas, plus keyframe animation of
      key_blocks[...].value), text objects (TextCurve body, size, extrude, alignment,
      spacing, bevel and other shape fields, materials), armature data (bones sorted by
      name with head, tail, roll, parent chain and flags) and objects of type ARMATURE
      (pose bone transforms and rotation modes, basic pose bone constraints: name, type,
      influence, mute, target object, subtarget and spaces; mesh objects keep their vertex
      groups and weights in canonical vertex order).
    - format 1 snapshots load as before (without those parts). Older format 2 snapshots
      also load: "fonts", "armatures", each mesh's "shape_keys" and each object's
      "vertex_groups"/"pose" are optional.
    Not in either: node graphs beyond Principled/Emission (only nodes/images/linked are
    listed), UV maps other than the mesh's own, material/node/socket animation, custom
    font datablocks (text loads with the default font), drivers, constraint settings
    beyond the basic fields named above, and modifiers of other types than the ones named
    (type and show flags are kept)."""
    return _snap_write(_scene_snapshot_data(with_geometry)) + "\n"


def aif_scene_snapshot(path, geometry=True):
    """snapshot FILE: write scene_snapshot(geometry) to path, a line on what it holds."""
    data = _scene_snapshot_data(geometry)
    text = _snap_write(data) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return "{:d} objects, {:d} meshes, {:d} materials, {:d} bytes".format(
        len(data["objects"]), len(data["meshes"]), len(data["materials"]),
        len(text.encode("utf-8")))


def _snap_make_material(name, info):
    """A material from its snapshot entry: Emission or Principled with those numbers."""
    mat, tree = material(name)
    color = info.get("color") or [0.8, 0.8, 0.8, 1.0]
    if info.get("shader") == "emission":
        node = tree.nodes.new("ShaderNodeEmission")
        node.inputs["Color"].default_value = tuple(color)
        node.inputs["Strength"].default_value = float(info.get("strength", 1.0))
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(node.outputs[0], output.inputs[0])
        mat.diffuse_color = tuple(color)
        return mat
    node = tree.nodes.new("ShaderNodeBsdfPrincipled")
    node.inputs["Base Color"].default_value = tuple(color)
    node.inputs["Roughness"].default_value = float(info.get("roughness", 0.5))
    node.inputs["Metallic"].default_value = float(info.get("metallic", 0.0))
    if "Alpha" in node.inputs:
        node.inputs["Alpha"].default_value = float(info.get("alpha", 1.0))
    if "Emission Color" in node.inputs:
        node.inputs["Emission Color"].default_value = tuple(
            info.get("emission_color") or [1.0, 1.0, 1.0, 1.0])
    if "Emission Strength" in node.inputs:
        node.inputs["Emission Strength"].default_value = float(info.get("emission", 0.0))
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs[0], output.inputs[0])
    mat.diffuse_color = tuple(color)
    mat.roughness = float(info.get("roughness", 0.5))
    mat.metallic = float(info.get("metallic", 0.0))
    return mat


def _snap_load_curve(name, info, materials):
    """Curve data from its snapshot entry: shape settings, materials and splines."""
    data = bpy.data.curves.new(name, 'CURVE')
    for key in _SNAPSHOT_CURVE_KEYS:
        if key not in info or not hasattr(data, key):
            continue
        try:
            setattr(data, key, info[key])
        except (AttributeError, TypeError, ValueError):
            pass
    for mat_name in info.get("materials") or []:
        data.materials.append(materials.get(mat_name) if mat_name else None)
    for spline_info in info.get("splines") or []:
        kind = spline_info.get("type", "POLY")
        if kind not in ("POLY", "NURBS", "BEZIER"):
            kind = "POLY"
        spline = data.splines.new(kind)
        points = spline_info.get("points") or []
        if kind == 'BEZIER':
            if points:
                spline.bezier_points.add(len(points) - 1)
            for point, values in zip(spline.bezier_points, points):
                point.co = tuple(values.get("co") or [0.0, 0.0, 0.0])
                point.handle_left = tuple(values.get("handle_left") or point.co)
                point.handle_right = tuple(values.get("handle_right") or point.co)
                for key in ("handle_left_type", "handle_right_type"):
                    if key in values:
                        try:
                            setattr(point, key, values[key])
                        except (AttributeError, TypeError, ValueError):
                            pass
                for key in ("tilt", "radius"):
                    if key in values:
                        try:
                            setattr(point, key, float(values[key]))
                        except (AttributeError, TypeError, ValueError):
                            pass
        else:
            if points:
                spline.points.add(len(points) - 1)
            for point, values in zip(spline.points, points):
                co = list(values.get("co") or [0.0, 0.0, 0.0, 1.0])
                while len(co) < 4:
                    co.append(1.0)
                point.co = tuple(co[:4])
                for key in ("tilt", "radius", "weight"):
                    if key in values:
                        try:
                            setattr(point, key, float(values[key]))
                        except (AttributeError, TypeError, ValueError):
                            pass
        for key in ("use_cyclic_u", "order_u", "resolution_u", "use_endpoint_u",
                    "material_index"):
            if key in spline_info:
                try:
                    setattr(spline, key, spline_info[key])
                except (AttributeError, TypeError, ValueError):
                    pass
    return data


def _snap_load_font(name, info, materials):
    """TextCurve data from its snapshot entry: body, shape settings and materials."""
    data = bpy.data.curves.new(name, 'FONT')
    try:
        data.body = str(info.get("body", ""))
    except (AttributeError, TypeError, ValueError):
        pass
    for key in _SNAPSHOT_TEXT_KEYS:
        if key not in info or not hasattr(data, key):
            continue
        try:
            setattr(data, key, info[key])
        except (AttributeError, TypeError, ValueError):
            pass
    for mat_name in info.get("materials") or []:
        data.materials.append(materials.get(mat_name) if mat_name else None)
    return data


def _snap_load_armature_bones(ob, info):
    """Create the edit bones of an armature object: rest geometry, roll, parent chains and
    the bone flags, in one edit-mode pass (ctx restores the mode and selection)."""
    bones = info.get("bones") or {}
    if ob.type != 'ARMATURE' or ob.data is None or not bones:
        return
    with ctx(ob, "EDIT"):
        edit = ob.data.edit_bones
        for name in sorted(bones):
            entry = bones[name]
            bone = edit.get(name) or edit.new(name)
            head = tuple(float(value) for value in (entry.get("head") or (0.0, 0.0, 0.0)))
            tail = tuple(float(value) for value in (entry.get("tail") or (0.0, 0.0, 1.0)))
            if tail == head:
                tail = (head[0], head[1], head[2] + 1.0)
            bone.head = head
            bone.tail = tail
            if "roll" in entry:
                try:
                    bone.roll = float(entry["roll"])
                except (AttributeError, TypeError, ValueError):
                    pass
            for key in _SNAPSHOT_BONE_KEYS:
                if key not in entry or not hasattr(bone, key):
                    continue
                try:
                    setattr(bone, key, bool(entry[key]) if isinstance(entry[key], bool)
                            else float(entry[key]))
                except (AttributeError, TypeError, ValueError):
                    pass
            if "inherit_scale" in entry and hasattr(bone, "inherit_scale"):
                try:
                    bone.inherit_scale = entry["inherit_scale"]
                except (AttributeError, TypeError, ValueError):
                    pass
        for name in sorted(bones):
            entry = bones[name]
            bone = edit.get(name)
            if bone is None:
                continue
            parent = entry.get("parent")
            if parent and edit.get(parent) is not None:
                try:
                    bone.parent = edit[parent]
                except (AttributeError, TypeError, ValueError, RuntimeError):
                    pass
            for key in ("use_connect", "use_deform"):
                if key in entry:
                    try:
                        setattr(bone, key, bool(entry[key]))
                    except (AttributeError, TypeError, ValueError):
                        pass


def _snap_load_vertex_groups(ob, info):
    """Add the vertex groups of a mesh object and their weights (canonical vertex indices)."""
    groups_info = info.get("vertex_groups")
    if ob.type != 'MESH' or not groups_info:
        return
    for name in sorted(groups_info):
        weights = groups_info[name].get("weights")
        if weights is None:
            continue
        vg = ob.vertex_groups.new(name=name)
        for pair in weights:
            try:
                index = int(pair[0])
                weight = float(pair[1])
            except (TypeError, ValueError, IndexError):
                continue
            try:
                vg.add([index], weight, 'REPLACE')
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass


def _snap_load_pose(ob, pose_info, objects):
    """Set the stored pose bone transforms, rotation modes and basic constraints."""
    if ob.type != 'ARMATURE' or ob.pose is None or not pose_info:
        return
    for name in sorted(pose_info):
        pb = ob.pose.bones.get(name)
        if pb is None:
            continue
        entry = pose_info[name]
        if "rotation_mode" in entry:
            try:
                pb.rotation_mode = entry["rotation_mode"]
            except (AttributeError, TypeError, ValueError):
                pass
        for key in ("location", "rotation_quaternion", "rotation_euler",
                    "rotation_axis_angle", "scale"):
            if key not in entry:
                continue
            try:
                setattr(pb, key, tuple(float(value) for value in entry[key]))
            except (AttributeError, TypeError, ValueError):
                pass
        for con_info in entry.get("constraints") or []:
            kind = con_info.get("type")
            if not kind:
                continue
            try:
                con = pb.constraints.new(kind)
            except (AttributeError, RuntimeError, TypeError, ValueError):
                continue
            for key in _SNAPSHOT_CONSTRAINT_KEYS:
                if key == "type" or key not in con_info:
                    continue
                value = con_info[key]
                if key == "target":
                    target = objects.get(value) if value else None
                    if target is not None:
                        try:
                            con.target = target
                        except (AttributeError, TypeError):
                            pass
                    continue
                if not hasattr(con, key):
                    continue
                try:
                    if key == "influence":
                        setattr(con, key, float(value))
                    elif key == "mute":
                        setattr(con, key, bool(value))
                    else:
                        setattr(con, key, str(value))
                except (AttributeError, TypeError, ValueError):
                    pass


def _snap_load_shape_keys(ob, info):
    """Add the shape keys of a mesh object: reference block first, then each relative key
    with its deltas applied to the reference coordinates and its settings and animation."""
    sk = info.get("shape_keys")
    if ob.type != 'MESH' or not sk or not (sk.get("keys") or {}):
        return None
    keys_info = sk["keys"]
    reference = sk.get("reference")
    if reference not in keys_info:
        reference = sorted(keys_info)[0]
    ob.shape_key_add(name=reference, from_mix=False)
    keys = ob.data.shape_keys
    base_flat = [0.0] * (len(keys.key_blocks[reference].data) * 3)
    keys.key_blocks[reference].data.foreach_get("co", base_flat)
    base = [base_flat[at:at + 3] for at in range(0, len(base_flat), 3)]
    for name in sorted(keys_info):
        entry = keys_info[name]
        if name == reference:
            block = keys.key_blocks[reference]
        else:
            block = ob.shape_key_add(name=name, from_mix=False)
            deltas = entry.get("deltas")
            if deltas is None:
                raise ValueError("shape key {:s} of {:s}: no deltas in the snapshot (write "
                                 "it without --no-geometry)".format(name, ob.name))
            flat = []
            for index, delta in enumerate(deltas):
                base_co = base[index] if index < len(base) else (0.0, 0.0, 0.0)
                flat.extend((base_co[0] + float(delta[0]), base_co[1] + float(delta[1]),
                             base_co[2] + float(delta[2])))
            if len(flat) == len(block.data) * 3:
                try:
                    block.data.foreach_set("co", flat)
                except (AttributeError, TypeError, ValueError):
                    for at, point in enumerate(block.data):
                        point.co = flat[at * 3:at * 3 + 3]
        for key, attr in (("value", "value"), ("slider_min", "slider_min"),
                          ("slider_max", "slider_max")):
            if key in entry:
                try:
                    setattr(block, attr, float(entry[key]))
                except (AttributeError, TypeError, ValueError):
                    pass
        if "mute" in entry:
            try:
                block.mute = bool(entry["mute"])
            except (AttributeError, TypeError):
                pass
        if "vertex_group" in entry:
            try:
                block.vertex_group = entry["vertex_group"]
            except (AttributeError, TypeError, ValueError):
                pass
        if "interpolation" in entry and hasattr(block, "interpolation"):
            try:
                block.interpolation = entry["interpolation"]
            except (AttributeError, TypeError, ValueError):
                pass
    try:
        keys.use_relative = bool(sk.get("use_relative", True))
    except (AttributeError, TypeError):
        pass
    for name in sorted(keys_info):
        relative = keys_info[name].get("relative_key")
        block = keys.key_blocks.get(name)
        if block is not None and relative and relative != name and relative in keys.key_blocks:
            try:
                block.relative_key = keys.key_blocks[relative]
            except (AttributeError, TypeError):
                pass
    _snap_apply_curves(keys, sk.get("animation") or [])
    return keys


def _snap_load_modifier(ob, info, objects):
    """A modifier from its snapshot entry: type, show flags and parameters (format 2)."""
    try:
        mod = ob.modifiers.new(info.get("name") or info.get("type"), info.get("type"))
    except (TypeError, RuntimeError):
        return None
    mod.show_render = bool(info.get("show_render", True))
    mod.show_viewport = bool(info.get("show_viewport", True))
    for key, value in (info.get("params") or {}).items():
        if key in _SNAPSHOT_MODIFIER_OBJECTS:
            target = objects.get(value) if value else None
            if target is not None:
                try:
                    setattr(mod, key, target)
                except (AttributeError, TypeError):
                    pass
            continue
        try:
            setattr(mod, key, tuple(value) if isinstance(value, list) else value)
        except (AttributeError, TypeError, ValueError):
            pass
    return mod


def _snap_apply_curves(owner, entries):
    """Insert the keyframes of snapshot curves on owner (object or its data)."""
    for entry in entries:
        path = entry.get("path")
        index = int(entry.get("index", 0))
        keys = sorted(entry.get("keys") or [], key=lambda item: item.get("frame", 0.0))
        if not path or not keys:
            continue
        if isinstance(owner, bpy.types.Key) and path.startswith('key_blocks["'):
            # Shape key curves belong to the Key datablock, but the insert call goes on the
            # block itself; there is no key_blocks property on the Key for keyframe_insert.
            block_name = path[len('key_blocks["'):]
            if '"]' in block_name:
                block_name = block_name.split('"]', 1)[0]
            block = owner.key_blocks.get(block_name)
            if block is None:
                continue
            try:
                block.keyframe_insert("value", frame=keys[0].get("frame", 0.0))
            except (AttributeError, TypeError, ValueError, RuntimeError):
                continue
        else:
            try:
                owner.keyframe_insert(data_path=path, index=index,
                                      frame=keys[0].get("frame", 0.0))
            except (AttributeError, TypeError, ValueError, RuntimeError):
                try:
                    # A scalar property (light energy, camera lens) takes index -1, not 0.
                    owner.keyframe_insert(data_path=path, index=-1,
                                          frame=keys[0].get("frame", 0.0))
                except (AttributeError, TypeError, ValueError, RuntimeError):
                    continue
        curve = next((item for item in _fcurves(owner)
                      if item.data_path == path and int(item.array_index) == index), None)
        if curve is None:
            continue
        if entry.get("extrapolation"):
            try:
                curve.extrapolation = entry["extrapolation"]
            except (AttributeError, TypeError, ValueError):
                pass
        points = curve.keyframe_points
        points.clear()
        for key in keys:
            point = points.insert(key.get("frame", 0.0), key.get("value", 0.0))
            for attr in ("interpolation", "easing", "handle_left_type", "handle_right_type",
                         "type"):
                if attr in key:
                    try:
                        setattr(point, attr, key[attr])
                    except (AttributeError, TypeError, ValueError):
                        pass
            for attr in ("handle_left", "handle_right"):
                if attr in key:
                    try:
                        setattr(point, attr, tuple(key[attr]))
                    except (AttributeError, TypeError, ValueError):
                        pass
            for attr in ("amplitude", "back", "period"):
                if attr in key:
                    try:
                        setattr(point, attr, float(key[attr]))
                    except (AttributeError, TypeError, ValueError):
                        pass


def _snapshot_apply(data):
    """Replace the scene with a loaded snapshot. Returns one line on what was built."""
    scene = bpy.context.scene
    scene_info = data.get("scene") or {}
    render_info = data.get("render") or {}
    _remove(list(bpy.data.objects))
    _purge()
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    frames = scene_info.get("frames") or [1, 1]
    scene.frame_start = int(frames[0])
    scene.frame_end = int(frames[1])
    scene.frame_current = int(scene_info.get("current", scene.frame_start))
    _set_fps(scene.render, float(scene_info.get("fps", 24.0)))
    render = scene.render
    if render_info.get("engine"):
        try:
            render.engine = render_info["engine"]
        except (TypeError, ValueError):
            pass
    resolution = render_info.get("resolution") or [1920, 1080]
    render.resolution_x = int(resolution[0])
    render.resolution_y = int(resolution[1])
    render.resolution_percentage = int(render_info.get("percentage", 100))
    render.film_transparent = bool(render_info.get("film_transparent", False))
    view = render_info.get("view") or {}
    settings = scene.view_settings
    for key, attr in (("transform", "view_transform"), ("look", "look")):
        if view.get(key):
            try:
                setattr(settings, attr, view[key])
            except (TypeError, ValueError):
                pass
    if "exposure" in view:
        settings.exposure = float(view["exposure"])
    if "gamma" in view:
        settings.gamma = float(view["gamma"])
    world_info = data.get("world")
    if world_info is not None:
        if scene.world is None:
            scene.world = bpy.data.worlds.new("World")
        tree = _nodes(scene.world)
        background = next((node for node in tree.nodes if node.type == 'BACKGROUND'), None)
        if background is None:
            background = tree.nodes.new("ShaderNodeBackground")
            output = next((node for node in tree.nodes
                           if node.type == 'OUTPUT_WORLD' and node.is_active_output),
                          None) or tree.nodes.new("ShaderNodeOutputWorld")
            tree.links.new(background.outputs[0], output.inputs["Surface"])
        color = world_info.get("color") or [0.05, 0.05, 0.05, 1.0]
        background.inputs["Color"].default_value = tuple(color)
        background.inputs["Strength"].default_value = float(world_info.get("strength", 1.0))
        scene.world.color = tuple(color[:3])
    materials = {}
    for name in sorted(data.get("materials") or {}):
        materials[name] = _snap_make_material(name, data["materials"][name])
    meshes = {}
    for name in sorted(data.get("meshes") or {}):
        info = data["meshes"][name]
        if "vertices" not in info or "faces" not in info:
            raise ValueError("mesh {:s}: the snapshot has no geometry (write it without "
                             "--no-geometry)".format(name))
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(vertex) for vertex in info["vertices"]], [],
                         [tuple(face) for face in info["faces"]])
        mesh.update()
        for mat_name in info.get("materials") or []:
            mesh.materials.append(materials.get(mat_name) if mat_name else None)
        indices = info.get("material_indices") or []
        smooth = info.get("smooth") or []
        for index, poly in enumerate(mesh.polygons):
            if index < len(indices):
                poly.material_index = int(indices[index])
            if index < len(smooth):
                poly.use_smooth = bool(smooth[index])
        active_uv = active_render_uv = None
        for layer_name in sorted(info.get("uv_layers") or {}):
            layer_info = info["uv_layers"][layer_name]
            rows = layer_info.get("uvs")
            if rows is None:
                continue
            layer = mesh.uv_layers.new(name=layer_name)
            flat = []
            for row in rows:
                for uv in row:
                    flat.extend((float(uv[0]), float(uv[1])))
            if len(flat) == len(layer.data) * 2:
                layer.data.foreach_set("uv", flat)
            if layer_info.get("active"):
                active_uv = layer
            if layer_info.get("active_render"):
                active_render_uv = layer
        for attr, layer in (("active", active_uv), ("active_render", active_render_uv)):
            if layer is not None:
                try:
                    setattr(mesh.uv_layers, attr, layer)
                except (AttributeError, TypeError, ValueError):
                    pass
        meshes[name] = mesh
    lights = {}
    for name in sorted(data.get("lights") or {}):
        info = data["lights"][name]
        light_data = bpy.data.lights.new(name, info.get("type", "POINT"))
        for key in _SNAPSHOT_LIGHT_KEYS:
            if key == "type" or key not in info:
                continue
            value = info[key]
            try:
                setattr(light_data, key, tuple(value) if isinstance(value, list) else value)
            except (AttributeError, TypeError, ValueError):
                pass
        lights[name] = light_data
    cameras = {}
    for name in sorted(data.get("cameras") or {}):
        info = data["cameras"][name]
        cam_data = bpy.data.cameras.new(name)
        for key in _SNAPSHOT_CAMERA_KEYS:
            if key in info:
                try:
                    setattr(cam_data, key, info[key])
                except (AttributeError, TypeError, ValueError):
                    pass
        cameras[name] = cam_data
    curves = {}
    for name in sorted(data.get("curves") or {}):
        curves[name] = _snap_load_curve(name, data["curves"][name], materials)
    fonts = {}
    for name in sorted(data.get("fonts") or {}):
        fonts[name] = _snap_load_font(name, data["fonts"][name], materials)
    snapshot_armatures = data.get("armatures") or {}
    armatures = {}
    for name in sorted(snapshot_armatures):
        armatures[name] = bpy.data.armatures.new(name)
    object_info = data.get("objects") or {}
    collections = {}
    for name in sorted({coll for info in object_info.values()
                        for coll in (info.get("collections") or [])}):
        coll = bpy.data.collections.new(name)
        scene.collection.children.link(coll)
        collections[name] = coll
    objects = {}
    for name in sorted(object_info):
        info = object_info[name]
        kind = info.get("type", "EMPTY")
        reference = info.get("data")
        block = None
        if kind == 'MESH':
            block = meshes.get(reference) if reference else None
        elif kind == 'LIGHT':
            block = lights.get(reference) if reference else None
        elif kind == 'CAMERA':
            block = cameras.get(reference) if reference else None
        elif kind == 'CURVE':
            block = curves.get(reference) if reference else None
        elif kind == 'FONT':
            block = fonts.get(reference) if reference else None
        elif kind == 'ARMATURE':
            block = armatures.get(reference) if reference else None
        ob = bpy.data.objects.new(name, block)
        ob.location = tuple(info.get("location") or [0.0, 0.0, 0.0])
        ob.rotation_mode = info.get("rotation_mode", "XYZ")
        if info.get("rotation_quaternion") is not None and \
                ob.rotation_mode == 'QUATERNION':
            ob.rotation_quaternion = tuple(info["rotation_quaternion"])
        else:
            ob.rotation_euler = tuple(math.radians(angle)
                                      for angle in (info.get("rotation") or [0.0, 0.0, 0.0]))
        ob.scale = tuple(info.get("scale") or [1.0, 1.0, 1.0])
        ob.hide_render = bool(info.get("hide_render", False))
        ob.hide_viewport = bool(info.get("hide_viewport", False))
        for coll_name in info.get("collections") or []:
            if coll_name in collections:
                collections[coll_name].objects.link(ob)
        if not ob.users_collection:
            scene.collection.objects.link(ob)
        objects[name] = ob
    for name in sorted(object_info):
        parent_name = object_info[name].get("parent")
        if parent_name and parent_name in objects:
            objects[name].parent = objects[parent_name]
            inverse = object_info[name].get("parent_inverse")
            if inverse:
                objects[name].matrix_parent_inverse = Matrix([list(row) for row in inverse])
    for name in sorted(object_info):
        if objects[name].type == 'ARMATURE':
            reference = object_info[name].get("data")
            armature_info = snapshot_armatures.get(reference) if reference else None
            if armature_info:
                _snap_load_armature_bones(objects[name], armature_info)
    if any(objects[name].type == 'ARMATURE' for name in object_info):
        bpy.context.view_layer.update()
    for name in sorted(object_info):
        _snap_load_vertex_groups(objects[name], object_info[name])
    snapshot_meshes = data.get("meshes") or {}
    for name in sorted(object_info):
        if objects[name].type == 'MESH':
            reference = object_info[name].get("data")
            mesh_info = snapshot_meshes.get(reference) if reference else None
            if mesh_info:
                _snap_load_shape_keys(objects[name], mesh_info)
    for name in sorted(object_info):
        if objects[name].type == 'ARMATURE':
            _snap_load_pose(objects[name], object_info[name].get("pose") or {}, objects)
    for name in sorted(object_info):
        for mod_info in object_info[name].get("modifiers") or []:
            _snap_load_modifier(objects[name], mod_info, objects)
    for name in sorted(object_info):
        ob = objects[name]
        _snap_apply_curves(ob, object_info[name].get("animation") or [])
        if ob.data is not None:
            _snap_apply_curves(ob.data, object_info[name].get("data_animation") or [])
    camera_name = scene_info.get("camera")
    scene.camera = objects.get(camera_name) if camera_name else None
    scene.frame_set(int(scene_info.get("current", scene.frame_start)))
    bpy.context.view_layer.update()
    line = "{:d} objects, {:d} meshes, {:d} materials".format(
        len(objects), len(meshes), len(materials))
    if curves:
        line += ", {:d} curves".format(len(curves))
    if fonts:
        line += ", {:d} fonts".format(len(fonts))
    if armatures:
        line += ", {:d} armatures".format(len(armatures))
    unsupported = sorted(name for name, info in object_info.items()
                         if info.get("type") not in
                         ("MESH", "LIGHT", "CAMERA", "CURVE", "FONT", "ARMATURE", "EMPTY"))
    if unsupported:
        line += "; {:d} of another type, loaded as empty: {:s}".format(
            len(unsupported), ", ".join(unsupported[:4]) +
            (" ..." if len(unsupported) > 4 else ""))
    return line


def scene_snapshot_load(path):
    """snapshot --load FILE: replace the scene with the snapshot in path. Reads format 2 (as
    scene_snapshot writes it) and format 1 snapshots written earlier. Returns one line on
    what was built."""
    import json
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        data = json.loads(text)
    except ValueError as ex:
        raise ValueError("{:s}: not a JSON snapshot ({:s})".format(
            os.path.basename(path), str(ex)))
    if not isinstance(data, dict) or data.get("format") not in _SNAPSHOT_FORMATS:
        raise ValueError("{:s}: not a snapshot (need format \"{:s}\" or \"{:s}\", not {!r})"
                         .format(os.path.basename(path), _SNAPSHOT_FORMATS[0],
                                 _SNAPSHOT_FORMATS[1],
                                 data.get("format") if isinstance(data, dict)
                                 else type(data).__name__))
    return _snapshot_apply(data)
