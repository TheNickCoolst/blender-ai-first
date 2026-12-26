"""kit_66_props.py (kit part, loaded with the other kit_*.py parts).

Props and interiors: mug, books, plant, lamp, rooms.
"""

# -----------------------------------------------------------------------------
# Props: the small things that make a room lived in (a mug, books, a laptop, a plant), each one
# object of the size it has in a shop, with materials that look like it; and a furnished room in
# one call. By hand a mug is a lathe profile, a handle along a bent tube and two materials; an
# agent then forgets the coffee, or sets the mug into the table top.

# The kinds of prop(): width (x), depth (y), height (z) in meters, and their materials (slot 0
# first: what mat= replaces).
PROPS = {
    "mug": (0.12, 0.085, 0.1), "cup": (0.135, 0.115, 0.07), "glass": (0.07, 0.07, 0.12),
    "wine_glass": (0.08, 0.08, 0.21), "bottle": (0.075, 0.075, 0.3), "plate": (0.26, 0.26, 0.02),
    "bowl": (0.16, 0.16, 0.07), "vase": (0.13, 0.13, 0.32), "book": (0.17, 0.24, 0.03),
    "books": (0.4, 0.17, 0.25), "laptop": (0.32, 0.3, 0.23), "phone": (0.075, 0.15, 0.008),
    "monitor": (0.6, 0.2, 0.48), "tv": (1.25, 0.3, 0.8), "plant": (0.4, 0.4, 0.7),
    "candle": (0.06, 0.06, 0.16), "clock": (0.3, 0.04, 0.3), "frame": (0.5, 0.03, 0.4),
    "rug": (2.0, 1.4, 0.012), "crate": (0.5, 0.4, 0.35), "barrel": (0.6, 0.6, 0.9),
    "box": (0.4, 0.3, 0.3), "pillow": (0.5, 0.15, 0.45),
    # Outside: a park, a street, a garden.
    "bench": (1.6, 0.6, 0.8), "lamp_post": (0.4, 0.35, 3.5), "mailbox": (0.4, 0.3, 1.3),
    "trash_can": (0.5, 0.5, 0.9), "hydrant": (0.4, 0.3, 0.8), "planter": (0.8, 0.8, 1.0),
    "bollard": (0.2, 0.2, 0.9), "fence": (2.0, 0.06, 1.0),
    # A kitchen: appliances, pots and food.
    "toaster": (0.28, 0.17, 0.19), "kettle": (0.24, 0.17, 0.25), "microwave": (0.5, 0.38, 0.3),
    "fridge": (0.6, 0.65, 1.8), "pot": (0.3, 0.22, 0.17), "pan": (0.47, 0.28, 0.06),
    "apple": (0.08, 0.08, 0.09), "bread": (0.3, 0.13, 0.11), "cake": (0.24, 0.24, 0.13),
    "pizza": (0.32, 0.32, 0.025)}

# The default materials: (name, maker); made once, kept when there (a change of yours stays).
_PROP_LOOKS = {
    "ceramic": ("Ceramic", lambda: plastic("Ceramic", "#f2efe8", 0.15, coat=0.6)),
    "coffee": ("Coffee", lambda: pbr("Coffee", "#4a2c1a", 0.05)),
    "glass": ("Glass", lambda: glass("Glass")),
    "wine": ("Wine", lambda: glass("Wine", "#7a0f1e", 0.0, 1.35)),
    "bottle": ("Bottle glass", lambda: glass("Bottle glass", "#3f7a4a", 0.02, 1.5)),
    "label": ("Label", lambda: pbr("Label", "#efe6cf", 0.7)),
    "cover": ("Book cover", lambda: pbr("Book cover", "#7a2e2a", 0.6)),
    "cover2": ("Book cover blue", lambda: pbr("Book cover blue", "#2d4a6b", 0.6)),
    "cover3": ("Book cover green", lambda: pbr("Book cover green", "#3d5a3a", 0.6)),
    "pages": ("Pages", lambda: pbr("Pages", "#f1ead6", 0.85)),
    "case": ("Aluminium", lambda: metal("Aluminium", "aluminium", 0.35)),
    "black": ("Black plastic", lambda: plastic("Black plastic", "#2a2b2e", 0.4)),
    "screen": ("Screen", lambda: pbr("Screen", "#202329", 0.08, emission="#1b2838", strength=0.6)),
    "terracotta": ("Terracotta", lambda: pbr("Terracotta", "#b5603a", 0.8)),
    "soil": ("Soil", lambda: pbr("Soil", "#3a2a1d", 1.0)),
    "leaves": ("Leaves", lambda: pbr("Leaves", "#3f6f2a", 0.6)),
    "wax": ("Wax", lambda: pbr("Wax", "#f3ead2", 0.4)),
    # Glowing, not a flat color, which check asks to keep from AgX.
    "flame": ("Flame", lambda: pbr("Flame", "#ffb347", 0.5, emission="#ffb347", strength=1.0)),
    "dial": ("Dial", lambda: pbr("Dial", "#f7f5ef", 0.5)),
    "wood": ("Wood", lambda: pbr("Wood", "#8a5a35", roughness=0.55)),
    "picture": ("Picture", lambda: pbr("Picture", "#6f8fb0", 0.6)),
    "rug": ("Rug", lambda: fabric("Rug", "#9c4a3a")),
    "iron": ("Iron", lambda: metal("Iron", "iron", 0.5)),
    "cardboard": ("Cardboard", lambda: pbr("Cardboard", "#b88c5a", 0.9)),
    "tape": ("Tape", lambda: pbr("Tape", "#d9c49a", 0.3)),
    "cushion": ("Cushion", lambda: fabric("Cushion", "#c9b28a")),
    "lamp_glass": ("Lamp glass", lambda: pbr("Lamp glass", "#fff1d6", 0.15,
                                             emission="#ffd8a0", strength=1.5)),
    "yellow": ("Yellow paint", lambda: plastic("Yellow paint", "#e0a810", 0.35)),
    "green": ("Green paint", lambda: plastic("Green paint", "#2f5a3a", 0.45)),
    "red": ("Red paint", lambda: plastic("Red paint", "#b0221c", 0.4)),
    "white": ("White paint", lambda: plastic("White paint", "#ecebe6", 0.5)),
    "concrete": ("Concrete", lambda: pbr("Concrete", "#9a9894", 0.85)),
    "dark_metal": ("Dark metal", lambda: plastic("Dark metal", "#3a3d40", 0.45)),
    "reflector": ("Reflector", lambda: pbr("Reflector", "#e9e7df", 0.3)),
    "steel": ("Steel", lambda: metal("Steel", "steel", 0.3)),
    "appliance": ("Appliance white", lambda: plastic("Appliance white", "#eeedea", 0.3)),
    "door_glass": ("Door glass", lambda: pbr("Door glass", "#24282c", 0.1)),
    "apple": ("Apple", lambda: plastic("Apple", "#a8201a", 0.4, coat=0.3)),
    "crust": ("Crust", lambda: pbr("Crust", "#b06a2e", 0.7)),
    "sponge": ("Sponge cake", lambda: pbr("Sponge cake", "#e2bd84", 0.85)),
    "icing": ("Icing", lambda: plastic("Icing", "#f3ede4", 0.35)),
    "cherry": ("Cherry", lambda: plastic("Cherry", "#9e1020", 0.2, coat=0.5)),
    "tomato": ("Tomato sauce", lambda: pbr("Tomato sauce", "#b3301f", 0.5)),
    "cheese": ("Cheese", lambda: pbr("Cheese", "#eec45a", 0.5)),
    "salami": ("Salami", lambda: pbr("Salami", "#9a2f2a", 0.5)),
}
_PROP_MATS = {
    "mug": ("ceramic", "coffee"), "cup": ("ceramic", "coffee"), "glass": ("glass",),
    "wine_glass": ("glass", "wine"), "bottle": ("bottle", "label"), "plate": ("ceramic",),
    "bowl": ("ceramic",), "vase": ("ceramic",), "book": ("cover", "pages"),
    "books": ("cover", "pages", "cover2", "cover3"), "laptop": ("case", "screen", "black"),
    "phone": ("black", "screen"), "monitor": ("black", "screen"), "tv": ("black", "screen"),
    "plant": ("terracotta", "soil", "leaves"), "candle": ("wax", "flame", "black"),
    "clock": ("wood", "dial", "black"), "frame": ("wood", "picture"), "rug": ("rug",),
    "crate": ("wood",), "barrel": ("wood", "iron"), "box": ("cardboard", "tape"),
    "pillow": ("cushion",), "bench": ("wood", "iron"), "lamp_post": ("dark_metal", "lamp_glass"),
    "mailbox": ("yellow", "dark_metal", "black"), "trash_can": ("green", "dark_metal", "black"),
    "hydrant": ("red", "dark_metal"), "planter": ("concrete", "soil", "leaves"),
    "bollard": ("dark_metal", "reflector"), "fence": ("white",),
    "toaster": ("steel", "black"), "kettle": ("steel", "black"),
    "microwave": ("appliance", "door_glass", "black"), "fridge": ("appliance", "steel", "black"),
    "pot": ("steel", "black"), "pan": ("black", "black"), "apple": ("apple", "wood"),
    "bread": ("crust",), "cake": ("sponge", "icing", "cherry"),
    "pizza": ("crust", "tomato", "cheese", "salami")}


