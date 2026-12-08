# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Parts: things built of a few numbers that scenes need again and again

# The walls of room(): the axis along the wall, the side of the room it is on.
_ROOM_SIDES = {"N": (0, 1), "S": (0, -1), "E": (1, 1), "W": (1, -1)}


def _box_mesh(name, low, high):
    """A closed box mesh from corner low to corner high, normals out."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    return data


def _room_openings(kind, openings, width, depth, height, wall):
    """[(low, high)] of the boxes that cut the openings, in the room's own space, checked."""
    boxes = []
    for number, opening in enumerate(openings, 1):
        try:
            side, along, wide, high, *rest = opening
        except (TypeError, ValueError):
            raise ValueError("room: {:s} {:d} is (side, along, width, height{:s}), not {!r}"
                             .format(kind, number, ", sill" if kind == "window" else "",
                                     opening)) from None
        side = str(side).upper()
        if side not in _ROOM_SIDES:
            raise ValueError("room: {:s} {:d}: side is N, S, E or W (+y, -y, +x, -x), not {!r}"
                             .format(kind, number, opening[0]))
        sill = (rest[0] if rest else 0.9) if kind == "window" else 0.0
        axis, sign = _ROOM_SIDES[side]
        length = depth if axis else width
        if wide <= 0 or high <= 0 or abs(along) + wide / 2 > length / 2 - 0.01:
            raise ValueError("room: {:s} {:d} on {:s}: {:g} m wide at {:g} from the middle does "
                             "not fit the wall, {:g} m long inside".format(
                                 kind, number, side, wide, along, length))
        if sill < 0 or sill + high > height - 0.01:
            raise ValueError("room: {:s} {:d} on {:s}: {:g} m up to {:g} m reaches the top of the "
                             "wall, {:g} m".format(kind, number, side, sill, sill + high, height))
        middle = (depth if axis == 0 else width) / 2 + wall / 2
        lo, hi = [0.0, 0.0, sill - (0.1 if sill == 0 else 0.0)], [0.0, 0.0, sill + high]
        across = 1 - axis
        lo[axis], hi[axis] = along - wide / 2, along + wide / 2
        lo[across], hi[across] = sign * middle - wall, sign * middle + wall
        boxes.append((tuple(lo), tuple(hi)))
    return boxes


def room(width=4.0, depth=4.0, height=2.6, wall=0.15, doors=(), windows=(), mat=None,
         floor=True, ceiling=False, name="Room", loc=(0, 0, 0)):
    """Four walls round a space width (x) by depth (y) meters inside, height high and wall thick,
    standing on loc (the floor's top). doors [(side, along, width, height)], windows [(side,
    along, width, height, sill)] (sill 0.9 left out) are cut through: side N S E W is the wall
    at +y -y +x -x, along the place from the middle of that wall (x on N and S, y on E and W).
    floor and ceiling: True, False or a material of their own. Returns the walls; the floor and
    ceiling are their children."""
    if min(width, depth, height, wall) <= 0:
        raise ValueError("room: width, depth, height and wall are meters over 0")
    cuts = (_room_openings("door", doors, width, depth, height, wall) +
            _room_openings("window", windows, width, depth, height, wall))
    w, d = width / 2, depth / 2
    outer = [(-w - wall, -d - wall), (w + wall, -d - wall), (w + wall, d + wall),
             (-w - wall, d + wall)]
    walls = extrude(name, [outer, [(-w, -d), (w, -d), (w, d), (-w, d)]], height, mat)
    for number, (low, high) in enumerate(cuts):
        cutter = bpy.data.objects.new("{:s} Cut {:d}".format(name, number),
                                      _box_mesh("{:s} Cut {:d}".format(name, number), low, high))
        bpy.context.collection.objects.link(cutter)
        boolean(walls, cutter, apply=True)
    walls.location = loc
    for part, given, z in (("Floor", floor, (-0.05, 0.0)), ("Ceiling", ceiling,
                                                            (height, height + 0.05))):
        old = bpy.data.objects.get("{:s} {:s}".format(name, part))
        if not given:
            if old is not None:
                _remove([old])
            continue
        slab = extrude("{:s} {:s}".format(name, part), outer, z[1] - z[0],
                       mat if given is True else given, loc=(loc[0], loc[1], loc[2] + z[0]))
        parent(slab, walls)
    return walls


