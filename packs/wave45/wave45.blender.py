"""Wave 45 architecture extension pack (Blender side).

Runs in Blender after kit.py and qc.py inside their shared namespace.
Pure bpy.data + bmesh + mathutils implementation for headless Blender 4.2-5.3 parity.
"""
import math
import random

import bmesh
from mathutils import Matrix, Vector


def _arch_mat(name, color, roughness=0.6, metallic=0.0, emission=0.0, transmission=0.0):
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
            if transmission > 0.0 and "Transmission Weight" in bsdf.inputs:
                bsdf.inputs["Transmission Weight"].default_value = float(transmission)
    return mat


def _arch_empty(name, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), parent=None):
    ob = bpy.data.objects.new(name, None)
    ob.location = Vector(loc)
    ob.rotation_euler = tuple(rot)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _arch_box(name, size, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), mat=None, parent=None):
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


def _arch_mesh(name, verts, faces, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0),
               mat=None, parent=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if mat is not None:
        mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    ob.location = Vector(loc)
    ob.rotation_euler = tuple(rot)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def _arch_point(item):
    if isinstance(item, str):
        ob = bpy.data.objects.get(item)
        if ob is None:
            raise ValueError("object not found: {!r}".format(item))
        return ob.matrix_world.translation.copy()
    if hasattr(item, "matrix_world"):
        return item.matrix_world.translation.copy()
    return Vector((float(item[0]), float(item[1]), float(item[2])))


def floorplan(rooms, wall_height=2.8, wall_thick=0.15, name="Floorplan"):
    """Build multiple connected rooms (floors + perimeter walls) from a 2D floorplan spec."""
    if not rooms:
        raise ValueError("floorplan: rooms list must not be empty")
    root = _arch_empty(name)
    m_floor = _arch_mat("Arch_Floor", (0.55, 0.45, 0.35), roughness=0.65)
    m_wall = _arch_mat("Arch_Wall", (0.85, 0.84, 0.80), roughness=0.8)
    h = float(wall_height)
    t = float(wall_thick)

    for idx, spec in enumerate(rooms):
        if isinstance(spec, dict):
            rname = spec.get("name", "Room_{:d}".format(idx + 1))
            x, y = float(spec.get("x", 0.0)), float(spec.get("y", 0.0))
            w, d = float(spec["w"]), float(spec["d"])
        else:
            rname = "Room_{:d}".format(idx + 1)
            x, y, w, d = float(spec[0]), float(spec[1]), float(spec[2]), float(spec[3])
        cx, cy = x + w * 0.5, y + d * 0.5
        _arch_box(rname + "_Floor", (w, d, 0.12), (cx, cy, -0.06), mat=m_floor, parent=root)
        _arch_box(rname + "_WallS", (w + t, t, h), (cx, y, h * 0.5), mat=m_wall, parent=root)
        _arch_box(rname + "_WallN", (w + t, t, h), (cx, y + d, h * 0.5), mat=m_wall, parent=root)
        _arch_box(rname + "_WallW", (t, d, h), (x, cy, h * 0.5), mat=m_wall, parent=root)
        _arch_box(rname + "_WallE", (t, d, h), (x + w, cy, h * 0.5), mat=m_wall, parent=root)
    return root


