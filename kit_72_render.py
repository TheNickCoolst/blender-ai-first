"""kit_72_render.py (kit part, loaded with the other kit_*.py parts).

Engine choice and stand-ins, render helpers, pick, look --views, shading, append, progress.
"""

# -----------------------------------------------------------------------------
# Wave 21, the items of the roadmap that were left: what is at a pixel (pick), the layout from
# four sides and debug shadings (look --views, --shading), the engine chosen by the machine
# (engine="AUTO"), data from another .blend (append) and how far a long step is (progress).

def _gpu_off():
    """BLENDER_AI_FIRST_GPU=off: this Blender must not draw. start --no-gpu sets it, and start
    sets it where `doctor --fix` found that drawing ends Blender (Mesa on some Windows)."""
    return os.environ.get("BLENDER_AI_FIRST_GPU", "").strip().lower() in ("off", "0", "no")


def _gpu_device():
    """The kind of GPU this Blender draws with: "SOFTWARE" (llvmpipe), a vendor such as
    "NVIDIA", or None when it has no GPU context. Starts the context when nothing did yet."""
    if _gpu_off():
        return None
    import gpu as gpu_module
    try:
        return gpu_module.platform.device_type_get()
    except Exception:
        pass
    try:
        if hasattr(gpu_module, "init"):
            gpu_module.init()
            return gpu_module.platform.device_type_get()
    except Exception:
        pass
    return None


def _auto_engine():
    """EEVEE where a real GPU draws; Cycles on the CPU where only a software one (llvmpipe) or
    none does: EEVEE takes 3 to 30 s a frame there, Cycles at low samples well under one. EEVEE
    too where toon materials are: Cycles has no Shader to RGB, they would lose their two tones."""
    if _toon_materials():
        return "EEVEE"
    return "CYCLES" if _gpu_device() in (None, "SOFTWARE") else "EEVEE"


_DRAWN = ('BLENDER_WORKBENCH', 'BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT')
# The engines Cycles stood in for, each said once to the agent.
_STOOD_IN = set()
# Set once a render failed for want of a GPU context, where Blender opens it with the first
# picture (no gpu.init: Blender 4.x).
_NO_CONTEXT = []


def _drawing_fails(scene):
    """True where a render with the scene's engine needs a GPU this Blender does not have."""
    if scene.render.engine not in _DRAWN:
        return False
    if _gpu_off() or _NO_CONTEXT:
        return True
    import gpu as gpu_module
    # Without gpu.init the context opens with the first picture: before it, none is known.
    return hasattr(gpu_module, "init") and _gpu_device() is None


# Set while look renders its preview (_previewing): on a software GPU Cycles draws it in place
# of EEVEE (_slow_preview).
_PREVIEW = []


@contextlib.contextmanager
def _previewing():
    """While it lasts, a render is a preview (look, critique): on a software GPU Cycles stands in
    for EEVEE (_slow_preview)."""
    _PREVIEW.append(True)
    try:
        yield
    finally:
        _PREVIEW.pop()


def _slow_preview(scene):
    """True for a preview (look) of an EEVEE scene where only a software GPU draws (llvmpipe):
    EEVEE takes 24 s for a 480 x 270 picture of the default cube there, Cycles on the CPU 0.5 s.
    A draft (render --draft) is a preview too: 6.5 s a frame of 960 x 540 with EEVEE, 1.3 s.
    Not where toon materials are (Cycles has no Shader to RGB), not with
    BLENDER_AI_FIRST_PREVIEW=eevee. `render` and `still` keep the scene's engine. Blender 4.x knows
    its GPU only after its first picture (no gpu.init): until then EEVEE draws there."""
    if not _PREVIEW or scene.render.engine not in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        return False
    if os.environ.get("BLENDER_AI_FIRST_PREVIEW", "").strip().lower() == "eevee":
        return False
    return _gpu_device() == "SOFTWARE" and not _toon_materials()


