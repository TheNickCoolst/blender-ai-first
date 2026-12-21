# Wave 44 (ideas 211 to 220): runtime tools. Ideas 219 and 220 are in source-build/.
# Shared private helpers of the ideas pack (also used by wave45 to wave53).
import os

REFERENCE = """\
  shm_frame(fill="#808080", width=32, height=18, path=None)   idea 211: RGBA frame in a memory-mapped file
  socket_tune()   idea 212: loopback socket with TCP_NODELAY / keepalive, reports the options
  batch_raycast(origins, directions=None, objects=None, distance=1000)   idea 213: ray casts in one call
  depsgraph_diff(reset=False)   idea 214: incremental diff of the scene since the last call
  offscreen_context()   idea 215: GPU backend and headless state of this Blender
  render_interruptible(timeout=5, code="pass")   idea 216: a render in another Blender, killed at the timeout
  undo_snapshot_zstd(name="snap")   idea 217: compressed snapshot of the scene's numbers
  deterministic_seed(seed=0)   idea 218: seed Python, numpy and Cycles with one number
"""


def _ideas_session_dir():
    """The session folder of this Blender (BLENDER_AI_FIRST_DIR or the default)."""
    path = os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.expanduser("~/.blender-ai-first")
    os.makedirs(path, exist_ok=True)
    return path


def _ideas_box(name, mat, loc, size, rot=(0, 0, 0)):
    """A cube object of full size (sx, sy, sz) meters, centered on loc."""
    ob = add("cube", mat, name, loc=loc, rot=rot)
    ob.scale = (max(1e-4, size[0]) / 2.0, max(1e-4, size[1]) / 2.0, max(1e-4, size[2]) / 2.0)
    return ob


def _ideas_objs(objects=None):
    """Mesh objects of the scene, or the ones named / given (by name or object)."""
    if objects is None:
        return [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    found = []
    for item in objects:
        ob = bpy.data.objects.get(item) if isinstance(item, str) else item
        if ob is not None:
            found.append(ob)
    return found


def _ideas_bbox(ob):
    """World-space bounding box: (min x, min y, min z, max x, max y, max z)."""
    points = [ob.matrix_world @ Vector(corner) for corner in ob.bound_box]
    return (min(p.x for p in points), min(p.y for p in points), min(p.z for p in points),
            max(p.x for p in points), max(p.y for p in points), max(p.z for p in points))


def _ideas_mat(name, color="#888888", rough=0.5, metal=0.0):
    return pbr(name, color, roughness=rough, metallic=metal)


def shm_frame(fill="#808080", width=32, height=18, path=None):
    """Idea 211: write an RGBA frame (magic AIF1, width, height, pixels) into a
    memory-mapped file under the session folder; a GUI can map the same file zero-copy.
    Returns {path, width, height, bytes}."""
    import mmap
    import struct
    width, height = int(width), int(height)
    text = fill.lstrip("#")
    rgb = bytes(int(text[i:i + 2], 16) for i in (0, 2, 4)) if len(text) == 6 else b"\x80\x80\x80"
    raw = b"AIF1" + struct.pack("<II", width, height) + (rgb + b"\xff") * width * height
    if path is None:
        path = os.path.join(_ideas_session_dir(), "shm", "frame-{:d}.bin".format(os.getpid()))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w+b") as fh:
        fh.truncate(len(raw))
        mapping = mmap.mmap(fh.fileno(), len(raw))
        try:
            mapping[:] = raw
            mapping.flush()
        finally:
            mapping.close()
    return {"path": os.path.abspath(path), "width": width, "height": height, "bytes": len(raw)}


def socket_tune():
    """Idea 212: open a loopback TCP connection, set TCP_NODELAY and SO_KEEPALIVE on both
    ends and report the options. The native C++ socket loop is source-build/native/
    ai_socket_loop.cpp."""
    import socket
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    client = socket.create_connection(server.getsockname(), timeout=5)
    conn, _addr = server.accept()
    try:
        for sock in (client, conn):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        return {"TCP_NODELAY": bool(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)),
                "SO_KEEPALIVE": bool(client.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)),
                "native": "source-build/native/ai_socket_loop.cpp"}
    finally:
        for sock in (client, conn, server):
            sock.close()


