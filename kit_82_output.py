"""kit_82_output.py (kit part, loaded with the other kit_*.py parts).

Delivery: social sizes, 360, stereo, passes, watermark, tone, product sheet, grade, thumbnail, inbetween.
"""

# -----------------------------------------------------------------------------
# Wave 38, delivery: sizes for where the film goes, 360 and stereo, passes, a watermark,
# a product sheet, the tone of the picture, LUTs, thumbnails, frames in between.

# Sizes of the picture by where it goes: (width, height).
SOCIAL = {"youtube": (1920, 1080), "short": (1080, 1920), "reel": (1080, 1920),
          "story": (1080, 1920), "tiktok": (1080, 1920), "square": (1080, 1080),
          "portrait": (1080, 1350), "x": (1600, 900), "cinema": (2048, 858)}


def social(kind, fit=True):
    """The size of the picture for where it goes: youtube 1920x1080, short reel story tiktok
    1080x1920, square 1080x1080, portrait 1080x1350 (a feed), x 1600x900, cinema 2048x858; or
    a ratio "4:5", the width kept. fit: frame() the subjects again (a wide picture turned tall
    cuts them). Returns [width, height]."""
    scene = bpy.context.scene
    render = scene.render
    ratio = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*", str(kind))
    if ratio and float(ratio.group(1)) > 0 and float(ratio.group(2)) > 0:
        width = render.resolution_x
        height = max(2, round(width * float(ratio.group(2)) / float(ratio.group(1)) / 2) * 2)
    elif kind in SOCIAL:
        width, height = SOCIAL[kind]
    else:
        raise ValueError("social: {:s} or a ratio like \"4:5\", not {!r}".format(
            " ".join(SOCIAL), kind))
    render.resolution_x, render.resolution_y = width, height
    render.pixel_aspect_x = render.pixel_aspect_y = 1.0
    cam = scene.camera
    if cam is not None and cam.type == 'CAMERA':
        cam.data.sensor_fit = 'AUTO'
        if fit and cam.data.type != 'PANO':
            with contextlib.suppress(ValueError):
                frame()
    return [width, height]


_PANORAMAS = {"equirect": 'EQUIRECTANGULAR', "dome": 'FISHEYE_EQUISOLID',
              "mirrorball": 'MIRRORBALL'}


def camera_360(kind="equirect", loc=None, cam=None):
    """The camera sees all around: kind equirect (a 2:1 picture for 360 players and VR
    headsets, level with the horizon), dome (a fisheye of 180 degrees looking up, for a
    planetarium), mirrorball; loc: where it stands (None: where it is). Cycles renders it: the
    engine becomes Cycles. kind None: a lens again. Returns the camera."""
    scene = bpy.context.scene
    cam = _object_of(cam) if cam is not None else scene.camera
    if cam is None:
        cam = camera(loc or (0, 0, 1.6), (0, 1, loc[2] if loc else 1.6))
    if cam.type != 'CAMERA':
        raise ValueError("camera_360: {:s} is no camera".format(cam.name))
    if kind is None:
        cam.data.type = 'PERSP'
        for con in cam.constraints:
            con.mute = False
        return cam
    if kind not in _PANORAMAS:
        raise ValueError("camera_360: kind is {:s} or None, not {!r}".format(
            " ".join(_PANORAMAS), kind))
    if loc is not None:
        cam.location = loc
    bpy.context.view_layer.update()
    # Where it looked stays the middle of the picture, the horizon level: its aim is let go.
    aim = _aim(cam)
    place = cam.matrix_world.translation
    look = (aim - place) if aim is not None else cam.matrix_world.to_3x3() @ Vector((0, 0, -1))
    for con in cam.constraints:
        con.mute = True
    yaw = math.atan2(look.y, look.x) - math.pi / 2 if look.xy.length > 1e-6 else 0.0
    cam.rotation_mode = 'XYZ'
    cam.rotation_euler = (0.0, 0.0, 0.0) if kind == "dome" else (math.pi / 2, 0.0, yaw)
    data = cam.data
    data.type = 'PANO'
    data.panorama_type = _PANORAMAS[kind]
    if kind == "dome":
        data.fisheye_fov = math.pi
    scene.render.engine = 'CYCLES'
    render = scene.render
    if kind == "equirect":
        render.resolution_y = max(2, round(render.resolution_x / 4) * 2)
    else:
        render.resolution_y = render.resolution_x
    return cam


