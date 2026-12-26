"""kit_68_animals.py (kit part, loaded with the other kit_*.py parts).

Animals: dog, cat, horse, cow, sheep, pig, birds, fish.
"""

# -----------------------------------------------------------------------------
# Animals: a dog, a cat, a horse, a cow, a sheep, a pig and a fish, each one rigged mesh of a
# skeleton of points and radii (a Skin modifier, smoothed, made real), its bones named alike for
# all four-legged ones; gait() walks one along its way, the legs in a trot, the fish swims. By
# hand that is a sculpt, an armature and a walk of keys per leg.

# The kinds of animal(): length (x, nose to tail), width (y), height (z) in meters, as grown.
ANIMALS = {
    "dog": (1.13, 0.27, 0.75), "cat": (0.5, 0.1, 0.4), "horse": (2.65, 0.62, 2.0),
    "cow": (2.88, 0.9, 1.6), "sheep": (1.4, 0.51, 0.95), "pig": (1.37, 0.48, 0.8),
    "fish": (0.44, 0.055, 0.155), "bird": (0.17, 0.07, 0.12), "duck": (0.66, 0.32, 0.42),
    "chicken": (0.45, 0.24, 0.45)}

# Birds: on two legs, bones spine neck head tail leg.L leg.R; gait() walks them.
BIRDS = ("bird", "duck", "chicken")

# The build of each four-legged kind, in parts of its height at the withers (the top of the
# shoulders): xf, xr where the shoulders and hips are along x; chest, belly, rump: half
# width and half depth of the body there (rt: the rump's top); neck: length, angle up
# (degrees), half sizes at its base and top; head: length, angle down, half sizes of the
# skull, muzzle and nose; legs: radii of the upper and lower front leg and the foot, of
# the thigh and lower hind leg; tail: length, angle up (negative: hanging), base and tip
# radius; ears: their kind and size; colors: coat, dark parts (hooves, nose, horns), mane.
_ANIMAL_BUILD = {
    "dog": dict(xf=0.33, xr=-0.33, chest=(0.16, 0.25), belly=(0.13, 0.19),
                rump=(0.14, 0.19), rt=0.98, neck=(0.22, 50, (0.12, 0.14), (0.09, 0.1)),
                head=(0.36, 8, (0.11, 0.11), (0.06, 0.065), (0.035, 0.035)),
                legs=(0.07, 0.045, 0.05, 0.12, 0.045), paws=True,
                tail=(0.45, 28, 0.04, 0.015), ears=("flop", 0.15),
                colors=("#b07d4a", "#2b211b", None)),
    "cat": dict(xf=0.42, xr=-0.42, chest=(0.15, 0.24), belly=(0.17, 0.24), rump=(0.17, 0.24),
                rt=1.04, neck=(0.18, 45, (0.13, 0.15), (0.12, 0.13)),
                head=(0.3, 4, (0.17, 0.16), (0.09, 0.08), (0.035, 0.03)),
                legs=(0.07, 0.05, 0.06, 0.12, 0.05), paws=True,
                tail=(0.95, 30, 0.04, 0.028), ears=("point", 0.12),
                colors=("#8c8a86", "#d9908f", None)),
    "horse": dict(xf=0.44, xr=-0.42, chest=(0.16, 0.21), belly=(0.18, 0.23), rump=(0.18, 0.2),
                  rt=1.0, neck=(0.62, 60, (0.11, 0.18), (0.065, 0.09)),
                  head=(0.6, 60, (0.075, 0.095), (0.058, 0.072), (0.055, 0.062)),
                  legs=(0.06, 0.035, 0.045, 0.11, 0.036), paws=False,
                  tail=(0.6, -68, 0.055, 0.07), ears=("point", 0.11),
                  colors=("#7b4a2a", "#2a201b", "#2e2420")),
    "cow": dict(xf=0.5, xr=-0.5, chest=(0.24, 0.3), belly=(0.3, 0.36), rump=(0.26, 0.28),
                rt=1.02, neck=(0.28, 14, (0.17, 0.25), (0.12, 0.15)),
                head=(0.46, 48, (0.12, 0.13), (0.1, 0.1), (0.09, 0.085)),
                legs=(0.07, 0.045, 0.055, 0.13, 0.045), paws=False,
                tail=(0.72, -86, 0.04, 0.05), ears=("side", 0.12), horns=True,
                spots=True, colors=("#f1ede6", "#2a221d", "#2a221d")),
    "sheep": dict(xf=0.36, xr=-0.36, chest=(0.25, 0.3), belly=(0.27, 0.32),
                  rump=(0.26, 0.29), rt=1.0, neck=(0.2, 35, (0.17, 0.2), (0.1, 0.12)),
                  head=(0.36, 45, (0.09, 0.11), (0.06, 0.08), (0.05, 0.06)),
                  legs=(0.045, 0.03, 0.035, 0.075, 0.03), paws=False,
                  tail=(0.14, -50, 0.06, 0.04), ears=("side", 0.12), face=True, wool=True,
                  colors=("#ece7dc", "#2b2623", None)),
    "pig": dict(xf=0.45, xr=-0.45, chest=(0.3, 0.35), belly=(0.32, 0.39), rump=(0.3, 0.35),
                rt=1.0, neck=(0.1, 10, (0.26, 0.3), (0.22, 0.26)),
                head=(0.42, 12, (0.18, 0.2), (0.12, 0.12), (0.1, 0.1)),
                legs=(0.065, 0.045, 0.05, 0.1, 0.045), paws=False,
                tail=(0.22, 40, 0.025, 0.015), ears=("forward", 0.17), snout=True,
                colors=("#ecaea6", "#c27a73", None)),
    # Birds, about 1 high: leg (to the body), body half sizes and pitch, the head (where,
    # half sizes), the neck's radius, beak (length, radius, flatness), tail (where, length,
    # degrees up), toe length; patch: (point, reach) of the third color (a robin's breast).
    "bird": dict(leg=0.16, body=(0.4, 0.24, 0.25), pitch=-22,
                 head=((0.3, 0.0, 0.72), (0.2, 0.18, 0.19)), neck=0.15,
                 beak=(0.16, 0.045, 1.0), tail=((-0.28, 0.0, 0.36), 0.42, -8), toe=0.1,
                 patch=[((0.3, 0.0, 0.42), 0.26)], colors=("#7a5a40", "#2e241d", "#c8562e")),
    "duck": dict(leg=0.08, body=(0.52, 0.32, 0.25), pitch=0,
                 head=((0.47, 0.0, 0.8), (0.17, 0.13, 0.14)), neck=0.11,
                 beak=(0.24, 0.07, 0.35), beak_down=4, tail=((-0.46, 0.0, 0.42), 0.2, 30),
                 toe=0.12, colors=("#f2eee4", "#e39a2a", None)),
    "chicken": dict(leg=0.26, body=(0.36, 0.26, 0.28), pitch=-12,
                    head=((0.31, 0.0, 0.86), (0.13, 0.11, 0.13)), neck=0.12,
                    beak=(0.1, 0.04, 0.8), beak_down=14, tail=((-0.24, 0.0, 0.66), 0.42, 60),
                    toe=0.11, comb=[((0.27, 0.0, 0.99), 0.045), ((0.32, 0.0, 1.0), 0.05),
                                    ((0.37, 0.0, 0.98), 0.04), ((0.42, 0.0, 0.77), 0.04)],
                    tail_up=True, colors=("#b8692e", "#e0b040", "#c22a22")),
}


