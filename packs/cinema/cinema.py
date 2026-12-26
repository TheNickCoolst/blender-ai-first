"""Client commands for Wave 50 cinema extension pack (Ideas 274, 275, 276, 278)."""
import json


@command("rack-focus", help="pull camera DOF focus smoothly from target_a to target_b",
         arguments=[("target_a", dict(help="starting focus object")),
                    ("target_b", dict(help="ending focus object")),
                    ("--f1", dict(type=int, default=1)),
                    ("--f2", dict(type=int, default=36)),
                    ("--fstop", dict(type=float, default=2.0))])
def cmd_rack_focus(args, blender, out):
    res = blender.run(
        "result = rack_focus({!r}, {!r}, f1={!r}, f2={!r}, fstop={!r})".format(
            args.target_a, args.target_b, args.f1, args.f2, args.fstop
        ),
        kit=True
    )
    out(json.dumps(res))


@command("vertigo-zoom", help="Hitchcock dolly-zoom keeping target apparent size constant",
         arguments=[("target", dict(help="target object name")),
                    ("--f1", dict(type=int, default=1)),
                    ("--f2", dict(type=int, default=48)),
                    ("--start-lens", dict(type=float, default=28.0)),
                    ("--end-lens", dict(type=float, default=85.0))])
def cmd_vertigo_zoom(args, blender, out):
    res = blender.run(
        "result = vertigo_zoom({!r}, f1={!r}, f2={!r}, start_lens={!r}, end_lens={!r})".format(
            args.target, args.f1, args.f2, args.start_lens, args.end_lens
        ),
        kit=True
    )
    out(json.dumps(res))


@command("anamorphic", help="configure widescreen aspect ratio and oval bokeh",
         arguments=[("--ratio", dict(type=float, default=2.39)),
                    ("--flare-tint", dict(default="#4cc9f0"))])
def cmd_anamorphic(args, blender, out):
    res = blender.run(
        "result = anamorphic(ratio={!r}, flare_tint={!r})".format(args.ratio, args.flare_tint),
        kit=True
    )
    out(json.dumps(res))
