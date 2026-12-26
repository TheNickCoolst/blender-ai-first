# Wave 53 (ideas 301 to 310): pipeline and delivery. The commands (batch-variants,
# cost-report) are in extensions/ideas.py.
import hashlib
import json
import os
import stat
import zipfile

REFERENCE = """\
  export_web(path=None, draco=True)   idea 301: GLB (Draco when available) + model-viewer HTML snippet
  product_viewer(path=None, frames=12, width=280)   idea 302: 360 degree drag turntable HTML viewer
  brand_init(name="Brand", primary="#2c3e50", secondary="#e67e22", background="#f5f5f5", path=None)   idea 304: write brand.yaml
  brand_apply(path=None)   idea 304: apply brand.yaml to world, lights and Brand_* materials
  splat_rig(views=8, radius=None, height=None, path=None)   idea 305: ring of cameras + poses JSON for Gaussian splatting
  import_cad(path=None)   idea 306: STEP/IGES (Blender 5 importer), STL, OBJ, FBX, GLB import
  s3_sign(method, url, headers, payload_hash, access_key, secret_key, region, now=None)   idea 307: AWS SigV4 (pure Python)
  s3_upload(file=None, bucket=None, key=None, endpoint=None)   idea 307: PUT a file to S3/R2 with SigV4
  cost_report(session_dir=None)   idea 308: usage totals, tokens and cost estimate from usage-*.json
  usd_layer(path=None, prim="Scene", attributes=None, sublayers=None, export=True)   idea 309: non-destructive USD overlay layer
  repro_archive(out=None, files=None)   idea 310: deterministic zip (manifest, scene, files) with sha256
"""
_BRAND_KEYS = ("name", "primary", "secondary", "background", "accent", "font")


