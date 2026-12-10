# Blender side of the `dedup` extension (idea #229: automatic mesh & material deduplication).
import hashlib


def _mesh_signature(mesh):
    h = hashlib.sha256()
    h.update("{:d}:{:d};".format(len(mesh.vertices), len(mesh.polygons)).encode("ascii"))
    for v in mesh.vertices:
        h.update("{:.4f},{:.4f},{:.4f};".format(v.co.x, v.co.y, v.co.z).encode("ascii"))
    for p in mesh.polygons:
        h.update((",".join(str(idx) for idx in p.vertices) + ";").encode("ascii"))
    return h.hexdigest()


def _mat_signature(mat):
    if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return None
    bsdf = None
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            bsdf = node
            break
    if bsdf is None:
        return None
    # Skip materials with node links on key PBR inputs so textured shaders are never merged.
    for sock_name in ("Base Color", "Roughness", "Metallic"):
        sock = bsdf.inputs.get(sock_name)
        if sock is not None and sock.is_linked:
            return None
    bc = bsdf.inputs.get("Base Color")
    rough = bsdf.inputs.get("Roughness")
    metal = bsdf.inputs.get("Metallic")
    rgba = tuple(round(float(c), 4) for c in bc.default_value) if bc else (0.8, 0.8, 0.8, 1.0)
    r_val = round(float(rough.default_value), 4) if rough else 0.5
    m_val = round(float(metal.default_value), 4) if metal else 0.0
    return (rgba, r_val, m_val)


def dedup(dry_run=False):
    """Link geometrically identical meshes and identical simple PBR materials."""
    dry_run = bool(dry_run)
    mesh_masters = {}
    meshes_deduped = 0
    mat_masters = {}
    materials_deduped = 0

    objects = sorted((o for o in bpy.context.scene.objects if o.type == "MESH" and o.data),
                     key=lambda o: o.name)
    for obj in objects:
        mesh = obj.data
        sig = _mesh_signature(mesh)
        master = mesh_masters.get(sig)
        if master is None:
            mesh_masters[sig] = mesh
        elif master is not mesh:
            meshes_deduped += 1
            if not dry_run:
                obj.data = master

    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            sig = _mat_signature(mat)
            if sig is None:
                continue
            master = mat_masters.get(sig)
            if master is None:
                mat_masters[sig] = mat
            elif master is not mat:
                materials_deduped += 1
                if not dry_run:
                    slot.material = master

    return dict(
        meshes_deduped=meshes_deduped,
        materials_deduped=materials_deduped,
        dry_run=dry_run,
    )