_STEREO = {"side": 'SIDEBYSIDE', "over": 'TOPBOTTOM', "anaglyph": 'ANAGLYPH'}


def stereo(mode="side", eyes=0.065, focus=None):
    """A picture for each eye in one file: mode side (left and right side by side, twice as
    wide), over (left over right, twice as high), anaglyph (red and cyan glasses); eyes: their
    distance in meters; focus: the distance they meet at, what stands there is on the screen
    (None: the subjects). With camera_360() a stereo panorama. mode None: one picture again.
    Returns the size of the file [width, height]."""
    scene = bpy.context.scene
    render = scene.render
    image = render.image_settings
    if mode is None:
        render.use_multiview = False
        return _file_size(scene)
    if mode not in _STEREO:
        raise ValueError("stereo: mode is {:s} or None, not {!r}".format(" ".join(_STEREO),
                                                                          mode))
    cam = scene.camera
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("stereo: no camera: camera(loc, target) first")
    render.use_multiview = True
    render.views_format = 'STEREO_3D'
    image.views_format = 'STEREO_3D'
    shape = image.stereo_3d_format
    shape.display_mode = _STEREO[mode]
    if mode != "anaglyph":
        shape.use_squeezed_frame = False
    if mode == "side":
        shape.use_sidebyside_crosseyed = False
    data = cam.data
    data.stereo.interocular_distance = float(eyes)
    data.stereo.convergence_mode = 'OFFAXIS'
    if focus is None:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        subjects = _subjects(scene, depsgraph)
        if subjects:
            boxes = [_bounds(ob, depsgraph) for ob in subjects]
            middle = sum(((low + high) / 2 for low, high in boxes), Vector()) / len(boxes)
            focus = (middle - cam.matrix_world.translation).length
    if focus is not None:
        data.stereo.convergence_distance = max(0.01, float(focus))
    return _file_size(scene)


def _file_size(scene):
    """[width, height] of the file a render writes: twice as wide or high in stereo."""
    render = scene.render
    size = render.resolution_percentage / 100
    width, height = int(render.resolution_x * size), int(render.resolution_y * size)
    if render.use_multiview and render.views_format == 'STEREO_3D' and \
            render.image_settings.views_format == 'STEREO_3D':
        shape = render.image_settings.stereo_3d_format
        if shape.display_mode == 'SIDEBYSIDE' and not shape.use_squeezed_frame:
            width *= 2
        elif shape.display_mode == 'TOPBOTTOM' and not shape.use_squeezed_frame:
            height *= 2
    return [width, height]


# The passes by name, the settings of the view layer that make them.
_PASSES = {"depth": ("use_pass_z",), "mist": ("use_pass_mist",),
           "normal": ("use_pass_normal",), "position": ("use_pass_position",),
           "vector": ("use_pass_vector",), "ao": ("use_pass_ambient_occlusion",),
           "diffuse": ("use_pass_diffuse_color",), "glossy": ("use_pass_glossy_color",),
           "emission": ("use_pass_emit",), "shadow": ("use_pass_shadow",),
           "index": ("use_pass_object_index",), "material": ("use_pass_material_index",),
           "uv": ("use_pass_uv",),
           "cryptomatte": ("use_pass_cryptomatte_object", "use_pass_cryptomatte_material")}


def passes(*names, clear=False):
    """Render passes beside the picture, for compositing elsewhere: still FILE.exr writes them
    all into one multilayer EXR. depth mist normal position vector ao diffuse glossy emission
    shadow index material uv cryptomatte (objects and materials); EEVEE has no index, material
    and uv. clear: none but the picture first. Returns those that are on."""
    layer = bpy.context.view_layer
    unknown = [name for name in names if name not in _PASSES]
    if unknown:
        raise ValueError("passes: {:s}, not {!r}".format(" ".join(_PASSES), unknown[0]))
    if clear:
        for settings in _PASSES.values():
            for setting in settings:
                if hasattr(layer, setting):
                    setattr(layer, setting, False)
    for name in names:
        for setting in _PASSES[name]:
            if hasattr(layer, setting):
                setattr(layer, setting, True)
    return _passes_on(layer)


def _passes_on(layer):
    """The names of the passes that are on."""
    return [name for name, settings in _PASSES.items()
            if any(getattr(layer, setting, False) for setting in settings)]


