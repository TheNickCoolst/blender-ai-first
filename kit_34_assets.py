"""kit_34_assets.py (kit part, loaded with the other kit_*.py parts).

Vehicle, drive, from_svg, from_heightmap, Blender's own node group assets, essentials.
"""

# The kinds of vehicle(): length (x), width (y), height (z) in meters, as they are on the road.
VEHICLES = {
    "car": (4.4, 1.8, 1.45), "van": (4.9, 1.95, 2.0), "truck": (7.5, 2.4, 3.2),
    "bike": (1.75, 0.6, 1.05), "boat": (4.5, 1.7, 0.9)}


def _vblock(bm, low, high, index=0, top_in=0.0):
    """A box from corner low to corner high in bm with material index; top_in: its top face
    shorter by that much at each end along x (a windscreen's slope)."""
    import bmesh
    low, high = Vector(low), Vector(high)
    made = bmesh.ops.create_cube(bm, size=1.0)
    for vert in made["verts"]:
        vert.co = Vector([lo + (c + 0.5) * (hi - lo) for c, lo, hi in zip(vert.co, low, high)])
        if top_in and vert.co.z > (low.z + high.z) / 2:
            vert.co.x += top_in if vert.co.x < (low.x + high.x) / 2 else -top_in
    for face in {face for vert in made["verts"] for face in vert.link_faces}:
        face.material_index = index


def _vrod(bm, a, b, radius, index=0):
    """A round bar from point a to point b in bm (a bike's frame)."""
    import bmesh
    a, b = Vector(a), Vector(b)
    made = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=radius,
                                 radius2=radius, depth=(b - a).length)
    turn = Vector((0, 0, 1)).rotation_difference((b - a).normalized()).to_matrix()
    for vert in made["verts"]:
        vert.co = turn @ vert.co + (a + b) / 2
    for face in {face for vert in made["verts"] for face in vert.link_faces}:
        face.material_index = index
        face.smooth = len(face.verts) == 4