def batch_raycast(origins, directions=None, objects=None, distance=1000.0):
    """Idea 213: cast many rays in one call (visibility / pick in batches). Each origin takes
    the direction with the same index, default straight down. Returns the hits."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    allowed = None if objects is None else {o if isinstance(o, str) else o.name
                                            for o in _ideas_objs(objects)}
    hits = []
    origins = list(origins)
    if directions is None:
        directions = [(0.0, 0.0, -1.0)] * len(origins)
    for origin, direction in zip(origins, directions):
        start = Vector([float(v) for v in origin])
        way = Vector([float(v) for v in direction]).normalized()
        hit, where, normal, index, ob, _matrix = scene.ray_cast(
            depsgraph, start, way, distance=float(distance))
        if hit and (allowed is None or (ob is not None and ob.name in allowed)):
            hits.append({"origin": list(origin), "point": [round(v, 4) for v in where],
                         "object": ob.name if ob is not None else "",
                         "face": int(index), "distance": round((where - start).length, 4),
                         "normal": [round(v, 4) for v in normal]})
    return hits


def depsgraph_diff(reset=False):
    """Idea 214: incremental JSON diff of the scene's objects (place, turn, size, data,
    hidden) against the previous call. The first call (or reset=True) returns everything as
    added."""
    scene = bpy.context.scene
    now = {}
    for ob in scene.objects:
        loc, _rot, scale = ob.matrix_world.decompose()
        now[ob.name] = [ob.type, round(loc.x, 4), round(loc.y, 4), round(loc.z, 4),
                        round(scale.x, 4), round(scale.y, 4), round(scale.z, 4),
                        ob.data.name if ob.data is not None else "", bool(ob.hide_render)]
    previous = globals().get("_ideas_dg_prev")
    if reset or previous is None:
        globals()["_ideas_dg_prev"] = now
        return {"first": True, "added": sorted(now), "removed": [], "changed": {}, "same": 0}
    added = sorted(set(now) - set(previous))
    removed = sorted(set(previous) - set(now))
    fields = ("type", "x", "y", "z", "sx", "sy", "sz", "data", "hidden")
    changed = {}
    for name in sorted(set(now) & set(previous)):
        if now[name] != previous[name]:
            changed[name] = [key for key, a, b in zip(fields, previous[name], now[name])
                             if a != b]
    globals()["_ideas_dg_prev"] = now
    return {"first": False, "added": added, "removed": removed, "changed": changed,
            "same": len(set(now) & set(previous)) - len(changed)}


def offscreen_context():
    """Idea 215: the GPU backend (Metal, OpenGL, Vulkan) of this Blender and whether it runs
    without a window (headless / background)."""
    info = {"headless": bool(bpy.app.background)}
    try:
        import gpu
        info.update(backend=str(gpu.platform.backend_type_get()),
                    vendor=str(gpu.platform.vendor_get()),
                    renderer=str(gpu.platform.renderer_get()),
                    version=str(gpu.platform.version_get()))
    except Exception as ex:  # noqa: BLE001 - a GPU backend that cannot be asked
        info["error"] = "{:s}: {!s}".format(type(ex).__name__, ex)
    return info


def render_interruptible(timeout=5.0, code="pass"):
    """Idea 216: run a code snippet in a second headless Blender (a render, a bake) and end
    that process when `timeout` seconds pass. Returns {ok, killed, seconds, exit}."""
    import subprocess
    import time
    executable = bpy.app.binary_path
    if not executable or not os.path.exists(executable):
        return {"ok": False, "killed": False, "seconds": 0.0, "exit": None,
                "note": "bpy module: no Blender program to start; use run --timeout instead"}
    began = time.monotonic()
    process = subprocess.Popen([executable, "-b", "--factory-startup", "--python-expr", code],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    killed = False
    try:
        exit_code = process.wait(timeout=float(timeout))
    except subprocess.TimeoutExpired:
        killed = True
        process.kill()
        process.wait()
        exit_code = None
    return {"ok": not killed, "killed": killed, "seconds": round(time.monotonic() - began, 2),
            "exit": exit_code}


def undo_snapshot_zstd(name="snap"):
    """Idea 217: compressed snapshot of the scene's numbers (objects, place, size,
    materials, frame) in the session folder. Uses zstandard if importable, else zlib.
    Returns {path, method, raw_bytes, stored_bytes, ratio, objects}."""
    import json
    import zlib
    scene = bpy.context.scene
    data = {"frame": scene.frame_current, "objects": {}}
    for ob in scene.objects:
        loc, _rot, scale = ob.matrix_world.decompose()
        data["objects"][ob.name] = {
            "type": ob.type, "loc": [round(v, 4) for v in loc],
            "scale": [round(v, 4) for v in scale],
            "materials": [slot.material.name if slot.material else ""
                          for slot in ob.material_slots]}
    raw = json.dumps(data, sort_keys=True).encode("utf-8")
    stored = zlib.compress(raw, 6)
    method = "zlib"
    try:
        import zstandard
        stored = zstandard.ZstdCompressor().compress(raw)
        method = "zstd"
    except Exception:  # noqa: BLE001 - the optional zstd module is not there
        pass
    path = os.path.join(_ideas_session_dir(), "undo-{:s}.bin".format(str(name)))
    with open(path, "wb") as fh:
        fh.write(stored)
    return {"path": os.path.abspath(path), "method": method, "raw_bytes": len(raw),
            "stored_bytes": len(stored),
            "ratio": round(len(stored) / float(max(1, len(raw))), 3),
            "objects": len(data["objects"])}


def deterministic_seed(seed=0):
    """Idea 218: one seed for Python's random, numpy and Cycles. The same seed gives the
    same random sequence and the same Cycles noise."""
    import random as _random
    seed = int(seed)
    _random.seed(seed)
    out = {"seed": seed, "first_random": round(_random.random(), 6)}
    try:
        import numpy as np
        np.random.seed(seed % (2 ** 32))
        out["numpy"] = round(float(np.random.rand()), 6)
    except Exception:  # noqa: BLE001 - numpy not there
        pass
    try:
        scene = bpy.context.scene
        scene.cycles.seed = seed
        scene["aif_seed"] = seed
        out["cycles_seed"] = int(scene.cycles.seed)
    except Exception:  # noqa: BLE001 - no cycles settings on this scene
        pass
    return out