def exr_channels(path):
    """The channels of an EXR file as compositing programs list them, read from its header:
    ["ViewLayer.Combined.A", ..., "ViewLayer.Depth.Z"]."""
    import struct
    with open(path, "rb") as fh:
        data = fh.read(1 << 20)
    if data[:4] != b"\x76\x2f\x31\x01":
        raise ValueError("{:s} is no EXR file".format(path))
    multipart = bool(struct.unpack("<I", data[4:8])[0] & 0x1000)
    at, found = 8, []
    while at < len(data):
        if data[at] == 0:
            # The end of a header: of the file, or of a part, more after it.
            at += 1
            if not multipart or at >= len(data) or data[at] == 0:
                break
            continue
        end = data.index(b"\0", at)
        kind_end = data.index(b"\0", end + 1)
        kind = data[end + 1:kind_end]
        size = struct.unpack("<i", data[kind_end + 1:kind_end + 5])[0]
        value = data[kind_end + 5:kind_end + 5 + size]
        at = kind_end + 5 + size
        if kind == b"chlist":
            spot = 0
            while spot < len(value) and value[spot] != 0:
                stop = value.index(b"\0", spot)
                found.append(value[spot:stop].decode("utf-8", "replace"))
                spot = stop + 1 + 16
    return found


_CORNERS = {"top left": ("LEFT", "TOP"), "top right": ("RIGHT", "TOP"),
            "bottom left": ("LEFT", "BOTTOM"), "bottom right": ("RIGHT", "BOTTOM")}


def watermark(text=None, image=None, corner="bottom right", size=0.04, opacity=0.6):
    """A mark on every frame of the video: text, or an image file (a logo, its alpha kept), in
    a corner (top left, top right, bottom left, bottom right); size: of the letters or the
    image's height, a share of the picture's; opacity 0 to 1. video puts it over the frames,
    as the titles; neither text nor image: none. Returns the titles."""
    scene = bpy.context.scene
    if corner not in _CORNERS:
        raise ValueError("watermark: corner is {:s}, not {!r}".format(
            ", ".join(_CORNERS), corner))
    if not 0 < float(opacity) <= 1 or not 0 < float(size) < 1:
        raise ValueError("watermark: opacity over 0 to 1, size a share of the picture 0 to 1")
    if image is not None and not os.path.isfile(image):
        raise ValueError("watermark: no file {:s}".format(os.path.abspath(image)))
    if text is not None and image is not None:
        raise ValueError("watermark: text or image, not both")
    have = [item for item in _title_list(scene) if item["kind"] != "watermark"]
    if text is not None or image is not None:
        have.append({"kind": "watermark", "start": scene.frame_start, "frames": 0,
                     "text": "" if text is None else str(text),
                     "image": "" if image is None else os.path.abspath(image),
                     "corner": corner, "size": float(size), "opacity": float(opacity)})
    scene["aif_titles"] = have
    return have


def tone(look="none", transform="AgX", exposure=None):
    """How the light of the render becomes the colors of the picture: transform AgX (soft
    highlights), Filmic, Standard (the colors as they are, flat), Khronos PBR Neutral
    (products, colors kept), ACES (Blender 5); look of AgX or Filmic: punchy, greyscale, base,
    high, low, very high, very low, medium high, medium low contrast; exposure in stops.
    Returns [transform, look]."""
    settings = bpy.context.scene.view_settings
    transforms = _enum_choices(settings, "view_transform")
    chosen = next((name for name in transforms if name.lower() == str(transform).lower()),
                  None) or next((name for name in transforms
                                 if name.lower().startswith(str(transform).lower())), None)
    if chosen is None:
        raise ValueError("tone: transform is {:s}, not {!r}".format(", ".join(transforms),
                                                                     transform))
    settings.view_transform = chosen
    looks = _enum_choices(settings, "look")
    want = str(look).lower().replace(" contrast", "").strip()
    name = None
    for item in looks:
        short = item.split(" - ", 1)[-1].lower().replace(" contrast", "").strip()
        if short == want or item.lower() == str(look).lower():
            name = item
            break
    if name is None:
        shown = sorted({item.split(" - ", 1)[-1].lower().replace(" contrast", "")
                        for item in looks})
        raise ValueError("tone: look of {:s} is {:s}, not {!r}".format(
            chosen, ", ".join(shown), look))
    settings.look = name
    if exposure is not None:
        settings.exposure = float(exposure)
    return [settings.view_transform, settings.look]