def export_web(path=None, draco=True, title=None):
    """Idea 301: web-ready export: GLB (Draco compression when the exporter has it) and a
    Three.js / model-viewer HTML snippet next to it (no network at export time; the HTML
    loads model-viewer from a CDN). Returns {glb, html, bytes, method, draco}."""
    path = os.path.abspath(path or os.path.join(_ideas_session_dir(), "web", "scene.glb"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    kwargs = {"filepath": path, "export_format": 'GLB', "export_apply": True}
    method, compressed = "gltf+glb", False
    try:
        if draco:
            kwargs["export_draco_mesh_compression_enable"] = True
        bpy.ops.export_scene.gltf(**kwargs)
        compressed = bool(draco)
        if draco:
            method = "gltf+glb draco"
    except Exception:  # noqa: BLE001 - no Draco or no glTF exporter option: plain GLB
        kwargs.pop("export_draco_mesh_compression_enable", None)
        try:
            bpy.ops.export_scene.gltf(**kwargs)
        except Exception as ex:  # noqa: BLE001
            raise RuntimeError("export_web: glTF export failed: {!s}".format(ex))
    name = os.path.basename(path)
    title = title or os.path.splitext(name)[0]
    page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<script type="module" src="https://unpkg.com/@google/model-viewer/dist/model-viewer.min.js"></script>
<style>html,body{{margin:0;height:100%;background:#15181d}} model-viewer{{width:100%;height:100%}}
.tip{{position:fixed;left:12px;bottom:10px;color:#aaa;font:12px system-ui}}</style></head>
<body>
<model-viewer src="{name}" camera-controls auto-rotate shadow-intensity="1" exposure="1"></model-viewer>
<div class="tip">three.js: import {{GLTFLoader}} from 'three/addons/loaders/GLTFLoader.js'; new GLTFLoader().load('{name}', g =&gt; scene.add(g.scene));</div>
</body></html>
""".format(title=title.replace("<", "&lt;"), name=name)
    html_path = os.path.splitext(path)[0] + ".html"
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return {"glb": path, "html": html_path, "bytes": os.path.getsize(path), "method": method,
            "draco": compressed}


def product_viewer(path=None, frames=12, width=280, height=None, subject=None,
                   name="ProductViewer"):
    """Idea 302: interactive 360 degree product viewer: renders `frames` small turntable
    pictures around the subject (largest mesh, or subject) and writes one HTML page
    where dragging left/right turns the product. Returns {html, frames, folder}."""
    scene = bpy.context.scene
    subj = _idea_named(subject) or _idea_largest_mesh()
    if subj is None:
        raise ValueError("product_viewer: no mesh object")
    box = _ideas_bbox(subj)
    center = Vector(((box[0] + box[3]) / 2.0, (box[1] + box[4]) / 2.0,
                     (box[2] + box[5]) / 2.0))
    extent = max(box[3] - box[0], box[4] - box[1], box[5] - box[2], 0.5)
    radius = extent * 1.9 + 0.6
    folder = os.path.dirname(os.path.abspath(path or os.path.join(
        _ideas_session_dir(), "product-viewer", "index.html")))
    os.makedirs(folder, exist_ok=True)
    if path is None:
        path = os.path.join(folder, "index.html")
    before = scene.camera
    previous_frame = scene.frame_current
    cam = camera((center.x, center.y - radius, center.z + extent * 0.25), tuple(center),
                 lens=45, name=name)
    scene.camera = cam
    files = []
    count = max(4, int(frames))
    try:
        for index in range(count):
            angle = 6.283185307 * index / count
            place = Vector((center.x + radius * math.sin(angle),
                            center.y - radius * math.cos(angle),
                            center.z + extent * 0.25))
            cam.location = place
            direction = (center - place).normalized()
            cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
            filename = "frame-{:02d}.png".format(index)
            aif_look(os.path.join(folder, filename), width=int(width), fast=True)
            files.append(filename)
    finally:
        scene.camera = before
        scene.frame_set(previous_frame)
        try:
            bpy.data.objects.remove(cam, do_unlink=True)
        except Exception:  # noqa: BLE001
            pass
    page = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{name}</title>
<style>body{{margin:0;background:#15181d;color:#ddd;font:13px system-ui;text-align:center}}
#stage{{margin:24px auto;width:{width}px;max-width:90vw}} img{{width:100%;border-radius:8px;cursor:grab;user-select:none}}
.hint{{opacity:.7}}</style></head>
<body><h2>{name}</h2>
<div id="stage"><img id="frame" src="{first}" draggable="false"></div>
<p class="hint">drag left / right to turn (360 deg, {count} views)</p>
<script>
const frames = {files};
const img = document.getElementById("frame");
let index = 0, startX = null, startIndex = 0;
function draw(){{ img.src = frames[((index % frames.length) + frames.length) % frames.length]; }}
img.addEventListener("pointerdown", e => {{ startX = e.clientX; startIndex = index; img.setPointerCapture(e.pointerId); img.style.cursor = "grabbing"; }});
img.addEventListener("pointermove", e => {{ if (startX === null) return; index = startIndex + Math.round((startX - e.clientX) / 12); draw(); }});
img.addEventListener("pointerup", e => {{ startX = null; img.style.cursor = "grab"; }});
</script></body></html>
""".format(name=name, width=int(width), first=files[0],
           count=count, files=json.dumps(files).replace("</", "<\\/"))
    with open(os.path.abspath(path), "w", encoding="utf-8") as fh:
        fh.write(page)
    return {"html": os.path.abspath(path), "frames": count, "folder": folder,
            "subject": subj.name}


def brand_init(name="Brand", primary="#2c3e50", secondary="#e67e22",
               background="#f5f5f5", accent="#16a085", path=None):
    """Idea 304: write a brand kit profile (brand.yaml) with name and the colors primary,
    secondary, background, accent. Returns {path, brand}."""
    path = os.path.abspath(path or os.path.join(os.getcwd(), "brand.yaml"))
    brand = {"name": str(name), "primary": str(primary), "secondary": str(secondary),
             "background": str(background), "accent": str(accent)}
    lines = ["# blender-ai-first brand kit (idea 304)",
             "# brand_apply() uses these colors for world, lights and Brand_* materials"]
    for key in _BRAND_KEYS:
        if key in brand:
            lines.append("{:s}: \"{:s}\"".format(key, brand[key]))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"path": path, "brand": brand}


def _idea_read_brand(path=None):
    """Read brand.yaml (simple key: value lines) from path, cwd or the session folder."""
    candidates = [path] if path else []
    candidates += [os.path.join(os.getcwd(), "brand.yaml"),
                   os.path.join(_ideas_session_dir(), "brand.yaml")]
    found = None
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            found = candidate
            break
    if found is None:
        raise FileNotFoundError("brand_apply: no brand.yaml (make one with brand_init())")
    brand = {}
    with open(found, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            value = value.strip().strip('"').strip("'")
            if key.strip() in _BRAND_KEYS:
                brand[key.strip()] = value
    brand["_path"] = found
    return brand


def brand_apply(path=None, strength=1.0):
    """Idea 304: apply the brand kit: world in `background`, a sun tinted `secondary`,
    and Brand_Primary / Brand_Secondary / Brand_Accent materials (assigned to the active
    object's material when there is one). Returns {brand, materials, world}."""
    brand = _idea_read_brand(path)
    background = brand.get("background", "#f5f5f5")
    primary = brand.get("primary", "#2c3e50")
    secondary = brand.get("secondary", "#e67e22")
    accent = brand.get("accent", "#16a085")
    world(background, 1.0)
    sun = bpy.data.objects.get("BrandSun")
    if sun is not None:
        bpy.data.objects.remove(sun, do_unlink=True)
    light("SUN", "BrandSun", 3.0 * float(strength), rot=(50.0, 0.0, 30.0), color=secondary)
    made = {}
    for key, color in (("Primary", primary), ("Secondary", secondary), ("Accent", accent)):
        mat_name = "Brand_" + key
        mat = bpy.data.materials.get(mat_name)
        if mat is None:
            mat = pbr(mat_name, color, roughness=0.5)
        else:
            bsdf = _idea_bsdf(mat)
            if bsdf is not None and not bsdf.inputs["Base Color"].is_linked:
                bsdf.inputs["Base Color"].default_value = _idea_hex_rgb(color) + (1.0,)
        made[key.lower()] = mat.name
    return {"brand": brand.get("name", ""), "path": brand["_path"], "materials": made,
            "world": background, "light": "BrandSun"}


def splat_rig(views=8, radius=None, height=None, path=None, objects=None, name="SplatCam",
              lens=35):
    """Idea 305: multi-view rig for 3D Gaussian Splatting: a ring of `views` cameras plus
    one top camera around the subject, each looking at the center, and a JSON file with
    all poses and the camera intrinsics (lens, 36 mm sensor). Returns {cameras, views,
    json, center}."""
    items = _ideas_objs(objects) or _ideas_objs()
    if not items:
        raise ValueError("splat_rig: no mesh objects")
    boxes = [_ideas_bbox(ob) for ob in items]
    lo = Vector((min(b[0] for b in boxes), min(b[1] for b in boxes), min(b[2] for b in boxes)))
    hi = Vector((max(b[3] for b in boxes), max(b[4] for b in boxes), max(b[5] for b in boxes)))
    center = (lo + hi) / 2.0
    extent = max(0.5, (hi - lo).length)
    ring = float(radius) if radius is not None else extent * 1.1
    high = float(height) if height is not None else center.z + extent * 0.35
    count = max(3, int(views))
    cameras = []
    poses = []
    for index in range(count):
        angle = 6.283185307 * index / count
        place = (center.x + ring * math.cos(angle), center.y + ring * math.sin(angle), high)
        cam = camera(place, tuple(center), lens=lens,
                     name="{:s}_{:02d}".format(name, index))
        cameras.append(cam.name)
        poses.append({"camera": cam.name, "location": [round(v, 4) for v in place],
                      "target": [round(v, 4) for v in center]})
    top = camera((center.x, center.y, high + ring), tuple(center), lens=lens,
                 name=name + "_Top")
    cameras.append(top.name)
    poses.append({"camera": top.name,
                  "location": [round(center.x, 4), round(center.y, 4), round(high + ring, 4)],
                  "target": [round(v, 4) for v in center]})
    path = os.path.abspath(path or os.path.join(_ideas_session_dir(), "splat_rig.json"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {"views": len(cameras), "intrinsics": {"lens_mm": float(lens), "sensor_mm": 36.0},
            "resolution": [int(bpy.context.scene.render.resolution_x),
                           int(bpy.context.scene.render.resolution_y)],
            "poses": poses}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    return {"cameras": cameras, "views": len(cameras), "json": path,
            "center": [round(v, 3) for v in center]}


def import_cad(path=None, name=None):
    """Idea 306: CAD import bridge: .step/.stp through Blender 5's wm.step_import, .stl,
    .obj, .fbx and .glb/.gltf through their importers. Returns {path, importer,
    objects}."""
    if path is None:
        raise ValueError("import_cad: give a file path (.step, .stl, .obj, .fbx, .glb)")
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("import_cad: no file {:s}".format(path))
    ending = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    importer = None
    try:
        if ending in (".step", ".stp"):
            importer = "wm.step_import"
            bpy.ops.wm.step_import(filepath=path)
        elif ending in (".iges", ".igs"):
            importer = "wm.iges_import"
            bpy.ops.wm.iges_import(filepath=path)
        elif ending == ".stl":
            importer = "wm.stl_import"
            bpy.ops.wm.stl_import(filepath=path)
        elif ending == ".obj":
            importer = "wm.obj_import"
            bpy.ops.wm.obj_import(filepath=path)
        elif ending == ".fbx":
            importer = "import_scene.fbx"
            bpy.ops.import_scene.fbx(filepath=path)
        elif ending in (".glb", ".gltf"):
            importer = "import_scene.gltf"
            bpy.ops.import_scene.gltf(filepath=path)
        else:
            raise ValueError("import_cad: {:s} is not a CAD or mesh format I know".format(
                ending))
    except AttributeError as ex:
        raise RuntimeError("import_cad: this Blender has no {:s} importer ({!s}); convert "
                           "the file to STL, OBJ or GLB".format(ending, ex))
    new = [ob for ob in bpy.data.objects if ob not in before]
    if name:
        for index, ob in enumerate(new):
            ob.name = "{:s}{:s}".format(name, "" if index == 0 else "_{:d}".format(index))
    return {"path": path, "importer": importer, "objects": [ob.name for ob in new],
            "count": len(new)}


def _idea_hmac(key, text):
    import hmac
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).digest()


def s3_sign(method, url, headers, payload_hash, access_key, secret_key, region,
            service="s3", now=None):
    """Idea 307: AWS Signature Version 4 for one request (pure Python, no network). url:
    full URL; headers: extra headers (host and x-amz-date are added); payload_hash: hex
    sha256 of the body ("UNSIGNED-PAYLOAD" for streaming). Returns the signed headers
    dict."""
    import datetime
    import urllib.parse
    from email.utils import formatdate
    when = now or datetime.datetime.now(datetime.timezone.utc)
    amz_date = when.strftime("%Y%m%dT%H%M%SZ")
    day = when.strftime("%Y%m%d")
    parsed = urllib.parse.urlsplit(url)
    host = parsed.netloc
    canonical_uri = urllib.parse.quote(urllib.parse.unquote(parsed.path) or "/", safe="/-_.~")
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    canonical_query = "&".join("{:s}={:s}".format(
        urllib.parse.quote(key, safe="-_.~"), urllib.parse.quote(value, safe="-_.~"))
        for key, value in sorted(pairs))
    signed = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    signed.update({key.lower(): str(value).strip() for key, value in (headers or {}).items()})
    names = sorted(signed)
    canonical_headers = "".join("{:s}:{:s}\n".format(key, signed[key]) for key in names)
    signed_headers = ";".join(names)
    canonical_request = "\n".join([method.upper(), canonical_uri, canonical_query,
                                   canonical_headers, signed_headers, payload_hash])
    scope = "{:s}/{:s}/{:s}/aws4_request".format(day, region, service)
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope,
                         hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()])
    key = ("AWS4" + secret_key).encode("utf-8")
    for part in (day, region, service, "aws4_request"):
        key = _idea_hmac(key, part)
    signature = __import__("hmac").new(key, to_sign.encode("utf-8"),
                                       hashlib.sha256).hexdigest()
    authorization = ("AWS4-HMAC-SHA256 Credential={:s}/{:s}, SignedHeaders={:s}, "
                     "Signature={:s}".format(access_key, scope, signed_headers, signature))
    result = {key: value for key, value in signed.items() if key != "host"}
    result["Authorization"] = authorization
    result["Date"] = formatdate(usegmt=True)
    return result


def s3_upload(file=None, bucket=None, key=None, endpoint=None, region=None,
              access_key=None, secret_key=None, content_type="application/octet-stream",
              timeout=60):
    """Idea 307: upload one file to S3 or Cloudflare R2 with SigV4 (PUT). Reads the keys
    from access_key / secret_key or AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY, the bucket
    from bucket or S3_BUCKET, the endpoint from endpoint or S3_ENDPOINT. Returns {url,
    status, bytes, etag}."""
    import urllib.request
    file = os.path.abspath(file)
    bucket = bucket or os.environ.get("S3_BUCKET")
    access_key = access_key or os.environ.get("AWS_ACCESS_KEY_ID")
    secret_key = secret_key or os.environ.get("AWS_SECRET_ACCESS_KEY")
    region = region or os.environ.get("AWS_REGION") or "us-east-1"
    endpoint = (endpoint or os.environ.get("S3_ENDPOINT") or
                "https://s3.{:s}.amazonaws.com".format(region)).rstrip("/")
    if not bucket or not access_key or not secret_key:
        raise ValueError("s3_upload: give bucket, access_key and secret_key (or S3_BUCKET, "
                         "AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY)")
    key = key or os.path.basename(file)
    with open(file, "rb") as fh:
        payload = fh.read()
    url = "{:s}/{:s}/{:s}".format(endpoint, bucket, key.lstrip("/"))
    if endpoint.endswith(".r2.cloudflarestorage.com"):
        url = "{:s}/{:s}/{:s}".format(endpoint, bucket, key.lstrip("/"))
    digest = hashlib.sha256(payload).hexdigest()
    signed = s3_sign("PUT", url, {"content-type": content_type}, digest, access_key,
                     secret_key, region)
    headers = {"Content-Type": content_type, "x-amz-content-sha256": digest,
               "x-amz-date": signed["x-amz-date"], "Authorization": signed["Authorization"]}
    request = urllib.request.Request(url, data=payload, method="PUT", headers=headers)
    with urllib.request.urlopen(request, timeout=float(timeout)) as response:
        return {"url": url, "status": int(response.status), "bytes": len(payload),
                "etag": response.headers.get("ETag", "")}


def cost_report(session_dir=None):
    """Idea 308: cost and efficiency report: sums the usage-<pid>.json files of the
    session folder (commands, written, read, pictures, pixels, requests) and estimates
    tokens and USD. Returns a dict."""
    folder = session_dir or os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.expanduser(
        "~/.blender-ai-first")
    keys = ("commands", "written", "read", "pictures", "pixels", "requests")
    totals = {key: 0 for key in keys}
    files = 0
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    for name in names:
        if not (name.startswith("usage-") and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        files += 1
        for key in keys:
            totals[key] += int(data.get(key, 0) or 0)
    # Rough estimate: 4 characters per token, ~850 tokens per picture; USD 3 per 1M tokens.
    tokens = round((totals["written"] + totals["read"]) / 4.0 + totals["pictures"] * 850)
    usd = round(tokens / 1000000.0 * 3.0, 4)
    report = dict(totals)
    report.update({"folder": folder, "files": files, "estimated_tokens": tokens,
                   "estimated_usd": usd,
                   "pixels_per_picture": round(totals["pixels"] / float(
                       max(1, totals["pictures"])), 1)})
    return report


def usd_layer(path=None, prim="Scene", attributes=None, sublayers=None, export=True,
              name=None):
    """Idea 309: non-destructive USD layering: exports the scene to a base .usda (when
    Blender's USD exporter is there) and writes an overlay .usda that sublayers the base
    and any further sublayers and sets custom attributes on `prim`; the base stays
    untouched. Returns {usda, base, sublayers, exported}."""
    if path:
        path = os.path.abspath(path)
        folder = os.path.dirname(path)
        main = path if path.endswith(".usda") else os.path.join(folder, "scene.usda")
    else:
        folder = os.path.join(_ideas_session_dir(), "usd")
        main = os.path.join(folder, "scene.usda")
    os.makedirs(folder, exist_ok=True)
    base_name = os.path.splitext(os.path.basename(main))[0] + "_base.usda"
    base_path = os.path.join(folder, base_name)
    exported = False
    if export:
        try:
            bpy.ops.wm.usd_export(filepath=base_path, export_materials=True,
                                  generate_preview_surface=True)
            exported = os.path.exists(base_path)
        except Exception:  # noqa: BLE001 - no USD exporter in this build
            exported = os.path.exists(base_path)
    if not os.path.exists(base_path):
        with open(base_path, "w", encoding="utf-8") as fh:
            fh.write('#usda 1.0\n(\n    doc = "base layer of {:s}"\n)\n'.format(
                os.path.basename(main)))
    layers = [base_name] + [(item if item.endswith(".usda") else item + ".usda")
                            for item in (sublayers or [])]
    lines = ["#usda 1.0", "(", "    subLayers = ["]
    lines += ["        @{:s}@{:s}".format(item, "," if index + 1 < len(layers) else "")
              for index, item in enumerate(layers)]
    lines += ["    ]", ")", ""]
    if name:
        lines.insert(1, "    doc = \"{:s}\"".format(str(name).replace('"', "'")))
        lines.insert(1, "(")
        lines.insert(2, "    doc = \"{:s}\"".format(str(name).replace('"', "'")))
        lines.pop(1)
        lines[0:4] = ["#usda 1.0", "(", "    doc = \"{:s}\"".format(str(name).replace('"', "'")),
                      "    subLayers = ["]
        lines = [line for idx, line in enumerate(lines)
                 if not (idx > 3 and line == ")" and lines[idx - 1] == "(")]
        lines = ["#usda 1.0", "(", "    doc = \"{:s}\"".format(str(name).replace('"', "'")),
                 "    subLayers = ["]
        lines += ["        @{:s}@{:s}".format(item, "," if index + 1 < len(layers) else "")
                  for index, item in enumerate(layers)]
        lines += ["    ]", ")", ""]
    lines += ["over \"{:s}\"".format(prim), "{"]
    for key, value in (attributes or {}).items():
        if isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, (int, float)):
            text = str(value)
        else:
            text = "\"{:s}\"".format(str(value).replace('"', "'"))
        lines.append("    custom {:s} = {:s}".format(key, text))
    lines += ["}", ""]
    with open(main, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return {"usda": main, "base": base_path, "sublayers": layers, "exported": exported}


def _idea_scene_summary():
    scene = bpy.context.scene
    return {"blender": bpy.app.version_string, "scene": scene.name,
            "frame_range": [int(scene.frame_start), int(scene.frame_end)],
            "fps": round(scene.render.fps / scene.render.fps_base, 3),
            "resolution": [int(scene.render.resolution_x), int(scene.render.resolution_y)],
            "engine": scene.render.engine,
            "camera": scene.camera.name if scene.camera else None,
            "objects": sorted([{"name": ob.name, "type": ob.type} for ob in scene.objects],
                              key=lambda item: item["name"])}


def repro_archive(out=None, files=None):
    """Idea 310: deterministic reproduction archive: a zip with manifest.json (Blender
    version, scene summary, file list), every given file (under its base name) and the
    scene summary; entry order, timestamps (1980-01-01) and compression are fixed, so the
    same input gives the same sha256. Returns {path, sha256, bytes, files}."""
    out = os.path.abspath(out or os.path.join(_ideas_session_dir(), "repro",
                                              "scene-repro.zip"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    entries = {}
    for item in (files or []):
        item_path = os.path.abspath(item)
        if not os.path.isfile(item_path):
            continue
        base = os.path.basename(item_path)
        stem, ending = os.path.splitext(base)
        name = base
        while name in entries:
            stem += "_"
            name = stem + ending
        with open(item_path, "rb") as fh:
            entries[name] = fh.read()
    manifest = {"format": "blender-ai-first repro v1", "scene": _idea_scene_summary(),
                "files": sorted(entries)}
    entries["manifest.json"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode(
        "utf-8")
    with open(out, "wb") as raw:
        with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for name in sorted(entries):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.create_system = 3
                zf.writestr(info, entries[name], compress_type=zipfile.ZIP_DEFLATED,
                            compresslevel=9)
    with open(out, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    return {"path": out, "sha256": digest, "bytes": os.path.getsize(out),
            "files": sorted(entries)}