def roof(width=6.0, depth=4.0, height=1.8, style="gable", overhang=0.3,
         loc=(0.0, 0.0, 0.0), name="Roof"):
    """Build a procedural gable, hip, shed, or flat roof mesh with overhang."""
    style = str(style).lower()
    if style not in ("gable", "hip", "shed", "flat"):
        raise ValueError("roof: style must be gable, hip, shed, or flat")
    w = float(width) + 2.0 * float(overhang)
    d = float(depth) + 2.0 * float(overhang)
    h = float(height)
    hw, hd = w * 0.5, d * 0.5
    m_roof = _arch_mat("Arch_Roof", (0.42, 0.18, 0.14), roughness=0.75)

    if style == "flat":
        return _arch_box(name, (w, d, max(0.15, h * 0.15)),
                         (loc[0], loc[1], loc[2] + max(0.075, h * 0.075)), mat=m_roof)
    if style == "shed":
        verts = [
            (-hw, -hd, 0.0), (hw, -hd, 0.0), (hw, hd, 0.0), (-hw, hd, 0.0),
            (-hw, -hd, h * 0.15), (hw, -hd, h * 0.15), (hw, hd, h), (-hw, hd, h),
        ]
        faces = [
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
        ]
        return _arch_mesh(name, verts, faces, loc=loc, mat=m_roof)
    if style == "gable":
        verts = [
            (-hw, -hd, 0.0), (hw, -hd, 0.0), (hw, hd, 0.0), (-hw, hd, 0.0),
            (-hw, 0.0, h), (hw, 0.0, h),
        ]
        faces = [
            (0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5),
        ]
        return _arch_mesh(name, verts, faces, loc=loc, mat=m_roof)
    # hip
    ridge = max(0.0, hw - hd * 0.6)
    verts = [
        (-hw, -hd, 0.0), (hw, -hd, 0.0), (hw, hd, 0.0), (-hw, hd, 0.0),
        (-ridge, 0.0, h), (ridge, 0.0, h),
    ]
    faces = [
        (0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5),
    ]
    return _arch_mesh(name, verts, faces, loc=loc, mat=m_roof)


def window(width=1.2, height=1.4, depth=0.18, panes=(2, 2),
           loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), name="Window"):
    """Create a framed window with sill, mullions, and glass pane."""
    root = _arch_empty(name, loc=loc, rot=rot)
    m_frame = _arch_mat("Arch_WindowFrame", (0.92, 0.92, 0.90), roughness=0.45)
    m_glass = _arch_mat("Arch_Glass", (0.78, 0.88, 0.95), roughness=0.05, transmission=0.85)
    w, h, d = float(width), float(height), float(depth)
    f = min(0.07, w * 0.1, h * 0.1)

    _arch_box(name + "_Top", (w, d, f), (0.0, 0.0, h * 0.5 - f * 0.5), mat=m_frame, parent=root)
    _arch_box(name + "_Bot", (w, d, f), (0.0, 0.0, -h * 0.5 + f * 0.5), mat=m_frame, parent=root)
    _arch_box(name + "_Left", (f, d, h - 2 * f), (-w * 0.5 + f * 0.5, 0.0, 0.0),
              mat=m_frame, parent=root)
    _arch_box(name + "_Right", (f, d, h - 2 * f), (w * 0.5 - f * 0.5, 0.0, 0.0),
              mat=m_frame, parent=root)
    _arch_box(name + "_Sill", (w + 0.1, d + 0.08, 0.05), (0.0, 0.0, -h * 0.5 - 0.025),
              mat=m_frame, parent=root)
    _arch_box(name + "_Glass", (w - 2 * f, 0.015, h - 2 * f), (0.0, 0.0, 0.0),
              mat=m_glass, parent=root)

    cols, rows = max(1, int(panes[0])), max(1, int(panes[1]))
    for c in range(1, cols):
        x = -w * 0.5 + w * (c / cols)
        _arch_box("{}_MullV{:d}".format(name, c), (0.03, d * 0.5, h - 2 * f), (x, 0.0, 0.0),
                  mat=m_frame, parent=root)
    for r in range(1, rows):
        z = -h * 0.5 + h * (r / rows)
        _arch_box("{}_MullH{:d}".format(name, r), (w - 2 * f, d * 0.5, 0.03), (0.0, 0.0, z),
                  mat=m_frame, parent=root)
    return root


