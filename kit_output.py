# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Wave 12, output: film settings in one call, the GPU when there is one. The commands still,
# render --estimate and video --fps/--quality/--audio use the functions at the end of the file.

def film(transparent=None, motion_blur=None, time_limit=None, denoise=None):
    """Settings of the picture, each left as it is when None: transparent background (PNG,
    EXR and a .webm video keep it; an .mp4 shows black there), motion_blur, time_limit seconds
    a frame may take (0: none; Cycles, EEVEE from Blender 5.3), denoise (Cycles). Returns them
    as they are now."""
    scene = bpy.context.scene
    render = scene.render
    if transparent is not None:
        render.film_transparent = bool(transparent)
    if motion_blur is not None:
        render.use_motion_blur = bool(motion_blur)
    if time_limit is not None:
        for engine in (scene.eevee, getattr(scene, "cycles", None)):
            if engine is not None and hasattr(engine, "time_limit"):
                engine.time_limit = float(time_limit)
    if denoise is not None and hasattr(scene, "cycles"):
        scene.cycles.use_denoising = bool(denoise)
    # EEVEE has a time limit from Blender 5.3 on, Cycles before.
    limits = [engine.time_limit for engine in (scene.eevee, getattr(scene, "cycles", None))
              if engine is not None and hasattr(engine, "time_limit")]
    return {"transparent": render.film_transparent, "motion_blur": render.use_motion_blur,
            "time_limit": limits[0] if limits else None,
            "denoise": scene.cycles.use_denoising if hasattr(scene, "cycles") else None}


def use_gpu():
    """Cycles on the GPU when the machine has one (OPTIX CUDA HIP METAL ONEAPI), else on the
    CPU. Returns the kind used: "CUDA", or "CPU"."""
    scene = bpy.context.scene
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is not None:
        prefs = addon.preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            devices = [device for device in prefs.devices if device.type == kind]
            if devices:
                for device in devices:
                    device.use = True
                scene.cycles.device = 'GPU'
                return kind
        prefs.compute_device_type = 'NONE'
    if hasattr(scene, "cycles"):
        scene.cycles.device = 'CPU'
    return "CPU"


# -----------------------------------------------------------------------------
# Wave 13, compositing: effects on every rendered picture in one call, built from the node
# groups Blender ships, as a compositor effect of Blender 5 (the scene's node tree of 4.x is
# deprecated there). Done by hand: an empty node group, its interface, group nodes, links.

_POST = "AI Post"
# The effects in the order they work on the picture: (argument, node group, its input).
_POST_STEPS = (("bloom", "Bloom", "Strength"), ("aberration", "Chromatic Aberration", "Factor"),
               ("contrast", "Tune Image", "Contrast"), ("vignette", "Vignette", "Factor"),
               ("grain", "Film Grain", "Factor"))


