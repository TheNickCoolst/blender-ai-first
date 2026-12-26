"""Client command for the product_pack extension (Idea 218)."""

REFERENCE = """\
  studio_cyclorama(width=6.0, depth=6.0, height=3.5, radius=1.0, name="Cyclorama")   seamless studio backdrop sweep
  packaging_box(width=0.12, depth=0.08, height=0.18, bevel=0.004, name="Box")        parametric product box with beveled edges
  bottle_mesh(radius=0.04, height=0.22, neck_radius=0.015, name="Bottle")            lathe-revolved studio bottle mesh
  turntable_rig(target, frames=72, name="Turntable")                                 360-degree linear rotation parent rig
"""


@command("product-stage", help="create a studio cyclorama with a product bottle or box on a turntable",
         arguments=[("--kind", dict(choices=("bottle", "box"), default="bottle")),
                    ("--frames", dict(type=int, default=72))])
def product_stage(args, blender, out):
    code = (
        "studio_cyclorama(name='StudioCyclorama')\n"
        "item = bottle_mesh(name='HeroProduct') if {kind!r} == 'bottle' else packaging_box(name='HeroProduct')\n"
        "turntable_rig(item, frames={frames!r}, name='HeroTurntable')\n"
        "result = 'product stage ({kind}) ready ({frames} frames)'\n"
    ).format(kind=args.kind, frames=args.frames)
    out(str(blender.run(code, kit=True)))