# Metaballs reach their surface at 0.574 of their radius alone (stiffness 2, threshold 0.6).
_MB_REACH = 0.574


def _ball_mesh(name, elements, resolution):
    """A smooth closed mesh of metaball elements blended like clay: ("ball", center, r),
    ("egg", center, (x, y, z) half sizes, pitch: degrees its x points down), ("rod", a, b,
    r), r the surface's radius where they stand alone. Made real; returns the mesh."""
    mb = bpy.data.metaballs.new(name + " balls")
    mb.resolution = mb.render_resolution = resolution
    mb.threshold = 0.6
    for element in elements:
        if element[0] == "egg":
            _kind, at, size, pitch = element
            big = max(size)
            e = mb.elements.new(type='ELLIPSOID')
            e.co = at
            e.radius = big / _MB_REACH
            e.size_x, e.size_y, e.size_z = (s / big for s in size)
            # Its x turned down by pitch (negative: up), around y.
            e.rotation = Quaternion((0.0, 1.0, 0.0), math.radians(pitch))
        elif element[0] == "rod":
            _kind, a, b, r = element
            a, b = Vector(a), Vector(b)
            e = mb.elements.new(type='CAPSULE')
            e.co = (a + b) / 2
            e.radius = r / _MB_REACH
            # A capsule lies along its x; size_x is half its straight part, in meters.
            e.size_x = (b - a).length / 2
            e.rotation = Vector((1.0, 0.0, 0.0)).rotation_difference((b - a).normalized()) \
                if (b - a).length > 1e-6 else Quaternion()
        else:
            _kind, at, r = element
            e = mb.elements.new(type='BALL')
            e.co = at
            e.radius = r / _MB_REACH
        e.stiffness = 2.0
    holder = bpy.data.objects.new(name + " balls", mb)
    bpy.context.collection.objects.link(holder)
    try:
        bpy.context.view_layer.update()
        evaluated = holder.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = bpy.data.meshes.new_from_object(evaluated)
    finally:
        bpy.data.objects.remove(holder)
        bpy.data.metaballs.remove(mb)
    mesh.name = name
    return mesh