def post(bloom=0, vignette=0, grain=0, contrast=0, aberration=0):
    """Effects on the rendered picture, in every frame, look and still: bloom (a glow around
    bright parts, 1 is clear), vignette (darker corners, 0 to 1), grain (film grain, 0 to 1),
    contrast (-1 to 1), aberration (color fringes, 0 to 1). All 0: no effects. Again: the
    effects are set anew. Returns the compositor node tree, or None."""
    scene = bpy.context.scene
    amounts = {"bloom": bloom, "aberration": aberration, "contrast": contrast,
               "vignette": vignette, "grain": grain}
    effects = getattr(scene, "compositor_effects", None)
    # Blender 5.0 to 5.2 have no effects: the scene's compositing node group, which takes the
    # picture from a Render Layers node.
    legacy = effects is None
    if legacy and not hasattr(scene, "compositing_node_group"):
        return _post_scene_nodes(scene, amounts)
    if legacy:
        old = scene.compositing_node_group
        if old is not None and old.name != _POST:
            raise ValueError("the scene has a compositing node group of its own, {!r}: post() "
                             "would replace it; scene.compositing_node_group = None "
                             "first".format(old.name))
    else:
        old = effects.get(_POST)
    if not any(amounts.values()):
        if old is not None and legacy:
            scene.compositing_node_group = None
        elif old is not None:
            effects.remove(old)
        return None
    tree = bpy.data.node_groups.get(_POST)
    if tree is None or tree.bl_idname != 'CompositorNodeTree':
        tree = bpy.data.node_groups.new(_POST, 'CompositorNodeTree')
    tree.nodes.clear()
    tree.interface.clear()
    if not legacy:
        tree.interface.new_socket("Image", in_out='INPUT', socket_type='NodeSocketColor')
    tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    begin = tree.nodes.new("CompositorNodeRLayers" if legacy else "NodeGroupInput")
    end = tree.nodes.new("NodeGroupOutput")
    socket = begin.outputs["Image"] if legacy else begin.outputs[0]
    shipped = {item for names in _shape_assets().values() for item in names}
    for step, (argument, group, setting) in enumerate(_POST_STEPS):
        if not amounts[argument]:
            continue
        if group == "Bloom" and group not in shipped:
            # Blender 5.2 ships no Bloom group: the bloom of the Glare node is what it is made of.
            node = tree.nodes.new("CompositorNodeGlare")
            node.label = group
            node.inputs["Type"].default_value = "Bloom"
            node.inputs["Strength"].default_value = amounts[argument]
        else:
            node = essentials(group, tree, **{setting: amounts[argument]})
        node.location = (200 * (step + 1), 0)
        tree.links.new(socket, node.inputs[0])
        socket = node.outputs[0]
    end.location = (200 * (len(_POST_STEPS) + 1), 0)
    tree.links.new(socket, end.inputs[0])
    if legacy:
        scene.compositing_node_group = tree
        scene.render.use_compositing = True
        return tree
    effect = old or effects.new(name=_POST)
    effect.node_group = tree
    effect.enable_for_render = True
    return tree


def _post_scene_nodes(scene, amounts):
    """post() before Blender 5: nodes in the scene's own compositing tree, between its Render
    Layers and Composite node, all named "{_POST} ...". No grain there (no noise node)."""
    scene.use_nodes = True
    tree = scene.node_tree
    for node in [node for node in tree.nodes if node.name.startswith(_POST)]:
        tree.nodes.remove(node)

    def first(kind):
        return next((n for n in tree.nodes if n.bl_idname == kind), None) or tree.nodes.new(kind)

    layers = first("CompositorNodeRLayers")
    composite = first("CompositorNodeComposite")
    socket = layers.outputs["Image"]

    def add(kind, label):
        node = tree.nodes.new(kind)
        node.name = _POST + " " + label
        node.label = label
        node.location = (200 * (len(tree.nodes) - 2), 0)
        return node

    def chain(node, into=0):
        tree.links.new(socket, node.inputs[into])
        return node.outputs[0]

    if amounts["bloom"]:
        glare = add("CompositorNodeGlare", "Bloom")
        glare.glare_type = 'BLOOM'
        glare.quality = 'HIGH'
        glare.threshold = 1.0
        if "Strength" in glare.inputs:
            # Blender 4.4 and 4.5: the strength of Blender 5; they leave mix aside.
            glare.inputs["Strength"].default_value = amounts["bloom"]
        else:
            # 4.2: mix -1 is the picture alone, 1 the glow alone. -1 + 0.2 * bloom matches the
            # strength of 4.5 (measured from 0.5 to 3).
            glare.mix = max(-0.95, min(0.5, -1.0 + 0.2 * amounts["bloom"]))
        socket = chain(glare)
    if amounts["aberration"]:
        lens = add("CompositorNodeLensdist", "Aberration")
        lens.inputs["Dispersion"].default_value = 0.1 * min(1.0, amounts["aberration"])
        socket = chain(lens)
    if amounts["contrast"]:
        bright = add("CompositorNodeBrightContrast", "Contrast")
        bright.inputs["Contrast"].default_value = 50.0 * amounts["contrast"]
        socket = chain(bright)
    if amounts["vignette"]:
        ellipse = add("CompositorNodeEllipseMask", "Vignette Mask")
        ellipse.width = ellipse.height = 0.95
        ellipse.inputs["Value"].default_value = 1.0
        blur = add("CompositorNodeBlur", "Vignette Blur")
        blur.use_relative = True
        blur.factor_x = blur.factor_y = 30.0
        tree.links.new(ellipse.outputs[0], blur.inputs[0])
        mix = add("CompositorNodeMixRGB", "Vignette")
        mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = min(1.0, amounts["vignette"])
        tree.links.new(blur.outputs[0], mix.inputs[2])
        socket = chain(mix, 1)
    if amounts["grain"]:
        print("post(): no grain before Blender 5, the rest is set")
    tree.links.new(socket, composite.inputs["Image"])
    scene.render.use_compositing = True
    return tree if any(amounts.values()) else None


