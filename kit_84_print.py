"""kit_84_print.py (kit part, loaded with the other kit_*.py parts).

Printable check and library of your own files.
"""

# -----------------------------------------------------------------------------
# Wave 39, exchange: can it be 3D printed, a library of your own files.

# printable(): PLA, grams a cubic centimeter, for the weight of a print.
_PRINT_DENSITY = 1.24


def printable(ob=None, height=None, wall=0.8, bed=(220, 220, 250), fix=False):
    """Can ob (an object or its name; None: the active one) be 3D printed? Its mesh as it
    renders, 1 unit = 1 m, or scaled so it is height mm tall: E holes (open edges), E
    non-manifold (an edge of 3+ faces), E inside-out (faces turned in), E too-big (over the
    bed, mm), W intersect (faces through each other), W thin (walls under wall mm), W overhang
    (faces over 45 degrees to support), W parts (pieces apart). fix: points merged, faces
    turned out, holes filled in its mesh first. Returns lines: its size, volume and weight in
    PLA, then the problems."""
    import bmesh
    import numpy as np
    from mathutils.bvhtree import BVHTree
    if ob is None:
        ob = bpy.context.view_layer.objects.active
    if isinstance(ob, str):
        ob = bpy.data.objects[ob]
    if ob is None or ob.type != 'MESH':
        raise ValueError("printable() takes a mesh object, not {!r}".format(
            getattr(ob, "name", ob)))
    fixed = []
    if fix:
        fixed = _print_fix(ob)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = ob.evaluated_get(depsgraph)
    bm = bmesh.new()
    bm.from_object(shown, depsgraph)
    bm.transform(shown.matrix_world)
    low = Vector([min(v.co[i] for v in bm.verts) for i in range(3)]) if bm.verts else Vector()
    high = Vector([max(v.co[i] for v in bm.verts) for i in range(3)]) if bm.verts else Vector()
    # Millimeters a unit: 1 m = 1000 mm, or what makes it height mm tall.
    tall = high.z - low.z
    mm = (float(height) / tall) if height and tall > 0 else 1000.0
    bm.transform(Matrix.Scale(mm, 4))
    low, high = low * mm, high * mm
    found = []
    size = high - low
    open_edges = [e for e in bm.edges if e.is_boundary]
    many = [e for e in bm.edges if len(e.link_faces) > 2]
    flipped = [e for e in bm.edges if len(e.link_faces) == 2 and not e.is_contiguous]
    if open_edges:
        found.append("E holes: {:d} open edges: the slicer guesses the inside; fix=True or "
                     "close them".format(len(open_edges)))
    if many:
        found.append("E non-manifold: {:d} edges of 3 or more faces: no inside and outside "
                     "there".format(len(many)))
    if flipped:
        found.append("E inside-out: faces turned the other way meet at {:d} edges; fix=True "
                     "turns them out".format(len(flipped)))
    # A volume only of a closed mesh, its faces one way.
    volume = abs(bm.calc_volume(signed=False)) if not (open_edges or many or flipped) else 0.0
    if not open_edges and not many and bm.calc_volume(signed=True) < 0:
        found.append("E inside-out: all its faces point in; fix=True turns them out")
    over = [i for i in range(3) if size[i] > bed[i] + 1e-6]
    if over:
        found.append("E too-big: {:s} mm over a bed of {:s} mm: height= smaller, or cut it"
                     .format(" x ".join(_num(v) for v in size),
                             " x ".join(_num(v) for v in bed)))
    # Faces through each other: pairs of faces that share no point and still meet.
    tree = BVHTree.FromBMesh(bm)
    bm.faces.ensure_lookup_table()
    crossing = [(a, b) for a, b in tree.overlap(tree) if a < b and not (
        set(bm.faces[a].verts) & set(bm.faces[b].verts))]
    if crossing:
        found.append("W intersect: {:d} pairs of faces pass through each other: parts not "
                     "joined; boolean_union() or remesh".format(len(crossing)))
    # Thin walls: from faces inward, the next surface nearer than wall mm.
    faces = list(bm.faces)
    step = max(1, len(faces) // 1500)
    area = sum(f.calc_area() for f in faces) or 1.0
    thin = 0.0
    for face in faces[::step]:
        start = face.calc_center_median() - face.normal * 1e-3
        hit = tree.ray_cast(start, -face.normal, wall)
        if hit[0] is not None and hit[3] is not None and hit[3] < wall:
            thin += face.calc_area() * step
    if thin / area > 0.01:
        found.append("W thin: {:.0f} % of the surface is wall under {:s} mm: it breaks or "
                     "does not print; thicken(ob) or a larger height=".format(
                         100 * min(1.0, thin / area), _num(wall)))
    # Overhangs: faces that look down more than 45 degrees, above the bed.
    hanging = sum(f.calc_area() for f in faces if f.normal.z < -0.7072 and
                  f.calc_center_median().z > low.z + 0.5)
    if hanging / area > 0.02:
        found.append("W overhang: {:.0f} % of the surface hangs over 45 degrees: supports, "
                     "or turn it".format(100 * hanging / area))
    parts = len(_print_parts(bm))
    if parts > 1:
        found.append("W parts: {:d} pieces apart: they print apart, each must stand".format(
            parts))
    bm.free()
    head = "{:s}: {:s} mm".format(ob.name, " x ".join(_num(v) for v in size))
    if volume:
        head += ", {:.1f} cm3, {:.0f} g of PLA solid".format(
            volume / 1000.0, volume / 1000.0 * _PRINT_DENSITY)
    if fixed:
        head += "; fixed: " + ", ".join(fixed)
    return "\n".join([head] + (found or ["prints: closed, outside out, fits the bed"]))


def _print_parts(bm):
    """The pieces of a mesh: sets of faces joined by edges."""
    seen, parts = set(), []
    for face in bm.faces:
        if face.index in seen:
            continue
        stack, part = [face], set()
        while stack:
            here = stack.pop()
            if here.index in part:
                continue
            part.add(here.index)
            for edge in here.edges:
                stack.extend(f for f in edge.link_faces if f.index not in part)
        seen |= part
        parts.append(part)
    return parts


def _print_fix(ob):
    """Points at one place merged, faces turned outward, holes filled, in the mesh of ob (not
    its modifiers). Returns what it did."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    count = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    done = []
    if len(bm.verts) < count:
        done.append("{:d} points merged".format(count - len(bm.verts)))
    holes = [e for e in bm.edges if e.is_boundary]
    if holes:
        made = bmesh.ops.holes_fill(bm, edges=holes, sides=0)["faces"]
        if made:
            done.append("{:d} holes filled".format(len(made)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return done + ["faces turned out"]


# -----------------------------------------------------------------------------
# A library of your own files: .blend files (their objects, materials, node groups, worlds,
# collections, actions), model files, texture sets, HDRIs, and the node groups Blender ships,
# searched by the words of their names and folders. Each hit is the call that brings it in.

_LIBRARY_MODELS = (".glb", ".gltf", ".fbx", ".obj", ".stl", ".ply", ".usd", ".usda", ".usdc",
                   ".usdz", ".abc")
_LIBRARY_BLEND = ("objects", "materials", "node_groups", "worlds", "collections", "actions")
_LIBRARY_KINDS = ("object", "material", "node_group", "world", "collection", "action", "model",
                  "texture", "hdri")
# How many files a folder is looked through for at most.
_LIBRARY_LIMIT = 20000
_LIBRARY_SEEN = {}


def _library_home():
    return os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first")


def _library_folders():
    """The folders of the library: those added (kept in library.json), of
    BLENDER_AI_FIRST_LIBRARY, Blender's asset libraries."""
    import json
    folders = []
    try:
        with open(os.path.join(_library_home(), "library.json")) as f:
            folders += json.load(f).get("folders", [])
    except (OSError, ValueError):
        pass
    folders += [p for p in os.environ.get("BLENDER_AI_FIRST_LIBRARY", "").split(os.pathsep) if p]
    filepaths = bpy.context.preferences.filepaths
    folders += [lib.path for lib in getattr(filepaths, "asset_libraries", ()) if lib.path]
    out = []
    for folder in folders:
        full = os.path.abspath(os.path.expanduser(folder))
        if os.path.isdir(full) and full not in out:
            out.append(full)
    return out


def _library_blend(path):
    """[(kind, name)] of what a .blend file holds, without loading it."""
    found = []
    try:
        with bpy.data.libraries.load(path, link=False) as (source, _into):
            for kind in _LIBRARY_BLEND:
                found += [(kind[:-1], name) for name in getattr(source, kind)
                          if not name.startswith(".")]
    except (OSError, RuntimeError):
        return []
    return found


def _library_scan(folder):
    """[(kind, name, path)] of a folder and those below it; a file is read again only when it
    changed."""
    entries, count = [], 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        sets = {}
        for name in sorted(files):
            count += 1
            if count > _LIBRARY_LIMIT:
                return entries
            path = os.path.join(root, name)
            stem, ending = os.path.splitext(name)
            ending = ending.lower()
            if ending == ".blend":
                stamp = os.path.getmtime(path)
                if _LIBRARY_SEEN.get(path, (None,))[0] != stamp:
                    _LIBRARY_SEEN[path] = (stamp, _library_blend(path))
                entries += [(kind, item, path) for kind, item in _LIBRARY_SEEN[path][1]]
            elif ending in _LIBRARY_MODELS:
                entries.append(("model", stem, path))
            elif ending in _TEXSET_FILES:
                kind, _size = _texset_kind(name)
                if kind is None or kind.startswith("skip"):
                    if ending in (".hdr", ".exr"):
                        entries.append(("hdri", stem, path))
                    continue
                words, _pairs = _texset_words(name)
                # The start of the names of a set: the words before the map's own.
                start = stem[:max(1, len(stem) - len(words[-1]))].rstrip("_-. ") if words \
                    else stem
                sets.setdefault(start, set()).add(kind)
        for start, kinds in sets.items():
            if "color" in kinds and kinds & {"normal", "roughness", "bump"}:
                entries.append(("texture", start or os.path.basename(root),
                                os.path.join(root, start)))
    return entries


def _library_call(kind, name, path):
    """The call that brings an entry of the library in."""
    if kind == "model":
        return "load({!r})".format(path)
    if kind == "texture":
        return "texture_set(mat, {!r})".format(path)
    if kind == "hdri":
        return "hdri({!r})".format(path)
    if kind == "essential":
        return "essentials({!r}, target)".format(name)
    return "append({!r}, {!r}, {!r})".format(path, kind + "s", name)


def _library_words(text):
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", str(text))
    return [w.lower().rstrip("s") if len(w) > 3 else w.lower() for w in words]


def _library_score(query, kind, name, path, folder):
    """How well an entry fits the words: 0 when one word fits nothing."""
    import difflib
    named = _library_words(name)
    placed = _library_words(os.path.relpath(path, folder)) if folder else []
    total = 0.0
    for word in query:
        best = 0.0
        for weight, tokens in ((3.0, named), (1.0, placed), (2.0, _library_words(kind))):
            for token in tokens:
                if token == word:
                    best = max(best, 3 * weight)
                elif len(word) >= 3 and (token.startswith(word) or word.startswith(token) and
                                         len(token) >= 3):
                    best = max(best, 2 * weight)
                elif len(word) >= 4 and word[0] == token[0] and difflib.SequenceMatcher(
                        None, word, token).ratio() > 0.8:
                    # A slip of the keys, not another word: chair is no hair.
                    best = max(best, weight)
        if not best:
            return 0.0
        total += best
    return total


def library(text=None, add=None, kind=None, limit=10):
    """Search your files for words: text "oak chair"; kind object material node_group world
    collection action model texture hdri. Looked through: folders added (add=, kept),
    BLENDER_AI_FIRST_LIBRARY (several: os.pathsep between), Blender's asset libraries, the
    node groups Blender ships. No text: the folders and what they hold. Returns lines, each the
    call that brings a hit in: append(...), load(...), texture_set(...), hdri(...)."""
    import json
    if add is not None:
        full = os.path.abspath(os.path.expanduser(str(add)))
        if not os.path.isdir(full):
            raise FileNotFoundError("no folder {:s}".format(add))
        store = os.path.join(_library_home(), "library.json")
        try:
            with open(store) as f:
                kept = json.load(f)
        except (OSError, ValueError):
            kept = {}
        folders = [p for p in kept.get("folders", []) if p != full] + [full]
        os.makedirs(_library_home(), exist_ok=True)
        with open(store, "w") as f:
            json.dump({"folders": folders}, f, indent=1)
    if kind is not None and kind not in _LIBRARY_KINDS:
        raise ValueError("kind is one of {:s}, not {!r}".format(" ".join(_LIBRARY_KINDS), kind))
    folders = _library_folders()
    entries = [(k, n, p, folder) for folder in folders for k, n, p in _library_scan(folder)]
    entries += [("essential", name, path, None) for path, names in _shape_assets().items()
                for name in names]
    if text is None:
        lines = []
        for folder in folders:
            counts = {}
            for k, _n, _p, f in entries:
                if f == folder:
                    counts[k] = counts.get(k, 0) + 1
            lines.append("{:s}: {:s}".format(folder, ", ".join(
                "{:d} {:s}".format(n, k + "s") for k, n in sorted(counts.items())) or "empty"))
        shipped = sum(1 for e in entries if e[0] == "essential")
        lines.append("Blender's essentials: {:d} node groups".format(shipped))
        if not folders:
            lines.append("no folders yet: library(add=\"~/assets\") or "
                         "BLENDER_AI_FIRST_LIBRARY")
        return "\n".join(lines)
    query = _library_words(text)
    if not query:
        raise ValueError("search for words, not {!r}".format(text))
    hits = []
    for k, n, p, folder in entries:
        if kind is not None and k != kind and not (kind == "node_group" and k == "essential"):
            continue
        score = _library_score(query, "node group" if k == "essential" else k, n, p, folder)
        if score:
            hits.append((-score, len(n), k, n, p))
    hits.sort()
    lines = ["{:s}  # {:s} {:s}".format(_library_call(k, n, p), k.replace("_", " "), n)
             for _s, _l, k, n, p in hits[:limit]]
    if len(hits) > limit:
        lines.append("{:d} more: library({!r}, limit={:d})".format(len(hits) - limit, text,
                                                                   len(hits)))
    if not hits:
        lines.append("nothing for {!r} in {:d} folders{:s}".format(
            text, len(folders), "" if folders else ": library(add=\"~/assets\")"))
    return "\n".join(lines)


