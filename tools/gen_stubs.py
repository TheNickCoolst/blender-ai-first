"""Generate Python type stubs (.pyi) for kit_*.py, qc.py, and optional extensions (Idea 219).

    python3 tools/gen_stubs.py                     # writes out/kit.pyi (kit_*.py + qc.py)
    python3 tools/gen_stubs.py --extensions        # also include extensions/*.blender.py
    python3 tools/gen_stubs.py --docs -o kit.pyi   # include first-line docstrings
    python3 tools/gen_stubs.py --check -o kit.pyi  # exit 1 if existing file is stale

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


def _format_doc(node):
    doc = (ast.get_docstring(node) or "").strip()
    if not doc:
        return None
    first = " ".join(doc.splitlines()[0].split())
    first = first.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    if first.endswith('"'):
        first = first[:-1] + '\\"'
    return first


def default_sources(include_extensions=False):
    """Return ordered default source files (all kit_*.py parts, qc.py, optional extensions)."""
    sources = []
    for entry in sorted(os.listdir(ROOT)):
        if entry.startswith("kit_") and entry.endswith(".py"):
            sources.append(os.path.join(ROOT, entry))
    if not sources:
        sources.append(os.path.join(ROOT, "kit.py"))
    qc_path = os.path.join(ROOT, "qc.py")
    if os.path.isfile(qc_path):
        sources.append(qc_path)
    if include_extensions:
        ext_dir = os.path.join(ROOT, "extensions")
        if os.path.isdir(ext_dir):
            for entry in sorted(os.listdir(ext_dir)):
                if entry.endswith(".blender.py") and not entry.startswith(("_", ".")):
                    sources.append(os.path.join(ext_dir, entry))
    return sources


def extract_stubs(paths, include_docs=False):
    """Extract .pyi stub text from the given Python source files."""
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
        section = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("_") or node.name in seen:
                    continue
                seen.add(node.name)
                ret = _expr_to_str(node.returns) if node.returns is not None else "Any"
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                doc = _format_doc(node) if include_docs else None
                if doc:
                    section.append("{} {}({}) -> {}:".format(
                        prefix, node.name, _format_args(node.args), ret))
                    section.append('    """{}"""'.format(doc))
                    section.append("    ...")
                else:
                    section.append("{} {}({}) -> {}: ...".format(
                        prefix, node.name, _format_args(node.args), ret))
            elif isinstance(node, ast.ClassDef):
                if node.name.startswith("_") or node.name in seen:
                    continue
                seen.add(node.name)
                methods = [
                    m for m in node.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and (not m.name.startswith("_") or m.name == "__init__")
                ]
                doc = _format_doc(node) if include_docs else None
                if not methods and not doc:
                    section.append("class {}: ...".format(node.name))
                else:
                    section.append("class {}:".format(node.name))
                    if doc:
                        section.append('    """{}"""'.format(doc))
                    for m in methods:
                        ret = _expr_to_str(m.returns) if m.returns is not None else (
                            "None" if m.name == "__init__" else "Any")
                        section.append("    def {}({}) -> {}: ...".format(
                            m.name, _format_args(m.args), ret))
                    if not methods:
                        section.append("    ...")
        if section:
            lines.append("# --- {} ---".format(rel))
            lines.extend(section)
            lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate kit.pyi type stubs.")
    parser.add_argument("-o", "--output", default=os.path.join(ROOT, "out", "kit.pyi"),
                        help="output .pyi path")
    parser.add_argument("--extensions", action="store_true",
                        help="also include extensions/*.blender.py helpers")
    parser.add_argument("--docs", action="store_true",
                        help="include first-line docstrings in generated stubs")
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if output file is missing or differs from fresh stubs")
    parser.add_argument("files", nargs="*",
                        help="source files (default: kit_*.py, qc.py)")
    args = parser.parse_args(argv)
    sources = args.files or default_sources(include_extensions=args.extensions)
    text = extract_stubs(sources, include_docs=args.docs)
    count = sum(1 for line in text.splitlines()
                if line.startswith(("def ", "async def ", "class ")))
    if args.check:
        if not os.path.isfile(args.output):
            print("Stale stubs: {} does not exist".format(args.output), file=sys.stderr)
            return 1
        with open(args.output, encoding="utf-8") as fh:
            current = fh.read()
        if current != text:
            print("Stale stubs: {} differs from generated output ({} symbols)".format(
                args.output, count), file=sys.stderr)
            return 1
        print("Stubs up to date ({} symbols) at {}".format(count, args.output))
        return 0
    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("Wrote {} symbols to {}".format(count, args.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
