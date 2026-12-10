"""Wave 46 hard-surface & mechanics extension pack (Blender side).

Runs in Blender after kit.py and qc.py inside their shared namespace.
Pure bpy.data + bmesh + mathutils implementation for headless Blender 4.2-5.3 parity.
"""
import math
import random

import bmesh
from mathutils import Vector


def _hs_resolve(ob_or_name):
    if isinstance(ob_or_name, str):
        ob = bpy.data.objects.get(ob_or_name)
        if ob is None:
            raise ValueError("object not found: {!r}".format(ob_or_name))
        return ob
    return ob_or_name


def _hs_mat(name, color, roughness=0.35, metallic=0.0, emission=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    if not getattr(mat, "use_nodes", True):
        mat.use_nodes = True
    nt = getattr(mat, "node_tree", None)
    if nt is not None:
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            rgba = (color[0], color[1], color[2], 1.0) if len(color) == 3 else tuple(color)
            if "Base Color" in bsdf.inputs:
                bsdf.inputs["Base Color"].default_value = rgba
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = float(roughness)
            if "Metallic" in bsdf.inputs:
                bsdf.inputs["Metallic"].default_value = float(metallic)
            if emission > 0.0:
                if "Emission Color" in bsdf.inputs:
                    bsdf.inputs["Emission Color"].default_value = rgba
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = float(emission)
    return mat


def _hs_mesh(name, verts, faces, loc=(0.0, 0.0, 0.0), mat=None, parent=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if mat is not None:
        mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    ob.location = Vector(loc)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _hs_box(name, size, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), mat=None, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(float(size[0]), float(size[1]), float(size[2])), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    if mat is not None:
        mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    ob.location = Vector(loc)
    ob.rotation_euler = tuple(rot)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def panel_cut(ob, thickness=0.02, depth=0.01):
    """Inset individual faces on a mesh to create hard-surface panel lines and grooves."""
    target = _hs_resolve(ob)
    if target.type != "MESH" or target.data is None:
        raise ValueError("panel_cut: target must be a MESH object")
    bm = bmesh.new()
    bm.from_mesh(target.data)
    faces = list(bm.faces)
    if faces:
        bmesh.ops.inset_individual(bm, faces=faces, thickness=float(thickness),
                                   depth=-float(depth))
    bm.to_mesh(target.data)
    bm.free()
    target.data.update()
    return target


def greeble(ob, count=8, height=0.05, seed=1, name=None):
    """Place deterministic surface-aligned micro-detail greeble boxes on a mesh."""
    target = _hs_resolve(ob)
    if target.type != "MESH" or target.data is None or not target.data.polygons:
        raise ValueError("greeble: target must be a non-empty MESH object")
    rng = random.Random(seed)
    m_det = _hs_mat("HS_Greeble", (0.35, 0.37, 0.40), roughness=0.4, metallic=0.65)
    polys = sorted(target.data.polygons, key=lambda p: -p.area)
    base_name = name or (target.name + "_Greeble")
    created = []
    for i in range(max(1, int(count))):
        poly = polys[i % len(polys)]
        side = max(0.02, math.sqrt(max(poly.area, 1e-4)) * rng.uniform(0.18, 0.38))
        h = float(height) * rng.uniform(0.5, 1.4)
        rot = poly.normal.to_track_quat("Z", "Y").to_euler()
        loc = Vector(poly.center) + Vector(poly.normal) * (h * 0.5)
        box = _hs_box("{}_{:02d}".format(base_name, i + 1), (side, side * rng.uniform(0.6, 1.3), h),
                      loc=loc, rot=rot, mat=m_det, parent=target)
        created.append(box)
    return created


def array_linear(ob, count=5, offset=(1.0, 0.0, 0.0), scale_step=1.0, rot_step=(0.0, 0.0, 0.0)):
    """Create a linear array of linked copies with optional progressive scale and rotation."""
    src = _hs_resolve(ob)
    count = max(1, int(count))
    off = Vector((float(offset[0]), float(offset[1]), float(offset[2])))
    created = []
    for i in range(count):
        copy = bpy.data.objects.new("{}_Lin{:02d}".format(src.name, i + 1), src.data)
        copy.location = src.location + off * (i + 1)
        factor = float(scale_step) ** (i + 1)
        copy.scale = (src.scale.x * factor, src.scale.y * factor, src.scale.z * factor)
        copy.rotation_euler = (
            src.rotation_euler.x + math.radians(float(rot_step[0])) * (i + 1),
            src.rotation_euler.y + math.radians(float(rot_step[1])) * (i + 1),
            src.rotation_euler.z + math.radians(float(rot_step[2])) * (i + 1),
        )
        bpy.context.scene.collection.objects.link(copy)
        created.append(copy)
    return created


def gear(teeth=16, module=0.01, thickness=0.02, bore=0.02, loc=(0.0, 0.0, 0.0), name="Gear"):
    """Build a parametric toothed spur gear with central bore."""
    teeth = max(5, int(teeth))
    m = max(0.001, float(module))
    pitch_r = 0.5 * teeth * m
    outer_r = pitch_r + m
    root_r = max(0.002, pitch_r - 1.25 * m)
    bore_r = min(max(0.001, float(bore) * 0.5), root_r * 0.75)
    h = float(thickness)

    pts_per_tooth = 4
    total_pts = teeth * pts_per_tooth
    outer_bot, outer_top = [], []
    inner_bot, inner_top = [], []
    for i in range(total_pts):
        ang = 2.0 * math.pi * i / total_pts
        step = i % pts_per_tooth
        r_out = outer_r if step in (1, 2) else root_r
        ca, sa = math.cos(ang), math.sin(ang)
        outer_bot.append((r_out * ca, r_out * sa, 0.0))
        outer_top.append((r_out * ca, r_out * sa, h))
        inner_bot.append((bore_r * ca, bore_r * sa, 0.0))
        inner_top.append((bore_r * ca, bore_r * sa, h))

    verts = outer_bot + outer_top + inner_bot + inner_top
    n = total_pts
    faces = []
    for i in range(n):
        j = (i + 1) % n
        ob0, ob1 = i, j
        ot0, ot1 = n + i, n + j
        ib0, ib1 = 2 * n + i, 2 * n + j
        it0, it1 = 3 * n + i, 3 * n + j
        faces.append((ob0, ob1, ot1, ot0))
        faces.append((ib1, ib0, it0, it1))
        faces.append((ot0, ot1, it1, it0))
        faces.append((ib0, ib1, ob1, ob0))

    m_steel = _hs_mat("HS_Steel", (0.62, 0.64, 0.67), roughness=0.3, metallic=0.92)
    return _hs_mesh(name, verts, faces, loc=loc, mat=m_steel)


def bolt(radius=0.008, length=0.06, head_height=0.008, loc=(0.0, 0.0, 0.0), name="Bolt"):
    """Build a parametric hex-head mechanical bolt with shaft and washer collar."""
    root = bpy.data.objects.new(name, None)
    root.location = Vector(loc)
    bpy.context.scene.collection.objects.link(root)
    m_steel = _hs_mat("HS_Steel", (0.62, 0.64, 0.67), roughness=0.3, metallic=0.92)

    r = float(radius)
    hh = float(head_height)
    ln = float(length)

    head_mesh = bpy.data.meshes.new(name + "_Head")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6,
                          radius1=r * 1.8, radius2=r * 1.8, depth=hh)
    bm.to_mesh(head_mesh)
    bm.free()
    head_mesh.materials.append(m_steel)
    head_ob = bpy.data.objects.new(name + "_Head", head_mesh)
    head_ob.location = Vector((0.0, 0.0, hh * 0.5))
    bpy.context.scene.collection.objects.link(head_ob)
    head_ob.parent = root

    shaft_mesh = bpy.data.meshes.new(name + "_Shaft")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16,
                          radius1=r, radius2=r, depth=ln)
    bm.to_mesh(shaft_mesh)
    bm.free()
    shaft_mesh.materials.append(m_steel)
    shaft_ob = bpy.data.objects.new(name + "_Shaft", shaft_mesh)
    shaft_ob.location = Vector((0.0, 0.0, -ln * 0.5))
    bpy.context.scene.collection.objects.link(shaft_ob)
    shaft_ob.parent = root
    return root


