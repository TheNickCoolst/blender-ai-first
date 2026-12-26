"""kit_30_shapes.py (kit part, loaded with the other kit_*.py parts).

Shapes from a few numbers (lathe, extrude, curve, boolean) and the common detail modifiers.
"""

# -----------------------------------------------------------------------------
# Wave 6b, shapes: bodies of revolution, prisms, tubes and curves from a few numbers, the node
# groups Blender ships, Array and Mirror in one call. Each saves the agent a page of bmesh or
# modifier code that it would otherwise get wrong first (normals inside, open caps, 5.x names).

def _ground_mat(mat):
    """mat, or for None a plain grass: ground with no material renders a flat gray."""
    if mat is not None:
        return mat
    return bpy.data.materials.get("Grass") or pbr("Grass", "#5d7a3e", roughness=0.9)


def _shape_object(name, data, mat, loc=(0, 0, 0), rot=(0, 0, 0)):
    """A new object of the data in the active collection, with the material. An object of that
    name is replaced, so a step that runs again makes no Name.001."""
    _object_mode()
    mat = _mat(mat)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    _replace(name, ob)
    ob.location = loc
    ob.rotation_euler = _radians(rot)
    return ob


def _shape_mesh(name, rings, along, cyclic=False, caps=False, sharp=(), seam=True):
    """A mesh of rings of points, each ring joined to the next by a band of faces.

    rings: lists of points, of one length, or of one point (a pole, where a profile touches
    the axis). The faces turn from point k to k + 1 of a ring and from ring i to i + 1 so that
    their normals point out when k runs counterclockwise around the direction of i. along: v of
    the UVs per ring, one more when `cyclic` (the last ring joins the first). caps: n-gons on the
    first and the last ring. sharp: rings whose edges stay sharp. seam: each ring is a full turn
    (its last point joins its first)."""
    import bmesh
    around = max(len(ring) for ring in rings)
    steps = around if seam else around - 1
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    verts = [[bm.verts.new(point) for point in ring] for ring in rings]
    pairs = [(i, i + 1) for i in range(len(rings) - 1)] + ([(len(rings) - 1, 0)] if cyclic else [])

    def face(corners, smooth=True):
        """corners: (vert, u, v). Two faces on the same points are one: a profile that runs
        along the axis has nothing to show there."""
        try:
            made = bm.faces.new([vert for vert, _u, _v in corners])
        except ValueError:
            return
        made.smooth = smooth
        for loop, (_vert, u, v) in zip(made.loops, corners):
            loop[uv].uv = (u, v)

    for i, j in pairs:
        low, high = verts[i], verts[j]
        if len(low) == 1 and len(high) == 1:
            continue
        for k in range(steps):
            k2 = (k + 1) % around
            u, u2 = k / steps, (k + 1) / steps
            if len(low) == 1:
                corners = [(low[0], (k + 0.5) / steps, along[i]), (high[k2], u2, along[i + 1]),
                           (high[k], u, along[i + 1])]
            elif len(high) == 1:
                corners = [(low[k], u, along[i]), (low[k2], u2, along[i]),
                           (high[0], (k + 0.5) / steps, along[i + 1])]
            else:
                corners = [(low[k], u, along[i]), (low[k2], u2, along[i]),
                           (high[k2], u2, along[i + 1]), (high[k], u, along[i + 1])]
            face(corners)
    if caps:
        for ring, start in ((verts[0], True), (verts[-1], False)):
            disc = [(vert, 0.5 + 0.5 * math.cos(2 * math.pi * k / around),
                     0.5 + 0.5 * math.sin(2 * math.pi * k / around)) for k, vert in enumerate(ring)]
            # The start cap looks back along the tube, the end cap forward.
            face(disc[::-1] if start else disc, smooth=False)
    for i in set(sharp) | ({0, len(rings) - 1} if caps else set()):
        ring = verts[i]
        for k in range(steps if len(ring) > 1 else 0):
            edge = bm.edges.get((ring[k], ring[(k + 1) % around]))
            if edge is not None:
                edge.smooth = False
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _shape_turn(a, b, c):
    """The angle in degrees by which a path through a, b, c turns at b, 0 when straight."""
    first, second = Vector(b) - Vector(a), Vector(c) - Vector(b)
    if first.length < 1e-9 or second.length < 1e-9:
        return 0.0
    return math.degrees(first.angle(second))


