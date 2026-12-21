# Wave 46 (ideas 231 to 240): agent loop. Ideas 232, 233, 235, 236, 238, 239 and 240
# also have commands in extensions/ideas.py.
import os

REFERENCE = """\
  spatial(obj=None, relation=None, other=None)   idea 231: semantic space relations (left, right, above, below, in front, behind)
  annotate_look(path, width=320, grid=4)   idea 232: fast look with a thirds grid and center cross
  look_diff_prev(path, width=320, prev_path=None)   idea 233: look against the previous look, diff picture
  scene_lock(role="lighting", unlock=False)   idea 234: lock the lighting, props or cam objects
  auto_fix(max_iter=3)   idea 235: repair camera, lights, negative scale, empty materials
  note(text=None, clear=False) / notes()   idea 237: notes kept in the scene
"""


def _idea_rel(a, b, relation):
    """World-axis relation of object a to object b by their bounding boxes."""
    text = str(relation).strip().lower()
    x0, y0, z0, x1, y1, z1 = _ideas_bbox(a)
    u0, v0, w0, u1, v1, w1 = _ideas_bbox(b)
    eps = 1e-3
    if text in ("left", "left of", "left_of"):
        return x1 <= u0 + eps
    if text in ("right", "right of", "right_of"):
        return x0 >= u1 - eps
    if text in ("above", "over", "on top of", "on_top_of"):
        return z0 >= w1 - eps
    if text in ("below", "under", "beneath"):
        return z1 <= w0 + eps
    # The default front view looks along +Y: smaller y is nearer to the camera.
    if text in ("in front", "in front of", "in_front_of", "front"):
        return y1 <= v0 + eps
    if text in ("behind", "back"):
        return y0 >= v1 - eps
    if text in ("overlapping", "overlap"):
        return (x0 < u1 - eps and u0 < x1 - eps and y0 < v1 - eps and v0 < y1 - eps
                and z0 < w1 - eps and w0 < z1 - eps)
    if text in ("touching", "near"):
        gaps = (max(x0, u0) - min(x1, u1), max(y0, v0) - min(y1, v1),
                max(z0, w0) - min(z1, w1))
        return all(-0.05 <= gap <= 0.05 for gap in gaps)
    raise ValueError("spatial: unknown relation {!r}; use left, right, above, below, in "
                     "front, behind, overlapping, touching".format(relation))


def spatial(obj=None, relation=None, other=None):
    """Idea 231: semantic space queries. Without relation: all pairs of mesh objects
    with their relations. spatial("Ball", "left of", "Box") asks one question: True/False.
    Axes are world axes; in front means nearer to the default front view (-Y)."""
    if relation is not None:
        a = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
        b = bpy.data.objects.get(other) if isinstance(other, str) else other
        if a is None or b is None:
            raise ValueError("spatial: object not found ({!r}, {!r})".format(obj, other))
        return _idea_rel(a, b, relation)
    items = _ideas_objs(obj)
    pairs = []
    for index, a in enumerate(items):
        for b in items[index + 1:]:
            for rel in ("left", "right", "above", "below", "in front", "behind",
                        "overlapping"):
                if _idea_rel(a, b, rel):
                    pairs.append([a.name, rel, b.name])
    return {"objects": [item.name for item in items], "pairs": pairs}


def annotate_look(path, width=320, grid=4):
    """Idea 232: render a fast look and draw a rule-of-thirds grid and a center cross on
    it for vision review. Returns {path, width, height, grid}."""
    aif_look(path, width=int(width), fast=True)
    pixels = aif_pixels(path).copy()
    height, wd = pixels.shape[:2]
    if grid and grid > 0:
        for index in range(1, int(grid)):
            row = int(round(height * index / grid))
            col = int(round(wd * index / grid))
            pixels[max(0, row - 1):row + 1, :, :3] = (1.0, 0.85, 0.1)
            pixels[:, max(0, col - 1):col + 1, :3] = (1.0, 0.85, 0.1)
    cy, cx = height // 2, wd // 2
    pixels[cy, max(0, cx - 6):cx + 7, :3] = (1.0, 0.2, 0.2)
    pixels[max(0, cy - 6):cy + 7, cx, :3] = (1.0, 0.2, 0.2)
    aif_save_image(pixels, path)
    return {"path": os.path.abspath(path), "width": int(wd), "height": int(height),
            "grid": int(grid)}