def _hull(bm, length, width, height):
    """A boat's hull in bm: a V below, the bow at +x a point, the stern flat; deck at height."""
    sections = []
    for i in range(9):
        t = i / 8
        x = -length / 2 + t * length
        # Full width over the back two thirds, then narrowing to the bow.
        half = width / 2 * (1.0 if t < 0.55 else max(0.0, 1 - ((t - 0.55) / 0.45) ** 1.6))
        keel = height * (0.0 if t < 0.6 else ((t - 0.6) / 0.4) ** 2 * 0.75)
        sections.append((x, max(half, 0.01), keel))
    rings = []
    for x, half, keel in sections:
        chine = keel + (height - keel) * 0.4
        rings.append([bm.verts.new(p) for p in (
            (x, -half, height), (x, -half * 0.85, chine), (x, 0.0, keel),
            (x, half * 0.85, chine), (x, half, height))])
    for ring, after in zip(rings, rings[1:]):
        for k in range(4):
            bm.faces.new((ring[k], after[k], after[k + 1], ring[k + 1]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new([ring[4] for ring in rings] + [ring[0] for ring in reversed(rings)])
    bm.faces.new(rings[-1])
    return sections


def _vehicle_parts(bm, kind, l, w, h):
    """The body of a vehicle in bm, its ground at z 0, driving toward +x; the wheels as
    [(x, y, radius, width)] with their centers at z radius."""
    if kind == "boat":
        deck = h * 0.65
        _hull(bm, l, w, deck)
        _vblock(bm, (-l * 0.1, -w * 0.3, deck), (l * 0.12, w * 0.3, h), 1, top_in=0.08)
        _vblock(bm, (-l / 2 + 0.25, -w * 0.38, deck), (-l / 2 + 0.75, w * 0.38, deck + 0.12),
                2)
        return []
    if kind == "bike":
        r, base = h * 0.33, l * 0.6
        back, front = (-base / 2, 0, r), (base / 2, 0, r)
        seat, head = (-base * 0.18, 0, h * 0.82), (base * 0.36, 0, h * 0.86)
        crank = (-base * 0.02, 0, r * 0.95)
        for a, b in ((back, seat), (seat, crank), (crank, back), (seat, head), (crank, head),
                     (head, front)):
            _vrod(bm, a, b, 0.018)
        _vblock(bm, (seat[0] - 0.13, -0.07, seat[2]), (seat[0] + 0.1, 0.07, seat[2] + 0.05), 2)
        _vrod(bm, (head[0] - 0.04, -w / 2, h * 0.98), (head[0] - 0.04, w / 2, h * 0.98),
              0.014, 2)
        _vrod(bm, head, (head[0] - 0.04, 0, h * 0.98), 0.018)
        return [(back[0], 0.0, r, 0.04), (front[0], 0.0, r, 0.04)]
    r = {"car": 0.32, "van": 0.36, "truck": 0.5}[kind]
    tire = {"car": 0.22, "van": 0.23, "truck": 0.3}[kind]
    inner = w / 2 - tire / 2
    floor = r * 0.75
    if kind == "car":
        # A low body, the cabin of glass on it with a roof and a sloped screen.
        _vblock(bm, (-l / 2, -inner, floor), (l / 2, inner, h * 0.6))
        _vblock(bm, (-l * 0.26, -inner * 0.9, h * 0.6), (l * 0.2, inner * 0.9, h - 0.05), 1,
                top_in=l * 0.06)
        _vblock(bm, (-l * 0.2, -inner * 0.88, h - 0.05), (l * 0.14, inner * 0.88, h))
        front = l / 2
        axles = (-l * 0.3, l * 0.31)
    elif kind == "van":
        _vblock(bm, (-l / 2, -inner, floor), (l / 2, inner, h * 0.5))
        _vblock(bm, (-l / 2, -inner, h * 0.5), (l * 0.32, inner, h))
        _vblock(bm, (l * 0.32, -inner * 0.92, h * 0.5), (l * 0.42, inner * 0.92, h * 0.92), 1,
                top_in=0.0)
        front = l / 2
        axles = (-l * 0.32, l * 0.3)
    else:
        # The cab in front, the box behind, a gap between.
        # The box sits over the wheels, the chassis between them.
        over = 2 * r + 0.06
        between = inner - tire / 2 - 0.03
        _vblock(bm, (-l / 2, -between, floor), (l * 0.25, between, over), 2)
        _vblock(bm, (-l / 2, -w / 2, over), (l * 0.22, w / 2, h))
        _vblock(bm, (l * 0.25, -inner, floor), (l / 2 - 0.02, inner, h * 0.8))
        _vblock(bm, (l * 0.3, -inner - 0.01, h * 0.55), (l / 2, inner + 0.01, h * 0.75), 1)
        front = l / 2
        axles = (-l * 0.3, -l * 0.15, l * 0.36)
    for sy in (-1, 1):
        # Head lights, a trim along the bottom.
        _vblock(bm, (front - 0.03, sy * inner * 0.7 - 0.12, floor + 0.25),
                (front, sy * inner * 0.7 + 0.12, floor + 0.37), 3)
    _vblock(bm, (-l / 2, -inner, floor), (-l / 2 + 0.06, inner, floor + 0.12), 2)
    _vblock(bm, (front - 0.06, -inner, floor), (front, inner, floor + 0.12), 2)
    return [(x, sy * inner, r, tire) for x in axles for sy in (-1, 1)]


def _wheel(name, radius, width, tire, rim, spokes=0):
    """A wheel mesh object: its axle along y through its origin; tire dark, the hub metal."""
    import bmesh
    bm = bmesh.new()
    if spokes:
        # A bike's wheel: a ring of a tire, spokes to a small hub; open between them.
        tube, around = width / 2, 24
        rings = [[bm.verts.new((math.cos(a) * (radius - tube + tube * math.cos(b)),
                                math.sin(a) * (radius - tube + tube * math.cos(b)),
                                tube * math.sin(b)))
                  for b in (2 * math.pi * j / 8 for j in range(8))]
                 for a in (2 * math.pi * i / around for i in range(around))]
        for i in range(around):
            for j in range(8):
                face = bm.faces.new((rings[i][j], rings[(i + 1) % around][j],
                                     rings[(i + 1) % around][(j + 1) % 8], rings[i][(j + 1) % 8]))
                face.smooth = True
        hub = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius * 0.12,
                                    radius2=radius * 0.12, depth=width * 1.5)
    else:
        made = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=radius,
                                     radius2=radius, depth=width)
        for face in {f for v in made["verts"] for f in v.link_faces}:
            face.smooth = len(face.verts) == 4
        hub = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=radius * 0.55,
                                    radius2=radius * 0.55, depth=width * 1.04)
    for face in {f for v in hub["verts"] for f in v.link_faces}:
        face.material_index = 1
    if spokes:
        for k in range(spokes):
            a = 2 * math.pi * k / spokes
            _vrod(bm, (0, 0, 0), (math.cos(a) * radius * 0.9, math.sin(a) * radius * 0.9, 0),
                  0.004, 1)
    bm.transform(Matrix.Rotation(math.radians(90), 4, "X"))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(tire)
    data.materials.append(rim)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    _replace(name, ob)
    return ob