def door(width=0.95, height=2.1, depth=0.16, open=0.0,
         loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), name="Door"):
    """Create a framed door with hinged leaf (open in degrees) and handle."""
    root = _arch_empty(name, loc=loc, rot=rot)
    m_frame = _arch_mat("Arch_DoorFrame", (0.85, 0.85, 0.83), roughness=0.5)
    m_leaf = _arch_mat("Arch_DoorWood", (0.42, 0.27, 0.16), roughness=0.55)
    m_metal = _arch_mat("Arch_Handle", (0.82, 0.80, 0.72), roughness=0.25, metallic=0.95)
    w, h, d = float(width), float(height), float(depth)
    f = 0.07

    _arch_box(name + "_Top", (w + 2 * f, d, f), (0.0, 0.0, h + f * 0.5), mat=m_frame, parent=root)
    _arch_box(name + "_Left", (f, d, h), (-w * 0.5 - f * 0.5, 0.0, h * 0.5),
              mat=m_frame, parent=root)
    _arch_box(name + "_Right", (f, d, h), (w * 0.5 + f * 0.5, 0.0, h * 0.5),
              mat=m_frame, parent=root)

    hinge = _arch_empty(name + "_Hinge", loc=(-w * 0.5, 0.0, 0.0),
                        rot=(0.0, 0.0, math.radians(float(open))), parent=root)
    _arch_box(name + "_Leaf", (w, 0.045, h), (w * 0.5, 0.0, h * 0.5), mat=m_leaf, parent=hinge)
    _arch_box(name + "_Handle", (0.12, 0.12, 0.025), (w - 0.12, 0.0, 1.0),
              mat=m_metal, parent=hinge)
    return root


def building(width=10.0, depth=8.0, floors=4, floor_height=3.0, lit_ratio=0.35, seed=1,
             loc=(0.0, 0.0, 0.0), name="Building"):
    """Create a parametric multi-story building with ledges and lit/unlit facade windows."""
    root = _arch_empty(name, loc=loc)
    rng = random.Random(seed)
    w, d = float(width), float(depth)
    floors = max(1, int(floors))
    fh = float(floor_height)
    total_h = floors * fh

    m_wall = _arch_mat("Arch_Facade", (0.68, 0.67, 0.65), roughness=0.8)
    m_ledge = _arch_mat("Arch_Ledge", (0.48, 0.48, 0.50), roughness=0.7)
    m_dark = _arch_mat("Arch_WinDark", (0.12, 0.16, 0.22), roughness=0.15)
    m_lit = _arch_mat("Arch_WinLit", (1.0, 0.86, 0.55), roughness=0.2, emission=2.5)

    _arch_box(name + "_Core", (w, d, total_h), (0.0, 0.0, total_h * 0.5), mat=m_wall, parent=root)
    _arch_box(name + "_RoofRim", (w + 0.3, d + 0.3, 0.4), (0.0, 0.0, total_h + 0.2),
              mat=m_ledge, parent=root)

    cols_x = max(2, int(w / 2.2))
    for fl in range(floors):
        z_floor = fl * fh
        _arch_box("{}_Ledge{:d}".format(name, fl), (w + 0.2, d + 0.2, 0.16),
                  (0.0, 0.0, z_floor + fh), mat=m_ledge, parent=root)
        for ci in range(cols_x):
            wx = -w * 0.5 + (ci + 0.5) * (w / cols_x)
            wz = z_floor + fh * 0.55
            for side_name, sy in (("F", -d * 0.5 - 0.02), ("B", d * 0.5 + 0.02)):
                mat = m_lit if rng.random() < float(lit_ratio) else m_dark
                _arch_box("{}_W{}_{}_{}".format(name, side_name, fl, ci),
                          (1.1, 0.06, 1.4), (wx, sy, wz), mat=mat, parent=root)
    return root