def _quadruped(kind):
    """The body of a four-legged animal() with its withers 1 high, facing +x, as metaball
    elements; its bones [(name, head, tail, parent)] and marks {"dark": [(point, reach)],
    "mane": [...], "eyes": [(point, radius)]}."""
    b = _ANIMAL_BUILD[kind]
    parts = []
    marks = {"dark": [], "mane": [], "eyes": []}
    xf, xr = b["xf"], b["xr"]
    (cw, cd), (bw, bd), (rw, rd) = b["chest"], b["belly"], b["rump"]
    rt = b["rt"]
    leg = 1.0 - 2 * cd
    span = (xf - xr) / 3
    # The body: chest, belly, loin, rump, eggs that overlap into one trunk.
    rump = Vector((xr, 0.0, rt - rd))
    chest = Vector((xf, 0.0, 1.0 - cd))
    for at, (w, d) in ((rump, (rw, rd)),
                       (Vector(((xr * 2 + xf) / 3, 0.0, (rt + 1.0) / 2 - (rd + bd) / 2)),
                        ((rw + bw) / 2, (rd + bd) / 2)),
                       (Vector(((xr + xf * 2) / 3, 0.0, 1.0 - bd)), (bw, bd)),
                       (chest, (cw, cd))):
        parts.append(("egg", at, (span * 0.95, w, d), 0.0))
    # Neck up and forward from the top of the chest, the head down and forward from the poll.
    length, lift, base, top = b["neck"]
    a = math.radians(lift)
    along = Vector((math.cos(a), 0.0, math.sin(a)))
    neck_base = Vector((xf + cw * 0.3, 0.0, 1.0 - cd * 0.6))
    poll = neck_base + along * length
    parts.append(("egg", neck_base.lerp(poll, 0.3), (length * 0.42, base[0], base[1]),
                  -lift))
    parts.append(("egg", neck_base.lerp(poll, 0.75), (length * 0.32, top[0], top[1]), -lift))
    hl, down, skull, muzzle, nose_r = b["head"]
    d = math.radians(down)
    ahead = Vector((math.cos(d), 0.0, -math.sin(d)))
    up = Vector((math.sin(d), 0.0, math.cos(d)))
    skull_at = poll + ahead * hl * 0.2
    muzzle_at = poll + ahead * hl * 0.68
    nose_at = poll + ahead * hl * 0.93
    parts.append(("egg", skull_at, (hl * 0.28, skull[0], skull[1]), down))
    parts.append(("rod", skull_at + ahead * hl * 0.1, muzzle_at, muzzle[1]))
    parts.append(("egg", muzzle_at, (hl * 0.22, muzzle[0], muzzle[1]), down))
    parts.append(("egg", nose_at, (hl * 0.1, nose_r[0], nose_r[1]), down))
    tip = nose_at + ahead * hl * 0.07
    marks["dark"].append((tip, nose_r[1] * (1.4 if b.get("snout") else 0.8)))
    if b.get("face"):
        marks["dark"].append((skull_at.lerp(nose_at, 0.45), hl * 0.62))
    side = Vector((0.0, 1.0, 0.0))
    for sy in (1, -1):
        at = skull_at + ahead * hl * 0.12 + up * skull[1] * 0.3 + side * sy * skull[0] * 0.8
        marks["eyes"].append((at, skull[1] * 0.17))
    # Ears: flat eggs on the top of the skull.
    kind_ear, size = b["ears"]
    for sy in (1, -1):
        root = skull_at - ahead * hl * 0.08 + up * skull[1] * 0.8 + side * sy * skull[0] * 0.5
        thin = max(size * 0.14, 0.022)
        if kind_ear == "point":
            parts.append(("rod", root, root + up * size * 0.7 + side * sy * size * 0.25,
                          size * 0.22))
            parts.append(("rod", root + up * size * 0.5, root + up * size + side * sy * size *
                          0.3, size * 0.1))
        elif kind_ear == "flop":
            hang = root + side * sy * (skull[0] * 0.5) - up * size * 0.75 + ahead * size * 0.1
            parts.append(("egg", root.lerp(hang, 0.5) + side * sy * thin * 0.3,
                          (size * 0.32, thin, size * 0.55), down))
        elif kind_ear == "forward":
            parts.append(("egg", root + up * size * 0.35 + ahead * size * 0.3 + side * sy *
                          size * 0.2, (size * 0.4, size * 0.3, thin), down - 35))
        else:
            parts.append(("egg", root - up * skull[1] * 0.3 + side * sy * size * 0.55,
                          (size * 0.32, size * 0.55, thin), 0.0))
        if b.get("horns"):
            base_h = root + ahead * hl * 0.06 + up * skull[1] * 0.1
            mid_h = base_h + side * sy * 0.08 + up * 0.03
            tip_h = mid_h + side * sy * 0.05 + up * 0.08 + ahead * 0.02
            parts += [("rod", base_h, mid_h, 0.03), ("rod", mid_h, tip_h, 0.016)]
            marks["dark"].append((tip_h, 0.08))
    # A horse's mane: a ridge along the top of the neck.
    if b["colors"][2] and kind == "horse":
        normal = Vector((-math.sin(a), 0.0, math.cos(a)))
        for t in (0.1, 0.27, 0.44, 0.61, 0.78, 0.92):
            at = neck_base.lerp(poll, t) + normal * (base[1] + (top[1] - base[1]) * t) * 1.0
            parts.append(("egg", at, (length * 0.12, 0.028, 0.07), -lift))
            marks["mane"].append((at + normal * 0.02, 0.075))
    # The tail, from the top of the rump, thinning.
    tl, tail_up, t0, t1 = b["tail"]
    ta = math.radians(tail_up)
    tail_root = Vector((xr - rw * 0.8, 0.0, rt - rd * 0.3))
    out = Vector((-math.cos(ta), 0.0, math.sin(ta)))
    before = tail_root
    tail_pts = []
    for i in range(1, 6):
        t = i / 5
        bend = Vector((0.0, 0.0, 0.0))
        if kind == "cat":
            bend = Vector((0.0, 0.0, 0.35)) * t * t
        elif kind == "pig":
            bend = Vector((0.0, math.sin(t * 6) * 0.05, math.cos(t * 6) * 0.05 - 0.05))
        at = tail_root + out * tl * t + bend
        parts.append(("rod", before, at, t0 + (t1 - t0) * t))
        tail_pts.append(at)
        before = at
    if b["colors"][2]:
        marks["mane"] += [(p, t1 * 2.2) for p in tail_pts[1:]]
    # Legs: a muscle where each meets the body, then upper and lower leg and the foot.
    fu, fl, foot, hu, hl2 = b["legs"]
    paw = b["paws"]
    bones = [("spine", tuple(rump), tuple(chest), None),
             ("neck", tuple(neck_base), tuple(poll), "spine"),
             ("head", tuple(poll), tuple(tip), "neck"),
             ("tail", tuple(tail_root), tuple(tail_pts[-1]), "spine")]
    for sy, name in ((1, "L"), (-1, "R")):
        y = sy * cw * 0.6
        shoulder = Vector((xf - 0.02, y, 1.0 - cd * 0.8))
        elbow = Vector((xf - 0.07, y, leg + cd * 0.1))
        knee = Vector((xf - 0.035, y, leg * 0.4))
        ankle = Vector((xf - 0.02, y, foot * 1.2))
        toe = Vector((xf + (foot * 1.0 if paw else foot * 0.15), y, foot * 0.6))
        parts += [("egg", shoulder.lerp(elbow, 0.45), (fu * 1.9, fu * 1.2, cd * 0.55), 15.0),
                  ("rod", elbow, knee, fu), ("rod", knee, ankle, fl),
                  ("rod", ankle, toe, foot * 0.75 if paw else foot)]
        bones += [("front_thigh." + name, tuple(shoulder), tuple(knee), "spine"),
                  ("front_shin." + name, tuple(knee), (toe.x, y, 0.0),
                   "front_thigh." + name)]
        y = sy * rw * 0.62
        hip = Vector((xr + 0.03, y, rt - rd * 0.75))
        stifle = Vector((xr + 0.1, y, leg + rd * 0.1))
        hock = Vector((xr - 0.08, y, leg * 0.36))
        ankle = Vector((xr - 0.05, y, foot * 1.2))
        toe = Vector((xr + (foot * 0.8 if paw else -0.05 + foot * 0.15), y, foot * 0.6))
        parts += [("egg", hip.lerp(stifle, 0.5), (hu * 1.4, hu, rd * 0.75), -20.0),
                  ("rod", stifle, hock, hu * 0.55), ("rod", hock, ankle, hl2),
                  ("rod", ankle, toe, foot * 0.75 if paw else foot)]
        bones += [("back_thigh." + name, tuple(hip), tuple(hock), "spine"),
                  ("back_shin." + name, tuple(hock), (toe.x, y, 0.0),
                   "back_thigh." + name)]
        if not paw:
            for x in (xf + foot * 0.15, xr - 0.05 + foot * 0.15):
                marks["dark"].append((Vector((x, y, 0.0)), foot * 1.9))
    return parts, bones, marks


