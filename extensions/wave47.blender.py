# Wave 47 (ideas 241 to 250): asset generation.
REFERENCE = """\
  building_dsl(spec=None, name="Building")   idea 241: declarative building from a dict/JSON (floors, width, depth, windows, color, roof)
  city_block(rows=2, cols=2, lot=9.0, gap=2.5, seed=0)   idea 242: a block of buildings with random sizes and heights
  vehicle_param(kind="car", length=4.2, width=1.8, height=1.45, color="#c0392b", wheels=True)   idea 243: parametric vehicle (car, van, truck, bus)
  garment(kind="shirt", color="#2c3e50", size=1.0)   idea 244: simple clothing shell (shirt, skirt, pants, cape)
  cable(points=None, radius=0.02, sag=0.0, name="Cable")   idea 245: hanging cable curve with bevel
  quad_retopo(obj=None, faces=400, seed=0)   idea 246: quad remesh (QuadriFlow, else decimate)
  auto_lod(obj=None, levels=(1.0, 0.5, 0.25))   idea 247: game-ready LOD chain with decimate
  snap_socket(obj=None, host=None, socket=(0, 0, 0), host_socket=(0, 0, 0))   idea 248: snap a socket point of one asset to a host socket
  uv_udim(objects=None, tile=1001, size=1.0)   idea 249: move all UVs of the objects into a UDIM tile
  cut_panel(target=None, cutter=None, mode="DIFFERENCE")   idea 250: non-destructive boolean cuts with hidden cutters
"""


