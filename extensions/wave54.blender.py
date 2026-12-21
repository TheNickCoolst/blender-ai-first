# Wave 54 (ideas 311 to 320): discovery and inspection helpers.

REFERENCE = """\
  card(ob, detail=1)   idea 311: compact card of an object: type, world position, size, materials
"""


def card(ob, detail=1):
    """Idea 311: compact card of an object. `ob` is an object or its name. Returns a dict:
    always name, type and world location; with detail >= 1 also size (dimensions in m),
    materials (slot material names), modifiers (types), parent (name or None), collections
    (sorted names) and, for meshes, triangles."""
    target = bpy.data.objects.get(ob) if isinstance(ob, str) else ob
    if target is None:
        raise ValueError("card: no object {!r}".format(ob))
    loc = target.matrix_world.translation
    data = {"name": target.name, "type": target.type,
            "location": [round(loc.x, 4), round(loc.y, 4), round(loc.z, 4)]}
    if detail >= 1:
        data["size"] = [round(value, 4) for value in target.dimensions]
        materials = []
        for slot in target.material_slots:
            materials.append(slot.material.name if slot.material is not None else "")
        data["materials"] = materials
        data["modifiers"] = [modifier.type for modifier in target.modifiers]
        data["parent"] = target.parent.name if target.parent is not None else None
        data["collections"] = sorted(coll.name for coll in target.users_collection)
        if target.type == 'MESH' and target.data is not None:
            data["triangles"] = sum(max(0, len(poly.vertices) - 2)
                                    for poly in target.data.polygons)
    return data


def census(kind=None):
    """Idea 312: counts and triangle sums of the scene's objects by type, the materials in
    use and the datablocks with no users. `kind` (a Blender object type such as MESH or
    LIGHT) limits the objects counted."""
    scene = bpy.context.scene
    wanted = kind.upper() if isinstance(kind, str) else kind
    objects = [ob for ob in scene.objects if wanted is None or ob.type == wanted]
    types = {}
    triangles = 0
    materials = set()
    for ob in objects:
        row = types.setdefault(ob.type, {"objects": 0, "triangles": 0})
        row["objects"] += 1
        if ob.type == 'MESH':
            for slot in ob.material_slots:
                if slot.material is not None:
                    materials.add(slot.material.name)
            if ob.data is not None:
                count = sum(max(0, len(poly.vertices) - 2) for poly in ob.data.polygons)
                row["triangles"] += count
                triangles += count
    unused = {}
    for pool in ("meshes", "materials", "images", "cameras", "lights"):
        names = sorted(item.name for item in getattr(bpy.data, pool) if item.users == 0)
        if names:
            unused[pool] = names
    return {"objects": len(objects), "types": types, "triangles": triangles,
            "materials": sorted(materials), "unused": unused}
