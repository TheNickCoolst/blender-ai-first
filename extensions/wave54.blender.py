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
