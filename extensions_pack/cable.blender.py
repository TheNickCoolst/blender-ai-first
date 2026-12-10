# Blender side of the `cable` extension (idea #245: hanging cables, ropes and hoses).
import math


def _resolve_point(endpoint):
    if isinstance(endpoint, str):
        ob = bpy.data.objects.get(endpoint)
        if ob is None:
            raise ValueError("cable: no object {!r}".format(endpoint))
        bpy.context.view_layer.update()
        t = ob.matrix_world.translation
        return (float(t.x), float(t.y), float(t.z))
    if isinstance(endpoint, (list, tuple)) and len(endpoint) == 3:
        return (float(endpoint[0]), float(endpoint[1]), float(endpoint[2]))
    raise ValueError("cable: endpoint must be (x, y, z) or an object name")


def cable(start, end, sag=0.3, radius=0.02, segments=24, name="Cable", mat=None):
    """Create a 3D hanging cable curve between two points or object centers."""
    p0 = _resolve_point(start)
    p1 = _resolve_point(end)
    segments = max(2, int(segments))
    sag = float(sag)
    radius = max(0.0005, float(radius))

    curve = bpy.data.curves.new(name=name, type="CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 4
    curve.use_fill_caps = True

    spline = curve.splines.new("POLY")
    spline.points.add(segments)
    pts = []
    for i in range(segments + 1):
        t = i / float(segments)
        x = p0[0] + (p1[0] - p0[0]) * t
        y = p0[1] + (p1[1] - p0[1]) * t
        z = p0[2] + (p1[2] - p0[2]) * t - 4.0 * sag * t * (1.0 - t)
        spline.points[i].co = (x, y, z, 1.0)
        pts.append((x, y, z))

    ob = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(ob)

    if mat is not None:
        material = bpy.data.materials.get(mat) if isinstance(mat, str) else mat
        if material is not None:
            ob.data.materials.append(material)

    length = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        length += math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
    ob["aif_cable_length"] = round(length, 4)
    return ob
