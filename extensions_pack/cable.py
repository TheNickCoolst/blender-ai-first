"""Client side of the `cable` extension (idea #245: hanging cables, ropes and hoses)."""

REFERENCE = """\
  cable(start, end, sag=0.3, radius=0.02, segments=24, name="Cable", mat=None)   hanging 3D cable
"""


def _parse_endpoint(raw):
    parts = raw.split(",")
    if len(parts) == 3:
        try:
            return [float(p.strip()) for p in parts]
        except ValueError:
            pass
    return raw


@command("cable", help="create a hanging 3D cable between two points or objects",
         arguments=[("start", dict(help="x,y,z or object name")),
                    ("end", dict(help="x,y,z or object name")),
                    (("--sag",), dict(type=float, default=0.3)),
                    (("--radius",), dict(type=float, default=0.02)),
                    (("--segments",), dict(type=int, default=24)),
                    (("--name",), dict(default="Cable"))],
         reference="start/end: x,y,z coordinates or object names; --sag M: droop in meters")
def cable_cmd(args, blender, out):
    p0 = _parse_endpoint(args.start)
    p1 = _parse_endpoint(args.end)
    code = (
        "ob = cable({!r}, {!r}, sag={!r}, radius={!r}, segments={!r}, name={!r})\n"
        "result = dict(name=ob.name, length=float(ob.get('aif_cable_length', 0.0)))"
    ).format(p0, p1, args.sag, args.radius, args.segments, args.name)
    data = blender.run(code, kit=True)
    out("{:s} length={:.3f}m sag={:.3f}m radius={:.3f}m".format(
        data["name"], data["length"], args.sag, args.radius))
