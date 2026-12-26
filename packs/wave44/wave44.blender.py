"""Wave 44-53 starter extension pack (Blender side).

Runs in Blender after kit.py and qc.py inside their shared namespace.
Public functions become helpers usable inside `client.py run` and by wave44.py commands.
"""
from mathutils import Matrix, Vector


def _resolve_object(ob_or_name):
    if isinstance(ob_or_name, str):
        ob = bpy.data.objects.get(ob_or_name)
        if ob is None:
            raise ValueError("object not found: {!r}".format(ob_or_name))
        return ob
    return ob_or_name


def _world_point(item):
    if isinstance(item, str):
        return _resolve_object(item).matrix_world.translation.copy()
    if hasattr(item, "matrix_world"):
        return item.matrix_world.translation.copy()
    return Vector((float(item[0]), float(item[1]), float(item[2])))


def _fmt_obj_line(ob, indent):
    dims = ob.dimensions
    mats = len(ob.data.materials) if getattr(ob.data, "materials", None) is not None else 0
    return "{}{} [{}] size=({:.2f},{:.2f},{:.2f}) mats={}".format(
        "  " * indent, ob.name, ob.type, dims.x, dims.y, dims.z, mats)


def scene_tree(focus=None, max_depth=4):
    """Return a compact, indented hierarchy of collections and objects."""
    scene = bpy.context.scene
    lines = []

    def walk_obj(ob, depth):
        if depth > max_depth:
            return
        lines.append(_fmt_obj_line(ob, depth))
        for child in sorted(ob.children, key=lambda o: o.name):
            walk_obj(child, depth + 1)

    def walk_coll(coll, depth):
        if depth > max_depth:
            return
        lines.append("{}[Collection] {}".format("  " * depth, coll.name))
        roots = [o for o in coll.objects if o.parent is None or o.parent.name not in coll.objects]
        for ob in sorted(roots, key=lambda o: o.name):
            walk_obj(ob, depth + 1)
        for sub in sorted(coll.children, key=lambda c: c.name):
            walk_coll(sub, depth + 1)

    if focus:
        coll = bpy.data.collections.get(focus)
        if coll is not None:
            walk_coll(coll, 0)
        else:
            ob = bpy.data.objects.get(focus)
            if ob is None:
                raise ValueError("scene_tree: {!r} not found".format(focus))
            walk_obj(ob, 0)
    else:
        walk_coll(scene.collection, 0)
    return "\n".join(lines)


def orphan_report():
    """Count unused datablocks across meshes, materials, images, and lights."""
    pools = {
        "meshes": bpy.data.meshes,
        "materials": bpy.data.materials,
        "images": bpy.data.images,
        "lights": bpy.data.lights,
    }
    counts = {}
    for label, pool in pools.items():
        counts[label] = sum(1 for item in pool if item.users == 0)
    return {"counts": counts, "total": sum(counts.values())}


def prompt_context():
    """Return a compact dict summarizing scene state for multi-agent handoffs."""
    scene = bpy.context.scene
    r = scene.render
    objs = list(scene.objects)
    lights = [o for o in objs if o.type == "LIGHT"]
    orphans = orphan_report()["total"]
    return {
        "blender": bpy.app.version_string.split()[0],
        "engine": r.engine,
        "res": "{}x{}".format(r.resolution_x, r.resolution_y),
        "frames": "{}-{}".format(scene.frame_start, scene.frame_end),
        "camera": scene.camera.name if scene.camera else "none",
        "objects": len(objs),
        "lights": len(lights),
        "materials": len(bpy.data.materials),
        "orphans": orphans,
    }