def _spin(bm, profile, index=0, segments=32, smooth=True):
    """A closed solid in bm: profile [(r, z), ...] turned around Z, from the axis round the
    outside and back to the axis (r 0 at both ends); its faces, normals out."""
    import bmesh
    rings = []
    for r, z in profile:
        if r <= 1e-6:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / segments),
                                        r * math.sin(2 * math.pi * k / segments), z))
                          for k in range(segments)])
    faces = []
    for low, high in zip(rings, rings[1:]):
        if len(low) == 1 and len(high) == 1:
            continue
        for k in range(segments):
            k1 = (k + 1) % segments
            if len(low) == 1:
                verts = (low[0], high[k], high[k1])
            elif len(high) == 1:
                verts = (low[k], low[k1], high[0])
            else:
                verts = (low[k], low[k1], high[k1], high[k])
            faces.append(bm.faces.new(verts))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for face in faces:
        face.material_index = index
        face.smooth = smooth
    return faces


def _cup_profile(radius, height, wall, bottom, flare=1.0, foot=1.0):
    """The (r, z) profile of an open vessel: outside up, rim, inside down. flare: the top's
    radius over the bottom's; foot: the outside bottom's radius over the radius."""
    top = radius * flare
    inner_top, inner_bottom = top - wall, radius * foot - wall if foot < 1 else radius - wall
    return [(0.0, 0.0), (radius * foot - wall * 0.5, 0.0), (radius * foot, wall * 0.5),
            (top, height - wall * 0.5), (top - wall * 0.5, height),
            (inner_top, height - wall * 0.3), (inner_bottom, bottom), (0.0, bottom)]


