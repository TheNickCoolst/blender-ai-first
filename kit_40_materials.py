"""kit_40_materials.py (kit part, loaded with the other kit_*.py parts).

Surface materials (glass, metal, plastic, fabric, skin, cel, wood, marble, rust, decal) and baking.
"""

# -----------------------------------------------------------------------------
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