def road(points, width=6.0, sidewalk=1.5, curb_height=0.15, name="Road"):
    """Create a road strip with raised sidewalks and dashed lane markings along 3D points."""
    if len(points) < 2:
        raise ValueError("road: need at least 2 points")
    pts = [_arch_point(p) for p in points]
    root = _arch_empty(name)
    m_asphalt = _arch_mat("Arch_Asphalt", (0.14, 0.14, 0.15), roughness=0.85)
    m_walk = _arch_mat("Arch_Sidewalk", (0.58, 0.58, 0.56), roughness=0.8)
    m_dash = _arch_mat("Arch_LaneMark", (0.95, 0.95, 0.92), roughness=0.5)

    w = float(width)
    sw = float(sidewalk)
    ch = float(curb_height)

    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        seg = b - a
        length = seg.length
        if length < 1e-4:
            continue
        mid = (a + b) * 0.5
        yaw = math.atan2(seg.y, seg.x)
        _arch_box("{}_Seg{:d}".format(name, i), (length, w, 0.08),
                  (mid.x, mid.y, mid.z - 0.04), (0.0, 0.0, yaw), mat=m_asphalt, parent=root)
        side_vec = Vector((-math.sin(yaw), math.cos(yaw), 0.0))
        if sw > 0.0:
            for tag, sign in (("L", 1.0), ("R", -1.0)):
                off = side_vec * (sign * (w * 0.5 + sw * 0.5))
                _arch_box("{}_Walk{}{:d}".format(name, tag, i), (length, sw, ch),
                          (mid.x + off.x, mid.y + off.y, mid.z + ch * 0.5),
                          (0.0, 0.0, yaw), mat=m_walk, parent=root)
        dashes = max(1, int(length / 3.0))
        for di in range(dashes):
            u = (di + 0.5) / dashes
            dp = a.lerp(b, u)
            _arch_box("{}_Dash{:d}_{:d}".format(name, i, di), (1.2, 0.14, 0.02),
                      (dp.x, dp.y, dp.z + 0.015), (0.0, 0.0, yaw), mat=m_dash, parent=root)
    return root


def intersection(center=(0.0, 0.0, 0.0), width=6.0, arms=4, arm_length=6.0, name="Intersection"):
    """Create a 3- or 4-way street intersection with crosswalk stripes."""
    arms = 3 if int(arms) == 3 else 4
    c = Vector((float(center[0]), float(center[1]), float(center[2])))
    w = float(width)
    al = float(arm_length)
    root = _arch_empty(name, loc=c)
    m_asphalt = _arch_mat("Arch_Asphalt", (0.14, 0.14, 0.15), roughness=0.85)
    m_stripe = _arch_mat("Arch_Crosswalk", (0.95, 0.95, 0.92), roughness=0.5)

    _arch_box(name + "_Hub", (w, w, 0.08), (0.0, 0.0, -0.04), mat=m_asphalt, parent=root)
    angles = [0.0, math.pi * 0.5, math.pi, math.pi * 1.5][:arms]
    for idx, ang in enumerate(angles):
        dx, dy = math.cos(ang), math.sin(ang)
        dist = w * 0.5 + al * 0.5
        _arch_box("{}_Arm{:d}".format(name, idx), (al, w, 0.08),
                  (dx * dist, dy * dist, -0.04), (0.0, 0.0, ang), mat=m_asphalt, parent=root)
        cw_dist = w * 0.5 + 0.9
        for s in range(-2, 3):
            sx = -dy * (s * (w / 6.0))
            sy = dx * (s * (w / 6.0))
            _arch_box("{}_CW{:d}_{:d}".format(name, idx, s + 2), (1.4, 0.35, 0.02),
                      (dx * cw_dist + sx, dy * cw_dist + sy, 0.015),
                      (0.0, 0.0, ang), mat=m_stripe, parent=root)
    return root


