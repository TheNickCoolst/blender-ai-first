# Part of the helpers of kit.py: loaded into Blender after it, all in one namespace, in
# the order of BLENDER_SIDE in clientlib.py. Its entries in REFERENCE are in kit.py.

# Wave 34, characters and effects: a person to animate (figure, its face, expressions,
# lip sync), rigs for other bodies (auto_rig, ik), motion capture (retarget), and smoke,
# fire, water and particles that need no simulation to bake (or a quick one).

# figure(): joints of a person 1.8 m tall facing -Y, arms out (a T-pose: automatic weights
# work best so), and the radii of the body around them (sideways, front to back).
_FIGURE_JOINTS = {"pelvis": (0, 0, 0.95), "spine": (0, 0, 1.12), "chest": (0, 0, 1.3),
                  "neck": (0, 0, 1.49), "head": (0, 0, 1.6), "top": (0, 0, 1.7)}
_FIGURE_SIDE = {"hip": (0.1, 0, 0.92), "knee": (0.1, -0.01, 0.5), "ankle": (0.1, 0.01, 0.08),
                "toe": (0.1, -0.13, 0.03), "shoulder": (0.19, 0, 1.43),
                "elbow": (0.45, 0, 1.43), "wrist": (0.7, 0, 1.43), "tip": (0.8, 0, 1.43)}
_FIGURE_RADII = {"pelvis": (0.15, 0.1), "spine": (0.13, 0.09), "chest": (0.16, 0.1),
                 "neck": (0.045, 0.045), "head": (0.088, 0.098), "top": (0.07, 0.075),
                 "hip": (0.085, 0.085), "knee": (0.058, 0.058), "ankle": (0.042, 0.042),
                 "toe": (0.035, 0.025), "shoulder": (0.062, 0.062), "elbow": (0.042, 0.042),
                 "wrist": (0.032, 0.03), "tip": (0.035, 0.015)}
_FIGURE_LIMBS = (("pelvis", "spine"), ("spine", "chest"), ("chest", "neck"), ("neck", "head"),
                 ("head", "top"), ("pelvis", "hip"), ("hip", "knee"), ("knee", "ankle"),
                 ("ankle", "toe"), ("chest", "shoulder"), ("shoulder", "elbow"),
                 ("elbow", "wrist"), ("wrist", "tip"))
# Bones: name, from joint, to joint, parent; .L and .R for the sides.
_FIGURE_BONES = (("hips", "pelvis", "spine", None), ("spine", "spine", "chest", "hips"),
                 ("chest", "chest", "neck", "spine"), ("neck", "neck", "head", "chest"),
                 ("head", "head", "top", "neck"), ("thigh", "hip", "knee", "hips"),
                 ("shin", "knee", "ankle", "thigh"), ("foot", "ankle", "toe", "shin"),
                 ("upper_arm", "shoulder", "elbow", "chest"),
                 ("forearm", "elbow", "wrist", "upper_arm"), ("hand", "wrist", "tip", "forearm"))


def _figure_joints(height, build):
    """{joint name: (x, y, z)} and {joint name: (radius across, radius front to back)}, both
    sides of the body named .L (+X) and .R."""
    size = height / 1.76
    joints = {name: Vector(at) * size for name, at in _FIGURE_JOINTS.items()}
    radii = {name: tuple(r * size * build for r in _FIGURE_RADII[name]) for name in joints}
    for side, x in (("L", 1.0), ("R", -1.0)):
        for name, (a, b, c) in _FIGURE_SIDE.items():
            # A stouter body stands wider at the hips and the shoulders.
            spread = build if name in ("hip", "knee", "ankle", "toe", "shoulder") else 1.0
            joints[name + "." + side] = Vector((a * x * spread, b, c)) * size
            radii[name + "." + side] = tuple(r * size * build for r in _FIGURE_RADII[name])
    return joints, radii


def figure(name="Figure", height=1.8, build=1.0, color="#d9a27a", loc=(0, 0, 0),
           face=True):
    """A simple person standing on loc, facing -Y: one smooth mesh grown around a skeleton
    (a Skin modifier, applied) and an armature from the same joints (hips spine chest neck
    head; upper_arm forearm hand, thigh shin foot .L .R), bound with automatic weights in a
    T-pose (its rest), posed with the arms down; walk_cycle(), ik() and pose() work on it.
    face: eyes, brows and a mouth on the head for expression() and lipsync(). build: 0.8
    slim, 1.3 stout. Again: replaced. Returns (mesh, armature)."""
    if not 0.3 <= height <= 5.0 or not 0.5 <= build <= 2.0:
        raise ValueError("figure: height 0.3 to 5 m and build 0.5 to 2, not {!r}, {!r}".format(
            height, build))
    joints, radii = _figure_joints(height, build)
    names = list(joints)
    edges = []
    for a, b in _FIGURE_LIMBS:
        for side in ((None,) if a in _FIGURE_JOINTS and b in _FIGURE_JOINTS else ("L", "R")):
            first = a if a in _FIGURE_JOINTS else a + "." + side
            second = b if b in _FIGURE_JOINTS else b + "." + side
            edges.append((names.index(first), names.index(second)))
    _remove([ob for ob in (bpy.data.objects.get(name), bpy.data.objects.get(name + " Rig"))
             if ob is not None])
    skeleton = bpy.data.meshes.new(name + " Skeleton")
    skeleton.from_pydata([tuple(joints[n]) for n in names], edges, [])
    ob = bpy.data.objects.new(name, skeleton)
    bpy.context.scene.collection.objects.link(ob)
    skin = ob.modifiers.new("Skin", 'SKIN')
    skin.use_smooth_shade = True
    layer = skeleton.skin_vertices[0].data
    for i, joint in enumerate(names):
        layer[i].radius = radii[joint]
    layer[names.index("pelvis")].use_root = True
    smooth = ob.modifiers.new("Smooth", 'SUBSURF')
    smooth.levels = smooth.render_levels = 1
    depsgraph = bpy.context.evaluated_depsgraph_get()
    body = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph))
    ob.modifiers.clear()
    ob.data = body
    bpy.data.meshes.remove(skeleton)
    body.name = name
    for polygon in body.polygons:
        polygon.use_smooth = True
    # The skin rounds the ends off: scaled to be height tall, the joints with it.
    low = min(v.co.z for v in body.vertices)
    factor = height / max(1e-6, max(v.co.z for v in body.vertices) - low)
    body.transform(Matrix.Scale(factor, 4))
    joints = {joint: at * factor for joint, at in joints.items()}
    # Standing on loc: the lowest point of the soles there.
    low = min(v.co.z for v in body.vertices)
    ob.location = Vector(loc) - Vector((0.0, 0.0, low))
    ob.data.materials.append(pbr(name + " Skin", color, roughness=0.6))
    bpy.context.view_layer.update()
    lift = ob.location.copy()
    bones = []
    for bone, start, end, parent in _FIGURE_BONES:
        for side in ((None,) if start in _FIGURE_JOINTS else ("L", "R")):
            suffix = "" if side is None else "." + side
            head = joints[start if side is None else start + suffix] + lift
            tail = joints[end if end in _FIGURE_JOINTS else end + suffix] + lift
            row = (bone + suffix, tuple(head), tuple(tail))
            if parent:
                row += (parent + ("" if parent in ("hips", "spine", "chest", "neck")
                                  else suffix),)
            bones.append(row)
    arm = rig(ob, bones, name=name + " Rig")
    # Bound in the T-pose (rest); it stands with its arms down, turned about the front axis.
    for side, sign in (("L", 1.0), ("R", -1.0)):
        pb = arm.pose.bones["upper_arm." + side]
        rest = pb.bone.matrix_local.to_3x3()
        turn = Matrix.Rotation(math.radians(72.0) * sign, 3, 'Y')
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (rest.inverted() @ turn @ rest).to_euler('XYZ')
    bpy.context.view_layer.update()
    if face:
        _figure_face(ob, arm, name, height / 1.76 * factor, joints["head"])
    return ob, arm


