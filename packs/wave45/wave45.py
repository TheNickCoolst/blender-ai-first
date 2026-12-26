"""Wave 45 architecture extension pack (client side).

Activate via:
    BLENDER_AI_FIRST_EXTENSIONS=packs/wave45 python3 client.py ...

`command` and `clientlib` are injected by the extension loader.
"""

REFERENCE = """\
  floorplan(rooms, wall_height=2.8, wall_thick=0.15, name="Floorplan")   multi-room walls & floors
  roof(width=6.0, depth=4.0, height=1.8, style="gable", overhang=0.3)   gable/hip/shed/flat roof
  window(width=1.2, height=1.4, depth=0.18, panes=(2, 2))   window frame, sill, mullions & glass
  door(width=0.95, height=2.1, depth=0.16, open=0.0)   framed hinged door with handle
  building(width=10.0, depth=8.0, floors=4, lit_ratio=0.35, seed=1)   parametric building facade
  road(points, width=6.0, sidewalk=1.5, curb_height=0.15)   road with curbs, sidewalks & markings
  intersection(center=(0, 0, 0), width=6.0, arms=4)   3- or 4-way street intersection + crosswalks
  bridge(a=(0, 0, 0), b=(12, 0, 0), width=4.0, style="arch")   arch/beam/suspension bridge
  city_block(width=40.0, depth=30.0, count=6, seed=7)   urban block of buildings & street lamps
  interior_dress(room_type="office", width=5.0, depth=4.0)   auto-furnish office/living/kitchen/bedroom
  curtain(width=1.8, height=2.4, folds=10, depth=0.12)   pleated curtain mesh with rod
  rug(width=2.4, depth=1.6, thickness=0.02)   bordered floor rug
  wire(points, sag=0.2, radius=0.01, segments_per_span=12)   multi-anchor sagging 3D wire
"""


@command("arch-building", help="generate a parametric multi-story building",
         arguments=[(("--width",), dict(type=float, default=10.0, help="building width (m)")),
                    (("--depth",), dict(type=float, default=8.0, help="building depth (m)")),
                    (("--floors",), dict(type=int, default=4, help="number of floors")),
                    (("--seed",), dict(type=int, default=1, help="random seed for lit windows")),
                    (("--name",), dict(default="Building", help="root object name"))])
def cmd_arch_building(args, blender, out):
    code = (
        "ob = building(width={!r}, depth={!r}, floors={!r}, seed={!r}, name={!r});"
        "result = '{{}} ({{}} parts)'.format(ob.name, len(ob.children))"
    ).format(args.width, args.depth, args.floors, args.seed, args.name)
    out(blender.run(code, kit=True))


@command("arch-city", help="generate a background city block with buildings and lamps",
         arguments=[(("--width",), dict(type=float, default=40.0, help="block width (m)")),
                    (("--depth",), dict(type=float, default=30.0, help="block depth (m)")),
                    (("--count",), dict(type=int, default=6, help="number of buildings")),
                    (("--seed",), dict(type=int, default=7, help="random seed")),
                    (("--name",), dict(default="CityBlock", help="root object name"))])
def cmd_arch_city(args, blender, out):
    code = (
        "ob = city_block(width={!r}, depth={!r}, count={!r}, seed={!r}, name={!r});"
        "result = '{{}} ({{}} children)'.format(ob.name, len(ob.children))"
    ).format(args.width, args.depth, args.count, args.seed, args.name)
    out(blender.run(code, kit=True))


@command("arch-room-dress", help="auto-furnish a room footprint by type",
         arguments=[("room_type", dict(choices=("office", "living", "kitchen", "bedroom"),
                                       help="room type")),
                    (("--width",), dict(type=float, default=5.0, help="room width (m)")),
                    (("--depth",), dict(type=float, default=4.0, help="room depth (m)")),
                    (("--name",), dict(default="Interior", help="root object name"))])
def cmd_arch_room_dress(args, blender, out):
    code = (
        "ob = interior_dress(room_type={!r}, width={!r}, depth={!r}, name={!r});"
        "result = '{{}} ({{}} items)'.format(ob.name, len(ob.children))"
    ).format(args.room_type, args.width, args.depth, args.name)
    out(blender.run(code, kit=True))
