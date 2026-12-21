"""kit_92_render.py (kit part, loaded with the other kit_*.py parts).

Helpers for the commands render, preview and scene.
"""

# -----------------------------------------------------------------------------
# For the commands render, preview and scene of client.py

def _cancelled():
    """True when the agent's client has gone or the step's time is up: a long loop stops early.
    server.py puts its own check in place of this one before each step; this one is for a kit
    that runs without it."""
    return False


# [frames, seconds, seconds of the first] of the frames _render_frames rendered last.
_RENDER_TIMES = []
# The renders and estimates of this machine, newest last (render --estimate learns from them):
# {"kind": "render" or "estimate-2", "key": [engine, width, height, samples], "seconds": of a
# frame, measured or estimated, "at": time}. The newest RENDER_LOG_KEEP stay.
RENDER_LOG = "renders.jsonl"
RENDER_LOG_KEEP = 200


def _render_key(scene):
    render = scene.render
    engine = render.engine.replace("BLENDER_", "").replace("_NEXT", "")
    samples = scene.cycles.samples if engine == "CYCLES" and hasattr(scene, "cycles") else \
        scene.eevee.taa_render_samples if engine == "EEVEE" else 0
    return [engine, render.resolution_x * render.resolution_percentage // 100,
            render.resolution_y * render.resolution_percentage // 100, samples]


def _render_log_path():
    return os.path.join(os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first"), RENDER_LOG)


def _render_log(kind, key, seconds):
    """Add a render (seconds a frame, measured) or an estimate (before the learning) to the
    log of this machine. Never a reason for a render to fail."""
    import json
    import time
    path = _render_log_path()
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()[-(RENDER_LOG_KEEP - 1):]
    except OSError:
        lines = []
    lines.append(json.dumps({"kind": kind, "key": key, "seconds": round(seconds, 4),
                             "at": round(time.time(), 1)}))
    try:
        with open(path + ".part", "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(path + ".part", path)
    except OSError:
        pass


def _render_learned(engine):
    """[factor, renders]: how far a render of the engine took against the estimate before it of
    the same settings (median of the last 10), 1.0 and 0 when there were none."""
    import json
    try:
        with open(_render_log_path(), encoding="utf-8") as fh:
            entries = [json.loads(line) for line in fh if line.strip()]
    except (OSError, ValueError):
        return [1.0, 0]
    estimates, ratios = {}, []
    for entry in entries:
        key = tuple(entry.get("key") or ())
        # "estimate" was the quarter times 16, many times too long for EEVEE: not learned from.
        if entry.get("kind") == "estimate-2":
            estimates[key] = entry
        elif entry.get("kind") == "render" and key in estimates and key[:1] == (engine,):
            # An estimate of the same settings in the 6 hours before.
            before = estimates[key]
            if entry["at"] - before["at"] < 6 * 3600 and before["seconds"] > 0:
                ratios.append(entry["seconds"] / before["seconds"])
    ratios = sorted(ratios[-10:])
    if not ratios:
        return [1.0, 0]
    return [ratios[len(ratios) // 2], len(ratios)]


def _render_frames(frames, path, budget=None):
    """Render the frames as the PNG files path(frame). The current frame and the output path of
    the scene are put back afterwards. `budget`: seconds; once the frames after the first say
    that all would take longer (or half of it is spent), it stops after the frame it rendered.
    Returns how many it rendered."""
    import time
    scene = bpy.context.scene
    frame_before = scene.frame_current
    began = time.monotonic()
    _RENDER_TIMES.clear()
    try:
        hulls = _hulls_hidden(scene) if scene.render.engine == 'BLENDER_WORKBENCH' else []
        # Cycles keeps what stays the same from frame to frame (the BVH, the shaders, the
        # textures) instead of building it again for each: the same pixels, a frame of a
        # turntable 40 % faster. Put back afterwards, which frees that memory again.
        keep = [(scene.render, "use_persistent_data", True)] if len(frames) > 1 else []
        with _changed([(scene.render, "filepath", scene.render.filepath)] + hulls + keep), \
                _png(scene.render.image_settings):
            for done, frame in enumerate(frames):
                if _cancelled():
                    raise RuntimeError("cancelled after {:d} of {:d} frames".format(
                        done, len(frames)))
                aif_render_frame(frame, path(frame))
                progress(done + 1, len(frames), "frames")
                spent = time.monotonic() - began
                if not done:
                    # Shaders, the scene's data: the first frame is slower than the rest.
                    first = spent
                _RENDER_TIMES[:] = [done + 1, spent, first]
                left = len(frames) - done - 1
                if budget and left and (
                        spent > budget / 2 or
                        done and spent + left * (spent - first) / done > budget):
                    return done + 1
    finally:
        scene.frame_set(frame_before)
    return len(frames)


# What render wrote into a folder of frames, for check and the next render: {"draft": [the
# frames rendered as drafts], "draft_size": [width, height], "prints": {frame: fingerprint}}
# (render --changed, _frame_print).
RENDER_RECORD = ".aif-render.json"


def _preview_denoise(scene):
    """(owner, name, value) that denoise a picture to look at (look, critique, a draft) the fast
    way, for a while: BALANCED, the guiding passes cleaned FAST. A third of the time of HIGH and
    ACCURATE, the same picture at that size. A choice of less (NONE, FAST) stays."""
    cycles = getattr(scene, "cycles", None)
    if cycles is None or scene.render.engine != 'CYCLES' or not cycles.use_denoising:
        return []
    changes = []
    if cycles.denoising_prefilter == 'ACCURATE':
        changes.append((cycles, "denoising_prefilter", 'FAST'))
    if getattr(cycles, "denoising_quality", None) == 'HIGH':
        changes.append((cycles, "denoising_quality", 'BALANCED'))
    return changes


def _preview_samples(scene):
    """(owner, name, value) for a look of a denoised Cycles scene: half the samples, 8 at
    least. The denoiser hides the difference at a look's size: PSNR 48-50 dB to all samples
    (turntable, product, night recipes, 0.01 % of pixels more than 0.1 apart), a look 20 to 47 %
    faster."""
    cycles = getattr(scene, "cycles", None)
    if cycles is None or scene.render.engine != 'CYCLES' or not cycles.use_denoising or \
            cycles.samples <= 8:
        return []
    return [(cycles, "samples", max(8, cycles.samples // 2))]


def _draft_changes(scene):
    """(owner, name, value) that make a render of the scene a draft, for a while: half its size
    (even, for a video), samples at most _DRAFT_SAMPLES, subdivision at most 1."""
    render = scene.render
    width = render.resolution_x * render.resolution_percentage // 100
    height = render.resolution_y * render.resolution_percentage // 100
    changes = [(render, "resolution_x", max(2, 2 * math.ceil(width / 4))),
               (render, "resolution_y", max(2, 2 * math.ceil(height / 4))),
               (render, "resolution_percentage", 100),
               (scene.eevee, "taa_render_samples",
                min(scene.eevee.taa_render_samples, _DRAFT_SAMPLES["EEVEE"])),
               (render, "use_simplify", True),
               (render, "simplify_subdivision_render", min(
                   render.simplify_subdivision_render if render.use_simplify else 6,
                   _DRAFT_SUBDIVISION))]
    if hasattr(scene, "cycles"):
        changes.append((scene.cycles, "samples", min(scene.cycles.samples,
                                                     _DRAFT_SAMPLES["CYCLES"])))
    return changes + _preview_denoise(scene)


PRINTS_KEEP = 100


def _prints_path(directory):
    """Where the fingerprints of the frames in directory are kept: in the session folder, so
    that the folder holds only what render made there (it is often delivered as it is)."""
    import hashlib
    key = hashlib.sha1(os.path.realpath(directory).encode("utf-8")).hexdigest()[:16]
    return os.path.join(os.path.dirname(_render_log_path()), "prints", key + ".json")


def _read_json(path):
    import json
    try:
        with open(path, encoding="utf-8") as fh:
            found = json.load(fh)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _render_record(directory):
    record = _read_json(os.path.join(directory, RENDER_RECORD))
    record.pop("prints", None)
    prints = _read_json(_prints_path(directory))
    if prints:
        record["prints"] = prints
    return record


def _write_json(path, data):
    import json
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(path + ".part", path)


def _render_record_frames(directory, frames, draft, prints=None):
    """Note in the folder's record which frames are drafts now: `frames` were rendered (or go
    to a job) as drafts or not; and their fingerprints (render --changed), None where none was
    taken: a later render --changed renders those again (kept in the session folder,
    _prints_path)."""
    record = _render_record(directory)
    known = record.get("prints") or {}
    for frame in frames:
        known.pop(str(frame), None)
        if prints and prints.get(frame):
            known[str(frame)] = prints[frame]
    record.pop("prints", None)
    keep = _prints_path(directory)
    with contextlib.suppress(OSError):
        if known:
            folder = os.path.dirname(keep)
            os.makedirs(folder, exist_ok=True)
            if not os.path.exists(keep):
                # Of folders rendered to, the newest PRINTS_KEEP keep their prints.
                old = sorted(os.listdir(folder), key=lambda name: os.path.getmtime(
                    os.path.join(folder, name)))
                for name in old[:max(0, len(old) + 1 - PRINTS_KEEP)]:
                    os.remove(os.path.join(folder, name))
            _write_json(keep, known)
        elif os.path.exists(keep):
            os.remove(keep)
    drafts = set(record.get("draft") or []) - set(frames)
    if draft:
        drafts |= set(frames)
        render = bpy.context.scene.render
        record["draft_size"] = [render.resolution_x * render.resolution_percentage // 100,
                                render.resolution_y * render.resolution_percentage // 100]
    record["draft"] = sorted(drafts)
    if not drafts:
        record.pop("draft_size", None)
    path = os.path.join(directory, RENDER_RECORD)
    if not record.get("draft") and set(record) <= {"draft"}:
        with contextlib.suppress(OSError):
            os.remove(path)
        return
    _write_json(path, record)


def _rna_values(struct, depth=1):
    """[(name, value)] of the properties of a struct of Blender, those of the structs it holds
    `depth` deep; an ID by its name. Collections are left out."""
    values = []
    for prop in struct.bl_rna.properties:
        name = prop.identifier
        # Not what Blender is removing: it warns, and a later version has it no more.
        if name == "rna_type" or prop.type == 'COLLECTION' or \
                getattr(prop, "is_deprecated", False):
            continue
        try:
            value = getattr(struct, name)
        except Exception:
            continue
        if isinstance(value, bpy.types.ID):
            value = value.name_full
        elif isinstance(value, bpy.types.bpy_struct):
            if not depth:
                continue
            value = _rna_values(value, depth - 1)
        elif hasattr(value, "__len__") and not isinstance(value, str):
            value = tuple(tuple(item) if hasattr(item, "__len__") else item for item in value)
        values.append((name, value))
    return values


def _used_tree(owner):
    """The node tree a material or world renders with, None if it has none in use. Not
    use_nodes in Blender 5: it warns there, the tree is always used."""
    if bpy.app.version < (5, 0, 0) and not owner.use_nodes:
        return None
    return owner.node_tree


def _tree_print(tree, seen):
    """What a node tree computes: its nodes with their settings and input values, its links,
    the files of its pictures (by size and time), node groups inside; `seen` against loops."""
    if tree is None or tree.name_full in seen:
        return None
    seen.add(tree.name_full)
    nodes = []
    for node in tree.nodes:
        inputs = [(socket.identifier, tuple(socket.default_value)
                   if hasattr(socket.default_value, "__len__") else socket.default_value)
                  for socket in node.inputs if hasattr(socket, "default_value")]
        image = getattr(node, "image", None)
        picture = None
        if image is not None:
            path = bpy.path.abspath(image.filepath, library=image.library)
            try:
                found = os.stat(path)
                picture = (path, found.st_size, found.st_mtime_ns)
            except OSError:
                picture = (path, image.packed_file is not None, tuple(image.size))
        nodes.append((node.bl_idname, node.name, _rna_values(node, 0), inputs, picture,
                      _tree_print(getattr(node, "node_tree", None), seen)))
    links = sorted((link.from_node.name, link.from_socket.identifier, link.to_node.name,
                    link.to_socket.identifier, link.is_muted) for link in tree.links)
    return (nodes, links)


def _compositor_print(scene, seen):
    """The compositor: since Blender 5.3 effects with a node group each, before one tree."""
    effects = getattr(scene, "compositor_effects", None)
    if effects is not None:
        return [(effect.name, effect.enable_for_render, _tree_print(effect.node_group, seen))
                for effect in effects]
    return _tree_print(getattr(scene, "compositing_node_group", None) or
                       getattr(scene, "node_tree", None), seen)


# The value of an attribute by its type: (the name foreach_get reads, numbers in one).
# (the name foreach_get reads, numbers in one, their type): Blender 4.2 takes only a buffer of
# the attribute's own type.
_ATTRIBUTE_VALUES = {"FLOAT": ("value", 1, "f4"), "INT": ("value", 1, "i4"),
                     "BOOLEAN": ("value", 1, "?"), "INT8": ("value", 1, "i1"),
                     "FLOAT2": ("vector", 2, "f4"), "INT32_2D": ("value", 2, "i4"),
                     "FLOAT_VECTOR": ("vector", 3, "f4"), "FLOAT_COLOR": ("color", 4, "f4"),
                     "BYTE_COLOR": ("color", 4, "f4"), "QUATERNION": ("value", 4, "f4"),
                     "FLOAT4X4": ("value", 16, "f4")}


def _attributes_print(data):
    """The attributes of a mesh as bytes: name, domain, type and values (positions too)."""
    import numpy as np
    parts = []
    for attribute in data.attributes:
        if attribute.name.startswith("."):
            # Blender's own: what is selected, and the corners and edges (in the print as such).
            continue
        parts.append(repr((attribute.name, attribute.domain, attribute.data_type)).encode())
        key, size, kind = _ATTRIBUTE_VALUES.get(attribute.data_type, (None, 0, None))
        if key is None:
            parts.append(b"?")
            continue
        values = np.empty(len(attribute.data) * size, dtype=kind)
        try:
            attribute.data.foreach_get(key, values)
        except (TypeError, RuntimeError, AttributeError):
            # One by one: slower, the same values.
            values = repr([tuple(v) if hasattr(v, "__len__") else v for v in (
                getattr(item, key, None) for item in attribute.data)]).encode()
        parts.append(values if isinstance(values, bytes) else values.tobytes())
    return b"".join(parts)


# Objects whose look _frame_print knows in full: their geometry, place and data. Hair, curves,
# volumes, point clouds and particles it does not: render renders every frame of such a scene.
_PRINTED_TYPES = ('MESH', 'LIGHT', 'CAMERA', 'EMPTY')


def _print_complete(scene):
    """True where _frame_print sees all that changes the picture: only objects of
    _PRINTED_TYPES render, no particle systems, no picture made or painted in Blender (its
    pixels are not in the print, a file's time and size are)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for instance in depsgraph.object_instances:
        ob = instance.object
        if ob.original.hide_render:
            continue
        if ob.type not in _PRINTED_TYPES or getattr(ob, "particle_systems", None):
            return False
    for image in bpy.data.images:
        if image.users and image.type != 'RENDER_RESULT' and (
                image.source == 'GENERATED' or image.packed_file is not None or image.is_dirty):
            return False
    return True


def _frame_print(scene, frame):
    """A fingerprint of what the scene shows in the frame: the render settings, the world and
    the compositor, and of each object that renders: its place, its evaluated geometry (points,
    faces, UVs), its materials, the data of lights and cameras. Equal: the frame looks the same."""
    import hashlib
    import numpy as np
    scene.frame_set(frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    seen = set()
    parts = [_rna_values(scene.render), _rna_values(scene.eevee, 0),
             _rna_values(scene.cycles, 0) if hasattr(scene, "cycles") else None,
             _rna_values(scene.view_settings), _rna_values(scene.display, 2),
             scene.camera.name_full if scene.camera else None,
             _tree_print(scene.world.node_tree if scene.world else None, seen),
             _rna_values(scene.world, 0) if scene.world else None,
             _compositor_print(scene, seen)]
    # The view layers: a material that overrides all (material_override), samples, passes.
    for layer in scene.view_layers:
        override = layer.material_override
        parts.append((_rna_values(layer, 0), override and (
            _rna_values(override, 0), _tree_print(_used_tree(override), seen))))
    digest = hashlib.sha1(repr(parts).encode("utf-8"))
    materials, meshes = {}, set()
    for instance in depsgraph.object_instances:
        ob = instance.object
        if ob.original.hide_render:
            continue
        matrix = np.array(instance.matrix_world, dtype=np.float64).round(6)
        digest.update(repr((ob.name_full, ob.type, tuple(ob.color))).encode("utf-8"))
        digest.update(matrix.tobytes())
        data = ob.data
        if ob.type == 'MESH':
            points = np.empty(len(data.vertices) * 3, dtype=np.float32)
            data.vertices.foreach_get("co", points)
            digest.update(points.tobytes())
            corners = np.empty(len(data.loops), dtype=np.int32)
            data.loops.foreach_get("vertex_index", corners)
            digest.update(corners.tobytes())
            # Every attribute: UVs, smooth or sharp faces, material of each face, colors. Of
            # the mesh as it is set too: a change that tagged nothing for an update (foreach_set
            # in Blender 4.x) is not in the evaluated one yet, a render sees it.
            digest.update(_attributes_print(data))
            base = ob.original.data
            if base is not None and base.name_full not in meshes:
                meshes.add(base.name_full)
                digest.update(_attributes_print(base))
        elif ob.type in ('LIGHT', 'CAMERA') or data is not None:
            digest.update(repr(_rna_values(data, 0)).encode("utf-8"))
        for slot in ob.material_slots:
            material = slot.material
            if material is None:
                continue
            if material.name_full not in materials:
                materials[material.name_full] = repr((
                    _rna_values(material, 0),
                    _tree_print(_used_tree(material), seen)))
            digest.update(materials[material.name_full].encode("utf-8"))
    return digest.hexdigest()[:16]


def aif_render(directory, start=None, end=None, every=1, missing=False, budget=None,
               draft=False, changed=False):
    """Render the frames start to end (those of the scene by default) as DIR/0001.png and so on.
    `every`: every Nth frame only. `missing`: only those that have no file yet. `draft`: at half
    the size, fewer samples (_draft_changes), the scene stays as it is. `changed`: only those
    whose fingerprint (_frame_print) differs from that of their file; "auto": so where the
    print sees all of the scene (_print_complete), else all. Returns how many frames
    were rendered; with a `budget` (seconds, _render_frames) [rendered, of how many]; with
    `changed` [rendered, of how many, kept as they were]."""
    scene = bpy.context.scene
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end

    def path(frame):
        return os.path.join(directory, "{:04d}.png".format(frame))
    frames = [frame for frame in range(start, end + 1, every)
              if not (missing and os.path.exists(path(frame)))]
    asked = changed
    # A draft is a preview: on a software GPU Cycles draws it in place of EEVEE (_slow_preview),
    # 4 times faster.
    with _changed(_draft_changes(scene) if draft else []), \
            (_previewing() if draft else contextlib.nullcontext()):
        prints, kept = {}, 0
        if changed == "auto":
            # Unless the scene has what the print does not see: then all frames again.
            changed = _print_complete(scene)
        if changed:
            before = _render_record(directory).get("prints") or {}
            now = scene.frame_current
            try:
                prints = {frame: _frame_print(scene, frame) for frame in frames}
            finally:
                scene.frame_set(now)
            wanted = [frame for frame in frames if not (
                os.path.exists(path(frame)) and before.get(str(frame)) == prints[frame])]
            kept, frames = len(frames) - len(wanted), wanted
        try:
            done = _render_frames(frames, path, budget)
        finally:
            # Also those of a render that stopped: the files there are what they are.
            made = [frame for frame in frames if os.path.exists(path(frame))]
            _render_record_frames(directory, made, draft,
                                  {frame: prints.get(frame) for frame in made})
        if _RENDER_TIMES:
            count, seconds, first = _RENDER_TIMES
            # The frames after the first: the first also loads shaders and the scene's data.
            _render_log("render", _render_key(scene),
                        (seconds - first) / (count - 1) if count > 1 else seconds)
    if asked:
        # The last: whether the prints were used (asked "auto": only where they see all).
        return [done, len(frames), kept, bool(changed)]
    return [done, len(frames)] if budget else done


def aif_detach(directory, blend, start=None, end=None, every=1, missing=False, draft=False,
               changed=False):
    """For render --detach: the scene as it is now saved to blend (a copy, the open file stays),
    as a draft with `draft`, and the frames to render, with `changed` those that changed
    (aif_render). Returns the list of frames."""
    scene = bpy.context.scene
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end

    def path(frame):
        return os.path.join(directory, "{:04d}.png".format(frame))
    frames = [frame for frame in range(start, end + 1, every)
              if not (missing and os.path.exists(path(frame)))]
    with _changed(_draft_changes(scene) if draft else []):
        prints = {}
        if changed == "auto":
            changed = _print_complete(scene)
        if changed:
            before = _render_record(directory).get("prints") or {}
            now = scene.frame_current
            try:
                prints = {frame: _frame_print(scene, frame) for frame in frames}
            finally:
                scene.frame_set(now)
            frames = [frame for frame in frames if not (
                os.path.exists(path(frame)) and before.get(str(frame)) == prints[frame])]
        if frames:
            bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
        _render_record_frames(directory, frames, draft, prints)
    return frames


def aif_preview(path, count=8, columns=4, width=240):
    """`count` frames from the first to the last, each `width` wide, in one picture. Rendered
    fast as by look --fast, the animation itself is not rendered. Returns [width, height]."""
    import tempfile
    scene = bpy.context.scene
    render = scene.render
    first, last = scene.frame_start, scene.frame_end
    count = max(1, min(count, last - first + 1))
    frames = sorted({round(first + i * (last - first) / max(1, count - 1)) for i in range(count)})
    changes = [(render, "resolution_percentage", max(
        1, min(100, math.ceil(100 * width / render.resolution_x))))]
    with tempfile.TemporaryDirectory() as directory:
        with _changed(changes + _fast_settings(scene)):
            # Named like the frames of `render`, which is what aif_sheet() takes.
            _render_frames(frames, lambda frame: os.path.join(
                directory, "{:04d}.png".format(frame)))
        return aif_sheet(directory, path, len(frames), min(columns, len(frames)), width)


def _key_range(*owners):
    """(first, last) frame of the keys of the owners, None when none of them is animated."""
    frames = []
    for owner in owners:
        for curve in _fcurves(owner) if hasattr(owner, "animation_data") else ():
            frames.extend(curve.range())
    return (min(frames), max(frames)) if frames else None


# The kinds of data `gc` counts.
_GC_KINDS = ("objects", "meshes", "curves", "materials", "textures", "images", "node_groups",
             "actions", "worlds", "lights", "cameras", "armatures", "collections", "fonts",
             "sounds", "movieclips", "particles", "grease_pencils", "pointclouds", "volumes",
             "brushes", "palettes")


def aif_gc():
    """Remove the data nothing uses (no user, no fake user), then Python's garbage. Returns one
    line: what went, by kind."""
    import gc
    kinds = [kind for kind in _GC_KINDS if hasattr(bpy.data, kind)]
    before = {kind: len(getattr(bpy.data, kind)) for kind in kinds}
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    gc.collect()
    gone = ["{:d} {:s}".format(before[kind] - len(getattr(bpy.data, kind)),
                               kind.replace("_", " "))
            for kind in kinds if before[kind] > len(getattr(bpy.data, kind))]
    return "removed " + ", ".join(gone) if gone else "nothing unused"


def aif_vars(namespace):
    """The variables of the agent in `namespace` (the run code's globals): name, kind and value
    in short, one per line; data of Blender by its path, "removed" where it is gone. Not bpy,
    the modules of the start and the helpers (also not those the agent assigned to)."""
    import types
    helpers = namespace.get("_aif") if isinstance(namespace.get("_aif"), dict) else {}
    paths = helpers["_safe_paths"](namespace) if "_safe_paths" in helpers else {}
    lines = []
    for name in sorted(namespace, key=str.lower):
        value = namespace[name]
        if (name.startswith("_") or name in ("bpy", "result") or
                isinstance(value, types.ModuleType) or
                (name in helpers and helpers[name] is value)):
            continue
        if name in paths:
            text = paths[name]
            if isinstance(text, list):
                shown = "[" + ", ".join(_vars_item(item, t) for item, t in zip(value, text))
                text = (shown[:110] + "...") if len(shown) > 110 else shown + "]"
            else:
                text = _vars_item(value, text)
                if text == "removed":
                    text = "removed: run it again or set it anew"
        elif callable(value) and not isinstance(value, type):
            text = "function" if isinstance(value, types.FunctionType) else type(value).__name__
        else:
            try:
                text = repr(value)
            except Exception as ex:  # noqa: BLE001 - a repr of the agent's own class
                text = "<repr failed: {:s}>".format(type(ex).__name__)
            if len(text) > 110:
                text = text[:107] + "..."
        if name in helpers and not name.startswith("_"):
            text += "  (hides the helper; back: {:s} = _aif[{!r}])".format(name, name)
        lines.append("{:s} = {:s}".format(name, text.replace("\n", " ")))
    if not lines:
        return "no variables of yours (bpy, math, random, Vector and the helpers are there)"
    return "\n".join(lines[:60] + (["... {:d} more".format(len(lines) - 60)]
                                   if len(lines) > 60 else []))


def _vars_item(value, text):
    """How vars shows one value: _safe_paths' text for data of Blender ("" or an invalid
    struct: removed), else its repr in short."""
    if text is not None and isinstance(value, (bpy.types.bpy_struct, bpy.types.bpy_prop_collection)):
        return "removed" if not text or text.endswith(" invalid>") else text
    try:
        text = repr(value)
    except Exception as ex:  # noqa: BLE001 - a repr of the agent's own class
        text = "<repr failed: {:s}>".format(type(ex).__name__)
    return text if len(text) <= 60 else text[:57] + "..."


def _scene_print():
    """The numbers of the scene that scene --diff compares: per object its kind, place, turn
    and size in the world (rounded: mm, 0.1 degree), materials, modifiers, hidden, parent;
    the scene's frames, rate, engine, size and camera. JSON-ready."""
    scene = bpy.context.scene
    objects = {}
    for ob in scene.objects:
        world = ob.matrix_world
        loc, rot, scale = world.decompose()
        euler = rot.to_euler()
        objects[ob.name] = {
            "kind": ob.type,
            "loc": [round(v, 3) for v in loc],
            "rot": [round(math.degrees(v), 1) + 0.0 for v in euler],
            "scale": [round(v, 3) for v in scale],
            "mats": [slot.material.name if slot.material else "" for slot in
                     getattr(ob, "material_slots", ())],
            "mods": [mod.type for mod in getattr(ob, "modifiers", ())],
            "hidden": bool(ob.hide_render),
            "parent": ob.parent.name if ob.parent else "",
        }
        if ob.type == 'MESH':
            objects[ob.name]["faces"] = len(ob.data.polygons)
        elif ob.type == 'LIGHT':
            objects[ob.name]["energy"] = round(ob.data.energy, 2) + 0.0
            objects[ob.name]["color"] = _hex(ob.data.color)
    materials = {}
    for mat in bpy.data.materials:
        if mat.users and not getattr(mat, "is_grease_pencil", False):
            materials[mat.name] = _material_print(mat)
    render = scene.render
    return {"objects": objects, "materials": materials, "scene": {
        "frames": [scene.frame_start, scene.frame_end],
        "fps": round(render.fps / render.fps_base, 3),
        "engine": render.engine,
        "size": [render.resolution_x * render.resolution_percentage // 100,
                 render.resolution_y * render.resolution_percentage // 100],
        "camera": scene.camera.name if scene.camera else ""}}


def _hex(color):
    """#rrggbb of a linear color, as the helpers take it."""
    def code(c):
        c = max(0.0, min(1.0, c))
        c = c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return int(round(c * 255))
    return "#{:02x}{:02x}{:02x}".format(*(code(c) for c in tuple(color)[:3]))


def _material_print(mat):
    """The numbers of a material that one reads in a diff: its Principled BSDF's color,
    roughness, metallic, emission strength, alpha; else its viewport color."""
    # Blender 5 always uses the nodes (use_nodes is going away), 4.x only when it is on.
    tree = mat.node_tree if bpy.app.version >= (5, 0, 0) or mat.use_nodes else None
    node = next((n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if tree else None
    if node is None:
        return {"color": _hex(mat.diffuse_color)}

    def value(name, digits=2):
        socket = node.inputs.get(name)
        if socket is None:
            return None
        return round(float(socket.default_value), digits) + 0.0
    found = {"color": _hex(node.inputs["Base Color"].default_value),
             "linked": sorted(i.name for i in node.inputs if i.is_linked)}
    for key, name in (("roughness", "Roughness"), ("metallic", "Metallic"),
                      ("alpha", "Alpha"), ("emission", "Emission Strength")):
        number = value(name)
        if number is not None:
            found[key] = number
    return found


def aif_scene_text(path):
    """scene --text FILE: the scene's numbers as text for git, a line for the scene, one for
    each material and each object, sorted by name: a change is a changed line in a diff, and
    scene --diff FILE reads it back. Returns one line."""
    import json
    numbers = _scene_print()
    # The name first, then the numbers in a fixed order: the same scene, the same text.
    lines = [json.dumps({"format": "blender-ai-first scene 1", "scene": numbers["scene"]},
                        sort_keys=True)]
    lines += [json.dumps(dict([("material", name)] + sorted(values.items())))
              for name, values in sorted(numbers["materials"].items())]
    lines += [json.dumps(dict([("object", name)] + sorted(values.items())))
              for name, values in sorted(numbers["objects"].items())]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return "{:d} objects, {:d} materials: a line each".format(
        len(numbers["objects"]), len(numbers["materials"]))


def _scene_print_load(path):
    """The numbers in a checkpoint's .json or in a file of scene --text."""
    import json
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        return json.loads(text)
    except ValueError:
        pass
    numbers = {"objects": {}, "materials": {}, "scene": {}}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            raise ValueError("{:s} line {:d}: not a line of scene --text".format(
                os.path.basename(path), number)) from None
        if "scene" in item:
            numbers["scene"] = item["scene"]
        elif "object" in item:
            numbers["objects"][item.pop("object")] = item
        elif "material" in item:
            numbers["materials"][item.pop("material")] = item
    return numbers


def aif_scene_print_save(path):
    """checkpoint NAME: the scene's numbers beside its .blend, for scene --diff NAME."""
    import json
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(_scene_print(), fh)
    return True


def _diff_value(value):
    if isinstance(value, list):
        return ",".join(_num(v) if isinstance(v, (int, float)) else (v or "none")
                        for v in value) or "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return _num(value)
    return value or "none"


_DIFF_WORDS = {"loc": "at", "rot": "rot", "scale": "scale", "mats": "materials",
               "faces": "faces", "energy": "energy", "color": "color",
               "mods": "modifiers", "hidden": "hidden", "parent": "parent", "kind": "kind",
               "frames": "frames", "fps": "fps", "engine": "engine", "size": "size",
               "camera": "camera"}


def aif_scene_diff(path, name, limit=25, is_file=False):
    """scene --diff NAME: what changed since checkpoint NAME, from the numbers kept with it.
    Lines: + added (kind, where), - removed, ~ changed with old -> new; the scene's settings.
    Returns the text."""
    then = _scene_print_load(path)
    now = _scene_print()
    old, new = then["objects"], now["objects"]
    lines = []
    # Materials: those kept in the file (a checkpoint of an older version has none).
    for key, value in sorted(then.get("materials", {}).items()):
        mine = now["materials"].get(key)
        if mine is None:
            lines.append("- material {:s}".format(key))
            continue
        parts = ["{:s} {:s} -> {:s}".format(k, _diff_value(v), _diff_value(mine.get(k)))
                 for k, v in value.items() if mine.get(k) != v]
        if parts:
            lines.append("~ material {:s}: {:s}".format(key, "; ".join(parts)))
    if "materials" in then:
        lines += ["+ material {:s} {:s}".format(key, now["materials"][key]["color"])
                  for key in sorted(now["materials"]) if key not in then["materials"]]
    for key, value in then["scene"].items():
        if now["scene"].get(key) != value:
            lines.append("~ scene: {:s} {:s} -> {:s}".format(
                _DIFF_WORDS.get(key, key), _diff_value(value),
                _diff_value(now["scene"].get(key))))
    added = [n for n in new if n not in old]
    removed = [n for n in old if n not in new]
    changed = []
    for n in new:
        if n not in old:
            continue
        parts = ["{:s} {:s} -> {:s}".format(_DIFF_WORDS.get(key, key), _diff_value(value),
                                             _diff_value(new[n].get(key)))
                 for key, value in old[n].items() if new[n].get(key) != value]
        if parts:
            changed.append("~ {:s}: {:s}".format(n, "; ".join(parts)))
    rows = ["+ {:s} ({:s}) at {:s}".format(n, new[n]["kind"].lower(),
                                            _diff_value(new[n]["loc"])) for n in added]
    rows += ["- {:s} ({:s})".format(n, old[n]["kind"].lower()) for n in removed] + changed
    if len(rows) > limit:
        rows = rows[:limit] + ["... {:d} more".format(len(rows) - limit)]
    lines += rows
    what = name if is_file else "checkpoint " + name
    if not lines:
        return "the same as {:s}".format(what)
    head = "since {:s}: {:d} added, {:d} removed, {:d} changed".format(
        what, len(added), len(removed), len(changed))
    return "\n".join([head] + lines)


def aif_summary(limit=25):
    """The scene in a few short lines: frames and render settings once, then a line per name,
    with the frames of the first and the last key of what is animated. At the current frame."""
    scene = bpy.context.scene
    render = scene.render
    # Where animated objects are at this frame, not where the last key put them.
    scene.frame_set(scene.frame_current)
    size = "{:d}x{:d}".format(render.resolution_x, render.resolution_y)
    if render.resolution_percentage != 100:
        size += " at {:d}%".format(render.resolution_percentage)
    lines = ["frames {:d}-{:d} at {:s} fps, now {:d}; render {:s} {:s}; camera {:s}".format(
        scene.frame_start, scene.frame_end, _num(render.fps / render.fps_base),
        scene.frame_current, size, render.engine.replace("BLENDER_", "").lower(),
        scene.camera.name if scene.camera else "NONE")]
    # Objects that share a name up to the number are listed once.
    groups = {}
    for ob in scene.objects:
        groups.setdefault(ob.name.split(".")[0], []).append(ob)
    for name, obs in list(groups.items())[:limit]:
        ob = obs[0]
        # In the world: the location of a child is relative to its parent.
        text = "{:s} {:s} at {:s}".format(name, ob.type.lower(), _vec(ob.matrix_world.translation))
        if len(obs) > 1:
            text = "{:s} x{:d}, first {:s}".format(name, len(obs), text[len(name) + 1:])
        keys = _key_range(ob, ob.data)
        if keys:
            text += " animated " + _num(keys[0]) + (
                "" if keys[1] == keys[0] else "-" + _num(keys[1]))
        if ob.hide_render:
            text += " hidden"
        lines.append(text)
    if len(groups) > limit:
        lines.append("... and {:d} more names".format(len(groups) - limit))
    return "\n".join(lines) if groups else lines[0] + "\nno objects"


