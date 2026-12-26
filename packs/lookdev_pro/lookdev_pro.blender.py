"""Wave 49 Look-Dev & Lighting Physics helpers (Ideas 261-270)."""
import colorsys

REFERENCE = """\
  weathering(obj, dirt=0.3, edge_wear=0.3, moss=0.0)                      procedural AO dirt, edge wear, and top moss
  triplanar(mat, scale=1.0, blend=0.2)                                    seamless object-space box/triplanar mapping
  caustics(obj, enable=True)                                              enable Cycles shadow caustics on object & lights
  ies_light(profile="spot", kelvin=4500, power=500.0, location=(0,0,3))   shaped light cone with Kelvin temperature
  gobo(light, pattern="blinds", scale=4.0, contrast=0.85)                 procedural light stencil (blinds/leaves/window/dots)
  sky_preset(mood="golden", strength=1.0)                                 world & sun mood (golden/blue_hour/overcast/studio_soft/night_moon)
  material_variant(mat, hue_shift=0.05, roughness_delta=0.08)             clone material with subtle HSV and roughness variation
  subsurface_preset(kind="wax", color=None, name=None)                    calibrated SSS shader (wax/jade/milk/leaf/marble/skin_warm)
  anisotropic_metal(color="#d8dce0", roughness=0.22, anisotropy=0.75)     brushed metal shader with directional micro-grain
  color_harmony(base_hex, scheme="triadic", apply_to=None)                harmonic palette generator & optional collection assignment
"""


def _ld_hex_to_rgb(hex_color):
    h = str(hex_color).lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError("invalid hex color: {!r}".format(hex_color))
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _ld_rgb_to_hex(rgb):
    r, g, b = [max(0, min(255, int(round(c * 255.0)))) for c in rgb[:3]]
    return "#{:02x}{:02x}{:02x}".format(r, g, b)