def _face_surface(body, x, z):
    """The y of the front of body (its own coordinates) at x, z: a ray from the front."""
    hit, where, _normal, _index = body.ray_cast(Vector((x, -10.0, z)), Vector((0.0, 1.0, 0.0)))
    return where.y if hit else None


def _figure_face(body, arm, name, size, head):
    """Eyes, brows and a mouth on the head of body (made by figure()), riding on the bone
    head: objects "<name> Eye.L" ..., the mouth a strip with the shape keys smile, frown,
    open. Returns the objects."""
    import bmesh
    parts = []
    eye_mat = pbr(name + " Eyes", "#151515", roughness=0.15)
    brow_mat = pbr(name + " Brows", "#3a2a20", roughness=0.7)
    mouth_mat = pbr(name + " Mouth", "#6e2a2a", roughness=0.5)
    scene = bpy.context.scene

    def made(part, mesh, mat):
        _remove([ob for ob in (bpy.data.objects.get(part),) if ob is not None])
        ob = bpy.data.objects.new(part, mesh)
        scene.collection.objects.link(ob)
        mesh.materials.append(mat)
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        parts.append(ob)
        return ob

    for side, x in (("L", 1.0), ("R", -1.0)):
        # Eyes: small spheres sunk half into the face.
        at = Vector((0.036 * x * size, 0.0, head.z + 0.012 * size))
        front = _face_surface(body, at.x, at.z)
        radius = 0.013 * size
        mesh = bpy.data.meshes.new(name + " Eye." + side)
        sphere = bmesh.new()
        bmesh.ops.create_uvsphere(sphere, u_segments=12, v_segments=8, radius=radius)
        sphere.to_mesh(mesh)
        sphere.free()
        eye = made(name + " Eye." + side, mesh, eye_mat)
        eye.location = (at.x, (front if front is not None else -0.1 * size) + 0.45 * radius,
                        at.z)
        # Brows: thin bars above them, the inner end at x * 0.015.
        at = Vector((0.038 * x * size, 0.0, head.z + 0.04 * size))
        front = _face_surface(body, at.x, at.z)
        mesh = bpy.data.meshes.new(name + " Brow." + side)
        bar = bmesh.new()
        bmesh.ops.create_cube(bar, size=1.0)
        bmesh.ops.scale(bar, vec=(0.032 * size, 0.006 * size, 0.0065 * size), verts=bar.verts)
        bar.to_mesh(mesh)
        bar.free()
        brow = made(name + " Brow." + side, mesh, brow_mat)
        brow.location = (at.x, (front if front is not None else -0.1 * size) + 0.001 * size,
                         at.z)
    # The mouth: a strip of two rows, following the face, with its shape keys.
    columns, width, high = 9, 0.05 * size, 0.007 * size
    z0 = head.z - 0.042 * size
    verts = []
    for row in (1.0, -1.0):
        for i in range(columns):
            x = width * (i / (columns - 1) - 0.5)
            y = _face_surface(body, x, z0)
            verts.append((x, (y if y is not None else -0.1 * size) - 0.002 * size,
                          z0 + 0.5 * high * row))
    faces = [(i, i + 1, columns + i + 1, columns + i) for i in range(columns - 1)]
    mesh = bpy.data.meshes.new(name + " Mouth")
    mesh.from_pydata(verts, [], faces)
    mouth = made(name + " Mouth", mesh, mouth_mat)
    mouth.shape_key_add(name="Basis")
    for key_name in ("smile", "frown", "open"):
        key = mouth.shape_key_add(name=key_name, from_mix=False)
        for index, point in enumerate(key.data):
            x, y, z = verts[index]
            across = 2.0 * x / width
            upper = index < columns
            if key_name == "smile":
                point.co = (x * 1.05, y, z + 0.018 * size * across ** 2)
            elif key_name == "frown":
                point.co = (x * 0.95, y, z - 0.014 * size * across ** 2)
            else:
                drop = 0.022 * size * math.cos(0.5 * math.pi * across) ** 0.7
                point.co = (x * 0.9, y, z + (0.2 * drop if upper else -drop))
    for ob in parts:
        world = Matrix.Translation(ob.location + body.location)
        ob.parent = arm
        ob.parent_type = 'BONE'
        ob.parent_bone = "head"
        ob.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        # The head bone's axes are turned (its Y runs up): with its inverse as the parent
        # inverse, a part's location, rotation and scale are in world axes while the head rests.
        ob.matrix_parent_inverse = ob.matrix_world.inverted()
        ob.matrix_basis = world
        ob["aif_face"] = name
    bpy.context.view_layer.update()
    for ob in parts:
        ob["aif_rest"] = [tuple(ob.location), tuple(ob.rotation_euler), tuple(ob.scale)]
    return parts


# expression(): per part (brow, eye, mouth) what it does: brows by (raise meters, inner end
# up degrees), eyes by how open (1 open, 0 shut), the mouth by its shape keys.
_EXPRESSIONS = {"neutral": ((0.0, 0.0), 1.0, {}),
                "happy": ((0.004, 0.0), 0.9, {"smile": 1.0}),
                "sad": ((0.002, 14.0), 0.85, {"frown": 1.0}),
                "angry": ((-0.006, -16.0), 1.0, {"frown": 0.6}),
                "surprised": ((0.012, 0.0), 1.25, {"open": 1.0}),
                "blink": (None, 0.08, None)}


