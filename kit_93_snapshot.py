"""kit_93_snapshot.py (kit part, loaded with the other kit_*.py parts).

snapshot: the whole scene as deterministic text for git, and loading it back (idea 210).
"""

_SNAPSHOT_FORMAT = "blender-ai-first snapshot 1"
# What a snapshot entry keeps of an object, by its type; other types are listed as empty.
_SNAPSHOT_DATA_TYPES = ("MESH", "LIGHT", "CAMERA")
# Modifier fields that are kept; the parameters of a modifier are not in format 1.
_SNAPSHOT_MODIFIER_KEYS = ("name", "type", "show_render", "show_viewport")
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
    """A mesh for the text: materials, counts, a hash of its shape and, with geometry, every
    vertex and face one a line."""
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
    polygons = []
    for poly in mesh.polygons:
        corners = [remap[index] for index in poly.vertices]
        if corners:
            start = corners.index(min(corners))
            corners = corners[start:] + corners[:start]
        polygons.append((tuple(corners), int(poly.material_index), bool(poly.use_smooth)))
    polygons.sort(key=lambda item: item[0])
    faces = [list(item[0]) for item in polygons]
    indices = [item[1] for item in polygons]
    smooth = [item[2] for item in polygons]
    digest = hashlib.sha256(json.dumps(
        {"vertices": vertices, "faces": faces, "material_indices": indices, "smooth": smooth},
        sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    info = {
        "materials": [mat.name if mat is not None else None for mat in mesh.materials],
        "vertex_count": len(vertices),
        "face_count": len(faces),
        "geometry_sha256": digest,
        "material_indices": indices if any(indices) else [],
        "smooth": smooth if any(smooth) else [],
    }
    if geometry:
        info["vertices"] = vertices
        info["faces"] = faces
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


def _snap_object(ob, master=None):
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
        "modifiers": [{key: getattr(mod, key) if key in ("name", "type")
                       else bool(getattr(mod, key)) for key in _SNAPSHOT_MODIFIER_KEYS}
                      for mod in ob.modifiers],
    }
    if ob.rotation_mode == 'QUATERNION':
        info["rotation_quaternion"] = _snap_vec(ob.rotation_quaternion)
    else:
        # Four decimals: a float32 turn of 30 degrees is 30.000001, a tenth of a degree is
        # plenty in a diff.
        info["rotation"] = _snap_vec(
            (math.degrees(angle) for angle in ob.rotation_euler), 4)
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
    meshes = {name: _snap_mesh(bpy.data.meshes[name], with_geometry) for name in mesh_names}
    lights = {name: _snap_light(bpy.data.lights[name]) for name in light_names}
    cameras = {name: _snap_camera(bpy.data.cameras[name]) for name in camera_names}
    material_names = set()
    for name in mesh_names:
        material_names.update(mat.name for mat in bpy.data.meshes[name].materials
                              if mat is not None)
    for ob in objs:
        if ob.type != 'MESH':
            material_names.update(slot.material.name for slot in ob.material_slots
                                  if slot.material is not None)
    materials = {name: _snap_material(bpy.data.materials[name])
                 for name in sorted(material_names)}
    scene_info, render_info = _snap_scene(scene)
    return {
        "format": _SNAPSHOT_FORMAT,
        "scene": scene_info,
        "render": render_info,
        "world": _snap_world(scene),
        "materials": materials,
        "meshes": meshes,
        "lights": lights,
        "cameras": cameras,
        "objects": {ob.name: _snap_object(ob, scene.collection) for ob in objs},
    }


def scene_snapshot(with_geometry=True):
    """The whole scene as deterministic text for git: the render and scene settings, world,
    materials, meshes, lights, cameras and objects, sorted by name. Every transform, mesh
    vertex and face, material number, light and camera setting is in it; the same scene gives
    the same bytes. with_geometry=False leaves mesh vertices and faces out (their counts and
    geometry_sha256 stay), for a short file. A snapshot load reads format 1: mesh coordinates
    and faces, Principled and Emission material numbers, lights, cameras, transforms, parents,
    collections, hidden flags, world and render settings. Not in format 1: node graphs beyond
    those shaders (only listed as nodes/images/linked), UV maps, modifiers and modifiers'
    parameters (type and show flags are kept), animation, armatures and curves (listed by
    type; loaded as an empty)."""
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
        for mod_info in info.get("modifiers") or []:
            try:
                mod = ob.modifiers.new(mod_info.get("name") or mod_info.get("type"),
                                       mod_info.get("type"))
                mod.show_render = bool(mod_info.get("show_render", True))
                mod.show_viewport = bool(mod_info.get("show_viewport", True))
            except (TypeError, RuntimeError):
                pass
        objects[name] = ob
    for name in sorted(object_info):
        parent_name = object_info[name].get("parent")
        if parent_name and parent_name in objects:
            objects[name].parent = objects[parent_name]
            inverse = object_info[name].get("parent_inverse")
            if inverse:
                objects[name].matrix_parent_inverse = Matrix([list(row) for row in inverse])
    camera_name = scene_info.get("camera")
    scene.camera = objects.get(camera_name) if camera_name else None
    bpy.context.view_layer.update()
    line = "{:d} objects, {:d} meshes, {:d} materials".format(
        len(objects), len(meshes), len(materials))
    unsupported = sorted(name for name, info in object_info.items()
                         if info.get("type") not in ("MESH", "LIGHT", "CAMERA", "EMPTY"))
    if unsupported:
        line += "; {:d} of another type, loaded as empty: {:s}".format(
            len(unsupported), ", ".join(unsupported[:4]) +
            (" ..." if len(unsupported) > 4 else ""))
    return line


def scene_snapshot_load(path):
    """snapshot --load FILE: replace the scene with the snapshot in path (format 1 as
    scene_snapshot writes it). Returns one line on what was built."""
    import json
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        data = json.loads(text)
    except ValueError as ex:
        raise ValueError("{:s}: not a JSON snapshot ({:s})".format(
            os.path.basename(path), str(ex)))
    if not isinstance(data, dict) or data.get("format") != _SNAPSHOT_FORMAT:
        raise ValueError("{:s}: not a snapshot (need format \"{:s}\", not {!r})".format(
            os.path.basename(path), _SNAPSHOT_FORMAT,
            data.get("format") if isinstance(data, dict) else type(data).__name__))
    return _snapshot_apply(data)
