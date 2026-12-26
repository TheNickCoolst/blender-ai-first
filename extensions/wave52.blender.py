# Wave 52 (ideas 291 to 300): review, streaming and tooling. The commands (click-prompt,
# timeline, diff-web, nodes-web, ext, timelapse, pin) are in extensions/ideas.py; the
# MJPEG stream server is gui/stream.py; the scene watcher is tools/scene_live.py.
import base64
import html as _html
import json
import os

REFERENCE = """\
  pick_prompt(x, y, width=480, frame=None)   idea 291: what the camera sees at a pixel, as a prompt line
  timeline_info()   idea 292: shots, markers, cameras, frame range for the scrubber
  node_graph(material=None)   idea 294: nodes and links of a material
  timeline_html(path)   idea 292: self-contained HTML timeline scrubber
  diff_html(a, b, path, title=None)   idea 293: browser A/B diff slider for two pictures
  nodes_html(path, material=None)   idea 294: browser node graph viewer (HTML + SVG)
  pin(x=0.0, y=0.0, z=0.0, text="", name=None) / pins()   idea 299: 3D review pins with comments in the scene
"""


def pick_prompt(x, y, width=480, frame=None):
    """Idea 291: click-to-prompt: casts a ray through pixel (x, y) of a picture `width`
    wide and returns the object and world point there as a ready prompt line. Returns
    {object, point, prompt, x, y}."""
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("no camera: make one with camera(...)")
    render = scene.render
    width = int(width)
    height = max(1, round(width * render.resolution_y / float(render.resolution_x)))
    x, y = int(x), int(y)
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("{:d} {:d} is outside the picture of {:d}x{:d}".format(x, y, width,
                                                                              height))
    before = scene.frame_current
    if frame is not None:
        scene.frame_set(int(frame))
    try:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        cam = scene.camera.evaluated_get(depsgraph)
        data = cam.data
        if data.type not in {'PERSP', 'ORTHO'}:
            raise RuntimeError("pick_prompt works with a perspective or orthographic camera")
        corners = data.view_frame(scene=scene)
        left, right = min(c.x for c in corners), max(c.x for c in corners)
        bottom, top = min(c.y for c in corners), max(c.y for c in corners)
        u, v = (x + 0.5) / width, 1.0 - (y + 0.5) / height
        point = Vector((left + u * (right - left), bottom + v * (top - bottom),
                        corners[0].z))
        matrix = cam.matrix_world.normalized()
        if data.type == 'ORTHO':
            origin = matrix @ Vector((point.x, point.y, 0.0))
            direction = (matrix.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        else:
            origin = matrix.translation.copy()
            direction = (matrix @ point - origin).normalized()
        hit, location, _normal, _index, ob, _matrix = scene.ray_cast(
            depsgraph, origin, direction)
    finally:
        scene.frame_set(before)
    if not hit or ob is None:
        return {"object": None, "point": None, "x": x, "y": y,
                "prompt": "background at pixel ({:d}, {:d})".format(x, y)}
    coords = [round(float(v), 2) for v in location]
    return {"object": ob.name, "point": [round(float(v), 3) for v in location], "x": x,
            "y": y, "prompt": "Object {:s} at ({:.2f}, {:.2f}, {:.2f})".format(
                ob.name, coords[0], coords[1], coords[2])}


def timeline_info():
    """Idea 292: what the timeline scrubber shows: frame range, fps, markers, cameras and
    shots (markers split the range; a marker camera binds its shot). Returns a dict."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    markers = sorted([{"name": marker.name, "frame": int(marker.frame),
                       "camera": marker.camera.name if marker.camera else None}
                      for marker in scene.timeline_markers], key=lambda item: item["frame"])
    cameras = [{"name": ob.name, "lens": round(float(ob.data.lens), 2)}
               for ob in scene.objects if ob.type == 'CAMERA']
    active = scene.camera.name if scene.camera else None
    shots = []
    if markers:
        for index, marker in enumerate(markers):
            end = (markers[index + 1]["frame"] - 1 if index + 1 < len(markers)
                   else int(scene.frame_end))
            shots.append({"name": marker["name"], "start": marker["frame"], "end": int(end),
                          "camera": marker["camera"] or active})
    else:
        shots.append({"name": "Shot", "start": int(scene.frame_start),
                      "end": int(scene.frame_end), "camera": active})
    return {"fps": round(fps, 2), "frame_start": int(scene.frame_start),
            "frame_end": int(scene.frame_end), "markers": markers, "cameras": cameras,
            "shots": shots, "current": int(scene.frame_current)}


def node_graph(material=None):
    """Idea 294: nodes and links of a material (given by name, material or the first
    material of the scene). Returns {material, nodes: [{name, type, label}], links:
    [{from, from_socket, to, to_socket}]}."""
    mat = None
    if material is not None:
        mat = bpy.data.materials.get(material) if isinstance(material, str) else material
    if mat is None:
        for ob in _ideas_objs():
            for slot in ob.material_slots:
                if slot.material is not None:
                    mat = slot.material
                    break
            if mat is not None:
                break
    if mat is None:
        mat = next((item for item in bpy.data.materials if item.use_nodes), None)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        raise ValueError("node_graph: no material with a node tree")
    tree = mat.node_tree
    nodes = [{"name": node.name, "type": node.type, "label": node.label}
             for node in tree.nodes]
    links = [{"from": link.from_node.name, "from_socket": link.from_socket.name,
              "to": link.to_node.name, "to_socket": link.to_socket.name}
             for link in tree.links]
    return {"material": mat.name, "nodes": nodes, "links": links}


def _idea_json_for_html(value):
    return json.dumps(value).replace("</", "<\\/")


def timeline_html(path, title="Timeline", info=None):
    """Idea 292: write a self-contained HTML timeline scrubber (no network): a slider
    over the frames with shot names, marker ticks and camera per shot. Returns the
    path."""
    data = info if info is not None else timeline_info()
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>
body{{font:14px system-ui,sans-serif;background:#15181d;color:#e6e6e6;margin:24px}}
.bar{{position:relative;height:46px;background:#232832;border-radius:6px;margin:18px 0}}
.shot{{position:absolute;top:8px;height:30px;border-left:2px solid #5fa8ff;background:rgba(95,168,255,.18);box-sizing:border-box;font-size:11px;padding-left:4px;overflow:hidden;white-space:nowrap}}
.tick{{position:absolute;top:0;width:2px;height:46px;background:#ffb347}}
input[type=range]{{width:100%}}
.readout{{font-family:ui-monospace,monospace}}
</style></head><body>
<h2>{title}</h2>
<div id="cd"></div>
<div class="bar" id="bar"></div>
<input type="range" id="slider" min="{first}" max="{last}" step="1" value="{current}">
<p class="readout" id="out"></p>
<script>
const info = {data};
const bar = document.getElementById("bar"), slider = document.getElementById("slider"), out = document.getElementById("out");
const span = Math.max(1, info.frame_end - info.frame_start + 1);
function pct(f){{ return ((f - info.frame_start) / span * 100).toFixed(2) + "%"; }}
for (const shot of info.shots) {{
  const el = document.createElement("div"); el.className = "shot";
  el.style.left = pct(shot.start); el.style.width = ((shot.end - shot.start + 1) / span * 100).toFixed(2) + "%";
  el.textContent = shot.name + (shot.camera ? " (" + shot.camera + ")" : ""); el.title = el.textContent;
  bar.appendChild(el);
}}
for (const marker of info.markers) {{
  const tick = document.createElement("div"); tick.className = "tick"; tick.style.left = pct(marker.frame); bar.appendChild(tick);
}}
function show() {{
  const frame = Number(slider.value);
  const shot = info.shots.find(s => frame >= s.start && frame <= s.end);
  const t = (frame - info.frame_start) / info.fps;
  out.textContent = "frame " + frame + "  t=" + t.toFixed(2) + " s  shot: " + (shot ? shot.name : "-") + (shot && shot.camera ? "  camera: " + shot.camera : "");
}}
slider.addEventListener("input", show); show();
</script></body></html>
""".format(title=_html.escape(title), data=_idea_json_for_html(data),
           first=data["frame_start"], last=data["frame_end"], current=data["current"])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


def _idea_data_uri(path):
    path = os.path.abspath(path)
    with open(path, "rb") as fh:
        raw = fh.read()
    ending = os.path.splitext(path)[1].lower().lstrip(".") or "png"
    if ending == "jpg":
        ending = "jpeg"
    return "data:image/{:s};base64,{:s}".format(ending, base64.b64encode(raw).decode("ascii"))


def diff_html(a, b, path, title="Diff", labels=("before", "after")):
    """Idea 293: browser diff slider: an HTML page with both pictures embedded and a
    slider that wipes from A to B. Returns the path."""
    page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>
body{{font:14px system-ui,sans-serif;background:#15181d;color:#e6e6e6;margin:24px}}
.wrap{{position:relative;display:inline-block;max-width:100%;line-height:0}}
.wrap img{{max-width:100%;display:block}}
.top{{position:absolute;left:0;top:0;height:100%;overflow:hidden}}
.top img{{position:absolute;left:0;top:0;max-width:none}}
input{{width:100%;margin-top:12px}}
.labels{{display:flex;justify-content:space-between;font-size:12px;opacity:.8}}
</style></head><body>
<h2>{title}</h2>
<div class="labels"><span>{label_a}</span><span>{label_b}</span></div>
<div class="wrap"><img id="base" src="{img_a}"><div class="top" id="top"><img id="over" src="{img_b}"></div></div>
<input type="range" id="slider" min="0" max="100" value="50">
<script>
const wrap = document.querySelector(".wrap"), top = document.getElementById("top"), over = document.getElementById("over"), slider = document.getElementById("slider");
function fit(){{ const w = wrap.clientWidth; over.style.width = w + "px"; over.style.maxWidth = "none"; top.style.width = (w * slider.value / 100) + "px"; }}
slider.addEventListener("input", fit); window.addEventListener("resize", fit); fit();
</script></body></html>
""".format(title=_html.escape(title), label_a=_html.escape(labels[0]),
           label_b=_html.escape(labels[1]), img_a=_idea_data_uri(a), img_b=_idea_data_uri(b))
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


def nodes_html(path, material=None, graph=None):
    """Idea 294: browser node graph viewer: writes HTML with absolutely placed node
    boxes and SVG links for one material. Returns {path, nodes, links}."""
    data = graph if graph is not None else node_graph(material)
    depth = {}
    for node in data["nodes"]:
        depth.setdefault(node["name"], 0)
    for _ in range(len(data["nodes"]) + 1):
        changed = False
        for link in data["links"]:
            source = depth.get(link["from"], 0)
            if depth.get(link["to"], 0) < source + 1:
                depth[link["to"]] = source + 1
                changed = True
        if not changed:
            break
    rows = {}
    placed = {}
    for node in data["nodes"]:
        level = depth.get(node["name"], 0)
        row = rows.get(level, 0)
        rows[level] = row + 1
        placed[node["name"]] = {"x": 30 + level * 230, "y": 30 + row * 74,
                                "w": 170, "h": 48, "label": node["label"] or node["name"],
                                "type": node["type"]}
    width = max([item["x"] + item["w"] for item in placed.values()] + [400]) + 30
    height = max([item["y"] + item["h"] for item in placed.values()] + [200]) + 30
    parts = []
    for link in data["links"]:
        source = placed.get(link["from"])
        target = placed.get(link["to"])
        if source is None or target is None:
            continue
        x1, y1 = source["x"] + source["w"], source["y"] + source["h"] / 2.0
        x2, y2 = target["x"], target["y"] + target["h"] / 2.0
        parts.append('<path d="M {:.0f} {:.0f} C {:.0f} {:.0f}, {:.0f} {:.0f}, {:.0f} {:.0f}" '
                     'fill="none" stroke="#6aa9ff" stroke-width="2"/>'.format(
                         x1, y1, x1 + 40, y1, x2 - 40, y2, x2, y2))
    boxes = []
    for name, item in placed.items():
        boxes.append('<div class="node" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;'
                     'height:{h:.0f}px"><b>{label}</b><span>{kind}</span></div>'.format(
                         x=item["x"], y=item["y"], w=item["w"], h=item["h"],
                         label=_html.escape(item["label"]), kind=_html.escape(item["type"])))
    page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{mat} nodes</title>
<style>
body{{font:13px system-ui,sans-serif;background:#15181d;color:#e6e6e6;margin:20px}}
#graph{{position:relative;width:{width}px;height:{height}px}}
.node{{position:absolute;box-sizing:border-box;background:#232832;border:1px solid #3c4656;border-radius:6px;padding:6px 8px;overflow:hidden}}
.node b{{display:block;font-size:12px}} .node span{{font-size:11px;opacity:.65}}
svg{{position:absolute;left:0;top:0;pointer-events:none}}
</style></head><body>
<h2>{mat}</h2>
<div id="graph"><svg width="{width}" height="{height}">{paths}</svg>{boxes}</div>
</body></html>
""".format(mat=_html.escape(data["material"]), width=width, height=height,
           paths="".join(parts), boxes="".join(boxes))
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return {"path": path, "nodes": len(data["nodes"]), "links": len(data["links"]),
            "material": data["material"]}


def pins():
    """Idea 299: all 3D review pins in the scene: [{object, name, point, text}]."""
    found = []
    for ob in bpy.context.scene.objects:
        if "aif_pin_text" not in ob:
            continue
        found.append({"object": ob.name, "name": ob.get("aif_pin", ob.name),
                      "point": [round(float(v), 3) for v in ob.location],
                      "text": str(ob.get("aif_pin_text", ""))})
    found.sort(key=lambda item: item["name"])
    return found


def pin(x=0.0, y=0.0, z=0.0, text="", name=None, color="#ff3b30", size=0.05):
    """Idea 299: a 3D review pin: a small emissive marker at (x, y, z) with a comment
    stored in the scene (not rendered into the final picture: hide_render off, visible
    in viewport). Returns {object, name, point, text}."""
    import random as _random
    existing = pins()
    label = name or "Pin_{:02d}".format(len(existing) + 1)
    mat = bpy.data.materials.get("PinMaterial") or pbr("PinMaterial", color, roughness=0.4,
                                                        emission=color, strength=2.5,
                                                        )
    marker = add("sphere", mat, label, loc=(float(x), float(y), float(z)),
                 scale=(float(size), float(size), float(size)))
    marker["aif_pin"] = label
    marker["aif_pin_text"] = str(text)
    _random.random()
    return {"object": marker.name, "name": label,
            "point": [round(float(x), 3), round(float(y), 3), round(float(z), 3)],
            "text": str(text)}
