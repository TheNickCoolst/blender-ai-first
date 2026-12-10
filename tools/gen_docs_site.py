"""Generate a searchable static HTML reference site from docstrings (Idea 309).

    python3 tools/gen_docs_site.py                    # writes out/docs/index.html
    python3 tools/gen_docs_site.py -o out/ref.html

Zero external dependencies, Python 3.8+ compatible.
"""
import argparse
import ast
import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _collect_functions(path, group):
    items = []
    if not os.path.isfile(path):
        return items
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            arg_names = [a.arg for a in node.args.args]
            if node.args.vararg:
                arg_names.append("*" + node.args.vararg.arg)
            if node.args.kwarg:
                arg_names.append("**" + node.args.kwarg.arg)
            doc = ast.get_docstring(node) or ""
            first_line = doc.strip().splitlines()[0] if doc.strip() else ""
            items.append({
                "group": group,
                "name": node.name,
                "sig": "{}({})".format(node.name, ", ".join(arg_names)),
                "doc": first_line,
            })
    return items


def build_html(entries):
    rows = []
    for item in entries:
        rows.append(
            '<tr data-q="{q}"><td><span class="tag">{group}</span></td>'
            '<td><code>{sig}</code></td><td>{doc}</td></tr>'.format(
                q=html.escape((item["group"] + " " + item["name"] + " " + item["doc"]).lower()),
                group=html.escape(item["group"]),
                sig=html.escape(item["sig"]),
                doc=html.escape(item["doc"]),
            )
        )
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>blender-ai-first API Reference</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1080px;margin:2rem auto;padding:0 1rem;background:#0f1115;color:#e6e8ec}}
input{{width:100%;padding:.7rem 1rem;font-size:1rem;border-radius:8px;border:1px solid #2b313d;background:#171b22;color:#fff;margin-bottom:1rem;box-sizing:border-box}}
table{{width:100%;border-collapse:collapse;font-size:.92rem}}
th,td{{text-align:left;padding:.5rem .6rem;border-bottom:1px solid #232833;vertical-align:top}}
code{{color:#7dd3fc}}
.tag{{display:inline-block;padding:.15rem .45rem;border-radius:4px;background:#1f2937;color:#a5b4fc;font-size:.78rem}}
</style>
</head>
<body>
<h1>blender-ai-first Reference ({count} helpers)</h1>
<input id="q" placeholder="Filter functions, packs, or descriptions..." autofocus>
<table><thead><tr><th>Module</th><th>Signature</th><th>Summary</th></tr></thead>
<tbody id="rows">{rows}</tbody></table>
<script>
const q=document.getElementById('q'),rows=[...document.querySelectorAll('#rows tr')];
q.addEventListener('input',()=>{{const s=q.value.trim().toLowerCase();for(const r of rows)r.style.display=!s||r.dataset.q.includes(s)?'':'none';}});
</script>
</body>
</html>
""".format(count=len(entries), rows="\n".join(rows))


def gather_default_entries():
    entries = []
    entries.extend(_collect_functions(os.path.join(ROOT, "kit.py"), "kit"))
    entries.extend(_collect_functions(os.path.join(ROOT, "qc.py"), "qc"))
    packs_dir = os.path.join(ROOT, "packs")
    if os.path.isdir(packs_dir):
        for pack in sorted(os.listdir(packs_dir)):
            pdir = os.path.join(packs_dir, pack)
            if not os.path.isdir(pdir):
                continue
            for fname in sorted(os.listdir(pdir)):
                if fname.endswith(".blender.py"):
                    entries.extend(_collect_functions(os.path.join(pdir, fname), "pack:" + pack))
    return entries


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate static HTML API reference.")
    parser.add_argument("-o", "--output", default=os.path.join(ROOT, "out", "docs", "index.html"),
                        help="output HTML path")
    args = parser.parse_args(argv)
    entries = gather_default_entries()
    page = build_html(entries)
    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("Generated reference ({} helpers) at {}".format(len(entries), args.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