def _bird(kind):
    """The body of a bird of animal() about 1 high, facing +x, as metaball elements; a
    function that adds its beak, legs, tail and comb to a bmesh; its bones and marks as
    _quadruped() gives them."""
    b = _ANIMAL_BUILD[kind]
    leg, (bx, by, bz), pitch = b["leg"], b["body"], b["pitch"]
    centre = Vector((0.0, 0.0, leg + bz * 0.85))
    head_at, head_size = Vector(b["head"][0]), b["head"][1]
    neck_from = centre + Vector((bx * 0.55, 0.0, bz * 0.35))
    parts = [("egg", centre, (bx, by, bz), pitch),
             ("rod", neck_from, head_at - Vector((0.03, 0.0, 0.06)), b["neck"]),
             ("egg", head_at, head_size, 0.0)]
    marks = {"dark": [], "mane": [], "eyes": []}
    # Wings: flat eggs along the sides, folded back.
    for sy in (1, -1):
        parts.append(("egg", centre + Vector((-bx * 0.15, sy * by * 0.72, bz * 0.2)),
                      (bx * 0.75, by * 0.3, bz * 0.55), 12))
    for at, r in b.get("patch", ()):
        marks["mane"].append((Vector(at), r))
    front = head_at.x + head_size[0]
    for sy in (1, -1):
        marks["eyes"].append((head_at + Vector((head_size[0] * 0.35, sy * head_size[1] * 0.85,
                                                head_size[2] * 0.25)), head_size[2] * 0.16))
    beak_len, beak_r, beak_flat = b["beak"]
    tail_at, tail_len, tail_rise = b["tail"]
    legs_y = by * 0.42

    def extras(bm):
        """The beak, the legs with three toes each, a fan of a tail, a comb."""
        import bmesh
        start = len(bm.verts)
        made = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=beak_r,
                                     radius2=beak_r * 0.12, depth=beak_len)
        tip_down = math.radians(b.get("beak_down", 8))
        for vert in made["verts"]:
            x, y, z = vert.co.z + beak_len / 2, vert.co.x, vert.co.y * beak_flat
            vert.co = Vector((front - head_size[0] * 0.25 + x * math.cos(tip_down), y,
                              head_at.z - head_size[2] * 0.15 - x * math.sin(tip_down) + z))
        _faces_from(bm, start, 1)
        for sy in (1, -1):
            start = len(bm.verts)
            hip = Vector((0.0, sy * legs_y, leg + bz * 0.3))
            ankle = Vector((0.0, sy * legs_y, 0.03))
            _taper(bm, [hip, hip.lerp(ankle, 0.5), ankle], 0.03, 0.022, 8)
            for turn in (-28, 0, 28):
                a = math.radians(turn)
                toe = ankle + Vector((math.cos(a), math.sin(a) * 1.0, 0.0)) * b["toe"]
                toe.z = 0.012
                _taper(bm, [ankle, ankle.lerp(toe, 0.5), toe], 0.016, 0.009, 6)
            back = ankle + Vector((-b["toe"] * 0.5, 0.0, 0.0))
            back.z = 0.012
            _taper(bm, [ankle, back], 0.014, 0.008, 6)
            _faces_from(bm, start, 1)
        # The tail: a fan of three long feathers, flat, back and up by tail_rise degrees.
        start = len(bm.verts)
        base = Vector(tail_at)
        for spread in (-0.35, 0.0, 0.35):
            _leaf(bm, base, math.pi + spread, tail_len, bz * 0.5, 0.0, tail_len, 0)
        rise = Matrix.Rotation(math.radians(tail_rise), 3, "Y")
        if b.get("tail_up"):
            # A hen's tail stands upright: the fan turned on edge.
            rise = rise @ Matrix.Rotation(math.radians(90), 3, "X")
        for vert in _faces_from(bm, start, 3 if b.get("tail_mane") else 0):
            vert.co = base + rise @ (vert.co - base)
        for at, r in b.get("comb", ()):
            made = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r)
            for vert in made["verts"]:
                vert.co += Vector(at)
            for face in {f for v in made["verts"] for f in v.link_faces}:
                face.material_index = 3

    hip_z = leg + bz * 0.3
    bones = [("spine", tuple(centre - Vector((bx * 0.7, 0, 0))),
              tuple(centre + Vector((bx * 0.5, 0, 0))), None),
             ("neck", tuple(neck_from), tuple(head_at - Vector((0.03, 0.0, 0.06))), "spine"),
             ("head", tuple(head_at - Vector((0.03, 0.0, 0.06))),
              tuple(Vector((front + beak_len, 0.0, head_at.z))), "neck"),
             ("tail", tuple(centre - Vector((bx * 0.7, 0, 0))),
              tuple(Vector(tail_at) - Vector((tail_len, 0.0, 0.0))), "spine")]
    for side, sy in ((".L", 1), (".R", -1)):
        bones.append(("leg" + side, (0.0, sy * legs_y, hip_z), (0.0, sy * legs_y, 0.03),
                      "spine"))
    return parts, extras, bones, marks


