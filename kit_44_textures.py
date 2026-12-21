"""kit_44_textures.py (kit part, loaded with the other kit_*.py parts).

Texture maps into a material, patterns (noise, voronoi, checker, bricks, stripes), sky, sun by clock, fog.
"""

# -----------------------------------------------------------------------------
# Wave 30: a downloaded set of texture maps into a material in one call. Sets from ambientCG,
# Poly Haven, Quixel or a game engine name their maps by a word at the end: Color, diff,
# BaseColor, Roughness, nor_gl, NormalDX, Displacement.

# The kind of a map by a word of its file name; skip: maps a material of Blender does not take
# as they are.
_TEXSET_WORDS = {
    "color": ("color", "col", "albedo", "basecolor", "diffuse", "diff", "basecol"),
    "roughness": ("roughness", "rough", "rgh"),
    "metal": ("metallic", "metalness", "metal", "met"),
    "normal": ("normal", "nor", "nrm", "norm", "normalgl", "normaldx", "normals"),
    "bump": ("height", "disp", "displacement", "bump", "dsp"),
    "alpha": ("opacity", "alpha", "transparency"),
    "skip": ("ao", "occlusion", "ambientocclusion", "arm", "orm", "spec", "specular", "gloss",
             "glossiness", "emission", "emissive", "emit", "cavity", "curvature", "preview",
             "translucency", "idmap", "sphere", "thumb", "thumbnail"),
}
_TEXSET_FILES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".tga", ".bmp", ".webp",
                 ".hdr")
_TEXSET_WHY = {"ao": "ambient occlusion, the renderer makes its own",
               "ambientocclusion": "ambient occlusion, the renderer makes its own",
               "occlusion": "ambient occlusion, the renderer makes its own",
               "arm": "packed maps, use the single ones", "orm": "packed maps, use the single ones"}