# -----------------------------------------------------------------------------
# Wave 14, assets: files in and out. Import operators of Blender 5 have new names (wm.obj_import,
# not import_scene.obj), imported models come at any scale, and an export that leaves things
# out (selection, modifiers) says nothing. load() and the commands import, export and deliver
# put each in one call that also says what came in or went out.

# Importer and exporter by the ending of a file: (operator, keywords) of bpy.ops.
_IMPORT = {".obj": ("wm.obj_import", {}), ".stl": ("wm.stl_import", {}),
           ".ply": ("wm.ply_import", {}), ".fbx": ("import_scene.fbx", {}),
           ".glb": ("import_scene.gltf", {}), ".gltf": ("import_scene.gltf", {}),
           ".usd": ("wm.usd_import", {}), ".usda": ("wm.usd_import", {}),
           ".usdc": ("wm.usd_import", {}), ".usdz": ("wm.usd_import", {}),
           ".abc": ("wm.alembic_import", {}),
           # Motion capture: an armature with its motion, the scene's frames and fps kept.
           ".bvh": ("import_anim.bvh", {"update_scene_fps": False,
                                        "update_scene_duration": False})}
_EXPORT = {".obj": ("wm.obj_export", {"export_selected_objects": True,
                                       "apply_modifiers": True}),
           ".stl": ("wm.stl_export", {"export_selected_objects": True, "apply_modifiers": True}),
           ".ply": ("wm.ply_export", {"export_selected_objects": True, "apply_modifiers": True}),
           ".fbx": ("export_scene.fbx", {"use_selection": True, "use_mesh_modifiers": True}),
           ".glb": ("export_scene.gltf", {"use_selection": True, "export_format": 'GLB',
                                          "export_apply": True}),
           ".gltf": ("export_scene.gltf", {"use_selection": True,
                                           "export_format": 'GLTF_SEPARATE', "export_apply": True}),
           ".usd": ("wm.usd_export", {"selected_objects_only": True}),
           ".usdc": ("wm.usd_export", {"selected_objects_only": True}),
           ".usda": ("wm.usd_export", {"selected_objects_only": True}),
           ".usdz": ("wm.usd_export", {"selected_objects_only": True}),
           ".abc": ("wm.alembic_export", {"selected": True})}


def _asset_op(name):
    module, _dot, op_name = name.partition(".")
    return getattr(getattr(bpy.ops, module), op_name)