def _skin_mesh(name, points, edges, radii, root=0, levels=2):
    """A smooth closed mesh round a skeleton: points (Vectors), edges (index pairs) and a
    radius per point, through a Skin and a Subdivision modifier, made real. Returns the mesh."""
    data = bpy.data.meshes.new(name + " skeleton")
    data.from_pydata([tuple(p) for p in points], edges, [])
    skin = data.skin_vertices[0].data if data.skin_vertices else None
    holder = bpy.data.objects.new(name + " skeleton", data)
    bpy.context.collection.objects.link(holder)
    try:
        holder.modifiers.new("Skin", 'SKIN')
        skin = data.skin_vertices[0].data
        for i, radius in enumerate(radii):
            r = radius if isinstance(radius, (tuple, list)) else (radius, radius)
            skin[i].radius = r
            skin[i].use_root = i == root
        sub = holder.modifiers.new("Smooth", 'SUBSURF')
        sub.levels = sub.render_levels = levels
        bpy.context.view_layer.update()
        evaluated = holder.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = bpy.data.meshes.new_from_object(evaluated)
    finally:
        bpy.data.objects.remove(holder)
        bpy.data.meshes.remove(data)
    mesh.name = name
    return mesh


def _fish_skeleton(l, w, h):
    """The points, edges, radii of a fish and its bones [(name, head, tail, parent)], in
    meters, facing +x, its middle over x 0."""
    pts, edges, radii = [], [], []

    def point(p, r, after=None):
        pts.append(Vector(p))
        radii.append(r)
        if after is not None:
            edges.append((after, len(pts) - 1))
        return len(pts) - 1

    body = h * 0.42
    chain = []
    for i, (t, r) in enumerate(((-0.5, 0.05), (-0.38, 0.22), (-0.15, 0.75), (0.1, 1.0),
                                (0.32, 0.85), (0.45, 0.45), (0.5, 0.12))):
        chain.append(point((t * l * 0.9 - l * 0.05, 0.0, h / 2), (body * r * 0.5, body * r),
                           chain[-1] if chain else None))
    bones = [("spine.1", (-l * 0.5, 0, h / 2), (-l * 0.25, 0, h / 2), None),
             ("spine.2", (-l * 0.25, 0, h / 2), (0.0, 0, h / 2), "spine.1"),
             ("spine.3", (0.0, 0, h / 2), (l * 0.2, 0, h / 2), "spine.2"),
             ("head", (l * 0.2, 0, h / 2), (l * 0.45, 0, h / 2), "spine.3")]
    return pts, edges, radii, bones


def animal(kind=None, color=None, name=None, loc=(0, 0, 0), rot_z=0, size=None):
    """A rigged animal of its usual size (ANIMALS: length x, width y, height z), standing on
    loc, facing +x turned by rot_z degrees. kind: dog cat horse cow sheep pig fish bird duck
    chicken; animal() alone: {kind: size}. size: its length in meters. color: its fur or
    feathers (None: its usual). Returns the armature; the body "NAME body" its child, bones
    spine neck head tail and front_/back_ thigh shin .L .R (the fish: spine.1-3, head; birds:
    leg.L leg.R for the legs); gait() moves it."""
    if kind is None:
        return dict(ANIMALS)
    if not isinstance(kind, str) or kind not in ANIMALS:
        import difflib
        close = difflib.get_close_matches(str(kind), ANIMALS, 1)
        raise ValueError("animal: no kind {!r}{:s}; kinds: {:s}".format(
            kind, " (" + close[0] + "?)" if close else "", " ".join(ANIMALS)))
    if size is not None and not (isinstance(size, (int, float)) and 0.01 <= size <= 100):
        raise ValueError("animal: size is its length in meters, 0.01 to 100")
    import bmesh
    l, w, h = ANIMALS[kind]
    factor = 1.0 if size is None else size / l
    name = name or kind.capitalize()
    if not isinstance(name, str):
        raise TypeError("animal: name is a text, not {!r}".format(name))
    if kind == "fish":
        pts, edges, radii, bones = _fish_skeleton(l, w, h)
        marks = {"dark": [], "mane": [], "eyes": []}
        mesh = _skin_mesh(name + " body", pts, edges, radii, levels=2)
    elif kind in BIRDS:
        parts, extras, bones, marks = _bird(kind)
        mesh = _ball_mesh(name + " body", parts, 0.02)
    else:
        parts, bones, marks = _quadruped(kind)
        mesh = _ball_mesh(name + " body", parts, 0.022)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if kind in BIRDS:
        extras(bm)
    # Its own sizes: the skin grows past the points by their radii. One scale for all axes,
    # by its height (a fish: by its length).
    low = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
    high = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
    scale = l / (high.x - low.x) if kind == "fish" else h / (high.z - low.z)
    middle = (low + high) / 2
    move = Matrix.Diagonal(Vector((scale, scale, scale, 1.0))) @ \
        Matrix.Translation((-middle.x, -middle.y, -low.z))
    for vert in bm.verts:
        vert.co = move @ vert.co
    bones = [(b, tuple(move @ Vector(head)), tuple(move @ Vector(tail)), parent)
             for b, head, tail, parent in bones]
    marks = {part: [(move @ Vector(at), reach * scale) for at, reach in spots]
             for part, spots in marks.items()}
    if kind == "fish":
        fur, dark, mane = "#c98a3a", "#f2e6cf", None
        # The belly light, fins: thin closed fans at the tail and on the back.
        for face in bm.faces:
            face.material_index = 1 if face.calc_center_median().z < h * 0.38 else 0
        for base, length, tilt in [((-l * 0.44, 0.0, h / 2), l * 0.3, spread)
                                   for spread in (-35, 35)] + [((l * 0.05, 0.0, h * 0.8),
                                                                l * 0.25, 35)]:
            base = Vector(base)
            start = len(bm.verts)
            _leaf(bm, base, math.pi, length, h * 0.3, 0.0, length, 0)
            turn = Matrix.Rotation(math.radians(tilt), 3, "Y") @ Matrix.Rotation(
                math.radians(90), 3, "X")
            for vert in _faces_from(bm, start, 0):
                vert.co = base + turn @ (vert.co - base)
        head_head, head_tail = Vector(bones[-1][1]), Vector(bones[-1][2])
        marks["eyes"] = [(head_head + (head_tail - head_head) * 0.55 +
                          Vector((0, sy * w * 0.38, h * 0.08)), h * 0.05) for sy in (1, -1)]
    else:
        fur, dark, mane = _ANIMAL_BUILD[kind]["colors"]
        # Hooves, nose, horns dark; a horse's mane and tail their own color.
        for face in bm.faces:
            c = face.calc_center_median()
            if any((c - at).length < reach for at, reach in marks["dark"]):
                face.material_index = 1
            elif any((c - at).length < reach for at, reach in marks["mane"]):
                face.material_index = 3
    # Eyes: dark beads.
    for at, r in marks["eyes"]:
        made = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r)
        for vert in made["verts"]:
            vert.co += at
        for face in {f for v in made["verts"] for f in v.link_faces}:
            face.material_index = 2
            face.smooth = True
    # Ears, fins and eyes reach past the body: fit the whole to its size again.
    low = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
    high = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
    middle = (low + high) / 2
    scale = (l / (high.x - low.x) if kind == "fish" else h / (high.z - low.z)) * factor
    fit = Matrix.Diagonal(Vector((scale, scale, scale, 1.0))) @ \
        Matrix.Translation((-middle.x, -middle.y, -low.z))
    for vert in bm.verts:
        vert.co = fit @ vert.co
    bones = [(b, tuple(fit @ Vector(head)), tuple(fit @ Vector(tail)), parent)
             for b, head, tail, parent in bones]
    # Where the skin of two branches meets it can leave faces of no area (check: mesh-health).
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    for face in mesh.polygons:
        face.use_smooth = True
    looks = [_animal_coat(kind, name, color if color is not None else fur),
             pbr(name + " dark", dark, 0.55), plastic("Eye", "#2b1d14", 0.05, coat=1.0),
             fabric(name + " mane", mane or dark, 0.9)]
    for look in looks:
        mesh.materials.append(look)
    body = _shape_object(name + " body", mesh, None)
    arm = rig(body, bones, name=name)
    # A trotting leg turns its thigh far: linear blending thins the skin there to half (check:
    # volume-loss), dual quaternions keep it round.
    for mod in body.modifiers:
        if mod.type == 'ARMATURE':
            mod.use_deform_preserve_volume = True
    arm.location = loc
    arm.rotation_euler = (0.0, 0.0, math.radians(rot_z))
    arm["aif_animal"] = kind
    arm["aif_stride"] = (l * factor) * (1.0 if kind == "fish" else 0.5 if kind in BIRDS
                                        else 0.6)
    return arm