def _texset_words(filename):
    """The words of a file name, lowercase: CamelCase, _ - . and spaces split it, two words in a
    row joined too (Base Color is basecolor)."""
    stem = os.path.splitext(filename)[0]
    words = [w.lower() for part in re.split(r"[_\-.\s]+", stem)
             for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+[a-zA-Z]*", part)]
    return words, [a + b for a, b in zip(words, words[1:])]


def _texset_kind(filename):
    """(kind, size) of a map by the last word of its name that names a kind; kind None:
    unknown. size: the number of a word like 2K, 0 without."""
    words, pairs = _texset_words(filename)
    kind = None
    for word in words + pairs:
        for name, known in _TEXSET_WORDS.items():
            if word in known:
                kind = name if name != "skip" else "skip:" + word
    size = max((int(m.group(1)) for w in words for m in [re.fullmatch(r"(\d+)k", w)] if m),
               default=0)
    return kind, size


def texture_set(mat, files, projection="UV", scale=1.0):
    """The maps of a texture set into a material: files is a folder, or a path and the start of
    the names ("tex/Wood049_2K"). Each map by the word at the end of its name: color albedo
    diff, roughness, metalness, normal (OpenGL; DirectX ones get their green flipped), height
    disp (bump, when there is no normal map), opacity. Of several sizes the largest. Says which
    files it left out (ao, packed arm/orm). Returns {kind: path}."""
    path = os.path.abspath(bpy.path.abspath(str(files)))
    folder, start = (path, "") if os.path.isdir(path) else os.path.split(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("texture_set: no folder {:s}".format(folder))
    names = sorted(name for name in os.listdir(folder)
                   if name.lower().endswith(_TEXSET_FILES) and name.startswith(start))
    if not names:
        raise FileNotFoundError("texture_set: no image files {:s}{:s}".format(
            os.path.join(folder, start), "*" if start else ""))
    chosen, left = {}, []
    for name in names:
        kind, size = _texset_kind(name)
        if kind is None or kind.startswith("skip:"):
            word = kind[5:] if kind else None
            left.append("{:s} ({:s})".format(name, _TEXSET_WHY.get(word, word or "unknown")))
            continue
        dx = kind == "normal" and any(w in ("dx", "directx", "normaldx")
                                      for w in sum(_texset_words(name), []))
        # Of one kind: OpenGL normals over DirectX ones, then the largest.
        rank = (not dx, size, os.path.getsize(os.path.join(folder, name)))
        if kind not in chosen or rank > chosen[kind][0]:
            if kind in chosen:
                left.append("{:s} (another {:s})".format(chosen[kind][1], kind))
            chosen[kind] = (rank, name, dx)
        else:
            left.append("{:s} (another {:s})".format(name, kind))
    if "normal" in chosen and "bump" in chosen:
        left.append("{:s} (the normal map gives the relief; displace() for real height)".format(
            chosen.pop("bump")[1]))
    if not chosen:
        raise ValueError("texture_set: no map found by its name in {:s}: {:s}".format(
            folder, ", ".join(names[:6])))
    mat = _tex_material(mat)
    paths = {}
    for kind in ("color", "roughness", "metal", "normal", "bump", "alpha"):
        if kind not in chosen:
            continue
        _rank, name, dx = chosen[kind]
        paths[kind] = os.path.join(folder, name)
        texture(mat, paths[kind], kind, projection, scale)
        if dx:
            _texset_flip_green(mat)
    if left:
        print("texture_set: not used: " + ", ".join(left))
    return paths


def _texset_flip_green(mat):
    """A DirectX normal map read as OpenGL: its green turned over between the image and the
    Normal Map node."""
    tree = _nodes(mat)
    normal_map = next(node for node in tree.nodes
                      if node.get("aif_into") == "normal" and node.type == 'NORMAL_MAP')
    link = normal_map.inputs["Color"].links[0]
    source = link.from_socket
    split = _tex_node(tree, "ShaderNodeSeparateColor", "normal")
    flip = _tex_node(tree, "ShaderNodeMath", "normal", operation='SUBTRACT')
    join = _tex_node(tree, "ShaderNodeCombineColor", "normal")
    flip.inputs[0].default_value = 1.0
    tree.links.new(source, split.inputs[0])
    tree.links.new(split.outputs[0], join.inputs[0])
    tree.links.new(split.outputs[1], flip.inputs[1])
    tree.links.new(flip.outputs[0], join.inputs[1])
    tree.links.new(split.outputs[2], join.inputs[2])
    tree.links.new(join.outputs[0], normal_map.inputs["Color"])


def _tex_image(path, data=False):
    """The image of a file, loaded once per file and color space: the next texture of it reuses
    the image (read again from the file, which may have changed). A file used as color and as
    data is two images. A relative path is one in the agent's directory, where steps run."""
    import difflib
    full = os.path.abspath(bpy.path.abspath(str(path)))
    if not os.path.isfile(full):
        folder = os.path.dirname(full)
        names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        close = difflib.get_close_matches(os.path.basename(full), names, 3)
        raise FileNotFoundError("no image file {:s}{:s}".format(
            str(path), ", close: " + ", ".join(close) if close else ""))
    for image in bpy.data.images:
        if image.source == 'FILE' and image.library is None and \
                (image.colorspace_settings.name == 'Non-Color') == data and \
                os.path.normcase(os.path.abspath(bpy.path.abspath(image.filepath))) == \
                os.path.normcase(full):
            image.reload()
            return image
    image = bpy.data.images.load(full, check_existing=False)
    if data:
        image.colorspace_settings.name = 'Non-Color'
    return image


def _tex_mean(image):
    """The median color of the image, linear, for Workbench (look --fast) that shows a material
    or world in one color. None for a big image. The median: the sun of an HDRI is a few pixels
    a thousand times brighter than the rest."""
    import numpy as np
    width, height = image.size
    if not width or not height or width * height > _TEX_MEAN_PIXELS:
        return None
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    middle = np.clip(np.median(pixels.reshape(-1, 4)[:, :3], axis=0), 0.0, 1.0)
    # The pixels of a byte image are its stored values, sRGB; of a float image linear.
    return tuple(float(c) for c in middle) if image.is_float else col(tuple(
        float(c) for c in middle))


def texture(mat_or_name, path, kind="color", projection="UV", scale=1.0):
    """An image file into an input of a material: its color; as data (Non-Color) its roughness,
    metal, normal (through a Normal Map node), bump (a height, through a Bump node) or alpha
    (the alpha of the image, or its gray when it has none). projection UV reads the UV map of
    the mesh, BOX projects from the sides of the object and needs none. Returns the material."""
    into = _tex_into(kind)
    projection = str(projection).upper()
    if projection not in ("UV", "BOX"):
        raise ValueError("projection is UV (the UV map of the mesh) or BOX (needs none), not "
                         "{!r}".format(projection))
    image = _tex_image(path, into in _TEX_DATA)
    # depth: bits of a pixel, 32 for 8-bit RGBA. An image without alpha: its gray is the mask.
    output = "Alpha" if into == "alpha" and image.depth in (32, 64, 128) else "Color"
    mat = _tex_material(mat_or_name)
    tree, socket = _tex_target(mat, into)
    slot = _tex_slot(into)
    node = _tex_node(tree, "ShaderNodeTexImage", slot, image=image)
    if projection == "BOX":
        node.projection = 'BOX'
        node.projection_blend = 0.2
        tree.links.new(_tex_coords(tree, slot, "Object", scale), node.inputs["Vector"])
    elif _tex_scale(scale) != (1.0, 1.0, 1.0):
        tree.links.new(_tex_coords(tree, slot, "UV", scale), node.inputs["Vector"])
    _tex_feed(tree, node.outputs[output], socket, into)
    if into == "color":
        mean = _tex_mean(image)
        if mean is not None:
            mat.diffuse_color = (*mean, 1.0)
    return mat


def _tex_colors(colors):
    """RGBA of the colors of a pattern: "#rrggbb", sRGB (r, g, b), or numbers, which are gray
    as they are (linear): a roughness of 0.4 is 0.4."""
    if isinstance(colors, str) or len(colors) < 2:
        raise ValueError("colors: two or more, as ('#ffffff', '#000000'), or numbers (0.2, 0.8)")
    return [(float(c),) * 3 + (1.0,) if isinstance(c, (int, float)) else (*col(c), 1.0)
            for c in colors]


def _tex_start(mat, into):
    """(material, node tree, input socket, into, slot) for a pattern."""
    into = _tex_into(into)
    mat = _tex_material(mat)
    tree, socket = _tex_target(mat, into)
    return mat, tree, socket, into, _tex_slot(into)


def _tex_ramp(tree, slot, value, colors, low=0.0, high=1.0, steps=False):
    """A Color Ramp from the value to the colors, spread from low to high; steps: each color a
    band of its own, without blending."""
    ramp = _tex_node(tree, "ShaderNodeValToRGB", slot)
    elements = ramp.color_ramp.elements
    if steps:
        ramp.color_ramp.interpolation = 'CONSTANT'
    while len(elements) < len(colors):
        elements.new(1.0)
    # In this order: positions that grow, so no element moves past another.
    for i, (element, color) in enumerate(zip(elements, colors)):
        element.position = i / len(colors) if steps else \
            low + (high - low) * i / (len(colors) - 1)
        element.color = color
    tree.links.new(value, ramp.inputs[0])
    return ramp.outputs[0]


def _tex_pattern(mat, kind, into, scale, coords="Object"):
    """Start a pattern: (material, tree, input, into, slot, the node of the pattern), the node
    at the coordinates of the object, `scale` per unit of its mesh."""
    mat, tree, socket, into, slot = _tex_start(mat, into)
    node = _tex_node(tree, kind, slot)
    node.inputs["Scale"].default_value = scale
    if coords == "Object":
        tree.links.new(_tex_coords(tree, slot, "Object"), node.inputs["Vector"])
    else:
        tree.links.new(coords(tree, slot), node.inputs["Vector"])
    return mat, tree, socket, into, slot, node


def noise(mat, scale=5, detail=2, colors=("#ffffff", "#000000"), into="color"):
    """Cloudy noise: dirt, rock, clouds, uneven roughness. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexNoise", into, scale)
    node.inputs["Detail"].default_value = detail
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs[0], colors, *_TEX_NOISE_SPAN), socket,
              into)
    return mat


def voronoi(mat, scale=5, colors=("#ffffff", "#000000"), into="color"):
    """Cells: the first color in the middle of each, the last at its edge. Returns the material."""
    colors = _tex_colors(colors)
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexVoronoi", into, scale)
    # Distance: 0 in the middle of a cell, about 0.7 at its corners.
    _tex_feed(tree, _tex_ramp(tree, slot, node.outputs["Distance"], colors, 0.0, 0.7), socket,
              into)
    return mat


def checker(mat, scale=5, colors=("#ffffff", "#000000"), into="color"):
    """A checkerboard in 3D, `scale` squares per unit of the mesh. Returns the material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("checker: two colors")
    mat, tree, socket, into, slot, node = _tex_pattern(mat, "ShaderNodeTexChecker", into, scale)
    node.inputs["Color1"].default_value, node.inputs["Color2"].default_value = colors
    _tex_feed(tree, node.outputs["Color"], socket, into)
    return mat


def _tex_brick_coords(tree, slot):
    """Coordinates for bricks, a flat pattern: on a wall (x + y, z), so that the rows lie level
    whichever way the wall faces; where the mesh faces up or down, a floor, (x, y)."""
    coords = _tex_node(tree, "ShaderNodeTexCoord", slot)
    split = _tex_node(tree, "ShaderNodeSeparateXYZ", slot)
    tree.links.new(coords.outputs["Object"], split.inputs[0])
    along = _tex_node(tree, "ShaderNodeMath", slot, operation='ADD')
    tree.links.new(split.outputs["X"], along.inputs[0])
    tree.links.new(split.outputs["Y"], along.inputs[1])
    wall = _tex_node(tree, "ShaderNodeCombineXYZ", slot)
    tree.links.new(along.outputs[0], wall.inputs["X"])
    tree.links.new(split.outputs["Z"], wall.inputs["Y"])
    normal = _tex_node(tree, "ShaderNodeSeparateXYZ", slot)
    tree.links.new(coords.outputs["Normal"], normal.inputs[0])
    level = _tex_node(tree, "ShaderNodeMath", slot, operation='ABSOLUTE')
    tree.links.new(normal.outputs["Z"], level.inputs[0])
    floor = _tex_node(tree, "ShaderNodeMath", slot, operation='GREATER_THAN')
    tree.links.new(level.outputs[0], floor.inputs[0])
    floor.inputs[1].default_value = 0.7
    pick = _tex_node(tree, "ShaderNodeMix", slot, data_type='VECTOR')
    tree.links.new(floor.outputs[0], _tex_socket(pick.inputs, "Factor_Float"))
    tree.links.new(wall.outputs[0], _tex_socket(pick.inputs, "A_Vector"))
    tree.links.new(coords.outputs["Object"], _tex_socket(pick.inputs, "B_Vector"))
    return _tex_socket(pick.outputs, "Result_Vector")


def bricks(mat, scale=2.5, colors=("#a04a32", "#7c3a2a"), mortar="#c8c0b0", into="color"):
    """Bricks in rows, on walls that face any way and on floors; the bricks vary between the
    colors. As a bump the mortar is sunk. Returns the material."""
    colors = _tex_colors(colors)
    if len(colors) != 2:
        raise ValueError("bricks: two colors, the bricks vary between them")
    mortar = _tex_colors([mortar, mortar])[0]
    mat, tree, socket, into, slot, node = _tex_pattern(
        mat, "ShaderNodeTexBrick", into, scale, _tex_brick_coords)
    node.inputs["Color1"].default_value, node.inputs["Color2"].default_value = colors
    node.inputs["Mortar"].default_value = mortar
    if into == "bump":
        # Its factor is 1 in the mortar: inverted, the mortar is low.
        _tex_feed(tree, node.outputs[1], socket, into, invert=True)
    else:
        _tex_feed(tree, node.outputs["Color"], socket, into)
    return mat


def stripes(mat, scale=5, colors=("#ffffff", "#000000"), into="color", axis="Z"):
    """Bands of the colors in turn along the axis: "Z" level stripes on every side, "X", "XY"
    (diagonal) or a direction (x, y, z). `scale` rounds of all colors per unit of the mesh.
    Returns the material."""
    colors = _tex_colors(colors)
    if isinstance(axis, str):
        letters = axis.upper()
        if not letters or any(letter not in "XYZ" for letter in letters):
            raise ValueError("axis is X, Y, Z, a few of them (XZ) or (x, y, z)")
        direction = Vector([float(letter in letters) for letter in "XYZ"])
    else:
        direction = Vector(axis)
    if direction.length < 1e-9:
        raise ValueError("axis has no direction")
    mat, tree, socket, into, slot = _tex_start(mat, into)
    along = _tex_node(tree, "ShaderNodeVectorMath", slot, operation='DOT_PRODUCT')
    tree.links.new(_tex_coords(tree, slot, "Object"), along.inputs[0])
    along.inputs[1].default_value = direction.normalized() * scale
    rounds = _tex_node(tree, "ShaderNodeMath", slot, operation='FRACT')
    tree.links.new(along.outputs["Value"], rounds.inputs[0])
    _tex_feed(tree, _tex_ramp(tree, slot, rounds.outputs[0], colors, steps=True), socket, into)
    return mat


def _sky_world():
    """(world, its node tree, a Background node at its output): the world of the scene with
    its nodes replaced, made if the scene has none."""
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    tree = _nodes(scene.world)
    tree.nodes.clear()
    background = tree.nodes.new("ShaderNodeBackground")
    out = tree.nodes.new("ShaderNodeOutputWorld")
    tree.links.new(background.outputs[0], out.inputs["Surface"])
    return scene.world, tree, background


def _sky_hdri_file(name):
    """The file of an HDRI: one of those Blender ships (datafiles/studiolights/world) by its
    name, or a file of the agent."""
    folder = bpy.utils.system_resource('DATAFILES', path=os.path.join(
        "studiolights", "world")) or ""
    files = {os.path.splitext(item)[0].lower(): os.path.join(folder, item)
             for item in (sorted(os.listdir(folder)) if os.path.isdir(folder) else [])
             if item.lower().endswith((".exr", ".hdr"))}
    text = str(name)
    if text.lower() in files:
        return files[text.lower()]
    if os.path.splitext(text)[1] or "/" in text or os.sep in text:
        return text
    raise ValueError("no HDRI {!r}: {:s}, or an image file".format(name, " ".join(files)))


def _hdri_sun(image):
    """(azimuth, elevation) in degrees of the brightest spot of an equirectangular image: the
    sun. Azimuth clockwise from +Y seen from above, as sky() has it, before any turn."""
    import numpy as np
    width, height = image.size
    if not width or not height:
        raise ValueError("the image {:s} has no pixels".format(image.name))
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    luma = pixels.reshape(height, width, 4)[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722],
                                                                  np.float32)
    # The light of blocks of pixels, not one pixel: a small, very bright sun wins over a big
    # bright sky; at most 256 blocks across.
    size = max(1, width // 256)
    rows, cols = height // size, width // size
    blocks = luma[:rows * size, :cols * size].reshape(rows, size, cols, size).sum(axis=(1, 3))
    row, column = np.unravel_index(int(blocks.argmax()), blocks.shape)
    u = (column + 0.5) / cols
    v = (row + 0.5) / rows
    # Blender's equirectangular lookup: u = 0.5 - atan2(y, x) / 2 pi, v = 0.5 + asin(z) / pi;
    # the first row of pixels is the bottom.
    longitude, latitude = (0.5 - u) * 2 * math.pi, (v - 0.5) * math.pi
    x = math.cos(longitude) * math.cos(latitude)
    y = math.sin(longitude) * math.cos(latitude)
    return math.degrees(math.atan2(x, y)) % 360.0, math.degrees(latitude)


def _sun_azimuth(sun):
    """Azimuth in degrees, clockwise from +Y, of where the sun is: a number as it is, or a sun
    light (or its name): the side it shines from."""
    if isinstance(sun, (int, float)) and not isinstance(sun, bool):
        return float(sun) % 360.0
    ob = _object_of(sun, "sun")
    bpy.context.view_layer.update()
    # A light shines along its -Z: the sun is on its +Z.
    towards = ob.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))
    if Vector((towards.x, towards.y)).length < 1e-6:
        raise ValueError("sun: {:s} shines straight down, it has no side".format(ob.name))
    return math.degrees(math.atan2(towards.x, towards.y)) % 360.0


