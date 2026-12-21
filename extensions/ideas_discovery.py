"""Ideas 311 to 320: discovery and inspection commands (wave 54).

Client side of extensions/wave54.blender.py.
"""

REFERENCE = """\
census [--type TYPE]   idea 312: objects by type with triangles, materials in use and unused data
"""


@command("census", help="objects by type, triangles, materials and unused data (idea 312)",
         arguments=[(("--type",), dict(default=None, metavar="TYPE"))])
def census_command(args, blender, out):
    value = blender.run("result = census({!r})".format(args.type), kit=True)
    for kind in sorted(value["types"]):
        row = value["types"][kind]
        out("{:<8s} {:>4d} objects {:>8d} triangles".format(kind, row["objects"],
                                                           row["triangles"]))
    out("{:d} objects, {:d} triangles, {:d} materials".format(
        value["objects"], value["triangles"], len(value["materials"])))
    for pool in sorted(value["unused"]):
        out("unused {:s}: {:s}".format(pool, ", ".join(value["unused"][pool])))
    return 0
