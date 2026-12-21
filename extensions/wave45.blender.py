# Wave 45 (ideas 221 to 230): architecture and tooling. Idea 223 (preflight) and 230
# (hot reload) are commands in extensions/ideas.py; 222 and 227 also have commands there.
import os

REFERENCE = """\
  lazy_import(module_name)   idea 221: import a module on first use, reports its attributes
  kit_parts()   idea 221: public helpers of kit.py grouped by area
  kit_stubs()   idea 222: Python .pyi stub text for all helpers
  ipc_encode(value) / ipc_decode(data)   idea 224: binary IPC as CBOR (RFC 8949 subset)
  shader_cache(action="stats", key=None, value=None)   idea 225: persistent cache in shader-cache/
  scene_tab(name, new=True, switch=True) / scene_tabs()   idea 226: several scene tabs in one Blender
  mem_top(n=10)   idea 227: heaviest meshes by vertices, faces, memory
  atomic   idea 228: with atomic(): an error removes what the block created, sets transforms back
  dedup_assets()   idea 229: link equal meshes and equal materials to one datablock
"""


def lazy_import(module_name):
    """Idea 221: import a module when it is first needed (lazy imports keep start fast)."""
    import importlib
    module = importlib.import_module(str(module_name))
    return {"module": module.__name__,
            "attrs": len([a for a in dir(module) if not a.startswith("_")])}


def _idea_from_kit(value):
    """Is this function one of kit.py / qc.py (not an extension, not agent code)?"""
    code = getattr(value, "__code__", None)
    if code is None:
        return False
    where = str(code.co_filename).replace("\\", "/")
    if where.endswith(".blender.py") or "<ai-first>" in where:
        return False
    return True


def kit_parts():
    """Idea 221: the public helpers that come from kit.py and qc.py, grouped by area
    (runtime, build, scene). Read from the loaded namespace, not from a list."""
    groups = {}
    for name, value in list(globals().items()):
        if name.startswith("_") or not _idea_from_kit(value):
            continue
        if name.startswith("aif_"):
            area = "runtime"
        elif any(word in name for word in ("add", "mesh", "bevel", "modifier", "boolean",
                                           "text", "curve", "lathe", "extrude", "tube",
                                           "pipe", "array", "mirror", "join", "separate",
                                           "edit", "lowpoly", "symmetrize", "subdivide",
                                           "solidify", "decimate", "remesh")):
            area = "build"
        else:
            area = "scene"
        groups.setdefault(area, []).append(name)
    return {area: sorted(names) for area, names in sorted(groups.items())}


def kit_stubs():
    """Idea 222: generate .pyi type-stub text for every helper in this namespace (live
    signatures, so it never drifts from kit.py)."""
    import inspect
    lines = ['"""Type stubs for the helpers of blender-ai-first (generated from the live',
             'namespace by kit_stubs())."""', "from typing import Any", ""]
    for name in sorted(globals()):
        if name.startswith("_") or name in ("bpy", "result", "REFERENCE"):
            continue
        value = globals()[name]
        if not inspect.isfunction(value):
            continue
        code = getattr(value, "__code__", None)
        if code is None or "<ai-first>" in str(code.co_filename):
            continue
        try:
            signature = str(inspect.signature(value))
        except (TypeError, ValueError):
            signature = "(*args, **kwargs)"
        lines.append("def {:s}{:s} -> Any: ...".format(name, signature))
    return "\n".join(lines) + "\n"


