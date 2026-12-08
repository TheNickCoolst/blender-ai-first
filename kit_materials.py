# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Wave 7b, textures and world light: an image file or a pattern into an input of a material,
# and a world that lights the scene, from an HDRI Blender ships or from a physical sky. Each
# saves the agent a page of node code that it gets wrong first: data maps read as sRGB, a normal
# map without its Normal Map node, patterns that stretch, the Sky Texture renamed in 5.x.

# The inputs of a shader that a texture goes to, by `into`, as the shaders name them.
_TEX_INPUTS = {"color": ("Base Color", "Color"), "roughness": ("Roughness",),
               "metal": ("Metallic",), "normal": ("Normal",), "bump": ("Normal",),
               "alpha": ("Alpha",)}
# Other names an agent gives an input.
_TEX_ALIASES = {"base color": "color", "base_color": "color", "metallic": "metal",
                "height": "bump", "opacity": "alpha"}
# Maps of numbers, not colors: read as stored (Non-Color). Through sRGB a roughness of 0.5
# would come out as 0.21, and a normal map would bend every normal. Alpha too: the alpha of an
# image is the same in every color space, and a mask without alpha is a gray to read as is.
_TEX_DATA = ("roughness", "metal", "normal", "bump", "alpha")
# Bump node: (distance, strength). A height of 0 to 1 is a relief this deep, in units of the
# mesh. Blender's default of 1 mm hardly shows on a pattern of 5 per unit.
_TEX_BUMP = (0.02, 1.0)
# The ramp of noise() spans this part of its value: the noise is rarely below 0.3 or above 0.7,
# a ramp from 0 to 1 would show the two colors mixed to a gray.
_TEX_NOISE_SPAN = (0.3, 0.7)
# The mean color of an image for look --fast is read only from images up to this many pixels:
# a bigger one costs more time than the hint is worth.
_TEX_MEAN_PIXELS = 1 << 20
# The physical sky, by its name in Blender 5 and in 4.x (Nishita).
_SKY_TYPES = ('MULTIPLE_SCATTERING', 'NISHITA')
# The physical sky is as bright as real daylight: at strength 1 the Standard view that
# render_setup() sets shows it white, and every lit thing too. It is multiplied by this first,
# so that strength 1 is a blue sky over a lit ground, in Standard as in AgX.
_SKY_EXPOSURE = 0.03


def _tex_into(into):
    """The input a texture goes to: color roughness metal normal bump alpha."""
    name = str(into).lower().strip()
    name = _TEX_ALIASES.get(name, name)
    if name not in _TEX_INPUTS:
        raise ValueError("no input {!r} for a texture, use: {:s}".format(
            into, " ".join(_TEX_INPUTS)))
    return name


def _tex_slot(into):
    """The input a texture takes: a normal map and a bump both feed Normal, one replaces the
    other."""
    return "normal" if into in ("normal", "bump") else into


def _tex_material(target):
    """The material itself, the active one of an object, or the one of a name: a new white
    pbr() if there is none, so that add("plane", texture("Wood", "wood.jpg")) works."""
    if isinstance(target, bpy.types.Material):
        return target
    if isinstance(target, bpy.types.Object):
        if target.active_material is None:
            raise ValueError("{:s} has no material to put a texture into".format(target.name))
        return target.active_material
    if isinstance(target, str):
        return bpy.data.materials.get(target) or pbr(target, "#ffffff")
    raise TypeError("{!r} is no material, object or name of a material".format(target))


def _tex_socket(sockets, identifier):
    """A socket by its identifier: the inputs of a Mix node share their names (three A)."""
    return next(socket for socket in sockets if socket.identifier == identifier)


def _tex_node(tree, kind, slot, **settings):
    """A new node of the texture of an input, marked with it: the next texture of that input
    removes it first, so a step that runs again stacks no nodes."""
    node = tree.nodes.new(kind)
    node["aif_into"] = slot
    for name, value in settings.items():
        setattr(node, name, value)
    return node


def _tex_toon(emission):
    """(ramp, diffuse BSDF) when the Emission node ends a toon() material, else None. toon():
    diffuse light -> Shader to RGB -> a ramp of the shadow and the lit color -> Emission, with
    the Multiply node of a texture before the Emission once it has one."""
    socket = emission.inputs["Color"]
    node = socket.links[0].from_node if socket.is_linked else None
    if node is not None and node.type == 'MIX' and node.get("aif_into") == "color":
        socket = _tex_socket(node.inputs, "A_Color")
        node = socket.links[0].from_node if socket.is_linked else None
    if node is None or node.type != 'VALTORGB' or not node.inputs[0].is_linked:
        return None
    to_rgb = node.inputs[0].links[0].from_node
    if to_rgb.type != 'SHADERTORGB' or not to_rgb.inputs[0].is_linked:
        return None
    return node, to_rgb.inputs[0].links[0].from_node


def _tex_toon_color(tree, ramp, emission):
    """The input for the color of a toon() material. The texture is its lit color, the shadow
    keeps the share of the lit color it had: the ramp gives white and that share, a Multiply
    node mixes in the texture. Run again, the ramp gives the same."""
    elements = ramp.color_ramp.elements
    shadow, lit = elements[0], elements[-1]
    share = [min(1.0, dark / light) if light > 1e-6 else 1.0
             for dark, light in zip(shadow.color[:3], lit.color[:3])]
    shadow.color = (*share, 1.0)
    lit.color = (1.0, 1.0, 1.0, 1.0)
    mix = _tex_node(tree, "ShaderNodeMix", "color", data_type='RGBA', blend_type='MULTIPLY')
    _tex_socket(mix.inputs, "Factor_Float").default_value = 1.0
    tree.links.new(ramp.outputs[0], _tex_socket(mix.inputs, "A_Color"))
    tree.links.new(_tex_socket(mix.outputs, "Result_Color"), emission.inputs["Color"])
    return _tex_socket(mix.inputs, "B_Color")


def _tex_target(mat, into, drop=True):
    """(node tree, input socket) that a texture of `into` goes to, once the nodes of the texture
    that went there before are removed. The input is on the first shader behind the Material
    Output that has it: a Principled BSDF, the Emission of flat(), a BSDF in a Mix Shader.
    drop=False: the nodes stay (rust() goes over them)."""
    tree = _nodes(mat)
    outputs = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL']
    out = next((node for node in outputs if node.is_active_output),
               outputs[0] if outputs else None)
    if out is None or not out.inputs["Surface"].is_linked:
        raise ValueError("material {:s} has no shader at its Material Output: make it with "
                         "pbr(), toon() or flat()".format(mat.name))
    first = out.inputs["Surface"].links[0].from_node
    toon = _tex_toon(first) if first.type == 'EMISSION' else None
    slot = _tex_slot(into)
    if toon is not None and into == "color":
        if drop:
            _tex_drop(tree, slot)
        return tree, _tex_toon_color(tree, toon[0], first)
    # The shaders behind the output, the nearest first; of toon() its diffuse BSDF (a bump
    # there shades the steps of light).
    shaders, todo = [], [toon[1]] if toon else []
    todo.append(first)
    while todo:
        node = todo.pop(0)
        if node not in shaders:
            shaders.append(node)
            todo += [link.from_node for socket in node.inputs if socket.type == 'SHADER'
                     for link in socket.links]
    for node in shaders:
        socket = next((s for s in node.inputs if s.name in _TEX_INPUTS[into] and s.enabled),
                      None)
        if socket is not None:
            if drop:
                _tex_drop(tree, slot)
            return tree, socket
    raise ValueError("material {:s}: {:s} has no input for {:s}".format(
        mat.name, first.name, into) + (", flat() is unlit: color only"
                                       if first.type == 'EMISSION' and not toon else ""))


def _tex_drop(tree, slot):
    """Remove the nodes of the texture that fed the input before."""
    for node in [node for node in tree.nodes if node.get("aif_into") == slot]:
        tree.nodes.remove(node)


def _tex_scale(scale):
    """(x, y, z) of a scale given as a number or as (x, y) or (x, y, z)."""
    if isinstance(scale, (int, float)):
        return (float(scale),) * 3
    values = [float(value) for value in scale]
    if len(values) not in (2, 3):
        raise ValueError("scale is a number, (x, y) or (x, y, z), not {!r}".format(scale))
    return tuple(values + [1.0] * (3 - len(values)))


def _tex_coords(tree, slot, source, scale=1.0):
    """The output of a Texture Coordinate node (UV, Object ...), scaled by a Mapping node."""
    coords = _tex_node(tree, "ShaderNodeTexCoord", slot)
    vector = coords.outputs[source]
    if _tex_scale(scale) != (1.0, 1.0, 1.0):
        mapping = _tex_node(tree, "ShaderNodeMapping", slot)
        mapping.inputs["Scale"].default_value = _tex_scale(scale)
        tree.links.new(vector, mapping.inputs["Vector"])
        vector = mapping.outputs["Vector"]
    return vector