def bridge(a=(0.0, 0.0, 0.0), b=(12.0, 0.0, 0.0), width=4.0, style="arch",
           height=3.0, name="Bridge"):
    """Create a procedural arch, beam, or suspension bridge between two points."""
    style = str(style).lower()
    if style not in ("arch", "beam", "suspension"):
        raise ValueError("bridge: style must be arch, beam, or suspension")
    p0, p1 = _arch_point(a), _arch_point(b)
    seg = p1 - p0
    span = seg.length
    if span < 0.5:
        raise ValueError("bridge: span must be at least 0.5 m")
    yaw = math.atan2(seg.y, seg.x)
    mid = (p0 + p1) * 0.5
    root = _arch_empty(name, loc=mid, rot=(0.0, 0.0, yaw))

    w, h = float(width), float(height)
    m_concrete = _arch_mat("Arch_Concrete", (0.62, 0.62, 0.60), roughness=0.8)
    m_steel = _arch_mat("Arch_Steel", (0.28, 0.30, 0.34), roughness=0.35, metallic=0.85)

    _arch_box(name + "_Deck", (span, w, 0.35), (0.0, 0.0, 0.0), mat=m_concrete, parent=root)
    for tag, sy in (("RailL", w * 0.5 - 0.1), ("RailR", -w * 0.5 + 0.1)):
        _arch_box(name + "_" + tag, (span, 0.12, 0.9), (0.0, sy, 0.6), mat=m_steel, parent=root)

    if style == "beam":
        piers = max(2, int(span / 5.0))
        for i in range(piers):
            px = -span * 0.5 + (i + 0.5) * (span / piers)
            _arch_box("{}_Pier{:d}".format(name, i), (0.6, w * 0.8, h),
                      (px, 0.0, -h * 0.5 - 0.175), mat=m_concrete, parent=root)
    elif style == "arch":
        steps = 8
        for i in range(1, steps):
            u = i / steps
            px = (u - 0.5) * span
            arch_z = -h * (1.0 - 4.0 * u * (1.0 - u))
            col_h = max(0.2, -arch_z)
            _arch_box("{}_ArchCol{:d}".format(name, i), (0.35, w * 0.85, col_h),
                      (px, 0.0, -col_h * 0.5 - 0.175), mat=m_concrete, parent=root)
    else:
        for tag, tx in (("TowerL", -span * 0.25), ("TowerR", span * 0.25)):
            for side, sy in (("A", w * 0.45), ("B", -w * 0.45)):
                _arch_box("{}_{}_{}".format(name, tag, side), (0.5, 0.5, h * 1.4),
                          (tx, sy, h * 0.5), mat=m_steel, parent=root)
            _arch_box("{}_{}_Cross".format(name, tag), (0.4, w, 0.4),
                      (tx, 0.0, h * 1.1), mat=m_steel, parent=root)
    return root


