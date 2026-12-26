# Blender side of the `spatial` extension (idea #231: semantic spatial scene queries).
# Computes world-space AABB relations (left/right, front/back, above/below, touching, overlapping)
# for visible mesh objects without needing extra renders.
import math


def _world_bbox(obj):
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [p.x for p in corners]
    ys = [p.y for p in corners]
    zs = [p.z for p in corners]
    lo = (min(xs), min(ys), min(zs))
    hi = (max(xs), max(ys), max(zs))
    center = tuple(round((lo[i] + hi[i]) * 0.5, 3) for i in range(3))
    size = tuple(round(hi[i] - lo[i], 3) for i in range(3))
    return dict(min=lo, max=hi, center=center, size=size)


def _box_distance(a, b):
    gaps = []
    overlap_axes = 0
    for i in range(3):
        if a["max"][i] < b["min"][i]:
            gaps.append(b["min"][i] - a["max"][i])
        elif b["max"][i] < a["min"][i]:
            gaps.append(a["min"][i] - b["max"][i])
        else:
            gaps.append(0.0)
            if min(a["max"][i], b["max"][i]) - max(a["min"][i], b["min"][i]) > 1e-4:
                overlap_axes += 1
    dist = math.sqrt(gaps[0] ** 2 + gaps[1] ** 2 + gaps[2] ** 2)
    return round(dist, 3), overlap_axes == 3


def _relations(a, b, dist, overlapping, touch_eps=0.02):
    rels = []
    if overlapping:
        rels.append("overlapping")
    elif dist <= touch_eps:
        rels.append("touching")
    dx = a["center"][0] - b["center"][0]
    dy = a["center"][1] - b["center"][1]
    dz = a["center"][2] - b["center"][2]
    if a["min"][0] >= b["max"][0] - touch_eps and dx > 0:
        rels.append("right_of")
    elif a["max"][0] <= b["min"][0] + touch_eps and dx < 0:
        rels.append("left_of")
    if a["min"][1] >= b["max"][1] - touch_eps and dy > 0:
        rels.append("behind")
    elif a["max"][1] <= b["min"][1] + touch_eps and dy < 0:
        rels.append("in_front_of")
    if a["min"][2] >= b["max"][2] - touch_eps and dz > 0:
        rels.append("above")
    elif a["max"][2] <= b["min"][2] + touch_eps and dz < 0:
        rels.append("below")
    return rels


def spatial(name=None, near=None):
    """Query world-space positions and semantic relations between visible scene meshes."""
    bpy.context.view_layer.update()
    boxes = {}
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and not obj.hide_viewport:
            boxes[obj.name] = _world_bbox(obj)

    if name is not None:
        if name not in boxes:
            raise ValueError("spatial: no visible mesh object {!r}".format(name))
        target = boxes[name]
        neighbors = []
        for other_name, other_box in boxes.items():
            if other_name == name:
                continue
            dist, overlapping = _box_distance(target, other_box)
            if near is not None and dist > float(near):
                continue
            rels = _relations(target, other_box, dist, overlapping)
            neighbors.append(dict(name=other_name, distance=dist, relations=rels))
        neighbors.sort(key=lambda item: (item["distance"], item["name"]))
        return dict(name=name, center=list(target["center"]), size=list(target["size"]),
                    neighbors=neighbors)

    items = []
    for obj_name in sorted(boxes):
        box = boxes[obj_name]
        nearest_name = None
        nearest_dist = None
        for other_name, other_box in boxes.items():
            if other_name == obj_name:
                continue
            dist, _ov = _box_distance(box, other_box)
            if nearest_dist is None or dist < nearest_dist:
                nearest_dist = dist
                nearest_name = other_name
        items.append(dict(name=obj_name, center=list(box["center"]), size=list(box["size"]),
                          nearest=nearest_name, nearest_distance=nearest_dist))
    return dict(objects=items)
