"""Client side of the `lod` extension (idea #247: automatic LOD chains)."""

REFERENCE = """\
  lod(name, levels=3, ratio=0.5)   create NAME_LOD0..N-1 progressive decimated mesh copies
"""


@command("lod", help="generate LOD0..LODN-1 mesh copies with progressive decimation",
         arguments=[("name", dict(help="source mesh object name")),
                    (("--levels",), dict(type=int, default=3)),
                    (("--ratio",), dict(type=float, default=0.5))],
         reference="--levels N: number of LODs (default 3); --ratio R: factor per level (0.5)")
def lod_cmd(args, blender, out):
    rows = blender.run(
        "result = lod({!r}, levels={!r}, ratio={!r})".format(args.name, args.levels, args.ratio),
        kit=True,
    )
    for row in rows:
        out("{:s}: ratio={:.2f} faces={:d}".format(row["name"], row["ratio"], row["faces"]))