def lathe(name, profile, mat=None, segments=32, loc=(0, 0, 0), angle=360, rot=(0, 0, 0)):
    """A body of revolution: the profile [(r, z), ...] turned around the Z axis of the object.

    Where the profile touches the axis (r 0) the body is closed by a pole; a profile that ends
    where it starts is a ring (a tire, a washer). The normals point out whichever way the
    profile runs. Smooth, but the edges where the profile turns by more than 30 degrees stay
    sharp, like the rim of a glass."""
    points = [(float(r), float(z)) for r, z in profile]
    ring = len(points) > 2 and math.dist(points[0], points[-1]) < 1e-9
    if ring:
        points.pop()
    if len(points) < 2:
        raise ValueError("a profile needs 2 points or more: [(r, z), ...]")
    if any(r < 0 for r, _z in points):
        raise ValueError("r is the distance from the axis, 0 or more")
    if not 0 < angle <= 360 or segments < 3:
        raise ValueError("angle is more than 0 and at most 360 degrees, segments 3 or more")
    # Outward normals need the profile counterclockwise in the (r, z) plane, closed along the
    # axis when it is open: its signed area (shoelace) says which way it runs.
    loop = points if ring else points + [(0.0, points[-1][1]), (0.0, points[0][1])]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(loop, loop[1:] + loop[:1]))
    if area < 0:
        points.reverse()
    seam = angle >= 360
    count = segments if seam else segments + 1
    turns = [math.radians(angle) * k / segments for k in range(count)]
    rings = [[(0.0, 0.0, z)] if r < 1e-9 else [(r * math.cos(a), r * math.sin(a), z)
                                               for a in turns] for r, z in points]
    path = points + points[:1] if ring else points
    lengths = [0.0]
    for p, q in zip(path, path[1:]):
        lengths.append(lengths[-1] + math.dist(p, q))
    along = [length / max(lengths[-1], 1e-9) for length in lengths]
    count = len(points)
    sharp = [i for i in range(count) if (ring or 0 < i < count - 1) and _shape_turn(
        points[i - 1], points[i], points[(i + 1) % count]) > 30]
    mesh = _shape_mesh(name, rings, along, cyclic=ring, sharp=sharp, seam=seam)
    return _shape_object(name, mesh, mat, loc, rot)


def _shape_loops(outline):
    """The loops of an outline: [(x, y), ...] or [[(x, y), ...], ...], without a last point
    that repeats the first, nor a point that repeats the one before."""
    first = outline[0] if len(outline) else ()
    loops = [outline] if len(first) and isinstance(first[0], (int, float)) else outline
    found = []
    for loop in loops:
        points = []
        for x, y in loop:
            if not points or math.dist(points[-1], (x, y)) > 1e-9:
                points.append((float(x), float(y)))
        if len(points) > 1 and math.dist(points[0], points[-1]) < 1e-9:
            points.pop()
        if len(points) < 3:
            raise ValueError("an outline needs 3 points or more: [(x, y), ...]")
        found.append(points)
    if not found:
        raise ValueError("no outline: [(x, y), ...], or [outer, hole, ...]")
    return found