def cable(a, b, sag=0.3, radius=0.015, segments=24, name="Cable"):
    """Create a 3D sagging cable curve between two points or objects."""
    p0 = _world_point(a)
    p1 = _world_point(b)
    segments = max(2, int(segments))
    curve_data = bpy.data.curves.new(name, type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = float(radius)
    curve_data.bevel_resolution = 4
    spline = curve_data.splines.new("POLY")
    spline.points.add(segments)
    for i in range(segments + 1):
        u = i / segments
        pt = p0.lerp(p1, u)
        pt.z -= float(sag) * 4.0 * u * (1.0 - u)
        spline.points[i].co = (pt.x, pt.y, pt.z, 1.0)
    ob = bpy.data.objects.new(name, curve_data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def array_radial(ob, count=6, radius=1.0, axis="Z", rotate=True):
    """Create a radial array of linked copies around the object's origin."""
    src = _resolve_object(ob)
    count = max(1, int(count))
    axis = str(axis).upper()
    if axis not in ("X", "Y", "Z"):
        raise ValueError("array_radial: axis must be X, Y, or Z")
    center = src.location.copy()
    created = []
    for i in range(count):
        angle = 2.0 * math.pi * i / count
        copy = bpy.data.objects.new("{}_{:02d}".format(src.name, i + 1), src.data)
        copy.scale = src.scale.copy()
        if axis == "Z":
            offset = Vector((math.cos(angle) * radius, math.sin(angle) * radius, 0.0))
            rot = (src.rotation_euler.x, src.rotation_euler.y,
                   src.rotation_euler.z + (angle if rotate else 0.0))
        elif axis == "Y":
            offset = Vector((math.cos(angle) * radius, 0.0, math.sin(angle) * radius))
            rot = (src.rotation_euler.x, src.rotation_euler.y + (angle if rotate else 0.0),
                   src.rotation_euler.z)
        else:
            offset = Vector((0.0, math.cos(angle) * radius, math.sin(angle) * radius))
            rot = (src.rotation_euler.x + (angle if rotate else 0.0), src.rotation_euler.y,
                   src.rotation_euler.z)
        copy.location = center + offset
        copy.rotation_euler = rot
        bpy.context.scene.collection.objects.link(copy)
        created.append(copy)
    return created


def array_grid(ob, nx=3, ny=3, dx=1.0, dy=1.0):
    """Create a 2D XY grid of linked copies starting at the source object's location."""
    src = _resolve_object(ob)
    nx = max(1, int(nx))
    ny = max(1, int(ny))
    origin = src.location.copy()
    created = []
    for ix in range(nx):
        for iy in range(ny):
            copy = bpy.data.objects.new("{}_{:d}_{:d}".format(src.name, ix, iy), src.data)
            copy.location = origin + Vector((ix * float(dx), iy * float(dy), 0.0))
            copy.rotation_euler = src.rotation_euler.copy()
            copy.scale = src.scale.copy()
            bpy.context.scene.collection.objects.link(copy)
            created.append(copy)
    return created


def explode_view(objects=None, factor=1.5, center=None):
    """Offset mesh objects radially outward from their shared center for exploded views."""
    if objects is None:
        targets = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    else:
        targets = [_resolve_object(o) for o in objects]
    if not targets:
        return {}
    if center is None:
        pivot = sum((o.location for o in targets), Vector((0.0, 0.0, 0.0))) / len(targets)
    else:
        pivot = Vector((float(center[0]), float(center[1]), float(center[2])))
    originals = {}
    for ob in targets:
        originals[ob.name] = tuple(ob.location)
        delta = ob.location - pivot
        ob.location = pivot + delta * float(factor)
    return originals


def mat_replace(old_mat, new_mat, collection=None, purge=True):
    """Replace old_mat with new_mat across objects (optionally limited to a collection)."""
    old_m = bpy.data.materials.get(old_mat) if isinstance(old_mat, str) else old_mat
    new_m = bpy.data.materials.get(new_mat) if isinstance(new_mat, str) else new_mat
    if old_m is None:
        raise ValueError("mat_replace: old material not found: {!r}".format(old_mat))
    if new_m is None:
        raise ValueError("mat_replace: new material not found: {!r}".format(new_mat))
    if collection is not None:
        coll = bpy.data.collections.get(collection) if isinstance(collection, str) else collection
        if coll is None:
            raise ValueError("mat_replace: collection not found: {!r}".format(collection))
        objs = list(coll.objects)
    else:
        objs = list(bpy.data.objects)
    replaced = 0
    for ob in objs:
        mats = getattr(ob.data, "materials", None)
        if mats is None:
            continue
        for idx, m in enumerate(mats):
            if m == old_m:
                mats[idx] = new_m
                replaced += 1
    if purge and old_m.users == 0:
        bpy.data.materials.remove(old_m)
    return replaced


def autofix_scene(dry_run=False):
    """Detect and optionally fix unapplied non-uniform scales, orphans, and missing active camera."""
    scene = bpy.context.scene
    actions = []

    if scene.camera is None:
        cams = [o for o in scene.objects if o.type == "CAMERA"]
        if cams:
            actions.append("set active camera to {}".format(cams[0].name))
            if not dry_run:
                scene.camera = cams[0]

    for ob in list(scene.objects):
        if ob.type != "MESH" or ob.data is None:
            continue
        sx, sy, sz = ob.scale
        if abs(sx - sy) > 1e-4 or abs(sy - sz) > 1e-4 or abs(sx - sz) > 1e-4:
            if ob.data.users == 1 and sx > 0 and sy > 0 and sz > 0:
                actions.append("apply non-uniform scale on {}".format(ob.name))
                if not dry_run:
                    ob.data.transform(Matrix.Diagonal((sx, sy, sz, 1.0)))
                    ob.scale = (1.0, 1.0, 1.0)

    rep = orphan_report()
    if rep["total"] > 0:
        actions.append("purge {} orphan datablocks".format(rep["total"]))
        if not dry_run:
            for pool in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights):
                for block in list(pool):
                    if block.users == 0:
                        pool.remove(block)

    return {"dry_run": bool(dry_run), "actions": actions}


def look_preset(name="studio_clean"):
    """Apply a curated world, 3-point lighting, and color management preset."""
    presets = {
        "studio_clean": {
            "bg": (0.18, 0.19, 0.21, 1.0),
            "bg_strength": 0.8,
            "key": ((4.0, -4.0, 5.0), 400.0, (1.0, 0.98, 0.95)),
            "fill": ((-4.0, -2.0, 3.0), 150.0, (0.85, 0.92, 1.0)),
            "rim": ((0.0, 5.0, 4.0), 250.0, (1.0, 1.0, 1.0)),
            "exposure": 0.0,
        },
        "noir": {
            "bg": (0.01, 0.01, 0.015, 1.0),
            "bg_strength": 0.15,
            "key": ((5.0, -3.0, 5.0), 700.0, (1.0, 0.96, 0.9)),
            "fill": ((-4.0, -3.0, 2.0), 30.0, (0.6, 0.7, 0.9)),
            "rim": ((-2.0, 5.0, 4.5), 450.0, (0.9, 0.95, 1.0)),
            "exposure": -0.2,
        },
        "warm_sunset": {
            "bg": (0.25, 0.11, 0.06, 1.0),
            "bg_strength": 0.7,
            "key": ((6.0, -4.0, 2.5), 600.0, (1.0, 0.62, 0.32)),
            "fill": ((-4.0, -2.0, 4.0), 120.0, (0.45, 0.58, 0.95)),
            "rim": ((2.0, 5.0, 3.0), 300.0, (1.0, 0.78, 0.5)),
            "exposure": 0.1,
        },
        "clay": {
            "bg": (0.5, 0.5, 0.5, 1.0),
            "bg_strength": 1.0,
            "key": ((4.0, -4.0, 6.0), 350.0, (1.0, 1.0, 1.0)),
            "fill": ((-5.0, -2.0, 4.0), 180.0, (1.0, 1.0, 1.0)),
            "rim": ((0.0, 5.0, 5.0), 200.0, (1.0, 1.0, 1.0)),
            "exposure": 0.0,
        },
        "cyberpunk": {
            "bg": (0.02, 0.01, 0.05, 1.0),
            "bg_strength": 0.35,
            "key": ((4.0, -3.0, 4.0), 550.0, (0.15, 0.85, 1.0)),
            "fill": ((-4.0, -2.0, 3.0), 400.0, (1.0, 0.12, 0.65)),
            "rim": ((0.0, 5.0, 4.0), 350.0, (0.55, 0.2, 1.0)),
            "exposure": 0.15,
        },
    }
    if name not in presets:
        raise ValueError("look_preset: unknown preset {!r}".format(name))
    cfg = presets[name]
    scene = bpy.context.scene

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        scene.world = world
    if not getattr(world, "use_nodes", True):
        world.use_nodes = True
    nt = getattr(world, "node_tree", None)
    if nt is not None:
        bg_node = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
        if bg_node is not None:
            bg_node.inputs[0].default_value = cfg["bg"]
            bg_node.inputs[1].default_value = cfg["bg_strength"]

    for tag in ("Key", "Fill", "Rim"):
        lname = "Preset_" + tag
        old = bpy.data.objects.get(lname)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        loc, energy, color = cfg[tag.lower()]
        ldata = bpy.data.lights.new(lname, type="AREA")
        ldata.energy = energy
        ldata.color = color
        ldata.size = 2.5
        lob = bpy.data.objects.new(lname, ldata)
        lob.location = Vector(loc)
        direction = Vector((0.0, 0.0, 0.0)) - lob.location
        lob.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lob)

    vs = scene.view_settings
    vs.exposure = cfg["exposure"]
    for candidate in ("AgX", "Filmic", "Standard"):
        try:
            vs.view_transform = candidate
            break
        except TypeError:
            continue
    return "look_preset: applied {!r}".format(name)
