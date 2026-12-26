"""Agent ergonomics helpers (Ideas 221, 222, 223, 229)."""
import json

REFERENCE = """\
  scene_tree()                        compact ASCII hierarchy with location, bounds, and material
  inspect_object(name)                full structured profile of one object (bounds, mods, mats, anim)
  find_objects(query)                 fuzzy search by object name, material name, or collection
  scene_note(text=None, clear=False)  store or list persistent agent notes inside the .blend file
"""


def _fmt_vec(vec):
    return "({:.2f},{:.2f},{:.2f})".format(vec[0], vec[1], vec[2])


def scene_tree():
    """Return a compact ASCII hierarchy of the current scene."""
    lines = ["Scene: {} ({} objects)".format(bpy.context.scene.name, len(bpy.context.scene.objects))]
    roots = sorted((o for o in bpy.context.scene.objects if o.parent is None), key=lambda o: o.name)

    def walk(ob, depth):
        indent = "  " * depth + ("- " if depth else "* ")
        mat_name = ""
        if getattr(ob.data, "materials", None):
            mats = [m.name for m in ob.data.materials if m]
            if mats:
                mat_name = " mat=" + ",".join(mats[:2])
        lines.append("{}{} [{}] loc={} dim={}{}".format(
            indent, ob.name, ob.type, _fmt_vec(ob.location), _fmt_vec(ob.dimensions), mat_name
        ))
        for child in sorted(ob.children, key=lambda c: c.name):
            walk(child, depth + 1)

    for root in roots:
        walk(root, 0)
    return "\n".join(lines)


def inspect_object(name):
    """Return a structured summary dict for a single Blender object."""
    ob = bpy.data.objects.get(name)
    if ob is None:
        raise ValueError("inspect_object: object '{}' not found".format(name))
    mats = [m.name for m in getattr(ob.data, "materials", []) if m]
    mods = [m.name + ":" + m.type for m in ob.modifiers]
    cols = [c.name for c in ob.users_collection]
    has_anim = bool(ob.animation_data and ob.animation_data.action)
    return {
        "name": ob.name,
        "type": ob.type,
        "location": [round(v, 4) for v in ob.location],
        "rotation_deg": [round(math.degrees(v), 2) for v in ob.rotation_euler],
        "scale": [round(v, 4) for v in ob.scale],
        "dimensions": [round(v, 4) for v in ob.dimensions],
        "parent": ob.parent.name if ob.parent else None,
        "children": [c.name for c in ob.children],
        "collections": cols,
        "materials": mats,
        "modifiers": mods,
        "animated": has_anim,
    }


def find_objects(query):
    """Find objects matching query tokens across name, type, material, and collection."""
    tokens = [tok for tok in str(query).lower().split() if tok]
    if not tokens:
        return [o.name for o in bpy.context.scene.objects]
    matches = []
    for ob in bpy.context.scene.objects:
        haystack = " ".join([
            ob.name,
            ob.type,
            " ".join(c.name for c in ob.users_collection),
            " ".join(m.name for m in getattr(ob.data, "materials", []) if m),
        ]).lower()
        if all(tok in haystack for tok in tokens):
            matches.append(ob.name)
    return sorted(matches)


def scene_note(text=None, clear=False):
    """Persist or read agent planning notes directly inside the .blend scene."""
    sc = bpy.context.scene
    if clear:
        sc["aif_notes"] = "[]"
        return []
    raw = sc.get("aif_notes", "[]")
    try:
        notes = json.loads(raw) if isinstance(raw, str) else list(raw)
    except Exception:
        notes = []
    if text is not None and str(text).strip():
        notes.append(str(text).strip())
        sc["aif_notes"] = json.dumps(notes)
    return notes
