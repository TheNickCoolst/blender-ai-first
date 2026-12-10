# Blender side of the `lod` extension (idea #247: automatic LOD mesh chains).


def lod(name, levels=3, ratio=0.5):
    """Generate NAME_LOD0..NAME_LOD{N-1} copies with progressive Decimate modifiers."""
    src = bpy.data.objects.get(name)
    if src is None or src.type != "MESH":
        raise ValueError("lod: no mesh object {!r}".format(name))
    levels = max(1, int(levels))
    ratio = float(ratio)
    if not (0.05 <= ratio < 1.0):
        raise ValueError("lod: ratio must be between 0.05 and 1.0")

    created = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for i in range(levels):
        lod_name = "{:s}_LOD{:d}".format(src.name, i)
        existing = bpy.data.objects.get(lod_name)
        if existing is not None:
            bpy.data.objects.remove(existing, do_unlink=True)
        ob = src.copy()
        ob.data = src.data.copy()
        ob.name = lod_name
        bpy.context.collection.objects.link(ob)

        level_ratio = 1.0 if i == 0 else max(0.05, round(ratio ** i, 4))
        if i > 0:
            mod = ob.modifiers.new(name="AIF_LOD", type="DECIMATE")
            mod.ratio = level_ratio

        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_ob = ob.evaluated_get(depsgraph)
        mesh = eval_ob.to_mesh()
        faces = len(mesh.polygons)
        eval_ob.to_mesh_clear()
        created.append(dict(name=ob.name, level=i, ratio=level_ratio, faces=faces))
    return created