def _prop_parts(bm, kind, w, d, h, rng):
    """The parts of a prop in bm, standing on z 0, centered on x and y (wall things: their back
    on y 0, facing -y)."""
    if kind in ("mug", "cup"):
        r = d / 2 if kind == "mug" else d / 2 / 1.15
        mug = kind == "mug"
        profile = _cup_profile(r, h, 0.005, 0.008, 1.0 if mug else 1.15, 1.0 if mug else 0.7)
        _spin(bm, profile)
        # The coffee: inside the wall, from the bottom up to 0.8 of the height.
        (r0, z0), (r1, z1) = profile[6], profile[5]
        level = h * 0.8
        _spin(bm, [(0.0, z0 + 0.001), (r0 - 0.001, z0 + 0.001),
                   (r0 + (r1 - r0) * (level - z0) / (z1 - z0) - 0.001, level), (0.0, level)], 1)
        # The handle: a bent tube from the wall out to +x and back.
        tube = min(0.007, h * 0.08)
        reach = (w - d / 2 - r * 0.9 - tube) / 0.95
        low, span = h * (0.25 if mug else 0.35), h * (0.5 if mug else 0.4)
        path = [Vector((r * 0.9 + reach * 0.95 * math.sin(math.pi * t / 16), 0.0,
                        low + span * (1 - math.cos(math.pi * t / 16)) / 2)) for t in range(17)]
        _taper(bm, path, tube, tube, 12)
    elif kind == "glass":
        _spin(bm, _cup_profile(w / 2 / 1.14, h, 0.0025, 0.012, flare=1.14))
    elif kind == "wine_glass":
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r * 0.85, 0.0), (r * 0.85, 0.003), (0.005, 0.01),
                   (0.004, h * 0.45), (r * 0.7, h * 0.55), (r, h * 0.75), (r * 0.82, h),
                   (r * 0.82 - 0.0015, h), (r - 0.0015, h * 0.75), (r * 0.7 - 0.0015, h * 0.56),
                   (0.0, h * 0.47)])
        _spin(bm, [(0.0, h * 0.475), (r * 0.7 - 0.002, h * 0.56), (r - 0.002, h * 0.68),
                   (0.0, h * 0.68)], 1)
    elif kind == "bottle":
        r = w / 2
        neck = r * 0.36
        _spin(bm, [(0.0, 0.0), (r - 0.004, 0.0), (r, 0.004), (r, h * 0.6), (r * 0.8, h * 0.7),
                   (neck, h * 0.8), (neck, h * 0.97), (neck * 1.15, h * 0.975),
                   (neck * 1.15, h), (0.0, h)])
        _spin(bm, [(0.0, h * 0.2), (r + 0.0006, h * 0.2), (r + 0.0006, h * 0.45),
                   (0.0, h * 0.45)], 1)
    elif kind == "plate":
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r * 0.55, 0.0), (r * 0.6, h * 0.4), (r, h), (r - 0.004, h),
                   (r * 0.6, h * 0.55), (0.0, h * 0.5)])
    elif kind == "bowl":
        r = w / 2
        profile = [(0.0, 0.0), (r * 0.45, 0.0)]
        profile += [(r * (0.45 + 0.55 * math.sin(math.pi / 2 * t / 6)),
                     h * (1 - math.cos(math.pi / 2 * t / 6))) for t in range(1, 7)]
        profile += [(r - 0.004, h)] + [(r * 0.97 * math.sin(math.pi / 2 * t / 6),
                                        0.006 + (h - 0.006) * (1 - math.cos(math.pi / 2 * t /
                                                                            6)))
                                       for t in range(5, -1, -1)]
        _spin(bm, profile)
    elif kind == "vase":
        r = w / 2 / 0.87
        outer = [(r * (0.55 + 0.45 * math.sin(math.pi * t / 10 * 1.2) ** 2 * (1 - t / 14)),
                  h * t / 10) for t in range(11)]
        _spin(bm, [(0.0, 0.0)] + outer + [(outer[-1][0] - 0.005, h),
                                          (outer[-1][0] - 0.006, h * 0.6), (0.0, 0.01)])
    elif kind == "book":
        _block(bm, (-w / 2, -d / 2, 0), (w / 2, d / 2, 0.003))
        _block(bm, (-w / 2, -d / 2, h - 0.003), (w / 2, d / 2, h))
        _block(bm, (-w / 2, d / 2 - 0.004, 0.003), (w / 2, d / 2, h - 0.003))
        _block(bm, (-w / 2 + 0.003, -d / 2 + 0.002, 0.003), (w / 2 - 0.003, d / 2 - 0.004,
                                                            h - 0.003), soft=True)
    elif kind == "books":
        # Upright on a shelf, spines toward -y, side by side along x; heights vary.
        x = -w / 2
        while True:
            thick = rng.uniform(0.018, 0.05)
            if x + thick > w / 2:
                break
            tall = h * rng.uniform(0.78, 1.0)
            deep = d * rng.uniform(0.85, 1.0)
            start = len(bm.verts)
            _block(bm, (x, -d / 2, 0), (x + thick, -d / 2 + deep, tall))
            _faces_from(bm, start, rng.choice((0, 2, 3)))
            start = len(bm.verts)
            _block(bm, (x + 0.002, -d / 2 + 0.004, 0.004), (x + thick - 0.002, -d / 2 + deep +
                                                            0.0008, tall - 0.004), soft=True)
            x += thick + 0.001
    elif kind == "laptop":
        base = 0.016
        # The lid open at 110 degrees, hinged at the back edge of the base, leaning back.
        lid = (h - base) / math.cos(math.radians(20))
        back = d / 2 - lid * math.sin(math.radians(20))
        _block(bm, (-w / 2, -d / 2, 0), (w / 2, back, base))
        start = len(bm.verts)
        _block(bm, (-w / 2 + 0.02, back - 0.13, base), (w / 2 - 0.02, back - 0.03,
                                                        base + 0.001))
        _faces_from(bm, start, 2)
        hinge = Vector((0.0, back, base))
        tilt = Matrix.Rotation(math.radians(-20), 3, "X")
        for low, high, index in (((-w / 2, -0.006, 0.0), (w / 2, 0.0, lid), 0),
                                 ((-w / 2 + 0.012, -0.0068, 0.012),
                                  (w / 2 - 0.012, -0.0058, lid - 0.012), 1)):
            start = len(bm.verts)
            _block(bm, low, high)
            for vert in _faces_from(bm, start, index):
                vert.co = tilt @ vert.co + hinge
    elif kind == "phone":
        _block(bm, (-w / 2, -d / 2, 0), (w / 2, d / 2, h - 0.0005))
        _block(bm, (-w / 2 + 0.003, -d / 2 + 0.004, h - 0.0006), (w / 2 - 0.003, d / 2 - 0.004,
                                                                  h), soft=True)
    elif kind in ("monitor", "tv"):
        panel = 0.03 if kind == "monitor" else 0.05
        low = h * (0.28 if kind == "monitor" else 0.08)
        y = 0.0
        _block(bm, (-w / 2, y - panel / 2, low), (w / 2, y + panel / 2, h))
        _block(bm, (-w / 2 + 0.012, y - panel / 2 - 0.001, low + 0.012),
               (w / 2 - 0.012, y - panel / 2 + 0.0005, h - 0.012), soft=True)
        _block(bm, (-0.025, y + panel / 2, 0.012), (0.025, y + panel / 2 + 0.02, low + h * 0.2))
        foot = min(d, 0.25) if kind == "monitor" else d
        fw = w * (0.4 if kind == "monitor" else 0.6)
        _block(bm, (-fw / 2, -foot / 2, 0), (fw / 2, foot / 2, 0.012))
    elif kind == "plant":
        pot_r, pot_h = w * 0.3, h * 0.32
        _spin(bm, _cup_profile(pot_r * 0.75, pot_h, 0.012, 0.02, flare=1.33))
        _spin(bm, [(0.0, pot_h * 0.85), (pot_r - 0.014, pot_h * 0.85), (pot_r - 0.014,
                                                                         pot_h * 0.87),
                   (0.0, pot_h * 0.87)], 1)
        # Long leaves out of the soil, arching up and over, the outer ones lower.
        count = 15
        for i in range(count):
            a = 2 * math.pi * i * 0.618 + rng.uniform(-0.2, 0.2)
            rise = 1.0 - 0.6 * i / count
            _leaf(bm, Vector((math.cos(a) * pot_r * 0.2, math.sin(a) * pot_r * 0.2,
                              pot_h * 0.86)), a, (h - pot_h) * rng.uniform(1.0, 1.25),
                  w * 0.09, rise, w / 2 - pot_r * 0.2, 2)
    elif kind == "candle":
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r, 0.0), (r, h * 0.7), (r * 0.9, h * 0.72), (0.0, h * 0.71)])
        _spin(bm, [(0.0, h * 0.71), (0.0012, h * 0.71), (0.0012, h * 0.76), (0.0, h * 0.76)], 2,
              8)
        _spin(bm, [(0.0, h * 0.75), (0.006, h * 0.8), (0.0075, h * 0.85), (0.004, h * 0.92),
                   (0.0, h)], 1, 12)
    elif kind == "clock":
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r, 0.0), (r, d), (r - 0.012, d), (r - 0.012, d * 0.6),
                   (0.0, d * 0.6)], 0, 48)
        _spin(bm, [(0.0, d * 0.58), (r - 0.0125, d * 0.58), (r - 0.0125, d * 0.605),
                   (0.0, d * 0.605)], 1, 48)
        for length, angle, thick in ((r * 0.55, 300, 0.008), (r * 0.8, 60, 0.005)):
            start = len(bm.verts)
            _block(bm, (-thick / 2, -thick / 2, d * 0.61), (thick / 2, length, d * 0.61 + 0.003))
            turn = Matrix.Rotation(math.radians(-angle), 3, "Z")
            for vert in _faces_from(bm, start, 2):
                vert.co = turn @ vert.co
        # Standing up, the dial toward -y, the back on y 0 (on a wall), the middle at h / 2.
        turn = Matrix.Rotation(math.radians(90), 3, "X")
        for vert in bm.verts:
            vert.co = turn @ vert.co + Vector((0.0, 0.0, h / 2))
    elif kind == "frame":
        border = min(w, h) * 0.08
        y0, y1 = -d, 0.0
        _block(bm, (-w / 2, y0, 0), (w / 2, y1, border))
        _block(bm, (-w / 2, y0, h - border), (w / 2, y1, h))
        _block(bm, (-w / 2, y0, border), (-w / 2 + border, y1, h - border))
        _block(bm, (w / 2 - border, y0, border), (w / 2, y1, h - border))
        _block(bm, (-w / 2 + border, y1 - 0.006, border), (w / 2 - border, y1, h - border),
               soft=True)
    elif kind == "rug":
        _block(bm, (-w / 2, -d / 2, 0), (w / 2, d / 2, h))
    elif kind == "crate":
        slat, gap = 0.012, 0.02
        rows = max(2, int(h / 0.09))
        tall = (h - gap * (rows - 1)) / rows
        for i in range(rows):
            z = i * (tall + gap)
            for sy in (-1, 1):
                _block(bm, (-w / 2, sy * d / 2 - (slat if sy > 0 else 0), z),
                       (w / 2, sy * d / 2 + (slat if sy < 0 else 0), z + tall))
            for sx in (-1, 1):
                _block(bm, (sx * w / 2 - (slat if sx > 0 else 0), -d / 2 + slat, z),
                       (sx * w / 2 + (slat if sx < 0 else 0), d / 2 - slat, z + tall))
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * (w / 2 - slat - 0.02), sy * (d / 2 - slat - 0.02)
                _block(bm, (x - 0.02, y - 0.02, 0), (x + 0.02, y + 0.02, h))
        _block(bm, (-w / 2 + slat, -d / 2 + slat, 0), (w / 2 - slat, d / 2 - slat, slat))
    elif kind == "barrel":
        r = w / 2
        profile = [(0.0, 0.0)] + [(r * (0.82 + 0.18 * math.sin(math.pi * t / 12)), h * t / 12)
                                  for t in range(13)] + [(r * 0.8, h - 0.02), (0.0, h - 0.02)]
        _spin(bm, profile, 0, 32)
        for t in (0.12, 0.35, 0.65, 0.88):
            z = h * t
            rr = r * (0.82 + 0.18 * math.sin(math.pi * t)) + 0.004
            _spin(bm, [(0.0, z - 0.02), (rr, z - 0.02), (rr, z + 0.02), (0.0, z + 0.02)], 1, 32)
    elif kind == "box":
        _block(bm, (-w / 2, -d / 2, 0), (w / 2, d / 2, h))
        _block(bm, (-0.025, -d / 2 - 0.0008, h * 0.6), (0.025, d / 2 + 0.0008, h + 0.0008),
               soft=True)
    elif kind == "pillow":
        # A cube cut fine, puffed in the middle and pinched at the seams, standing up.
        import bmesh
        made = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.subdivide_edges(bm, edges=list({e for v in made["verts"]
                                                  for e in v.link_edges}), cuts=9,
                                  use_grid_fill=True)
        for vert in bm.verts:
            x, y, z = vert.co
            puff = (1 - (2 * x) ** 4) * (1 - (2 * z) ** 4)
            vert.co = Vector((x * w, y * d * (0.15 + 0.85 * puff), (z + 0.5) * h))
        for face in bm.faces:
            face.smooth = True
    elif kind == "bench":
        # A park bench: wooden slats on two iron sides; the back leans back toward +y.
        for x in (-w / 2 + 0.15, w / 2 - 0.15):
            start = len(bm.verts)
            _block(bm, (x - 0.025, -d / 2 + 0.03, 0.0), (x + 0.025, -d / 2 + 0.08, 0.42))
            _block(bm, (x - 0.025, -d / 2 + 0.03, 0.39), (x + 0.025, d / 2 - 0.12, 0.43))
            _faces_from(bm, start, 1)
            _vrod(bm, (x, d / 2 - 0.2, 0.005), (x, d / 2 - 0.05, h - 0.005), 0.022, 1)
        for i in range(5):
            y0 = -d / 2 + i * 0.09
            _block(bm, (-w / 2, y0, 0.43), (w / 2, y0 + 0.075, 0.46))
        lean = math.atan2(0.15, h - 0.02)
        for i in range(3):
            start = len(bm.verts)
            z0 = 0.5 + i * 0.1
            _block(bm, (-w / 2, -0.012, z0), (w / 2, 0.012, z0 + 0.075))
            bm.verts.ensure_lookup_table()
            for vert in bm.verts[start:]:
                rise = vert.co.z
                vert.co.y += d / 2 - 0.2 + rise * math.tan(lean) + 0.035
        for face in bm.faces:
            face.smooth = False
    elif kind == "lamp_post":
        # A street lamp: a stepped foot, a pole getting thinner, a glass lantern, a cap.
        _spin(bm, [(0.0, 0.0), (0.12, 0.0), (0.12, 0.08), (0.09, 0.12), (0.09, 0.3),
                   (0.05, 0.36), (0.035, h - 0.4), (0.05, h - 0.38), (0.0, h - 0.38)], 0, 24)
        _spin(bm, [(0.0, h - 0.379), (w / 2 * 0.6, h - 0.379), (w / 2 * 0.8, h - 0.1),
                   (0.0, h - 0.1)], 1, 6, smooth=False)
        _spin(bm, [(0.0, h - 0.4), (0.07, h - 0.4), (0.07, h - 0.37), (0.0, h - 0.37)], 0, 6,
              smooth=False)
        _spin(bm, [(0.0, h - 0.11), (w / 2, h - 0.11), (w / 2, h - 0.08), (0.03, h - 0.01),
                   (0.03, h), (0.0, h)], 0, 6, smooth=False)
    elif kind == "mailbox":
        # A post box on a post: a box with a round top and a slot in front.
        import bmesh
        start = len(bm.verts)
        _block(bm, (-0.04, -0.04, 0.0), (0.04, 0.04, 0.8))
        _faces_from(bm, start, 1)
        _block(bm, (-w / 2, -d / 2, 0.75), (w / 2, d / 2, h - d / 2))
        # The round top: a cylinder along x, half in the box.
        made = bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=d / 2,
                                     radius2=d / 2, depth=w)
        for vert in made["verts"]:
            vert.co = Vector((vert.co.z, vert.co.y, vert.co.x + h - d / 2))
        bmesh.ops.recalc_face_normals(bm, faces=list({face for vert in made["verts"]
                                                      for face in vert.link_faces}))
        start = len(bm.verts)
        _block(bm, (-0.1, -d / 2 - 0.002, h - d / 2 - 0.2), (0.1, -d / 2 + 0.01,
                                                              h - d / 2 - 0.17))
        _faces_from(bm, start, 2)
        for face in bm.faces:
            face.smooth = False
    elif kind == "trash_can":
        # A round bin: a painted body, iron bands, a lid with a dark opening.
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r - 0.03, 0.0), (r - 0.02, 0.02), (r - 0.01, h - 0.06),
                   (r - 0.012, h - 0.05), (0.0, h - 0.05)], 0, 32)
        for t in (0.1, 0.5):
            z = h * t
            rr = r - 0.03 + 0.02 * (z - 0.02) / (h - 0.08) + 0.006
            _spin(bm, [(0.0, z), (rr, z), (rr, z + 0.03), (0.0, z + 0.03)], 1, 32)
        _spin(bm, [(0.0, h - 0.06), (r, h - 0.06), (r, h - 0.025), (r * 0.6, h), (0.0, h)],
              1, 32)
        _spin(bm, [(0.0, h - 0.01), (r * 0.35, h - 0.01), (r * 0.35, h + 0.0005),
                   (0.0, h + 0.0005)], 2, 32)
    elif kind == "hydrant":
        # A fire hydrant: a red body on a flange, a domed cap, two side outlets and a big one
        # in front, each with an iron cap.
        _spin(bm, [(0.0, 0.0), (d / 2, 0.0), (d / 2, 0.05), (0.11, 0.07), (0.11, h * 0.75),
                   (0.13, h * 0.77), (0.13, h * 0.82), (0.1, h * 0.84), (0.07, h * 0.95),
                   (0.025, h * 0.96), (0.025, h), (0.0, h)], 0, 32)
        z = h * 0.55
        for side in (-1, 1):
            _vrod(bm, (side * 0.1, 0.0, z), (side * (w / 2 - 0.03), 0.0, z), 0.045, 0)
            _vrod(bm, (side * (w / 2 - 0.035), 0.0, z), (side * w / 2, 0.0, z), 0.05, 1)
        _vrod(bm, (0.0, -0.1, z - 0.06), (0.0, -d / 2 + 0.03, z - 0.06), 0.06, 0)
        _vrod(bm, (0.0, -d / 2 + 0.035, z - 0.06), (0.0, -d / 2, z - 0.06), 0.065, 1)
    elif kind == "planter":
        # A concrete trough with soil and a round shrub in it, the shrub up to h.
        side, tall, wall = w / 2, 0.45, 0.05
        _block(bm, (-side, -side, 0.0), (side, side, 0.06))
        for low, high in (((-side, -side), (side, -side + wall)), ((-side, side - wall),
                          (side, side)), ((-side, -side + wall), (-side + wall, side - wall)),
                          ((side - wall, -side + wall), (side, side - wall))):
            _block(bm, (low[0], low[1], 0.0), (high[0], high[1], tall))
        start = len(bm.verts)
        _block(bm, (-side + wall, -side + wall, 0.06), (side - wall, side - wall, tall - 0.04))
        _faces_from(bm, start, 1)
        start = len(bm.verts)
        offset = Vector([rng.uniform(0.0, 100.0) for _axis in range(3)])
        _blob(bm, (0.0, 0.0, tall + 0.22), side * 0.75, rng, offset)
        for _clump in range(4):
            angle = rng.uniform(0.0, 2 * math.pi)
            _blob(bm, (math.cos(angle) * side * 0.4, math.sin(angle) * side * 0.4,
                       tall + 0.12), side * rng.uniform(0.35, 0.45), rng, offset)
        verts = _faces_from(bm, start, 2)
        low = tall - 0.06
        top = max(vert.co.z for vert in verts)
        for vert in verts:
            vert.co.x = max(-side + 0.01, min(side - 0.01, vert.co.x))
            vert.co.y = max(-side + 0.01, min(side - 0.01, vert.co.y))
            vert.co.z = low + (vert.co.z - low) * (h - low) / (top - low)
    elif kind == "bollard":
        # A street bollard: a dark post with a domed top and a light band.
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r, 0.0), (r * 0.85, 0.03), (r * 0.85, h - 0.08),
                   (r * 0.7, h - 0.03), (r * 0.35, h), (0.0, h)], 0, 32)
        _spin(bm, [(0.0, h - 0.2), (r * 0.85 + 0.003, h - 0.2), (r * 0.85 + 0.003, h - 0.15),
                   (0.0, h - 0.15)], 1, 32)
    elif kind == "fence":
        # A picket fence: two posts, two rails behind, pointed pickets in front.
        _block(bm, (-w / 2, -d / 2, 0.0), (-w / 2 + 0.08, d / 2, h - 0.05))
        _block(bm, (w / 2 - 0.08, -d / 2, 0.0), (w / 2, d / 2, h - 0.05))
        for z in (0.2, 0.7):
            _block(bm, (-w / 2 + 0.08, 0.005, z), (w / 2 - 0.08, 0.025, z + 0.07))
        count = int((w - 0.2) / 0.12)
        for i in range(count):
            x = -w / 2 + 0.1 + (w - 0.2) * (i + 0.5) / count
            front = [bm.verts.new((x + dx, -0.015, z)) for dx, z in (
                (-0.035, 0.05), (0.035, 0.05), (0.035, h - 0.06), (0.0, h), (-0.035, h - 0.06))]
            back = [bm.verts.new((v.co.x, 0.005, v.co.z)) for v in front]
            bm.faces.new(front[::-1])
            bm.faces.new(back)
            for k in range(5):
                k1 = (k + 1) % 5
                bm.faces.new((front[k], front[k1], back[k1], back[k]))
    elif kind == "toaster":
        # A toaster: a steel body with soft corners, two slots on top, a lever at the side.
        import bmesh
        start = len(bm.verts)
        _block(bm, (-w / 2, -d / 2, 0.0), (w / 2 - 0.012, d / 2, h))
        bm.verts.ensure_lookup_table()
        edges = list({e for v in bm.verts[start:] for e in v.link_edges if abs(
            e.verts[0].co.z - e.verts[1].co.z) > 1e-6})
        bmesh.ops.bevel(bm, geom=edges, offset=0.03, segments=4, affect='EDGES')
        for y in (-d * 0.2, d * 0.2):
            start = len(bm.verts)
            _block(bm, (-w * 0.32, y - 0.015, h - 0.004), (w * 0.32, y + 0.015, h + 0.0005))
            _faces_from(bm, start, 1)
        start = len(bm.verts)
        _block(bm, (w / 2 - 0.012, -0.02, h * 0.6), (w / 2, 0.02, h * 0.7))
        _faces_from(bm, start, 1)
    elif kind == "kettle":
        # An electric kettle: a body narrowing up, a lid with a knob, a spout to -x, a
        # handle to +x, on a black base.
        r = d / 2
        _spin(bm, [(0.0, 0.0), (r, 0.0), (r, 0.02), (0.0, 0.02)], 1, 32)
        _spin(bm, [(0.0, 0.02), (r * 0.98, 0.02), (r, h * 0.3), (r * 0.82, h * 0.85),
                   (r * 0.7, h * 0.88), (0.0, h * 0.88)], 0, 32)
        _spin(bm, [(0.0, h * 0.87), (r * 0.18, h * 0.87), (r * 0.18, h * 0.95),
                   (r * 0.12, h), (0.0, h)], 1, 16)
        _taper(bm, [Vector((-r * 0.75, 0.0, h * 0.55)), Vector((-r * 1.05, 0.0, h * 0.75)),
                    Vector((-w / 2 + 0.008, 0.0, h * 0.88))], 0.022, 0.008, 12)
        path = [Vector((r * 0.85 + (w / 2 - r * 0.85 - 0.012) * math.sin(math.pi * t / 12),
                        0.0, h * 0.2 + h * 0.6 * (1 - math.cos(math.pi * t / 12)) / 2))
                for t in range(13)]
        start = len(bm.verts)
        _taper(bm, path, 0.012, 0.012, 10)
        _faces_from(bm, start, 1)
    elif kind == "microwave":
        # A microwave: a white box, a dark glass door, a panel of buttons to the right.
        _block(bm, (-w / 2, -d / 2 + 0.003, 0.0), (w / 2, d / 2, h))
        start = len(bm.verts)
        _block(bm, (-w / 2 + 0.02, -d / 2, 0.03), (w * 0.22, -d / 2 + 0.004, h - 0.03))
        _faces_from(bm, start, 1)
        for row in range(3):
            for col in range(2):
                start = len(bm.verts)
                x = w * 0.3 + col * 0.04
                z = h * 0.65 - row * 0.045
                _block(bm, (x, -d / 2, z), (x + 0.03, -d / 2 + 0.004, z + 0.025))
                _faces_from(bm, start, 2)
    elif kind == "fridge":
        # A fridge: a white cabinet, a freezer door below a fridge door, steel handles.
        _block(bm, (-w / 2, -d / 2 + 0.04, 0.0), (w / 2, d / 2, h))
        split = h * 0.62
        for low, high in ((0.02, split - 0.006), (split + 0.006, h - 0.01)):
            _block(bm, (-w / 2 + 0.005, -d / 2 + 0.015, low), (w / 2 - 0.005, -d / 2 + 0.041,
                                                                high))
        for low, high in ((split - 0.35, split - 0.05), (split + 0.06, split + 0.46)):
            _vrod(bm, (w / 2 - 0.06, -d / 2 + 0.012, low), (w / 2 - 0.06, -d / 2 + 0.012, high),
                  0.012, 1)
            for z in (low + 0.02, high - 0.02):
                _vrod(bm, (w / 2 - 0.06, -d / 2 + 0.012, z), (w / 2 - 0.06, -d / 2 + 0.02, z),
                      0.008, 1)
        start = len(bm.verts)
        _block(bm, (-w / 2, -d / 2 + 0.035, 0.0), (w / 2, -d / 2 + 0.042, 0.02))
        _faces_from(bm, start, 2)
    elif kind == "pot":
        # A cooking pot: steel, a lid with a knob, two black side handles.
        r = d / 2 - 0.004
        _spin(bm, _cup_profile(r, h * 0.82, 0.004, 0.006), 0, 32)
        _spin(bm, [(0.0, h * 0.8), (r + 0.004, h * 0.8), (r + 0.004, h * 0.82),
                   (r * 0.6, h * 0.88), (0.0, h * 0.9)], 0, 32)
        _spin(bm, [(0.0, h * 0.89), (0.018, h * 0.89), (0.022, h * 0.96), (0.014, h),
                   (0.0, h)], 1, 16)
        for side in (-1, 1):
            start = len(bm.verts)
            _block(bm, (side * (r - 0.005), -0.03, h * 0.6), (side * w / 2, 0.03, h * 0.66))
            if side < 0:
                bm.verts.ensure_lookup_table()
                for vert in bm.verts[start:]:
                    vert.co.x = min(vert.co.x, -r + 0.005) if vert.co.x > -r else vert.co.x
            _faces_from(bm, start, 1)
    elif kind == "pan":
        # A frying pan: a shallow black dish and a long handle to +x.
        r = d / 2
        _spin(bm, _cup_profile(r * 0.85, h, 0.004, 0.005, flare=1 / 0.85), 0, 32)
        start = len(bm.verts)
        _taper(bm, [Vector((r - 0.01, 0.0, h * 0.6)), Vector((r + 0.05, 0.0, h * 0.72)),
                    Vector((w / 2 - d / 2 - 0.012, 0.0, h - 0.012))], 0.011, 0.012, 10)
        _faces_from(bm, start, 1)
        bm.verts.ensure_lookup_table()
        for vert in bm.verts[start:]:
            vert.co.x += d / 2 - 0.004
        bm.verts.ensure_lookup_table()
        for vert in bm.verts:
            vert.co.x -= (w / 2 - d / 2)
    elif kind == "apple":
        # An apple: a round body with dimples at top and bottom, a short stem.
        r = w / 2
        profile = [(0.0, h * 0.06)]
        for i in range(1, 12):
            a = math.pi * i / 12
            profile.append((r * math.sin(a) * (1.0 - 0.08 * math.cos(a)),
                            (h * 0.88) * (1 - math.cos(a)) / 2 + h * 0.02))
        profile += [(0.0, h * 0.82)]
        _spin(bm, profile, 0, 24)
        start = len(bm.verts)
        _taper(bm, [Vector((0.0, 0.0, h * 0.8)), Vector((0.003, 0.0, h * 0.92)),
                    Vector((0.007, 0.0, h))], 0.003, 0.0025, 6)
        _faces_from(bm, start, 1)
        low = min(vert.co.z for vert in bm.verts)
        top = max(vert.co.z for vert in bm.verts)
        for vert in bm.verts:
            vert.co.z = (vert.co.z - low) * h / (top - low)
    elif kind == "bread":
        # A loaf: a long rounded crust with three cuts across the top.
        import bmesh
        made = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
        for vert in made["verts"]:
            x, y, z = vert.co
            z = max(z, -0.55)
            vert.co = Vector((x * w / 2, y * d / 2, (z + 0.55) / 1.55 * h))
            for cut in (-0.35, 0.0, 0.35):
                if abs(x - cut) < 0.06 and z > 0.6:
                    vert.co.z -= 0.012 * (1 - abs(x - cut) / 0.06)
        for face in bm.faces:
            face.smooth = True
    elif kind == "cake":
        # A cake: a sponge, white icing on top running a little over the edge, cherries.
        r = w / 2 - 0.004
        _spin(bm, [(0.0, 0.0), (r, 0.0), (r, h * 0.78), (0.0, h * 0.78)], 0, 48)
        _spin(bm, [(0.0, h * 0.76), (r + 0.004, h * 0.76), (r + 0.004, h * 0.8),
                   (r * 0.98, h * 0.83), (0.0, h * 0.83)], 1, 48)
        for i in range(8):
            a = 2 * math.pi * i / 8
            start = len(bm.verts)
            _spin(bm, [(0.0, h * 0.83 - 0.004), (0.012, h * 0.83 + 0.004),
                       (0.016, h * 0.83 + 0.016), (0.011, h * 0.83 + 0.027),
                       (0.0, h * 0.83 + 0.028)], 2, 12)
            bm.verts.ensure_lookup_table()
            for vert in bm.verts[start:]:
                vert.co.x += math.cos(a) * r * 0.75
                vert.co.y += math.sin(a) * r * 0.75
        bm.verts.ensure_lookup_table()
        top = max(vert.co.z for vert in bm.verts)
        for vert in bm.verts:
            vert.co.z *= h / top
    elif kind == "pizza":
        # A pizza: a crust with a raised rim, tomato, cheese, slices of salami.
        r = w / 2
        _spin(bm, [(0.0, 0.0), (r - 0.012, 0.0), (r, h * 0.35), (r - 0.01, h * 0.7),
                   (r - 0.024, h * 0.45), (0.0, h * 0.4)], 0, 48)
        _spin(bm, [(0.0, h * 0.38), (r - 0.026, h * 0.38), (r - 0.026, h * 0.5),
                   (0.0, h * 0.5)], 1, 48)
        _spin(bm, [(0.0, h * 0.48), (r - 0.034, h * 0.48), (r - 0.036, h * 0.58),
                   (0.0, h * 0.6)], 2, 48)
        rng_ = random.Random(7)
        for i in range(9):
            a = 2 * math.pi * i / 9 + rng_.uniform(-0.2, 0.2)
            dist = (r - 0.07) * (0.35 + 0.6 * (i % 3) / 2)
            start = len(bm.verts)
            _spin(bm, [(0.0, h * 0.56), (0.02, h * 0.56), (0.02, h * 0.66), (0.0, h * 0.68)],
                  3, 16)
            bm.verts.ensure_lookup_table()
            for vert in bm.verts[start:]:
                vert.co.x += math.cos(a) * dist
                vert.co.y += math.sin(a) * dist
        bm.verts.ensure_lookup_table()
        top = max(vert.co.z for vert in bm.verts)
        for vert in bm.verts:
            vert.co.z *= h / top