def _tex_feed(tree, value, socket, into, invert=False):
    """Link the texture to the input: a normal map through a Normal Map node, a height through
    a Bump node, the rest as it is."""
    slot = _tex_slot(into)
    if into == "normal":
        node = _tex_node(tree, "ShaderNodeNormalMap", slot)
        tree.links.new(value, node.inputs["Color"])
        value = node.outputs["Normal"]
    elif into == "bump":
        node = _tex_node(tree, "ShaderNodeBump", slot, invert=invert)
        node.inputs["Distance"].default_value, node.inputs["Strength"].default_value = _TEX_BUMP
        tree.links.new(value, node.inputs["Height"])
        value = node.outputs["Normal"]
    tree.links.new(value, socket)


def _principled(mat):
    """The Principled BSDF of a material pbr() made."""
    return next(node for node in _nodes(mat).nodes if node.type == 'BSDF_PRINCIPLED')


def glass(name, color="#ffffff", roughness=0.0, ior=1.45):
    """Clear glass, tinted by color, frosted by roughness. EEVEE needs ray tracing for it: it
    is turned on. Returns the material."""
    mat = pbr(name, color, roughness)
    bsdf = _principled(mat)
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    bsdf.inputs["IOR"].default_value = ior
    if hasattr(mat, "use_raytrace_refraction"):
        mat.use_raytrace_refraction = True
    eevee = bpy.context.scene.eevee
    if hasattr(eevee, "use_raytracing"):
        eevee.use_raytracing = True
    # Workbench (look --fast) shows it see-through too.
    mat.diffuse_color = (*col(color), 0.3)
    return mat


# Base colors of metals (linear), as measured: metal("Ring", "gold").
METALS = {"silver": (0.972, 0.960, 0.915), "gold": (1.0, 0.766, 0.336),
          "copper": (0.955, 0.638, 0.538), "brass": (0.910, 0.778, 0.423),
          "iron": (0.560, 0.570, 0.580), "steel": (0.630, 0.620, 0.600),
          "aluminium": (0.913, 0.922, 0.924), "aluminum": (0.913, 0.922, 0.924),
          "chrome": (0.550, 0.556, 0.554)}


def metal(name, color="silver", roughness=0.25):
    """Metal: color one of METALS (silver gold copper brass iron steel aluminium chrome) or any
    color; roughness 0 a mirror, 0.5 brushed. Returns the material."""
    if isinstance(color, str) and color.lower() in METALS:
        color = _hex(METALS[color.lower()])
    return pbr(name, color, roughness, metallic=1.0)


def plastic(name, color, roughness=0.35, coat=0.0):
    """Plastic: a lit color with a soft shine; coat 0 to 1: a clear lacquer on top. Returns the
    material."""
    mat = pbr(name, color, roughness)
    _principled(mat).inputs["Coat Weight"].default_value = coat
    return mat


def fabric(name, color, roughness=1.0):
    """Cloth: no shine, a soft sheen at grazing angles. Returns the material."""
    mat = pbr(name, color, roughness)
    bsdf = _principled(mat)
    bsdf.inputs["Sheen Weight"].default_value = 1.0
    bsdf.inputs["Sheen Roughness"].default_value = 0.5
    return mat


def skin(name, tone="#e0ac8a", roughness=0.45):
    """Skin: light goes in under the surface and comes out red (subsurface scattering, a few
    millimeters). Returns the material."""
    mat = pbr(name, tone, roughness)
    bsdf = _principled(mat)
    bsdf.inputs["Subsurface Weight"].default_value = 1.0
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.2, 0.1)
    bsdf.inputs["Subsurface Scale"].default_value = 0.01
    return mat


def cel(ob, color, shadow=None, outline=0.02, split=0.35):
    """The cartoon look on an object: toon() colors (shadow None: the color darker) as its only
    material "Cel Name", and an ink() outline that wide (0: none). Returns it."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("cel: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if shadow is None:
        shadow = _hex([c * 0.3 for c in col(color)])
    mat = toon("Cel " + ob.name, color, shadow, split)
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    if outline:
        ink(ob, outline)
    elif ob.modifiers.get("Ink") is not None:
        ob.modifiers.remove(ob.modifiers["Ink"])
    return ob


def wood(mat, scale=3, colors=("#c8996b", "#8a5a35"), distortion=4, into="color"):
    """Wood: growth rings (scale of them per unit of the mesh) along its X, light to dark,
    distortion bends them. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexWave", into, scale)
    node.wave_type = 'RINGS'
    node.rings_direction = 'X'
    node.inputs["Distortion"].default_value = distortion
    node.inputs["Detail"].default_value = 3
    node.inputs["Detail Scale"].default_value = 1.5
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Fac"], colors, 0.0, 1.0), socket, into)
    return mat