def _animal_coat(kind, name, color):
    """The material of an animal's body: fur (a cow's with dark patches, a sheep's woolly),
    a fish's shiny scales."""
    if kind == "fish":
        return pbr(name + " scales", color, 0.35)
    mat = fabric(name + " fur", color, 0.8)
    build = _ANIMAL_BUILD[kind]
    if build.get("spots"):
        tree = mat.node_tree
        bsdf = _principled(mat)
        coords = tree.nodes.new("ShaderNodeTexCoord")
        spots = tree.nodes.new("ShaderNodeTexNoise")
        spots.inputs["Scale"].default_value = 2.5
        spots.inputs["Detail"].default_value = 1.0
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = 'CONSTANT'
        ramp.color_ramp.elements[0].color = (0.03, 0.025, 0.022, 1.0)
        ramp.color_ramp.elements[1].position = 0.5
        ramp.color_ramp.elements[1].color = (*col(color), 1.0)
        tree.links.new(coords.outputs["Object"], spots.inputs["Vector"])
        tree.links.new(spots.outputs["Fac"], ramp.inputs["Fac"])
        tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    if build.get("wool"):
        noise(mat, scale=40, detail=4, into="bump")
    return mat


def _animal_arm(ob):
    """The armature of an animal(): itself, or the one its body is bound to."""
    ob = bpy.data.objects.get(ob) if isinstance(ob, str) else ob
    if isinstance(ob, bpy.types.Object) and ob.type == 'MESH' and ob.parent is not None:
        ob = ob.parent
    if not isinstance(ob, bpy.types.Object) or "aif_animal" not in ob:
        raise TypeError("gait: an animal() (its armature, its body or its name), not "
                        "{!r}".format(ob))
    return ob