def _enum_choices(owner, prop):
    """The values an enum takes now, also one whose values come from a file (color
    management): Blender names them when it refuses one that is none."""
    try:
        setattr(owner, prop, "\x7f")
    except TypeError as error:
        return re.findall(r"'([^']*)'", str(error).split("not found in", 1)[-1])
    return []


# Product sheet: the views by name, the direction the camera looks from (the front faces -Y).
_VIEWS = {"front": (0, -1, 0), "back": (0, 1, 0), "left": (-1, 0, 0), "right": (1, 0, 0),
          "top": (0, 0, 1), "three-quarter": (1, -1, 0.7)}


def product_sheet(ob, path, views=("front", "right", "back", "three-quarter", "left", "top"),
                  size=480, title=None, background="#ffffff", columns=3):
    """One picture of ob from several sides at the same scale, each named, a title over them:
    for a shop page, or to see a model all round at once. views: front back left right top
    three-quarter; size: pixels a view; the scene's lights and engine, ob alone. .png or .jpg.
    Returns [width, height]."""
    import numpy as np
    import tempfile
    ob = _object_of(ob)
    unknown = [view for view in views if view not in _VIEWS]
    if unknown or not views:
        raise ValueError("product_sheet: views are {:s}, not {!r}".format(" ".join(_VIEWS),
                                                                           unknown or views))
    if os.path.splitext(path)[1].lower() not in (".png", ".jpg", ".jpeg"):
        raise ValueError("product_sheet: a .png or .jpg file, not {:s}".format(path))
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    low, high = _bounds(ob, depsgraph)
    middle, radius = (low + high) / 2, max(1e-3, (high - low).length / 2)
    keep = {ob.name} | {child.name for child in _descendants(ob)}
    hidden = [(other, "hide_render", True) for other in scene.objects
              if other.name not in keep and other.type not in ('LIGHT', 'CAMERA') and
              not other.hide_render]
    data = bpy.data.cameras.new("Sheet")
    holder = bpy.data.objects.new("Sheet", data)
    scene.collection.objects.link(holder)
    data.type = 'ORTHO'
    data.ortho_scale = radius * 2.15
    data.clip_end = radius * 20
    render = scene.render
    cells = []
    try:
        with tempfile.TemporaryDirectory() as folder, _png(render.image_settings), _changed(
                hidden + [(scene, "camera", holder), (render, "resolution_x", size),
                          (render, "resolution_y", size), (render, "resolution_percentage", 100),
                          (render, "film_transparent", True), (render, "use_multiview", False),
                          (render.image_settings, "color_mode", 'RGBA')]):
            for view in views:
                way = Vector(_VIEWS[view]).normalized()
                holder.location = middle + way * radius * 6
                if view == "top":
                    holder.rotation_euler = (0.0, 0.0, 0.0)
                else:
                    holder.rotation_euler = (-way).to_track_quat('-Z', 'Y').to_euler()
                render.filepath = os.path.join(folder, view + ".png")
                _render_still()
                cells.append(aif_pixels(render.filepath))
    finally:
        bpy.data.objects.remove(holder, do_unlink=True)
        bpy.data.cameras.remove(data)
    paper = np.array(_srgb_tuple(col(background)), dtype=np.float32)
    columns = max(1, min(columns, len(cells)))
    rows = math.ceil(len(cells) / columns)
    gap, band, label = size // 16, (size // 5 if title else size // 16), size // 10
    width = columns * size + (columns + 1) * gap
    height = band + rows * (size + label) + rows * gap
    sheet = np.empty((height, width, 3), dtype=np.float32)
    sheet[:] = paper
    texts = []
    if title:
        texts.append((str(title), size * 0.09, (0.5, 1 - band * 0.55 / height),
                      ("CENTER", "CENTER")))
    ink = "#202020" if sum(paper) > 1.5 else "#f0f0f0"
    for index, (cell, view) in enumerate(zip(cells, views)):
        x = gap + (index % columns) * (size + gap)
        y = band + (index // columns) * (size + label + gap)
        alpha = cell[:, :, 3:4]
        sheet[y:y + size, x:x + size] = cell[:, :, :3] * alpha + paper * (1 - alpha)
        texts.append((view, size * 0.05, ((x + size / 2) / width,
                                          1 - (y + size + label * 0.45) / height),
                      ("CENTER", "CENTER")))
    return _picture_with_text(sheet, path, texts, ink)


def _picture_with_text(pixels, path, texts, color="#ffffff", shadow=False, box=None):
    """pixels (top row first) into path, .png or .jpg, with texts [(text, size in pixels,
    (x, y) 0-1 from the bottom left, (anchor x, anchor y))] by the sequencer. Returns
    [width, height]."""
    import tempfile
    height, width = pixels.shape[:2]
    if not texts:
        aif_save_image(pixels, path, quality=92)
        return [width, height]
    scene = bpy.data.scenes.new("Text")
    try:
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "picture.png")
            aif_save_image(pixels, source)
            render = scene.render
            render.resolution_x, render.resolution_y = width, height
            render.resolution_percentage = 100
            scene.view_settings.view_transform = 'Standard'
            scene.frame_start = scene.frame_end = 1
            strips = _strips(scene.sequence_editor_create())
            strips.new_image("Picture", source, 1, 1)
            for number, (text, size, where, anchor) in enumerate(texts):
                words = _strip_new(strips, "Text {:d}".format(number + 1), 'TEXT', number + 2,
                                   1, 1)
                _strip_text(words, text, size, color, where, anchor, box=box)
                words.use_shadow = bool(shadow)
            image = render.image_settings
            if hasattr(image, "media_type"):
                image.media_type = 'IMAGE'
            image.file_format = 'PNG'
            image.color_mode = 'RGB'
            render.filepath = os.path.join(folder, "####")
            # An animation of one frame: a still renders the frame of another scene.
            bpy.ops.render.render(animation=True, scene=scene.name)
            done = aif_pixels(os.path.join(folder, "0001.png"))[:, :, :3]
    finally:
        bpy.data.scenes.remove(scene)
    aif_save_image(done, path, quality=92)
    return [width, height]