def ipc_encode(value):
    """Idea 224: encode None, bool, int, float, str, bytes, list, tuple, dict and set as
    CBOR (RFC 8949 subset). Deterministic: dict keys are sorted. Returns bytes."""
    import struct as _struct

    def head(major, number):
        if number < 24:
            return bytes([(major << 5) | number])
        if number < 256:
            return bytes([(major << 5) | 24, number])
        if number < 65536:
            return bytes([(major << 5) | 25]) + _struct.pack(">H", number)
        if number < 2 ** 32:
            return bytes([(major << 5) | 26]) + _struct.pack(">I", number)
        return bytes([(major << 5) | 27]) + _struct.pack(">Q", number)

    if value is None:
        return b"\xf6"
    if isinstance(value, bool):
        return b"\xf5" if value else b"\xf4"
    if isinstance(value, int):
        return head(0, value) if value >= 0 else head(1, -1 - value)
    if isinstance(value, float):
        return b"\xfb" + _struct.pack(">d", value)
    if isinstance(value, str):
        data = value.encode("utf-8")
        return head(3, len(data)) + data
    if isinstance(value, (bytes, bytearray)):
        data = bytes(value)
        return head(2, len(data)) + data
    if isinstance(value, (list, tuple)):
        return head(4, len(value)) + b"".join(ipc_encode(item) for item in value)
    if isinstance(value, dict):
        items = sorted(value.items(), key=lambda pair: str(pair[0]))
        return head(5, len(items)) + b"".join(
            ipc_encode(key) + ipc_encode(item) for key, item in items)
    if isinstance(value, set):
        return ipc_encode(sorted(value, key=str))
    raise TypeError("ipc_encode: cannot encode {:s}".format(type(value).__name__))


def ipc_decode(data):
    """Idea 224: decode bytes written by ipc_encode(). Raises ValueError on bad input."""
    import struct as _struct
    data = bytes(data)

    def take(pos):
        if pos >= len(data):
            raise ValueError("ipc_decode: data ends early")
        initial = data[pos]
        major, info = initial >> 5, initial & 31
        pos += 1
        if major == 7:
            if info == 20:
                return False, pos
            if info == 21:
                return True, pos
            if info == 22:
                return None, pos
            if info == 27:
                if pos + 8 > len(data):
                    raise ValueError("ipc_decode: float ends early")
                return _struct.unpack_from(">d", data, pos)[0], pos + 8
            raise ValueError("ipc_decode: unsupported simple value {:d}".format(info))
        if info < 24:
            number = info
        elif info == 24:
            number = data[pos] if pos < len(data) else 0
            pos += 1
        elif info == 25:
            number = _struct.unpack_from(">H", data, pos)[0]
            pos += 2
        elif info == 26:
            number = _struct.unpack_from(">I", data, pos)[0]
            pos += 4
        elif info == 27:
            number = _struct.unpack_from(">Q", data, pos)[0]
            pos += 8
        else:
            raise ValueError("ipc_decode: bad additional info {:d}".format(info))
        if major == 0:
            return number, pos
        if major == 1:
            return -1 - number, pos
        if major in (2, 3):
            chunk = data[pos:pos + number]
            if len(chunk) != number:
                raise ValueError("ipc_decode: string ends early")
            return (chunk if major == 2 else chunk.decode("utf-8")), pos + number
        if major == 4:
            items = []
            for _ in range(number):
                item, pos = take(pos)
                items.append(item)
            return items, pos
        if major == 5:
            result = {}
            for _ in range(number):
                key, pos = take(pos)
                item, pos = take(pos)
                result[key] = item
            return result, pos
        raise ValueError("ipc_decode: major type {:d} not supported".format(major))

    value, end = take(0)
    if end != len(data):
        raise ValueError("ipc_decode: {:d} bytes after the value".format(len(data) - end))
    return value


def shader_cache(action="stats", key=None, value=None):
    """Idea 225: persistent key/value cache for shader and kernel settings in
    <session>/shader-cache/cache.json. Actions: stats, get, put, clear."""
    import json
    folder = os.path.join(_ideas_session_dir(), "shader-cache")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "cache.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    if action == "put":
        if key is None:
            raise ValueError("shader_cache: put needs a key")
        data[str(key)] = value
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, sort_keys=True)
    elif action == "clear":
        data = {}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    elif action == "get":
        return {"key": key, "value": data.get(str(key)), "hit": str(key) in data}
    elif action != "stats":
        raise ValueError("shader_cache: action is stats, get, put or clear")
    return {"dir": folder, "entries": len(data), "keys": sorted(data)[:50],
            "bytes": os.path.getsize(path) if os.path.exists(path) else 0}


def scene_tabs():
    """Idea 226: the scene tabs of this Blender and the active one."""
    return {"tabs": [scene.name for scene in bpy.data.scenes],
            "active": bpy.context.scene.name}