def gait(ob, distance=None, to=None, frames=None, step=None):
    """The animal ob (from animal()) walks distance meters along its +x, or to the point to,
    turned to face it, over frames (start, end), the scene's by default: the legs in a trot
    (fore and hind of opposite sides together), the body bobbing, the tail swaying; a fish
    swims with a wave down its body. It sets off from standing and stands again at the end.
    step: meters a stride (None: its usual). Returns ob."""
    arm = _animal_arm(ob)
    scene = bpy.context.scene
    # Where the agent is in time stays: the keys are made at other frames.
    frame_before = scene.frame_current
    start, end = frames or (scene.frame_start, scene.frame_end)
    if not (isinstance(start, int) and isinstance(end, int)) or end <= start:
        raise ValueError("gait: frames (start, end), whole numbers, end after start")
    if (distance is None) == (to is None):
        raise ValueError("gait: give distance (meters along its +x) or to (a point)")
    stride = step if step is not None else arm["aif_stride"]
    if not isinstance(stride, (int, float)) or stride <= 0:
        raise ValueError("gait: step is meters over 0")
    scene.frame_set(start)
    root = arm.pose.bones.get("spine")
    if root is not None and root.location.length > 1e-4:
        raise ValueError("gait: {:s} sits or lies at frame {:d}: posture(ob, \"stand\", frame) "
                         "some frames before it walks".format(arm.name, start))
    here = arm.location.copy()
    if to is not None:
        goal = Vector((to[0], to[1], here.z))
        if (goal - here).xy.length > 1e-6:
            arm.rotation_euler.z = math.atan2(goal.y - here.y, goal.x - here.x)
            key(arm, start, "rotation_euler", interp="CONSTANT")
        distance = (goal - here).length
    else:
        if not isinstance(distance, (int, float)):
            raise TypeError("gait: distance is meters, not {!r}".format(distance))
        ahead = arm.matrix_world.to_3x3() @ Vector((1, 0, 0))
        ahead.z = 0
        goal = here + ahead.normalized() * distance
    key(arm, start, location=tuple(here))
    key(arm, end, location=tuple(goal))
    side = Vector((0.0, 1.0, 0.0))
    up = Vector((0.0, 0.0, 1.0))

    def turn(pb, axis, degrees):
        local = (pb.bone.matrix_local.to_3x3().inverted() @ axis).normalized()
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion(local, math.radians(degrees))
        pb.keyframe_insert("rotation_quaternion", frame=frame)

    bones = arm.pose.bones
    fish = arm["aif_animal"] == "fish"
    bird = arm["aif_animal"] in BIRDS
    # It sets off from standing and comes to a stand: the swing grows over the first frames
    # and dies away over the last (a quarter of a second, a fifth of a short walk at most).
    # Without it the legs stopped wherever the last stride was, bent in the air, for the rest
    # of the film. A fish swims on, its body never straight.
    fps = scene.render.fps / scene.render.fps_base
    ramp = 0.0 if fish else max(1.0, min(0.25 * fps, (end - start) / 5.0))
    for frame in range(start, end + 1):
        t = (frame - start) / (end - start)
        phase = 2 * math.pi * abs(distance) * t / stride
        if fish:
            for i, name in enumerate(("spine.1", "spine.2", "spine.3", "head")):
                turn(bones[name], up, 14 * (1 - i / 4) * math.sin(phase * 2 - i * 0.9))
            continue
        near = min(frame - start, end - frame) / ramp
        go = 1.0 if near >= 1.0 else near * near * (3.0 - 2.0 * near)
        if bird:
            # Short quick steps, one leg then the other, the head jerking with each.
            turn(bones["leg.L"], side, -28 * go * math.sin(phase))
            turn(bones["leg.R"], side, 28 * go * math.sin(phase))
            turn(bones["neck"], side, 10 * go * math.sin(2 * phase))
            turn(bones["tail"], up, 6 * go * math.sin(phase))
            continue
        for leg, offset in (("front_{:s}.L", 0.0), ("back_{:s}.R", 0.0),
                            ("front_{:s}.R", math.pi), ("back_{:s}.L", math.pi)):
            swing = math.sin(phase + offset)
            turn(bones[leg.format("thigh")], side, -24 * go * swing)
            lift = max(0.0, math.cos(phase + offset))
            bend = 35 * lift if leg.startswith("back") else -35 * lift
            turn(bones[leg.format("shin")], side, bend * go)
        turn(bones["spine"], side, 1.5 * go * math.sin(2 * phase))
        turn(bones["head"], side, 4 * go * math.sin(2 * phase + 0.6))
        turn(bones["tail"], up, 15 * go * math.sin(phase))
    scene.frame_set(frame_before)
    return arm


_POSTURES = ("sit", "lie", "stand")
# The bones a posture turns.
_POSTURE_BONES = ("spine", "neck", "head", "tail") + tuple(
    "{:s}_{:s}.{:s}".format(end, part, side) for end in ("front", "back")
    for part in ("thigh", "shin") for side in ("L", "R"))


def _posture_trunk(arm):
    """The vertices that touch the ground when the animal sits or lies, in the armature's
    rest space, N x 3: the trunk (those the spine holds most) and the haunches (the top of
    the hind legs, which swing down behind the hip as the trunk is raised)."""
    import numpy as np
    body = next((child for child in arm.children if child.type == 'MESH' and
                 "spine" in child.vertex_groups), None)
    if body is None:
        return np.zeros((0, 3))
    names = {group.index: group.name for group in body.vertex_groups}
    hip = arm.data.bones["spine"].head_local
    to_arm = arm.matrix_world.inverted() @ body.matrix_world
    rows = []
    for vertex in body.data.vertices:
        most = max(vertex.groups, key=lambda g: g.weight, default=None)
        name = names.get(most.group, "") if most is not None else ""
        if name == "spine" or name.startswith("back_thigh"):
            point = to_arm @ vertex.co
            if name == "spine" or point.z >= 0.55 * hip.z:
                rows.append(tuple(point))
    return np.array(rows).reshape(-1, 3)