def stairs(steps=10, width=1.0, rise=0.18, run=0.28, mat=None, name="Stairs", loc=(0, 0, 0),
           rot_z=0):
    """A solid flight of stairs up along +y from loc, width wide (x, centered): steps steps,
    each rise high and run deep; the top at steps * rise, steps * run long. rot_z turns it
    (degrees). Returns it."""
    if not isinstance(steps, int) or steps < 1:
        raise ValueError("stairs: steps is a whole number of 1 or more, not {!r}".format(steps))
    if min(width, rise, run) <= 0:
        raise ValueError("stairs: width, rise and run are meters over 0")
    profile = [(0.0, 0.0)]
    for step in range(steps):
        profile += [(step * run, (step + 1) * rise), ((step + 1) * run, (step + 1) * rise)]
    profile.append((steps * run, 0.0))
    # The side view in x, y pushed along z, then turned: x the width, y forward, z up.
    ob = extrude(name, profile, width, mat, loc=loc, rot=(0, 0, rot_z))
    ob.data.transform(Matrix(((0, 0, 1, -width / 2), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    ob.data.update()
    return ob


def _noise_at(point, offset, octaves, roughness):
    """Fractal noise -1 to 1 at a point: octaves of Perlin noise, each twice as fine and
    `roughness` as strong as the one before."""
    from mathutils import noise
    value = total = 0.0
    amplitude = 1.0
    for octave in range(octaves):
        value += amplitude * noise.noise(point * (2.0 ** octave) + offset)
        total += amplitude
        amplitude *= roughness
    return value / total


def terrain(size=20.0, height=2.0, seed=0, detail=64, roughness=0.5, mat=None, name="Terrain",
            loc=(0, 0, 0)):
    """Rolling ground: a grid size by size meters of detail by detail squares, centered on loc,
    raised by fractal noise from 0 to height. seed: another landscape; roughness 0 to 1: smooth
    hills to rugged ones. UVs, smooth shading. Returns it."""
    if not isinstance(detail, int) or not 1 <= detail <= 512:
        raise ValueError("terrain: detail is 1 to 512 squares a side, not {!r}".format(detail))
    if not 0 <= roughness <= 1:
        raise ValueError("terrain: roughness is 0 to 1, not {!r}".format(roughness))
    if size <= 0 or height < 0:
        raise ValueError("terrain: size over 0, height 0 or more")
    rng = random.Random(seed)
    offset = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    count = detail + 1
    # About four hills across, whatever the size.
    points = [(size * (i / detail - 0.5), size * (j / detail - 0.5))
              for j in range(count) for i in range(count)]
    values = [_noise_at(Vector((x, y, 0.0)) * (4.0 / size), offset, 6, roughness)
              for x, y in points]
    low, high = min(values), max(values)
    span = (high - low) or 1.0
    verts = [(x, y, height * (value - low) / span) for (x, y), value in zip(points, values)]
    faces = [(j * count + i, j * count + i + 1, (j + 1) * count + i + 1, (j + 1) * count + i)
             for j in range(detail) for i in range(detail)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    layer = data.uv_layers.new(name="UVMap")
    corners = [0] * len(data.loops)
    data.loops.foreach_get("vertex_index", corners)
    layer.data.foreach_set("uv", [c for index in corners for c in (
        (index % count) / detail, (index // count) / detail)])
    data.update()
    data.shade_smooth()
    return _shape_object(name, data, mat, loc)


def rock(size=1.0, seed=0, detail=3, roughness=0.4, mat=None, name="Rock", loc=(0, 0, 0)):
    """A stone: a sphere of `detail` (1 to 5) subdivisions dented by noise (roughness 0 to 1),
    squashed, with a flat base; size meters at its longest side, its lowest point at loc so it
    lies on the ground there. seed: another stone. Returns it."""
    import bmesh
    if not isinstance(detail, int) or not 1 <= detail <= 5:
        raise ValueError("rock: detail is 1 to 5, not {!r}".format(detail))
    if not 0 <= roughness <= 1:
        raise ValueError("rock: roughness is 0 to 1, not {!r}".format(roughness))
    if size <= 0:
        raise ValueError("rock: size is meters over 0, not {!r}".format(size))
    rng = random.Random(seed)
    offset = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    stretch = Vector((1.0, rng.uniform(0.7, 1.0), rng.uniform(0.5, 0.8)))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=detail, radius=1.0)
    for vert in bm.verts:
        normal = vert.co.normalized()
        dent = _noise_at(normal * 1.5, offset, 4, 0.5)
        vert.co = normal * (1.0 + 0.9 * roughness * dent)
        vert.co = Vector([c * s for c, s in zip(vert.co, stretch)])
    # Chipped: a few flat faces where planes cut it off, the base one of them.
    cuts = [(Vector((0.0, 0.0, -1.0)), 0.7)] + [
        (Vector([rng.gauss(0.0, 1.0) for _axis in range(3)]).normalized(),
         rng.uniform(0.75, 0.92)) for _cut in range(3 + detail)]
    for normal, keep in cuts:
        reach = max(vert.co.dot(normal) for vert in bm.verts)
        plane = keep * reach
        for vert in bm.verts:
            over = vert.co.dot(normal) - plane
            if over > 0:
                vert.co -= normal * over
    low = Vector([min(vert.co[i] for vert in bm.verts) for i in range(3)])
    high = Vector([max(vert.co[i] for vert in bm.verts) for i in range(3)])
    factor = size / max(high - low)
    middle = (low + high) / 2
    for vert in bm.verts:
        vert.co = Vector(((vert.co.x - middle.x) * factor, (vert.co.y - middle.y) * factor,
                          (vert.co.z - low.z) * factor))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    _smooth(data, 40)
    return _shape_object(name, data, mat, loc)


def _taper(bm, path, start, end, segments=8):
    """A closed tube in bm along path (Vectors) whose radius goes from start to end. Its faces,
    the normals out."""
    import bmesh
    count = len(path)
    rings, normal, before = [], None, None
    for i, point in enumerate(path):
        ahead = (path[min(i + 1, count - 1)] - path[max(i - 1, 0)]).normalized()
        if normal is None:
            normal = ahead.orthogonal().normalized()
        else:
            normal = before.rotation_difference(ahead) @ normal
            normal = (normal - normal.dot(ahead) * ahead).normalized()
        before = ahead
        side = ahead.cross(normal)
        radius = start + (end - start) * i / (count - 1)
        rings.append([bm.verts.new(point + radius * (math.cos(2 * math.pi * k / segments) *
                                                     normal + math.sin(2 * math.pi * k /
                                                                       segments) * side))
                      for k in range(segments)])
    faces = [bm.faces.new((low[k], low[(k + 1) % segments], high[(k + 1) % segments], high[k]))
             for low, high in zip(rings, rings[1:]) for k in range(segments)]
    faces += [bm.faces.new(rings[0]), bm.faces.new(rings[-1])]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def _blob(bm, center, radius, rng, offset, flat=0.8):
    """A dented sphere (a clump of leaves) in bm. Its faces."""
    import bmesh
    made = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    turn = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    for vert in made["verts"]:
        normal = vert.co.normalized()
        size = radius * (1.0 + 0.25 * _noise_at(normal * 1.7 + turn, offset, 3, 0.5))
        vert.co = Vector(center) + Vector((normal.x * size, normal.y * size,
                                           normal.z * size * flat))
    faces = list({face for vert in made["verts"] for face in vert.link_faces})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def plant(height=4.0, kind="leafy", seed=0, bark=None, leaves=None, name="Tree",
          loc=(0, 0, 0)):
    """A tree height meters tall standing on loc: kind "leafy" (a trunk, branches and clumps of
    leaves) or "pine" (a trunk in tiers of cones). One object, two materials: bark and leaves
    (None: brown and green). seed: another tree. Returns it. Not tree(): `tree` is the name
    code gives a node tree (mat, tree = material(...))."""
    import bmesh
    if kind not in ("leafy", "pine"):
        raise ValueError("plant: kind is \"leafy\" or \"pine\", not {!r}".format(kind))
    if height <= 0:
        raise ValueError("plant: height is meters over 0, not {!r}".format(height))
    rng = random.Random(seed)
    offset = Vector([rng.uniform(-500.0, 500.0) for _axis in range(3)])
    bark = _mat(bark) if bark is not None else pbr("Tree bark", "#5b4030", roughness=0.9)
    leaves = _mat(leaves) if leaves is not None else pbr(
        "Tree leaves" if kind == "leafy" else "Pine needles",
        "#4f7f35" if kind == "leafy" else "#2f5a3a", roughness=0.8)
    bm = bmesh.new()
    crown = []

    def bent(start, direction, length, pieces, droop=0.0, wobble=0.08):
        """Points from start along direction, each a little off, bending up or down."""
        points, here = [Vector(start)], Vector(start)
        direction = Vector(direction).normalized()
        for _piece in range(pieces):
            off = Vector([rng.gauss(0.0, wobble) for _axis in range(3)])
            direction = (direction + off + Vector((0.0, 0.0, droop))).normalized()
            here = here + direction * (length / pieces)
            points.append(here)
        return points

    if kind == "leafy":
        base = height / 28
        trunk = bent((0, 0, 0), (0, 0, 1), height * 0.62, 6, wobble=0.04)
        _taper(bm, trunk, base, base * 0.5, 10)
        crown += _blob(bm, trunk[-1] + Vector((0, 0, height * 0.12)), height * 0.24, rng, offset)
        count = rng.randint(4, 6)
        for i in range(count):
            at = rng.uniform(0.55, 0.95)
            index = at * (len(trunk) - 1)
            low = int(index)
            start = trunk[low].lerp(trunk[min(low + 1, len(trunk) - 1)], index - low)
            turn = 2 * math.pi * (i + rng.uniform(-0.3, 0.3)) / count
            rise = math.radians(rng.uniform(30, 55))
            direction = Vector((math.cos(turn) * math.cos(rise), math.sin(turn) * math.cos(rise),
                                math.sin(rise)))
            branch = bent(start, direction, height * rng.uniform(0.22, 0.32), 3, 0.05)
            _taper(bm, branch, base * 0.45, base * 0.15, 6)
            crown += _blob(bm, branch[-1], height * rng.uniform(0.13, 0.18), rng, offset)
    else:
        base = height / 35
        trunk = bent((0, 0, 0), (0, 0, 1), height * 0.9, 5, wobble=0.02)
        _taper(bm, trunk, base, base * 0.3, 8)
        tiers = 5
        for i in range(tiers):
            share = i / (tiers - 1)
            radius = height * (0.33 - 0.2 * share) * rng.uniform(0.9, 1.1)
            depth = height * (0.34 - 0.1 * share)
            bottom = height * (0.18 + 0.56 * share) if i < tiers - 1 else height - depth
            made = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius,
                                         radius2=0.0, depth=depth)
            middle = trunk[0].lerp(trunk[-1], min(1.0, (bottom + depth / 2) / (height * 0.9)))
            spin = Matrix.Rotation(rng.uniform(0, math.pi), 3, 'Z')
            for vert in made["verts"]:
                # The rim of each tier a little uneven.
                if vert.co.z < 0:
                    vert.co.x *= rng.uniform(0.85, 1.1)
                    vert.co.y *= rng.uniform(0.85, 1.1)
                    vert.co.z -= depth * rng.uniform(0.0, 0.08)
                vert.co = spin @ vert.co + Vector((middle.x, middle.y, bottom + depth / 2))
            faces = list({face for vert in made["verts"] for face in vert.link_faces})
            bmesh.ops.recalc_face_normals(bm, faces=faces)
            crown += faces
    for face in crown:
        face.material_index = 1
    for face in bm.faces:
        face.smooth = face.material_index == 1 or len(face.verts) == 4
    # Exactly that tall, the base at 0.
    low = min(vert.co.z for vert in bm.verts)
    high = max(vert.co.z for vert in bm.verts)
    factor = height / (high - low)
    for vert in bm.verts:
        vert.co = Vector((vert.co.x * factor, vert.co.y * factor, (vert.co.z - low) * factor))
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(bark)
    data.materials.append(leaves)
    return _shape_object(name, data, None, loc)


# The kinds of furniture(): width (x), depth (y), height (z) in meters, as they are sold.
FURNITURE = {
    "table": (1.6, 0.9, 0.75), "desk": (1.4, 0.7, 0.75), "chair": (0.45, 0.5, 0.9),
    "stool": (0.4, 0.4, 0.65), "shelf": (0.8, 0.3, 1.8), "bed": (1.6, 2.1, 0.9),
    "sofa": (2.0, 0.9, 0.85), "cabinet": (0.8, 0.45, 0.9), "lamp": (0.4, 0.4, 1.6)}


def _block(bm, low, high, soft=False):
    """A box from corner low to corner high in bm; soft ones get the second material."""
    import bmesh
    low, high = Vector(low), Vector(high)
    made = bmesh.ops.create_cube(bm, size=1.0)
    for vert in made["verts"]:
        vert.co = Vector([lo + (c + 0.5) * (hi - lo) for c, lo, hi in zip(vert.co, low, high)])
    for face in {face for vert in made["verts"] for face in vert.link_faces}:
        face.material_index = 1 if soft else 0


def _round(bm, bottom, radius, height, top_radius=None, soft=False, segments=24):
    """A cylinder (a cone part with top_radius) standing on the point bottom in bm."""
    import bmesh
    top_radius = radius if top_radius is None else top_radius
    made = bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                                 radius2=top_radius, depth=height)
    for vert in made["verts"]:
        vert.co += Vector(bottom) + Vector((0.0, 0.0, height / 2))
    for face in {face for vert in made["verts"] for face in vert.link_faces}:
        face.material_index = 1 if soft else 0
        face.smooth = len(face.verts) == 4


def _legs(bm, w, d, top, size, inset):
    """Four square legs from the floor up to top, inset from the corners."""
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - inset - size / 2), sy * (d / 2 - inset - size / 2)
            _block(bm, (x - size / 2, y - size / 2, 0), (x + size / 2, y + size / 2, top))


def _furniture_parts(bm, kind, w, d, h):
    """The parts of a piece of furniture, its floor at z 0, its front toward -y."""
    if kind == "table":
        _block(bm, (-w / 2, -d / 2, h - 0.04), (w / 2, d / 2, h))
        _legs(bm, w, d, h - 0.04, 0.06, 0.05)
        for sy in (-1, 1):
            y = sy * (d / 2 - 0.08)
            _block(bm, (-w / 2 + 0.11, y - 0.01, h - 0.12), (w / 2 - 0.11, y + 0.01, h - 0.04))
    elif kind == "desk":
        _block(bm, (-w / 2, -d / 2, h - 0.03), (w / 2, d / 2, h))
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.0125)
            _block(bm, (x - 0.0125, -d / 2 + 0.02, 0), (x + 0.0125, d / 2 - 0.02, h - 0.03))
        _block(bm, (-w / 2 + 0.025, d / 2 - 0.06, h * 0.35), (w / 2 - 0.025, d / 2 - 0.04,
                                                             h - 0.03))
    elif kind == "chair":
        seat = min(0.45, h * 0.5)
        _block(bm, (-w / 2, -d / 2, seat - 0.04), (w / 2, d / 2, seat))
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.04)
            _block(bm, (x - 0.02, -d / 2 + 0.02, 0), (x + 0.02, -d / 2 + 0.06, seat - 0.04))
            _block(bm, (x - 0.02, d / 2 - 0.06, 0), (x + 0.02, d / 2 - 0.02, h))
        _block(bm, (-w / 2 + 0.06, d / 2 - 0.05, seat + (h - seat) * 0.45),
               (w / 2 - 0.06, d / 2 - 0.03, h - 0.02))
    elif kind == "stool":
        _round(bm, (0, 0, h - 0.04), min(w, d) / 2, 0.04)
        _legs(bm, w * 0.8, d * 0.8, h - 0.04, 0.035, 0.0)
        span = min(w, d) * 0.8 - 0.035
        for sx in (-1, 1):
            x = sx * (span / 2)
            _block(bm, (x - 0.01, -span / 2, h * 0.3), (x + 0.01, span / 2, h * 0.3 + 0.025))
    elif kind == "shelf":
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.01)
            _block(bm, (x - 0.01, -d / 2, 0), (x + 0.01, d / 2, h))
        boards = 5
        for i in range(boards):
            z = 0.06 + (h - 0.08) * i / (boards - 1)
            _block(bm, (-w / 2 + 0.02, -d / 2, z), (w / 2 - 0.02, d / 2 - 0.006, z + 0.02))
        _block(bm, (-w / 2 + 0.02, -d / 2 + 0.01, 0), (w / 2 - 0.02, -d / 2 + 0.03, 0.06))
        _block(bm, (-w / 2 + 0.02, d / 2 - 0.006, 0.06), (w / 2 - 0.02, d / 2, h))
    elif kind == "bed":
        _legs(bm, w, d, 0.15, 0.06, 0.02)
        _block(bm, (-w / 2, -d / 2, 0.15), (w / 2, d / 2 - 0.06, 0.32))
        _block(bm, (-w / 2 + 0.02, -d / 2 + 0.02, 0.32), (w / 2 - 0.02, d / 2 - 0.08, 0.52),
               soft=True)
        _block(bm, (-w / 2, d / 2 - 0.06, 0), (w / 2, d / 2, h))
        for sx in ((-1, 1) if w > 1.2 else (0,)):
            x = sx * w / 4 if sx else 0.0
            size = w / 2 - 0.12 if sx else w - 0.2
            _block(bm, (x - size / 2, d / 2 - 0.5, 0.52), (x + size / 2, d / 2 - 0.12, 0.62),
                   soft=True)
    elif kind == "sofa":
        _legs(bm, w, d, 0.08, 0.05, 0.05)
        _block(bm, (-w / 2, -d / 2, 0.08), (w / 2, d / 2, 0.38))
        for sx in (-1, 1):
            _block(bm, (sx * w / 2 - (0.18 if sx > 0 else 0), -d / 2, 0.38),
                   (sx * w / 2 + (0.18 if sx < 0 else 0), d / 2, 0.62), soft=True)
        inner = w - 0.36
        for i in range(2):
            x0 = -inner / 2 + i * inner / 2
            _block(bm, (x0 + 0.005, -d / 2 + 0.02, 0.38), (x0 + inner / 2 - 0.005, d / 2 - 0.22,
                                                            0.52), soft=True)
        _block(bm, (-inner / 2, d / 2 - 0.22, 0.38), (inner / 2, d / 2, h), soft=True)
    elif kind == "cabinet":
        front = -d / 2 + 0.045
        _block(bm, (-w / 2 + 0.03, front + 0.03, 0), (w / 2 - 0.03, d / 2 - 0.02, 0.08))
        _block(bm, (-w / 2, front, 0.08), (w / 2, d / 2, h))
        for sx in (-1, 1):
            x0, x1 = (0.0015, w / 2) if sx > 0 else (-w / 2, -0.0015)
            _block(bm, (x0, front - 0.02, 0.085), (x1, front, h - 0.005))
            x = sx * 0.05
            _block(bm, (x - 0.006, -d / 2, h * 0.55), (x + 0.006, front - 0.02, h * 0.75))
    elif kind == "lamp":
        _round(bm, (0, 0, 0), min(w, d) * 0.45, 0.03)
        _round(bm, (0, 0, 0.03), 0.012, h - 0.03 - 0.25, segments=12)
        _round(bm, (0, 0, h - 0.28), min(w, d) / 2, 0.28, min(w, d) * 0.3, soft=True)


def furniture(kind=None, mat=None, soft=None, name=None, loc=(0, 0, 0), rot_z=0, width=None,
              depth=None, height=None):
    """A piece of furniture of its usual size (width x, depth y, height z: FURNITURE), its
    front toward -y, standing on loc, turned by rot_z degrees. kind: table desk chair stool
    shelf bed sofa cabinet lamp; furniture() alone: {kind: size}. width, depth, height: other
    sizes. mat: the hard parts (None: wood), soft: cushions, mattress, shade (None: fabric).
    One object of closed boxes, edges rounded a little. Returns it."""
    if kind is None:
        return dict(FURNITURE)
    if kind not in FURNITURE:
        import difflib
        close = difflib.get_close_matches(str(kind), FURNITURE, 1)
        raise ValueError("furniture: no kind {!r}{:s}; kinds: {:s}".format(
            kind, " (" + close[0] + "?)" if close else "", " ".join(FURNITURE)))
    import bmesh
    w, d, h = (given if given is not None else usual for given, usual in zip(
        (width, depth, height), FURNITURE[kind]))
    if min(w, d, h) <= 0.1:
        raise ValueError("furniture: width, depth and height are meters over 0.1")
    mat = _mat(mat) if mat is not None else pbr("Wood", "#8a5a35", roughness=0.55)
    soft = _mat(soft) if soft is not None else pbr("Fabric", "#8c96a3", roughness=1.0)
    bm = bmesh.new()
    _furniture_parts(bm, kind, w, d, h)
    name = name or kind.capitalize()
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.materials.append(mat)
    data.materials.append(soft)
    ob = _shape_object(name, data, None, loc, (0, 0, rot_z))
    bevel(ob, width=0.004, segments=2)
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
    by the brightness there; UVs over the picture. image: a file or a loaded image. Returns
    it."""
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
    return _shape_object(name, data, mat, loc)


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
