"""An example extension: the command `hello` and the helper hello_text() of hello.blender.py.

Copy both files to extensions/ (or point BLENDER_AI_FIRST_EXTENSIONS at this folder) and
`python3 client.py hello` greets you from Blender. tests/test_extensions.py runs it.
`command` and `clientlib` are given to every extension: no import needed.
"""

# Lines for `help`, as in kit.py's REFERENCE: two spaces, the name, three spaces, what it does.
REFERENCE = """\
  hello_text(who="you")   a greeting with the version of this Blender
"""


@command("hello", help="a greeting from Blender",
         arguments=[("who", dict(nargs="?", default="you")),
                    (("--loud",), dict(action="store_true"))],
         reference="--loud: in capitals")
def hello(args, blender, out):
    text = blender.run("result = hello_text({!r})".format(args.who), kit=True)
    out(text.upper() if args.loud else text)


@command("hello-here", help="a greeting from this machine, no Blender needed", blender=False)
def hello_here(args, blender, out):
    import platform
    out("hello from {:s}, Python {:s}".format(platform.system(), platform.python_version()))