def expression(fig, name="neutral", frame=None, amount=1.0):
    """A face of a figure(): neutral happy sad angry surprised blink, by its brows, eyes and
    mouth; amount 0 to 1 (half a smile: 0.5). With frame, keyed there (blink: shut there,
    open 3 frames before and after). fig: the figure, its armature or its name. Returns the
    parts moved."""
    if name not in _EXPRESSIONS:
        raise ValueError("expression: one of {:s}, not {!r}".format(
            " ".join(_EXPRESSIONS), name))
    fig = _object_of(fig, "figure")
    owner = fig.get("aif_face") or fig.name.replace(" Rig", "")
    parts = {ob.name[len(owner) + 1:]: ob for ob in bpy.data.objects
             if ob.get("aif_face") == owner}
    if not parts:
        raise ValueError("expression: {:s} has no face: figure(..., face=True) makes one".format(
            fig.name))
    brows, eyes, mouth = _EXPRESSIONS[name]
    done = []

    def keyed(ob, path):
        if frame is not None:
            ob.keyframe_insert(path, frame=frame)

    if name == "blink":
        for side in "LR":
            eye = parts.get("Eye." + side)
            if eye is None:
                continue
            rest = eye["aif_rest"]
            # Shut at frame, open 3 frames before and after; without a frame: shut.
            rows = ((frame - 3, 1.0), (frame + 3, 1.0), (frame, eyes)) if frame is not None \
                else ((None, eyes),)
            for at, open_ in rows:
                eye.scale = (rest[2][0], rest[2][1], rest[2][2] * open_)
                if at is not None:
                    eye.keyframe_insert("scale", frame=at)
            done.append(eye)
        return done
    for side, x in (("L", 1.0), ("R", -1.0)):
        brow = parts.get("Brow." + side)
        if brow is not None:
            rest = brow["aif_rest"]
            brow.location = Vector(rest[0]) + Vector((0.0, 0.0, brows[0] * amount))
            # The inner end up: the left brow turns clockwise seen from the front.
            brow.rotation_euler = (rest[1][0], rest[1][1] + math.radians(
                brows[1] * amount) * x, rest[1][2])
            keyed(brow, "location")
            keyed(brow, "rotation_euler")
            done.append(brow)
        eye = parts.get("Eye." + side)
        if eye is not None:
            rest = eye["aif_rest"]
            open_ = 1.0 + (eyes - 1.0) * amount
            eye.scale = (rest[2][0] * max(1.0, open_), rest[2][1], rest[2][2] * open_)
            keyed(eye, "scale")
            done.append(eye)
    mouth_ob = parts.get("Mouth")
    if mouth_ob is not None and mouth_ob.data.shape_keys:
        for block in mouth_ob.data.shape_keys.key_blocks[1:]:
            block.value = mouth.get(block.name, 0.0) * amount
            keyed(block, "value")
        done.append(mouth_ob)
    return done


def _bone_of(arm, bone, what="bone"):
    """The pose bone `bone` of the armature arm; the error names close ones."""
    arm = _object_of(arm, "armature")
    if arm.type != 'ARMATURE':
        raise ValueError("{:s} is no armature: rig() or figure() one".format(arm.name))
    if bone not in arm.pose.bones:
        import difflib
        close = difflib.get_close_matches(bone, arm.pose.bones.keys(), 3)
        raise ValueError("no {:s} {!r} in {:s}{:s}".format(what, bone, arm.name, (
            ", close: " + ", ".join(close)) if close else ", bones: " + " ".join(
                arm.pose.bones.keys())))
    return arm, arm.pose.bones[bone]


def ik(arm, bone, chain=2, pole=None):
    """Inverse kinematics: the chain of `chain` bones up to bone (a shin, a forearm) bends so
    its tail reaches an empty "IK <bone>", made where the tail is now: move or key the empty,
    the hand or foot follows. pole: a point or object the knee or elbow points to. Again:
    replaced; chain=0 takes it away. Returns the empty."""
    arm, pb = _bone_of(arm, bone)
    name = "IK " + bone
    old = pb.constraints.get("IK")
    if old is not None:
        pb.constraints.remove(old)
    if not chain:
        _remove([ob for ob in (bpy.data.objects.get(name), bpy.data.objects.get("Pole " + bone))
                 if ob is not None])
        return None
    bpy.context.view_layer.update()
    target = bpy.data.objects.get(name)
    if target is None:
        target = bpy.data.objects.new(name, None)
        target.empty_display_type = 'SPHERE'
        bpy.context.scene.collection.objects.link(target)
    target.empty_display_size = max(0.02, 0.15 * pb.length)
    target.location = arm.matrix_world @ pb.tail
    con = pb.constraints.new('IK')
    con.name = "IK"
    con.target = target
    con.chain_count = int(chain)
    if pole is not None:
        if isinstance(pole, (str, bpy.types.Object)):
            pole_ob = _object_of(pole, "pole")
        else:
            pole_ob = bpy.data.objects.get("Pole " + bone)
            if pole_ob is None:
                pole_ob = bpy.data.objects.new("Pole " + bone, None)
                pole_ob.empty_display_type = 'CONE'
                bpy.context.scene.collection.objects.link(pole_ob)
            pole_ob.location = pole
        bpy.context.view_layer.update()
        _ik_prebend(arm, pb, pole_ob.matrix_world.translation)
        con.pole_target = pole_ob
        # The pole angle depends on the roll of the bones: bend the chain a little (the target
        # nearer its root) and keep the one of four angles that brings the joint nearest the pole.
        joint = pb.parent
        if joint is not None:
            bpy.context.view_layer.update()
            place = target.location.copy()
            root = arm.matrix_world @ joint.head
            target.location = place.lerp(root, 0.3)
            to_pole = arm.matrix_world.inverted() @ pole_ob.matrix_world.translation
            best = None
            for degrees in (0, 90, -90, 180):
                con.pole_angle = math.radians(degrees)
                bpy.context.view_layer.update()
                away = (joint.tail - to_pole).length
                if best is None or away < best[0]:
                    best = (away, degrees)
            con.pole_angle = math.radians(best[1])
            target.location = place
    bpy.context.view_layer.update()
    return target


def _ik_prebend(arm, pb, pole):
    """A chain straight at rest gives a pole nothing to turn: the solver leaves it straight
    and the hand short of its target. Its joint (the head of pb) moves 2 % of the chain's
    length toward the pole at rest; the skin does not move, it is bound to the rest."""
    joint = pb.parent
    if joint is None:
        return
    bones = arm.data.bones
    upper = bones[joint.name].tail_local - bones[joint.name].head_local
    lower = bones[pb.name].tail_local - bones[pb.name].head_local
    if upper.length < 1e-6 or lower.length < 1e-6 or upper.angle(lower) > math.radians(1.0):
        return
    axis = (bones[pb.name].tail_local - bones[joint.name].head_local).normalized()
    side = arm.matrix_world.inverted() @ Vector(pole) - bones[joint.name].tail_local
    side -= axis * side.dot(axis)
    if side.length < 1e-6:
        return
    shift = side.normalized() * 0.02 * (upper.length + lower.length)
    with ctx(arm, "EDIT"):
        edit = arm.data.edit_bones
        edit[joint.name].tail = edit[joint.name].tail + shift
        if not edit[pb.name].use_connect:
            edit[pb.name].head = edit[pb.name].head + shift
    bpy.context.view_layer.update()