def hdri(name="studio", strength=1.0, rot=0, sun=None):
    """The world lit by an HDRI: one that ships with Blender, by name, or an image file. rot
    turns it around Z, in degrees. sun: an azimuth (degrees clockwise from +Y) or a sun light:
    the HDRI turned so its sun (its brightest spot) is there, rot added. Returns the world;
    world["aif_hdri_sun"] = (azimuth, elevation) of its sun now."""
    image = _tex_image(_sky_hdri_file(name))
    found = _hdri_sun(image) if sun is not None else None
    if found is not None:
        rot = rot + _sun_azimuth(sun) - found[0]
    world, tree, background = _sky_world()
    coords = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot))
    environment = tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = image
    tree.links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
    tree.links.new(mapping.outputs["Vector"], environment.inputs["Vector"])
    tree.links.new(environment.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = strength
    if found is not None:
        world["aif_hdri_sun"] = (round((found[0] + rot) % 360.0, 1), round(found[1], 1))
    elif "aif_hdri_sun" in world:
        del world["aif_hdri_sun"]
    # The background of Workbench (look --fast).
    mean = _tex_mean(image)
    if mean is not None:
        world.color = mean
    return world



def sky(elevation=35, rotation=0, strength=1.0):
    """A physical daylight sky with its sun as the world. The sun casts the shadows, in Cycles
    and in EEVEE (which takes it out of the world as a light): no sun light is needed. Its
    place: `elevation` degrees over the horizon, `rotation` degrees clockwise from +Y seen from
    above (90: from +X). Returns the world."""
    world, tree, background = _sky_world()
    node = tree.nodes.new("ShaderNodeTexSky")
    kinds = node.bl_rna.properties["sky_type"].enum_items.keys()
    kind = next((kind for kind in _SKY_TYPES if kind in kinds), None)
    if kind is None:
        raise RuntimeError("this Blender has no physical sky, only " + " ".join(kinds))
    node.sky_type = kind
    node.sun_elevation = math.radians(max(-90.0, min(90.0, elevation)))
    node.sun_rotation = math.radians(rotation % 360.0)
    exposure = tree.nodes.new("ShaderNodeMix")
    exposure.label = "Exposure"
    exposure.data_type = 'RGBA'
    exposure.blend_type = 'MULTIPLY'
    _tex_socket(exposure.inputs, "Factor_Float").default_value = 1.0
    _tex_socket(exposure.inputs, "B_Color").default_value = (_SKY_EXPOSURE,) * 3 + (1.0,)
    tree.links.new(node.outputs["Color"], _tex_socket(exposure.inputs, "A_Color"))
    tree.links.new(_tex_socket(exposure.outputs, "Result_Color"), background.inputs["Color"])
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast): a clear sky.
    world.color = col("#8fb0dc")
    return world