def _leaf(bm, base, angle, length, width, rise, reach, index):
    """A long pointed leaf in bm from base, turned angle (radians) around Z: up over
    length * rise, out over reach, drooping at the tip; thin and closed. Its faces."""
    import bmesh
    out = Vector((math.cos(angle), math.sin(angle), 0.0))
    side = Vector((-math.sin(angle), math.cos(angle), 0.0))
    steps = 8
    layers = []
    for layer in (0.0015, -0.0015):
        grid = []
        for i in range(steps + 1):
            t = i / steps
            centre = base + out * reach * t + Vector((0, 0, length * rise * (math.sin(
                math.pi * 0.75 * t) / math.sin(math.pi * 0.75 * 0.67) * 0.75)))
            half = width * 0.5 * math.sin(math.pi * min(t * 1.15, 1.0)) ** 0.7 + 0.0008
            grid.append([bm.verts.new(centre + side * half * s + Vector((0, 0, layer + (
                abs(s) * half * 0.35)))) for s in (-1, 0, 1)])
        layers.append(grid)
    top, bottom = layers
    faces = []
    for i in range(steps):
        for j in range(2):
            faces.append(bm.faces.new((top[i][j], top[i][j + 1], top[i + 1][j + 1],
                                       top[i + 1][j])))
            faces.append(bm.faces.new((bottom[i + 1][j], bottom[i + 1][j + 1],
                                       bottom[i][j + 1], bottom[i][j])))
        for j in (0, 2):
            faces.append(bm.faces.new((top[i][j], top[i + 1][j], bottom[i + 1][j],
                                       bottom[i][j])))
    for grid_end in (0, steps):
        faces.append(bm.faces.new([top[grid_end][j] for j in range(3)] +
                                  [bottom[grid_end][j] for j in range(2, -1, -1)]))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for face in faces:
        face.material_index = index
        face.smooth = True
    return faces


