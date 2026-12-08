# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# For the commands render, preview and scene of client.py

def _cancelled():
    """True when the agent's client has gone or the step's time is up: a long loop stops early.
    server.py puts its own check in place of this one before each step; this one is for a kit
    that runs without it."""
    return False


# [frames, seconds, seconds of the first] of the frames _render_frames rendered last.
_RENDER_TIMES = []
# The renders and estimates of this machine, newest last (render --estimate learns from them):
# {"kind": "render" or "estimate", "key": [engine, width, height, samples], "seconds": of a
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
        if entry.get("kind") == "estimate":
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
        with _changed([(scene.render, "filepath", scene.render.filepath)] + hulls), \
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
    return changes


def _render_record(directory):
    import json
    try:
        with open(os.path.join(directory, RENDER_RECORD), encoding="utf-8") as fh:
            record = json.load(fh)
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def _render_record_frames(directory, frames, draft, prints=None):
    """Note in the folder's record which frames are drafts now: `frames` were rendered (or go
    to a job) as drafts or not; and their fingerprints (render --changed), None where none was
    taken: a later render --changed renders those again."""
    import json
    record = _render_record(directory)
    known = record.get("prints") or {}
    for frame in frames:
        known.pop(str(frame), None)
        if prints and prints.get(frame):
            known[str(frame)] = prints[frame]
    record["prints"] = known
    if not known:
        record.pop("prints")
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
    if not record.get("draft") and set(record) <= {"draft", "prints"} and not known:
        with contextlib.suppress(OSError):
            os.remove(path)
        return
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(record, fh)
    os.replace(path + ".part", path)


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
    digest = hashlib.sha1(repr(parts).encode("utf-8"))
    materials = {}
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
            layer = data.uv_layers.active
            if layer is not None:
                uvs = np.empty(len(layer.data) * 2, dtype=np.float32)
                layer.data.foreach_get("uv", uvs)
                digest.update(uvs.tobytes())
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
    whose fingerprint (_frame_print) differs from that of their file. Returns how many frames
    were rendered; with a `budget` (seconds, _render_frames) [rendered, of how many]; with
    `changed` [rendered, of how many, kept as they were]."""
    scene = bpy.context.scene
    start = scene.frame_start if start is None else start
    end = scene.frame_end if end is None else end

    def path(frame):
        return os.path.join(directory, "{:04d}.png".format(frame))
    frames = [frame for frame in range(start, end + 1, every)
              if not (missing and os.path.exists(path(frame)))]
    with _changed(_draft_changes(scene) if draft else []):
        prints, kept = {}, 0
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
    if changed:
        return [done, len(frames), kept]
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