def _cube_read(path):
    """(table, low, high) of a 3D .cube LUT file: table[b][g][r] -> (r, g, b) as numpy."""
    import numpy as np
    size, rows = None, []
    low, high = [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            words = line.split()
            if not words or words[0].startswith("#"):
                continue
            key = words[0].upper()
            if key == "LUT_3D_SIZE":
                size = int(words[1])
            elif key == "LUT_1D_SIZE":
                raise ValueError("{:s}: a 1D LUT; grade takes 3D .cube files".format(path))
            elif key == "DOMAIN_MIN":
                low = [float(v) for v in words[1:4]]
            elif key == "DOMAIN_MAX":
                high = [float(v) for v in words[1:4]]
            elif key[0].isdigit() or key[0] in "-.":
                rows.append([float(v) for v in words[:3]])
    if size is None or size < 2 or len(rows) != size ** 3:
        raise ValueError("{:s}: no 3D LUT (LUT_3D_SIZE N and N*N*N lines of r g b), found {:d} "
                         "lines for size {!r}".format(path, len(rows), size))
    table = np.array(rows, dtype=np.float32).reshape(size, size, size, 3)
    return table, np.array(low, dtype=np.float32), np.array(high, dtype=np.float32)


def _cube_apply(rgb, table, low, high):
    """rgb (..., 3) through the LUT, trilinear between its points."""
    import numpy as np
    n = table.shape[0]
    spot = np.clip((rgb - low) / np.maximum(high - low, 1e-6), 0.0, 1.0) * (n - 1)
    first = np.minimum(np.floor(spot).astype(np.int64), n - 2)
    part = spot - first
    r, g, b = first[..., 0], first[..., 1], first[..., 2]
    fr, fg, fb = part[..., 0:1], part[..., 1:2], part[..., 2:3]

    def at(db, dg, dr):
        return table[b + db, g + dg, r + dr]
    near = (at(0, 0, 0) * (1 - fr) + at(0, 0, 1) * fr) * (1 - fg) + \
        (at(0, 1, 0) * (1 - fr) + at(0, 1, 1) * fr) * fg
    far = (at(1, 0, 0) * (1 - fr) + at(1, 0, 1) * fr) * (1 - fg) + \
        (at(1, 1, 0) * (1 - fr) + at(1, 1, 1) * fr) * fg
    return near * (1 - fb) + far * fb


def _pictures_of(source):
    """[(name, path)] of a picture file or of the frames in a folder."""
    if os.path.isdir(source):
        return [(name, os.path.join(source, name)) for name in _frames_of_scene(source)]
    if not os.path.isfile(source):
        raise FileNotFoundError("no picture or folder {:s}".format(source))
    return [(os.path.basename(source), source)]


def aif_grade(source, out, lut, strength=1.0):
    """The colors of rendered pictures through a 3D LUT (.cube, as color graders and cameras
    make them), strength 0 to 1 mixes it in; source a folder of frames (out: a folder, the same
    names) or a picture (out: a file). Alpha kept. Returns how many pictures."""
    import numpy as np
    if not 0 <= float(strength) <= 1:
        raise ValueError("grade: strength is 0 to 1, not {!r}".format(strength))
    table, low, high = _cube_read(lut)
    pictures = _pictures_of(source)
    many = os.path.isdir(source)
    if many:
        os.makedirs(out, exist_ok=True)
    for name, path in pictures:
        pixels = aif_pixels(path)
        rgb = pixels[:, :, :3]
        graded = _cube_apply(rgb, table, low, high)
        pixels = pixels.copy()
        pixels[:, :, :3] = rgb + (graded - rgb) * float(strength)
        target = os.path.join(out, os.path.splitext(name)[0] + ".png") if many else out
        aif_save_image(np.clip(pixels, 0, 1) if target.lower().endswith(".png") else
                       np.clip(pixels[:, :, :3], 0, 1), target)
    return len(pictures)


def _resize(pixels, width, height):
    """Bilinear resize of (h, w, c) pixels, smaller or larger."""
    import numpy as np
    tall, wide = pixels.shape[:2]
    ys = np.clip((np.arange(height) + 0.5) * tall / height - 0.5, 0, tall - 1)
    xs = np.clip((np.arange(width) + 0.5) * wide / width - 0.5, 0, wide - 1)
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    y1, x1 = np.minimum(y0 + 1, tall - 1), np.minimum(x0 + 1, wide - 1)
    fy, fx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    top = pixels[y0][:, x0] * (1 - fx) + pixels[y0][:, x1] * fx
    bottom = pixels[y1][:, x0] * (1 - fx) + pixels[y1][:, x1] * fx
    return top * (1 - fy) + bottom * fy


def _picture_score(pixels):
    """How much a picture has to see: contrast, color and sharp edges; 0 when it is about
    one color (a title card, a fade) or dark or blown out."""
    import numpy as np
    rgb = _shrink(pixels[:, :, :3], 160)
    light = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    mean = float(light.mean())
    if mean < 0.08 or mean > 0.92 or float(light.std()) < 0.03:
        return 0.0
    color = float((rgb.max(axis=2) - rgb.min(axis=2)).mean())
    edges = float(np.abs(np.diff(light, axis=0)).mean() + np.abs(np.diff(light, axis=1)).mean())
    return float(light.std()) + 0.5 * color + 2.0 * edges


def aif_thumbnail(source, path, frame=None, title=None, size=(1280, 720)):
    """A picture that stands for the film: the frame of source (a folder of frames or a video
    file) with the most to see (contrast, color, sharp edges; no title card, nothing dark or
    blown out), or frame N; cut from its middle to size, title in large letters at the bottom
    left. Returns [frame, width, height]."""
    import tempfile
    width, height = (int(v) for v in size)
    with tempfile.TemporaryDirectory() as folder:
        if os.path.isfile(source):
            _paths, length = _video_stills(source, [1], folder)
            picks = [frame] if frame else sorted({1 + round(i * (length - 1) / 23)
                                                  for i in range(24)})
            paths, _length = _video_stills(source, picks, folder)
            found = list(zip(picks, paths))
        else:
            names = _frames_of_scene(source)
            numbers = [int(_FRAME_FILE.fullmatch(name).group(1)) for name in names]
            if frame is not None:
                if frame not in numbers:
                    raise ValueError("thumbnail: no frame {:d} in {:s}".format(frame, source))
                chosen = [numbers.index(frame)]
            else:
                chosen = sorted({round(i * (len(names) - 1) / 23) for i in range(24)})
            found = [(numbers[i], os.path.join(source, names[i])) for i in chosen]
        scored = [(_picture_score(aif_pixels(p)), number, p) for number, p in found]
        best = max(scored, key=lambda item: (item[0], -item[1]))
        pixels = aif_pixels(best[2])[:, :, :3]
    tall, wide = pixels.shape[:2]
    # Cut from the middle to the shape of size, then to size.
    if wide / tall > width / height:
        keep = round(tall * width / height)
        pixels = pixels[:, (wide - keep) // 2:(wide - keep) // 2 + keep]
    else:
        keep = round(wide * height / width)
        pixels = pixels[(tall - keep) // 2:(tall - keep) // 2 + keep]
    pixels = _resize(pixels, width, height)
    texts = [(str(title), height * 0.11, (0.05, 0.08), ("LEFT", "BOTTOM"))] if title else []
    _picture_with_text(pixels, path, texts, "#ffffff", box=(0.0, 0.0, 0.0, 0.55))
    return [best[1], width, height]


def _flow(one, two, block=4, reach=8):
    """Motion from picture one to picture two (gray, small): (dy, dx) a block of one, the
    offset within reach pixels where it matches two best; ties go to the smaller motion."""
    import numpy as np
    rows, cols = one.shape[0] // block, one.shape[1] // block
    one = one[:rows * block, :cols * block]
    padded = np.pad(two, reach, mode="edge")
    best = np.full((rows, cols), np.inf, dtype=np.float32)
    moves = np.zeros((rows, cols, 2), dtype=np.float32)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            moved = padded[reach + dy:reach + dy + rows * block,
                           reach + dx:reach + dx + cols * block]
            cost = np.abs(moved - one).reshape(rows, block, cols, block).sum(axis=(1, 3))
            cost += 0.002 * block * block * (abs(dy) + abs(dx))
            better = cost < best
            best[better] = cost[better]
            moves[better] = (dy, dx)
    return moves


def _refine(one, two, moves, block):
    """The motion of each pixel of one (gray, small): of the motions of its block and the
    blocks around it, the one that brings two to it best over 3 by 3 pixels. Where a block
    holds the edge of something moving, its pixels part into the thing and what is behind."""
    import numpy as np
    tall, wide = one.shape
    rows, cols = moves.shape[:2]
    by = np.minimum(np.arange(tall) // block, rows - 1)
    bx = np.minimum(np.arange(wide) // block, cols - 1)
    best = np.full((tall, wide), np.inf, dtype=np.float32)
    field = np.zeros((tall, wide, 2), dtype=np.float32)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            choice = moves[np.clip(by + oy, 0, rows - 1)][:, np.clip(bx + ox, 0, cols - 1)]
            moved = _warp(two[..., None], choice[..., 0], choice[..., 1])[..., 0]
            pad = np.pad(np.abs(moved - one), 1, mode="edge")
            cost = sum(pad[dy:dy + tall, dx:dx + wide] for dy in range(3) for dx in range(3))
            cost = cost + 0.001 * np.abs(choice).sum(axis=2)
            better = cost < best
            best[better] = cost[better]
            field[better] = choice[better]
    # A lone pixel that chose otherwise than those around it goes with them (median of 5 by 5).
    pad = np.pad(field, ((2, 2), (2, 2), (0, 0)), mode="edge")
    return np.median(np.stack([pad[dy:dy + tall, dx:dx + wide] for dy in range(5)
                               for dx in range(5)]), axis=0)


def _blocks_full(field, block, tall, wide):
    """A field of blocks (rows, cols, 2) at the full size, each block's value over its pixels."""
    import numpy as np
    rows, cols = field.shape[:2]
    ys = np.minimum(np.arange(tall) // block, rows - 1)
    xs = np.minimum(np.arange(wide) // block, cols - 1)
    return field[ys][:, xs]


def _warp(pixels, dy, dx):
    """pixels sampled at (y + dy, x + dx), bilinear; dy and dx full size fields."""
    import numpy as np
    tall, wide = pixels.shape[:2]
    ys = np.clip(np.arange(tall)[:, None] + dy, 0, tall - 1)
    xs = np.clip(np.arange(wide)[None, :] + dx, 0, wide - 1)
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    y1, x1 = np.minimum(y0 + 1, tall - 1), np.minimum(x0 + 1, wide - 1)
    fy, fx = (ys - y0)[..., None], (xs - x0)[..., None]
    return ((pixels[y0, x0] * (1 - fx) + pixels[y0, x1] * fx) * (1 - fy) +
            (pixels[y1, x0] * (1 - fx) + pixels[y1, x1] * fx) * fy)


def _between(one, two, steps):
    """steps pictures between one and two (full size, RGBA). The motion of the blocks is
    followed both ways and moved to the time of the picture; a pixel takes one, two or both
    where the block it comes from moves as it does: what one covered and two shows (and the
    other way round) comes from the picture that shows it."""
    import numpy as np
    tall, wide = one.shape[:2]
    scale = max(1, wide // 160)
    block = 4
    gray = np.array([0.2126, 0.7152, 0.0722, 0.0], dtype=np.float32)
    small_one = (one @ gray)[::scale, ::scale]
    small_two = (two @ gray)[::scale, ::scale]
    ahead = _refine(small_one, small_two, _flow(small_one, small_two, block), block)
    back = _refine(small_two, small_one, _flow(small_two, small_one, block), block)
    size = block * scale
    ahead_full = _blocks_full(ahead * scale, scale, tall, wide)
    back_full = _blocks_full(back * scale, scale, tall, wide)
    # The pixels of one in the order of their motion: the larger last, in front.
    order = np.argsort((ahead_full ** 2).sum(axis=2), axis=None, kind="stable")
    ys, xs = np.divmod(order, wide)
    moving = ahead_full.reshape(-1, 2)[order]
    found = []
    for step in range(1, steps + 1):
        t = step / (steps + 1)
        # Each pixel of one where it is at time t, with its motion; where none lands, none.
        motion = np.zeros((tall, wide, 2), dtype=np.float32)
        to_y = np.rint(ys + t * moving[:, 0]).astype(int)
        to_x = np.rint(xs + t * moving[:, 1]).astype(int)
        inside = (to_y >= 0) & (to_y < tall) & (to_x >= 0) & (to_x < wide)
        motion[to_y[inside], to_x[inside]] = moving[inside]
        early = _warp(one, -t * motion[..., 0], -t * motion[..., 1])
        late = _warp(two, (1 - t) * motion[..., 0], (1 - t) * motion[..., 1])
        # Does the pixel a sample comes from move as this one does?
        near = size * 0.75
        came = _warp(ahead_full, -t * motion[..., 0], -t * motion[..., 1])
        goes = _warp(back_full, (1 - t) * motion[..., 0], (1 - t) * motion[..., 1])
        good_early = (np.abs(came - motion).max(axis=2) < near).astype(np.float32)
        good_late = (np.abs(goes + motion).max(axis=2) < near).astype(np.float32)
        weight_early = (1 - t) * good_early
        weight_late = t * good_late
        neither = (weight_early + weight_late) == 0
        weight_early[neither], weight_late[neither] = 1 - t, t
        total = (weight_early + weight_late)[..., None]
        found.append((early * weight_early[..., None] + late * weight_late[..., None]) / total)
    return found


def aif_inbetween(source, out, factor=2):
    """Frames between the rendered frames, by the motion between them (blocks of 8 pixels
    followed), not rendered: factor times as many in out, numbered from 1, for video --fps
    (twice the frames a second). Cheaper than rendering them; edges of what moves may smear:
    retime() and render are exact. Returns [frames written, frames a second to play them]."""
    import numpy as np
    factor = int(factor)
    if not 2 <= factor <= 8:
        raise ValueError("inbetween: factor is 2 to 8, not {!r}".format(factor))
    names = _frames_of_scene(source)
    if len(names) < 2:
        raise ValueError("inbetween: {:s} has {:d} frame, two or more are needed".format(
            source, len(names)))
    os.makedirs(out, exist_ok=True)
    number = 0
    before = aif_pixels(os.path.join(source, names[0]))
    for name in names[1:]:
        after = aif_pixels(os.path.join(source, name))
        for picture in [before] + _between(before, after, factor - 1):
            number += 1
            aif_save_image(np.clip(picture, 0, 1), os.path.join(out, "{:04d}.png".format(number)))
        before = after
    number += 1
    aif_save_image(before, os.path.join(out, "{:04d}.png".format(number)))
    render = bpy.context.scene.render
    import json
    made = _frames_made(source) or {"fps": render.fps / render.fps_base, "factor": 1}
    rate = round(made["fps"] * factor, 3)
    with open(os.path.join(out, "frames.json"), "w") as fh:
        json.dump({"first": 1, "last": number, "fps": rate,
                   "factor": made["factor"] * factor}, fh)
    return [number, rate]


