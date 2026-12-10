# Blender side of the `mem` extension (idea #227: per-object geometry & image memory profiler).


def mem_top(limit=10):
    """Report largest meshes, images and unused datablock counts in the current Blender session."""
    limit = max(1, int(limit))
    meshes = []
    total_verts = 0
    total_faces = 0
    for mesh in bpy.data.meshes:
        verts = len(mesh.vertices)
        faces = len(mesh.polygons)
        total_verts += verts
        total_faces += faces
        est_bytes = verts * 48 + faces * 32
        meshes.append(dict(name=mesh.name, verts=verts, faces=faces,
                           est_kb=round(est_bytes / 1024.0, 2), users=mesh.users))
    meshes.sort(key=lambda item: (-item["est_kb"], item["name"]))

    images = []
    for img in bpy.data.images:
        w = int(img.size[0]) if len(img.size) >= 2 else 0
        h = int(img.size[1]) if len(img.size) >= 2 else 0
        ch = int(getattr(img, "channels", 4) or 4)
        bpc = 4 if getattr(img, "is_float", False) else 1
        est_bytes = w * h * ch * bpc
        images.append(dict(name=img.name, width=w, height=h,
                           est_kb=round(est_bytes / 1024.0, 2), users=img.users))
    images.sort(key=lambda item: (-item["est_kb"], item["name"]))

    unused = dict(
        meshes=sum(1 for m in bpy.data.meshes if m.users == 0),
        materials=sum(1 for m in bpy.data.materials if m.users == 0),
        images=sum(1 for i in bpy.data.images if i.users == 0),
    )
    return dict(
        meshes=meshes[:limit],
        images=images[:limit],
        unused=unused,
        total_verts=total_verts,
        total_faces=total_faces,
    )