def vehicle(kind=None, paint=None, name=None, loc=(0, 0, 0), rot_z=0, length=None,
            width=None, height=None):
    """A vehicle of its usual size (length x, width y, height z: VEHICLES), driving toward
    +x, standing on loc (a boat: its keel), turned by rot_z degrees. kind: car van truck bike
    boat; vehicle() alone: {kind: size}. paint: the body's material or color (None: a red).
    The body is one object; each wheel its own child "NAME wheel N", which turns about its
    own y axis: drive() rolls them. Returns the body."""
    if kind is None:
        return dict(VEHICLES)
    if kind not in VEHICLES:
        import difflib
        close = difflib.get_close_matches(str(kind), VEHICLES, 1)
        raise ValueError("vehicle: no kind {!r}{:s}; kinds: {:s}".format(
            kind, _kind_elsewhere(kind, "vehicle") or (" (" + close[0] + "?)" if close else ""),
            " ".join(VEHICLES)))
    import bmesh
    l, w, h = (given if given is not None else usual for given, usual in zip(
        (length, width, height), VEHICLES[kind]))
    if min(l, w, h) <= 0.2:
        raise ValueError("vehicle: length, width and height are meters over 0.2")
    name = name or kind.capitalize()
    paint = _mat(paint) if paint is not None else (
        pbr("Paint", "#b3221b", roughness=0.3) if kind != "boat" else
        pbr("Hull", "#f2f2ee", roughness=0.3))
    window = pbr("Window", "#1e252e", roughness=0.05)
    trim = pbr("Trim", "#262626", roughness=0.6)
    light = pbr("Head light", "#e8e2d0", roughness=0.2, emission="#fff6d8", strength=2.0)
    bm = bmesh.new()
    wheels = _vehicle_parts(bm, kind, l, w, h)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    for mat in (paint, window, trim, light):
        data.materials.append(mat)
    # Old wheels of a vehicle of that name go: a step run again makes no "wheel.001".
    old = bpy.data.objects.get(name)
    if old is not None:
        _remove([child for child in old.children if child.get("aif_wheel") is not None])
    ob = _shape_object(name, data, None, loc, (0, 0, rot_z))
    if kind != "bike":
        bevel(ob, width=0.02 if kind != "boat" else 0.01, segments=2)
    tire = pbr("Tire", "#232323", roughness=0.9)
    rim = metal("Rim", "aluminium", roughness=0.3)
    for number, (x, y, radius, thick) in enumerate(wheels, 1):
        wheel = _wheel("{:s} wheel {:d}".format(name, number), radius, thick, tire, rim,
                       spokes=16 if kind == "bike" else 0)
        wheel.parent = ob
        wheel.location = (x, y, radius)
        wheel["aif_wheel"] = radius
    ob["aif_vehicle"] = kind
    ob["front"] = "+X"
    return ob


