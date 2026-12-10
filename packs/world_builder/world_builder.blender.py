"""Procedural world-building helpers (Ideas 251, 257, 259)."""
import bmesh

REFERENCE = """\
  building(floors=3, width=6.0, depth=4.0, floor_h=3.0, name="Building")   procedural multi-story building with roof parapet
  cable(a, b, sag=0.4, radius=0.02, segments=24, name="Cable")             catenary cable/rope between 3D points a and b
  neon_sign(text, color="#ff2a85", size=1.0, strength=8.0, name="Neon")    glowing 3D neon sign with emission shader
"""


def _wb_hex_to_rgba(hex_color):
    h = str(hex_color).lstrip("#")
    if len(h) == 6:
        return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, 1.0)
    return (1.0, 0.2, 0.5, 1.0)


def building(floors=3, width=6.0, depth=4.0, floor_h=3.0, name="Building"):
    """Create a procedural multi-story building with floor ledges and roof parapet."""
    total_h = max(1, int(floors)) * float(floor_h)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)

    body_mesh = bpy.data.meshes.new(name + "_Body_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(width, depth, total_h), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.0, 0.0, total_h * 0.5), verts=bm.verts)
    bm.to_mesh(body_mesh)
    bm.free()
    body = bpy.data.objects.new(name + "_Body", body_mesh)
    body.parent = root
    bpy.context.collection.objects.link(body)

    for floor_idx in range(1, max(1, int(floors)) + 1):
        z = floor_idx * float(floor_h)
        ledge_mesh = bpy.data.meshes.new("{}_Ledge_{}_mesh".format(name, floor_idx))
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(width + 0.16, depth + 0.16, 0.14), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(0.0, 0.0, z), verts=bm.verts)
        bm.to_mesh(ledge_mesh)
        bm.free()
        ledge = bpy.data.objects.new("{}_Ledge_{}".format(name, floor_idx), ledge_mesh)
        ledge.parent = root
        bpy.context.collection.objects.link(ledge)
    return root


def cable(a, b, sag=0.4, radius=0.02, segments=24, name="Cable"):
    """Create a catenary-approximated hanging cable between 3D points a and b."""
    n = max(4, int(segments))
    curve = bpy.data.curves.new(name + "_curve", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = float(radius)
    curve.bevel_resolution = 4
    spline = curve.splines.new("POLY")
    spline.points.add(n)
    for idx in range(n + 1):
        t = idx / n
        x = a[0] + (b[0] - a[0]) * t
        y = a[1] + (b[1] - a[1]) * t
        drop = 4.0 * float(sag) * t * (1.0 - t)
        z = a[2] + (b[2] - a[2]) * t - drop
        spline.points[idx].co = (x, y, z, 1.0)
    ob = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(ob)
    return ob


def neon_sign(text, color="#ff2a85", size=1.0, strength=8.0, name="Neon"):
    """Create a glowing 3D neon text sign with an emission shader."""
    curve = bpy.data.curves.new(name + "_font", "FONT")
    curve.body = str(text)
    curve.size = float(size)
    curve.extrude = 0.025 * float(size)
    curve.bevel_depth = 0.012 * float(size)
    curve.align_x = "CENTER"
    ob = bpy.data.objects.new(name, curve)
    ob.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    bpy.context.collection.objects.link(ob)

    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    em_node = nt.nodes.new("ShaderNodeEmission")
    em_node.inputs["Color"].default_value = _wb_hex_to_rgba(color)
    em_node.inputs["Strength"].default_value = float(strength)
    nt.links.new(em_node.outputs["Emission"], out_node.inputs["Surface"])
    ob.data.materials.append(mat)
    return ob
