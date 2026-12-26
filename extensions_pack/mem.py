"""Client side of the `mem` extension (idea #227: geometry & image memory profiler)."""

REFERENCE = """\
  mem_top(limit=10)       report largest meshes, images and unused datablocks
"""


@command("mem", help="show top meshes, images and unused datablocks",
         arguments=[(("--top",), dict(type=int, default=10))],
         reference="--top N: show N largest entries (default 10)")
def mem_cmd(args, blender, out):
    data = blender.run("result = mem_top({!r})".format(args.top), kit=True)
    out("totals: {:d} verts, {:d} faces".format(data["total_verts"], data["total_faces"]))
    if data["meshes"]:
        out("meshes:")
        for m in data["meshes"]:
            out("  {:s}: {:d}v {:d}f (~{:.1f} KB, users={:d})".format(
                m["name"], m["verts"], m["faces"], m["est_kb"], m["users"]))
    if data["images"]:
        out("images:")
        for img in data["images"]:
            out("  {:s}: {:d}x{:d} (~{:.1f} KB, users={:d})".format(
                img["name"], img["width"], img["height"], img["est_kb"], img["users"]))
    u = data["unused"]
    out("unused: meshes={:d}, materials={:d}, images={:d}".format(
        u["meshes"], u["materials"], u["images"]))