def drive(ob, distance=None, to=None, frames=None):
    """ob (a vehicle()) goes `distance` meters along its own +x, or to the point `to` (x, y)
    or (x, y, z), turned to face it, over frames (start, end), the scene's range by default;
    its wheels turn as they roll, without slipping. Returns ob."""
    scene = bpy.context.scene
    start, end = frames or (scene.frame_start, scene.frame_end)
    if end <= start:
        raise ValueError("drive: frames (start, end) with end after start")
    if (distance is None) == (to is None):
        raise ValueError("drive: give distance (meters along its +x) or to (a point)")
    scene.frame_set(start)
    here = ob.location.copy()
    if to is not None:
        goal = Vector((to[0], to[1], to[2] if len(to) > 2 else here.z))
        distance = (goal - here).length
        if (goal - here).xy.length > 1e-6:
            # Facing the point: the wheels roll, they do not slide sideways.
            ob.rotation_euler.z = math.atan2(goal.y - here.y, goal.x - here.x)
            key(ob, start, "rotation_euler", interp="CONSTANT")
    else:
        ahead = ob.matrix_world.to_3x3() @ Vector((1, 0, 0))
        ahead.z = 0
        goal = here + ahead.normalized() * distance
    key(ob, start, location=tuple(here))
    key(ob, end, location=tuple(goal))
    for wheel in ob.children:
        radius = wheel.get("aif_wheel")
        if not radius:
            continue
        spin = distance / radius
        turned = wheel.rotation_euler.y
        key(wheel, start, rot_y=math.degrees(turned))
        key(wheel, end, rot_y=math.degrees(turned + spin))
    return ob


def _hex(color):
    """#rrggbb of a linear color (as Blender keeps them)."""
    def srgb(value):
        value = min(max(value, 0.0), 1.0)
        return value * 12.92 if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
    return "#" + "".join("{:02x}".format(round(255 * srgb(c))) for c in color[:3])