def marble(mat, scale=1, colors=("#f2efe9", "#4e4943"), veins=0.5, into="color"):
    """Marble: the first color with veins of the second, veins 0 thin to 1 wide. Returns the
    material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("marble: two colors, the stone and its veins")
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexWave", into,
                                                       0.9 * scale)
    node.wave_type = 'BANDS'
    node.bands_direction = 'DIAGONAL'
    # Bands bent so far that they wander and branch like veins.
    node.inputs["Distortion"].default_value = 22
    node.inputs["Detail"].default_value = 10
    node.inputs["Detail Scale"].default_value = 0.7
    node.inputs["Detail Roughness"].default_value = 0.6
    width = 0.015 + 0.1 * min(max(veins, 0.0), 1.0)
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Fac"], colors[::-1], 0.0, width),
              socket, into)
    return mat


def _mix(tree, kind, factor, a, b, slot):
    """A Mix node of RGBA or FLOAT from a (socket or value) to b by factor. Its output."""
    node = _tex_node(tree, "ShaderNodeMix", slot)
    node.data_type = kind
    sockets = {s.identifier: s for s in node.inputs if s.enabled}
    suffix = "Color" if kind == 'RGBA' else "Float"
    tree.links.new(factor, sockets["Factor_Float"])
    for name, value in (("A_" + suffix, a), ("B_" + suffix, b)):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, sockets[name])
        else:
            sockets[name].default_value = value
    return next(s for s in node.outputs if s.enabled)


def rust(mat, amount=0.5, color="#8b4a2b", scale=3):
    """Rust over what the material is: patches of the color (and darker) covering about amount
    of it (0 to 1; 0 takes the rust away), rough where they are. Returns the material."""
    mat = _tex_material(mat)
    tree, base = _tex_target(mat, "color", drop=False)
    try:
        _tree, rough = _tex_target(mat, "roughness", drop=False)
    except ValueError:
        # toon() and flat() have no roughness: the color alone.
        rough = None
    # Rust that is there: what it covered goes back to its input.
    for node in [n for n in tree.nodes if n.get("aif_into") == "rust"]:
        target = {"color": base, "roughness": rough}.get(node.get("aif_rust_of"))
        if target is not None:
            first = next(s for s in node.inputs if s.enabled and s.identifier.startswith("A_"))
            if first.is_linked:
                tree.links.new(first.links[0].from_socket, target)
            else:
                target.default_value = first.default_value
    _tex_drop(tree, "rust")
    if amount <= 0:
        return mat
    slot = "rust"
    pattern = _tex_node(tree, "ShaderNodeTexNoise", slot)
    pattern.inputs["Scale"].default_value = scale
    pattern.inputs["Detail"].default_value = 8
    pattern.inputs["Roughness"].default_value = 0.65
    tree.links.new(_tex_coords(tree, slot, "Object"), pattern.inputs["Vector"])
    # Noise is mostly 0.3 to 0.7: amount moves where rust begins across that.
    edge = 0.7 - 0.4 * min(amount, 1.0)
    mask = _tex_ramp(tree, slot, pattern.outputs["Fac"], [(0, 0, 0, 1), (1, 1, 1, 1)],
                     edge - 0.02, edge + 0.02)
    dark = [c * 0.45 for c in col(color)]
    tint = _tex_ramp(tree, slot, pattern.outputs["Fac"], [(*dark, 1), (*col(color), 1)],
                     0.35, 0.75)
    for socket, kind, value, of in ((base, 'RGBA', tint, "color"),
                                    (rough, 'FLOAT', 0.9, "roughness")):
        if socket is None:
            continue
        source = socket.links[0].from_socket if socket.is_linked else \
            (tuple(socket.default_value) if kind == 'RGBA' else socket.default_value)
        out = _mix(tree, kind, mask, source, value, slot)
        out.node["aif_rust_of"] = of
        tree.links.new(out, socket)
    return mat


def decal(target, image, at, size=0.5, name="Decal"):
    """A picture stuck on the surface of target at the point nearest to `at` (x, y, z in the
    world): a plane size meters across its longer side, turned to the surface with the top of
    the picture up, 0.5 mm off it, its alpha see-through, casting no shadow. A child of
    target: it moves with it. image: a file or a loaded image. Returns it."""
    target = _object_of(target, "target")
    if target.type != 'MESH':
        raise ValueError("decal: {:s} is a {:s}, not a mesh".format(target.name, target.type))
    picture = image if isinstance(image, bpy.types.Image) else _tex_image(image)
    bpy.context.view_layer.update()
    shown = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
    world = shown.matrix_world.copy()
    found, where, normal, _index = shown.closest_point_on_mesh(world.inverted() @ Vector(at))
    if not found:
        raise ValueError("decal: {:s} has no surface".format(target.name))
    point = world @ where
    normal = (world.inverted().transposed().to_3x3() @ normal).normalized()
    # The top of the picture: up in the world laid onto the surface; +Y on a floor or ceiling.
    up = Vector((0.0, 0.0, 1.0)) if abs(normal.z) < 0.99 else Vector((0.0, 1.0, 0.0))
    up = (up - normal * up.dot(normal)).normalized()
    side = up.cross(normal)
    width, height = picture.size
    aspect = height / width if width and height else 1.0
    w, h = (size, size * aspect) if aspect <= 1 else (size / aspect, size)
    data = bpy.data.meshes.new(name)
    data.from_pydata([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0),
                      (-w / 2, h / 2, 0)], [], [(0, 1, 2, 3)])
    data.uv_layers.new(name="UVMap").data.foreach_set("uv", (0, 0, 1, 0, 1, 1, 0, 1))
    mat, tree = material("Decal " + picture.name)
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = picture
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
    tree.links.new(bsdf.outputs[0], out.inputs[0])
    mean = _tex_mean(picture)
    if mean is not None:
        mat.diffuse_color = (*mean, 1.0)
    ob = _shape_object(name, data, mat)
    ob.matrix_world = Matrix.Translation(point + normal * 0.0005) @ \
        Matrix((side, up, normal)).transposed().to_4x4()
    ob.visible_shadow = False
    parent(ob, target)
    return ob


# bake_textures(): what each kind bakes, (type, pass filter, as data).
BAKE_KINDS = {"color": ('DIFFUSE', {'COLOR'}, False), "roughness": ('ROUGHNESS', set(), True),
              "normal": ('NORMAL', set(), True), "emission": ('EMIT', set(), False)}


def bake_textures(ob, folder="out/textures", size=1024, kinds=("color", "roughness", "normal")):
    """The materials of ob (nodes, patterns) baked into image files: folder/Name_color.png ...
    (kinds: color roughness normal emission), size pixels a side, by Cycles, with a UV map
    made when it has none. Makes the material "Name baked" of these files, for export and
    game engines. Returns {kind: path}."""
    import io
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("bake_textures: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    materials = [slot.material for slot in ob.material_slots if slot.material is not None]
    if not materials:
        raise ValueError("bake_textures: {:s} has no material to bake".format(ob.name))
    kinds = [kinds] if isinstance(kinds, str) else list(kinds)
    unknown = [kind for kind in kinds if kind not in BAKE_KINDS]
    if unknown or not kinds:
        raise ValueError("bake_textures: kinds are {:s}, not {!r}".format(
            " ".join(BAKE_KINDS), unknown or kinds))
    if not isinstance(size, int) or not 16 <= size <= 8192:
        raise ValueError("bake_textures: size is 16 to 8192 pixels, not {!r}".format(size))
    if not ob.data.uv_layers:
        uv(ob, "smart")
    folder = os.path.abspath(str(folder))
    os.makedirs(folder, exist_ok=True)
    scene = bpy.context.scene
    saved = (scene.render.engine, scene.cycles.samples)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 4
    paths, made = {}, []
    try:
        for kind in kinds:
            bake_type, passes, data = BAKE_KINDS[kind]
            image = bpy.data.images.new("{:s} {:s}".format(ob.name, kind), size, size,
                                        is_data=data)
            made.append(image)
            nodes = []
            for mat in materials:
                tree = _nodes(mat)
                node = tree.nodes.new("ShaderNodeTexImage")
                node.image = image
                tree.nodes.active = node
                nodes.append((tree, node))
            try:
                params = dict(type=bake_type, margin=8, use_clear=True)
                if passes:
                    params["pass_filter"] = passes
                # Its "Info: Baking map saved to internal image" goes to stdout, into the
                # agent's output: not about the files, which are saved below.
                with contextlib.redirect_stdout(io.StringIO()):
                    op("object.bake", ob, **params)
            finally:
                for tree, node in nodes:
                    tree.nodes.remove(node)
            path = os.path.join(folder, "{:s}_{:s}.png".format(bpy.path.clean_name(ob.name),
                                                                kind))
            image.filepath_raw = path
            image.file_format = 'PNG'
            image.save()
            paths[kind] = path
    finally:
        scene.render.engine, scene.cycles.samples = saved
        bpy.data.batch_remove(made)
    baked = pbr(ob.name + " baked", "#ffffff")
    for kind, path in paths.items():
        if kind != "emission":
            texture(baked, path, kind)
    return paths

# -----------------------------------------------------------------------------
# Wave 30: colors by temperature and palettes that go together. An agent writes "#ffaa55" for
# a warm lamp and five colors at random for a scene; these give the physical color of a light
# and colors spread evenly as the eye sees them (Oklab).

def _kelvin_linear(k):
    """Linear RGB of a black body at k Kelvin (the Planckian locus by Kim et al.), its largest
    channel 1."""
    t = min(max(float(k), 1667.0), 25000.0)
    if t <= 4000:
        x = -0.2661239e9 / t ** 3 - 0.2343589e6 / t ** 2 + 0.8776956e3 / t + 0.179910
    else:
        x = -3.0258469e9 / t ** 3 + 2.1070379e6 / t ** 2 + 0.2226347e3 / t + 0.240390
    if t <= 2222:
        y = -1.1063814 * x ** 3 - 1.34811020 * x ** 2 + 2.18555832 * x - 0.20219683
    elif t <= 4000:
        y = -0.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x ** 3 - 5.87338670 * x ** 2 + 3.75112997 * x - 0.37001483
    big_x, big_z = x / y, (1.0 - x - y) / y
    rgb = [max(0.0, 3.2404542 * big_x - 1.5371385 - 0.4985314 * big_z),
           max(0.0, -0.9692660 * big_x + 1.8760108 + 0.0415560 * big_z),
           max(0.0, 0.0556434 * big_x - 0.2040259 + 1.0572252 * big_z)]
    top = max(rgb)
    return tuple(c / top for c in rgb)


def _kelvin_of(value):
    """The temperature of a color given as one: 3200 or "3200K". None for any other color."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        k = float(value)
    elif isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[kK]\s*", value)
        if not match:
            return None
        k = float(match.group(1))
    else:
        return None
    if not 1000 <= k <= 40000:
        raise ValueError("a color temperature is 1000 to 40000 Kelvin, not {!r}".format(value))
    return k


def kelvin(k):
    """The color of light at k Kelvin, as "#rrggbb": 1900 a candle, 2700 a bulb, 3200 studio,
    5500 the sun at noon, 6500 white daylight, 10000 blue sky. Anything that takes a color
    takes 3200 or "3200K" as well."""
    value = _kelvin_of(k)
    if value is None:
        raise ValueError("kelvin: a number of Kelvin, 1000 to 40000, not {!r}".format(k))
    return _hex(_kelvin_linear(value))


