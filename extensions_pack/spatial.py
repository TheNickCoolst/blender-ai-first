"""Client side of the `spatial` extension (idea #231: semantic spatial scene queries)."""

REFERENCE = """\
  spatial(name=None, near=None)   world-space positions and relations (left_of, above, touching, ...)
"""


@command("spatial", help="query spatial relations between scene meshes",
         arguments=[("name", dict(nargs="?", default=None)),
                    (("--near",), dict(type=float, default=None))],
         reference="--near M: only neighbors within M meters")
def spatial_cmd(args, blender, out):
    data = blender.run("result = spatial({!r}, near={!r})".format(args.name, args.near), kit=True)
    if args.name is not None:
        out("{:s} center={} size={}".format(data["name"], data["center"], data["size"]))
        if not data["neighbors"]:
            out("  no neighbors")
            return
        for nb in data["neighbors"]:
            rels = ", ".join(nb["relations"]) if nb["relations"] else "near"
            out("  {:s}: {:s} ({:.3f}m)".format(nb["name"], rels, nb["distance"]))
        return
    if not data["objects"]:
        out("no visible meshes")
        return
    for item in data["objects"]:
        tail = ""
        if item["nearest"] is not None:
            tail = " nearest={:s} ({:.3f}m)".format(item["nearest"], item["nearest_distance"])
        out("{:s} center={} size={}{:s}".format(
            item["name"], item["center"], item["size"], tail))
