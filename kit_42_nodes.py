"""kit_42_nodes.py (kit part, loaded with the other kit_*.py parts).

Colors by temperature, palettes, and node trees from text (kelvin, palette, nodes).
"""

# -----------------------------------------------------------------------------
# Wave 30: colors by temperature and palettes that go together. An agent writes "#ffaa55" for
# a warm lamp and five colors at random for a scene; these give the physical color of a light
# and colors spread evenly as the eye sees them (Oklab).

def _kelvin_linear(k):
    """Linear RGB of a black body at k Kelvin (the Planckian locus by Kim et al.), its largest
    channel 1."""
    t = min(max(float(k), 1667.0), 25000.0)
    if t <= 4000:
        x = -0.2661239e9 / t ** 3 - 0.2343589e6 / t ** 2 + 0.8776956e3 / t + 0.179910
    else:
        x = -3.0258469e9 / t ** 3 + 2.1070379e6 / t ** 2 + 0.2226347e3 / t + 0.240390
    if t <= 2222:
        y = -1.1063814 * x ** 3 - 1.34811020 * x ** 2 + 2.18555832 * x - 0.20219683
    elif t <= 4000:
        y = -0.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x ** 3 - 5.87338670 * x ** 2 + 3.75112997 * x - 0.37001483
    big_x, big_z = x / y, (1.0 - x - y) / y
    rgb = [max(0.0, 3.2404542 * big_x - 1.5371385 - 0.4985314 * big_z),
           max(0.0, -0.9692660 * big_x + 1.8760108 + 0.0415560 * big_z),
           max(0.0, 0.0556434 * big_x - 0.2040259 + 1.0572252 * big_z)]
    top = max(rgb)
    return tuple(c / top for c in rgb)