def _oklab(rgb):
    """Oklab (L, a, b) of linear RGB."""
    r, g, b = rgb
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def _oklab_rgb(lab):
    """Linear RGB of Oklab, maybe outside 0 to 1."""
    big_l, a, b = lab
    l_ = (big_l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (big_l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (big_l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _oklch_hex(lightness, chroma, hue):
    """"#rrggbb" of OkLCh, its chroma lowered until the color is one a screen shows."""
    lightness = min(max(lightness, 0.0), 1.0)
    angle = math.radians(hue)
    low, high = 0.0, chroma
    for _step in range(24):
        rgb = _oklab_rgb((lightness, high * math.cos(angle), high * math.sin(angle)))
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            break
        middle = (low + high) / 2
        rgb = _oklab_rgb((lightness, middle * math.cos(angle), middle * math.sin(angle)))
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            low = middle
        else:
            high = middle
    else:
        rgb = _oklab_rgb((lightness, low * math.cos(angle), low * math.sin(angle)))
    return _hex([min(max(c, 0.0), 1.0) for c in rgb])


# palette(): named palettes, dark to light or around the wheel, as anchors spread to n.
PALETTES = {
    "warm": ("#5c1a1b", "#b33f2d", "#e07a3f", "#f2b84b", "#f7e3a1"),
    "cool": ("#0b2545", "#1d4e89", "#2a7f9e", "#61a5c2", "#c6e2f0"),
    "pastel": ("#f4b6c2", "#f9d5a7", "#fdf1b8", "#b8e0d2", "#b5c7ed", "#d6b8e8"),
    "earth": ("#3b2a20", "#6b4f3a", "#9c7a54", "#c2a878", "#7d8b5a"),
    "neon": ("#ff2bd6", "#8f2bff", "#2b6bff", "#00f0ff", "#39ff14"),
    "ocean": ("#03256c", "#1768ac", "#06bee1", "#7fd8e6", "#e0f7f4"),
    "forest": ("#1b2f1e", "#2f5233", "#4f7942", "#94b49f", "#d6c9a5"),
    "sunset": ("#2d1b4e", "#7b2d6b", "#d1495b", "#f08a4b", "#f9c56b"),
    "gray": ("#1a1a1a", "#555555", "#8c8c8c", "#c4c4c4", "#f0f0f0"),
}
# Harmonies of one color: turns of its hue, degrees, used in turn; lightness shifts per round.
_HARMONIES = {"analogous": None, "complementary": (0, 180), "triadic": (0, 120, 240),
              "split": (0, 150, 210), "shades": None}


def palette(name="warm", n=5, harmony="analogous"):
    """n colors that go together, as "#rrggbb": a named palette (warm cool pastel earth neon
    ocean forest sunset gray) spread to n colors, or around a color "#rrggbb" by harmony:
    analogous (neighbor hues), complementary (and the opposite hue), triadic (three hues apart),
    split (the two beside the opposite), shades (one hue, light to dark). Returns a list."""
    if not isinstance(n, int) or not 1 <= n <= 64:
        raise ValueError("palette: n is 1 to 64 colors, not {!r}".format(n))
    key = str(name).lower().strip()
    if key in PALETTES:
        anchors = [_oklab(col(c)) for c in PALETTES[key]]
        colors = []
        for i in range(n):
            place = (len(anchors) - 1) * (i / (n - 1) if n > 1 else 0.5)
            low = min(int(place), len(anchors) - 2)
            share = place - low
            lab = [a + (b - a) * share for a, b in zip(anchors[low], anchors[low + 1])]
            colors.append(_hex([min(max(c, 0.0), 1.0) for c in _oklab_rgb(lab)]))
        return colors
    try:
        base = col(name)
    except ValueError:
        raise ValueError("palette: no palette {!r}, use {:s} or a color \"#rrggbb\"".format(
            name, " ".join(PALETTES))) from None
    if harmony not in _HARMONIES:
        raise ValueError("palette: harmony is {:s}, not {!r}".format(" ".join(_HARMONIES),
                                                                    harmony))
    lightness, a, b = _oklab(base)
    chroma, hue = math.hypot(a, b), math.degrees(math.atan2(b, a))
    if harmony == "shades":
        top, bottom = 0.93, 0.25
        return [_oklch_hex(top - (top - bottom) * (i / (n - 1) if n > 1 else 0.5), chroma, hue)
                for i in range(n)]
    if harmony == "analogous":
        return [_oklch_hex(lightness, chroma, hue + 20.0 * (i - (n - 1) / 2)) for i in range(n)]
    turns = _HARMONIES[harmony]
    colors = []
    for i in range(n):
        rounds = i // len(turns)
        # Later rounds: lighter, darker, lighter ...: the same hues, told apart.
        shift = 0.0 if rounds == 0 else 0.12 * ((rounds + 1) // 2) * (1 if rounds % 2 else -1)
        colors.append(_oklch_hex(lightness + shift, chroma, hue + turns[i % len(turns)]))
    return colors


# -----------------------------------------------------------------------------
# Wave 30: node trees from text. Built by hand, a node tree is twenty lines of nodes.new,
# inputs by index and links that break when a socket is renamed. nodes() reads lines that name
# each node and what goes into it, parsed (not run) as Python, with errors by line.

# The words before the short name of a node type: ShaderNodeTexNoise is Noise and TexNoise.
_NODE_PREFIXES = ("ShaderNode", "GeometryNode", "FunctionNode", "CompositorNode", "TextureNode",
                  "Node")
# Which of the types of one short name a tree takes first.
_NODE_ORDER = {"ShaderNodeTree": ("ShaderNode", "Node"),
               "GeometryNodeTree": ("GeometryNode", "FunctionNode", "ShaderNode", "Node"),
               "CompositorNodeTree": ("CompositorNode", "Node"),
               "TextureNodeTree": ("TextureNode", "Node")}
# Short names that are not the class name cut short.
_NODE_ALIASES = {"principled": "ShaderNodeBsdfPrincipled", "colorramp": "ShaderNodeValToRGB",
                 "ramp": "ShaderNodeValToRGB", "coords": "ShaderNodeTexCoord",
                 "texcoord": "ShaderNodeTexCoord", "input": "NodeGroupInput",
                 "groupinput": "NodeGroupInput", "groupoutput": "NodeGroupOutput",
                 "volume": "ShaderNodeVolumePrincipled",
                 "principledvolume": "ShaderNodeVolumePrincipled"}
# The output of a tree, by what owns it.
_NODE_OUTPUTS = {"material": "ShaderNodeOutputMaterial", "world": "ShaderNodeOutputWorld",
                 "light": "ShaderNodeOutputLight", "group": "NodeGroupOutput"}
# Inputs that take a data-block, by name in the text.
_NODE_IDS = {'OBJECT': "objects", 'COLLECTION': "collections", 'MATERIAL': "materials",
             'IMAGE': "images", 'TEXTURE': "textures"}
# Keywords that are neither an input nor a property of the node.
_NODE_SPECIAL = ("stops", "data")
_node_types = {}


def _node_index():
    """{short name: [bl_idname, ...]} of every node type, built once."""
    if not _node_types:
        for name in dir(bpy.types):
            cls = getattr(bpy.types, name, None)
            try:
                if cls is None or not issubclass(cls, bpy.types.Node):
                    continue
            except TypeError:
                continue
            keys = {name.lower()}
            for prefix in _NODE_PREFIXES:
                rest = name[len(prefix):]
                if name.startswith(prefix) and rest[:1].isupper():
                    keys.add(rest.lower())
                    for sub in ("Tex", "Bsdf"):
                        if prefix == "ShaderNode" and rest.startswith(sub) and \
                                rest[len(sub):len(sub) + 1].isupper():
                            keys.add(rest[len(sub):].lower())
                    break
            for key in keys:
                _node_types.setdefault(key, []).append(name)
    return _node_types


def _node_type(tree, owner, word, line):
    """The bl_idname of the node type a word names in this tree."""
    key = word.replace("_", "").lower()
    if key == "output":
        return _NODE_OUTPUTS[owner] if owner in _NODE_OUTPUTS else (
            "CompositorNodeComposite" if tree.bl_idname == "CompositorNodeTree" else
            "NodeGroupOutput")
    if key in _NODE_ALIASES:
        return _NODE_ALIASES[key]
    index = _node_index()
    found = index.get(key)
    if not found:
        import difflib
        close = difflib.get_close_matches(key, list(index), 4)
        raise ValueError("nodes: line {:d}: no node type {!r}{:s}".format(
            line, word, ", close: " + ", ".join(close) if close else ""))
    order = _NODE_ORDER.get(tree.bl_idname, ("Node",))

    def rank(name):
        prefix = next((p for p in _NODE_PREFIXES if name.startswith(p)), "")
        return order.index(prefix) if prefix in order else len(order)
    return min(found, key=lambda name: (rank(name), name != word, len(name)))


def _node_tree_of(target):
    """(node tree, owner kind, material or None) for nodes(): a material (or its name, made if
    new), a world, an object's active material, a node group."""
    if isinstance(target, str):
        target = bpy.data.materials.get(target) or bpy.data.materials.new(target)
    if isinstance(target, bpy.types.Object):
        if target.active_material is None:
            raise ValueError("nodes: {:s} has no material".format(target.name))
        target = target.active_material
    if isinstance(target, bpy.types.Material):
        return _nodes(target), "material", target
    if isinstance(target, bpy.types.World):
        return _nodes(target), "world", None
    if isinstance(target, bpy.types.Light):
        return _nodes(target), "light", None
    if isinstance(target, bpy.types.NodeTree):
        return target, "group", None
    raise TypeError("nodes: {!r} is no material, world, object or node group".format(target))


def _node_socket(sockets, key, line, node, side):
    """The enabled socket of a name (spaces as _, any case) or identifier."""
    want = key.replace("_", " ").lower()
    for socket in sockets:
        if socket.enabled and (socket.name.lower() == want or socket.identifier.lower() ==
                               key.lower()):
            return socket
    shown = [s.name for s in sockets if s.enabled]
    raise ValueError("nodes: line {:d}: {:s} has no {:s} {!r}{:s}; it has: {:s}".format(
        line, node.name, side, key, " with these settings" if any(
            s.name.lower() == want for s in sockets) else "", ", ".join(
            dict.fromkeys(name.replace(" ", "_") for name in shown))))


def _node_ref(expr, made, line):
    """The output socket an expression names (noise, noise.Fac, noise[1], noise["Fac"]), or
    None when it names no node."""
    import ast
    if isinstance(expr, ast.Name):
        name, pick = expr.id, None
    elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        name, pick = expr.value.id, expr.attr
    elif isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name):
        index = expr.slice.value if isinstance(expr.slice, ast.Constant) else None
        name, pick = expr.value.id, index
    else:
        return None
    if name not in made:
        if isinstance(expr, ast.Name) and name in ("True", "False", "None"):
            return None
        raise ValueError("nodes: line {:d}: no node {!r} above this line{:s}".format(
            line, name, "; nodes so far: " + ", ".join(made) if made else ""))
    node = made[name]
    outputs = [s for s in node.outputs if s.enabled]
    if pick is None:
        if not outputs:
            raise ValueError("nodes: line {:d}: {:s} has no output".format(line, name))
        return outputs[0]
    if isinstance(pick, int):
        if not 0 <= pick < len(outputs):
            raise ValueError("nodes: line {:d}: {:s} has {:d} outputs, not [{:d}]".format(
                line, name, len(outputs), pick))
        return outputs[pick]
    return _node_socket(node.outputs, str(pick), line, node, "output")


def _node_value(expr, made, line):
    """("link", socket or [sockets]) or ("value", Python value) of an argument."""
    import ast
    socket = _node_ref(expr, made, line)
    if socket is not None:
        return "link", socket
    if isinstance(expr, (ast.List, ast.Tuple)):
        refs = [_node_ref(item, made, line) for item in expr.elts]
        if refs and all(refs):
            return "link", refs
    try:
        return "value", ast.literal_eval(expr)
    except ValueError:
        raise ValueError("nodes: line {:d}: {:s} is no value: numbers, (x, y, z), \"#rrggbb\", "
                         "\"text\" or a node above".format(line, ast.unparse(expr))) from None


def _node_gray(value):
    """True for a number that is a gray (linear, as it is), not a temperature of 1000 K up."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and \
        not 1000 <= value <= 40000


def _node_set_input(tree, socket, kind, value, line, node):
    """Link or set an input."""
    if kind == "link":
        sources = value if isinstance(value, list) else [value]
        if len(sources) > 1 and not socket.is_multi_input:
            raise ValueError("nodes: line {:d}: {:s}.{:s} takes one link, not {:d}".format(
                line, node.name, socket.name, len(sources)))
        for source in sources:
            if source.type == 'SHADER' and socket.type != 'SHADER':
                raise ValueError("nodes: line {:d}: a shader ({:s}.{:s}) can not go into "
                                 "{:s}.{:s}, a {:s}".format(
                                     line, source.node.name, source.name, node.name,
                                     socket.name, socket.type.lower()))
            tree.links.new(source, socket)
        return
    if not hasattr(socket, "default_value"):
        raise ValueError("nodes: line {:d}: {:s}.{:s} takes a link, not a value".format(
            line, node.name, socket.name))
    try:
        if socket.type == 'RGBA':
            if _node_gray(value):
                value = (float(value),) * 3 + (1.0,)
            elif isinstance(value, (tuple, list)) and len(value) == 4:
                value = (*col(value[:3]), float(value[3]))
            else:
                value = (*col(value), 1.0)
        elif socket.type == 'VECTOR' and isinstance(value, (int, float)):
            value = (float(value),) * len(socket.default_value)
        elif socket.type in _NODE_IDS and isinstance(value, str):
            found = getattr(bpy.data, _NODE_IDS[socket.type]).get(value)
            if found is None:
                raise ValueError("no {:s} {!r}".format(socket.type.lower(), value))
            value = found
        socket.default_value = value
    except (TypeError, ValueError) as error:
        raise ValueError("nodes: line {:d}: {:s}.{:s} ({:s}) can not be {!r}: {}".format(
            line, node.name, socket.name, socket.type.lower(), value, error)) from None


def _node_set_property(node, key, value, line):
    """Set a property of the node: operation="multiply", image="file.png", node_tree="Name"."""
    prop = node.bl_rna.properties[key]
    if prop.type == 'ENUM' and isinstance(value, str):
        items = prop.enum_items.keys()
        match = next((item for item in items if item.lower() == value.lower().replace(" ", "_")),
                     None)
        if match is None:
            import difflib
            close = difflib.get_close_matches(value.upper(), items, 3, 0.5)
            raise ValueError("nodes: line {:d}: {:s}.{:s} is not {!r}: {:s}".format(
                line, node.name, key, value, "close: " + " ".join(close) if close else
                "one of " + " ".join(items[:12]) + (" ..." if len(items) > 12 else "")))
        value = match
    elif prop.type == 'POINTER' and isinstance(value, str):
        kind = prop.fixed_type.identifier
        if kind == "Image":
            value = _tex_image(value, False) if os.path.isfile(
                os.path.abspath(bpy.path.abspath(value))) or not bpy.data.images.get(value) \
                else bpy.data.images[value]
        else:
            data = {"Object": bpy.data.objects, "NodeTree": bpy.data.node_groups,
                    "Material": bpy.data.materials, "Collection": bpy.data.collections,
                    "Text": bpy.data.texts}.get(kind)
            if data is None or data.get(value) is None:
                raise ValueError("nodes: line {:d}: no {:s} {!r} for {:s}.{:s}".format(
                    line, kind, value, node.name, key))
            value = data[value]
    try:
        setattr(node, key, value)
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("nodes: line {:d}: {:s}.{:s} can not be {!r}: {}".format(
            line, node.name, key, value, error)) from None


def _node_ramp(node, stops, line):
    """The stops of a Color Ramp: [(position, color), ...]."""
    try:
        stops = sorted(((float(p), c) for p, c in stops), key=lambda stop: stop[0])
    except (TypeError, ValueError):
        raise ValueError("nodes: line {:d}: stops are [(position, color), ...]".format(
            line)) from None
    elements = node.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(1.0)
    while len(elements) > len(stops) > 0:
        elements.remove(elements[-1])
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = (float(color),) * 3 + (1.0,) if _node_gray(color) else \
            (*col(color), 1.0)


# The name of a node made inside another's arguments: no name of the text starts so.
_NODE_INNER = "_aif_"


def _node_flat(body):
    """The statements of nodes(), each node made inside the arguments of another made first,
    as on a line of its own: Output(Principled(Base_Color="#c00")) is two nodes."""
    import ast
    flat, count = [], [0]

    def hoist(expr, line):
        if isinstance(expr, ast.Call) and isinstance(expr.func, (ast.Name, ast.Attribute)):
            inside(expr, line)
            count[0] += 1
            name = "{:s}{:d}".format(_NODE_INNER, count[0])
            made = ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=expr)
            made.lineno = line
            flat.append(made)
            return ast.Name(id=name, ctx=ast.Load())
        if isinstance(expr, (ast.Attribute, ast.Subscript)) and isinstance(expr.value, ast.Call):
            expr.value = hoist(expr.value, line)
        elif isinstance(expr, (ast.List, ast.Tuple)):
            expr.elts = [hoist(item, line) for item in expr.elts]
        return expr

    def inside(call, line):
        call.args = [hoist(arg, line) for arg in call.args]
        for keyword in call.keywords:
            if keyword.arg != "stops":
                keyword.value = hoist(keyword.value, line)

    for statement in body:
        if isinstance(getattr(statement, "value", None), ast.Call):
            inside(statement.value, statement.lineno)
        flat.append(statement)
    return flat


def nodes(target, text, clear=True):
    """Build a node tree from text, one node a line:  name = Type(input=value, ...).
    Type: a short name (Noise, Principled, ColorRamp, Mix, Math, Bump, Output ...) or the
    bl_idname. Inputs by name (spaces as _) or in order; a value is a number, (x, y, z), a color
    "#rrggbb" or "3200K", or a node above: noise (its first output), noise.Fac, noise[1].
    Lowercase keywords set properties: operation="multiply", data_type="RGBA", image="file".
    ColorRamp takes stops=[(0, "#000000"), (1, "#ffffff")], an image data=True (not color).
    target: a material or its name, a world, an object (its material), a node group. clear:
    the tree is emptied first. Returns {name: node}."""
    import ast
    import textwrap
    tree, owner, mat = _node_tree_of(target)
    try:
        body = ast.parse(textwrap.dedent(text)).body
    except SyntaxError as error:
        raise ValueError("nodes: line {:d}: {:s}".format(error.lineno or 0, error.msg)) from None
    if clear:
        tree.nodes.clear()
    made, order, depth = {}, [], {}
    common = set(bpy.types.Node.bl_rna.properties.keys()) - {"label", "hide", "mute"}
    for statement in _node_flat(body):
        line = statement.lineno
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and \
                isinstance(statement.targets[0], ast.Name) and \
                isinstance(statement.value, ast.Call):
            name, call = statement.targets[0].id, statement.value
        elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            name, call = None, statement.value
        else:
            raise ValueError("nodes: line {:d}: write name = Type(...) or Type(...)".format(line))
        if not isinstance(call.func, (ast.Name, ast.Attribute)):
            raise ValueError("nodes: line {:d}: a node type, as Noise(...)".format(line))
        word = call.func.id if isinstance(call.func, ast.Name) else call.func.attr
        if name in made:
            raise ValueError("nodes: line {:d}: {:s} is named twice".format(line, name))
        kind = _node_type(tree, owner, word, line)
        try:
            node = tree.nodes.new(kind)
        except RuntimeError as error:
            raise ValueError("nodes: line {:d}: {:s} does not go into a {:s}: {}".format(
                line, kind, tree.bl_idname, str(error).strip().split("\n")[-1])) from None
        if name and not name.startswith(_NODE_INNER):
            node.name = name
        own = set(node.bl_rna.properties.keys()) - common
        keywords = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}
        # Properties first: they decide which inputs there are.
        for key, expr in keywords.items():
            if key in own and key not in _NODE_SPECIAL:
                kind_of, value = _node_value(expr, made, line)
                if kind_of == "link":
                    raise ValueError("nodes: line {:d}: {:s} is a setting, not an input".format(
                        line, key))
                if key == "image" and isinstance(value, str) and \
                        "data" in keywords and ast.literal_eval(keywords["data"]):
                    value = _tex_image(value, True)
                _node_set_property(node, key, value, line)
        inputs = [s for s in node.inputs if s.enabled]
        for i, expr in enumerate(call.args):
            if i >= len(inputs):
                raise ValueError("nodes: line {:d}: {:s} has {:d} inputs, not {:d}".format(
                    line, node.name, len(inputs), len(call.args)))
            _node_set_input(tree, inputs[i], *_node_value(expr, made, line), line, node)
        for key, expr in keywords.items():
            if key in own and key not in _NODE_SPECIAL:
                continue
            if key == "stops" and node.bl_idname in ("ShaderNodeValToRGB",
                                                     "CompositorNodeValToRGB"):
                _node_ramp(node, ast.literal_eval(expr), line)
                continue
            if key == "data" and hasattr(node, "image"):
                continue
            socket = _node_socket(node.inputs, key, line, node, "input or setting")
            _node_set_input(tree, socket, *_node_value(expr, made, line), line, node)
        depth[node.name] = 1 + max((depth.get(link.from_node.name, -1)
                                    for socket in node.inputs for link in socket.links),
                                   default=-1)
        order.append(node)
        if name:
            made[name] = node
    # In columns by how many nodes are before each, in the order of the text.
    rows = {}
    for node in order:
        column = depth[node.name]
        node.location = (300.0 * column, -260.0 * rows.get(column, 0))
        rows[column] = rows.get(column, 0) + 1
    # Workbench (look --fast) shows the display color, it does not read the nodes.
    bsdf = next((n for n in order if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if mat is not None and bsdf is not None and not bsdf.inputs["Base Color"].is_linked:
        mat.diffuse_color = tuple(bsdf.inputs["Base Color"].default_value)
    return {name: node for name, node in made.items() if not name.startswith(_NODE_INNER)}


# -----------------------------------------------------------------------------
# Wave 30: a downloaded set of texture maps into a material in one call. Sets from ambientCG,
# Poly Haven, Quixel or a game engine name their maps by a word at the end: Color, diff,
# BaseColor, Roughness, nor_gl, NormalDX, Displacement.

# The kind of a map by a word of its file name; skip: maps a material of Blender does not take
# as they are.
_TEXSET_WORDS = {
    "color": ("color", "col", "albedo", "basecolor", "diffuse", "diff", "basecol"),
    "roughness": ("roughness", "rough", "rgh"),
    "metal": ("metallic", "metalness", "metal", "met"),
    "normal": ("normal", "nor", "nrm", "norm", "normalgl", "normaldx", "normals"),
    "bump": ("height", "disp", "displacement", "bump", "dsp"),
    "alpha": ("opacity", "alpha", "transparency"),
    "skip": ("ao", "occlusion", "ambientocclusion", "arm", "orm", "spec", "specular", "gloss",
             "glossiness", "emission", "emissive", "emit", "cavity", "curvature", "preview",
             "translucency", "idmap", "sphere", "thumb", "thumbnail"),
}
_TEXSET_FILES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".tga", ".bmp", ".webp",
                 ".hdr")
_TEXSET_WHY = {"ao": "ambient occlusion, the renderer makes its own",
               "ambientocclusion": "ambient occlusion, the renderer makes its own",
               "occlusion": "ambient occlusion, the renderer makes its own",
               "arm": "packed maps, use the single ones", "orm": "packed maps, use the single ones"}


def _texset_words(filename):
    """The words of a file name, lowercase: CamelCase, _ - . and spaces split it, two words in a
    row joined too (Base Color is basecolor)."""
    stem = os.path.splitext(filename)[0]
    words = [w.lower() for part in re.split(r"[_\-.\s]+", stem)
             for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+[a-zA-Z]*", part)]
    return words, [a + b for a, b in zip(words, words[1:])]


def _texset_kind(filename):
    """(kind, size) of a map by the last word of its name that names a kind; kind None:
    unknown. size: the number of a word like 2K, 0 without."""
    words, pairs = _texset_words(filename)
    kind = None
    for word in words + pairs:
        for name, known in _TEXSET_WORDS.items():
            if word in known:
                kind = name if name != "skip" else "skip:" + word
    size = max((int(m.group(1)) for w in words for m in [re.fullmatch(r"(\d+)k", w)] if m),
               default=0)
    return kind, size


def texture_set(mat, files, projection="UV", scale=1.0):
    """The maps of a texture set into a material: files is a folder, or a path and the start of
    the names ("tex/Wood049_2K"). Each map by the word at the end of its name: color albedo
    diff, roughness, metalness, normal (OpenGL; DirectX ones get their green flipped), height
    disp (bump, when there is no normal map), opacity. Of several sizes the largest. Says which
    files it left out (ao, packed arm/orm). Returns {kind: path}."""
    path = os.path.abspath(bpy.path.abspath(str(files)))
    folder, start = (path, "") if os.path.isdir(path) else os.path.split(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("texture_set: no folder {:s}".format(folder))
    names = sorted(name for name in os.listdir(folder)
                   if name.lower().endswith(_TEXSET_FILES) and name.startswith(start))
    if not names:
        raise FileNotFoundError("texture_set: no image files {:s}{:s}".format(
            os.path.join(folder, start), "*" if start else ""))
    chosen, left = {}, []
    for name in names:
        kind, size = _texset_kind(name)
        if kind is None or kind.startswith("skip:"):
            word = kind[5:] if kind else None
            left.append("{:s} ({:s})".format(name, _TEXSET_WHY.get(word, word or "unknown")))
            continue
        dx = kind == "normal" and any(w in ("dx", "directx", "normaldx")
                                      for w in sum(_texset_words(name), []))
        # Of one kind: OpenGL normals over DirectX ones, then the largest.
        rank = (not dx, size, os.path.getsize(os.path.join(folder, name)))
        if kind not in chosen or rank > chosen[kind][0]:
            if kind in chosen:
                left.append("{:s} (another {:s})".format(chosen[kind][1], kind))
            chosen[kind] = (rank, name, dx)
        else:
            left.append("{:s} (another {:s})".format(name, kind))
    if "normal" in chosen and "bump" in chosen:
        left.append("{:s} (the normal map gives the relief; displace() for real height)".format(
            chosen.pop("bump")[1]))
    if not chosen:
        raise ValueError("texture_set: no map found by its name in {:s}: {:s}".format(
            folder, ", ".join(names[:6])))
    mat = _tex_material(mat)
    paths = {}
    for kind in ("color", "roughness", "metal", "normal", "bump", "alpha"):
        if kind not in chosen:
            continue
        _rank, name, dx = chosen[kind]
        paths[kind] = os.path.join(folder, name)
        texture(mat, paths[kind], kind, projection, scale)
        if dx:
            _texset_flip_green(mat)
    if left:
        print("texture_set: not used: " + ", ".join(left))
    return paths


def _texset_flip_green(mat):
    """A DirectX normal map read as OpenGL: its green turned over between the image and the
    Normal Map node."""
    tree = _nodes(mat)
    normal_map = next(node for node in tree.nodes
                      if node.get("aif_into") == "normal" and node.type == 'NORMAL_MAP')
    link = normal_map.inputs["Color"].links[0]
    source = link.from_socket
    split = _tex_node(tree, "ShaderNodeSeparateColor", "normal")
    flip = _tex_node(tree, "ShaderNodeMath", "normal", operation='SUBTRACT')
    join = _tex_node(tree, "ShaderNodeCombineColor", "normal")
    flip.inputs[0].default_value = 1.0
    tree.links.new(source, split.inputs[0])
    tree.links.new(split.outputs[0], join.inputs[0])
    tree.links.new(split.outputs[1], flip.inputs[1])
    tree.links.new(flip.outputs[0], join.inputs[1])
    tree.links.new(split.outputs[2], join.inputs[2])
    tree.links.new(join.outputs[0], normal_map.inputs["Color"])


def _tex_image(path, data=False):
    """The image of a file, loaded once per file and color space: the next texture of it reuses
    the image (read again from the file, which may have changed). A file used as color and as
    data is two images. A relative path is one in the agent's directory, where steps run."""
    import difflib
    full = os.path.abspath(bpy.path.abspath(str(path)))
    if not os.path.isfile(full):
        folder = os.path.dirname(full)
        names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        close = difflib.get_close_matches(os.path.basename(full), names, 3)
        raise FileNotFoundError("no image file {:s}{:s}".format(
            str(path), ", close: " + ", ".join(close) if close else ""))
    for image in bpy.data.images:
        if image.source == 'FILE' and image.library is None and \
                (image.colorspace_settings.name == 'Non-Color') == data and \
                os.path.normcase(os.path.abspath(bpy.path.abspath(image.filepath))) == \
                os.path.normcase(full):
            image.reload()
            return image
    image = bpy.data.images.load(full, check_existing=False)
    if data:
        image.colorspace_settings.name = 'Non-Color'
    return image


def _tex_mean(image):
    """The median color of the image, linear, for Workbench (look --fast) that shows a material
    or world in one color. None for a big image. The median: the sun of an HDRI is a few pixels
    a thousand times brighter than the rest."""
    import numpy as np
    width, height = image.size
    if not width or not height or width * height > _TEX_MEAN_PIXELS:
        return None
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    middle = np.clip(np.median(pixels.reshape(-1, 4)[:, :3], axis=0), 0.0, 1.0)
    # The pixels of a byte image are its stored values, sRGB; of a float image linear.
    return tuple(float(c) for c in middle) if image.is_float else col(tuple(
        float(c) for c in middle))


def texture(mat_or_name, path, kind="color", projection="UV", scale=1.0):
    """An image file into an input of a material: its color; as data (Non-Color) its roughness,
    metal, normal (through a Normal Map node), bump (a height, through a Bump node) or alpha
    (the alpha of the image, or its gray when it has none). projection UV reads the UV map of
    the mesh, BOX projects from the sides of the object and needs none. Returns the material."""
    into = _tex_into(kind)
    projection = str(projection).upper()
    if projection not in ("UV", "BOX"):
        raise ValueError("projection is UV (the UV map of the mesh) or BOX (needs none), not "
                         "{!r}".format(projection))
    image = _tex_image(path, into in _TEX_DATA)
    # depth: bits of a pixel, 32 for 8-bit RGBA. An image without alpha: its gray is the mask.
    output = "Alpha" if into == "alpha" and image.depth in (32, 64, 128) else "Color"
    mat = _tex_material(mat_or_name)
    tree, socket = _tex_target(mat, into)
    slot = _tex_slot(into)
    node = _tex_node(tree, "ShaderNodeTexImage", slot, image=image)
    if projection == "BOX":
        node.projection = 'BOX'
        node.projection_blend = 0.2
        tree.links.new(_tex_coords(tree, slot, "Object", scale), node.inputs["Vector"])
    elif _tex_scale(scale) != (1.0, 1.0, 1.0):
        tree.links.new(_tex_coords(tree, slot, "UV", scale), node.inputs["Vector"])
    _tex_feed(tree, node.outputs[output], socket, into)
    if into == "color":
        mean = _tex_mean(image)
        if mean is not None:
            mat.diffuse_color = (*mean, 1.0)
    return mat


def _tex_colors(colors):
    """RGBA of the colors of a pattern: "#rrggbb", sRGB (r, g, b), or numbers, which are gray
    as they are (linear): a roughness of 0.4 is 0.4."""
    if isinstance(colors, str) or len(colors) < 2:
        raise ValueError("colors: two or more, as ('#ffffff', '#000000'), or numbers (0.2, 0.8)")
    return [(float(c),) * 3 + (1.0,) if isinstance(c, (int, float)) else (*col(c), 1.0)
            for c in colors]


def _tex_start(mat, into):
    """(material, node tree, input socket, into, slot) for a pattern."""
    into = _tex_into(into)
    mat = _tex_material(mat)
    tree, socket = _tex_target(mat, into)
    return mat, tree, socket, into, _tex_slot(into)


def _tex_ramp(tree, slot, value, colors, low=0.0, high=1.0, steps=False):
    """A Color Ramp from the value to the colors, spread from low to high; steps: each color a
    band of its own, without blending."""
    ramp = _tex_node(tree, "ShaderNodeValToRGB", slot)
    elements = ramp.color_ramp.elements
    if steps:
        ramp.color_ramp.interpolation = 'CONSTANT'
    while len(elements) < len(colors):
        elements.new(1.0)
    # In this order: positions that grow, so no element moves past another.
    for i, (element, color) in enumerate(zip(elements, colors)):
        element.position = i / len(colors) if steps else \
            low + (high - low) * i / (len(colors) - 1)
        element.color = color
    tree.links.new(value, ramp.inputs[0])
    return ramp.outputs[0]


def _tex_pattern(mat, kind, into, scale, coords="Object"):
    """Start a pattern: (material, tree, input, into, slot, the node of the pattern), the node
    at the coordinates of the object, `scale` per unit of its mesh."""
    mat, tree, socket, into, slot = _tex_start(mat, into)
    node = _tex_node(tree, kind, slot)
    node.inputs["Scale"].default_value = scale
    if coords == "Object":
        tree.links.new(_tex_coords(tree, slot, "Object"), node.inputs["Vector"])
    else:
        tree.links.new(coords(tree, slot), node.inputs["Vector"])
    return mat, tree, socket, into, slot, node


def noise(mat, scale=5, detail=2, colors=("#ffffff", "#000000"), into="color"):
    """Cloudy noise: dirt, rock, clouds, uneven roughness. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexNoise", into, scale)
    node.inputs["Detail"].default_value = detail
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs[0], colors, *_TEX_NOISE_SPAN), socket,
              into)
    return mat


def voronoi(mat, scale=5, colors=("#ffffff", "#000000"), into="color"):
    """Cells: the first color in the middle of each, the last at its edge. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexVoronoi", into, scale)
    # Distance: 0 in the middle of a cell, about 0.7 at its corners.
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Distance"], colors, 0.0, 0.7), socket,
              into)
    return mat


def checker(mat, scale=5, colors=("#ffffff", "#000000"), into="color"):
    """A checkerboard in 3D, `scale` squares per unit of the mesh. Returns the material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("checker: two colors")
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexChecker", into, scale)
    node.inputs["Color1"].default_value, node.inputs["Color2"].default_value = colors
    _tex_feed(tree, node.outputs["Color"], socket, into)
    return mat


def _tex_brick_coords(tree, slot):
    """Coordinates for bricks, a flat pattern: on a wall (x + y, z), so that the rows lie level
    whichever way the wall faces; where the mesh faces up or down, a floor, (x, y)."""
    coords = _tex_node(tree, "ShaderNodeTexCoord", slot)
    split = _tex_node(tree, "ShaderNodeSeparateXYZ", slot)
    tree.links.new(coords.outputs["Object"], split.inputs[0])
    along = _tex_node(tree, "ShaderNodeMath", slot, operation='ADD')
    tree.links.new(split.outputs["X"], along.inputs[0])
    tree.links.new(split.outputs["Y"], along.inputs[1])
    wall = _tex_node(tree, "ShaderNodeCombineXYZ", slot)
    tree.links.new(along.outputs[0], wall.inputs["X"])
    tree.links.new(split.outputs["Z"], wall.inputs["Y"])
    normal = _tex_node(tree, "ShaderNodeSeparateXYZ", slot)
    tree.links.new(coords.outputs["Normal"], normal.inputs[0])
    level = _tex_node(tree, "ShaderNodeMath", slot, operation='ABSOLUTE')
    tree.links.new(normal.outputs["Z"], level.inputs[0])
    floor = _tex_node(tree, "ShaderNodeMath", slot, operation='GREATER_THAN')
    tree.links.new(level.outputs[0], floor.inputs[0])
    floor.inputs[1].default_value = 0.7
    pick = _tex_node(tree, "ShaderNodeMix", slot, data_type='VECTOR')
    tree.links.new(floor.outputs[0], _tex_socket(pick.inputs, "Factor_Float"))
    tree.links.new(wall.outputs[0], _tex_socket(pick.inputs, "A_Vector"))
    tree.links.new(coords.outputs["Object"], _tex_socket(pick.inputs, "B_Vector"))
    return _tex_socket(pick.outputs, "Result_Vector")


def bricks(mat, scale=2.5, colors=("#a04a32", "#7c3a2a"), mortar="#c8c0b0", into="color"):
    """Bricks in rows, on walls that face any way and on floors; the bricks vary between the
    colors. As a bump the mortar is sunk. Returns the material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("bricks: two colors, the bricks vary between them")
    mortar = _tex_colors([mortar, mortar])[0]
    mat, tree, socket, into, slot, node = _tex_pattern(
        mat, "ShaderNodeTexBrick", into, scale, _tex_brick_coords)
    node.inputs["Color1"].default_value, node.inputs["Color2"].default_value = colors
    node.inputs["Mortar"].default_value = mortar
    if into == "bump":
        # Its factor is 1 in the mortar: inverted, the mortar is low.
        _tex_feed(tree, node.outputs[1], socket, into, invert=True)
    else:
        _tex_feed(tree, node.outputs["Color"], socket, into)
    return mat


def stripes(mat, scale=5, colors=("#ffffff", "#000000"), into="color", axis="Z"):
    """Bands of the colors in turn along the axis: "Z" level stripes on every side, "X", "XY"
    (diagonal) or a direction (x, y, z). `scale` rounds of all colors per unit of the mesh.
    Returns the material."""
    colors = _tex_colors(colors)
    if isinstance(axis, str):
        letters = axis.upper()
        if not letters or any(letter not in "XYZ" for letter in letters):
            raise ValueError("axis is X, Y, Z, a few of them (XZ) or (x, y, z)")
        direction = Vector([float(letter in letters) for letter in "XYZ"])
    else:
        direction = Vector(axis)
    if direction.length < 1e-9:
        raise ValueError("axis has no direction")
    mat, tree, socket, into, slot = _tex_start(mat, into)
    along = _tex_node(tree, "ShaderNodeVectorMath", slot, operation='DOT_PRODUCT')
    tree.links.new(_tex_coords(tree, slot, "Object"), along.inputs[0])
    along.inputs[1].default_value = direction.normalized() * scale
    rounds = _tex_node(tree, "ShaderNodeMath", slot, operation='FRACT')
    tree.links.new(along.outputs["Value"], rounds.inputs[0])
    _tex_feed(tree, _tex_ramp(tree, slot, rounds.outputs[0], colors, steps=True), socket, into)
    return mat


def _sky_world():
    """(world, its node tree, a Background node at its output): the world of the scene with
    its nodes replaced, made if the scene has none."""
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    tree = _nodes(scene.world)
    tree.nodes.clear()
    background = tree.nodes.new("ShaderNodeBackground")
    out = tree.nodes.new("ShaderNodeOutputWorld")
    tree.links.new(background.outputs[0], out.inputs["Surface"])
    return scene.world, tree, background


def _sky_hdri_file(name):
    """The file of an HDRI: one of those Blender ships (datafiles/studiolights/world) by its
    name, or a file of the agent."""
    folder = bpy.utils.system_resource('DATAFILES', path=os.path.join(
        "studiolights", "world")) or ""
    files = {os.path.splitext(item)[0].lower(): os.path.join(folder, item)
             for item in (sorted(os.listdir(folder)) if os.path.isdir(folder) else [])
             if item.lower().endswith((".exr", ".hdr"))}
    text = str(name)
    if text.lower() in files:
        return files[text.lower()]
    if os.path.splitext(text)[1] or "/" in text or os.sep in text:
        return text
    raise ValueError("no HDRI {!r}: {:s}, or an image file".format(name, " ".join(files)))


def _hdri_sun(image):
    """(azimuth, elevation) in degrees of the brightest spot of an equirectangular image: the
    sun. Azimuth clockwise from +Y seen from above, as sky() has it, before any turn."""
    import numpy as np
    width, height = image.size
    if not width or not height:
        raise ValueError("the image {:s} has no pixels".format(image.name))
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    luma = pixels.reshape(height, width, 4)[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722],
                                                                  np.float32)
    # The light of blocks of pixels, not one pixel: a small, very bright sun wins over a big
    # bright sky; at most 256 blocks across.
    size = max(1, width // 256)
    rows, cols = height // size, width // size
    blocks = luma[:rows * size, :cols * size].reshape(rows, size, cols, size).sum(axis=(1, 3))
    row, column = np.unravel_index(int(blocks.argmax()), blocks.shape)
    u = (column + 0.5) / cols
    v = (row + 0.5) / rows
    # Blender's equirectangular lookup: u = 0.5 - atan2(y, x) / 2 pi, v = 0.5 + asin(z) / pi;
    # the first row of pixels is the bottom.
    longitude, latitude = (0.5 - u) * 2 * math.pi, (v - 0.5) * math.pi
    x = math.cos(longitude) * math.cos(latitude)
    y = math.sin(longitude) * math.cos(latitude)
    return math.degrees(math.atan2(x, y)) % 360.0, math.degrees(latitude)


def _sun_azimuth(sun):
    """Azimuth in degrees, clockwise from +Y, of where the sun is: a number as it is, or a sun
    light (or its name): the side it shines from."""
    if isinstance(sun, (int, float)) and not isinstance(sun, bool):
        return float(sun) % 360.0
    ob = _object_of(sun, "sun")
    bpy.context.view_layer.update()
    # A light shines along its -Z: the sun is on its +Z.
    towards = ob.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))
    if Vector((towards.x, towards.y)).length < 1e-6:
        raise ValueError("sun: {:s} shines straight down, it has no side".format(ob.name))
    return math.degrees(math.atan2(towards.x, towards.y)) % 360.0


