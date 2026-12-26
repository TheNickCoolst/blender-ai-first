"""Client side of the `note` extension (idea #237: semantic scene memory)."""

REFERENCE = """\
  note(key, text=None)    read or store a design note inside the scene (.blend/checkpoint)
  notes(clear=False)      list all scene design notes (or clear them)
  unnote(key)             remove one scene design note by key
"""


@command("note", help="store or read design notes inside the scene",
         arguments=[("key", dict(nargs="?", default="")),
                    ("text", dict(nargs="*")),
                    (("--delete",), dict(action="store_true")),
                    (("--clear",), dict(action="store_true"))],
         reference="--delete KEY: remove one note; --clear: remove all notes")
def note_cmd(args, blender, out):
    if args.clear:
        blender.run("result = notes(clear=True)", kit=True)
        out("notes cleared")
        return
    if args.delete:
        if not args.key:
            out("note --delete needs a key")
            return 2
        removed = blender.run("result = unnote({!r})".format(args.key), kit=True)
        out("deleted {:s}".format(args.key) if removed else "no note {:s}".format(args.key))
        return
    if not args.key:
        data = blender.run("result = notes()", kit=True)
        if not data:
            out("no notes")
            return
        for k in sorted(data):
            out("{:s}: {:s}".format(k, data[k]))
        return
    if not args.text:
        val = blender.run("result = note({!r})".format(args.key), kit=True)
        out("{:s}: {:s}".format(args.key, val) if val else "no note {:s}".format(args.key))
        return
    joined = " ".join(args.text)
    saved = blender.run("result = note({!r}, {!r})".format(args.key, joined), kit=True)
    out("{:s}: {:s}".format(args.key, saved))
