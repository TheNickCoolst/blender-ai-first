"""Client side of the `shader` extension (idea #274: special procedural shader presets)."""

REFERENCE = """\
  neon(name="Neon", color="#00f0ff", strength=12.0, obj=None)        bright emissive neon shader
  hologram(name="Hologram", color="#00e5ff", strength=4.0, obj=None) translucent hologram shader
  x_ray(name="XRay", color="#40a0ff", opacity=0.25, obj=None)        edge-glow X-ray shader
"""


@command("shader", help="create a procedural preset shader (neon, hologram, xray)",
         arguments=[("preset", dict(choices=("neon", "hologram", "xray"))),
                    ("name", dict(nargs="?", default="")),
                    (("--color",), dict(default="#00f0ff")),
                    (("--strength",), dict(type=float, default=6.0)),
                    (("--obj",), dict(default=None))],
         reference="presets: neon, hologram, xray; --obj NAME assigns it directly")
def shader_cmd(args, blender, out):
    fn = "x_ray" if args.preset == "xray" else args.preset
    mat_name = args.name or args.preset.capitalize()
    code = (
        "m = {:s}(name={!r}, color={!r}, strength={!r}, obj={!r})\n"
        "result = dict(name=m.name, nodes=len(m.node_tree.nodes))"
    ).format(fn, mat_name, args.color, args.strength, args.obj)
    data = blender.run(code, kit=True)
    suffix = " -> {:s}".format(args.obj) if args.obj else ""
    out("{:s} ({:s}, {:d} nodes){:s}".format(data["name"], args.preset, data["nodes"], suffix))