# retarget(): the part of the body a bone name stands for, by words in it, in this order (so
# "forearm" before "arm", "upleg" before "leg"). Names of Mixamo, of BVH files (CMU), of
# Rigify-like rigs and of figure().
_RETARGET_PARTS = (("hand", ("hand", "wrist")),
                   ("forearm", ("forearm", "lowerarm", "lower_arm", "elbow")),
                   ("upper_arm", ("upperarm", "upper_arm", "arm")),
                   ("shoulder", ("shoulder", "clavicle", "collar")),
                   ("foot", ("foot", "ankle")),
                   ("toe", ("toe",)),
                   ("thigh", ("upleg", "upperleg", "upper_leg", "thigh", "femur")),
                   ("shin", ("lowerleg", "lower_leg", "shin", "calf", "knee", "leg")),
                   ("head", ("head",)),
                   ("neck", ("neck",)),
                   ("chest", ("chest", "spine2", "spine3", "upperchest", "thorax")),
                   ("spine", ("spine", "abdomen", "torso")),
                   ("hips", ("hips", "pelvis", "root", "hip")))


def _retarget_part(name):
    """(part, side) a bone name stands for, side "L", "R" or None; None when it names none."""
    plain = name.lower()
    for prefix in ("mixamorig:", "mixamorig_", "mixamorig", "bip01", "bip001", "def-", "org-"):
        if plain.startswith(prefix):
            plain = plain[len(prefix):]
    plain = plain.strip(" _.:")
    side = _walk_side(plain)
    words = plain
    for word in ("left", "right"):
        words = words.replace(word, " ")
    words = re.sub(r"([._\-\s]|^)[lr]([._\-\s]|$)", " ", words)
    words = re.sub(r"[.\-\s]+", "_", words).strip("_")
    squeezed = words.replace("_", "")
    for part, names in _RETARGET_PARTS:
        if any(n.replace("_", "") in squeezed for n in names):
            if part in ("hips", "spine", "chest", "neck", "head"):
                return part, None
            return (part, side) if side else None
    return None


def _armature_of(item, what):
    """The armature of item: itself, the armature a mesh is bound to, or the one under an
    empty (load() puts a BVH file under one)."""
    ob = _object_of(item, what)
    if ob.type == 'ARMATURE':
        return ob
    for mod in getattr(ob, "modifiers", ()):
        if mod.type == 'ARMATURE' and mod.object is not None:
            return mod.object
    found = [c for c in ob.children_recursive if c.type == 'ARMATURE']
    if len(found) == 1:
        return found[0]
    raise ValueError("{:s}: {:s} is no armature and has none{:s}".format(
        what, ob.name, ", it has {:d} under it".format(len(found)) if found else ""))


def retarget(source, target, names=None, frames=None, move=True):
    """The motion of the armature source (load("walk.bvh"), a Mixamo FBX) onto the armature
    target (figure(), rig()): each bone of target turns as the bone of source for the same
    part of the body turns from its rest, found by the words of their names (mixamorig:
    LeftUpLeg, thigh.L, upper_leg_l ...) or given as names {target bone: source bone}; with
    move, the hips go where the source's hips go, scaled to the legs. Baked as keys over
    frames (start, end: the scene's). Both should stand alike at rest (a T-pose). Returns
    {target bone: source bone}."""
    from mathutils import Euler
    src = _armature_of(source, "retarget source")
    tgt = _armature_of(target, "retarget target")
    scene = bpy.context.scene
    first, last = frames or (scene.frame_start, scene.frame_end)
    if names:
        pairs = dict(names)
        for bone, other in pairs.items():
            _bone_of(tgt, bone)
            _bone_of(src, other)
    else:
        found = {}
        for bone in src.data.bones:
            part = _retarget_part(bone.name)
            # The bone nearest the root stands for the part (Spine before Spine1).
            if part and part not in found:
                found[part] = bone.name
        pairs = {}
        for bone in tgt.data.bones:
            part = _retarget_part(bone.name)
            if part in found and found[part] not in pairs.values():
                pairs[bone.name] = found[part]
    if not pairs:
        raise ValueError("retarget: no bone of {:s} matches one of {:s} by name; give "
                         "names={{target bone: source bone}}; bones: {:s} | {:s}".format(
                             tgt.name, src.name, " ".join(b.name for b in tgt.data.bones[:12]),
                             " ".join(b.name for b in src.data.bones[:12])))
    order = [bone.name for bone in tgt.data.bones if bone.name in pairs]
    order.sort(key=lambda n: len(tgt.data.bones[n].parent_recursive))
    src_world = src.matrix_world.to_3x3().normalized()
    tgt_world = tgt.matrix_world.to_3x3().normalized()
    root = next((n for n in order if _retarget_part(n) == ("hips", None)), None)
    scale, start = 1.0, None
    now = scene.frame_current
    if root and move:
        # The hips go from where they are in the first frame (a BVH file keeps its rest at
        # the floor and lifts it by the motion); the steps scale with the height of the hips.
        scene.frame_set(first)
        start = src.matrix_world @ src.pose.bones[pairs[root]].head
        floor = min((src.matrix_world @ bone.tail).z for bone in src.pose.bones)
        scale = ((tgt.matrix_world @ tgt.data.bones[root].head_local).z - min(
            (tgt.matrix_world @ bone.tail_local).z for bone in tgt.data.bones)) / max(
                1e-6, start.z - floor)
    for name in order:
        bone = tgt.pose.bones[name]
        bone.rotation_mode = 'XYZ'
        for path in ("rotation_euler", "location"):
            _unkey(tgt, 'pose.bones["{:s}"].{:s}'.format(name, path), first - 0.5, last + 0.5)
    try:
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            want = {}
            for name in order:
                theirs = src.pose.bones[pairs[name]]
                # How the source bone is turned from its rest, in the world.
                turn = (src_world @ theirs.matrix.to_3x3().normalized()) @ (
                    src_world @ theirs.bone.matrix_local.to_3x3().normalized()).inverted()
                rest = tgt_world @ tgt.data.bones[name].matrix_local.to_3x3().normalized()
                want[name] = tgt_world.inverted() @ turn @ rest
            for name in order:
                bone = tgt.pose.bones[name]
                data = bone.bone
                parent = data.parent
                if parent is None:
                    above = Matrix.Identity(3)
                    rest_rel = data.matrix_local.to_3x3().normalized()
                else:
                    above = want.get(parent.name)
                    if above is None:
                        above = tgt.pose.bones[parent.name].matrix.to_3x3().normalized()
                    rest_rel = parent.matrix_local.to_3x3().normalized().inverted() @ \
                        data.matrix_local.to_3x3().normalized()
                local = rest_rel.inverted() @ above.inverted() @ want[name]
                bone.rotation_euler = local.to_euler('XYZ', bone.rotation_euler)
                bone.keyframe_insert("rotation_euler", frame=frame)
                if name == root and move:
                    theirs = src.pose.bones[pairs[name]]
                    shift = tgt_world.inverted() @ ((src.matrix_world @ theirs.head - start) *
                                                    scale)
                    bone.location = data.matrix_local.to_3x3().normalized().inverted() @ shift
                    bone.keyframe_insert("location", frame=frame)
    finally:
        scene.frame_set(now)
    return {name: pairs[name] for name in order}