def from_svg(path, depth=0.05, size=1.0, mat=None, name=None, mesh=False, loc=(0, 0, 0),
             rot=(90, 0, 0)):
    """A logo or drawing from an SVG file: its filled shapes as one curve object, size meters
    across its longer side, depth thick, centered on loc and standing like text() (rot, read
    from -Y). Its colors become materials "SVG #rrggbb" unless mat gives one for all. mesh:
    a mesh object. Returns it."""
    import addon_utils
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.isfile(path):
        raise ValueError("from_svg: no file {:s}".format(path))
    if size <= 0 or depth < 0:
        raise ValueError("from_svg: size over 0, depth 0 or more")
    mat = _mat(mat)
    _object_mode()
    if not addon_utils.check("io_curve_svg")[1]:
        addon_utils.enable("io_curve_svg", default_set=False)
    before = set(bpy.data.objects)
    materials, collections = set(bpy.data.materials), set(bpy.data.collections)
    bpy.ops.import_curve.svg(filepath=path)
    made = [ob for ob in bpy.data.objects if ob not in before]
    shapes = [ob for ob in made if ob.type == 'CURVE' and ob.data.splines]
    # By name: join removes the objects it joins, reading one of them then fails.
    made = [ob.name for ob in made]
    new_materials = [m.name for m in bpy.data.materials if m not in materials]
    try:
        if not shapes:
            raise ValueError("from_svg: no filled shapes in {:s}".format(path))
        # One material per color, the same one when the logo comes again.
        for ob in shapes:
            for slot in ob.material_slots:
                if slot.material is None:
                    continue
                if mat is not None:
                    slot.material = mat
                    continue
                wanted = "SVG " + _hex(slot.material.diffuse_color)
                found = bpy.data.materials.get(wanted)
                if found is None:
                    slot.material.name = wanted
                else:
                    slot.material = found
        # Joined curves keep the materials of the first one only: each gets all of them, its
        # splines the index of their own, before.
        palette = list(dict.fromkeys(slot.material for ob in shapes for slot in ob.material_slots
                                     if slot.material is not None))
        for ob in shapes:
            own = [slot.material for slot in ob.material_slots]
            indices = [palette.index(own[spline.material_index])
                       if spline.material_index < len(own) and own[spline.material_index] in
                       palette else 0 for spline in ob.data.splines]
            ob.data.materials.clear()
            for material in palette:
                ob.data.materials.append(material)
            # After the materials: an index past the slots there are falls back to 0.
            for spline, index in zip(ob.data.splines, indices):
                spline.material_index = index
            ob.data.transform(ob.matrix_world)
            ob.matrix_world = Matrix()
        ob = join(shapes) if len(shapes) > 1 else shapes[0]
        made.remove(ob.name)
        data = ob.data
        points = [point.co for spline in data.splines for point in spline.bezier_points]
        points += [point.co.xyz for spline in data.splines for point in spline.points]
        low = Vector([min(p[i] for p in points) for i in range(2)])
        high = Vector([max(p[i] for p in points) for i in range(2)])
        middle, longest = (low + high) / 2, max(high - low)
        if longest <= 0:
            raise ValueError("from_svg: the shapes in {:s} have no size".format(path))
        data.transform(Matrix.Scale(size / longest, 4) @ Matrix.Translation(
            (-middle.x, -middle.y, 0.0)))
        # transform scales the radius of the points too, which scales the depth.
        for spline in data.splines:
            for point in list(spline.bezier_points) + list(spline.points):
                point.radius = 1.0
        data.dimensions = '2D'
        data.fill_mode = 'BOTH'
        data.extrude = depth / 2
        for collection in list(ob.users_collection):
            collection.objects.unlink(ob)
        bpy.context.collection.objects.link(ob)
        _replace(name or os.path.splitext(os.path.basename(path))[0], ob)
        ob.location = loc
        ob.rotation_euler = _radians(rot)
        if mesh:
            ob = _as_mesh(ob)
        return ob
    finally:
        _remove([bpy.data.objects[item] for item in made if item in bpy.data.objects])
        bpy.data.batch_remove([bpy.data.materials[m] for m in new_materials
                               if m in bpy.data.materials and bpy.data.materials[m].users == 0])
        bpy.data.batch_remove([c for c in bpy.data.collections if c not in collections and
                               not c.objects and not c.children])