def scene_tab(name="Tab2", new=True, switch=True):
    """Idea 226: make or switch to a scene tab by name. Returns {tab, created, tabs,
    active}."""
    scene = bpy.data.scenes.get(str(name))
    created = False
    if scene is None:
        if not new:
            raise ValueError("scene_tab: no scene named {:s}".format(str(name)))
        scene = bpy.data.scenes.new(str(name))
        created = True
    if switch:
        window = bpy.context.window
        windows = [window] if window is not None else list(bpy.context.window_manager.windows)
        for item in windows:
            try:
                item.scene = scene
            except Exception:  # noqa: BLE001 - no window in background mode
                pass
    return {"tab": scene.name, "created": created,
            "tabs": [item.name for item in bpy.data.scenes],
            "active": bpy.context.scene.name}


def mem_top(n=10):
    """Idea 227: the heaviest mesh objects in the scene: vertices, faces, estimated
    memory. Also the command `mem --top` (extensions/ideas.py)."""
    rows = []
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.data is None:
            continue
        mesh = ob.data
        vertices, faces = len(mesh.vertices), len(mesh.polygons)
        estimate = vertices * 32 + faces * 48
        rows.append({"object": ob.name, "vertices": vertices, "faces": faces,
                     "kb": round(estimate / 1024.0, 1)})
    rows.sort(key=lambda row: -row["kb"])
    return {"objects": rows[:int(n)], "meshes": len(rows),
            "total_kb": round(sum(row["kb"] for row in rows), 1)}


class atomic:
    """Idea 228: transactional macro. `with atomic(): ...` — when the block raises, the
    objects it created are removed and the transforms of the objects before it are set back.
    Data edits inside a mesh, material or image stay."""

    def __enter__(self):
        snap = {}
        for ob in bpy.data.objects:
            snap[ob.name] = (tuple(ob.location), tuple(ob.rotation_euler), tuple(ob.scale))
        self._snap = snap
        self._names = set(snap)
        return self

    def __exit__(self, kind, value, traceback):
        if kind is None:
            return False
        for ob in [item for item in bpy.data.objects if item.name not in self._names]:
            try:
                bpy.data.objects.remove(ob, do_unlink=True)
            except Exception:  # noqa: BLE001 - already gone
                pass
        for name, (loc, rot, scale) in self._snap.items():
            ob = bpy.data.objects.get(name)
            if ob is None:
                continue
            try:
                ob.location = loc
                ob.rotation_euler = rot
                ob.scale = scale
            except Exception:  # noqa: BLE001 - linked or read-only data
                pass
        return False


def dedup_assets():
    """Idea 229: merge equal mesh datablocks and equal simple materials into one shared
    datablock (objects of a copy point to the original). Returns how many were merged."""
    import hashlib
    merged_meshes = 0
    signatures = {}
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0:
            continue
        digest = hashlib.sha1()
        for vertex in mesh.vertices:
            digest.update(("{:.4f},{:.4f},{:.4f};".format(
                vertex.co.x, vertex.co.y, vertex.co.z)).encode("ascii"))
        digest.update("|{:d}|{:d}".format(len(mesh.vertices), len(mesh.polygons)).encode())
        key = digest.hexdigest()
        if key in signatures:
            keep = signatures[key]
            for ob in bpy.data.objects:
                if ob.type == 'MESH' and ob.data == mesh:
                    ob.data = keep
            merged_meshes += 1
            try:
                bpy.data.meshes.remove(mesh)
            except Exception:  # noqa: BLE001 - still in use somewhere
                pass
        else:
            signatures[key] = mesh
    merged_materials = 0
    seen = {}
    for mat in list(bpy.data.materials):
        if not mat.use_nodes or mat.node_tree is None:
            continue
        bsdf = next((node for node in mat.node_tree.nodes
                     if node.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        try:
            base = tuple(round(v, 3) for v in bsdf.inputs["Base Color"].default_value)
            key = (base, round(bsdf.inputs["Roughness"].default_value, 3),
                   round(bsdf.inputs["Metallic"].default_value, 3))
        except Exception:  # noqa: BLE001 - a shader without those inputs
            continue
        if key in seen and seen[key] != mat:
            keep = seen[key]
            for ob in bpy.data.objects:
                for slot in ob.material_slots:
                    if slot.material == mat:
                        slot.material = keep
            merged_materials += 1
        else:
            seen[key] = mat
    return {"meshes_merged": merged_meshes, "materials_merged": merged_materials}