def _ld_kelvin_to_rgb(kelvin):
    temp = max(1000.0, min(40000.0, float(kelvin))) / 100.0
    if temp <= 66.0:
        r = 255.0
        g = 99.4708025861 * math.log(max(1.0, temp)) - 161.1195681661
        b = 0.0 if temp <= 19.0 else 138.5177312231 * math.log(temp - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((temp - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((temp - 60.0) ** -0.0755148492)
        b = 255.0
    return (
        max(0.0, min(1.0, r / 255.0)),
        max(0.0, min(1.0, g / 255.0)),
        max(0.0, min(1.0, b / 255.0)),
    )


def _ld_resolve_obj(obj):
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None:
        raise ValueError("object not found: {!r}".format(obj))
    return ob


def _ld_resolve_mat(mat):
    m = bpy.data.materials.get(mat) if isinstance(mat, str) else mat
    if m is None:
        raise ValueError("material not found: {!r}".format(mat))
    return m


def _ld_ensure_bsdf(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return nt, bsdf


def _ld_mix_rgba(nt, fac_val=0.5):
    node = nt.nodes.new("ShaderNodeMix")
    node.data_type = "RGBA"
    node.clamp_factor = True
    fac = next((s for s in node.inputs if s.name == "Factor"), node.inputs[0])
    fac.default_value = float(fac_val)
    rgba_ins = [s for s in node.inputs if s.type == "RGBA"]
    rgba_out = next((s for s in node.outputs if s.type == "RGBA"), node.outputs[0])
    return node, fac, rgba_ins[0], rgba_ins[1], rgba_out


def weathering(obj, dirt=0.3, edge_wear=0.3, moss=0.0):
    """Add procedural AO dirt, edge wear, and top-facing moss to an object's material."""
    ob = _ld_resolve_obj(obj)
    if not getattr(ob.data, "materials", None) or not ob.data.materials[0]:
        mat = bpy.data.materials.new(ob.name + "_Weathered")
        ob.data.materials.append(mat)
    else:
        mat = ob.data.materials[0]
    nt, bsdf = _ld_ensure_bsdf(mat)
    base_in = bsdf.inputs["Base Color"]
    current_socket = base_in.links[0].from_socket if base_in.is_linked else None
    base_rgba = tuple(base_in.default_value)

    if dirt > 0.0:
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.inputs["Distance"].default_value = 0.35
        mix_node, fac_in, in_a, in_b, out_col = _ld_mix_rgba(nt, min(1.0, float(dirt)))
        in_a.default_value = (0.08, 0.06, 0.04, 1.0)
        if current_socket is not None:
            nt.links.new(current_socket, in_b)
        else:
            in_b.default_value = base_rgba
        nt.links.new(ao.outputs["AO"], fac_in)
        current_socket = out_col

    if edge_wear > 0.0:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = max(0.05, 0.58 - float(edge_wear) * 0.2)
        ramp.color_ramp.elements[1].position = 0.72
        nt.links.new(geom.outputs["Pointiness"], ramp.inputs["Fac"])
        mix_node, fac_in, in_a, in_b, out_col = _ld_mix_rgba(nt, float(edge_wear))
        if current_socket is not None:
            nt.links.new(current_socket, in_a)
        else:
            in_a.default_value = base_rgba
        in_b.default_value = (0.72, 0.72, 0.70, 1.0)
        nt.links.new(ramp.outputs["Color"], fac_in)
        current_socket = out_col

    if moss > 0.0:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = max(0.2, 0.85 - float(moss) * 0.4)
        ramp.color_ramp.elements[1].position = 0.96
        nt.links.new(geom.outputs["Normal"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        mix_node, fac_in, in_a, in_b, out_col = _ld_mix_rgba(nt, min(1.0, float(moss)))
        if current_socket is not None:
            nt.links.new(current_socket, in_a)
        else:
            in_a.default_value = base_rgba
        in_b.default_value = (0.14, 0.28, 0.09, 1.0)
        nt.links.new(ramp.outputs["Color"], fac_in)
        current_socket = out_col

    if current_socket is not None:
        nt.links.new(current_socket, base_in)
    return mat


def triplanar(mat, scale=1.0, blend=0.2):
    """Apply seamless object-space box/triplanar projection to a material."""
    m = _ld_resolve_mat(mat)
    nt, bsdf = _ld_ensure_bsdf(m)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (float(scale), float(scale), float(scale))
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    img_nodes = [n for n in nt.nodes if n.type == "TEX_IMAGE"]
    if img_nodes:
        for img in img_nodes:
            img.projection = "BOX"
            img.projection_blend = max(0.0, min(1.0, float(blend)))
            nt.links.new(mapping.outputs["Vector"], img.inputs["Vector"])
    else:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 4.0 * float(scale)
        noise.inputs["Detail"].default_value = 6.0
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.15
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def caustics(obj, enable=True):
    """Enable or disable Cycles shadow caustics on an object and scene lights."""
    ob = _ld_resolve_obj(obj)
    flag = bool(enable)
    info = {"object": ob.name, "enabled": flag, "lights_updated": 0}
    if hasattr(ob, "cycles"):
        for prop in ("is_caustics_caster", "is_caustics_receiver"):
            if hasattr(ob.cycles, prop):
                setattr(ob.cycles, prop, flag)
    for other in bpy.context.scene.objects:
        if other.type == "LIGHT" and hasattr(other.data, "cycles"):
            if hasattr(other.data.cycles, "is_caustics_light"):
                other.data.cycles.is_caustics_light = flag
                info["lights_updated"] += 1
    return info


def ies_light(profile="spot", kelvin=4500, power=500.0, location=(0.0, 0.0, 3.0), name="IESLight"):
    """Create a shaped light cone using a procedural IES-style angular profile and Kelvin color."""
    profiles = {
        "spot": (math.radians(42.0), 0.25, 0.12),
        "narrow": (math.radians(18.0), 0.15, 0.06),
        "wallwasher": (math.radians(78.0), 0.65, 0.35),
        "streetlight": (math.radians(115.0), 0.50, 0.25),
    }
    if profile not in profiles:
        raise ValueError("ies_light: unknown profile {!r} (use {})".format(
            profile, ", ".join(sorted(profiles))
        ))
    spot_size, spot_blend, radius = profiles[profile]
    ldata = bpy.data.lights.new(name + "_data", type="SPOT")
    ldata.energy = float(power)
    ldata.color = _ld_kelvin_to_rgb(kelvin)
    ldata.spot_size = spot_size
    ldata.spot_blend = spot_blend
    ldata.shadow_soft_size = radius
    if hasattr(ldata, "use_nodes"):
        ldata.use_nodes = True
        nt = ldata.node_tree
        em = next((n for n in nt.nodes if n.type == "EMISSION"), None)
        if em is not None:
            em.inputs["Color"].default_value = (*ldata.color, 1.0)
    ob = bpy.data.objects.new(name, ldata)
    ob.location = location
    bpy.context.collection.objects.link(ob)
    return ob


def gobo(light, pattern="blinds", scale=4.0, contrast=0.85):
    """Attach a procedural gobo stencil shader to a light for patterned shadows."""
    ob = _ld_resolve_obj(light)
    if ob.type != "LIGHT":
        raise ValueError("gobo: '{}' is not a LIGHT".format(ob.name))
    valid = ("blinds", "leaves", "window", "dots")
    if pattern not in valid:
        raise ValueError("gobo: unknown pattern {!r} (use {})".format(pattern, ", ".join(valid)))
    ldata = ob.data
    if hasattr(ldata, "use_nodes"):
        ldata.use_nodes = True
        nt = ldata.node_tree
        nt.nodes.clear()
        out_node = nt.nodes.new("ShaderNodeOutputLight")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*ldata.color, 1.0)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        lo = max(0.05, 0.5 - (1.0 - float(contrast)) * 0.45)
        hi = min(0.95, 0.5 + (1.0 - float(contrast)) * 0.45)
        ramp.color_ramp.elements[0].position = lo
        ramp.color_ramp.elements[1].position = hi

        if pattern == "blinds":
            tex = nt.nodes.new("ShaderNodeTexWave")
            tex.wave_type = "BANDS"
            tex.inputs["Scale"].default_value = float(scale)
            nt.links.new(geom.outputs["Normal"], tex.inputs["Vector"])
            nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        elif pattern == "leaves":
            tex = nt.nodes.new("ShaderNodeTexNoise")
            tex.inputs["Scale"].default_value = float(scale) * 2.0
            tex.inputs["Detail"].default_value = 5.0
            nt.links.new(geom.outputs["Normal"], tex.inputs["Vector"])
            nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        elif pattern == "window":
            tex = nt.nodes.new("ShaderNodeTexChecker")
            tex.inputs["Scale"].default_value = float(scale)
            nt.links.new(geom.outputs["Normal"], tex.inputs["Vector"])
            nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        else:
            tex = nt.nodes.new("ShaderNodeTexVoronoi")
            tex.inputs["Scale"].default_value = float(scale) * 2.5
            nt.links.new(geom.outputs["Normal"], tex.inputs["Vector"])
            nt.links.new(tex.outputs["Distance"], ramp.inputs["Fac"])

        nt.links.new(ramp.outputs["Color"], em.inputs["Strength"])
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])
    return ob


def sky_preset(mood="golden", strength=1.0):
    """Apply a complete world + key sun lighting mood preset."""
    presets = {
        "golden": ((0.98, 0.62, 0.32, 1.0), 0.7, 3200, 4.5, (math.radians(78.0), 0.0, math.radians(35.0))),
        "blue_hour": ((0.14, 0.24, 0.48, 1.0), 0.55, 8500, 1.8, (math.radians(82.0), 0.0, math.radians(-40.0))),
        "overcast": ((0.62, 0.66, 0.70, 1.0), 1.1, 6500, 1.2, (math.radians(35.0), 0.0, math.radians(15.0))),
        "studio_soft": ((0.22, 0.23, 0.25, 1.0), 0.9, 5600, 2.5, (math.radians(48.0), 0.0, math.radians(45.0))),
        "night_moon": ((0.03, 0.05, 0.11, 1.0), 0.35, 9500, 0.9, (math.radians(60.0), 0.0, math.radians(-120.0))),
    }
    if mood not in presets:
        raise ValueError("sky_preset: unknown mood {!r} (use {})".format(
            mood, ", ".join(sorted(presets))
        ))
    bg_rgba, bg_str, kelvin, sun_energy, sun_rot = presets[mood]
    sc = bpy.context.scene
    if sc.world is None:
        sc.world = bpy.data.worlds.new("World")
    sc.world.use_nodes = True
    nt = sc.world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = bg_rgba
    bg.inputs["Strength"].default_value = bg_str * float(strength)
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    sun = bpy.data.objects.get("SkyPresetSun")
    if sun is None:
        sdata = bpy.data.lights.new("SkyPresetSun_data", type="SUN")
        sun = bpy.data.objects.new("SkyPresetSun", sdata)
        bpy.context.collection.objects.link(sun)
    sun.data.energy = sun_energy * float(strength)
    sun.data.color = _ld_kelvin_to_rgb(kelvin)
    sun.rotation_euler = sun_rot
    return {"mood": mood, "world": sc.world.name, "sun": sun.name}


def material_variant(mat, hue_shift=0.05, roughness_delta=0.08, value_scale=1.0, name=None):
    """Clone a material and apply subtle HSV color and roughness variations."""
    base = _ld_resolve_mat(mat)
    clone = base.copy()
    if name:
        clone.name = name
    nt, bsdf = _ld_ensure_bsdf(clone)
    base_in = bsdf.inputs["Base Color"]
    if base_in.is_linked:
        src = base_in.links[0].from_socket
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Hue"].default_value = (0.5 + float(hue_shift)) % 1.0
        hsv.inputs["Value"].default_value = max(0.05, float(value_scale))
        nt.links.new(src, hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], base_in)
    else:
        r, g, b, a = base_in.default_value
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        nr, ng, nb = colorsys.hsv_to_rgb(
            (h + float(hue_shift)) % 1.0, s, max(0.0, min(1.0, v * float(value_scale)))
        )
        base_in.default_value = (nr, ng, nb, a)
    rough_in = bsdf.inputs["Roughness"]
    if not rough_in.is_linked:
        rough_in.default_value = max(0.02, min(1.0, rough_in.default_value + float(roughness_delta)))
    return clone


def subsurface_preset(kind="wax", color=None, name=None):
    """Create a physically calibrated Subsurface Scattering (SSS) material preset."""
    presets = {
        "wax": ((0.95, 0.88, 0.72), 0.32, 0.75, (1.0, 0.55, 0.25), 0.04, 1.44),
        "jade": ((0.18, 0.58, 0.34), 0.16, 0.65, (0.35, 0.90, 0.45), 0.03, 1.66),
        "milk": ((0.98, 0.97, 0.93), 0.12, 0.95, (1.0, 0.92, 0.78), 0.06, 1.35),
        "leaf": ((0.22, 0.50, 0.12), 0.42, 0.55, (0.55, 0.95, 0.20), 0.02, 1.45),
        "marble": ((0.90, 0.89, 0.87), 0.18, 0.40, (0.95, 0.85, 0.72), 0.025, 1.49),
        "skin_warm": ((0.76, 0.50, 0.38), 0.38, 0.70, (1.0, 0.35, 0.20), 0.02, 1.40),
    }
    if kind not in presets:
        raise ValueError("subsurface_preset: unknown kind {!r} (use {})".format(
            kind, ", ".join(sorted(presets))
        ))
    rgb, rough, sss_w, sss_rad, sss_scale, ior = presets[kind]
    if color is not None:
        rgb = _ld_hex_to_rgb(color) if isinstance(color, str) else tuple(color[:3])
    mat = bpy.data.materials.new(name or ("SSS_" + kind))
    _nt, bsdf = _ld_ensure_bsdf(mat)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = ior
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = sss_w
    if "Subsurface Radius" in bsdf.inputs:
        bsdf.inputs["Subsurface Radius"].default_value = sss_rad
    if "Subsurface Scale" in bsdf.inputs:
        bsdf.inputs["Subsurface Scale"].default_value = sss_scale
    return mat


def anisotropic_metal(color="#d8dce0", roughness=0.22, anisotropy=0.75, brush_axis="Z",
                      name="BrushedMetal"):
    """Create a brushed anisotropic metal material with directional micro-grain."""
    rgb = _ld_hex_to_rgb(color) if isinstance(color, str) else tuple(color[:3])
    rot_map = {"Z": 0.0, "X": 0.25, "Y": 0.5}
    axis = str(brush_axis).upper()
    if axis not in rot_map:
        raise ValueError("anisotropic_metal: brush_axis must be X, Y, or Z")
    mat = bpy.data.materials.new(name)
    nt, bsdf = _ld_ensure_bsdf(mat)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = max(0.02, min(1.0, float(roughness)))
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = max(0.0, min(1.0, float(anisotropy)))
    if "Anisotropic Rotation" in bsdf.inputs:
        bsdf.inputs["Anisotropic Rotation"].default_value = rot_map[axis]

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    scale_vec = (4.0, 4.0, 80.0) if axis == "Z" else ((80.0, 4.0, 4.0) if axis == "X" else (4.0, 80.0, 4.0))
    mapping.inputs["Scale"].default_value = scale_vec
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 12.0
    noise.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def color_harmony(base_hex, scheme="triadic", apply_to=None):
    """Generate a harmonic hex color palette and optionally apply it to a collection or objects."""
    r, g, b = _ld_hex_to_rgb(base_hex)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    schemes = {
        "triadic": [(h, s, v), ((h + 1.0 / 3.0) % 1.0, s, v), ((h + 2.0 / 3.0) % 1.0, s, v)],
        "complementary": [(h, s, v), ((h + 0.5) % 1.0, s, v)],
        "analogous": [((h - 1.0 / 12.0) % 1.0, s, v), (h, s, v), ((h + 1.0 / 12.0) % 1.0, s, v)],
        "split_complementary": [(h, s, v), ((h + 5.0 / 12.0) % 1.0, s, v), ((h + 7.0 / 12.0) % 1.0, s, v)],
        "monochromatic": [(h, s, max(0.2, v * 0.65)), (h, s, v), (h, max(0.1, s * 0.55), min(1.0, v * 1.15))],
    }
    if scheme not in schemes:
        raise ValueError("color_harmony: unknown scheme {!r} (use {})".format(
            scheme, ", ".join(sorted(schemes))
        ))
    palette = [_ld_rgb_to_hex(colorsys.hsv_to_rgb(*hsv)) for hsv in schemes[scheme]]

    if apply_to is not None:
        if isinstance(apply_to, str):
            col = bpy.data.collections.get(apply_to)
            targets = list(col.objects) if col is not None else [
                o for o in bpy.context.scene.objects if o.name == apply_to
            ]
        elif hasattr(apply_to, "objects"):
            targets = list(apply_to.objects)
        else:
            targets = [_ld_resolve_obj(o) for o in apply_to]
        mats = []
        for idx, hex_val in enumerate(palette):
            m = bpy.data.materials.new("Harmony_{}_{}".format(scheme, idx))
            _nt, bsdf = _ld_ensure_bsdf(m)
            bsdf.inputs["Base Color"].default_value = (*_ld_hex_to_rgb(hex_val), 1.0)
            mats.append(m)
        for idx, ob in enumerate(targets):
            if getattr(ob.data, "materials", None) is not None:
                m = mats[idx % len(mats)]
                if ob.data.materials:
                    ob.data.materials[0] = m
                else:
                    ob.data.materials.append(m)
    return palette