def look_diff_prev(path, width=320, prev_path=None):
    """Idea 233: render a fast look, compare it with the previous look (or prev_path),
    write a diff picture (changed pixels in red on gray) next to path and keep the look
    as the new previous one. Returns {compared, changed, diff, previous}."""
    import numpy as np
    path = os.path.abspath(path)
    previous = prev_path or os.path.join(_ideas_session_dir(), "look-prev.png")
    aif_look(path, width=int(width), fast=True)
    current = aif_pixels(path)[:, :, :3].copy()
    try:
        before = aif_pixels(previous)[:, :, :3]
        same_size = before.shape == current.shape
    except Exception:  # noqa: BLE001 - the first look: no previous picture
        before, same_size = None, False
    if before is None or not same_size:
        out = {"compared": False, "changed": 0.0, "previous": os.path.abspath(previous)}
    else:
        delta = np.abs(current - before).mean(axis=2)
        mask = delta > 0.08
        share = round(float(mask.mean()), 4)
        diff = np.full(current.shape, 0.25, dtype=np.float32)
        diff[mask] = (0.95, 0.15, 0.15)
        diff_path = os.path.splitext(path)[0] + ".diff.png"
        aif_save_image(diff, diff_path)
        out = {"compared": True, "changed": share, "diff": diff_path,
               "previous": os.path.abspath(previous)}
    aif_save_image(current, previous)
    return out


def scene_lock(role="lighting", unlock=False):
    """Idea 234: multi-agent scene locking. role lighting (lights and cameras), props
    (meshes in front of cameras) or cam (cameras) locks location, rotation, scale and
    selection of those objects; unlock=True frees them. Returns the locked names."""
    role = str(role).lower()
    if role == "lighting":
        chosen = [ob for ob in bpy.context.scene.objects if ob.type in ('LIGHT', 'CAMERA')]
    elif role == "cam":
        chosen = [ob for ob in bpy.context.scene.objects if ob.type == 'CAMERA']
    elif role == "props":
        chosen = [ob for ob in bpy.context.scene.objects if ob.type == 'MESH'
                  and ob.name not in ("Ground", "Floor")]
    else:
        raise ValueError("scene_lock: role lighting, props or cam, not {:r}".format(role))
    for ob in chosen:
        ob.lock_location = (False, False, False) if unlock else (True, True, True)
        ob.lock_rotation = (False, False, False) if unlock else (True, True, True)
        ob.lock_scale = (False, False, False) if unlock else (True, True, True)
        ob.hide_select = not unlock
    scene = bpy.context.scene
    locked = set(str(scene.get("aif_lock_roles", "")).split(",")) - {""}
    if unlock:
        locked.discard(role)
    else:
        locked.add(role)
    scene["aif_lock_roles"] = ",".join(sorted(locked))
    return {"role": role, "locked": unlock is False, "objects": [ob.name for ob in chosen],
            "roles": sorted(locked)}


def auto_fix(max_iter=3):
    """Idea 235: self-healing critique loop (bounded). Each pass repairs one class of
    problem: no active camera, no light, negative scale, mesh without material. Returns
    {iterations, fixes, ok}."""
    scene = bpy.context.scene
    fixes = []
    iterations = 0
    while iterations < int(max_iter):
        iterations += 1
        found = False
        if scene.camera is None:
            positions = [ob for ob in scene.objects if ob.type == 'CAMERA']
            if positions:
                scene.camera = positions[0]
                fixes.append("active camera: " + positions[0].name)
            else:
                cam = camera((0.0, -6.0, 3.0), (0.0, 0.0, 1.0))
                scene.camera = cam
                fixes.append("camera made: " + cam.name)
            found = True
        if not any(ob.type == 'LIGHT' for ob in scene.objects):
            lamp = light("SUN", "AutoSun", 3.0, rot=(50.0, 0.0, 30.0))
            fixes.append("light made: " + lamp.name)
            found = True
        for ob in list(scene.objects):
            if ob.type != 'MESH':
                continue
            if any(value < 0 for value in ob.scale):
                ob.scale = tuple(abs(value) for value in ob.scale)
                fixes.append("negative scale fixed: " + ob.name)
                found = True
            if not any(slot.material is not None for slot in ob.material_slots):
                mat = bpy.data.materials.get("AutoGray") or _ideas_mat("AutoGray", "#808080")
                if ob.data is not None:
                    ob.data.materials.append(mat)
                    fixes.append("material added: " + ob.name)
                    found = True
        if not found:
            break
    return {"iterations": iterations, "fixes": fixes, "ok": True}


def notes():
    """Idea 237: all notes kept in the scene (list of strings)."""
    import json
    raw = bpy.context.scene.get("aif_notes", "[]")
    try:
        found = json.loads(raw) if isinstance(raw, str) else list(raw)
    except ValueError:
        found = []
    return [str(item) for item in found]


def note(text=None, clear=False):
    """Idea 237: semantic scene memory. note("the hero faces left") adds a note to the
    scene; note() lists them; clear=True removes all. Returns the list."""
    import json
    kept = notes()
    if clear:
        kept = []
    if text is not None:
        kept.append(str(text))
    bpy.context.scene["aif_notes"] = json.dumps(kept)
    return kept