def from_heightmap(image, size=20.0, height=2.0, detail=128, mat=None, name="Heightmap",
                   loc=(0, 0, 0)):
    """Ground from a picture: white high, black low. A grid size meters along the longer side
    of the picture (the other side as the picture is), detail squares along it, z 0 to height
    by the brightness there; UVs over the picture. image: a file or a loaded image. mat None:
    a plain grass. Returns it."""
    import numpy as np
    if not isinstance(detail, int) or not 1 <= detail <= 1024:
        raise ValueError("from_heightmap: detail is 1 to 1024 squares, not {!r}".format(detail))
    if size <= 0:
        raise ValueError("from_heightmap: size is meters over 0, not {!r}".format(size))
    loaded = None
    if isinstance(image, bpy.types.Image):
        picture = image
    else:
        path = os.path.abspath(os.path.expanduser(str(image)))
        if not os.path.isfile(path):
            raise ValueError("from_heightmap: no image file {:s}".format(path))
        picture = loaded = bpy.data.images.load(path, check_existing=False)
    try:
        width, tall = picture.size
        if not width or not tall:
            raise ValueError("from_heightmap: {:s} has no pixels".format(picture.name))
        pixels = np.empty(width * tall * 4, dtype=np.float32)
        picture.pixels.foreach_get(pixels)
    finally:
        if loaded is not None:
            bpy.data.images.remove(loaded)
    pixels = pixels.reshape(tall, width, 4)
    bright = pixels[:, :, 0] * 0.2126 + pixels[:, :, 1] * 0.7152 + pixels[:, :, 2] * 0.0722
    across = (detail, max(1, round(detail * tall / width))) if width >= tall else \
        (max(1, round(detail * width / tall)), detail)
    span = (size, size * tall / width) if width >= tall else (size * width / tall, size)
    us, vs = np.linspace(0.0, 1.0, across[0] + 1), np.linspace(0.0, 1.0, across[1] + 1)
    # Bilinear between the pixels: (0, 0) the middle of the first one, (1, 1) of the last.
    px, py = us * (width - 1), vs * (tall - 1)
    x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
    x1, y1 = np.minimum(x0 + 1, width - 1), np.minimum(y0 + 1, tall - 1)
    fx, fy = px - x0, py - y0
    top = bright[np.ix_(y0, x0)] * (1 - fx) + bright[np.ix_(y0, x1)] * fx
    bottom = bright[np.ix_(y1, x0)] * (1 - fx) + bright[np.ix_(y1, x1)] * fx
    values = top * (1 - fy)[:, None] + bottom * fy[:, None]
    count = across[0] + 1
    verts = [(span[0] * (u - 0.5), span[1] * (v - 0.5), height * float(values[j, i]))
             for j, v in enumerate(vs) for i, u in enumerate(us)]
    faces = [(j * count + i, j * count + i + 1, (j + 1) * count + i + 1, (j + 1) * count + i)
             for j in range(across[1]) for i in range(across[0])]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    layer = data.uv_layers.new(name="UVMap")
    corners = [0] * len(data.loops)
    data.loops.foreach_get("vertex_index", corners)
    layer.data.foreach_set("uv", [c for index in corners for c in (
        us[index % count], vs[index // count])])
    data.update()
    data.shade_smooth()
    return _shape_object(name, data, _ground_mat(mat), loc)


# The node groups Blender ships with its data files (datafiles/assets), by file: {path: names}.
# Read once, when they are asked for.
_SHAPE_ASSETS = {}
# By the type of a group: the node that holds it in a tree, and the targets it goes on.
_SHAPE_GROUP_NODES = {
    "GeometryNodeTree": ("GeometryNodeGroup", "an object or a geometry node tree"),
    "ShaderNodeTree": ("ShaderNodeGroup", "a material, world or shader node tree"),
    "CompositorNodeTree": ("CompositorNodeGroup", "a scene or a compositor node tree")}


def _shape_assets():
    """{path: names of the node groups marked as assets} of the .blend files Blender ships."""
    if not _SHAPE_ASSETS:
        import glob
        root = bpy.utils.system_resource('DATAFILES', path="assets")
        for path in sorted(glob.glob(os.path.join(root, "**", "*.blend"), recursive=True)):
            with bpy.data.libraries.load(path, assets_only=True) as (source, _target):
                names = list(source.node_groups)
            if names:
                _SHAPE_ASSETS[path] = sorted(names)
    return _SHAPE_ASSETS


def _shape_kind(path):
    """The tree type of the groups of an asset file, by its name: geometry_nodes_essentials ...
    The groups say it themselves once loaded; this picks the file before."""
    stem = os.path.basename(path).lower()
    if "composit" in stem:
        return 'CompositorNodeTree'
    return 'ShaderNodeTree' if "shad" in stem else 'GeometryNodeTree'


def _shape_label(path):
    """The name of an asset file in the list: geometry_nodes_essentials.blend -> geometry."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return re.sub(r"_(nodes?|node_assets|assets|essentials)(?=_|$)", "", stem) or stem


def _shape_load(path, name):
    """Append the node group from the file. What comes with it (its inner groups) loses the
    asset mark and the fake user, so that it goes with the objects that use it (clear())."""
    before, libraries = set(bpy.data.node_groups), set(bpy.data.libraries)
    # recursive: an asset file can link groups of another one (the dynamics use Edge Length of
    # the essentials), those are appended too instead of staying linked to Blender's install.
    # reuse_local_id: the inner groups that two assets share are appended once.
    try:
        loading = bpy.data.libraries.load(path, assets_only=True, recursive=True,
                                          reuse_local_id=True)
    except TypeError:
        # Blender 4.x: neither. A group linked from another file of the install stays linked.
        loading = bpy.data.libraries.load(path, assets_only=True)
    with loading as (_source, target):
        target.node_groups = [name]
    group = target.node_groups[0]
    for new in set(bpy.data.node_groups) - before:
        if new.asset_data is not None:
            new.asset_clear()
        new.use_fake_user = False
    group["aif_essential"] = name
    # Appending leaves the files it read as libraries that nothing is linked from: entries in
    # the file that point into Blender's install.
    linked = {block.library for prop in bpy.data.bl_rna.properties if prop.type == 'COLLECTION'
              for block in getattr(bpy.data, prop.identifier) if getattr(block, "library", None)}
    for library in set(bpy.data.libraries) - libraries - linked:
        bpy.data.libraries.remove(library)
    return group


def _shape_inputs(group):
    """[(key, socket)] of the inputs of a group that take a value: key is its name in lower case
    with _ for spaces, as a keyword argument writes it. The geometry is what the group works on."""
    return [(item.name.lower().replace(" ", "_"), item) for item in group.interface.items_tree
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and
            item.socket_type != 'NodeSocketGeometry']


def _shape_fits(socket, value):
    """Whether the value is of the kind of the socket: two inputs of a group can have one name
    (Scale as a number and as a vector)."""
    kind = socket.socket_type.replace("NodeSocket", "")
    if isinstance(value, bpy.types.ID):
        # Object, Collection, Material, Image: the socket has the name of the type.
        return isinstance(value, getattr(bpy.types, kind, ()))
    if isinstance(value, str):
        return kind in ("String", "Menu", "Color")
    if isinstance(value, (int, float)):
        return kind in ("Float", "Int", "Bool")
    return kind in ("Vector", "Color", "Rotation")


def _shape_set(holder, group, inputs):
    """Set the inputs of a group by socket name on its modifier or group node."""
    import difflib
    sockets = _shape_inputs(group)
    for key, value in inputs.items():
        wanted = key.lower().replace(" ", "_")
        found = [socket for name, socket in sockets if name == wanted]
        if not found:
            close = difflib.get_close_matches(wanted, [name for name, _socket in sockets], 3)
            raise ValueError("{:s} has no input {:s}{:s}; inputs: {:s}".format(
                group.name, key, ", close: " + " ".join(close) if close else "",
                " ".join(dict.fromkeys(name for name, _socket in sockets))))
        socket = next((s for s in found if _shape_fits(s, value)), found[0])
        if socket.socket_type == 'NodeSocketColor' and (
                isinstance(value, str) or isinstance(value, (tuple, list)) and len(value) == 3):
            # Colors as everywhere in the kit: "#rrggbb" or sRGB (r, g, b).
            value = (*col(value), 1.0)
        if isinstance(holder, bpy.types.Node):
            found = next(s for s in holder.inputs if s.identifier == socket.identifier)
            found.default_value = value
        elif hasattr(holder, "properties"):
            # Blender 5.x: an input of a modifier is a property of its own.
            getattr(holder.properties.inputs, socket.identifier).value = value
        else:
            holder[socket.identifier] = value
            holder.id_data.update_tag()


def _shape_tree(target):
    """The node tree of a target that takes a group node: a node tree, material, world, or the
    compositor of a scene."""
    if isinstance(target, bpy.types.NodeTree):
        return target
    if isinstance(target, (bpy.types.Material, bpy.types.World)):
        return _nodes(target)
    if isinstance(target, bpy.types.Scene):
        effects = getattr(target, "compositor_effects", None)
        if effects is not None:
            # Blender 5.3: the compositor is a list of effects, each a node group of its own.
            active = effects.active or (effects[0] if len(effects) else None)
            tree = active.node_group if active is not None else None
        else:
            tree = getattr(target, "compositing_node_group", None) or \
                getattr(target, "node_tree", None)
        if tree is None:
            raise ValueError("the scene has no compositor nodes yet")
        return tree
    raise TypeError("target is an object (a modifier) or a node tree, material, world or scene "
                    "(a node), not {:s}".format(type(target).__name__))


def essentials(name=None, target=None, **inputs):
    """A node group of the ones Blender ships (Curve to Tube, Scatter on Surface, Bloom ...),
    appended once and then reused. On an object (or its name) a geometry nodes group is a
    modifier of that name; on a node tree, material, world or scene it is a group node there.
    inputs are set by socket name, as keywords: profile_resolution=12. Returns the modifier, the
    node, or without a target the group. No name: prints the groups there are."""
    import difflib
    files = _shape_assets()
    if not files:
        raise RuntimeError("this Blender ships no node groups (datafiles/assets)")
    if name is None:
        for path, names in files.items():
            line = _shape_label(path) + ":"
            for item in names:
                if len(line) + len(item) + 2 > 96:
                    print(line.rstrip(","))
                    line = " "
                line += " " + item + ","
            print(line.rstrip(","))
        return None
    if isinstance(target, str):
        target = bpy.data.objects[target]
    known = {item.lower(): item for names in files.values() for item in names}
    if name.lower() not in known:
        close = difflib.get_close_matches(name, list(dict.fromkeys(known.values())), 3)
        raise ValueError("no node group {:s} in Blender's essentials{:s}; essentials() lists "
                         "them".format(name, ", close: " + ", ".join(close) if close else ""))
    name = known[name.lower()]
    if isinstance(target, bpy.types.Object):
        wanted = 'GeometryNodeTree'
    elif target is not None:
        wanted = _shape_tree(target).bl_idname
    else:
        wanted = None
    paths = sorted((path for path, names in files.items() if name in names),
                   key=lambda path: _shape_kind(path) != (wanted or 'GeometryNodeTree'))
    if wanted is not None and _shape_kind(paths[0]) != wanted:
        raise ValueError("{:s} goes on {:s}".format(
            name, _SHAPE_GROUP_NODES[_shape_kind(paths[0])][1]))
    group = next((g for g in bpy.data.node_groups if g.get("aif_essential") == name and
                  g.bl_idname == _shape_kind(paths[0])), None) or _shape_load(paths[0], name)
    if target is None:
        if inputs:
            raise ValueError("inputs need a target: an object or a node tree")
        return group
    if isinstance(target, bpy.types.Object):
        if not getattr(group, "is_modifier", True):
            raise ValueError("{:s} is a node for node trees, no modifier: essentials({!r}) "
                             "gives the group".format(name, name))
        holder = target.modifiers.get(name)
        if holder is not None and holder.type != 'NODES':
            target.modifiers.remove(holder)
            holder = None
        holder = holder or target.modifiers.new(name, 'NODES')
        holder.node_group = group
    else:
        tree = _shape_tree(target)
        holder = next((node for node in tree.nodes if getattr(node, "node_tree", None) == group),
                      None)
        if holder is None:
            holder = tree.nodes.new(_SHAPE_GROUP_NODES[tree.bl_idname][0])
            holder.node_tree = group
    _shape_set(holder, group, inputs)
    return holder


