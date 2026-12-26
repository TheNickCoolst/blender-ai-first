"""Client commands for the archviz extension pack (Idea 217)."""

REFERENCE = """\
  window_frame(width=1.2, height=1.4, depth=0.14, frame=0.06, name="Window")   parametric window with glass pane
  door_frame(width=0.9, height=2.1, depth=0.14, open_deg=0.0, name="Door")     parametric door with frame and leaf
  baseboard(points, height=0.1, thickness=0.02, name="Baseboard")              skirting board along (x, y) wall points
  floorplan_walls(segments, height=2.7, thickness=0.18, name="Walls")          extruded wall segments from [(x1,y1,x2,y2), ...]
"""


@command("archviz-room", help="build a quick architectural room with window, door and baseboard",
         arguments=[("--width", dict(type=float, default=4.5)),
                    ("--depth", dict(type=float, default=3.8)),
                    ("--height", dict(type=float, default=2.7))])
def archviz_room(args, blender, out):
    code = (
        "w, d, h = {w!r}, {d!r}, {h!r}\n"
        "segs = [(-w/2, -d/2, w/2, -d/2), (w/2, -d/2, w/2, d/2), "
        "(w/2, d/2, -w/2, d/2), (-w/2, d/2, -w/2, -d/2)]\n"
        "floorplan_walls(segs, height=h, name='ArchWalls')\n"
        "baseboard([(-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2), (-w/2, -d/2)], name='ArchBaseboard')\n"
        "win = window_frame(name='ArchWindow')\n"
        "win.location = (0.0, d/2, 0.9)\n"
        "door = door_frame(open_deg=25.0, name='ArchDoor')\n"
        "door.location = (-w/2, 0.0, 0.0)\n"
        "door.rotation_euler = (0.0, 0.0, math.radians(90.0))\n"
        "result = 'archviz room {w:.1f}x{d:.1f}x{h:.1f}m created'\n"
    ).format(w=args.width, d=args.depth, h=args.height)
    out(str(blender.run(code, kit=True)))