def _kelvin_of(value):
    """The temperature of a color given as one: 3200 or "3200K". None for any other color."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        k = float(value)
    elif isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[kK]\s*", value)
        if not match:
            return None
        k = float(match.group(1))
    else:
        return None
    if not 1000 <= k <= 40000:
        raise ValueError("a color temperature is 1000 to 40000 Kelvin, not {!r}".format(value))
    return k


def kelvin(k):
    """The color of light at k Kelvin, as "#rrggbb": 1900 a candle, 2700 a bulb, 3200 studio,
    5500 the sun at noon, 6500 white daylight, 10000 blue sky. Anything that takes a color
    takes 3200 or "3200K" as well."""
    value = _kelvin_of(k)
    if value is None:
        raise ValueError("kelvin: a number of Kelvin, 1000 to 40000, not {!r}".format(k))
    return _hex(_kelvin_linear(value))


def _oklab(rgb):
    """Oklab (L, a, b) of linear RGB."""
    r, g, b = rgb
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def _oklab_rgb(lab):
    """Linear RGB of Oklab, maybe outside 0 to 1."""
    big_l, a, b = lab
    l_ = (big_l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (big_l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (big_l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _oklch_hex(lightness, chroma, hue):
    """"#rrggbb" of OkLCh, its chroma lowered until the color is one a screen shows."""
    lightness = min(max(lightness, 0.0), 1.0)
    angle = math.radians(hue)
    low, high = 0.0, chroma
    for _step in range(24):
        rgb = _oklab_rgb((lightness, high * math.cos(angle), high * math.sin(angle)))
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            break
        middle = (low + high) / 2
        rgb = _oklab_rgb((lightness, middle * math.cos(angle), middle * math.sin(angle)))
        if all(-1e-4 <= c <= 1.0001 for c in rgb):
            low = middle
        else:
            high = middle
    else:
        rgb = _oklab_rgb((lightness, low * math.cos(angle), low * math.sin(angle)))
    return _hex([min(max(c, 0.0), 1.0) for c in rgb])


# palette(): named palettes, dark to light or around the wheel, as anchors spread to n.
PALETTES = {
    "warm": ("#5c1a1b", "#b33f2d", "#e07a3f", "#f2b84b", "#f7e3a1"),
    "cool": ("#0b2545", "#1d4e89", "#2a7f9e", "#61a5c2", "#c6e2f0"),
    "pastel": ("#f4b6c2", "#f9d5a7", "#fdf1b8", "#b8e0d2", "#b5c7ed", "#d6b8e8"),
    "earth": ("#3b2a20", "#6b4f3a", "#9c7a54", "#c2a878", "#7d8b5a"),
    "neon": ("#ff2bd6", "#8f2bff", "#2b6bff", "#00f0ff", "#39ff14"),
    "ocean": ("#03256c", "#1768ac", "#06bee1", "#7fd8e6", "#e0f7f4"),
    "forest": ("#1b2f1e", "#2f5233", "#4f7942", "#94b49f", "#d6c9a5"),
    "sunset": ("#2d1b4e", "#7b2d6b", "#d1495b", "#f08a4b", "#f9c56b"),
    "gray": ("#1a1a1a", "#555555", "#8c8c8c", "#c4c4c4", "#f0f0f0"),
}
# Harmonies of one color: turns of its hue, degrees, used in turn; lightness shifts per round.
_HARMONIES = {"analogous": None, "complementary": (0, 180), "triadic": (0, 120, 240),
              "split": (0, 150, 210), "shades": None}


def palette(name="warm", n=5, harmony="analogous"):
    """n colors that go together, as "#rrggbb": a named palette (warm cool pastel earth neon
    ocean forest sunset gray) spread to n colors, or around a color "#rrggbb" by harmony:
    analogous (neighbor hues), complementary (and the opposite hue), triadic (three hues apart),
    split (the two beside the opposite), shades (one hue, light to dark). Returns a list."""
    if not isinstance(n, int) or not 1 <= n <= 64:
        raise ValueError("palette: n is 1 to 64 colors, not {!r}".format(n))
    key = str(name).lower().strip()
    if key in PALETTES:
        anchors = [_oklab(col(c)) for c in PALETTES[key]]
        colors = []
        for i in range(n):
            place = (len(anchors) - 1) * (i / (n - 1) if n > 1 else 0.5)
            low = min(int(place), len(anchors) - 2)
            share = place - low
            lab = [a + (b - a) * share for a, b in zip(anchors[low], anchors[low + 1])]
            colors.append(_hex([min(max(c, 0.0), 1.0) for c in _oklab_rgb(lab)]))
        return colors
    try:
        base = col(name)
    except ValueError:
        raise ValueError("palette: no palette {!r}, use {:s} or a color \"#rrggbb\"".format(
            name, " ".join(PALETTES))) from None
    if harmony not in _HARMONIES:
        raise ValueError("palette: harmony is {:s}, not {!r}".format(" ".join(_HARMONIES),
                                                                    harmony))
    lightness, a, b = _oklab(base)
    chroma, hue = math.hypot(a, b), math.degrees(math.atan2(b, a))
    if harmony == "shades":
        top, bottom = 0.93, 0.25
        return [_oklch_hex(top - (top - bottom) * (i / (n - 1) if n > 1 else 0.5), chroma, hue)
                for i in range(n)]
    if harmony == "analogous":
        return [_oklch_hex(lightness, chroma, hue + 20.0 * (i - (n - 1) / 2)) for i in range(n)]
    turns = _HARMONIES[harmony]
    colors = []
    for i in range(n):
        rounds = i // len(turns)
        # Later rounds: lighter, darker, lighter ...: the same hues, told apart.
        shift = 0.0 if rounds == 0 else 0.12 * ((rounds + 1) // 2) * (1 if rounds % 2 else -1)
        colors.append(_oklch_hex(lightness + shift, chroma, hue + turns[i % len(turns)]))
    return colors


# -----------------------------------------------------------------------------
# Wave 30: node trees from text. Built by hand, a node tree is twenty lines of nodes.new,
# inputs by index and links that break when a socket is renamed. nodes() reads lines that name
# each node and what goes into it, parsed (not run) as Python, with errors by line.

# The words before the short name of a node type: ShaderNodeTexNoise is Noise and TexNoise.
_NODE_PREFIXES = ("ShaderNode", "GeometryNode", "FunctionNode", "CompositorNode", "TextureNode",
                  "Node")
# Which of the types of one short name a tree takes first.
_NODE_ORDER = {"ShaderNodeTree": ("ShaderNode", "Node"),
               "GeometryNodeTree": ("GeometryNode", "FunctionNode", "ShaderNode", "Node"),
               "CompositorNodeTree": ("CompositorNode", "Node"),
               "TextureNodeTree": ("TextureNode", "Node")}
# Short names that are not the class name cut short.
_NODE_ALIASES = {"principled": "ShaderNodeBsdfPrincipled", "colorramp": "ShaderNodeValToRGB",
                 "ramp": "ShaderNodeValToRGB", "coords": "ShaderNodeTexCoord",
                 "texcoord": "ShaderNodeTexCoord", "input": "NodeGroupInput",
                 "groupinput": "NodeGroupInput", "groupoutput": "NodeGroupOutput",
                 "volume": "ShaderNodeVolumePrincipled",
                 "principledvolume": "ShaderNodeVolumePrincipled"}
# The output of a tree, by what owns it.
_NODE_OUTPUTS = {"material": "ShaderNodeOutputMaterial", "world": "ShaderNodeOutputWorld",
                 "light": "ShaderNodeOutputLight", "group": "NodeGroupOutput"}
# Inputs that take a data-block, by name in the text.
_NODE_IDS = {'OBJECT': "objects", 'COLLECTION': "collections", 'MATERIAL': "materials",
             'IMAGE': "images", 'TEXTURE': "textures"}
# Keywords that are neither an input nor a property of the node.
_NODE_SPECIAL = ("stops", "data")
_node_types = {}


def _node_index():
    """{short name: [bl_idname, ...]} of every node type, built once."""
    if not _node_types:
        for name in dir(bpy.types):
            cls = getattr(bpy.types, name, None)
            try:
                if cls is None or not issubclass(cls, bpy.types.Node):
                    continue
            except TypeError:
                continue
            keys = {name.lower()}
            for prefix in _NODE_PREFIXES:
                rest = name[len(prefix):]
                if name.startswith(prefix) and rest[:1].isupper():
                    keys.add(rest.lower())
                    for sub in ("Tex", "Bsdf"):
                        if prefix == "ShaderNode" and rest.startswith(sub) and \
                                rest[len(sub):len(sub) + 1].isupper():
                            keys.add(rest[len(sub):].lower())
                    break
            for key in keys:
                _node_types.setdefault(key, []).append(name)
    return _node_types


def _node_type(tree, owner, word, line):
    """The bl_idname of the node type a word names in this tree."""
    key = word.replace("_", "").lower()
    if key == "output":
        return _NODE_OUTPUTS[owner] if owner in _NODE_OUTPUTS else (
            "CompositorNodeComposite" if tree.bl_idname == "CompositorNodeTree" else
            "NodeGroupOutput")
    if key in _NODE_ALIASES:
        return _NODE_ALIASES[key]
    index = _node_index()
    found = index.get(key)
    if not found:
        import difflib
        close = difflib.get_close_matches(key, list(index), 4)
        raise ValueError("nodes: line {:d}: no node type {!r}{:s}".format(
            line, word, ", close: " + ", ".join(close) if close else ""))
    order = _NODE_ORDER.get(tree.bl_idname, ("Node",))

    def rank(name):
        prefix = next((p for p in _NODE_PREFIXES if name.startswith(p)), "")
        return order.index(prefix) if prefix in order else len(order)
    return min(found, key=lambda name: (rank(name), name != word, len(name)))


def _node_tree_of(target):
    """(node tree, owner kind, material or None) for nodes(): a material (or its name, made if
    new), a world, an object's active material, a node group."""
    if isinstance(target, str):
        target = bpy.data.materials.get(target) or bpy.data.materials.new(target)
    if isinstance(target, bpy.types.Object):
        if target.active_material is None:
            raise ValueError("nodes: {:s} has no material".format(target.name))
        target = target.active_material
    if isinstance(target, bpy.types.Material):
        return _nodes(target), "material", target
    if isinstance(target, bpy.types.World):
        return _nodes(target), "world", None
    if isinstance(target, bpy.types.Light):
        return _nodes(target), "light", None
    if isinstance(target, bpy.types.NodeTree):
        return target, "group", None
    raise TypeError("nodes: {!r} is no material, world, object or node group".format(target))


