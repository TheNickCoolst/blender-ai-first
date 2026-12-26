"""Wave 46 hard-surface & mechanics extension pack (client side).

Activate via:
    BLENDER_AI_FIRST_EXTENSIONS=packs/wave46 python3 client.py ...

`command` and `clientlib` are injected by the extension loader.
"""

REFERENCE = """\
  panel_cut(ob, thickness=0.02, depth=0.01)   inset recessed panel lines on mesh faces
  greeble(ob, count=8, height=0.05, seed=1)   add surface-aligned micro-detail greebles
  array_linear(ob, count=5, offset=(1, 0, 0), scale_step=1.0, rot_step=(0, 0, 0))   linear array
  gear(teeth=16, module=0.01, thickness=0.02, bore=0.02)   parametric toothed gear with bore
  bolt(radius=0.008, length=0.06, head_height=0.008)   hex-head mechanical bolt
  spring(radius=0.04, wire_radius=0.004, turns=6, height=0.16)   3D helical coil spring
  packaging(kind="box", width=0.1, depth=0.06, height=0.18)   box/bottle/can/tube packaging
  sign(width=2.0, height=0.6, depth=0.14, color=(0.1, 0.85, 1.0))   illuminated sign box
  neon(points, radius=0.018, color=(1.0, 0.15, 0.65), strength=6.0)   emissive neon tube
  loft(profiles, closed=False, cap=True)   skin quad surface across 3D profile loops
  sweep(profile, path)   sweep a 2D profile loop along a 3D path
  retopo_quad(ob, voxel_size=0.05)   add/update Voxel Remesh modifier on a mesh
  lod(ob, ratios=(0.5, 0.25, 0.1))   create LOD chain with Decimate modifiers
  explode_lines(originals, radius=0.004)   3D leader lines for explode_view()
"""


@command("hs-gear", help="create a parametric toothed gear",
         arguments=[(("--teeth",), dict(type=int, default=16, help="number of teeth")),
                    (("--module",), dict(type=float, default=0.01, help="gear module (m)")),
                    (("--thickness",), dict(type=float, default=0.02, help="gear thickness (m)")),
                    (("--name",), dict(default="Gear", help="object name"))])
def cmd_hs_gear(args, blender, out):
    code = (
        "ob = gear(teeth={!r}, module={!r}, thickness={!r}, name={!r});"
        "result = '{{}} ({{}} verts, {{}} faces)'.format(ob.name, len(ob.data.vertices), len(ob.data.polygons))"
    ).format(args.teeth, args.module, args.thickness, args.name)
    out(blender.run(code, kit=True))


@command("hs-bolt", help="create a parametric hex-head mechanical bolt",
         arguments=[(("--radius",), dict(type=float, default=0.008, help="shaft radius (m)")),
                    (("--length",), dict(type=float, default=0.06, help="shaft length (m)")),
                    (("--name",), dict(default="Bolt", help="object name"))])
def cmd_hs_bolt(args, blender, out):
    code = (
        "ob = bolt(radius={!r}, length={!r}, name={!r});"
        "result = '{{}} ({{}} parts)'.format(ob.name, len(ob.children))"
    ).format(args.radius, args.length, args.name)
    out(blender.run(code, kit=True))


@command("hs-spring", help="create a 3D helical coil spring",
         arguments=[(("--radius",), dict(type=float, default=0.04, help="coil radius (m)")),
                    (("--turns",), dict(type=int, default=6, help="number of turns")),
                    (("--height",), dict(type=float, default=0.16, help="total height (m)")),
                    (("--name",), dict(default="Spring", help="object name"))])
def cmd_hs_spring(args, blender, out):
    code = (
        "ob = spring(radius={!r}, turns={!r}, height={!r}, name={!r});"
        "result = '{{}} ({{}} pts)'.format(ob.name, len(ob.data.splines[0].points))"
    ).format(args.radius, args.turns, args.height, args.name)
    out(blender.run(code, kit=True))


@command("hs-packaging", help="create product packaging geometry",
         arguments=[("kind", dict(choices=("box", "bottle", "can", "tube"),
                                  help="packaging type")),
                    (("--name",), dict(default="Packaging", help="object name"))])
def cmd_hs_packaging(args, blender, out):
    code = (
        "ob = packaging(kind={!r}, name={!r});"
        "result = '{{}} ({{}} verts)'.format(ob.name, len(ob.data.vertices))"
    ).format(args.kind, args.name)
    out(blender.run(code, kit=True))


@command("hs-lod", help="generate a Level-of-Detail chain for a mesh object",
         arguments=[("target", dict(help="source mesh object name")),
                    (("--ratios",), dict(default="0.5,0.25,0.1",
                                         help="comma-separated decimate ratios"))])
def cmd_hs_lod(args, blender, out):
    ratios = tuple(float(x.strip()) for x in args.ratios.split(",") if x.strip())
    code = (
        "lods = lod({!r}, ratios={!r});"
        "result = ', '.join(o.name for o in lods)"
    ).format(args.target, ratios)
    out(blender.run(code, kit=True))