def _skin_points(ob, count=20000, seed=0):
    """count points spread evenly over the evaluated surface of ob, world coordinates (n x 3)."""
    import numpy as np
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = ob.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        corners = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", corners)
        corners = corners.reshape(-1, 3)
        tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
        mesh.loop_triangles.foreach_get("vertices", tris)
        tris = tris.reshape(-1, 3)
    finally:
        evaluated.to_mesh_clear()
    if not len(tris):
        raise ValueError("{:s} has no faces".format(ob.name))
    world = np.array(ob.matrix_world)
    corners = corners @ world[:3, :3].T + world[:3, 3]
    a, b, c = corners[tris[:, 0]], corners[tris[:, 1]], corners[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tris), size=count, p=area / area.sum())
    u, v = rng.random(count), rng.random(count)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return a[pick] + u[:, None] * (b[pick] - a[pick]) + v[:, None] * (c[pick] - a[pick])


def _runs(values, gap):
    """Runs (low, high) of sorted values that no gap over `gap` breaks."""
    values = sorted(values)
    if not values:
        return []
    runs, low = [], values[0]
    for before, after in zip(values, values[1:]):
        if after - before > gap:
            runs.append((low, before))
            low = after
    runs.append((low, values[-1]))
    return runs


def auto_rig(ob, name=None):
    """An armature for a humanoid mesh standing facing -Y with its arms out to the sides (a
    T-pose): its joints found by slicing it across (where the legs part, where the arms
    leave the body, the thinnest neck), its bones named as figure() names them, bound with
    automatic weights; walk_cycle(), ik() and retarget() work on it. Returns the armature."""
    import numpy as np
    ob = _object_of(ob, "mesh")
    if ob.type != 'MESH':
        raise ValueError("auto_rig: {:s} is no mesh".format(ob.name))
    points = _skin_points(ob)
    low, high = points.min(axis=0), points.max(axis=0)
    tall = float(high[2] - low[2])
    middle = float(np.median(points[:, 0]))
    gap = 0.02 * tall
    levels = 100
    step = tall / levels

    def level(z, width=1.0):
        near = np.abs(points[:, 2] - z) < 0.5 * step * width
        return points[near]

    def run_at(z, x):
        """The run of the slice at z that holds x (or is nearest it)."""
        runs = _runs(level(z)[:, 0], gap)
        if not runs:
            return None
        return min(runs, key=lambda r: 0.0 if r[0] <= x <= r[1] else min(abs(r[0] - x),
                                                                       abs(r[1] - x)))

    # Arms out: the arm span is far wider than the body. The outer fifth of the span is the
    # hands; the arms run level at their height.
    span = np.abs(points[:, 0] - middle)
    reach = float(span.max())
    hip_width = 0.5 * (float(np.percentile(level(low[2] + 0.5 * tall, 6)[:, 0], 98)) -
                       float(np.percentile(level(low[2] + 0.5 * tall, 6)[:, 0], 2)))
    if reach < 2.2 * hip_width:
        raise ValueError("auto_rig: {:s} does not hold its arms out (reach {:.2f} m, hips "
                         "{:.2f} m wide): it wants a T-pose, facing -Y".format(
                             ob.name, reach, 2 * hip_width))
    hands = points[span > 0.8 * reach]
    arm_z = float(np.median(hands[:, 2]))

    def column(x):
        """How tall the body is at x, within a quarter of the height of the arms."""
        near = points[(np.abs(points[:, 0] - x) < 0.5 * step) &
                      (np.abs(points[:, 2] - arm_z) < 0.25 * tall)]
        return float(np.ptp(near[:, 2])) if len(near) > 2 else 0.0

    # Where the arms leave the body: coming in from the hand, the body grows taller than the
    # arm at once.
    shoulders = {}
    for sign in (1.0, -1.0):
        xs = [middle + sign * reach * (0.75 - 0.01 * i) for i in range(75)]
        thick = float(np.median([column(x) for x in xs[:20]]))
        found = next((x for x in xs if column(x) > 2.5 * max(thick, 0.01 * tall)), xs[-1])
        shoulders[sign] = found
    armpit = arm_z - 0.06 * tall
    # The legs part: from the ankles up, the slices of two runs end at the crotch.
    crotch = None
    for i in range(int(0.15 * levels), int(0.7 * levels)):
        z = low[2] + i * step
        runs = [r for r in _runs(level(z)[:, 0], gap) if r[0] < middle + hip_width and
                r[1] > middle - hip_width]
        if len(runs) >= 2:
            crotch = z
        elif crotch is not None:
            break
    if crotch is None:
        raise ValueError("auto_rig: {:s} has no legs apart: it wants a person standing with "
                         "a gap between the legs".format(ob.name))
    # The neck: the thinnest slice between the shoulders and the top.
    widths = []
    for i in range(levels):
        z = arm_z + 2 * step + i * step
        if z > high[2] - 0.05 * tall:
            break
        run = run_at(z, middle)
        if run:
            widths.append((run[1] - run[0], z))
    neck_z = min(widths)[1] if widths else arm_z + 0.1 * tall
    y_mid = float(np.median(level(0.5 * (crotch + armpit), 4)[:, 1]))
    joints = {}
    # The hip joints sit about 7 % of the height above the crotch, the pelvis a little higher.
    pelvis = crotch + 0.09 * tall
    trunk = neck_z - pelvis
    joints["pelvis"] = Vector((middle, y_mid, pelvis))
    joints["spine"] = Vector((middle, y_mid, pelvis + 0.31 * trunk))
    joints["chest"] = Vector((middle, y_mid, pelvis + 0.65 * trunk))
    joints["neck"] = Vector((middle, y_mid, neck_z))
    joints["head"] = Vector((middle, y_mid, neck_z + 0.35 * (high[2] - neck_z)))
    joints["top"] = Vector((middle, y_mid, float(high[2])))
    ankle_z = low[2] + 0.045 * tall
    for side, sign in (("L", 1.0), ("R", -1.0)):
        # Legs: the middle of each leg's slice below the crotch and at the ankle.
        def leg_x(z):
            runs = [r for r in _runs(level(z)[:, 0], gap) if (0.5 * (r[0] + r[1]) - middle) *
                    sign > 0]
            return 0.5 * sum(min(runs, key=lambda r: abs(0.5 * (r[0] + r[1]) - middle))) \
                if runs else middle + sign * 0.5 * hip_width
        hip_x = leg_x(crotch - 3 * step)
        hip_z = crotch + 0.07 * tall
        ankle_x = leg_x(ankle_z)
        foot = points[(points[:, 2] < ankle_z) & ((points[:, 0] - middle) * sign > 0)]
        toe_y = float(foot[:, 1].min()) if len(foot) else y_mid - 0.07 * tall
        joints["hip." + side] = Vector((hip_x, y_mid, hip_z))
        joints["ankle." + side] = Vector((ankle_x, y_mid + 0.005 * tall, ankle_z))
        knee = joints["hip." + side].lerp(joints["ankle." + side], 0.5)
        # A little forward: a chain bent at rest bends that way (ik()).
        joints["knee." + side] = knee + Vector((0.0, -0.006 * tall, 0.0))
        joints["toe." + side] = Vector((ankle_x, toe_y + 0.02 * tall, low[2] + 0.015 * tall))
        # Arms: from the shoulder (a little in from the side of the chest) to the fingertips.
        side_hands = hands[(hands[:, 0] - middle) * sign > 0]
        tip_x = middle + sign * reach
        tip_z = float(np.median(side_hands[:, 2])) if len(side_hands) else arm_z
        shoulder = Vector((shoulders[sign], y_mid, arm_z))
        tip = Vector((tip_x, y_mid, tip_z))
        joints["shoulder." + side] = shoulder
        joints["elbow." + side] = shoulder.lerp(tip, 0.43) + Vector((0.0, 0.006 * tall, 0.0))
        joints["wrist." + side] = shoulder.lerp(tip, 0.85)
        joints["tip." + side] = tip
    bones = []
    for bone, start, end, parent in _FIGURE_BONES:
        for side in ((None,) if start in _FIGURE_JOINTS else ("L", "R")):
            suffix = "" if side is None else "." + side
            head = joints[start if side is None else start + suffix]
            tail = joints[end if end in _FIGURE_JOINTS else end + suffix]
            row = (bone + suffix, tuple(head), tuple(tail))
            if parent:
                row += (parent + ("" if parent in ("hips", "spine", "chest", "neck")
                                  else suffix),)
            bones.append(row)
    return rig(ob, bones, name=name or ob.name + " Rig")


