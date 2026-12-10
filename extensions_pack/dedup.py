"""Client side of the `dedup` extension (idea #229: automatic asset deduplication)."""

REFERENCE = """\
  dedup(dry_run=False)    link identical meshes and simple PBR materials into shared datablocks
"""


@command("dedup", help="link duplicate meshes and simple materials into shared datablocks",
         arguments=[(("--dry-run",), dict(action="store_true"))],
         reference="--dry-run: report duplicates without modifying the scene")
def dedup_cmd(args, blender, out):
    data = blender.run("result = dedup(dry_run={!r})".format(args.dry_run), kit=True)
    prefix = "dry-run: " if data["dry_run"] else ""
    out("{:s}deduped {:d} meshes, {:d} materials".format(
        prefix, data["meshes_deduped"], data["materials_deduped"]))