def _faces_from(bm, start, index):
    """The verts bm got since it had start of them; their faces get the material index."""
    bm.verts.ensure_lookup_table()
    verts = bm.verts[start:]
    for face in {face for vert in verts for face in vert.link_faces}:
        face.material_index = index
    return verts


def _top_of(on, x, y):
    """The height of the surface of the object on over the world point (x, y): where a line
    down from above it first meets it. None when it is not under that point."""
    on = bpy.data.objects.get(on) if isinstance(on, str) else on
    if not isinstance(on, bpy.types.Object) or on.type != 'MESH':
        raise TypeError("on: a mesh object or its name, not {!r}".format(on))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = on.evaluated_get(depsgraph)
    top = max((on.matrix_world @ Vector(corner)).z for corner in on.bound_box) + 1.0
    inverse = on.matrix_world.inverted()
    origin = inverse @ Vector((x, y, top))
    direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    hit, where, _normal, _index = evaluated.ray_cast(origin, direction)
    return (on.matrix_world @ where).z if hit else None


def prop(kind=None, mat=None, name=None, loc=(0, 0, 0), rot_z=0, height=None, on=None,
         seed=0):
    """A small thing of its usual size (PROPS: width x, depth y, height z), standing on loc,
    turned by rot_z degrees, its front toward -y. kind: mug cup glass wine_glass bottle plate
    bowl vase book books laptop phone monitor tv plant candle clock frame rug crate barrel box
    pillow; outside bench lamp_post mailbox trash_can hydrant planter bollard fence; in a
    kitchen toaster kettle microwave fridge pot pan apple bread cake pizza; prop() alone:
    {kind: size}. height: scaled to that height. on: an object (a table, a shelf board) it
    stands on at loc's x and y. mat: its main material (None: one that fits;
    the others, like the coffee or the screen, stay). seed: books and plants differ. One
    object; returns it."""
    if kind is None:
        return dict(PROPS)
    if not isinstance(kind, str) or kind not in PROPS:
        import difflib
        close = difflib.get_close_matches(str(kind), PROPS, 1)
        raise ValueError("prop: no kind {!r}{:s}; kinds: {:s}".format(
            kind, _kind_elsewhere(kind, "prop") or (" (" + close[0] + "?)" if close else ""),
            " ".join(PROPS)))
    if height is not None and not (isinstance(height, (int, float)) and 0.001 <= height <= 100):
        raise ValueError("prop: height is meters, 0.001 to 100")
    import bmesh
    w, d, h = PROPS[kind]
    bm = bmesh.new()
    _prop_parts(bm, kind, w, d, h, random.Random(seed))
    if kind == "plant":
        # Leaves of random length: the whole plant exactly h tall.
        top = max(vert.co.z for vert in bm.verts)
        for vert in bm.verts:
            vert.co *= h / top
    if height is not None:
        factor = height / h
        for vert in bm.verts:
            vert.co *= factor
    name = name or kind.replace("_", " ").capitalize()
    looks = [bpy.data.materials.get(_PROP_LOOKS[look][0]) or _PROP_LOOKS[look][1]()
             for look in _PROP_MATS[kind]]
    if mat is not None:
        looks[0] = _mat(mat)
    loc = Vector(loc)
    if on is not None:
        top = _top_of(on, loc.x, loc.y)
        if top is None:
            raise ValueError("prop: {:s} is not under ({:.3g}, {:.3g}); give loc over it"
                             .format(getattr(on, "name", str(on)), loc.x, loc.y))
        loc.z = top
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    for look in looks:
        data.materials.append(look)
    ob = _shape_object(name, data, None, loc, (0, 0, rot_z))
    if kind in ("pillow", "plant"):
        _smooth(data, True)
    elif kind not in ("rug", "crate", "box", "book", "books"):
        _smooth(data, 35)
    ob["aif_prop"] = kind
    if kind not in _ROUND_ALL_AROUND:
        ob["front"] = "-Y"
    return ob