def lipsync(ob, file, shape="open", strength=1.0, start=None):
    """The mouth opens with the loudness of the speech in file (WAV; others through ffmpeg),
    frame by frame from start (the scene's), shut in its pauses: the shape key `shape` of ob,
    or the mouth of a figure() (ob: the figure or its armature). Keyed every frame, again:
    replaced. Returns the frames it is open on (over a fifth)."""
    import numpy as np
    ob = _object_of(ob, "mouth")
    owner = ob.get("aif_face") or ob.name.replace(" Rig", "")
    mouth = ob
    keys = ob.data.shape_keys if ob.type == 'MESH' else None
    if keys is None or shape not in keys.key_blocks:
        mouth = bpy.data.objects.get(owner + " Mouth")
        keys = mouth.data.shape_keys if mouth is not None else None
    if keys is None or shape not in keys.key_blocks:
        there = [block.name for block in keys.key_blocks[1:]] if keys else []
        raise ValueError("lipsync: no shape key {!r} on {:s}{:s}".format(
            shape, (mouth or ob).name, ", it has: " + " ".join(there) if there else
            ": add one (ob.shape_key_add(name=\"open\")) or use figure()'s mouth"))
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start = scene.frame_start if start is None else int(start)
    samples, rate = _sound_samples(file)
    per = rate / fps
    count = max(1, int(math.ceil(len(samples) / per)))
    loud = np.zeros(count)
    for i in range(count):
        # The loudness over a frame, from half a frame before to half a frame after.
        part = samples[max(0, int((i - 0.5) * per)):int((i + 0.5) * per)]
        loud[i] = math.sqrt(float((part ** 2).mean())) if len(part) else 0.0
    level = 20.0 * np.log10(loud + 1e-9)
    top = float(np.percentile(level, 95))
    # 30 dB under the loud parts is a pause; open wide 6 dB under them.
    opened = np.clip((level - (top - 30.0)) / 24.0, 0.0, 1.0)
    # The mouth opens at once and shuts over a few frames.
    for i in range(1, count):
        opened[i] = max(opened[i], 0.55 * opened[i - 1])
    block = keys.key_blocks[shape]
    path = 'key_blocks["{:s}"].value'.format(shape)
    _unkey(keys, path, start - 0.5, start + count + 0.5)
    for i, value in enumerate(opened):
        block.value = float(value) * strength
        block.keyframe_insert("value", frame=start + i)
    block.value = 0.0
    for curve in fcurves(keys, path):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
    scene.frame_set(scene.frame_current)
    return [start + i for i in range(count) if opened[i] > 0.2]


