# Wave 51 (ideas 281 to 290): checks and safe repairs. The check helpers return warning
# lines ("W code: ..."); the command `audit` (extensions/ideas.py) runs them all.
import math
import os

REFERENCE = """\
  check_silhouette(objects=None, min_fill=0.03, max_fill=0.97)   idea 281: "W silhouette-muddy: ..."
  check_tangent(objects=None, camera=None, margin=0.03)   idea 282: "W visual-tangent: ..."
  check_scale_mismatch(objects=None, tolerance=0.4)   idea 283: "W scale-mismatch: ..."
  check_shadow_acne()   idea 284: "W shadow-acne: ..."
  audio_lufs(file=None, target=-14.0, tolerance=1.5)   idea 285: "W audio-lufs: ..."
  normalize_audio(file=None, target=-14.0, out=None)   idea 285: loudness normalisation to target
  check_colorblind(colors=None, mode="deuteranopia", threshold=12.0)   idea 286: "W colorblind-clash: ..."
  check_topo_pinch(objects=None)   idea 287: "W topo-pinch: ..."
  check_vr_horizon(camera=None, frames=None, max_roll=5.0)   idea 288: "W vr-horizon: ..."
  check_light_leak(objects=None)   idea 289: "W light-leak: ..."
  qc_safe_fix(max_iter=2)   idea 290: safe automatic repairs (camera, light, scale, material)
"""
_SCALE_TABLE = (
    ("door", 2.05, "height"), ("chair", 0.9, "height"), ("table", 0.75, "height"),
    ("desk", 0.75, "height"), ("car", 4.3, "length"), ("bus", 12.0, "length"),
    ("van", 5.0, "length"), ("person", 1.75, "height"), ("figure", 1.75, "height"),
    ("human", 1.75, "height"), ("cup", 0.10, "height"), ("mug", 0.10, "height"),
    ("bottle", 0.25, "height"), ("bed", 2.0, "length"), ("sofa", 2.0, "length"),
    ("couch", 2.0, "length"), ("lamp", 0.5, "height"), ("building", 9.0, "height"),
    ("tree", 6.0, "height"), ("house", 7.0, "height"), ("phone", 0.15, "height"),
    ("book", 0.24, "height"), ("window", 1.2, "height"), ("fence", 1.2, "height"),
    ("bike", 1.8, "length"), ("bicycle", 1.8, "length"), ("ball", 0.22, "size"))
_COLORBLIND_MATRICES = {
    "deuteranopia": ((0.625, 0.375, 0.0), (0.70, 0.30, 0.0), (0.0, 0.30, 0.70)),
    "protanopia": ((0.567, 0.433, 0.0), (0.558, 0.442, 0.0), (0.0, 0.242, 0.758)),
    "tritanopia": ((0.95, 0.05, 0.0), (0.0, 0.433, 0.567), (0.0, 0.475, 0.525)),
}


def check_silhouette(objects=None, min_fill=0.03, max_fill=0.97, width=160):
    """Idea 281: silhouette readability: renders a fast look and measures how much of
    the frame the subject silhouette fills (pixels that differ from the background).
    Too little (under min_fill) is muddy, too much (over max_fill) has no room.
    Returns warning lines "W silhouette-muddy: ..."."""
    import tempfile
    import numpy as np
    folder = tempfile.mkdtemp(prefix="aif-sil-")
    path = os.path.join(folder, "look.png")
    try:
        aif_look(path, width=int(width), fast=True)
        pixels = aif_pixels(path)[:, :, :3].astype(np.float32)
    finally:
        try:
            os.remove(path)
            os.rmdir(folder)
        except OSError:
            pass
    corners = np.concatenate([pixels[0, 0], pixels[0, -1], pixels[-1, 0], pixels[-1, -1]])
    background = np.median(corners.reshape(4, 3), axis=0)
    share = float((np.abs(pixels - background).mean(axis=2) > 0.12).mean())
    if share < float(min_fill):
        return ["W silhouette-muddy: subject fills {:.1%} of the frame (under {:.0%}); "
                "move the camera closer or simplify".format(share, min_fill)]
    if share > float(max_fill):
        return ["W silhouette-muddy: subject fills {:.1%} of the frame (over {:.0%}); "
                "no room left for the silhouette".format(share, max_fill)]
    return []