# The rooms of interior(): width (x), depth (y) inside in meters, as they are often built.
INTERIORS = {"living": (5.0, 4.0), "bedroom": (4.0, 3.6), "office": (3.6, 3.2),
             "kitchen": (4.0, 3.4), "dining": (4.4, 3.8)}


def _interior_plan(kind, w, d, rng):
    """What goes into a room of interior(): [(helper, kind, x, y, rot_z, options)], furniture
    and props in room coordinates (the floor's middle at 0). Props with "on" stand on the
    piece of furniture of that label; wall things give their height as z."""
    back, left, right = d / 2, -w / 2, w / 2
    plan = []

    def add_(what, kind_, x, y, rot=0, **options):
        plan.append((what, kind_, x, y, rot, options))

    def shelf_of_books(x, y, rot, label):
        add_("furniture", "shelf", x, y, rot, label=label)
        for board in (1, 2, 3):
            add_("prop", "books", 0.0, 0.0, rot, z=0.06 + (1.8 - 0.08) * board / 4 + 0.02,
                 inside=label, at=(rng.uniform(-0.15, 0.15), -0.04), seed=rng.randrange(99))

    if kind == "living":
        add_("prop", "rug", 0.3, -0.1, 0, height=0.012)
        add_("furniture", "sofa", right - 0.47, 0.0, 270)
        add_("prop", "pillow", right - 0.32, 0.55, 270, z=0.52, height=0.4)
        add_("furniture", "table", 0.55, 0.0, 90, label="low table", width=1.1, depth=0.6,
             height=0.42)
        add_("prop", "mug", 0.0, 0.15, 30, on="low table")
        add_("prop", "book", 0.0, -0.2, 75, on="low table")
        add_("furniture", "cabinet", left + 0.25, 0.0, 90, label="tv bench", width=1.6,
             depth=0.45, height=0.5)
        add_("prop", "tv", 0.0, 0.0, 90, on="tv bench")
        shelf_of_books(0.0, back - 0.17, 0, "shelf")
        add_("prop", "plant", right - 0.42, back - 0.42, 0, height=1.1)
        add_("furniture", "lamp", left + 0.35, back - 0.35, 0)
        add_("prop", "frame", right - 0.002, 0.0, -90, z=1.3, height=0.6)
        add_("prop", "clock", 0.0, back - 0.002, 0, z=2.05)
    elif kind == "bedroom":
        add_("furniture", "bed", 0.0, back - 1.05, 0, label="bed")
        for side in (-1, 1):
            label = "night table {:d}".format(1 if side < 0 else 2)
            add_("furniture", "cabinet", side * 1.07, back - 0.23, 0, label=label, width=0.45,
                 depth=0.4, height=0.55)
        add_("furniture", "lamp", 0.0, 0.0, 0, on="night table 1", height=0.5)
        add_("prop", "candle", -0.08, 0.0, 0, on="night table 2")
        add_("prop", "book", 0.1, 0.02, 15, on="night table 2")
        add_("prop", "rug", 0.0, back - 2.4, 0, height=0.012)
        add_("prop", "frame", 0.0, back - 0.002, 0, z=1.3, height=0.45)
        shelf_of_books(right - 0.17, -0.6, -90, "shelf")
        add_("prop", "plant", left + 0.35, -d / 2 + 0.6, 0, height=0.9)
    elif kind == "office":
        add_("furniture", "desk", 0.2, back - 0.36, 0, label="desk")
        add_("furniture", "chair", 0.2, back - 0.95, 180)
        add_("prop", "monitor", 0.0, 0.08, 0, on="desk")
        add_("prop", "laptop", 0.45, -0.05, -20, on="desk")
        add_("prop", "mug", -0.5, -0.12, 0, on="desk")
        add_("prop", "phone", -0.35, -0.2, 10, on="desk")
        shelf_of_books(right - 0.17, -0.2, -90, "shelf")
        add_("prop", "plant", left + 0.35, back - 0.35, 0, height=1.0)
        add_("furniture", "lamp", right - 0.3, back - 0.3, 0)
        add_("prop", "clock", 0.0, back - 0.002, 0, z=2.0)
        add_("prop", "frame", right - 0.002, 0.9, -90, z=1.3)
    elif kind == "kitchen":
        count = int((w - 0.4) // 0.6)
        for i in range(count):
            label = "counter {:d}".format(i + 1)
            add_("furniture", "cabinet", left + 0.3 + i * 0.6, back - 0.3, 0, label=label,
                 width=0.6, depth=0.6, height=0.9, mat="#e3e0d8")
        add_("prop", "bowl", 0.0, 0.0, 0, on="counter 1")
        add_("prop", "bottle", 0.1, 0.05, 0, on="counter 2")
        add_("prop", "plate", -0.08, 0.0, 0, on="counter 3")
        add_("prop", "plant", 0.0, 0.0, 0, on="counter {:d}".format(count), height=0.4)
        add_("furniture", "table", 0.0, -0.4, 0, label="table", width=1.2, depth=0.8)
        # A chair's front is -y: one south of the table turns 180 degrees to face it.
        for x, y, rot in ((-0.3, -0.75, 180), (0.3, -0.75, 180), (-0.3, 0.75, 0),
                          (0.3, 0.75, 0)):
            add_("furniture", "chair", x, -0.4 + y, rot)
        add_("prop", "mug", 0.2, 0.1, 0, on="table")
        add_("prop", "bowl", -0.15, 0.0, 0, on="table")
        add_("prop", "clock", right - 0.6, back - 0.002, 0, z=1.95)
    elif kind == "dining":
        add_("prop", "rug", 0.0, 0.0, 0, height=0.012)
        add_("furniture", "table", 0.0, 0.0, 0, label="table", width=1.8, depth=0.9)
        for x in (-0.55, 0.0, 0.55):
            for side in (-1, 1):
                add_("furniture", "chair", x, side * 0.68, 180 if side < 0 else 0)
                add_("prop", "plate", x, side * 0.25, 0, on="table")
                add_("prop", "wine_glass", x + 0.17, side * 0.33, 0, on="table")
        add_("prop", "bottle", 0.25, 0.0, 0, on="table")
        add_("prop", "vase", -0.2, 0.0, 0, on="table", height=0.25)
        add_("prop", "candle", 0.6, 0.02, 0, on="table")
        add_("prop", "candle", -0.6, -0.02, 0, on="table")
        add_("furniture", "cabinet", left + 0.25, 0.0, 90, label="sideboard", width=1.6,
             depth=0.45, height=0.8)
        add_("prop", "bowl", 0.4, 0.0, 0, on="sideboard")
        add_("prop", "frame", right - 0.002, 0.0, -90, z=1.3, height=0.7)
        add_("prop", "plant", right - 0.42, back - 0.42, 0, height=1.1)
    return plan

def _interior_trim(name, w, d, height, windows, door, curtains):
    """The finish of an interior(): skirting along the walls, frames, crosses and sills in the
    windows, a casing round the door (one object "NAME trim"), and curtains beside each
    window ("NAME curtains"). windows: [(x, width, height, sill)] on the N wall, door: (x,
    width, height) on the S wall. Returns the objects."""
    import bmesh
    bm = bmesh.new()
    back, front, skirt = d / 2, -d / 2, 0.08
    # Skirting boards, the door left open.
    door_x, door_w, door_h = door
    for x0, x1 in ((-w / 2, door_x - door_w / 2 - 0.07), (door_x + door_w / 2 + 0.07, w / 2)):
        if x1 > x0:
            _block(bm, (x0, front, 0.0), (x1, front + 0.015, skirt))
    _block(bm, (-w / 2, back - 0.015, 0.0), (w / 2, back, skirt))
    for sx in (-1, 1):
        x = sx * w / 2
        _block(bm, (min(x, x - sx * 0.015), front + 0.015, 0.0),
               (max(x, x - sx * 0.015), back - 0.015, skirt))
    # The door's casing, standing out of the wall a little.
    for x0, x1 in ((door_x - door_w / 2 - 0.07, door_x - door_w / 2),
                   (door_x + door_w / 2, door_x + door_w / 2 + 0.07)):
        _block(bm, (x0, front, 0.0), (x1, front + 0.02, door_h + 0.07))
    _block(bm, (door_x - door_w / 2, front, door_h), (door_x + door_w / 2, front + 0.02,
                                                       door_h + 0.07))
    # Windows: a frame in the middle of the wall, a cross of bars, a sill inside.
    rod = []
    for x, wide, high, sill in windows:
        y0, y1 = back + 0.05, back + 0.1
        bar = 0.05
        left, right, low, top = x - wide / 2, x + wide / 2, sill, sill + high
        for lo, hi in (((left, y0, low), (left + bar, y1, top)),
                       ((right - bar, y0, low), (right, y1, top)),
                       ((left + bar, y0, low), (right - bar, y1, low + bar)),
                       ((left + bar, y0, top - bar), (right - bar, y1, top)),
                       ((x - bar / 2, y0, low + bar), (x + bar / 2, y1, top - bar)),
                       ((left + bar, y0, low + high * 0.62), (x - bar / 2, y1,
                                                              low + high * 0.62 + bar * 0.7)),
                       ((x + bar / 2, y0, low + high * 0.62), (right - bar, y1,
                                                               low + high * 0.62 + bar * 0.7))):
            _block(bm, lo, hi)
        _block(bm, (left - 0.06, back - 0.05, sill - 0.03), (right + 0.06, y0, sill))
        if curtains:
            start = len(bm.verts)
            _vrod(bm, (max(left - 0.45, -w / 2 + 0.02), back - 0.09, top + 0.18),
                  (min(right + 0.45, w / 2 - 0.02), back - 0.09, top + 0.18), 0.012)
            rod.append(start)
            bm.verts.ensure_lookup_table()
    for start in rod:
        _faces_from(bm, start, 1)
    data = bpy.data.meshes.new(name + " trim")
    bm.to_mesh(data)
    bm.free()
    data.materials.append(bpy.data.materials.get("Trim paint") or plastic("Trim paint",
                                                                           "#f4f3ef", 0.35))
    data.materials.append(bpy.data.materials.get("Curtain rod") or metal("Curtain rod",
                                                                          "steel", 0.3))
    made = [_shape_object(name + " trim", data, None)]
    if curtains:
        bm = bmesh.new()
        for x, wide, high, sill in windows:
            top = sill + high + 0.15
            for x0, x1 in ((x - wide / 2 - 0.42, x - wide / 2 + 0.08),
                           (x + wide / 2 - 0.08, x + wide / 2 + 0.42)):
                # Not past the side walls.
                _curtain(bm, max(x0, -w / 2 + 0.03), min(x1, w / 2 - 0.03), back - 0.09, top,
                         0.02)
        data = bpy.data.meshes.new(name + " curtains")
        bm.to_mesh(data)
        bm.free()
        data.materials.append(bpy.data.materials.get("Curtain") or fabric("Curtain",
                                                                          "#c9bfae", 0.9))
        ob = _shape_object(name + " curtains", data, None)
        _smooth(data, True)
        made.append(ob)
    return made


def _curtain(bm, x0, x1, y, top, bottom, folds=4, depth=0.05, thick=0.004):
    """A hanging curtain in bm from x0 to x1, its middle on y, top to bottom high: folds
    in waves along x, deeper near the floor; thin and closed. Its faces."""
    import bmesh
    across, down = max(4, folds * 6), 10
    layers = []
    for side in (thick / 2, -thick / 2):
        grid = []
        for j in range(down + 1):
            z = top - (top - bottom) * j / down
            deep = depth * (0.6 + 0.4 * j / down)
            grid.append([bm.verts.new((x0 + (x1 - x0) * i / across,
                                       y + deep * math.sin(2 * math.pi * folds * i / across) +
                                       side, z)) for i in range(across + 1)])
        layers.append(grid)
    front, rear = layers
    faces = []
    for j in range(down):
        for i in range(across):
            faces.append(bm.faces.new((front[j][i], front[j][i + 1], front[j + 1][i + 1],
                                       front[j + 1][i])))
            faces.append(bm.faces.new((rear[j + 1][i], rear[j + 1][i + 1], rear[j][i + 1],
                                       rear[j][i])))
        for i in (0, across):
            faces.append(bm.faces.new((front[j][i], front[j + 1][i], rear[j + 1][i],
                                       rear[j][i])))
    for j in (0, down):
        for i in range(across):
            faces.append(bm.faces.new((front[j][i], front[j][i + 1], rear[j][i + 1],
                                       rear[j][i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def interior(kind=None, width=None, depth=None, height=2.6, wall="#e8e6e1", floor=None,
             seed=0, cam=True, lamp=True, name="Interior", loc=(0, 0, 0)):
    """A furnished room: room() with a door and two windows, the furniture() and prop()s of
    kind (living bedroom office kitchen dining; interior() alone: {kind: size}) placed as
    people do, with skirting, window frames, a door casing and curtains; lamp: a light at
    the ceiling and the sun through the windows (and a sky), cam: the camera in a corner.
    width, depth: other sizes, height the ceiling; wall, floor: materials (floor None:
    boards). seed: other books. Returns the walls; everything else their children."""
    if kind is None:
        return dict(INTERIORS)
    if not isinstance(kind, str) or kind not in INTERIORS:
        import difflib
        close = difflib.get_close_matches(str(kind), INTERIORS, 1)
        raise ValueError("interior: no kind {!r}{:s}; kinds: {:s}".format(
            kind, " (" + close[0] + "?)" if close else "", " ".join(INTERIORS)))
    w, d = (given if given is not None else usual
            for given, usual in zip((width, depth), INTERIORS[kind]))
    for label, value in (("width", w), ("depth", d), ("height", height)):
        if not isinstance(value, (int, float)) or not 2.5 <= value <= 30:
            raise ValueError("interior: {:s} is meters, 2.5 to 30, not {!r}".format(
                label, value))
    if not isinstance(name, str) or not name:
        raise TypeError("interior: name is a text, not {!r}".format(name))
    # What this name made before goes, so a run again leaves no strays.
    _remove([ob for ob in bpy.data.objects if ob.get("aif_made_by") == name])
    floor_mat = _mat(floor) if floor is not None else (
        bpy.data.materials.get("Floor tiles") or checker(
            pbr("Floor tiles", "#d8d6d0", 0.3), scale=2.5, colors=("#e4e1da", "#9a9894"))
        if kind == "kitchen" else bpy.data.materials.get("Floor boards") or stripes(
            pbr("Floor boards", "#a67c52", 0.45), scale=5, colors=("#a97f55", "#9a734d"),
            axis="X"))
    windows = ([(-w / 4, 1.2, 1.3, 0.9), (w / 4, 1.2, 1.3, 0.9)] if kind != "kitchen" else
               [(0.0, 1.2, 1.0, 1.05)])
    door = (w / 4, 0.9, 2.05)
    walls = room(w, d, height, 0.15, doors=[("S",) + door],
                 windows=[("N",) + window for window in windows],
                 mat=_mat(wall), floor=floor_mat, ceiling=True, name=name, loc=(0, 0, 0))
    made, labelled = _interior_trim(name, w, d, height, windows, door, kind != "kitchen"), {}
    for what, item, x, y, rot, options in _interior_plan(kind, w, d, random.Random(seed)):
        options = dict(options)
        label = options.pop("label", None)
        on = labelled.get(options.pop("on", None))
        inside = labelled.get(options.pop("inside", None))
        z = options.pop("z", 0.0)
        at = options.pop("at", None)
        number = sum(1 for ob in made if ob.get("aif_item") == item) + 1
        title = "{:s} {:s} {:d}".format(name, item.replace("_", " "), number)
        where = Vector((x, y, z))
        if on is not None or inside is not None:
            host = on if on is not None else inside
            turn = Matrix.Rotation(host.rotation_euler.z, 3, "Z")
            offset = Vector(at or (x, y)).to_3d() if inside is not None else Vector((x, y, 0))
            where = host.location + turn @ offset
            where.z = z if inside is not None else 0.0
            rot = rot + math.degrees(host.rotation_euler.z) if inside is not None else rot
        if what == "furniture":
            if on is not None:
                where.z = _top_of(on, where.x, where.y) or 0.0
            ob = furniture(item, name=title, loc=where, rot_z=rot, **options)
        else:
            where.z += 0.0005
            ob = prop(item, name=title, loc=where, rot_z=rot, on=on, **options)
        ob["aif_made_by"] = name
        ob["aif_item"] = item
        if label:
            labelled[label] = ob
        made.append(ob)
    if lamp:
        made.append(light("AREA", name + " Light", 4.0 * w * d, (0.0, 0.0, height - 0.03),
                          color=kelvin(3500), size=min(w, d) * 0.4))
        # Daylight: the sun in through the windows, slanting onto the floor; a bright sky.
        made.append(light("SUN", name + " Sun", 3.5, (w * 0.3, d / 2 + 4.0, height + 2.5),
                          color=kelvin(5600), target=(0.0, -d / 4, 0.0),
                          angle=math.radians(2)))
        world("#d6e4f2", 0.8)
    if cam:
        made.append(camera((-w / 2 + 0.35, -d / 2 + 0.35, min(1.6, height - 0.4)),
                           (w * 0.2, d * 0.25, 0.9), lens=20, name=name + " Camera"))
        made.append(bpy.data.objects[name + " Camera Target"])
    for ob in made:
        ob["aif_made_by"] = name
        if ob.parent is None:
            parent(ob, walls)
    walls.location = loc
    walls["aif_interior"] = kind
    return walls