def smoke(name="Smoke", at=(0, 0, 0), size=1.0, color="#9a9a9a", density=1.0, rise=0.5,
          fire=False):
    """A column of smoke standing on at, size meters wide and twice as high: a volume whose
    density comes from noise that drifts up rise meters a second (keyed over the frame range),
    in wisps, thinning to nothing at its edges; fire=True: it glows hot at the bottom (flames).
    No simulation: Cycles and EEVEE render it (EEVEE in finer volume tiles), any frame on its
    own. Again: replaced. Returns the object."""
    if size <= 0 or density <= 0:
        raise ValueError("smoke: size and density are over 0, not {!r}, {!r}".format(
            size, density))
    _remove([ob for ob in (bpy.data.objects.get(name),) if ob is not None])
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(at[0], at[1], at[2] + size))
    ob = bpy.context.object
    ob.name = name
    ob.scale = (size, size, 2.0 * size)
    ob["aif_volume"] = True
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    # Object space is -1 to 1 across the box: the plume is thick at the bottom middle, thins
    # upward and to nothing well inside the sides, so the box never shows.
    found = nodes(mat, '''
coords = Coords()
drift = Mapping(coords.Object, Scale=(1, 1, 0.6))
big = Noise(drift, Scale=1.6, Detail=3, Roughness=0.5)
fine = Noise(drift, Scale=4.5, Detail=8, Roughness=0.7)
shape = Mapping(coords.Object, Location=(0, 0, 0.45), Scale=(1.4, 1.4, 0.75))
wobble = VectorMath(big.Color, (0.5, 0.5, 0.5), operation="SUBTRACT")
push = VectorMath(wobble, operation="SCALE", Scale=1.1)
bent = VectorMath(shape, push, operation="ADD")
far = VectorMath(bent, operation="LENGTH")
edge = MapRange(far.Value, From_Min=1.0, From_Max=0.25)
puff = Math(edge, fine.Fac, operation="MULTIPLY")
thick = MapRange(puff, From_Min=0.22, From_Max=0.5)
amount = Math(thick, {density}, operation="MULTIPLY")
up = SeparateXYZ(coords.Object)
low = MapRange(up.Z, From_Min=0.1, From_Max=-1.0)
burn = Math(low, thick, operation="MULTIPLY")
core = Math(burn, burn, operation="MULTIPLY")
glow = Math(core, {glow}, operation="MULTIPLY")
heat = MapRange(burn, To_Min=900, To_Max=2800)
hot = Blackbody(heat)
volume = VolumePrincipled(Color="{color}", Density=amount, Emission_Color=hot,
                          Emission_Strength=glow)
Output(Volume=volume)
'''.format(density=8.0 * density, glow=10.0 if fire else 0.0, color=color))
    # The noise drifts down in the box: the smoke rises.
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    drift = found["drift"]
    span = max(1, scene.frame_end - scene.frame_start)
    for frame, place in ((scene.frame_start, 0.0),
                         (scene.frame_end, -rise * span / fps / size)):
        drift.inputs["Location"].default_value = (0.0, 0.0, place)
        drift.inputs["Location"].keyframe_insert("default_value", frame=frame)
    for curve in _fcurves(mat.node_tree):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        mod = next((m for m in curve.modifiers if m.type == 'CYCLES'), None) or \
            curve.modifiers.new('CYCLES')
        mod.mode_before = mod.mode_after = 'REPEAT_OFFSET'
    ob.display_type = 'WIRE'
    # EEVEE's volume tiles of 8 pixels blur the wisps away.
    if scene.eevee.volumetric_tile_size == '8':
        scene.eevee.volumetric_tile_size = '4'
    return ob


def water(name="Water", size=20.0, waves=1.0, choppy=1.0, color="#1d4f6e", at=(0, 0, 0),
          speed=1.0):
    """A sea size meters square at at: an Ocean modifier (no simulation to bake, any frame on
    its own), waves meters high about, choppy 0 round to 2 sharp crests, moving speed times
    real time (keyed over the frame range, on past it), and a clear blue-green water
    material. Again: replaced. Returns the object."""
    if size <= 0 or waves < 0 or not 0 <= choppy <= 3 or speed < 0:
        raise ValueError("water: size over 0, waves 0 or more, choppy 0 to 3, speed 0 or more, "
                         "not {!r}, {!r}, {!r}, {!r}".format(size, waves, choppy, speed))
    _remove([ob for ob in (bpy.data.objects.get(name),) if ob is not None])
    mesh = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = at
    mod = ob.modifiers.new("Ocean", 'OCEAN')
    mod.geometry_mode = 'GENERATE'
    mod.spatial_size = max(1, int(round(size)))
    mod.repeat_x = mod.repeat_y = 1
    mod.resolution = 10 if size <= 60 else 14
    if hasattr(mod, "viewport_resolution"):
        mod.viewport_resolution = 6
    # wave_scale 1 at a wind of 30 m/s: about 2 m from trough to crest.
    mod.wave_scale = 0.5 * waves
    mod.choppiness = choppy
    mod.wind_velocity = 30.0
    mod.use_normals = True
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nodes(mat, '''
surface = Principled(Base_Color="{color}", Roughness=0.04, IOR=1.33, Transmission_Weight=0.9)
Output(Surface=surface)
'''.format(color=color))
    ob.data.materials.append(mat)
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    span = max(1, scene.frame_end - scene.frame_start)
    for frame, time in ((scene.frame_start, 0.0), (scene.frame_end, speed * span / fps)):
        mod.time = time
        mod.keyframe_insert("time", frame=frame)
    for curve in _fcurves(ob):
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        curve.extrapolation = 'LINEAR'
    for polygon in ob.data.polygons:
        polygon.use_smooth = True
    bpy.context.view_layer.update()
    return ob


def emit(ob, count=200, frames=None, lifetime=48, speed=2.0, size=0.05, shape=None,
         gravity=True, bounce=(), seed=0):
    """Particles from the surface of ob: count of them over frames (start, end; the scene's
    range), each living lifetime frames, leaving at speed m/s along the surface, falling
    with gravity; shown as shape (an object; None: a small sphere "<ob> Bit", hidden) size
    meters wide; they bounce off the objects of bounce (the ground). bake() keeps them for
    render --every. Again: replaced. Returns the particle settings."""
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("emit: {:s} is no mesh, particles leave a surface".format(ob.name))
    if count < 1 or lifetime < 1 or size <= 0:
        raise ValueError("emit: count and lifetime 1 or more, size over 0, not {!r}, {!r}, "
                         "{!r}".format(count, lifetime, size))
    scene = bpy.context.scene
    first, last = frames or (scene.frame_start, scene.frame_end)
    name = ob.name + " Particles"
    for mod in [m for m in ob.modifiers if m.type == 'PARTICLE_SYSTEM' and m.name == name]:
        ob.modifiers.remove(mod)
    if shape is None:
        shape = bpy.data.objects.get(ob.name + " Bit")
        if shape is None:
            bit = bpy.data.meshes.new(ob.name + " Bit")
            shape = bpy.data.objects.new(ob.name + " Bit", bit)
            scene.collection.objects.link(shape)
            import bmesh
            made = bmesh.new()
            bmesh.ops.create_icosphere(made, subdivisions=2, radius=0.5)
            made.to_mesh(bit)
            made.free()
            for polygon in bit.polygons:
                polygon.use_smooth = True
            if ob.active_material is not None:
                bit.materials.append(ob.active_material)
        # Far below everything and out of the render: only its copies show.
        shape.location = (0.0, 0.0, -1e4)
        shape.hide_render = True
        shape.hide_viewport = False
    else:
        shape = _object_of(shape, "shape")
    mod = ob.modifiers.new(name, 'PARTICLE_SYSTEM')
    system = mod.particle_system
    system.seed = int(seed)
    settings = system.settings
    settings.name = name
    settings.count = int(count)
    settings.frame_start, settings.frame_end = float(first), float(last)
    settings.lifetime = float(lifetime)
    settings.emit_from = 'FACE'
    settings.normal_factor = float(speed)
    settings.factor_random = 0.2 * float(speed)
    settings.effector_weights.gravity = 1.0 if gravity else 0.0
    settings.render_type = 'OBJECT'
    settings.instance_object = shape
    dims = max(shape.dimensions) or 1.0
    settings.particle_size = size / dims
    settings.size_random = 0.3
    settings.use_rotations = True
    settings.rotation_mode = 'NOR'
    for other in ([bounce] if isinstance(bounce, (str, bpy.types.Object)) else bounce):
        other = _object_of(other, "bounce")
        if not any(m.type == 'COLLISION' for m in other.modifiers):
            other.modifiers.new("Collision", 'COLLISION')
        other.collision.damping_factor = 0.4
        other.collision.friction_factor = 0.3
    system.point_cache.frame_start = scene.frame_start
    system.point_cache.frame_end = scene.frame_end
    ob.show_instancer_for_render = True
    bpy.context.view_layer.update()
    return settings