def posture(ob, kind="sit", frame=None, frames=12):
    """The animal ob (animal(): dog cat horse cow sheep pig) sits or lies down: from how it is
    at frame (the current one) to the posture over frames (0: at once), and it stays so.
    sit: on its haunches, the trunk raised on straight fore legs, the head level; lie: on its
    belly, the legs forward along the ground, the head low; stand: up again, some frames
    before a gait(). Keys the bones at frame and at the end. Returns the frame the posture
    is reached at."""
    import numpy as np
    arm = _animal_arm(ob)
    if kind not in _POSTURES:
        raise ValueError("posture: kind is one of {:s}, not {!r}".format(
            " ".join(_POSTURES), kind))
    if any(name not in arm.pose.bones for name in _POSTURE_BONES):
        raise ValueError("posture: a {:s} neither sits nor lies; dog cat horse cow sheep pig "
                         "do".format(arm["aif_animal"]))
    scene = bpy.context.scene
    now = scene.frame_current
    frame = now if frame is None else frame
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (frame, frames)) or \
            frames < 0:
        raise ValueError("posture: frame and frames are whole numbers, frames 0 or more")
    bones = arm.pose.bones
    side = Vector((0.0, 1.0, 0.0))
    # All in the rest space of the armature, the animal along +x: the hip the trunk turns
    # about, the shoulder the fore legs hang from, the lowest of the trunk when it is tilted.
    hip = bones["spine"].bone.head_local
    shoulder = (bones["front_thigh.L"].bone.head_local +
                bones["front_thigh.R"].bone.head_local) / 2
    reach = math.hypot(shoulder.x - hip.x, shoulder.z - hip.z)
    rise = math.atan2(shoulder.z - hip.z, shoulder.x - hip.x)
    trunk = _posture_trunk(arm)

    def bottom(tilt):
        # How high the lowest point of the trunk is with its nose up by tilt about the hip.
        if not len(trunk):
            return 0.5 * hip.z
        return float((hip.z + (trunk[:, 0] - hip.x) * math.sin(tilt) +
                      (trunk[:, 2] - hip.z) * math.cos(tilt)).min())

    def limb(name):
        # (length, degrees its rest direction leans forward of straight down, the z of its
        # joint over the hip) of a leg bone.
        bone = bones[name].bone
        way = bone.tail_local - bone.head_local
        return way.length, math.degrees(math.atan2(way.x, -way.z)), bone.head_local - hip

    turns = {name: 0.0 for name in _POSTURE_BONES}
    drop = 0.0
    if kind != "stand":
        tilt = 0.0
        if kind == "sit":
            # On its haunches: the hip at two fifths of its height (the folded hind legs
            # under it), the trunk raised until the shoulders are a fore leg over the ground,
            # 55 degrees at most (then the fore legs lean), no part of it under the ground.
            seat = 0.4 * hip.z
            for _again in range(4):
                tilt = max(0.0, min(math.radians(55.0), math.asin(max(-1.0, min(
                    1.0, (shoulder.z - seat) / reach))) - rise))
                seat = max(0.4 * hip.z, hip.z - bottom(tilt))
            drop = hip.z - seat
        else:
            drop = max(0.0, bottom(0.0))
        degrees = math.degrees(tilt)
        turns["spine"] = -degrees
        if kind == "sit":
            turns["neck"], turns["head"] = 0.55 * degrees, 0.35 * degrees
            high = hip.z - drop + reach * math.sin(tilt + rise)
            lean = math.degrees(math.acos(max(-1.0, min(1.0, high / max(1e-6, shoulder.z)))))
            for part in ("L", "R"):
                turns["front_thigh." + part] = degrees - lean
        else:
            # The head low, as far as its nose stays over the ground (a cow's hangs low as
            # it stands): the neck down, the head half of that back up.
            neck, head = bones["neck"].bone, bones["head"].bone
            for nod in (22.0, 14.0, 6.0, 0.0, -10.0, -20.0, -30.0):
                nose = neck.head_local.z - drop
                for way, angle in ((head.head_local - neck.head_local, nod),
                                   (head.tail_local - head.head_local, 0.45 * nod)):
                    nose += -way.x * math.sin(math.radians(angle)) + \
                        way.z * math.cos(math.radians(angle))
                if nose >= 0.2 * head.length:
                    break
            turns["neck"], turns["head"] = nod, -0.55 * nod
        # A folded leg: the thigh forward along the ground, as far down as its joint is
        # over it, the foot flat before it.
        for end in ("back", "front") if kind == "lie" else ("back",):
            for part in ("L", "R"):
                long, leans, joint = limb("{:s}_thigh.{:s}".format(end, part))
                short, toes, _joint = limb("{:s}_shin.{:s}".format(end, part))
                up = hip.z - drop + joint.x * math.sin(tilt) + joint.z * math.cos(tilt)
                down = math.degrees(math.asin(max(0.0, min(1.0, (up - 0.35 * short) / long))))
                turns["{:s}_thigh.{:s}".format(end, part)] = degrees - (90.0 - down - leans)
                turns["{:s}_shin.{:s}".format(end, part)] = toes - down - leans
        # The tail swings down with the trunk and would hang into the ground (a horse's, a
        # cow's): raised until its tip lies on it, 50 degrees at most (more drags the skin
        # of the rump along).
        tail = bones["tail"].bone
        way = tail.tail_local - tail.head_local
        joint = tail.head_local - hip
        up = hip.z - drop + joint.x * math.sin(tilt) + joint.z * math.cos(tilt)
        hangs = math.degrees(math.atan2(-way.z, -way.x)) + degrees
        most = math.degrees(math.asin(max(-1.0, min(1.0, (up - 0.08 * hip.z) / way.length))))
        turns["tail"] = max(0.0, min(50.0, hangs - most))
    try:
        scene.frame_set(frame)
        root = bones["spine"]
        for name in _POSTURE_BONES:
            pb = bones[name]
            if pb.rotation_mode != 'QUATERNION':
                turned = pb.matrix_basis.to_quaternion()
                pb.rotation_mode = 'QUATERNION'
                pb.rotation_quaternion = turned
            if frames:
                pb.keyframe_insert("rotation_quaternion", frame=frame)
        if frames:
            root.keyframe_insert("location", frame=frame)
        for name in _POSTURE_BONES:
            pb = bones[name]
            local = (pb.bone.matrix_local.to_3x3().inverted() @ side).normalized()
            pb.rotation_quaternion = Quaternion(local, math.radians(turns[name]))
            pb.keyframe_insert("rotation_quaternion", frame=frame + frames)
        root.location = root.bone.matrix_local.to_3x3().inverted() @ Vector((0.0, 0.0, -drop))
        root.keyframe_insert("location", frame=frame + frames)
    finally:
        scene.frame_set(now)
    return frame + frames