def city_block(width=40.0, depth=30.0, count=6, min_floors=2, max_floors=8, seed=7,
               loc=(0.0, 0.0, 0.0), name="CityBlock"):
    """Create a background urban block with varied buildings and perimeter street lamps."""
    root = _arch_empty(name, loc=loc)
    rng = random.Random(seed)
    w, d = float(width), float(depth)
    count = max(1, int(count))

    m_pad = _arch_mat("Arch_BlockPad", (0.42, 0.42, 0.40), roughness=0.85)
    m_pole = _arch_mat("Arch_LampPole", (0.2, 0.2, 0.22), roughness=0.4, metallic=0.8)
    m_bulb = _arch_mat("Arch_LampGlow", (1.0, 0.9, 0.7), roughness=0.2, emission=4.0)
    _arch_box(name + "_Pad", (w, d, 0.2), (0.0, 0.0, -0.1), mat=m_pad, parent=root)

    cols = max(1, int(math.ceil(math.sqrt(count * (w / max(1.0, d))))))
    rows = max(1, int(math.ceil(count / cols)))
    cell_w, cell_d = (w - 4.0) / cols, (d - 4.0) / rows

    placed = 0
    for r in range(rows):
        for c in range(cols):
            if placed >= count:
                break
            bw = max(3.0, cell_w * rng.uniform(0.62, 0.82))
            bd = max(3.0, cell_d * rng.uniform(0.62, 0.82))
            fl = rng.randint(int(min_floors), max(int(min_floors), int(max_floors)))
            bx = -w * 0.5 + 2.0 + (c + 0.5) * cell_w
            by = -d * 0.5 + 2.0 + (r + 0.5) * cell_d
            b = building(width=bw, depth=bd, floors=fl, seed=seed + placed * 13,
                         loc=(bx, by, 0.0), name="{}_B{:d}".format(name, placed + 1))
            b.parent = root
            placed += 1

    for idx, (lx, ly) in enumerate((
        (-w * 0.48, -d * 0.48), (w * 0.48, -d * 0.48),
        (w * 0.48, d * 0.48), (-w * 0.48, d * 0.48),
    )):
        _arch_box("{}_LampPole{:d}".format(name, idx), (0.12, 0.12, 4.2),
                  (lx, ly, 2.1), mat=m_pole, parent=root)
        _arch_box("{}_LampHead{:d}".format(name, idx), (0.35, 0.35, 0.2),
                  (lx, ly, 4.25), mat=m_bulb, parent=root)
    return root


def interior_dress(room_type="office", width=5.0, depth=4.0, loc=(0.0, 0.0, 0.0), name="Interior"):
    """Auto-furnish a room footprint according to room_type (office/living/kitchen/bedroom)."""
    room_type = str(room_type).lower()
    if room_type not in ("office", "living", "kitchen", "bedroom"):
        raise ValueError("interior_dress: room_type must be office, living, kitchen, or bedroom")
    root = _arch_empty(name, loc=loc)
    m_wood = _arch_mat("Arch_FurnWood", (0.48, 0.32, 0.18), roughness=0.55)
    m_fabric = _arch_mat("Arch_FurnFabric", (0.28, 0.34, 0.42), roughness=0.85)
    m_top = _arch_mat("Arch_Counter", (0.85, 0.85, 0.84), roughness=0.35)
    w, d = float(width), float(depth)

    if room_type == "office":
        _arch_box(name + "_Desk", (min(1.6, w * 0.4), 0.75, 0.75),
                  (0.0, d * 0.25, 0.375), mat=m_wood, parent=root)
        _arch_box(name + "_Chair", (0.55, 0.55, 0.9),
                  (0.0, d * 0.25 - 0.75, 0.45), mat=m_fabric, parent=root)
        _arch_box(name + "_Shelf", (min(1.4, w * 0.35), 0.35, 1.9),
                  (-w * 0.35, d * 0.4, 0.95), mat=m_wood, parent=root)
    elif room_type == "living":
        _arch_box(name + "_Sofa", (min(2.2, w * 0.5), 0.9, 0.85),
                  (0.0, d * 0.25, 0.425), mat=m_fabric, parent=root)
        _arch_box(name + "_CoffeeTable", (1.1, 0.6, 0.42),
                  (0.0, -0.1, 0.21), mat=m_wood, parent=root)
        r = rug(width=min(2.6, w * 0.6), depth=min(1.8, d * 0.5),
                loc=(0.0, 0.0, 0.0), name=name + "_Rug")
        r.parent = root
    elif room_type == "kitchen":
        _arch_box(name + "_Counter", (min(3.0, w * 0.75), 0.65, 0.9),
                  (0.0, d * 0.35, 0.45), mat=m_top, parent=root)
        _arch_box(name + "_Island", (min(1.8, w * 0.45), 0.85, 0.9),
                  (0.0, -0.2, 0.45), mat=m_wood, parent=root)
    else:
        _arch_box(name + "_Bed", (min(1.8, w * 0.45), min(2.1, d * 0.55), 0.55),
                  (0.0, d * 0.15, 0.275), mat=m_fabric, parent=root)
        _arch_box(name + "_NightstandL", (0.45, 0.45, 0.5),
                  (-1.2, d * 0.3, 0.25), mat=m_wood, parent=root)
        _arch_box(name + "_NightstandR", (0.45, 0.45, 0.5),
                  (1.2, d * 0.3, 0.25), mat=m_wood, parent=root)
    return root


