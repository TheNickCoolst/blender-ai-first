# Extensions: new commands and helpers

A new command for `python3 client.py`, or a new helper for `run`, needs no edit of
`clientlib.py` or `kit.py`. It is a file in `extensions/`:

| File | Runs | Adds |
|---|---|---|
| `extensions/NAME.py` | in `client.py`, at every command | commands: `python3 client.py NAME ...` |
| `extensions/NAME.blender.py` | in Blender, after `kit.py` and `qc.py`, in their namespace | helpers: its public functions, in `run` like `add()` |

More folders: `BLENDER_AI_FIRST_EXTENSIONS=/path/one:/path/two` (`;` on Windows). A name found
twice counts once, the first: `extensions/` before the folders of the variable. Files whose
name starts with `_` are not loaded (a place for code the extensions share).

The working example is [docs/extensions/](extensions/): `hello.py` and `hello.blender.py`.
This repository itself also ships extensions: `extensions/ideas_*.py` (commands) and
`extensions/wave44.blender.py` to `wave53.blender.py` (helpers); every idea of 211 to 310 is
listed with its helper or command and its limits in [ideas-211-310.md](ideas-211-310.md).
Try it without copying:

```sh
BLENDER_AI_FIRST_EXTENSIONS=docs/extensions python3 client.py help hello
BLENDER_AI_FIRST_EXTENSIONS=docs/extensions python3 client.py start
BLENDER_AI_FIRST_EXTENSIONS=docs/extensions python3 client.py hello Nick --loud
```

## A command (client side)

`command` and `clientlib` are given to the file, no import needed:

```python
@command("hello", help="a greeting from Blender",
         arguments=[("who", dict(nargs="?", default="you")),
                    (("--loud",), dict(action="store_true"))],
         reference="--loud: in capitals")
def hello(args, blender, out):
    text = blender.run("result = hello_text({!r})".format(args.who), kit=True)
    out(text.upper() if args.loud else text)
```

- `arguments`: `(flags, options)` pairs, as `argparse`'s `add_argument(*flags, **options)`.
  Mistakes in them cost the agent one line and exit 2, as for every command.
- The function gets the parsed `args`, the `blender` (a `clientlib.Blender`: `blender.run(code,
  kit=True)` runs code with all helpers and returns `result`) and `out(text)` (stdout;
  `out(text, sys.stderr)` for notes; `out.picture(path, size)` for a picture it wrote).
- It returns nothing (exit 0), an exit code, or `(exit code, characters read from a file)`.
- `blender=False`: it runs without a Blender, `blender` is then `None`.
- Useful in `clientlib`: `target(path)` (absolute path, its folder made), `no_folder(path,
  out)`, `BlenderError`.
- `do "hello; look out/a.jpg"` runs it like any command; `stats` counts it.

## A helper (Blender side)

```python
def hello_text(who="you"):
    """The greeting of the command hello."""
    return "hello {:s}, from Blender {:s}".format(who, bpy.app.version_string)
```

It runs where kit.py runs: `bpy`, `math`, `Vector` and every helper (`add`, `pbr`, `_aif`,
...; the kit itself is split into `kit_00_reference.py` to `kit_95_api.py`, loaded as one
namespace) are there. Names starting with `_` stay private, the rest the agent can call in `run`. An
error in it names its file and line, as for kit.py: `line 8 of extensions/hello.blender.py`.
The compiled kit is cached by the text of all files: a change in an extension is picked up at
the next command.

## Help

Every command of an extension gets an entry in `help` (the topic `extensions`), made from its
arguments and `help=`; `reference=` adds lines below it. Document helpers in the client file
`NAME.py` using kit.py's `REFERENCE` format. A helper-only extension can put just this block
in `NAME.py`:

```python
REFERENCE = """\
  hello_text(who="you")   a greeting with the version of this Blender
"""
```

Without extensions `help` is exactly as before: they cost the agent no tokens until there
are some.

Commands can be installed from a git repository: `client.py ext install URL` copies the
top-level `.py` files into `<session>/extensions`, and the client loads that folder too
(`clientlib.extension_dirs()`); `ext list` and `ext remove NAME` show and remove them.

## What goes wrong

- A file that raises while it loads: left out, one line on stderr
  (`extension broken not loaded: RuntimeError: ...`), the tool and the other extensions go on.
- A command name that is built in (`look`) or taken by another extension: left out, a line.
- Command names: `a-z 0-9 -`.

## From extension to built-in

An extension that proves itself can move into the tool: the command into `clientlib.py`
(`build_parser` and `command()`), the helper into `kit.py`, its entry into kit.py's
`REFERENCE` under the topic it belongs to, a test into `tests/` (see `tests/test_extensions.py`
for one that starts a Blender). The test of the command or helper checks that the entry matches the
code.