# -----------------------------------------------------------------------------
# Wave 30: the sun by the clock and fog in meters. An agent guesses the sun's angles for "late
# afternoon" and a volume density for "light mist"; these take the hour and the distance at
# which things fade.

# Below this elevation of the sun (degrees) the sky is dark: civil twilight ends.
_NIGHT = -6.0
# The world at night: a dark blue that lights a little.
_NIGHT_SKY = ("#0b1430", 0.08)


def time_of_day(hour, latitude=48.0, day=172, north=0.0, strength=1.0):
    """The sky of an hour of the day (0 to 24, solar time): the sun where it stands at that
    latitude (degrees, north +) on that day of the year (172: midsummer, 355: midwinter);
    north: degrees north is turned clockwise from +Y. After dusk a dark blue night sky:
    add lights("night"). Returns (elevation, rotation) of the sun in degrees, as sky() takes."""
    if not 0 <= hour <= 24:
        raise ValueError("time_of_day: hour is 0 to 24, not {!r}".format(hour))
    if not -90 <= latitude <= 90:
        raise ValueError("time_of_day: latitude is -90 to 90, not {!r}".format(latitude))
    lat = math.radians(latitude)
    tilt = math.radians(23.44) * math.sin(2 * math.pi * (day - 81) / 365.0)
    angle = math.radians(15.0 * (hour - 12.0))
    rise = math.asin(max(-1.0, min(1.0, math.sin(lat) * math.sin(tilt) +
                                   math.cos(lat) * math.cos(tilt) * math.cos(angle))))
    # Azimuth clockwise from north: 90 east, 180 south.
    azimuth = math.degrees(math.atan2(math.sin(angle), math.cos(angle) * math.sin(lat) -
                                      math.tan(tilt) * math.cos(lat))) + 180.0
    elevation = math.degrees(rise)
    rotation = (azimuth + north) % 360.0
    if elevation < _NIGHT:
        _sky_world()
        world(_NIGHT_SKY[0], _NIGHT_SKY[1] * strength)
    else:
        sky(elevation, rotation, strength)
    return round(elevation, 1), round(rotation, 1)


