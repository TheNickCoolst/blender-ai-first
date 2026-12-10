# Blender side of the `shaders` extension (idea #274: special procedural shader presets).


def _parse_rgba(color):
    if isinstance(color, str):
        hex_str = color.strip().lstrip("#")
        if len(hex_str) != 6:
            raise ValueError("shader: color must be #rrggbb or (r, g, b)")
        r = int(hex_str[0:2], 16) / 255.0
        g = int(hex_str[2:4], 16) / 255.0
        b = int(hex_str[4:6], 16) / 255.0
        return (r ** 2.2, g ** 2.2, b ** 2.2, 1.0)
    if isinstance(color, (list, tuple)) and len(color) in (3, 4):
        vals = [float(c) for c in color]
        return (vals[0], vals[1], vals[2], vals[3] if len(vals) == 4 else 1.0)
    raise ValueError("shader: color must be #rrggbb or (r, g, b)")


def _new_material(name):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return mat, nt


def _assign(mat, obj):
    if obj is None:
        return
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None or not hasattr(ob.data, "materials"):
        raise ValueError("shader: cannot assign material to {!r}".format(obj))
    ob.data.materials.clear()
    ob.data.materials.append(mat)


def neon(name="Neon", color="#00f0ff", strength=12.0, obj=None):
    """Create a bright emissive neon shader material."""
    mat, nt = _new_material(name)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = _parse_rgba(color)
    emit.inputs["Strength"].default_value = float(strength)
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    _assign(mat, obj)
    return mat


def hologram(name="Hologram", color="#00e5ff", strength=4.0, fresnel=0.35, obj=None):
    """Create a Fresnel-based translucent hologram shader material."""
    mat, nt = _new_material(name)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    emit = nt.nodes.new("ShaderNodeEmission")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = max(0.01, min(0.99, float(fresnel)))
    emit.inputs["Color"].default_value = _parse_rgba(color)
    emit.inputs["Strength"].default_value = float(strength)
    nt.links.new(lw.outputs["Facing"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    _assign(mat, obj)
    return mat


def x_ray(name="XRay", color="#40a0ff", opacity=0.25, strength=2.0, obj=None):
    """Create an X-ray edge-glow translucent shader material."""
    mat, nt = _new_material(name)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    emit = nt.nodes.new("ShaderNodeEmission")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    add_node = nt.nodes.new("ShaderNodeMath")
    add_node.operation = "ADD"
    add_node.use_clamp = True
    lw.inputs["Blend"].default_value = 0.4
    add_node.inputs[1].default_value = max(0.0, min(1.0, float(opacity)))
    emit.inputs["Color"].default_value = _parse_rgba(color)
    emit.inputs["Strength"].default_value = float(strength)
    nt.links.new(lw.outputs["Fresnel"], add_node.inputs[0])
    nt.links.new(add_node.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    _assign(mat, obj)
    return mat
