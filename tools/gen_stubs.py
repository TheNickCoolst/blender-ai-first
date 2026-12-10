"""Generate Python type stubs (.pyi) for kit.py and qc.py (Idea 219).

    python3 tools/gen_stubs.py                # writes out/kit.pyi
    python3 tools/gen_stubs.py -o kit.pyi

Zero external dependencies, Python 3.8+ compatible.
"""
import argparse
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _expr_to_str(node):
    if node is None:
        return "Any"
    if hasattr(ast, "unparse"):
        try:
            return ast.unparse(node)
        except Exception:
            return "Any"
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, (ast.List, ast.Tuple)):
        return "list" if isinstance(node, ast.List) else "tuple"
    return "..."


def _format_args(args):
    parts = []
    pos = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
    for arg, default in zip(pos, defaults):
        item = arg.arg
        if arg.annotation is not None:
            item += ": " + _expr_to_str(arg.annotation)
        if default is not None:
            item += " = ..."
        parts.append(item)
    if args.vararg is not None:
        parts.append("*" + args.vararg.arg)
    elif args.kwonlyargs:
        parts.append("*")
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        item = arg.arg
        if arg.annotation is not None:
            item += ": " + _expr_to_str(arg.annotation)
        if default is not None:
            item += " = ..."
        parts.append(item)
    if args.kwarg is not None:
        parts.append("**" + args.kwarg.arg)
    return ", ".join(parts)


def extract_stubs(paths):
    lines = [
        '"""Auto-generated type stubs for blender-ai-first helpers."""',
        "from typing import Any",
        "",
    ]
    seen = set()
    for path in paths:
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
        rel = os.path.relpath(path, ROOT)
        lines.append("# --- {} ---".format(rel))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                if node.name in seen:
                    continue
                seen.add(node.name)
                ret = _expr_to_str(node.returns) if node.returns is not None else "Any"
                sig = "def {}({}) -> {}: ...".format(node.name, _format_args(node.args), ret)
                lines.append(sig)
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate kit.pyi type stubs.")
    parser.add_argument("-o", "--output", default=os.path.join(ROOT, "out", "kit.pyi"),
                        help="output .pyi path")
    parser.add_argument("files", nargs="*", help="source files (default: kit.py, qc.py)")
    args = parser.parse_args(argv)
    sources = args.files or [os.path.join(ROOT, "kit.py"), os.path.join(ROOT, "qc.py")]
    text = extract_stubs(sources)
    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(text)
    count = sum(1 for line in text.splitlines() if line.startswith("def "))
    print("Wrote {} function stubs to {}".format(count, args.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