def hdri(name="studio", strength=1.0, rot=0, sun=None):
    """The world lit by an HDRI: one that ships with Blender, by name, or an image file. rot
    turns it around Z, in degrees. sun: an azimuth (degrees clockwise from +Y) or a sun light:
    the HDRI turned so its sun (its brightest spot) is there, rot added. Returns the world;
    world["aif_hdri_sun"] = (azimuth, elevation) of its sun now."""
    image = _tex_image(_sky_hdri_file(name))
    found = _hdri_sun(image) if sun is not None else None
    if found is not None:
        rot = rot + _sun_azimuth(sun) - found[0]
    world, tree, background = _sky_world()
    coords = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot))
    environment = tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = image
    tree.links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
    tree.links.new(mapping.outputs["Vector"], environment.inputs["Vector"])
    tree.links.new(environment.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = strength
    if found is not None:
        world["aif_hdri_sun"] = (round((found[0] + rot) % 360.0, 1), round(found[1], 1))
    elif "aif_hdri_sun" in world:
        del world["aif_hdri_sun"]
    # The background of Workbench (look --fast).
    mean = _tex_mean(image)
    if mean is not None:
        world.color = mean
    return world



def sky(elevation=35, rotation=0, strength=1.0):
    """A physical daylight sky with its sun as the world. The sun casts the shadows, in Cycles
    and in EEVEE (which takes it out of the world as a light): no sun light is needed. Its
    place: `elevation` degrees over the horizon, `rotation` degrees clockwise from +Y seen from
    above (90: from +X). Returns the world."""
    world, tree, background = _sky_world()
    node = tree.nodes.new("ShaderNodeTexSky")
    kinds = node.bl_rna.properties["sky_type"].enum_items.keys()
    kind = next((kind for kind in _SKY_TYPES if kind in kinds), None)
    if kind is None:
        raise RuntimeError("this Blender has no physical sky, only " + " ".join(kinds))
    node.sky_type = kind
    node.sun_elevation = math.radians(max(-90.0, min(90.0, elevation)))
    node.sun_rotation = math.radians(rotation % 360.0)
    exposure = tree.nodes.new("ShaderNodeMix")
    exposure.label = "Exposure"
    exposure.data_type = 'RGBA'
    exposure.blend_type = 'MULTIPLY'
    _tex_socket(exposure.inputs, "Factor_Float").default_value = 1.0
    _tex_socket(exposure.inputs, "B_Color").default_value = (_SKY_EXPOSURE,) * 3 + (1.0,)
    tree.links.new(node.outputs["Color"], _tex_socket(exposure.inputs, "A_Color"))
    tree.links.new(_tex_socket(exposure.outputs, "Result_Color"), background.inputs["Color"])
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast): a clear sky.
    world.color = col("#8fb0dc")
    return world