@contextlib.contextmanager
def _stand_in(scene):
    """Cycles on the CPU renders for a while where the scene's engine needs a GPU this Blender
    has not: no GPU context, or BLENDER_AI_FIRST_GPU=off. The scene keeps its engine.

    Workbench in flat object or single colors (visible) comes out as exactly those colors: an
    emission override, one sample. Workbench shaded (look --fast, --shading) and EEVEE render
    the scene's materials and lights at low samples: the layout, not the Workbench look."""
    engine = scene.render.engine
    slow = False
    if not _drawing_fails(scene):
        slow = _slow_preview(scene)
        if not slow:
            yield
            return
    import _cycles
    cycles = scene.cycles
    denoise = bool(getattr(_cycles, "with_openimagedenoise", False))
    changes = [(scene.render, "engine", 'CYCLES'), (cycles, "device", 'CPU')]
    override = None
    shading = scene.display.shading
    if engine == 'BLENDER_WORKBENCH' and shading.light == 'FLAT' and \
            shading.color_type in ('OBJECT', 'SINGLE'):
        override = bpy.data.materials.new("AIF stand-in")
        tree = _nodes(override)
        tree.nodes.clear()
        emission = tree.nodes.new("ShaderNodeEmission")
        if shading.color_type == 'OBJECT':
            info = tree.nodes.new("ShaderNodeObjectInfo")
            tree.links.new(info.outputs["Color"], emission.inputs["Color"])
        else:
            emission.inputs["Color"].default_value = (*shading.single_color, 1.0)
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(emission.outputs[0], out.inputs[0])
        # One sample, a box filter as narrow as Cycles takes: each pixel one object's color.
        changes += [(cycles, "samples", 1), (cycles, "use_denoising", False),
                    (cycles, "pixel_filter_type", 'BOX'), (cycles, "filter_width", 0.01),
                    (scene.render, "dither_intensity", 0.0)]
        changes += [(layer, "material_override", override) for layer in scene.view_layers]
    elif engine == 'BLENDER_WORKBENCH':
        changes += [(cycles, "samples", 8), (cycles, "use_denoising", denoise),
                    (cycles, "denoising_prefilter", 'FAST')]
    else:
        samples = max(8, min(64, scene.eevee.taa_render_samples))
        if _PREVIEW and denoise:
            # A look: half, as for a Cycles scene (_preview_samples). A room lit from inside
            # took 7 s at 64 (light bounces between the walls), 3.5 s at 32.
            samples = max(8, samples // 2)
        changes += [(cycles, "samples", samples), (cycles, "use_denoising", denoise),
                    (cycles, "denoising_prefilter", 'FAST')]
    if slow:
        if "preview" not in _STOOD_IN:
            import sys
            _STOOD_IN.add("preview")
            print("software GPU only: Cycles on the CPU draws look's preview in place of EEVEE, "
                  "seconds faster, and render --draft's frames; render and still keep EEVEE", file=sys.stderr)
    elif engine not in _STOOD_IN:
        import sys
        _STOOD_IN.add(engine)
        # On stderr: the commands (look, render) leave out what Blender prints.
        print("no GPU drawing in this Blender: Cycles on the CPU renders in place of {:s}{:s}"
              .format("Workbench" if engine == 'BLENDER_WORKBENCH' else "EEVEE",
                      " (look --fast shows the scene's own lights)"
                      if engine == 'BLENDER_WORKBENCH' else ""), file=sys.stderr)
    try:
        with _changed(changes):
            yield
    finally:
        if override is not None:
            bpy.data.materials.remove(override)


def _render_still():
    """bpy.ops.render.render(write_still=True) of the scene, Cycles standing in for an engine
    that needs a GPU where this Blender has none (_stand_in). Where the context opens with the
    first picture, a render that fails without one is done again by Cycles."""
    scene = bpy.context.scene
    try:
        with _stand_in(scene):
            bpy.ops.render.render(write_still=True)
        return
    except RuntimeError as ex:
        import gpu as gpu_module
        words = ("gpu", "context", "opengl", "egl", "vulkan", "metal", "display", "shader")
        if (scene.render.engine not in _DRAWN or _NO_CONTEXT or hasattr(gpu_module, "init")
                or _gpu_device() is not None or
                not any(word in str(ex).lower() for word in words)):
            raise
    _NO_CONTEXT.append(True)
    with _stand_in(scene):
        bpy.ops.render.render(write_still=True)


def _toon_materials():
    """Names of the materials objects use that need EEVEE (Shader to RGB: toon())."""
    used = {slot.material for ob in bpy.data.objects for slot in ob.material_slots
            if slot.material is not None}
    return sorted(mat.name for mat in used if mat.node_tree is not None and any(
        node.bl_idname == "ShaderNodeShaderToRGB" for node in mat.node_tree.nodes))


def aif_pick(x, y, width=480, frame=None):
    """What the camera sees at pixel x, y (from the top left) of a picture `width` wide, as look
    makes it: the object, the point, its distance, which way the surface faces, the material.
    Returns one line."""
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    render = scene.render
    height = max(1, round(width * render.resolution_y / render.resolution_x))
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("{:g} {:g} is outside the picture of {:d}x{:d} (--width {:d})".format(
            x, y, width, height, width))
    before = scene.frame_current
    if frame is not None:
        scene.frame_set(frame)
    try:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        camera = scene.camera.evaluated_get(depsgraph)
        data = camera.data
        if data.type not in {'PERSP', 'ORTHO'}:
            raise RuntimeError("pick works with a perspective or orthographic camera")
        corners = data.view_frame(scene=scene)
        left, right = min(c.x for c in corners), max(c.x for c in corners)
        bottom, top = min(c.y for c in corners), max(c.y for c in corners)
        u, v = (x + 0.5) / width, 1.0 - (y + 0.5) / height
        point = Vector((left + u * (right - left), bottom + v * (top - bottom), corners[0].z))
        matrix = camera.matrix_world.normalized()
        if data.type == 'ORTHO':
            origin = matrix @ Vector((point.x, point.y, 0.0))
            direction = (matrix.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        else:
            origin = matrix.translation.copy()
            direction = (matrix @ point - origin).normalized()
        hit, location, normal, index, ob, _matrix = scene.ray_cast(depsgraph, origin, direction)
        if not hit:
            return "{:g} {:g}: nothing, the background (world)".format(x, y)
        material = None
        if ob.type == 'MESH' and 0 <= index < len(ob.data.polygons) and ob.material_slots:
            slots = ob.material_slots
            material = slots[min(ob.data.polygons[index].material_index, len(slots) - 1)].material
        return "{:g} {:g}: {:s} at ({:s}), {:s} m from the camera, faces ({:s}), {:s}".format(
            x, y, ob.original.name if ob.original else ob.name,
            ", ".join(_num(c) for c in location), _num((location - origin).length),
            ", ".join(_num(c) for c in normal),
            "material " + material.name if material else "no material")
    finally:
        if scene.frame_current != before:
            scene.frame_set(before)


# look --shading MODE: how Workbench shows the scene, each for a question of the agent.
_SHADINGS = {
    "random": [("color_type", 'RANDOM')],        # which part is which object
    "xray": [("show_xray", True), ("xray_alpha", 0.35)],   # what is hidden inside or behind
    "matcap": [("light", 'MATCAP')],              # the shape: dents, bumps, smoothness
    "flat": [("light", 'FLAT')],                  # the silhouettes and the colors alone
    "texture": [("color_type", 'TEXTURE')],       # image textures and how the UVs lay them
    "cavity": [("show_cavity", True)],            # edges and creases drawn out
}


def _shading_settings(scene, mode):
    """Workbench as look --fast, shaded as `mode` says (_SHADINGS)."""
    if mode not in _SHADINGS:
        raise ValueError("no shading {!r}: {:s}".format(mode, " ".join(sorted(_SHADINGS))))
    shading = scene.display.shading
    return _fast_settings(scene) + [(shading, name, value) for name, value in _SHADINGS[mode]]


def _views_cells(scene, width, frame):
    """look --views: the camera's picture, then the subjects seen from the front (-Y), the
    side (+X) and from above, orthographic, in Workbench. The scene camera is a red cone in the
    three. Returns four arrays of pixels, each `width` wide."""
    import tempfile
    import bmesh
    render = scene.render
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects = _subjects(scene, depsgraph)
    if not objects:
        raise RuntimeError("nothing to show: no object with a surface")
    points = _frame_points(scene, objects, None if frame is None else [frame])
    if scene.camera is not None:
        # Where the camera stands is part of the layout.
        points.append(scene.camera.matrix_world.translation.copy())
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    middle, size = (low + high) / 2, high - low
    reach = max(size.length, 0.01)
    made = []
    cells = []
    try:
        data = bpy.data.cameras.new("AIF View")
        made.append(data)
        data.type = 'ORTHO'
        data.clip_start, data.clip_end = reach * 0.001, reach * 10
        eye = bpy.data.objects.new("AIF View", data)
        made.append(eye)
        scene.collection.objects.link(eye)
        cone = None
        if scene.camera is not None:
            mesh = bpy.data.meshes.new("AIF Camera Mark")
            made.append(mesh)
            bm = bmesh.new()
            # Its tip at the origin, opening along -Z: where the camera is and the way it looks.
            bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.5, radius2=0.0,
                                  depth=1.0)
            bmesh.ops.translate(bm, verts=bm.verts, vec=(0.0, 0.0, -0.5))
            bm.to_mesh(mesh)
            bm.free()
            red = bpy.data.materials.new("AIF Camera Mark")
            made.append(red)
            red.diffuse_color = (1.0, 0.05, 0.05, 1.0)
            # look --fast shows the color of the shader where there is one.
            for node in red.node_tree.nodes if red.node_tree else ():
                if "Base Color" in node.inputs:
                    node.inputs["Base Color"].default_value = (1.0, 0.05, 0.05, 1.0)
            mesh.materials.append(red)
            cone = bpy.data.objects.new("AIF Camera Mark", mesh)
            made.append(cone)
            scene.collection.objects.link(cone)
            cone.matrix_world = scene.camera.matrix_world.normalized()
            cone.scale = (reach * 0.06,) * 3
            cone.hide_render = True
        aspect = render.resolution_x / render.resolution_y
        # (from where, Euler angles) for front, side, top.
        sides = [((0, -1, 0), (math.radians(90), 0, 0)), ((1, 0, 0), (math.radians(90), 0,
                                                                         math.radians(90))),
                 ((0, 0, 1), (0, 0, 0))]
        percentage = max(1, min(100, math.ceil(100 * width / render.resolution_x)))
        camera_before = scene.camera
        with tempfile.TemporaryDirectory() as directory:
            for view in range(4):
                png = os.path.join(directory, "view{:d}.png".format(view))
                changes = [(render, "filepath", render.filepath),
                           (render, "resolution_percentage", percentage)]
                if view == 0:
                    if scene.camera is None:
                        cells.append(None)
                        continue
                else:
                    away, angles = sides[view - 1]
                    eye.location = middle + Vector(away) * reach * 2
                    eye.rotation_euler = angles
                    # The box seen from this side, with room, in the picture's proportions:
                    # the scale is the longer side of the picture.
                    wide, high = [abs(size[i]) for i in range(3) if not away[i]]
                    data.ortho_scale = 1.15 * (max(wide, high * aspect) if aspect >= 1 else
                                               max(high, wide / aspect)) + 1e-3
                    if cone is not None:
                        changes.append((cone, "hide_render", False))
                try:
                    scene.camera = camera_before if view == 0 else eye
                    with _changed(changes + _fast_settings(scene)), _png(render.image_settings):
                        aif_render_frame(scene.frame_current if frame is None else frame, png)
                finally:
                    scene.camera = camera_before
                cells.append(_shrink(aif_pixels(png)[:, :, :3], width))
    finally:
        for block in reversed(made):
            for collection in (bpy.data.objects, bpy.data.cameras, bpy.data.meshes,
                               bpy.data.materials):
                if block in collection.values():
                    collection.remove(block)
                    break
    return cells


def aif_look_views(path, width=480, frame=None):
    """One picture of four: camera | front, side | top, each width/2 wide, a gray line between.
    Returns [width, height]."""
    import numpy as np
    scene = bpy.context.scene
    before = scene.frame_current
    try:
        cells = _views_cells(scene, max(16, width // 2), frame)
    finally:
        if scene.frame_current != before:
            scene.frame_set(before)
    shown = [cell for cell in cells if cell is not None]
    height = max(cell.shape[0] for cell in shown)
    cell_width = max(cell.shape[1] for cell in shown)
    sheet = np.full((2 * height + 2, 2 * cell_width + 2, 3), 0.5, dtype=np.float32)
    for i, cell in enumerate(cells):
        y, x = (i // 2) * (height + 2), (i % 2) * (cell_width + 2)
        if cell is None:
            sheet[y:y + height, x:x + cell_width] = 0.1
        else:
            sheet[y:y + cell.shape[0], x:x + cell.shape[1]] = cell
    return aif_save_image(sheet, path)


# What append() takes from a .blend, by the name of the collection in bpy.data.
_APPEND_KINDS = ("materials", "node_groups", "worlds", "objects", "collections", "actions",
                 "images", "meshes", "texts", "brushes", "palettes")


def append(path, kind=None, names=None):
    """Data from a .blend file into this one, copied: kind materials node_groups worlds objects
    collections actions images meshes texts; names: those (None: all of the kind). A name that
    exists is replaced, what used the old uses the new. Objects and collections are put into
    the scene. No kind: prints what the file has. Returns what came in."""
    import difflib
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    if kind is not None and kind not in _APPEND_KINDS:
        raise ValueError("no kind {!r}: {:s}".format(kind, " ".join(_APPEND_KINDS)))
    if isinstance(names, str):
        names = [names]
    wanted = []
    with bpy.data.libraries.load(full, link=False) as (source, into):
        if kind is None:
            for each in _APPEND_KINDS:
                found = [n for n in getattr(source, each) if not n.startswith(".")]
                if found:
                    print("{:s} {:d}: {:s}".format(each, len(found), ", ".join(found[:12]) + (
                        " ..." if len(found) > 12 else "")))
            return None
        there = list(getattr(source, kind))
        for name in (there if names is None else names):
            if name not in there:
                close = difflib.get_close_matches(name, there, 3)
                raise ValueError("{:s} has no {:s} {!r}{:s}".format(
                    os.path.basename(path), kind, name, ", close: " + ", ".join(close)
                    if close else ""))
            wanted.append(name)
        # Blender puts what it loaded into this list, in place of the names.
        setattr(into, kind, list(wanted))
    collection = getattr(bpy.data, kind)
    came = []
    for name, item in zip(wanted, getattr(into, kind)):
        if item is None:
            continue
        old = collection.get(name)
        if old is not None and old != item:
            # Blender named the new one Name.001: the old one gives way.
            old.user_remap(item)
            collection.remove(old)
            item.name = name
        if kind == "objects" and item.name not in bpy.context.scene.collection.all_objects:
            bpy.context.scene.collection.objects.link(item)
        elif kind == "collections" and item.name not in bpy.context.scene.collection.children:
            bpy.context.scene.collection.children.link(item)
        came.append(item)
    return came


def _progress(text):
    """server.py puts its own in place: it sends the line to the agent while the step runs."""


def progress(done, total=None, what=""):
    """Say how far a long step is, in a loop of your code: the agent sees "37/100 frames" while
    it runs (after 5 s, then every 10 s at most), and the stop message says it when the step is
    stopped. Costs nothing between."""
    text = "{:g}/{:g}".format(done, total) if total else "{:g}".format(done)
    _progress(text + (" " + what if what else ""))


