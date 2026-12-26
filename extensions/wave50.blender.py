# Wave 50 (ideas 271 to 280): look development and materials.
import math

REFERENCE = """\
  wear(objects=None, amount=0.3, color="#5a4632")   idea 271: procedural wear and dirt in the base color
  triplanar(objects=None, color="#808080", scale=1.0)   idea 272: UV-free projection material (object space)
  studio_hdri(strength=1.0, preset="softbox", rotation=0.0)   idea 273: procedural studio HDRI as EXR world
  iridescent(amount=0.7) / hologram(color="#33ffff") / neon(color="#ff2bd6") / wet(...) / x_ray(...)   idea 274: special shaders
  style_override(style="noir", strength=1.0)   idea 275: global look: noir, golden, cyberpunk, clay, none
  caustics(strength=1.0, samples=64)   idea 276: Cycles caustics setup
  probes_auto()   idea 277: EEVEE light probes around the objects
  color_chart(loc=(0, 0, 0), size=0.6)   idea 278: Macbeth ColorChecker (24 patches)
  check_pbr(objects=None)   idea 279: PBR plausibility, warnings "W pbr-invalid: ..."
  match_light(image=None, strength=1.0)   idea 280: sun and world from a reference image
"""
_MACBETH = ("#735244", "#c29682", "#627a9d", "#576c43", "#8580b1", "#67bdaa",
            "#d67e2c", "#505ba6", "#c15a63", "#5e3c6c", "#9dbc40", "#e0a32e",
            "#383d96", "#469449", "#af363c", "#e7c71f", "#bb5695", "#0885a1",
            "#f3f3f2", "#c8c8c8", "#a0a0a0", "#7a7a7a", "#555555", "#202020")


