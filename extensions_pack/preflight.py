"""Client side of the `preflight` extension (idea #223: AST pre-flight validator)."""
import ast
import os

REFERENCE = """\
  preflight -c CODE       AST-check Python code offline before sending it to Blender
"""


def _check_source(source):
    errors = []
    warnings = []
    try:
        tree = ast.parse(source)
    except SyntaxError as ex:
        line = ex.lineno or 1
        errors.append("E syntax line {:d}: {:s}".format(line, ex.msg))
        return errors, warnings, 0

    for node in ast.walk(tree):
        if isinstance(node, ast.While):
            if isinstance(node.test, ast.Constant) and node.test.value is True:
                has_exit = any(isinstance(sub, (ast.Break, ast.Return, ast.Raise))
                               for sub in ast.walk(node))
                if not has_exit:
                    warnings.append("W infinite-loop line {:d}: while True without break".format(
                        node.lineno))
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in ("eval", "exec"):
                warnings.append("W unsafe-call line {:d}: avoid {:s}()".format(
                    node.lineno, fn.id))
            elif isinstance(fn, ast.Attribute):
                chain = []
                cur = fn
                while isinstance(cur, ast.Attribute):
                    chain.append(cur.attr)
                    cur = cur.value
                if isinstance(cur, ast.Name):
                    chain.append(cur.id)
                dotted = ".".join(reversed(chain))
                if dotted.startswith("subprocess.") or dotted == "os.system":
                    warnings.append("W unsafe-call line {:d}: {:s}".format(node.lineno, dotted))
                elif dotted.startswith("bpy.ops."):
                    warnings.append(
                        "W raw-ops line {:d}: {:s} (prefer kit op() for safety)".format(
                            node.lineno, dotted))
    return errors, warnings, len(tree.body)


@command("preflight", help="AST pre-flight check for Python code before sending to Blender",
         blender=False,
         arguments=[("file", dict(nargs="?", default="")),
                    (("-c", "--code"), dict(dest="code", default="")),
                    (("--strict",), dict(action="store_true"))],
         reference="-c CODE: check inline code; FILE: check a .py file; --strict: fail on warnings")
def preflight_cmd(args, blender, out):
    if args.code:
        source = args.code
    elif args.file:
        if not os.path.isfile(args.file):
            out("preflight: file not found: {:s}".format(args.file))
            return 2
        with open(args.file, encoding="utf-8") as fh:
            source = fh.read()
    else:
        out("preflight: pass -c CODE or a FILE")
        return 2

    errors, warnings, count = _check_source(source)
    for line in errors + warnings:
        out(line)
    if errors or (args.strict and warnings):
        return 1
    if not warnings:
        out("ok ({:d} statements)".format(count))
    return 0