def check_tangent(objects=None, camera=None, margin=0.03):
    """Idea 282: visual tangent detector: object pairs whose screen rectangles nearly
    touch (gap under margin on one axis, overlap on the other) read as a tangent.
    Returns warning lines "W visual-tangent: ..."."""
    scene = bpy.context.scene
    cam = _idea_named(camera) or scene.camera
    if cam is None:
        return ["W visual-tangent: no camera"]
    items = _ideas_objs(objects) or _ideas_objs()
    rects = []
    for ob in items:
        if ob == cam:
            continue
        rects.append((ob.name, _idea_framing(cam, ob)))
    warnings = []
    for index, (name_a, a) in enumerate(rects):
        for name_b, b in rects[index + 1:]:
            gap_x = max(a["u0"] - b["u1"], b["u0"] - a["u1"])
            gap_y = max(a["v0"] - b["v1"], b["v0"] - a["v1"])
            overlap_y = min(a["v1"], b["v1"]) - max(a["v0"], b["v0"])
            overlap_x = min(a["u1"], b["u1"]) - max(a["u0"], b["u0"])
            tangent = ((abs(gap_x) <= margin and overlap_y > 0.02) or
                       (gap_y <= margin and gap_y >= -1e-6 and overlap_x > 0.02))
            if tangent:
                warnings.append("W visual-tangent: {:s} and {:s} touch in the frame of "
                                "{:s} (gap {:.3f})".format(name_a, name_b, cam.name,
                                                           max(gap_x, gap_y)))
    return warnings


def check_scale_mismatch(objects=None, tolerance=0.4):
    """Idea 283: scale plausibility against real-world sizes by object name (door 2.05 m,
    chair 0.9 m, car 4.3 m, person 1.75 m, ...). A dimension outside ±tolerance warns.
    Returns warning lines "W scale-mismatch: ..."."""
    warnings = []
    for ob in _ideas_objs(objects) or _ideas_objs():
        lower = ob.name.lower()
        for word, expected, axis in _SCALE_TABLE:
            if word not in lower.split(".")[0].split("_")[0] and word not in lower:
                continue
            box = _ideas_bbox(ob)
            sizes = {"height": box[5] - box[2],
                     "length": max(box[3] - box[0], box[4] - box[1]),
                     "size": max(box[3] - box[0], box[4] - box[1], box[5] - box[2])}
            actual = sizes[axis]
            if actual <= 1e-6:
                continue
            ratio = actual / expected
            if ratio < 1.0 - float(tolerance) or ratio > 1.0 + float(tolerance):
                warnings.append("W scale-mismatch: {:s} is {:.2f} m (expected about {:.2f} m "
                                "{:s})".format(ob.name, actual, expected, axis))
            break
    return warnings


def check_shadow_acne():
    """Idea 284: shadow terminator check: very small sun angles and tiny point/area light
    radii produce hard terminators where shadow acne (self-shadow stripes) appears.
    Returns warning lines "W shadow-acne: ..."."""
    warnings = []
    for ob in bpy.context.scene.objects:
        if ob.type != 'LIGHT' or ob.data is None:
            continue
        data = ob.data
        if data.type == 'SUN':
            angle = math.degrees(float(data.angle))
            if angle < 0.5:
                warnings.append("W shadow-acne: sun {:s} angle {:.2f} deg is very small "
                                "(use >= 0.5 deg or a larger bias)".format(ob.name, angle))
        elif data.type in ('POINT', 'SPOT', 'AREA'):
            if data.type != 'AREA' and float(data.shadow_soft_size) < 0.01:
                warnings.append("W shadow-acne: light {:s} shadow radius {:.3f} m is tiny "
                                "(shadow acne risk)".format(ob.name, float(data.shadow_soft_size)))
    return warnings


def _idea_lufs(samples):
    """Approximate integrated loudness (LUFS) of mono float samples."""
    if not samples:
        return -70.0
    mean_square = sum(v * v for v in samples) / float(len(samples))
    return -0.691 + 10.0 * math.log10(mean_square + 1e-12)


def audio_lufs(file=None, target=-14.0, tolerance=1.5):
    """Idea 285: audio loudness check: approximate integrated LUFS (mean square) of a WAV
    file against the target ±tolerance. Returns warning lines "W audio-lufs: ..."."""
    if file is None:
        return []
    samples, _rate = _idea_wav_mono(file)
    value = _idea_lufs(samples)
    if abs(value - float(target)) > float(tolerance):
        return ["W audio-lufs: {:.1f} LUFS (target {:.1f} ±{:.1f})".format(
            value, float(target), float(tolerance))]
    return []