def curtain(width=1.8, height=2.4, folds=10, depth=0.12, loc=(0.0, 0.0, 0.0), name="Curtain"):
    """Create a pleated curtain mesh with a top mounting rod."""
    root = _arch_empty(name, loc=loc)
    m_fabric = _arch_mat("Arch_Curtain", (0.86, 0.84, 0.78), roughness=0.85)
    m_rod = _arch_mat("Arch_Rod", (0.25, 0.25, 0.27), roughness=0.3, metallic=0.9)
    w, h, d = float(width), float(height), float(depth)
    nx = max(8, int(folds) * 4)
    nz = 6

    verts = []
    faces = []
    for iz in range(nz + 1):
        vz = h * (iz / nz)
        for ix in range(nx + 1):
            u = ix / nx
            vx = (u - 0.5) * w
            vy = math.sin(u * float(folds) * 2.0 * math.pi) * (d * 0.5)
            verts.append((vx, vy, vz))
    for iz in range(nz):
        for ix in range(nx):
            a = iz * (nx + 1) + ix
            b = a + 1
            c = a + (nx + 1) + 1
            e = a + (nx + 1)
            faces.append((a, b, c, e))
    _arch_mesh(name + "_Cloth", verts, faces, mat=m_fabric, parent=root)
    _arch_box(name + "_Rod", (w + 0.24, 0.04, 0.04), (0.0, 0.0, h + 0.03),
              mat=m_rod, parent=root)
    return root


def rug(width=2.4, depth=1.6, thickness=0.02, loc=(0.0, 0.0, 0.0), name="Rug"):
    """Create a bordered floor rug sitting cleanly on z=0."""
    root = _arch_empty(name, loc=loc)
    m_base = _arch_mat("Arch_RugBase", (0.64, 0.58, 0.50), roughness=0.92)
    m_trim = _arch_mat("Arch_RugTrim", (0.35, 0.30, 0.26), roughness=0.92)
    w, d, t = float(width), float(depth), max(0.005, float(thickness))
    _arch_box(name + "_Body", (w, d, t), (0.0, 0.0, t * 0.5), mat=m_base, parent=root)
    _arch_box(name + "_Trim", (w * 0.88, d * 0.88, t * 0.25), (0.0, 0.0, t + t * 0.125),
              mat=m_trim, parent=root)
    return root


def wire(points, sag=0.2, radius=0.01, segments_per_span=12, name="Wire"):
    """Create a multi-anchor sagging 3D wire curve through 2 or more points or objects."""
    if len(points) < 2:
        raise ValueError("wire: need at least 2 anchor points")
    anchors = [_arch_point(p) for p in points]
    segs = max(2, int(segments_per_span))
    sampled = []
    for i in range(len(anchors) - 1):
        p0, p1 = anchors[i], anchors[i + 1]
        start_j = 0 if i == 0 else 1
        for j in range(start_j, segs + 1):
            u = j / segs
            pt = p0.lerp(p1, u)
            pt.z -= float(sag) * 4.0 * u * (1.0 - u)
            sampled.append(pt)
    curve_data = bpy.data.curves.new(name, type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = float(radius)
    curve_data.bevel_resolution = 3
    spline = curve_data.splines.new("POLY")
    spline.points.add(len(sampled) - 1)
    for idx, pt in enumerate(sampled):
        spline.points[idx].co = (pt.x, pt.y, pt.z, 1.0)
    ob = bpy.data.objects.new(name, curve_data)
    bpy.context.scene.collection.objects.link(ob)
    return ob