def _node_socket(sockets, key, line, node, side):
    """The enabled socket of a name (spaces as _, any case) or identifier."""
    want = key.replace("_", " ").lower()
    for socket in sockets:
        if socket.enabled and (socket.name.lower() == want or socket.identifier.lower() ==
                               key.lower()):
            return socket
    shown = [s.name for s in sockets if s.enabled]
    raise ValueError("nodes: line {:d}: {:s} has no {:s} {!r}{:s}; it has: {:s}".format(
        line, node.name, side, key, " with these settings" if any(
            s.name.lower() == want for s in sockets) else "", ", ".join(
            dict.fromkeys(name.replace(" ", "_") for name in shown))))


def _node_ref(expr, made, line):
    """The output socket an expression names (noise, noise.Fac, noise[1], noise["Fac"]), or
    None when it names no node."""
    import ast
    if isinstance(expr, ast.Name):
        name, pick = expr.id, None
    elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        name, pick = expr.value.id, expr.attr
    elif isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name):
        index = expr.slice.value if isinstance(expr.slice, ast.Constant) else None
        name, pick = expr.value.id, index
    else:
        return None
    if name not in made:
        if isinstance(expr, ast.Name) and name in ("True", "False", "None"):
            return None
        raise ValueError("nodes: line {:d}: no node {!r} above this line{:s}".format(
            line, name, "; nodes so far: " + ", ".join(made) if made else ""))
    node = made[name]
    outputs = [s for s in node.outputs if s.enabled]
    if pick is None:
        if not outputs:
            raise ValueError("nodes: line {:d}: {:s} has no output".format(line, name))
        return outputs[0]
    if isinstance(pick, int):
        if not 0 <= pick < len(outputs):
            raise ValueError("nodes: line {:d}: {:s} has {:d} outputs, not [{:d}]".format(
                line, name, len(outputs), pick))
        return outputs[pick]
    return _node_socket(node.outputs, str(pick), line, node, "output")