def spring(radius=0.04, wire_radius=0.004, turns=6, height=0.16, segments_per_turn=16,
           loc=(0.0, 0.0, 0.0), name="Spring"):
    """Build a 3D helical coil spring as a beveled curve."""
    turns = max(1, int(turns))
    spt = max(6, int(segments_per_turn))
    total = turns * spt
    curve_data = bpy.data.curves.new(name, type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = float(wire_radius)
    curve_data.bevel_resolution = 4
    spline = curve_data.splines.new("POLY")
    spline.points.add(total)
    for i in range(total + 1):
        u = i / total
        ang = u * turns * 2.0 * math.pi
        spline.points[i].co = (math.cos(ang) * float(radius), math.sin(ang) * float(radius),
                               u * float(height), 1.0)
    m_steel = _hs_mat("HS_Steel", (0.62, 0.64, 0.67), roughness=0.3, metallic=0.92)
    curve_data.materials.append(m_steel)
    ob = bpy.data.objects.new(name, curve_data)
    ob.location = Vector(loc)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _revolve(profile_rz, segments=24):
    """Revolve a list of (radius, z) pairs around Z into (verts, faces)."""
    verts = []
    faces = []
    segs = max(6, int(segments))
    rings = len(profile_rz)
    for r, z in profile_rz:
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            verts.append((r * math.cos(ang), r * math.sin(ang), z))
    for ri in range(rings - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            a = ri * segs + s
            b = ri * segs + sn
            c = (ri + 1) * segs + sn
            d = (ri + 1) * segs + s
            faces.append((a, b, c, d))
    return verts, faces


def packaging(kind="box", width=0.1, depth=0.06, height=0.18, loc=(0.0, 0.0, 0.0),
              name="Packaging"):
    """Build product packaging geometry (box, bottle, can, or tube)."""
    kind = str(kind).lower()
    if kind not in ("box", "bottle", "can", "tube"):
        raise ValueError("packaging: kind must be box, bottle, can, or tube")
    w, d, h = float(width), float(depth), float(height)
    m_pack = _hs_mat("HS_Packaging", (0.92, 0.91, 0.88), roughness=0.45)

    if kind == "box":
        return _hs_box(name, (w, d, h), (loc[0], loc[1], loc[2] + h * 0.5), mat=m_pack)
    r = w * 0.5
    if kind == "bottle":
        prof = [
            (0.001, 0.0), (r, 0.0), (r, h * 0.62), (r * 0.42, h * 0.78),
            (r * 0.36, h * 0.94), (r * 0.40, h), (0.001, h),
        ]
    elif kind == "can":
        prof = [
            (0.001, 0.0), (r * 0.92, 0.0), (r, h * 0.04), (r, h * 0.94),
            (r * 0.90, h), (0.001, h),
        ]
    else:
        prof = [
            (0.001, 0.0), (r * 0.45, 0.0), (r * 0.45, h * 0.12),
            (r * 0.95, h * 0.28), (r, h * 0.95), (r * 0.15, h), (0.001, h),
        ]
    verts, faces = _revolve(prof, segments=24)
    return _hs_mesh(name, verts, faces, loc=loc, mat=m_pack)


def sign(width=2.0, height=0.6, depth=0.14, color=(0.1, 0.85, 1.0), strength=4.0,
         loc=(0.0, 0.0, 0.0), name="Sign"):
    """Create an illuminated sign box with dark metal casing and glowing front panel."""
    root = bpy.data.objects.new(name, None)
    root.location = Vector(loc)
    bpy.context.scene.collection.objects.link(root)
    m_case = _hs_mat("HS_SignCase", (0.12, 0.12, 0.14), roughness=0.4, metallic=0.8)
    m_glow = _hs_mat(name + "_Glow", color, roughness=0.2, emission=strength)
    w, h, d = float(width), float(height), float(depth)
    _hs_box(name + "_Case", (w, d, h), (0.0, 0.0, 0.0), mat=m_case, parent=root)
    _hs_box(name + "_Face", (w - 0.08, 0.02, h - 0.08), (0.0, -d * 0.5 - 0.01, 0.0),
            mat=m_glow, parent=root)
    return root


def neon(points, radius=0.018, color=(1.0, 0.15, 0.65), strength=6.0, name="Neon"):
    """Create a glowing 3D neon tube curve along a sequence of 3D points."""
    if len(points) < 2:
        raise ValueError("neon: need at least 2 points")
    curve_data = bpy.data.curves.new(name, type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = float(radius)
    curve_data.bevel_resolution = 4
    spline = curve_data.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for i, pt in enumerate(points):
        spline.points[i].co = (float(pt[0]), float(pt[1]), float(pt[2]), 1.0)
    m_neon = _hs_mat(name + "_Emit", color, roughness=0.15, emission=strength)
    curve_data.materials.append(m_neon)
    ob = bpy.data.objects.new(name, curve_data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def loft(profiles, closed=False, cap=True, name="Loft"):
    """Skin a quad mesh across a list of 3D profile loops of equal point count."""
    if len(profiles) < 2:
        raise ValueError("loft: need at least 2 profile loops")
    ring_len = len(profiles[0])
    if ring_len < 3 or any(len(p) != ring_len for p in profiles):
        raise ValueError("loft: every profile must have the same length >= 3")
    verts = []
    for ring in profiles:
        for pt in ring:
            verts.append((float(pt[0]), float(pt[1]), float(pt[2])))
    faces = []
    n_rings = len(profiles)
    span_count = n_rings if closed else (n_rings - 1)
    for r in range(span_count):
        rn = (r + 1) % n_rings
        for i in range(ring_len):
            j = (i + 1) % ring_len
            a = r * ring_len + i
            b = r * ring_len + j
            c = rn * ring_len + j
            d = rn * ring_len + i
            faces.append((a, b, c, d))
    if cap and not closed:
        faces.append(tuple(range(ring_len - 1, -1, -1)))
        base = (n_rings - 1) * ring_len
        faces.append(tuple(base + i for i in range(ring_len)))
    return _hs_mesh(name, verts, faces)


def sweep(profile, path, cap=True, name="Sweep"):
    """Sweep a 2D [(x, y), ...] profile loop along a 3D [(x, y, z), ...] path."""
    if len(path) < 2:
        raise ValueError("sweep: path must have at least 2 points")
    if len(profile) < 3:
        raise ValueError("sweep: profile must have at least 3 2D points")
    pts = [Vector((float(p[0]), float(p[1]), float(p[2]))) for p in path]
    loops = []
    for i, p in enumerate(pts):
        if i == 0:
            tan = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tan = (pts[-1] - pts[-2]).normalized()
        else:
            tan = (pts[i + 1] - pts[i - 1]).normalized()
        up_ref = Vector((0.0, 0.0, 1.0)) if abs(tan.z) < 0.95 else Vector((1.0, 0.0, 0.0))
        right = tan.cross(up_ref).normalized()
        up = right.cross(tan).normalized()
        loops.append([p + right * float(x) + up * float(y) for x, y in profile])
    return loft(loops, closed=False, cap=cap, name=name)


def retopo_quad(ob, voxel_size=0.05):
    """Add or update a Voxel Remesh modifier on a mesh object."""
    target = _hs_resolve(ob)
    if target.type != "MESH":
        raise ValueError("retopo_quad: target must be a MESH object")
    mod = target.modifiers.get("RetopoQuad")
    if mod is None:
        mod = target.modifiers.new("RetopoQuad", type="REMESH")
    mod.mode = "VOXEL"
    mod.voxel_size = max(0.002, float(voxel_size))
    mod.use_smooth_shade = True
    return target


def lod(ob, ratios=(0.5, 0.25, 0.1), name=None):
    """Create a Level-of-Detail chain of mesh copies with Decimate modifiers."""
    src = _hs_resolve(ob)
    if src.type != "MESH" or src.data is None:
        raise ValueError("lod: target must be a MESH object")
    base = name or src.name
    created = []
    for idx, ratio in enumerate(ratios, start=1):
        copy = bpy.data.objects.new("{}_LOD{:d}".format(base, idx), src.data.copy())
        copy.location = src.location.copy()
        copy.rotation_euler = src.rotation_euler.copy()
        copy.scale = src.scale.copy()
        mod = copy.modifiers.new("LOD_Decimate", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.01, min(1.0, float(ratio)))
        bpy.context.scene.collection.objects.link(copy)
        created.append(copy)
    return created


def explode_lines(originals, radius=0.004, name="ExplodeLines"):
    """Draw 3D technical leader lines between original positions and current object locations."""
    if not originals:
        raise ValueError("explode_lines: originals dict must not be empty")
    curve_data = bpy.data.curves.new(name, type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = float(radius)
    curve_data.bevel_resolution = 2
    count = 0
    for obj_name, orig_pos in originals.items():
        ob = bpy.data.objects.get(obj_name)
        if ob is None:
            continue
        p0 = Vector((float(orig_pos[0]), float(orig_pos[1]), float(orig_pos[2])))
        p1 = ob.location.copy()
        if (p1 - p0).length < 1e-5:
            continue
        spline = curve_data.splines.new("POLY")
        spline.points.add(1)
        spline.points[0].co = (p0.x, p0.y, p0.z, 1.0)
        spline.points[1].co = (p1.x, p1.y, p1.z, 1.0)
        count += 1
    ob = bpy.data.objects.new(name, curve_data)
    bpy.context.scene.collection.objects.link(ob)
    return ob
