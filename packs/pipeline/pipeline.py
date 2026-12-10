"""Client commands for Wave 53 pipeline extension pack (Ideas 302, 303, 304, 305)."""
import json


@command("export-web", help="export web-ready .glb plus standalone HTML 3D viewer",
         arguments=[("filepath", dict(help="output .glb path")),
                    ("--no-viewer", dict(action="store_true")),
                    ("--no-draco", dict(action="store_true"))])
def cmd_export_web(args, blender, out):
    res = blender.run(
        "result = export_web({!r}, viewer_html={!r}, draco={!r})".format(
            args.filepath, not args.no_viewer, not args.no_draco
        ),
        kit=True
    )
    out(json.dumps(res))


@command("gen-lods", help="generate decimated LOD mesh copies for an object",
         arguments=[("obj", dict(help="source mesh object name")),
                    ("--levels", dict(default="1.0,0.5,0.2", help="comma-separated decimate ratios"))])
def cmd_gen_lods(args, blender, out):
    ratios = [float(x.strip()) for x in args.levels.split(",") if x.strip()]
    res = blender.run("result = generate_lods({!r}, levels={!r})".format(args.obj, ratios), kit=True)
    out(json.dumps(res))


@command("set-seed", help="set reproducible global seed for Python and Cycles",
         arguments=[("value", dict(type=int, help="integer seed"))])
def cmd_set_seed(args, blender, out):
    res = blender.run("result = seed({!r})".format(args.value), kit=True)
    out(json.dumps(res))


@command("pack-project", help="bundle .blend, textures, sounds and manifest into a portable ZIP",
         arguments=[("zip_path", dict(help="output .zip path"))])
def cmd_pack_project(args, blender, out):
    res = blender.run("result = pack_project({!r})".format(args.zip_path), kit=True)
    out(json.dumps(res))