def extrude(name, outline, depth, mat=None, loc=(0, 0, 0), bevel=0, rot=(0, 0, 0)):
    """A closed prism: the outline [(x, y), ...] filled and pushed up from z 0 to depth. Several
    loops [outer, hole, ...]: a loop inside another is a hole. bevel: rounded edges of that width
    (a Bevel modifier, to change later)."""
    import bmesh
    loops = _shape_loops(outline)
    if not depth:
        raise ValueError("depth 0 makes no prism")
    bm = bmesh.new()
    for points in loops:
        verts = [bm.verts.new((x, y, 0.0)) for x, y in points]
        for a, b in zip(verts, verts[1:] + verts[:1]):
            bm.edges.new((a, b))
    # Concave outlines and holes as Blender fills a 2D curve, as few faces as it can.
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=bm.edges[:],
                            normal=(0.0, 0.0, 1.0))
    if not bm.faces:
        bm.free()
        raise ValueError("the outline encloses nothing")
    for edge in [edge for edge in bm.edges if not edge.link_faces]:
        bm.edges.remove(edge)
    top = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])["geom"]
    bmesh.ops.translate(bm, vec=(0.0, 0.0, depth),
                        verts=[item for item in top if isinstance(item, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    ob = _shape_object(name, mesh, mat, loc, rot)
    if bevel:
        # Smooth with hardened normals: the bevels look round and the flat sides stay flat.
        mesh.shade_smooth()
        modifier(ob, "BEVEL", width=bevel, segments=3, limit_method='ANGLE', harden_normals=True)
    else:
        _smooth(mesh, 30)
    return ob


def _shape_spline(data, points, closed, smooth):
    """A spline through the points (x, y) or (x, y, z) in the curve data: Bezier with handles
    that Blender places itself, or straight lines."""
    points = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    if len(points) < 2:
        raise ValueError("a path needs 2 points or more: [(x, y, z), ...]")
    spline = data.splines.new('BEZIER' if smooth else 'POLY')
    # Before the points: the handles of the ends depend on it.
    spline.use_cyclic_u = closed
    if smooth:
        spline.bezier_points.add(len(points) - 1)
        for point, co in zip(spline.bezier_points, points):
            point.handle_left_type = point.handle_right_type = 'AUTO'
            point.co = co
    else:
        spline.points.add(len(points) - 1)
        for point, co in zip(spline.points, points):
            point.co = (*co, 1.0)
    return spline


def curve(name, points, mat=None, closed=False, smooth=True):
    """A curve object through the points: a path that follow-path constraints can use, or the
    middle line of a tube. smooth: a Bezier curve with automatic handles, else straight lines."""
    data = bpy.data.curves.new(name, 'CURVE')
    # New curve data is flat (2D) and no path.
    data.dimensions = '3D'
    data.use_path = True
    _shape_spline(data, points, closed, smooth)
    return _shape_object(name, data, mat)


def _shape_samples(spline):
    """(points, cyclic) along a spline as it renders: Bezier segments in steps of 8 degrees of
    turn at most, a straight one in one step."""
    from mathutils.geometry import interpolate_bezier
    cyclic = spline.use_cyclic_u
    if spline.type != 'BEZIER':
        return [point.co.xyz for point in spline.points], cyclic
    knots = list(spline.bezier_points)
    pairs = list(zip(knots, knots[1:] + (knots[:1] if cyclic else [])))
    samples = []
    for a, b in pairs:
        # How far the segment turns: from its start to the straight line and from there to its
        # end, so that an S with the same direction at both ends counts too.
        chord = b.co - a.co
        turn = sum(direction.angle(chord, 0.0) for direction in (
            a.handle_right - a.co, b.co - b.handle_left) if direction.length > 1e-9)
        steps = max(1, min(32, math.ceil(math.degrees(turn) / 8)))
        samples += interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, steps + 1)[:-1]
    if not cyclic:
        samples.append(knots[-1].co.copy())
    return samples, cyclic


def tube(name, points, radius, mat=None, closed=False, segments=12, smooth=True):
    """A closed mesh tube of the radius along the points [(x, y, z), ...] or along a curve object
    (its first spline, the tube where the curve is). smooth: round bends through the points (the
    path of curve() with them), else straight pieces with mitered corners.

    A mesh, not a curve with a bevel: its ends are closed n-gons, so the tube is one closed
    surface with outward normals that booleans, outlines (ink), solidify and the checks of
    qc take like any other mesh."""
    place = None
    if isinstance(points, bpy.types.Object):
        if points.type != 'CURVE' or not points.data.splines:
            raise ValueError("{:s} is no curve with a spline".format(points.name))
        # Where the curve is now, also when the step just moved it.
        bpy.context.view_layer.update()
        place = points.matrix_world.copy()
        samples, cyclic = _shape_samples(points.data.splines[0])
    else:
        data = bpy.data.curves.new(".aif-path", 'CURVE')
        try:
            samples, cyclic = _shape_samples(_shape_spline(data, points, closed, smooth))
        finally:
            bpy.data.curves.remove(data)
    if segments < 3 or radius <= 0:
        raise ValueError("segments 3 or more, radius more than 0")
    path = []
    for point in samples:
        if not path or (point - path[-1]).length > 1e-9:
            path.append(Vector(point))
    if cyclic and len(path) > 2 and (path[0] - path[-1]).length < 1e-9:
        path.pop()
    count = len(path)
    if count < 2:
        raise ValueError("the path has no length")
    ahead = [(path[(i + 1) % count] - path[i]).normalized() for i in range(count)]
    # The directions of the pieces before and after each point; the ends have one piece.
    pieces = [(ahead[i - 1], ahead[i]) if cyclic else
              (ahead[max(0, i - 1)], ahead[min(i, count - 2)]) for i in range(count)]
    tangents, normals, sharp, lengths = [], [], [], [0.0]
    normal = None
    for i, (before, after) in enumerate(pieces):
        tangent = before + after
        tangent = (after if tangent.length < 1e-6 else tangent).normalized()
        if normal is None:
            up = Vector((0, 0, 1)) if abs(tangent.z) < 0.9 else Vector((1, 0, 0))
            normal = tangent.cross(up).normalized()
        else:
            # Turned as little as the path turns (parallel transport), so the tube does not
            # twist along the way.
            normal = tangents[-1].rotation_difference(tangent) @ normal
            normal = (normal - normal.dot(tangent) * tangent).normalized()
        tangents.append(tangent)
        normals.append(normal)
        if i:
            lengths.append(lengths[-1] + (path[i] - path[i - 1]).length)
        if before.angle(after, 0.0) > math.radians(30):
            sharp.append(i)
    twist = 0.0
    if cyclic:
        lengths.append(lengths[-1] + (path[0] - path[-1]).length)
        # Around a loop the turned frame need not come back as it started: the difference goes
        # out evenly along the loop instead of into one twisted band at the start.
        back = tangents[-1].rotation_difference(tangents[0]) @ normals[-1]
        twist = math.atan2(tangents[0].dot(back.cross(normals[0])), back.dot(normals[0]))
    total = lengths[-1]
    circle = [(math.cos(2 * math.pi * k / segments), math.sin(2 * math.pi * k / segments))
              for k in range(segments)]
    rings = []
    for i, (before, after) in enumerate(pieces):
        tangent = tangents[i]
        normal = Matrix.Rotation(twist * lengths[i] / total, 3, tangent) @ normals[i]
        side = tangent.cross(normal)
        # A corner: the ring lies in the plane between both pieces, stretched across the bend
        # so that the tube keeps its width (a miter).
        bend = after - before
        bend -= bend.dot(tangent) * tangent
        axis = bend.normalized() if bend.length > 1e-9 else None
        stretch = 1.0 / max(tangent.dot(after), 0.25) - 1.0
        ring = []
        for c, s in circle:
            offset = c * normal + s * side
            if axis is not None:
                offset += stretch * offset.dot(axis) * axis
            ring.append(path[i] + radius * offset)
        rings.append(ring)
    along = [length / (2 * math.pi * radius) for length in lengths]
    mesh = _shape_mesh(name, rings, along, cyclic=cyclic, caps=not cyclic, sharp=sharp)
    ob = _shape_object(name, mesh, mat)
    if place is not None:
        ob.matrix_world = place
    return ob


def _ring_prism(bm, center, direction, outer, inner, length, segments):
    """A closed ring around the axis direction through center: outer and inner radius (inner 0:
    a disc), length along the axis. Its faces, the normals out."""
    import bmesh
    direction = Vector(direction).normalized()
    side = direction.orthogonal().normalized()
    other = direction.cross(side)
    circles = []
    for offset, radius in ((-0.5, outer), (0.5, outer), (0.5, inner), (-0.5, inner)):
        if radius <= 0:
            circles.append(None)
            continue
        middle = Vector(center) + direction * (offset * length)
        circles.append([bm.verts.new(middle + radius * (math.cos(2 * math.pi * k / segments) *
                                                         side + math.sin(2 * math.pi * k /
                                                                         segments) * other))
                        for k in range(segments)])
    faces = []
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
        low, high = circles[a], circles[b]
        if low is None and high is None:
            continue
        if low is None or high is None:
            ring = high if low is None else low
            faces.append(bm.faces.new(ring))
            continue
        for k in range(segments):
            k2 = (k + 1) % segments
            faces.append(bm.faces.new((low[k], low[k2], high[k2], high[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for face in faces:
        face.smooth = True
    return faces


def pipe(name, points, radius, mat=None, bend=None, wall=0.0, flanges=False, segments=16):
    """A pipe along the points [(x, y, z), ...]: straight runs joined by round elbows of the
    bend radius (None: 3 * radius, as elbows are), unlike tube's corners. wall: hollow, open
    ends that thick; flanges: rings at its ends and where each elbow begins and ends. Returns
    it."""
    import bmesh
    points = [Vector(point) for point in points]
    points = [p for i, p in enumerate(points) if i == 0 or (p - points[i - 1]).length > 1e-9]
    if len(points) < 2:
        raise ValueError("pipe: two points or more, apart")
    if radius <= 0 or not 0 <= wall < radius:
        raise ValueError("pipe: radius over 0, wall 0 or more and under the radius")
    bend = 3.0 * radius if bend is None else bend
    if bend <= radius:
        raise ValueError("pipe: bend {:g} is no more than the radius {:g}: the inside of the "
                         "elbow would fold".format(bend, radius))
    # How much of the runs before and after each corner its elbow takes, per meter of bend.
    takes = [0.0] * len(points)
    for i in range(1, len(points) - 1):
        a = (points[i] - points[i - 1]).normalized()
        b = (points[i + 1] - points[i]).normalized()
        turn = a.angle(b, 0.0)
        if turn > math.radians(179):
            raise ValueError("pipe: at point {:d} it turns back on itself".format(i))
        takes[i] = math.tan(turn / 2)
    room = min(((points[i + 1] - points[i]).length / (takes[i] + takes[i + 1])
                for i in range(len(points) - 1) if takes[i] + takes[i + 1] > 0), default=None)
    if room is not None and bend > room + 1e-9:
        raise ValueError("pipe: the elbows of bend {:g} do not fit between the points: bend={:.3g} "
                         "fits".format(bend, room))
    path, joints = [points[0]], []
    for i in range(1, len(points) - 1):
        if takes[i] < 1e-6:
            path.append(points[i])
            continue
        a = (points[i] - points[i - 1]).normalized()
        b = (points[i + 1] - points[i]).normalized()
        turn = a.angle(b, 0.0)
        start = points[i] - a * (bend * takes[i])
        inward = (b - a * a.dot(b)).normalized()
        middle = start + inward * bend
        axis = a.cross(b).normalized()
        steps = max(2, math.ceil(turn / math.radians(7.5)))
        for k in range(steps + 1):
            path.append(middle + Matrix.Rotation(turn * k / steps, 3, axis) @ (start - middle))
        joints += [(path[-steps - 1], a), (path[-1], b)]
    path.append(points[-1])
    ob = tube(name, path, radius, mat, segments=segments, smooth=False)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    if wall:
        # Open ends (the caps are the faces that are not smooth), then the wall inward.
        bmesh.ops.delete(bm, geom=[face for face in bm.faces if not face.smooth],
                         context='FACES_ONLY')
        shell = bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=wall)
        del shell
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if flanges:
        length = radius * 0.5
        ends = [(points[0], (points[1] - points[0]).normalized(), 1),
                (points[-1], (points[-1] - points[-2]).normalized(), -1)]
        for point, direction, inward in ends:
            _ring_prism(bm, point + direction * (inward * length / 2), direction, radius * 1.7,
                        radius, length, segments)
        for point, direction in joints:
            _ring_prism(bm, point, direction, radius * 1.7, radius, length, segments)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def array(ob, count, offset=(1, 0, 0), relative=True, merge=False):
    """The Array modifier: count copies in a row, each `offset` further, in sizes of the object
    (relative) or in meters. merge: copies that touch are welded into one mesh."""
    if isinstance(offset, (int, float)):
        offset = (offset, 0, 0)
    mod = modifier(ob, "ARRAY", count=count, use_relative_offset=relative,
                   use_constant_offset=not relative, use_merge_vertices=merge)
    if relative:
        mod.relative_offset_displace = offset
    else:
        mod.constant_offset_displace = offset
    return mod


def mirror(ob, axis="X", bisect=False):
    """The Mirror modifier across the planes of the object's origin on the axes ("X", "XY",
    "XYZ"). bisect: the mesh is cut at the plane first, so a half that reaches across does not
    show twice."""
    axes = axis.upper()
    if not axes or any(letter not in "XYZ" for letter in axes):
        raise ValueError("axis is one or more of X Y Z, as 'X' or 'XY'")
    flags = tuple(letter in axes for letter in "XYZ")
    return modifier(ob, "MIRROR", use_axis=flags,
                    use_bisect_axis=flags if bisect else (False, False, False))


# -----------------------------------------------------------------------------
# Detail: the modifiers an agent reaches for most, with sizes in meters in the world

# Faces a modifier may make at most: more stalls every look and render of the scene.
FACES_MAX = 2000000


def _modifier_mesh(ob, what):
    """The mesh object of an object or a name; else one line on how it becomes one."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("{:s}: {:s} is a {:s}, not a mesh: op('object.convert', {!r}, "
                         "target='MESH') makes it one".format(what, ob.name, ob.type, ob.name))
    return ob


def _uneven(values):
    sizes = [abs(value) for value in values]
    return max(sizes) - min(sizes) > 1e-6 * max(sizes)


def _world_scale(ob, what):
    """The one factor from the object's own units to meters in the world. A scale that differs
    by axis is applied to its mesh first where that changes nothing else (its own mesh, no
    children, no animation): a width in the modifier would else differ by axis."""
    if _uneven(ob.matrix_world.to_scale()) and _uneven(ob.scale):
        keys = ob.animation_data is not None and ob.animation_data.action is not None
        if ob.data.users == 1 and not ob.children and not keys:
            ob.data.transform(Matrix.Diagonal([abs(c) for c in ob.scale]).to_4x4(),
                              shape_keys=True)
            ob.scale = [math.copysign(1.0, c) for c in ob.scale]
            bpy.context.view_layer.update()
    scale = ob.matrix_world.to_scale()
    if _uneven(scale):
        raise ValueError("{:s}: {:s} is scaled unevenly ({:s}), the {:s} would differ by axis: "
                         "apply(ob) first".format(what, ob.name, ", ".join(
                             "{:.3g}".format(c) for c in scale), what))
    return abs(scale[0])


def _shown_without(ob, kind):
    """(faces, triangles, area in its own units) of the mesh the object shows without the
    modifier of `kind` that modifier() names and sets again."""
    mod = ob.modifiers.get(bpy.types.Modifier.bl_rna.properties["type"].enum_items[kind].name)
    shown = mod.show_viewport if mod is not None else None
    if mod is not None:
        mod.show_viewport = False
    try:
        evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        polygons = evaluated.data.polygons
        return (len(polygons), sum(len(p.vertices) - 2 for p in polygons),
                sum(p.area for p in polygons))
    finally:
        if mod is not None:
            mod.show_viewport = shown


def bevel(ob, width=None, segments=3, angle=30):
    """Round the edges sharper than `angle` degrees: a Bevel modifier. width in meters in the
    world, None: 5 % of the thinnest side of the object. Smooth shading with hardened normals:
    the bevels look round, the flat sides stay flat. Returns the modifier."""
    ob = _modifier_mesh(ob, "bevel")
    if not isinstance(segments, int) or segments < 1:
        raise ValueError("bevel: segments is a whole number of 1 or more, not {!r}".format(
            segments))
    if not 0 < angle <= 180:
        raise ValueError("bevel: angle is in degrees, over 0 up to 180, not {!r}".format(angle))
    scale = _world_scale(ob, "bevel")
    if width is None:
        sides = [side for side in ob.dimensions if side > 1e-6]
        if not sides:
            raise ValueError("bevel: {:s} has no size, give the width".format(ob.name))
        width = 0.05 * min(sides)
    if width <= 0:
        raise ValueError("bevel: width is in meters, over 0, not {!r}".format(width))
    ob.data.shade_smooth()
    return modifier(ob, "BEVEL", width=width / scale, segments=segments, limit_method='ANGLE',
                    angle_limit=math.radians(angle), harden_normals=True)


def solidify(ob, thickness=0.02, offset=-1, even=True):
    """Give a surface a thickness in meters: a Solidify modifier. offset -1: it grows behind the
    normals (inward on a closed shape), 1 in front, 0 both ways. even: the same thickness at
    corners. Returns the modifier."""
    ob = _modifier_mesh(ob, "solidify")
    if not thickness:
        raise ValueError("solidify: thickness 0 adds nothing")
    if not -1 <= offset <= 1:
        raise ValueError("solidify: offset is -1 to 1, not {!r}".format(offset))
    scale = _world_scale(ob, "solidify")
    return modifier(ob, "SOLIDIFY", thickness=thickness / scale, offset=offset,
                    use_even_offset=even, use_quality_normals=True)


def subdivide(ob, levels=2, simple=False, render=None):
    """Smoother: a Subdivision Surface modifier, `levels` in the viewport and `render` (None: the
    same) in renders, each level four times the faces. simple: the faces split, the shape kept.
    Smooth shading unless simple. Past FACES_MAX: an error that names the level that fits.
    Returns the modifier."""
    ob = _modifier_mesh(ob, "subdivide")
    render = levels if render is None else render
    for value in (levels, render):
        if not isinstance(value, int) or not 0 <= value <= 6:
            raise ValueError("subdivide: levels are 0 to 6, not {!r}".format(value))
    faces = max(1, _shown_without(ob, "SUBSURF")[0])
    top = max(levels, render)
    if faces * 4 ** top > FACES_MAX:
        fits = max(0, int(math.floor(math.log(FACES_MAX / faces, 4))))
        raise ValueError("subdivide: {:d} faces at level {:d} make {:d}, over {:d}: level {:d} "
                         "fits".format(faces, top, faces * 4 ** top, FACES_MAX, fits))
    if not simple:
        ob.data.shade_smooth()
    return modifier(ob, "SUBSURF", levels=levels, render_levels=render,
                    subdivision_type='SIMPLE' if simple else 'CATMULL_CLARK')


def decimate(ob, ratio=None, faces=None):
    """Fewer faces, the shape kept as far as it goes: a Decimate modifier (collapse). ratio: the
    share of the triangles kept (0.1: a tenth), or faces: about that many triangles. Returns the
    modifier; its face_count says how many faces it shows."""
    ob = _modifier_mesh(ob, "decimate")
    if (ratio is None) == (faces is None):
        raise ValueError("decimate: give ratio (0.1 keeps a tenth) or faces (about so many), "
                         "one of them")
    if faces is not None:
        if faces < 4:
            raise ValueError("decimate: faces is 4 or more, not {!r}".format(faces))
        ratio = min(1.0, faces / max(1, _shown_without(ob, "DECIMATE")[1]))
    if not 0 < ratio <= 1:
        raise ValueError("decimate: ratio is over 0 and up to 1, not {!r}".format(ratio))
    mod = modifier(ob, "DECIMATE", decimate_type='COLLAPSE', ratio=ratio)
    # Its face_count is set when the object is evaluated.
    bpy.context.evaluated_depsgraph_get()
    return mod


def remesh(ob, voxel=None, smooth=True):
    """One closed surface of even faces: a Remesh modifier (voxels). Joins overlapping parts into
    one shell, gives a shape faces to sculpt or decimate. voxel: the size of the faces in meters,
    None: 1/64 of the longest side. Past FACES_MAX: an error that names a voxel that fits.
    Returns the modifier."""
    ob = _modifier_mesh(ob, "remesh")
    scale = _world_scale(ob, "remesh")
    if voxel is None:
        voxel = max(ob.dimensions) / 64.0
    if voxel <= 0:
        raise ValueError("remesh: voxel is in meters, over 0, not {!r}".format(voxel))
    area = _shown_without(ob, "REMESH")[2] * scale * scale
    estimate = area / (voxel * voxel)
    if estimate > FACES_MAX:
        raise ValueError("remesh: voxel {:.3g} m makes about {:d} faces, over {:d}: voxel={:.3g} "
                         "fits".format(voxel, int(estimate), FACES_MAX,
                                       1.05 * math.sqrt(area / FACES_MAX)))
    return modifier(ob, "REMESH", mode='VOXEL', voxel_size=voxel / scale, adaptivity=0.0,
                    use_smooth_shade=smooth)