def _node_value(expr, made, line):
    """("link", socket or [sockets]) or ("value", Python value) of an argument."""
    import ast
    socket = _node_ref(expr, made, line)
    if socket is not None:
        return "link", socket
    if isinstance(expr, (ast.List, ast.Tuple)):
        refs = [_node_ref(item, made, line) for item in expr.elts]
        if refs and all(refs):
            return "link", refs
    try:
        return "value", ast.literal_eval(expr)
    except ValueError:
        raise ValueError("nodes: line {:d}: {:s} is no value: numbers, (x, y, z), \"#rrggbb\", "
                         "\"text\" or a node above".format(line, ast.unparse(expr))) from None


def _node_gray(value):
    """True for a number that is a gray (linear, as it is), not a temperature of 1000 K up."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and \
        not 1000 <= value <= 40000


def _node_set_input(tree, socket, kind, value, line, node):
    """Link or set an input."""
    if kind == "link":
        sources = value if isinstance(value, list) else [value]
        if len(sources) > 1 and not socket.is_multi_input:
            raise ValueError("nodes: line {:d}: {:s}.{:s} takes one link, not {:d}".format(
                line, node.name, socket.name, len(sources)))
        for source in sources:
            if source.type == 'SHADER' and socket.type != 'SHADER':
                raise ValueError("nodes: line {:d}: a shader ({:s}.{:s}) can not go into "
                                 "{:s}.{:s}, a {:s}".format(
                                     line, source.node.name, source.name, node.name,
                                     socket.name, socket.type.lower()))
            tree.links.new(source, socket)
        return
    if not hasattr(socket, "default_value"):
        raise ValueError("nodes: line {:d}: {:s}.{:s} takes a link, not a value".format(
            line, node.name, socket.name))
    try:
        if socket.type == 'RGBA':
            if _node_gray(value):
                value = (float(value),) * 3 + (1.0,)
            elif isinstance(value, (tuple, list)) and len(value) == 4:
                value = (*col(value[:3]), float(value[3]))
            else:
                value = (*col(value), 1.0)
        elif socket.type == 'VECTOR' and isinstance(value, (int, float)):
            value = (float(value),) * len(socket.default_value)
        elif socket.type in _NODE_IDS and isinstance(value, str):
            found = getattr(bpy.data, _NODE_IDS[socket.type]).get(value)
            if found is None:
                raise ValueError("no {:s} {!r}".format(socket.type.lower(), value))
            value = found
        socket.default_value = value
    except (TypeError, ValueError) as error:
        raise ValueError("nodes: line {:d}: {:s}.{:s} ({:s}) can not be {!r}: {}".format(
            line, node.name, socket.name, socket.type.lower(), value, error)) from None


def _node_set_property(node, key, value, line):
    """Set a property of the node: operation="multiply", image="file.png", node_tree="Name"."""
    prop = node.bl_rna.properties[key]
    if prop.type == 'ENUM' and isinstance(value, str):
        items = prop.enum_items.keys()
        match = next((item for item in items if item.lower() == value.lower().replace(" ", "_")),
                     None)
        if match is None:
            import difflib
            close = difflib.get_close_matches(value.upper(), items, 3, 0.5)
            raise ValueError("nodes: line {:d}: {:s}.{:s} is not {!r}: {:s}".format(
                line, node.name, key, value, "close: " + " ".join(close) if close else
                "one of " + " ".join(items[:12]) + (" ..." if len(items) > 12 else "")))
        value = match
    elif prop.type == 'POINTER' and isinstance(value, str):
        kind = prop.fixed_type.identifier
        if kind == "Image":
            value = _tex_image(value, False) if os.path.isfile(
                os.path.abspath(bpy.path.abspath(value))) or not bpy.data.images.get(value) \
                else bpy.data.images[value]
        else:
            data = {"Object": bpy.data.objects, "NodeTree": bpy.data.node_groups,
                    "Material": bpy.data.materials, "Collection": bpy.data.collections,
                    "Text": bpy.data.texts}.get(kind)
            if data is None or data.get(value) is None:
                raise ValueError("nodes: line {:d}: no {:s} {!r} for {:s}.{:s}".format(
                    line, kind, value, node.name, key))
            value = data[value]
    try:
        setattr(node, key, value)
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("nodes: line {:d}: {:s}.{:s} can not be {!r}: {}".format(
            line, node.name, key, value, error)) from None


def _node_ramp(node, stops, line):
    """The stops of a Color Ramp: [(position, color), ...]."""
    try:
        stops = sorted(((float(p), c) for p, c in stops), key=lambda stop: stop[0])
    except (TypeError, ValueError):
        raise ValueError("nodes: line {:d}: stops are [(position, color), ...]".format(
            line)) from None
    elements = node.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(1.0)
    while len(elements) > len(stops) > 0:
        elements.remove(elements[-1])
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = (float(color),) * 3 + (1.0,) if _node_gray(color) else \
            (*col(color), 1.0)


# The name of a node made inside another's arguments: no name of the text starts so.
_NODE_INNER = "_aif_"


def _node_flat(body):
    """The statements of nodes(), each node made inside the arguments of another made first,
    as on a line of its own: Output(Principled(Base_Color="#c00")) is two nodes."""
    import ast
    flat, count = [], [0]

    def hoist(expr, line):
        if isinstance(expr, ast.Call) and isinstance(expr.func, (ast.Name, ast.Attribute)):
            inside(expr, line)
            count[0] += 1
            name = "{:s}{:d}".format(_NODE_INNER, count[0])
            made = ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=expr)
            made.lineno = line
            flat.append(made)
            return ast.Name(id=name, ctx=ast.Load())
        if isinstance(expr, (ast.Attribute, ast.Subscript)) and isinstance(expr.value, ast.Call):
            expr.value = hoist(expr.value, line)
        elif isinstance(expr, (ast.List, ast.Tuple)):
            expr.elts = [hoist(item, line) for item in expr.elts]
        return expr

    def inside(call, line):
        call.args = [hoist(arg, line) for arg in call.args]
        for keyword in call.keywords:
            if keyword.arg != "stops":
                keyword.value = hoist(keyword.value, line)

    for statement in body:
        if isinstance(getattr(statement, "value", None), ast.Call):
            inside(statement.value, statement.lineno)
        flat.append(statement)
    return flat


def nodes(target, text, clear=True):
    """Build a node tree from text, one node a line:  name = Type(input=value, ...).
    Type: a short name (Noise, Principled, ColorRamp, Mix, Math, Bump, Output ...) or the
    bl_idname. Inputs by name (spaces as _) or in order; a value is a number, (x, y, z), a color
    "#rrggbb" or "3200K", or a node above: noise (its first output), noise.Fac, noise[1].
    Lowercase keywords set properties: operation="multiply", data_type="RGBA", image="file".
    ColorRamp takes stops=[(0, "#000000"), (1, "#ffffff")], an image data=True (not color).
    target: a material or its name, a world, an object (its material), a node group. clear:
    the tree is emptied first. Returns {name: node}."""
    import ast
    import textwrap
    tree, owner, mat = _node_tree_of(target)
    try:
        body = ast.parse(textwrap.dedent(text)).body
    except SyntaxError as error:
        raise ValueError("nodes: line {:d}: {:s}".format(error.lineno or 0, error.msg)) from None
    if clear:
        tree.nodes.clear()
    made, order, depth = {}, [], {}
    common = set(bpy.types.Node.bl_rna.properties.keys()) - {"label", "hide", "mute"}
    for statement in _node_flat(body):
        line = statement.lineno
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and \
                isinstance(statement.targets[0], ast.Name) and \
                isinstance(statement.value, ast.Call):
            name, call = statement.targets[0].id, statement.value
        elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            name, call = None, statement.value
        else:
            raise ValueError("nodes: line {:d}: write name = Type(...) or Type(...)".format(line))
        if not isinstance(call.func, (ast.Name, ast.Attribute)):
            raise ValueError("nodes: line {:d}: a node type, as Noise(...)".format(line))
        word = call.func.id if isinstance(call.func, ast.Name) else call.func.attr
        if name in made:
            raise ValueError("nodes: line {:d}: {:s} is named twice".format(line, name))
        kind = _node_type(tree, owner, word, line)
        try:
            node = tree.nodes.new(kind)
        except RuntimeError as error:
            raise ValueError("nodes: line {:d}: {:s} does not go into a {:s}: {}".format(
                line, kind, tree.bl_idname, str(error).strip().split("\n")[-1])) from None
        if name and not name.startswith(_NODE_INNER):
            node.name = name
        own = set(node.bl_rna.properties.keys()) - common
        keywords = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}
        # Properties first: they decide which inputs there are.
        for key, expr in keywords.items():
            if key in own and key not in _NODE_SPECIAL:
                kind_of, value = _node_value(expr, made, line)
                if kind_of == "link":
                    raise ValueError("nodes: line {:d}: {:s} is a setting, not an input".format(
                        line, key))
                if key == "image" and isinstance(value, str) and \
                        "data" in keywords and ast.literal_eval(keywords["data"]):
                    value = _tex_image(value, True)
                _node_set_property(node, key, value, line)
        inputs = [s for s in node.inputs if s.enabled]
        for i, expr in enumerate(call.args):
            if i >= len(inputs):
                raise ValueError("nodes: line {:d}: {:s} has {:d} inputs, not {:d}".format(
                    line, node.name, len(inputs), len(call.args)))
            _node_set_input(tree, inputs[i], *_node_value(expr, made, line), line, node)
        for key, expr in keywords.items():
            if key in own and key not in _NODE_SPECIAL:
                continue
            if key == "stops" and node.bl_idname in ("ShaderNodeValToRGB",
                                                     "CompositorNodeValToRGB"):
                _node_ramp(node, ast.literal_eval(expr), line)
                continue
            if key == "data" and hasattr(node, "image"):
                continue
            socket = _node_socket(node.inputs, key, line, node, "input or setting")
            _node_set_input(tree, socket, *_node_value(expr, made, line), line, node)
        depth[node.name] = 1 + max((depth.get(link.from_node.name, -1)
                                    for socket in node.inputs for link in socket.links),
                                   default=-1)
        order.append(node)
        if name:
            made[name] = node
    # In columns by how many nodes are before each, in the order of the text.
    rows = {}
    for node in order:
        column = depth[node.name]
        node.location = (300.0 * column, -260.0 * rows.get(column, 0))
        rows[column] = rows.get(column, 0) + 1
    # Workbench (look --fast) shows the display color, it does not read the nodes.
    bsdf = next((n for n in order if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if mat is not None and bsdf is not None and not bsdf.inputs["Base Color"].is_linked:
        mat.diffuse_color = tuple(bsdf.inputs["Base Color"].default_value)
    return {name: node for name, node in made.items() if not name.startswith(_NODE_INNER)}


