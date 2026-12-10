"""Client commands for Wave 51 rig_anim extension pack (Ideas 285, 288, 289)."""
import json


@command("motion-trail", help="draw a 3D motion arc curve for an object or Rig:Bone",
         arguments=[("target", dict(help="object name or Rig:Bone")),
                    ("--start", dict(type=int, default=1)),
                    ("--end", dict(type=int, default=48)),
                    ("--step", dict(type=int, default=2))])
def cmd_motion_trail(args, blender, out):
    code = (
        "ob = motion_trail({!r}, start={!r}, end={!r}, step={!r})\n"
        "result = ob.name\n"
    ).format(args.target, args.start, args.end, args.step)
    out(str(blender.run(code, kit=True)))


@command("pose-lib", help="save, apply, blend, or list named poses on an armature",
         arguments=[("rig", dict(help="armature object name")),
                    ("action", dict(choices=("save", "apply", "blend", "list"))),
                    ("--name", dict(default="default")),
                    ("--name-b", dict(default=None)),
                    ("--blend", dict(type=float, default=1.0))])
def cmd_pose_lib(args, blender, out):
    res = blender.run(
        "result = pose_library({!r}, action={!r}, name={!r}, blend={!r}, name_b={!r})".format(
            args.rig, args.action, args.name, args.blend, args.name_b
        ),
        kit=True
    )
    out(json.dumps(res))


@command("crowd-gen", help="generate a crowd of instanced agents with walk motion",
         arguments=[("agent", dict(help="source object name")),
                    ("--count", dict(type=int, default=6)),
                    ("--frames", dict(type=int, default=72)),
                    ("--spacing", dict(type=float, default=1.8))])
def cmd_crowd_gen(args, blender, out):
    res = blender.run(
        "result = crowd({!r}, count={!r}, frames={!r}, spacing={!r})".format(
            args.agent, args.count, args.frames, args.spacing
        ),
        kit=True
    )
    out(json.dumps(res))
