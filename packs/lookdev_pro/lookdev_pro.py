"""Client commands for Wave 49 lookdev_pro extension pack (Ideas 264, 266, 270)."""
import json


@command("sky-preset", help="apply a world and sun lighting mood preset",
         arguments=[("mood", dict(choices=("golden", "blue_hour", "overcast", "studio_soft", "night_moon"))),
                    ("--strength", dict(type=float, default=1.0))])
def cmd_sky_preset(args, blender, out):
    res = blender.run(
        "result = sky_preset({!r}, strength={!r})".format(args.mood, args.strength),
        kit=True
    )
    out(json.dumps(res))


@command("ies-light", help="create an IES-profiled spot light with Kelvin color temperature",
         arguments=[("profile", dict(nargs="?", default="spot",
                                     choices=("spot", "narrow", "wallwasher", "streetlight"))),
                    ("--kelvin", dict(type=float, default=4500.0)),
                    ("--power", dict(type=float, default=500.0)),
                    ("--name", dict(default="IESLight"))])
def cmd_ies_light(args, blender, out):
    code = (
        "ob = ies_light(profile={!r}, kelvin={!r}, power={!r}, name={!r})\n"
        "result = ob.name\n"
    ).format(args.profile, args.kelvin, args.power, args.name)
    out(str(blender.run(code, kit=True)))


@command("color-harmony", help="generate a harmonic hex color palette and optionally apply it",
         arguments=[("base_hex", dict(help="base hex color like #3a86ff")),
                    ("--scheme", dict(default="triadic",
                                      choices=("triadic", "complementary", "analogous",
                                               "split_complementary", "monochromatic"))),
                    ("--apply-to", dict(default=None, help="collection or object name"))])
def cmd_color_harmony(args, blender, out):
    res = blender.run(
        "result = color_harmony({!r}, scheme={!r}, apply_to={!r})".format(
            args.base_hex, args.scheme, args.apply_to
        ),
        kit=True
    )
    out(json.dumps(res))
