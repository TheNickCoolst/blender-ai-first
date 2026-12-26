"""Client commands for agent ergonomics (Ideas 221, 222, 223, 229)."""
import json

REFERENCE = """\
  scene_tree()                        compact ASCII hierarchy with location, bounds, and material
  inspect_object(name)                full structured profile of one object (bounds, mods, mats, anim)
  find_objects(query)                 fuzzy search by object name, material name, or collection
  scene_note(text=None, clear=False)  store or list persistent agent notes inside the .blend file
"""


@command("scene-tree", help="compact ASCII hierarchy of the current scene")
def cmd_scene_tree(args, blender, out):
    out(str(blender.run("result = scene_tree()", kit=True)))


@command("inspect-obj", help="show full profile of one Blender object",
         arguments=[("name", dict(help="object name"))])
def cmd_inspect_obj(args, blender, out):
    data = blender.run("result = inspect_object({!r})".format(args.name), kit=True)
    out(json.dumps(data, indent=2))


@command("find-obj", help="fuzzy search objects by name, type, material or collection",
         arguments=[("query", dict(nargs="+", help="search words"))])
def cmd_find_obj(args, blender, out):
    q = " ".join(args.query)
    hits = blender.run("result = find_objects({!r})".format(q), kit=True)
    out("\n".join(hits) if hits else "(no matches)")


@command("scene-note", help="add or list persistent notes stored inside the .blend scene",
         arguments=[("text", dict(nargs="*", help="note text to append")),
                    (("--clear",), dict(action="store_true"))])
def cmd_scene_note(args, blender, out):
    note_text = " ".join(args.text) if args.text else None
    notes = blender.run(
        "result = scene_note({!r}, clear={!r})".format(note_text, bool(args.clear)),
        kit=True
    )
    out("\n".join("{}. {}".format(i + 1, n) for i, n in enumerate(notes)) if notes else "(no notes)")