def building_dsl(spec=None, name="Building"):
    """Idea 241: a small declarative building language. spec is a dict or JSON string:
    {floors: 4, width: 8, depth: 6, floor_height: 3, windows: 3, color: "#d9c7a3",
     window_color: "#3b5b7a", roof: "flat" | "gable", balcony: False}. Returns
    {object, objects}."""
    import json
    if spec is None:
        spec = {}
    if isinstance(spec, str):
        spec = json.loads(spec)
    floors = max(1, int(spec.get("floors", 3)))
    width = float(spec.get("width", 8.0))
    depth = float(spec.get("depth", 6.0))
    floor_height = float(spec.get("floor_height", 3.0))
    windows = max(0, int(spec.get("windows", max(1, int(width // 2.5)))))
    body_color = str(spec.get("color", "#d9c7a3"))
    glass_color = str(spec.get("window_color", "#3b5b7a"))
    roof_kind = str(spec.get("roof", "flat"))
    height = floors * floor_height
    wall = _ideas_mat(name + "_Wall", body_color, rough=0.8)
    glass = pbr(name + "_Glass", glass_color, roughness=0.1, metallic=0.2)
    core = _ideas_box(name, wall, (0.0, 0.0, height / 2.0), (width, depth, height))
    made = [core.name]
    front = -depth / 2.0 - 0.03
    slot = width / float(windows + 1)
    for floor in range(floors):
        z = floor * floor_height + floor_height * 0.55
        for index in range(windows):
            x = -width / 2.0 + slot * (index + 1)
            pane = _ideas_box("{:s}_Win{:d}_{:d}".format(name, floor, index), glass,
                              (x, front, z), (slot * 0.55, 0.08, floor_height * 0.45))
            made.append(pane.name)
        if spec.get("balcony") and floor > 0:
            slab = _ideas_box("{:s}_Balcony{:d}".format(name, floor), wall,
                              (0.0, front - 0.45, floor * floor_height + 0.05),
                              (width * 0.6, 0.9, 0.1))
            made.append(slab.name)
    if roof_kind == "gable":
        ridge = height + min(2.0, width * 0.25)
        half = width / 2.0
        verts = [(-half, -depth / 2.0, height), (half, -depth / 2.0, height),
                 (half, depth / 2.0, height), (-half, depth / 2.0, height),
                 (0.0, -depth / 2.0, ridge), (0.0, depth / 2.0, ridge)]
        faces = [(0, 1, 4), (2, 3, 5), (1, 2, 5, 4), (3, 0, 4, 5), (0, 3, 2, 1)]
        mesh(name + "_Roof", verts, faces, mat=wall, loc=core.location)
        made.append(name + "_Roof")
    else:
        cap = _ideas_box(name + "_Roof", wall, (0.0, 0.0, height + 0.15),
                         (width + 0.4, depth + 0.4, 0.3))
        made.append(cap.name)
    return {"object": core.name, "objects": made, "floors": floors, "height": round(height, 2)}


def city_block(rows=2, cols=2, lot=9.0, gap=2.5, seed=0, name="CityBlock"):
    """Idea 242: a city block: rows x cols lots, each with a building of random footprint,
    height, color and roof, ground plane and a couple of street lamps. Returns
    {buildings: [names], ground}."""
    import random as _random
    rng = _random.Random(int(seed))
    colors = ["#d9c7a3", "#b7c4cf", "#c9a68a", "#a8b5a2", "#c4b7cb", "#e0d3b8"]
    lot = float(lot)
    gap = float(gap)
    pitch = lot + gap
    buildings = []
    for row in range(int(rows)):
        for col in range(int(cols)):
            x = (col - (cols - 1) / 2.0) * pitch
            y = (row - (rows - 1) / 2.0) * pitch
            width = lot * rng.uniform(0.7, 0.95)
            depth = lot * rng.uniform(0.7, 0.95)
            height = rng.uniform(6.0, 24.0)
            tag = "{:s}_{:d}_{:d}".format(name, row, col)
            body = _ideas_box(tag, _ideas_mat(tag + "_M", rng.choice(colors), rough=0.85),
                              (x, y, height / 2.0), (width, depth, height))
            body["aif_height"] = height
            buildings.append(body.name)
            if rng.random() < 0.6:
                _ideas_box(tag + "_Roof", _ideas_mat(tag + "_R", "#8d8d8d", rough=0.9),
                           (x, y, height + 0.15), (width * 0.5, depth * 0.5, 0.3))
    span_x = cols * pitch + gap
    span_y = rows * pitch + gap
    ground = _ideas_box(name + "_Ground", _ideas_mat("CityGround", "#5b5f63", rough=0.95),
                        (0.0, 0.0, -0.05), (span_x, span_y, 0.1))
    return {"buildings": buildings, "ground": ground.name, "count": len(buildings)}


def vehicle_param(kind="car", length=4.2, width=1.8, height=1.45, color="#c0392b",
                  wheels=True, name="Vehicle"):
    """Idea 243: a parametric vehicle. kind car, van, truck or bus; length, width, height
    in meters. Returns {object, objects}."""
    kind = str(kind).lower()
    length, width, height = float(length), float(width), float(height)
    paint = pbr(name + "_Paint", str(color), roughness=0.35, metallic=0.3)
    trim = _ideas_mat(name + "_Trim", "#1b1b1b", rough=0.7)
    glass = pbr(name + "_Glass", "#20313f", roughness=0.08, metallic=0.4)
    made = []
    if kind == "truck":
        cab = _ideas_box(name + "_Cab", paint, (length * 0.32, 0.0, height * 0.45),
                         (length * 0.3, width, height * 0.9))
        box = _ideas_box(name + "_Box", _ideas_mat(name + "_BoxM", "#e8e8e8", rough=0.8),
                         (-length * 0.18, 0.0, height * 0.95), (length * 0.6, width * 1.05, height * 1.9))
        made += [cab.name, box.name]
        body = cab
    elif kind == "bus":
        body = _ideas_box(name, paint, (0.0, 0.0, height * 0.55), (length, width, height))
        made.append(body.name)
        strip = _ideas_box(name + "_Windows", glass, (0.0, 0.0, height * 0.68),
                           (length * 0.92, width + 0.02, height * 0.32))
        made.append(strip.name)
    elif kind == "van":
        body = _ideas_box(name, paint, (0.0, 0.0, height * 0.52), (length, width, height * 0.95))
        made.append(body.name)
        front = _ideas_box(name + "_Glass", glass, (length * 0.36, 0.0, height * 0.68),
                           (0.1, width * 0.86, height * 0.34))
        made.append(front.name)
    else:
        body = _ideas_box(name, paint, (0.0, 0.0, height * 0.42), (length, width, height * 0.42))
        cabin = _ideas_box(name + "_Cabin", glass, (-length * 0.06, 0.0, height * 0.72),
                           (length * 0.5, width * 0.84, height * 0.36))
        made += [body.name, cabin.name]
    if wheels:
        radius = min(0.36, height * 0.24)
        for side in (-1.0, 1.0):
            for front in (-1.0, 1.0):
                axle = add("cylinder", trim, "{:s}_Wheel_{:s}{:s}".format(
                    name, "R" if front > 0 else "F", "L" if side > 0 else "R"),
                    loc=(front * length * 0.32, side * (width / 2.0 - 0.05), radius),
                    rot=(90.0, 0.0, 0.0), scale=(radius, radius, 0.12))
                made.append(axle.name)
    return {"object": body.name, "objects": made, "kind": kind, "length": length}


def garment(kind="shirt", color="#2c3e50", size=1.0, name="Garment"):
    """Idea 244: simple clothing shell around a 1.8 m figure: kind shirt (torso + two
    sleeves), skirt (cone), pants (two legs) or cape (back panel). size scales it.
    Returns {object, objects}."""
    import math
    kind = str(kind).lower()
    size = float(size)
    cloth = pbr(name + "_Cloth", str(color), roughness=0.9)
    made = []
    if kind == "shirt":
        torso = _ideas_box(name, cloth, (0.0, 0.0, 1.18 * size), (0.42 * size, 0.24 * size, 0.58 * size))
        made.append(torso.name)
        for side in (-1.0, 1.0):
            sleeve = _ideas_box("{:s}_Sleeve{:s}".format(name, "L" if side > 0 else "R"), cloth,
                                (side * 0.29 * size, 0.0, 1.32 * size),
                                (0.16 * size, 0.18 * size, 0.36 * size),
                                rot=(0.0, side * 14.0, 0.0))
            made.append(sleeve.name)
        body = torso
    elif kind == "skirt":
        top_r, bottom_r, h = 0.2 * size, 0.42 * size, 0.62 * size
        segments = 12
        verts = []
        for ring, (radius, z) in enumerate(((top_r, 1.02 * size), (bottom_r, 1.02 * size - h))):
            for index in range(segments):
                angle = 6.283185307179586 * index / segments
                verts.append((radius * math.cos(angle), radius * math.sin(angle), z))
        faces = [(i, (i + 1) % segments, segments + (i + 1) % segments, segments + i)
                 for i in range(segments)]
        body = mesh(name, verts, faces, mat=cloth, loc=(0.0, 0.0, 0.0))
        made.append(body.name)
    elif kind == "pants":
        for side in (-1.0, 1.0):
            leg = _ideas_box("{:s}_Leg{:s}".format(name, "L" if side > 0 else "R"), cloth,
                             (side * 0.11 * size, 0.0, 0.42 * size),
                             (0.19 * size, 0.22 * size, 0.86 * size))
            made.append(leg.name)
        body = bpy.data.objects[made[0]]
    elif kind == "cape":
        verts = [(-0.32 * size, 0.14 * size, 1.42 * size), (0.32 * size, 0.14 * size, 1.42 * size),
                 (0.5 * size, 0.38 * size, 0.35 * size), (-0.5 * size, 0.38 * size, 0.35 * size)]
        body = mesh(name, verts, [(0, 1, 2, 3)], mat=cloth)
        solid = body.modifiers.new("Thickness", "SOLIDIFY")
        solid.thickness = 0.01
        made.append(body.name)
    else:
        raise ValueError("garment: kind shirt, skirt, pants or cape, not {:r}".format(kind))
    return {"object": body.name, "objects": made, "kind": kind}


def cable(points=None, radius=0.02, sag=0.0, name="Cable", material=None, resolution=12):
    """Idea 245: a cable or rope curve through points ([x, y, z] each), with an optional
    parabolic sag in meters between the points. Renders as a round tube. Returns the
    curve object."""
    points = points or [(-3.0, 0.0, 4.0), (3.0, 0.0, 4.0)]
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = float(radius)
    curve.bevel_resolution = 2
    curve.resolution_u = int(resolution)
    spline = curve.splines.new('POLY')
    samples = []
    for index in range(len(points) - 1):
        a, b = [float(v) for v in points[index]], [float(v) for v in points[index + 1]]
        for step in range(resolution):
            t = step / float(resolution)
            samples.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
                            a[2] + (b[2] - a[2]) * t - 4.0 * sag * t * (1.0 - t)))
    samples.append(tuple(float(v) for v in points[-1]))
    spline.points.add(len(samples) - 1)
    for point, co in zip(spline.points, samples):
        point.co = (co[0], co[1], co[2], 1.0)
    ob = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(ob)
    mat = material or _ideas_mat(name + "_Mat", "#1f1f1f", rough=0.6)
    if isinstance(mat, str):
        mat = bpy.data.materials.get(mat) or _ideas_mat(mat, "#1f1f1f", rough=0.6)
    curve.materials.append(mat)
    return ob


def quad_retopo(obj=None, faces=400, seed=0):
    """Idea 246: automatic quad retopology. Tries Blender's QuadriFlow on the mesh
    (target face count); when the operator is not available it falls back to decimate.
    Returns {object, method, faces_before, faces_after}."""
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None:
        meshes = [item for item in _ideas_objs() if item.data is not None]
        if not meshes:
            raise ValueError("quad_retopo: no mesh object in the scene")
        ob = meshes[0]
    before = len(ob.data.polygons)
    target = max(8, int(faces))
    method = "quadriflow"
    try:
        for item in bpy.context.view_layer.objects:
            item.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.quadriflow_remesh(target_faces=target, use_mesh_symmetry=False,
                                         use_preserve_sharp=False,
                                         use_preserve_boundary=False,
                                         smooth_normals=False, mode='FACES', seed=int(seed))
    except Exception:  # noqa: BLE001 - no QuadriFlow (background build, non-manifold mesh)
        method = "decimate"
        modifier = ob.modifiers.new("AutoRetopo", "DECIMATE")
        modifier.ratio = min(1.0, target / float(max(1, before)))
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    return {"object": ob.name, "method": method, "faces_before": before,
            "faces_after": len(ob.data.polygons)}


def auto_lod(obj=None, levels=(1.0, 0.5, 0.25), suffix="_LOD"):
    """Idea 247: make a game-ready LOD chain: for each level a copy of the object with a
    decimate modifier applied; LOD0 is the original. Returns {lod0, lods: [{name, ratio,
    faces}]}."""
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None or ob.type != 'MESH' or ob.data is None:
        raise ValueError("auto_lod: give a mesh object")
    made = []
    for index, ratio in enumerate(list(levels)[1:], start=1):
        clone = ob.copy()
        clone.data = ob.data.copy()
        clone.name = "{:s}{:s}{:d}".format(ob.name, suffix, index)
        bpy.context.scene.collection.objects.link(clone)
        modifier = clone.modifiers.new("LOD", "DECIMATE")
        modifier.ratio = max(0.01, min(0.99, float(ratio)))
        for item in bpy.context.view_layer.objects:
            item.select_set(False)
        clone.select_set(True)
        bpy.context.view_layer.objects.active = clone
        try:
            bpy.ops.object.modifier_apply(modifier=modifier.name)
        except Exception:  # noqa: BLE001 - keep the modifier when it cannot be applied
            pass
        made.append({"name": clone.name, "ratio": float(ratio),
                     "faces": len(clone.data.polygons)})
    return {"lod0": ob.name, "lods": made, "lod0_faces": len(ob.data.polygons)}


def _idea_point(value):
    """A world point from a vector, or from the center of an object / its name."""
    if isinstance(value, str):
        ob = bpy.data.objects.get(value)
        if ob is None:
            raise ValueError("snap_socket: no object named {:s}".format(value))
        box = _ideas_bbox(ob)
        return Vector(((box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0, (box[2] + box[5]) / 2.0))
    if isinstance(value, bpy.types.Object):
        box = _ideas_bbox(value)
        return Vector(((box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0, (box[2] + box[5]) / 2.0))
    return Vector([float(v) for v in value])


def snap_socket(obj=None, host=None, socket=(0.0, 0.0, 0.0), host_socket=(0.0, 0.0, 0.0)):
    """Idea 248: modular asset snapping. `socket` is a point in the local space of obj
    (or the name of a child object / a world point when world=True is not given); the
    object is moved so this point lands on the host's socket point. Returns {object,
    moved, world_point}."""
    target = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    hub = bpy.data.objects.get(host) if isinstance(host, str) else host
    if target is None or hub is None:
        raise ValueError("snap_socket: give obj and host (object or name)")
    local = Vector([float(v) for v in socket])
    world_local = target.matrix_world @ local
    host_local = Vector([float(v) for v in host_socket])
    world_host = hub.matrix_world @ host_local
    shift = world_host - world_local
    target.location = target.location + shift
    bpy.context.view_layer.update()
    return {"object": target.name, "host": hub.name, "moved": round(shift.length, 4),
            "world_point": [round(v, 4) for v in world_host]}


def uv_udim(objects=None, tile=1001, size=1.0):
    """Idea 249: move all UVs of the mesh objects into one UDIM tile (1001 is the first;
    tile 1002 is the next to the right). UVs are scaled by size inside the tile. Returns
    {tile, objects: [{object, uvs}]}."""
    tile = int(tile)
    column = (tile - 1001) % 10
    row = (tile - 1001) // 10
    moved = []
    for ob in _ideas_objs(objects):
        mesh_data = ob.data
        if mesh_data is None:
            continue
        layer = mesh_data.uv_layers.active
        if layer is None:
            layer = mesh_data.uv_layers.new(name="UVMap")
        count = 0
        for item in layer.data:
            uv = item.uv
            item.uv = (column + uv[0] * float(size), row + uv[1] * float(size))
            count += 1
        moved.append({"object": ob.name, "uvs": count})
    return {"tile": tile, "column": column, "row": row, "objects": moved}


def cut_panel(target=None, cutter=None, mode="DIFFERENCE", hide=True):
    """Idea 250: non-destructive panel cuts: adds Boolean modifiers on the target for each
    cutter object, leaves the modifiers live and hides the cutters. mode DIFFERENCE,
    UNION or INTERSECT. Returns {target, cutters, modifiers}."""
    body = bpy.data.objects.get(target) if isinstance(target, str) else target
    if body is None:
        meshes = _ideas_objs()
        if not meshes:
            raise ValueError("cut_panel: no mesh target")
        body = meshes[0]
    cutters = cutter if isinstance(cutter, (list, tuple)) else [cutter]
    names = []
    modifiers = []
    mode = str(mode).upper()
    if mode not in ("DIFFERENCE", "UNION", "INTERSECT"):
        raise ValueError("cut_panel: mode DIFFERENCE, UNION or INTERSECT")
    for item in cutters:
        ob = bpy.data.objects.get(item) if isinstance(item, str) else item
        if ob is None:
            continue
        modifier = body.modifiers.new("Cut_" + ob.name, "BOOLEAN")
        modifier.operation = mode
        modifier.object = ob
        modifier.solver = 'EXACT'
        if hide:
            ob.hide_render = True
            ob.hide_set(True)
        names.append(ob.name)
        modifiers.append(modifier.name)
    if not names:
        raise ValueError("cut_panel: give at least one cutter object")
    return {"target": body.name, "cutters": names, "modifiers": modifiers}