def normalize_audio(file=None, target=-14.0, out=None, peak_limit=0.98):
    """Idea 285: loudness normalisation: gain a WAV file to the target LUFS, limited to
    peak_limit to avoid clipping. Writes out (default: file with -norm suffix). Returns
    {path, lufs_before, lufs_after, gain_db, clipped}."""
    import struct
    import wave
    samples, rate = _idea_wav_mono(file)
    before = _idea_lufs(samples)
    gain = 10.0 ** ((float(target) - before) / 20.0)
    peak = max((abs(v) for v in samples), default=0.0)
    if peak * gain <= float(peak_limit):
        scaled = [v * gain for v in samples]
        clipped = False
    else:
        # Soft limiter (tanh): peaks above peak_limit are bent, then the gain is corrected
        # until the loudness lands on the target.
        clipped = True
        limit = float(peak_limit)
        scaled = samples
        for _pass in range(12):
            scaled = [limit * math.tanh(v * gain / limit) for v in samples]
            now = _idea_lufs(scaled)
            if abs(now - float(target)) < 0.2:
                break
            gain *= 10.0 ** ((float(target) - now) / 20.0)
    if out is None:
        base, ending = os.path.splitext(os.path.abspath(file))
        out = base + "-norm" + (ending or ".wav")
    with wave.open(os.path.abspath(out), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(int(rate))
        fh.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, int(v * 32767))))
                               for v in scaled))
    return {"path": os.path.abspath(out), "lufs_before": round(before, 2),
            "lufs_after": round(_idea_lufs(scaled), 2), "gain_db": round(20.0 * math.log10(
                max(1e-9, gain)), 2), "clipped": clipped}


def check_colorblind(colors=None, mode="deuteranopia", threshold=12.0):
    """Idea 286: colour-blindness clash check: simulates the base colours (material names
    and colors: [(name, "#rrggbb")]; default: materials of the scene) for deuteranopia,
    protanopia or tritanopia and warns about pairs that become too close.
    Returns warning lines "W colorblind-clash: ..."."""
    mode = str(mode).lower()
    if mode not in _COLORBLIND_MATRICES:
        raise ValueError("check_colorblind: mode deuteranopia, protanopia or tritanopia")
    matrix = _COLORBLIND_MATRICES[mode]
    entries = []
    if colors is None:
        for mat in bpy.data.materials:
            bsdf = _idea_bsdf(mat)
            if bsdf is None:
                continue
            socket = bsdf.inputs["Base Color"]
            if socket.is_linked:
                continue
            rgb = tuple(socket.default_value)[:3]
            entries.append((mat.name, rgb))
    else:
        for item in colors:
            name, color = item[0], item[1]
            if isinstance(color, str):
                rgb = _idea_hex_rgb(color)
                rgb = tuple(c ** 2.2 for c in rgb)
            else:
                rgb = tuple(float(c) for c in color)[:3]
            entries.append((str(name), rgb))

    def simulate(rgb):
        return tuple(max(0.0, min(1.0, sum(matrix[row][col] * rgb[col] for col in range(3))))
                     for row in range(3))

    sims = [(name, simulate(rgb), rgb) for name, rgb in entries]
    warnings = []
    for index, (name_a, sim_a, raw_a) in enumerate(sims):
        for name_b, sim_b, raw_b in sims[index + 1:]:
            normal = math.sqrt(sum((raw_a[c] - raw_b[c]) ** 2 for c in range(3)))
            if normal < threshold / 100.0:
                continue
            distance = math.sqrt(sum((sim_a[c] - sim_b[c]) ** 2 for c in range(3))) * 100.0
            if distance < float(threshold):
                warnings.append("W colorblind-clash: {:s} and {:s} look alike for {:s} "
                                "(distance {:.1f} < {:.0f})".format(
                                    name_a, name_b, mode, distance, float(threshold)))
    return warnings