def _asset_box(obs):
    """(low, high) corners of the world boxes of the objects as they render."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [ob.matrix_world @ Vector(corner) for ob in (o.evaluated_get(depsgraph) for o in obs)
              for corner in ob.bound_box if _has_surface(ob)]
    if not points:
        return Vector(), Vector()
    return (Vector([min(p[i] for p in points) for i in range(3)]),
            Vector([max(p[i] for p in points) for i in range(3)]))


def _asset_facts(obs):
    """Objects, faces, materials and size of what came in or goes out, in one short line."""
    meshes = [ob for ob in obs if ob.type == 'MESH']
    faces = sum(len(ob.data.polygons) for ob in meshes)
    materials = {slot.material.name for ob in obs for slot in ob.material_slots if slot.material}
    low, high = _asset_box(obs)
    size = high - low
    return "{:d} objects, {:s} faces, {:d} materials, {:s} x {:s} x {:s}".format(
        len(obs), "{:.1f}k".format(faces / 1000) if faces >= 10000 else str(faces),
        len(materials), _num(size.x), _num(size.y), _num(size.z))


def load(path, size=None, ground=True, at=(0, 0, 0), name=None):
    """Bring a model file in: obj stl ply fbx glb gltf usd usdz abc, motion capture (bvh: an
    armature with its motion, for retarget()), or the objects of a .blend.
    Its objects go under an empty named name (the file's name), scaled so the largest side is
    size (None: as it came), its middle over `at`, standing on z = at's z when ground. A name
    that exists is replaced, with what came in under it. Returns the empty."""
    full = os.path.abspath(path)
    if not os.path.isfile(full):
        raise FileNotFoundError("no file {:s}".format(path))
    ending = os.path.splitext(full)[1].lower()
    if ending != ".blend" and ending not in _IMPORT:
        raise ValueError("can not import {!r}: {:s} .blend".format(
            ending, " ".join(sorted(_IMPORT))))
    _object_mode()
    before = set(bpy.data.objects)
    if ending == ".blend":
        with bpy.data.libraries.load(full, link=False) as (source, into):
            into.objects = list(source.objects)
        for ob in into.objects:
            if ob is not None and ob.name not in bpy.context.collection.objects:
                bpy.context.collection.objects.link(ob)
    else:
        import io
        operator, settings = _IMPORT[ending]
        # Importers print their progress: it says nothing the result does not.
        with contextlib.redirect_stdout(io.StringIO()):
            _asset_op(operator)(filepath=full, **settings)
    new = [ob for ob in bpy.data.objects if ob not in before]
    if not new:
        raise RuntimeError("{:s} brought no objects in".format(path))
    name = name or os.path.splitext(os.path.basename(full))[0]
    old = bpy.data.objects.get(name)
    if old is not None and old not in before:
        # It came in with the file, with the name the empty takes: it stays, named apart.
        old.name = "{:s} {:s}".format(name, old.type.lower())
    elif old is not None:
        # An earlier load of that name: what came in then goes with it, else it would stay
        # under the new empty, a second model in the same place.
        _remove(list(old.children_recursive))
        for ob in new:
            # Named as the file while the old empty had that name: as the first load names it.
            if re.fullmatch(re.escape(name) + r"\.\d{3}", ob.name):
                ob.name = "{:s} {:s}".format(name, ob.type.lower())
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root = _replace(name, root)
    bpy.context.view_layer.update()
    for ob in new:
        if ob.parent is None:
            world = ob.matrix_world.copy()
            ob.parent = root
            ob.matrix_world = world
    bpy.context.view_layer.update()
    low, high = _asset_box(new)
    side = max(high - low)
    if size and side > 0:
        root.scale = (size / side,) * 3
    bpy.context.view_layer.update()
    low, high = _asset_box(new)
    middle = (low + high) / 2
    goal = Vector(at)
    root.location += Vector((goal.x - middle.x, goal.y - middle.y,
                             (goal.z - low.z) if ground else 0.0))
    bpy.context.view_layer.update()
    return root


def _asset_tree(root):
    """root and everything below it."""
    return [root] + list(root.children_recursive)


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


@contextlib.contextmanager
def _stand_in(scene):
    """Cycles on the CPU renders for a while where the scene's engine needs a GPU this Blender
    has not: no GPU context, or BLENDER_AI_FIRST_GPU=off. The scene keeps its engine.

    Workbench in flat object or single colors (visible) comes out as exactly those colors: an
    emission override, one sample. Workbench shaded (look --fast, --shading) and EEVEE render
    the scene's materials and lights at low samples: the layout, not the Workbench look."""
    engine = scene.render.engine
    if not _drawing_fails(scene):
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
        changes += [(cycles, "samples", 8), (cycles, "use_denoising", denoise)]
    else:
        samples = max(8, min(64, scene.eevee.taa_render_samples))
        changes += [(cycles, "samples", samples), (cycles, "use_denoising", denoise)]
    if engine not in _STOOD_IN:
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