# -----------------------------------------------------------------------------
# Wave 10, rigging: an armature from a list of bones, the mesh bound to it with automatic
# weights, and poses keyed in degrees. Done by hand it takes edit mode, edit bones, a parent
# operator that needs a selection and an active object, and pose-bone rotation modes.

def rig(ob, bones, name=None, weights="AUTO"):
    """An armature for the mesh ob: bones [(name, head, tail), (name, head, tail, parent), ...]
    in world coordinates, a parent by its name; ob is bound to it, weights AUTO (bone heat;
    ENVELOPE where that fails), ENVELOPE, or NONE (vertex groups only, empty). The armature
    is named name or "<ob> Rig" and replaced when run again. Returns the armature."""
    weights = weights.upper()
    if weights not in ("AUTO", "ENVELOPE", "NONE"):
        raise ValueError("weights is AUTO, ENVELOPE or NONE, not {!r}".format(weights))
    if ob.type != 'MESH':
        raise ValueError("{:s} is no mesh: rig() binds a mesh".format(ob.name))
    rows = [tuple(row) for row in bones]
    names = [row[0] for row in rows]
    for row in rows:
        if len(row) not in (3, 4):
            raise ValueError("a bone is (name, head, tail) or (name, head, tail, parent), "
                             "not {!r}".format(row))
        if len(row) == 4 and row[3] is not None and row[3] not in names:
            raise ValueError("bone {:s}: no bone {!r} to be its parent, there are: {:s}".format(
                row[0], row[3], " ".join(names)))
    name = name or ob.name + " Rig"
    # Bound again: the old armature, its modifier and groups go first.
    for mod in [m for m in ob.modifiers if m.type == 'ARMATURE']:
        ob.modifiers.remove(mod)
    ob.vertex_groups.clear()
    world = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = world
    data = bpy.data.armatures.new(name)
    arm = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(arm)
    arm = _replace(name, arm)
    bpy.context.view_layer.update()
    with ctx(arm, "EDIT"):
        edit_bones = arm.data.edit_bones
        made = {}
        for row in rows:
            bone = edit_bones.new(row[0])
            bone.head, bone.tail = Vector(row[1]), Vector(row[2])
            if (bone.tail - bone.head).length < 1e-6:
                raise ValueError("bone {:s} has no length: head and tail are one point".format(
                    row[0]))
            made[row[0]] = bone
        for row in rows:
            if len(row) == 4 and row[3] is not None:
                made[row[0]].parent = made[row[3]]
                # A child that starts where its parent ends moves with it like a joint.
                made[row[0]].use_connect = (made[row[3]].tail - made[row[0]].head).length < 1e-4
    kind = {"AUTO": 'ARMATURE_AUTO', "ENVELOPE": 'ARMATURE_ENVELOPE',
            "NONE": 'ARMATURE_NAME'}[weights]
    with ctx([arm, ob]):
        bpy.ops.object.parent_set(type=kind, keep_transform=True)
    if weights == "AUTO" and not _rig_weighted(ob):
        # Bone heat finds no solution on meshes with holes or loose parts: envelopes then.
        ob.vertex_groups.clear()
        with ctx([arm, ob]):
            bpy.ops.object.parent_set(type='ARMATURE_ENVELOPE', keep_transform=True)
    if weights != "NONE":
        _rig_fill(ob, arm)
    return arm


def _rig_fill(ob, arm):
    """Vertices left without a weight (bone heat misses loose parts and the insides of pieces
    that overlap) go to the bone nearest them: else they stay behind when it moves. Returns
    how many."""
    import numpy as np
    empty = [v.index for v in ob.data.vertices if not any(g.weight > 0 for g in v.groups)]
    bones = [bone for bone in arm.data.bones if bone.use_deform]
    if not empty or not bones:
        return 0
    to_arm = arm.matrix_world.inverted() @ ob.matrix_world
    points = np.array([tuple(to_arm @ ob.data.vertices[i].co) for i in empty])
    far = []
    for bone in bones:
        head, tail = np.array(bone.head_local), np.array(bone.tail_local)
        axis = tail - head
        t = np.clip((points - head) @ axis / max(1e-12, float(axis @ axis)), 0.0, 1.0)
        far.append(np.linalg.norm(points - (head + t[:, None] * axis), axis=1))
    nearest = np.argmin(np.array(far), axis=0)
    for k, bone in enumerate(bones):
        chosen = [empty[i] for i in np.nonzero(nearest == k)[0]]
        if chosen:
            group = ob.vertex_groups.get(bone.name) or ob.vertex_groups.new(name=bone.name)
            group.add(chosen, 1.0, 'REPLACE')
    return len(empty)


def _rig_weighted(ob):
    """True when some vertex has a weight in a group."""
    return any(group.weight > 0 for vertex in ob.data.vertices for group in vertex.groups)


def pose(arm, bone, frame=None, rot=None, loc=None, scale=None):
    """Pose a bone of the armature: rot in degrees (x, y, z) around the bone's own axes, loc and
    scale as in bpy; with frame, keyed there. Returns the pose bone."""
    if arm.type != 'ARMATURE':
        raise ValueError("{:s} is no armature: make one with rig(...)".format(arm.name))
    if bone not in arm.pose.bones:
        import difflib
        close = difflib.get_close_matches(bone, arm.pose.bones.keys(), 3)
        raise ValueError("no bone {!r} in {:s}{:s}".format(bone, arm.name, (
            ", close: " + ", ".join(close)) if close else ", bones: " + " ".join(
                arm.pose.bones.keys())))
    pb = arm.pose.bones[bone]
    paths = []
    if rot is not None:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = _radians(rot)
        paths.append("rotation_euler")
    if loc is not None:
        pb.location = loc
        paths.append("location")
    if scale is not None:
        pb.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
        paths.append("scale")
    if frame is not None:
        for path in paths:
            pb.keyframe_insert(path, frame=frame)
        for curve in _fcurves(arm):
            if curve.data_path.startswith('pose.bones["{:s}"]'.format(bone)):
                for point in curve.keyframe_points:
                    if abs(point.co.x - frame) < 1e-3:
                        point.interpolation = 'BEZIER'
    bpy.context.view_layer.update()
    return pb
