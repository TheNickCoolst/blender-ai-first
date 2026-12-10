"""Product photography & packaging helpers (Ideas 218, 258)."""
import bmesh

REFERENCE = """\
  studio_cyclorama(width=6.0, depth=6.0, height=3.5, radius=1.0, name="Cyclorama")   seamless studio backdrop sweep
  packaging_box(width=0.12, depth=0.08, height=0.18, bevel=0.004, name="Box")        parametric product box with beveled edges
  bottle_mesh(radius=0.04, height=0.22, neck_radius=0.015, name="Bottle")            lathe-revolved studio bottle mesh
  turntable_rig(target, frames=72, name="Turntable")                                 360-degree linear rotation parent rig
"""


def studio_cyclorama(width=6.0, depth=6.0, height=3.5, radius=1.0, segments=16, name="Cyclorama"):
    """Create a seamless studio infinity backdrop (cyclorama)."""
    r = min(radius, depth * 0.45, height * 0.45)
    profile = [(0.0, -depth * 0.5, 0.0)]
    for idx in range(segments + 1):
        ang = -math.pi * 0.5 + (math.pi * 0.5) * (idx / segments)
        y = depth * 0.5 - r + math.cos(ang) * r
        z = r + math.sin(ang) * r
        profile.append((0.0, y, z))
    profile.append((0.0, depth * 0.5, height))

    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    left = [bm.verts.new((-width * 0.5, y, z)) for _, y, z in profile]
    right = [bm.verts.new((width * 0.5, y, z)) for _, y, z in profile]
    for idx in range(len(profile) - 1):
        bm.faces.new((left[idx], right[idx], right[idx + 1], left[idx + 1]))
    for face in bm.faces:
        face.smooth = True
    bm.to_mesh(mesh)
    bm.free()

    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.92, 0.92, 0.92, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85
    ob.data.materials.append(mat)
    return ob


def packaging_box(width=0.12, depth=0.08, height=0.18, bevel=0.004, name="Box"):
    """Create a parametric product packaging box resting on Z=0."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(width, depth, height), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.0, 0.0, height * 0.5), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob


def bottle_mesh(radius=0.04, height=0.22, neck_radius=0.015, segments=32, name="Bottle"):
    """Create a lathe-revolved bottle mesh resting on Z=0."""
    profile = [
        (0.0, 0.0),
        (radius * 0.95, 0.0),
        (radius, height * 0.03),
        (radius, height * 0.62),
        (radius * 0.75, height * 0.74),
        (neck_radius, height * 0.82),
        (neck_radius, height * 0.98),
        (neck_radius * 1.12, height),
        (neck_radius * 0.82, height),
    ]
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    rings = []
    for rad, z in profile:
        if rad <= 1e-6:
            v = bm.verts.new((0.0, 0.0, z))
            rings.append([v] * segments)
        else:
            ring = []
            for s in range(segments):
                ang = 2.0 * math.pi * s / segments
                ring.append(bm.verts.new((math.cos(ang) * rad, math.sin(ang) * rad, z)))
            rings.append(ring)
    for r_idx in range(len(rings) - 1):
        r0, r1 = rings[r_idx], rings[r_idx + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            verts = [r0[s], r0[sn], r1[sn], r1[s]]
            uniq = []
            for v in verts:
                if v not in uniq:
                    uniq.append(v)
            if len(uniq) >= 3:
                try:
                    face = bm.faces.new(uniq)
                    face.smooth = True
                except ValueError:
                    pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob


def turntable_rig(target, frames=72, name="Turntable"):
    """Parent target to a 360-degree linear rotating Empty."""
    ob = bpy.data.objects.get(target) if isinstance(target, str) else target
    if ob is None:
        raise ValueError("turntable_rig: target not found")
    rig = bpy.data.objects.new(name, None)
    rig.location = ob.location.copy()
    bpy.context.collection.objects.link(rig)
    ob.parent = rig
    ob.location = (0.0, 0.0, 0.0)
    rig.rotation_euler = (0.0, 0.0, 0.0)
    rig.keyframe_insert(data_path="rotation_euler", frame=1)
    rig.rotation_euler = (0.0, 0.0, 2.0 * math.pi)
    rig.keyframe_insert(data_path="rotation_euler", frame=max(2, int(frames)))
    return rig