def _idea_hex_rgb(color):
    text = str(color).lstrip("#")
    if len(text) != 6:
        return (0.5, 0.5, 0.5)
    return tuple(int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _idea_bsdf(mat):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    return next((node for node in mat.node_tree.nodes if node.type == 'BSDF_PRINCIPLED'),
                None)


def _idea_mix_color(nodes, links):
    """A color Mix node (ShaderNodeMix, data_type RGBA): inputs[6]=A, [7]=B, [0]=Factor,
    outputs[2]=Result."""
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MIX'
    mix.clamp_result = True
    return mix


def _idea_materials(objects=None):
    """Unique materials of the objects (or of all scene meshes when objects is None)."""
    found = []
    for ob in _ideas_objs(objects):
        for slot in ob.material_slots:
            mat = slot.material
            if mat is not None and mat not in found:
                found.append(mat)
    return found


def wear(objects=None, amount=0.3, color="#5a4632", dirty=True):
    """Idea 271: procedural wear and dirt: a noise mask mixes a dirt color into the base
    color of the objects' materials. Returns {materials, added}."""
    dirt = _idea_hex_rgb(color)
    done = []
    for mat in _idea_materials(objects):
        if mat.name in done:
            continue
        bsdf = _idea_bsdf(mat)
        if bsdf is None:
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        socket = bsdf.inputs["Base Color"]
        base = nodes.new("ShaderNodeRGB")
        base.outputs[0].default_value = (0.8, 0.8, 0.8, 1.0)
        if socket.is_linked:
            source = socket.links[0].from_socket
            links.remove(socket.links[0])
            links.new(source, base.inputs[0])
        else:
            base.outputs[0].default_value = tuple(socket.default_value)
        coords = nodes.new("ShaderNodeTexCoord")
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 5.0 if dirty else 9.0
        noise.inputs["Detail"].default_value = 6.0
        links.new(coords.outputs["Object"], noise.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.45
        ramp.color_ramp.elements[1].position = 0.72
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        mix = _idea_mix_color(nodes, links)
        links.new(base.outputs[0], mix.inputs[6])
        mix.inputs[7].default_value = (dirt[0], dirt[1], dirt[2], 1.0)
        strength = nodes.new("ShaderNodeMath")
        strength.operation = 'MULTIPLY'
        strength.inputs[1].default_value = max(0.0, min(1.0, float(amount)))
        links.new(ramp.outputs["Color"], strength.inputs[0])
        links.new(strength.outputs[0], mix.inputs[0])
        links.new(mix.outputs[2], socket)
        done.append(mat.name)
    return {"materials": done, "count": len(done), "amount": float(amount)}


def triplanar(objects=None, name="Triplanar", color="#808080", scale=1.0, roughness=0.5,
              metallic=0.0):
    """Idea 272: UV-free projection: a material that samples 3D noise in object space
    (no UV map needed, no seams) through a color ramp between a darker and a lighter
    shade of color. Assigns it to the objects. Returns {material, objects}."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    for node in list(nodes):
        nodes.remove(node)
    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = float(roughness)
    bsdf.inputs["Metallic"].default_value = float(metallic)
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    coords = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (float(scale), float(scale), float(scale))
    links.new(coords.outputs["Object"], mapping.inputs["Vector"])
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 4.0
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    rgb = _idea_hex_rgb(color)
    dark = tuple(max(0.0, c * 0.65) for c in rgb) + (1.0,)
    light = tuple(min(1.0, c * 1.25) for c in rgb) + (1.0,)
    ramp.color_ramp.elements[0].color = dark
    ramp.color_ramp.elements[1].color = light
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    assigned = []
    for ob in _ideas_objs(objects):
        if ob.data is None:
            continue
        if ob.data.materials:
            ob.data.materials[0] = mat
        else:
            ob.data.materials.append(mat)
        assigned.append(ob.name)
    return {"material": mat.name, "objects": assigned, "uv_free": True}


def studio_hdri(strength=1.0, preset="softbox", rotation=0.0, path=None, size=256):
    """Idea 273: procedural studio HDRI: a float equirect image (softbox, ring or window
    lights over a floor-to-sky gradient) is generated with numpy, saved as EXR and used
    as the world environment. Returns {world, image, preset, strength}."""
    import numpy as np
    width = int(size)
    height = width // 2
    vertical, horizontal = np.mgrid[0:height, 0:width].astype(np.float32)
    v = vertical / float(height - 1)
    u = horizontal / float(width - 1)
    sky = np.stack([0.18 + 0.22 * (1.0 - v), 0.20 + 0.24 * (1.0 - v),
                    0.24 + 0.28 * (1.0 - v)], axis=2)
    floor = np.clip(1.0 - v * 2.2, 0.0, 1.0)[..., None] * np.array([0.32, 0.31, 0.30],
                                                                  dtype=np.float32)
    image_data = sky * (1.0 - floor) + floor
    preset = str(preset).lower()

    def add_light(cu, cv, ru, rv, power, tint):
        du = np.minimum(np.abs(u - cu), 1.0 - np.abs(u - cu))
        dv = v - cv
        spot = np.exp(-((du / ru) ** 2 + (dv / rv) ** 2))
        return image_data + spot[..., None] * np.array(tint, dtype=np.float32) * power

    if preset == "ring":
        image_data = add_light(0.0, 0.3, 0.28, 0.06, 9.0, (1.0, 0.98, 0.95))
        image_data = add_light(0.5, 0.3, 0.28, 0.06, 9.0, (1.0, 0.98, 0.95))
    elif preset == "window":
        image_data = add_light(0.25, 0.42, 0.16, 0.14, 7.0, (0.85, 0.92, 1.0))
        image_data = add_light(0.72, 0.45, 0.04, 0.12, 3.5, (1.0, 0.95, 0.88))
    else:
        image_data = add_light(0.18, 0.34, 0.16, 0.12, 11.0, (1.0, 0.99, 0.97))
        image_data = add_light(0.82, 0.36, 0.16, 0.12, 8.0, (0.97, 0.99, 1.0))
        image_data = add_light(0.5, 0.08, 0.3, 0.04, 2.5, (1.0, 0.97, 0.92))
    pixels = np.clip(image_data, 0.0, 60.0).astype(np.float32)
    blend = bpy.data.images.new("StudioHDRI", width=width, height=height,
                                float_buffer=True)
    rgba = np.concatenate([pixels, np.ones((height, width, 1), dtype=np.float32)], axis=2)
    blend.pixels.foreach_set(rgba.ravel())
    if path is None:
        path = os.path.join(_ideas_session_dir(), "studio-hdri-{:s}.exr".format(preset))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    try:
        blend.file_format = 'OPEN_EXR'
        blend.filepath_raw = os.path.abspath(path)
        blend.save()
        exr = os.path.abspath(path)
        blend.pack()
    except Exception:  # noqa: BLE001 - EXR writer missing: keep the packed image only
        exr = None
    scene = bpy.context.scene
    world_data = scene.world or bpy.data.worlds.new("StudioHDRI_World")
    scene.world = world_data
    world_data.use_nodes = True
    nodes, links = world_data.node_tree.nodes, world_data.node_tree.links
    for node in list(nodes):
        nodes.remove(node)
    output = nodes.new("ShaderNodeOutputWorld")
    background = nodes.new("ShaderNodeBackground")
    background.inputs["Strength"].default_value = float(strength)
    environment = nodes.new("ShaderNodeTexEnvironment")
    environment.image = blend
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, float(rotation))
    coords = nodes.new("ShaderNodeTexCoord")
    links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], environment.inputs["Vector"])
    links.new(environment.outputs["Color"], background.inputs["Color"])
    links.new(background.outputs["Background"], output.inputs["Surface"])
    return {"world": world_data.name, "image": exr, "preset": preset,
            "strength": float(strength), "resolution": [width, height]}


def iridescent(name="Iridescent", color="#88ccff", amount=0.7):
    """Idea 274: iridescent shader: metallic with a Layer Weight facing ramp over rainbow
    colors and a clear coat; thin-film settings when the Blender version has them.
    Returns the material."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    for node in list(nodes):
        nodes.remove(node)
    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.14
    for extra, value in (("Coat Weight", 1.0), ("Coat Roughness", 0.03)):
        if extra in bsdf.inputs:
            bsdf.inputs[extra].default_value = value
    thin_film = False
    for key, value in (("Thin Film Thickness", 380.0 + 260.0 * float(amount)),
                       ("Thin Film IOR", 1.45)):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = value
            thin_film = True
    if not thin_film:
        weight = nodes.new("ShaderNodeLayerWeight")
        weight.inputs["Blend"].default_value = 0.35
        ramp = nodes.new("ShaderNodeValToRGB")
        stops = ((0.0, (0.95, 0.2, 0.45, 1.0)), (0.25, (0.95, 0.75, 0.2, 1.0)),
                 (0.5, (0.3, 0.9, 0.45, 1.0)), (0.75, (0.2, 0.6, 0.95, 1.0)),
                 (1.0, (0.65, 0.3, 0.95, 1.0)))
        elements = ramp.color_ramp.elements
        elements[0].position, elements[0].color = stops[0]
        elements[1].position, elements[1].color = stops[-1]
        for position, tint in stops[1:-1]:
            element = elements.new(position)
            element.color = tint
        links.new(weight.outputs["Facing"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = _idea_hex_rgb(color) + (1.0,)
    mat["aif_shader"] = "iridescent"
    return mat


def hologram(name="Hologram", color="#33ffff", strength=2.0):
    """Idea 274: hologram shader: transparent at facing angles, emissive glow at the
    edges (Layer Weight into a Mix of Transparent and Emission), blended surface.
    Returns the material."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    for node in list(nodes):
        nodes.remove(node)
    output = nodes.new("ShaderNodeOutputMaterial")
    weight = nodes.new("ShaderNodeLayerWeight")
    weight.inputs["Blend"].default_value = 0.5
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[1].position = 0.9
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = _idea_hex_rgb(color) + (1.0,)
    emission.inputs["Strength"].default_value = float(strength)
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(weight.outputs["Facing"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    links.new(transparent.outputs["BSDF"], mix.inputs[1])
    links.new(emission.outputs["Emission"], mix.inputs[2])
    links.new(mix.outputs["Shader"], output.inputs["Surface"])
    for attribute, value in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(mat, attribute, value)
        except Exception:  # noqa: BLE001 - the other name is the one of this version
            pass
    mat["aif_shader"] = "hologram"
    return mat


def neon(name="Neon", color="#ff2bd6", strength=6.0):
    """Idea 274: neon shader: bright emission in color, rough diffuse body. Returns the
    material."""
    mat = pbr(name, color, roughness=0.4, emission=color, strength=float(strength))
    mat["aif_shader"] = "neon"
    return mat


def wet(objects=None, material=None, amount=0.6):
    """Idea 274: wet look: lowers the roughness of the materials by amount and turns the
    coat weight up to amount (water film). Returns {materials, amount}."""
    mats = [material] if material is not None else _idea_materials(objects)
    done = []
    amount = max(0.0, min(1.0, float(amount)))
    for mat in mats:
        if isinstance(mat, str):
            mat = bpy.data.materials.get(mat)
        bsdf = _idea_bsdf(mat)
        if bsdf is None:
            continue
        socket = bsdf.inputs["Roughness"]
        if not socket.is_linked:
            socket.default_value = max(0.02, float(socket.default_value) * (1.0 - amount))
        if "Coat Weight" in bsdf.inputs and not bsdf.inputs["Coat Weight"].is_linked:
            bsdf.inputs["Coat Weight"].default_value = amount
        if "Coat Roughness" in bsdf.inputs and not bsdf.inputs["Coat Roughness"].is_linked:
            bsdf.inputs["Coat Roughness"].default_value = 0.03
        done.append(mat.name)
    return {"materials": done, "amount": amount}


def x_ray(objects=None, material=None, name="XRay", color="#bfe6ff", alpha=0.22):
    """Idea 274: x-ray material: see-through surface (Principled alpha, emission edge
    tint) for objects or as a new material. Returns {material, objects, alpha}."""
    names = []
    if material is not None:
        mat = material if not isinstance(material, str) else bpy.data.materials.get(material)
        if mat is None:
            raise ValueError("x_ray: no material {!r}".format(material))
    else:
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        for node in list(nodes):
            nodes.remove(node)
        output = nodes.new("ShaderNodeOutputMaterial")
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
        bsdf.inputs["Base Color"].default_value = _idea_hex_rgb(color) + (1.0,)
        bsdf.inputs["Alpha"].default_value = float(alpha)
        bsdf.inputs["Roughness"].default_value = 0.2
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = _idea_hex_rgb(color) + (1.0,)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.6
        for attribute, value in (("surface_render_method", "BLENDED"),
                                 ("blend_method", "BLEND")):
            try:
                setattr(mat, attribute, value)
            except Exception:  # noqa: BLE001
                pass
        for ob in _ideas_objs(objects):
            if ob.data is None:
                continue
            if ob.data.materials:
                ob.data.materials[0] = mat
            else:
                ob.data.materials.append(mat)
            names.append(ob.name)
    return {"material": mat.name, "objects": names, "alpha": float(alpha)}


def style_override(style="noir", strength=1.0, objects=None):
    """Idea 275: global style transfer without touching the objects: look, exposure,
    world tint and (for clay) a material override. Styles: noir, golden, cyberpunk,
    clay, none. Returns {style, applied}."""
    import math as _math
    scene = bpy.context.scene
    style = str(style).lower()
    view = scene.view_settings
    applied = {}
    looks = {
        "noir": ("AgX - High Contrast", 0.0, 0.35, "#6a6a6a"),
        "golden": ("AgX - Medium High Contrast", 0.35, 0.8, "#ffb36b"),
        "cyberpunk": ("AgX - Punchy", 0.2, 0.85, "#2b1a5e"),
        "clay": ("None", 0.0, 1.0, "#b8b0a6"),
    }
    if style == "none":
        try:
            bpy.context.view_layer.material_override = None
        except Exception:  # noqa: BLE001
            pass
        applied["override"] = None
        return {"style": style, "applied": applied}
    if style not in looks:
        raise ValueError("style_override: style noir, golden, cyberpunk, clay or none, not "
                         "{:r}".format(style))
    look_name, exposure, brightness, world_color = looks[style]
    applied["look"] = look_name
    for candidate in (look_name, "AgX - High Contrast", "High Contrast", "None"):
        try:
            view.look = candidate
            applied["look"] = candidate
            break
        except Exception:  # noqa: BLE001 - look name not in this version
            continue
    for transform in ("AgX", "Filmic", "Standard"):
        try:
            view.view_transform = transform
            applied["view_transform"] = transform
            break
        except Exception:  # noqa: BLE001
            continue
    view.exposure = float(exposure) * float(strength)
    applied["exposure"] = view.exposure
    try:
        world(world_color, float(brightness) * float(strength))
        applied["world"] = world_color
    except Exception:  # noqa: BLE001
        pass
    if style == "clay":
        clay = bpy.data.materials.get("ClayOverride") or _ideas_mat("ClayOverride", "#b9b1a8",
                                                                    rough=0.9)
        bpy.context.view_layer.material_override = clay
        applied["override"] = clay.name
    else:
        try:
            bpy.context.view_layer.material_override = None
        except Exception:  # noqa: BLE001
            pass
    for degrees in (0.0,):
        _math.radians(degrees)
    return {"style": style, "applied": applied, "strength": float(strength)}


def caustics(strength=1.0, samples=64):
    """Idea 276: Cycles caustics setup: reflective and refractive caustics on, glossy
    blur down, samples at least `samples`, render engine Cycles. Returns what was set."""
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    settings = scene.cycles
    settings.caustics_reflective = True
    settings.caustics_refractive = True
    settings.blur_glossy = 0.25 / max(0.1, float(strength))
    settings.samples = max(int(samples), int(settings.samples))
    applied = {"engine": scene.render.engine, "reflect": True, "refract": True,
               "blur_glossy": round(settings.blur_glossy, 3), "samples": int(settings.samples)}
    for ob in _ideas_objs():
        for attribute, value in (("visible_caustics_reflective", True),
                                 ("visible_caustics_refractive", True)):
            try:
                setattr(ob, attribute, value)
            except Exception:  # noqa: BLE001 - not a property of this version
                pass
    return applied


def probes_auto(kind="sphere"):
    """Idea 277: EEVEE light probe automation: spherical reflection probes around the
    objects (one per big object, one global fallback) via the lightprobe operator.
    Returns {probes, engine}."""
    from mathutils import Vector as _V
    scene = bpy.context.scene
    made = []
    meshes = sorted(_ideas_objs(), key=lambda ob: -(len(ob.data.vertices) if ob.data else 0))
    positions = []
    for ob in meshes[:3]:
        center = _idea_center(ob)
        box = _ideas_bbox(ob)
        radius = max(1.0, min(30.0, 0.8 * max(box[3] - box[0], box[4] - box[1], box[5] - box[2])))
        positions.append((center, radius))
    if not positions:
        positions.append((_V((0.0, 0.0, 1.5)), 6.0))
    for index, (center, radius) in enumerate(positions):
        before = set(bpy.data.objects)
        try:
            bpy.ops.object.lightprobe_add(type='SPHERE', radius=radius,
                                          location=tuple(center))
        except Exception:  # noqa: BLE001 - probe operator missing in this build/context
            break
        new = [ob for ob in bpy.data.objects if ob not in before]
        for ob in new:
            ob.name = "Probe_{:d}".format(index)
            made.append(ob.name)
    return {"probes": made, "engine": scene.render.engine,
            "note": "" if made else "lightprobe_add is not available in this context"}


def color_chart(loc=(0.0, 0.0, 0.0), size=0.6, name="ColorChart"):
    """Idea 278: Macbeth ColorChecker as 24 flat patches (6 columns x 4 rows) standing
    upright facing -Y, each with its sRGB value as material. Returns {objects, patches,
    size}."""
    size = float(size)
    tile = size / 6.0
    made = []
    for index, color in enumerate(_MACBETH):
        row, col = divmod(index, 6)
        mat = _ideas_mat("{:s}_{:02d}".format(name, index), color, rough=0.85)
        x = float(loc[0]) + (col - 2.5) * tile
        z = float(loc[2]) + size * 0.5 + (1.5 - row) * tile
        patch = _ideas_box("{:s}_{:02d}".format(name, index), mat,
                           (x, float(loc[1]), z), (tile * 0.92, 0.03, tile * 0.92))
        made.append(patch.name)
    return {"objects": made, "patches": len(_MACBETH), "size": size}


def check_pbr(objects=None):
    """Idea 279: PBR plausibility check of the materials of the objects (or of the whole
    scene): metallic neither 0 nor 1, roughness near zero, base color above 1.0,
    emission strength above 10. Returns warning lines "W pbr-invalid: ..."."""
    warnings = []
    materials = _idea_materials(objects)
    if objects is None:
        materials = [mat for mat in bpy.data.materials if mat.users > 0]
    for mat in materials:
        bsdf = _idea_bsdf(mat)
        if bsdf is None:
            continue
        name = mat.name
        socket = bsdf.inputs["Base Color"]
        if not socket.is_linked:
            rgb = tuple(socket.default_value)[:3]
            if any(channel > 1.0001 or channel < 0.0 for channel in rgb):
                warnings.append("W pbr-invalid: {:s} base color is ({:.2f}, {:.2f}, {:.2f}), "
                                "not in 0..1".format(name, rgb[0], rgb[1], rgb[2]))
        metallic = bsdf.inputs["Metallic"]
        if not metallic.is_linked:
            value = float(metallic.default_value)
            if 0.05 < value < 0.95:
                warnings.append("W pbr-invalid: {:s} metallic {:.2f} is neither 0 nor 1".format(
                    name, value))
        roughness = bsdf.inputs["Roughness"]
        if not roughness.is_linked:
            value = float(roughness.default_value)
            if value < 0.05:
                warnings.append("W pbr-invalid: {:s} roughness {:.3f} is near zero".format(
                    name, value))
        emission = bsdf.inputs.get("Emission Strength")
        if emission is not None and not emission.is_linked and emission.default_value > 10.0:
            warnings.append("W pbr-invalid: {:s} emission strength {:.1f} is above 10".format(
                name, float(emission.default_value)))
    return warnings


def match_light(image=None, strength=1.0, name="MatchSun"):
    """Idea 280: light setup from a reference image: the mean color tints the world, the
    mean brightness sets the sun energy, the brightest of 3x3 regions sets the sun
    direction. Returns {light, color, energy, brightest, mean}."""
    import numpy as np
    pixels = aif_pixels(image)[:, :, :3].astype(np.float32)
    height, width = pixels.shape[:2]
    mean = pixels.reshape(-1, 3).mean(axis=0)
    brightness = float(mean.mean())
    grid = []
    rows = np.array_split(np.arange(height), 3)
    cols = np.array_split(np.arange(width), 3)
    for row in rows:
        for col in cols:
            block = pixels[row[0]:row[-1] + 1, col[0]:col[-1] + 1]
            grid.append(float(block.mean()))
    best = int(np.argmax(grid))
    row, col = divmod(best, 3)
    dx = col - 1
    dy = row - 1
    color = tuple(float(c) for c in (mean / max(1e-5, float(mean.max()))))
    energy = 2.5 + 8.0 * brightness
    existing = bpy.data.objects.get(name)
    if existing is not None and existing.type == 'LIGHT':
        bpy.data.objects.remove(existing, do_unlink=True)
    lamp = light("SUN", name, energy * float(strength),
                 rot=(math.radians(42.0 + 18.0 * dy), 0.0, math.radians(38.0 * dx)),
                 color=color)
    try:
        world("#{:02x}{:02x}{:02x}".format(*(int(max(0.0, min(1.0, c)) * 255) for c in mean)),
              0.35)
    except Exception:  # noqa: BLE001 - world helper unavailable
        pass
    return {"light": lamp.name, "color": [round(c, 3) for c in color],
            "energy": round(energy * float(strength), 2), "brightest": [col, row],
            "mean": [round(float(c), 3) for c in mean]}
