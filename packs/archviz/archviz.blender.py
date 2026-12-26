"""Architectural building helpers (Idea 217)."""
import bmesh

REFERENCE = """\
  window_frame(width=1.2, height=1.4, depth=0.14, frame=0.06, name="Window")   parametric window with glass pane
  door_frame(width=0.9, height=2.1, depth=0.14, open_deg=0.0, name="Door")     parametric door with frame and leaf
  baseboard(points, height=0.1, thickness=0.02, name="Baseboard")              skirting board along (x, y) wall points
  floorplan_walls(segments, height=2.7, thickness=0.18, name="Walls")          extruded wall segments from [(x1,y1,x2,y2), ...]
"""


def _arch_box(name, size, loc=(0.0, 0.0, 0.0), mat=None):
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    ob.location = loc
    bpy.context.collection.objects.link(ob)
    if mat is not None:
        ob.data.materials.append(mat)
    return ob


def _arch_mat(name, rgba, roughness=0.5, transmission=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = transmission
    return mat


def window_frame(width=1.2, height=1.4, depth=0.14, frame=0.06, name="Window"):
    """Create a parametric architectural window frame with a glass pane."""
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    frame_mat = _arch_mat("ArchvizFrame", (0.88, 0.88, 0.86, 1.0), roughness=0.35)
    glass_mat = _arch_mat("ArchvizGlass", (0.85, 0.94, 0.98, 1.0), roughness=0.05, transmission=0.92)
    parts = [
        (name + "_Bottom", (width, depth, frame), (0.0, 0.0, frame * 0.5), frame_mat),
        (name + "_Top", (width, depth, frame), (0.0, 0.0, height - frame * 0.5), frame_mat),
        (name + "_Left", (frame, depth, height - 2 * frame), (-width * 0.5 + frame * 0.5, 0.0, height * 0.5), frame_mat),
        (name + "_Right", (frame, depth, height - 2 * frame), (width * 0.5 - frame * 0.5, 0.0, height * 0.5), frame_mat),
        (name + "_Glass", (max(0.05, width - 2 * frame), 0.015, max(0.05, height - 2 * frame)), (0.0, 0.0, height * 0.5), glass_mat),
    ]
    for pname, size, loc, mat in parts:
        ob = _arch_box(pname, size, loc, mat)
        ob.parent = root
    return root


def door_frame(width=0.9, height=2.1, depth=0.14, open_deg=0.0, name="Door"):
    """Create a parametric door frame with hinged door leaf."""
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    frame_mat = _arch_mat("ArchvizDoorFrame", (0.82, 0.80, 0.76, 1.0), roughness=0.4)
    leaf_mat = _arch_mat("ArchvizDoorLeaf", (0.45, 0.30, 0.18, 1.0), roughness=0.45)
    t = 0.06
    for pname, size, loc in (
        (name + "_Top", (width + 2 * t, depth, t), (0.0, 0.0, height + t * 0.5)),
        (name + "_Left", (t, depth, height), (-width * 0.5 - t * 0.5, 0.0, height * 0.5)),
        (name + "_Right", (t, depth, height), (width * 0.5 + t * 0.5, 0.0, height * 0.5)),
    ):
        ob = _arch_box(pname, size, loc, frame_mat)
        ob.parent = root
    hinge = bpy.data.objects.new(name + "_Hinge", None)
    hinge.location = (-width * 0.5, 0.0, 0.0)
    hinge.rotation_euler = (0.0, 0.0, math.radians(open_deg))
    hinge.parent = root
    bpy.context.collection.objects.link(hinge)
    leaf = _arch_box(name + "_Leaf", (width - 0.01, 0.045, height - 0.01), (width * 0.5, 0.0, height * 0.5), leaf_mat)
    leaf.parent = hinge
    return root


def baseboard(points, height=0.1, thickness=0.02, name="Baseboard"):
    """Create a skirting/baseboard along a list of (x, y) wall corner points."""
    if len(points) < 2:
        raise ValueError("baseboard needs at least 2 (x, y) points")
    mat = _arch_mat("ArchvizBaseboard", (0.92, 0.92, 0.90, 1.0), roughness=0.35)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    for idx in range(len(points) - 1):
        x1, y1 = points[idx]
        x2, y2 = points[idx + 1]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 1e-4:
            continue
        seg = _arch_box("{}_{}".format(name, idx), (length, thickness, height),
                        ((x1 + x2) * 0.5, (y1 + y2) * 0.5, height * 0.5), mat)
        seg.rotation_euler = (0.0, 0.0, math.atan2(dy, dx))
        seg.parent = root
    return root


def floorplan_walls(segments, height=2.7, thickness=0.18, name="Walls"):
    """Create wall boxes from [(x1, y1, x2, y2), ...] segments."""
    if not segments:
        raise ValueError("floorplan_walls needs at least one segment")
    mat = _arch_mat("ArchvizWall", (0.90, 0.89, 0.86, 1.0), roughness=0.75)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    for idx, (x1, y1, x2, y2) in enumerate(segments):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 1e-4:
            continue
        wall = _arch_box("{}_{}".format(name, idx), (length, thickness, height),
                         ((x1 + x2) * 0.5, (y1 + y2) * 0.5, height * 0.5), mat)
        wall.rotation_euler = (0.0, 0.0, math.atan2(dy, dx))
        wall.parent = root
    return root