def check_topo_pinch(objects=None):
    """Idea 287: topology pinch check: zero-area faces, non-manifold edges and vertices
    with too many edges (pinched fans). Returns warning lines "W topo-pinch: ..."."""
    import bmesh
    warnings = []
    for ob in _ideas_objs(objects) or _ideas_objs():
        if ob.data is None or ob.type != 'MESH':
            continue
        mesh = bmesh.new()
        try:
            mesh.from_mesh(ob.data)
            mesh.edges.ensure_lookup_table()
            zero_faces = sum(1 for face in mesh.faces if face.calc_area() < 1e-9)
            bad_edges = sum(1 for edge in mesh.edges if not edge.is_manifold)
            valence = {}
            for edge in mesh.edges:
                for vert in edge.verts:
                    valence[vert.index] = valence.get(vert.index, 0) + 1
            pinched = sum(1 for count in valence.values() if count > 10)
            if zero_faces:
                warnings.append("W topo-pinch: {:s} has {:d} zero-area faces".format(
                    ob.name, zero_faces))
            if bad_edges:
                warnings.append("W topo-pinch: {:s} has {:d} non-manifold edges".format(
                    ob.name, bad_edges))
            if pinched:
                warnings.append("W topo-pinch: {:s} has {:d} vertices with more than 10 "
                                "edges".format(ob.name, pinched))
        finally:
            mesh.free()
    return warnings


def check_vr_horizon(camera=None, frames=None, max_roll=5.0):
    """Idea 288: 360 / VR comfort check: camera roll (tilt of the horizon) on the frames
    (all frames of the scene by default, or the list frames). Roll over max_roll degrees
    makes VR headsets uncomfortable. Returns warning lines "W vr-horizon: ..."."""
    scene = bpy.context.scene
    cam = _idea_named(camera) or scene.camera
    if cam is None:
        return ["W vr-horizon: no camera"]
    before = scene.frame_current
    picks = [int(f) for f in (frames if frames is not None else
                              range(scene.frame_start, scene.frame_end + 1))]
    if len(picks) > 200:
        picks = picks[::max(1, len(picks) // 200)]
    warnings = []
    worst = 0.0
    worst_frame = None
    try:
        for frame in picks:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            right = cam.matrix_world.to_3x3() @ Vector((1.0, 0.0, 0.0))
            roll = math.degrees(math.asin(max(-1.0, min(1.0, right.z))))
            if abs(roll) > abs(worst):
                worst, worst_frame = roll, frame
    finally:
        scene.frame_set(before)
    if abs(worst) > float(max_roll):
        warnings.append("W vr-horizon: {:s} rolls {:.1f} deg at frame {:d} (max {:.1f} "
                        "deg)".format(cam.name, worst, worst_frame, float(max_roll)))
    return warnings


def check_light_leak(objects=None, steps=26):
    """Idea 289: light leak check for interiors: from the room center rays are cast in 26
    directions; a direction that leaves through no wall, floor, roof or ceiling object is
    a leak. Uses the wall-like objects (names with wall, roof, ceiling, floor) or the
    given objects. Returns warning lines "W light-leak: ..."."""
    scene = bpy.context.scene
    walls = _ideas_objs(objects)
    if not walls:
        walls = [ob for ob in _ideas_objs()
                 if any(word in ob.name.lower() for word in ("wall", "roof", "ceiling",
                                                             "floor", "fence"))]
    if len(walls) < 2:
        return []
    boxes = [_ideas_bbox(ob) for ob in walls]
    lo = Vector((min(b[0] for b in boxes), min(b[1] for b in boxes), min(b[2] for b in boxes)))
    hi = Vector((max(b[3] for b in boxes), max(b[4] for b in boxes), max(b[5] for b in boxes)))
    center = (lo + hi) / 2.0
    reach = max(1.0, (hi - lo).length * 1.2)
    directions = []
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            for z in (-1, 0, 1):
                if (x, y, z) == (0, 0, 0):
                    continue
                directions.append(Vector((x, y, z)).normalized())
    if steps < len(directions):
        directions = directions[:max(1, int(steps))]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    open_directions = []
    for direction in directions:
        hit, _where, _normal, _index, ob, _matrix = scene.ray_cast(
            depsgraph, center, direction, distance=reach)
        if not hit or ob is None:
            open_directions.append([round(v, 2) for v in direction])
    if open_directions:
        return ["W light-leak: {:d} of {:d} rays leave the room (open walls or roof), "
                "e.g. toward {}".format(len(open_directions), len(directions),
                                        open_directions[0])]
    return []


def qc_safe_fix(max_iter=2):
    """Idea 290: safe automatic repairs only (never destructive): set a missing active
    camera, add a missing light, fix negative scale, add a material to bare meshes.
    Returns {iterations, fixes, ok} (the same repairs as auto_fix)."""
    result = auto_fix(max_iter=int(max_iter))
    return {"iterations": result["iterations"], "fixes": result["fixes"],
            "ok": result["ok"], "safe": True}