def _fog_remove():
    """Take away the fog that fog() made: its box, and its mesh and material once unused."""
    box = bpy.data.objects.get("Fog")
    if box is not None and box.get("aif_fog"):
        data = box.data
        bpy.data.objects.remove(box)
        if data is not None and not data.users:
            bpy.data.meshes.remove(data)


def fog(distance=50.0, color="#dde3ea", height=None):
    """Fog: what is distance meters away fades to 5 % of its color (mist 200, fog 30, thick
    10). A box "Fog" of it holds the scene and the camera; height: only a layer that many
    meters deep over the lowest point of the scene. The sky shows through, faded at the
    horizon. Again: replaced; None or 0 takes it away. Cycles and EEVEE, not look --fast.
    Returns the box."""
    scene = bpy.context.scene
    _fog_remove()
    if not distance:
        return None
    if distance < 0:
        raise ValueError("fog: distance is meters, more than 0, not {!r}".format(distance))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = [ob.matrix_world @ Vector(corner) for ob in scene.objects if _has_surface(ob)
              for corner in ob.evaluated_get(depsgraph).bound_box]
    if not points:
        raise ValueError("fog: the fog fills the space of the scene: add objects first")
    eye = scene.camera.matrix_world.translation.copy() if scene.camera else None
    around = points + ([eye] if eye is not None and height is None else [])
    low = Vector([min(p[i] for p in around) for i in range(3)])
    high = Vector([max(p[i] for p in around) for i in range(3)])
    pad = 0.1 * max(high.x - low.x, high.y - low.y, 1.0)
    x0, y0, x1, y1 = low.x - pad, low.y - pad, high.x + pad, high.y + pad
    z0 = min(p.z for p in points)
    z1 = z0 + float(height) if height is not None else high.z + pad
    if z1 <= z0:
        raise ValueError("fog: height is meters over the ground, more than 0, not "
                         "{!r}".format(height))
    data = bpy.data.meshes.new("Fog")
    data.from_pydata([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                      (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [],
                     [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                      (3, 0, 4, 7)])
    mat, tree = material("Fog")
    node = tree.nodes.new("ShaderNodeVolumePrincipled")
    node.inputs["Color"].default_value = (*col(color), 1.0)
    # Light that goes d meters through it keeps exp(-density d): 5 % at the distance.
    node.inputs["Density"].default_value = math.log(20.0) / distance
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(node.outputs[0], out.inputs["Volume"])
    box = bpy.data.objects.new("Fog", data)
    bpy.context.collection.objects.link(box)
    box["aif_fog"] = True
    data.materials.append(mat)
    # look --fast (Workbench) would show it as a solid box, and frame() would fit it.
    box.display_type = 'WIRE'
    box.hide_select = True
    # EEVEE draws volumes only up to volumetric_end from the camera: as far as the box goes.
    if eye is not None:
        corners = [Vector((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        far = max((corner - eye).length for corner in corners)
        eevee = scene.eevee
        if hasattr(eevee, "volumetric_end") and far > eevee.volumetric_end:
            eevee.volumetric_end = far
    return box


def _volume_only(ob):
    """True for a mesh that is only a volume, fog or smoke: its materials have no surface."""
    materials = [slot.material for slot in ob.material_slots]
    if not materials or None in materials:
        return False
    for mat in materials:
        tree = mat.node_tree
        outputs = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL'] if tree else []
        if not outputs or any(out.inputs["Surface"].is_linked for out in outputs) or \
                not any(out.inputs["Volume"].is_linked for out in outputs):
            return False
    return True


