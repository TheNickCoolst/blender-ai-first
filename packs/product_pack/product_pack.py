"""Client command for the product_pack extension (Idea 218)."""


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
