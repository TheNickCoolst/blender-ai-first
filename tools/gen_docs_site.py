"""Generate a searchable static HTML reference site from docstrings (Idea 309).

Indexes all kit_*.py parts, qc.py, extensions/*.blender.py, extension @command entries,
and bundled packs/*/*.blender.py modules into a single self-contained HTML file with
group filter chips, keyboard shortcuts (/ to search, Esc to clear), and expandable docs.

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


def _safe_unparse(node):
    if hasattr(ast, "unparse"):
        try:
            return ast.unparse(node)
        except Exception:
            return "..."
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Name):
        return node.id
    return "..."


def _format_sig(node):
    args = node.args
    parts = []
    pos = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
    for arg, default in zip(pos, defaults):
        item = arg.arg
        if arg.annotation is not None:
            item += ": " + _safe_unparse(arg.annotation)
        if default is not None:
            item += "=" + _safe_unparse(default)
        parts.append(item)
    if args.vararg is not None:
        parts.append("*" + args.vararg.arg)
    elif args.kwonlyargs:
        parts.append("*")
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        item = arg.arg
        if arg.annotation is not None:
            item += ": " + _safe_unparse(arg.annotation)
        if default is not None:
            item += "=" + _safe_unparse(default)
        parts.append(item)
    if args.kwarg is not None:
        parts.append("**" + args.kwarg.arg)
    ret = (" -> " + _safe_unparse(node.returns)) if node.returns is not None else ""
    return "{}({}){}".format(node.name, ", ".join(parts), ret)


def _collect_functions(path, group, source=None):
    items = []
    if not os.path.isfile(path):
        return items
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    src_label = source or os.path.basename(path)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            doc = (ast.get_docstring(node) or "").strip()
            lines = doc.splitlines() if doc else []
            first_line = lines[0].strip() if lines else ""
            items.append({
                "group": group,
                "name": node.name,
                "sig": _format_sig(node),
                "doc": first_line,
                "full_doc": doc if len(lines) > 1 else "",
                "source": src_label,
            })
    return items


def _collect_extension_commands(path):
    items = []
    if not os.path.isfile(path):
        return items
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    src_label = os.path.basename(path)
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            if not (isinstance(dec.func, ast.Name) and dec.func.id == "command"):
                continue
            if not dec.args or not isinstance(dec.args[0], ast.Constant):
                continue
            cmd_name = str(dec.args[0].value)
            help_text = ""
            for kw in dec.keywords:
                if kw.arg == "help" and isinstance(kw.value, ast.Constant):
                    help_text = str(kw.value.value)
            items.append({
                "group": "cli:ext",
                "name": cmd_name,
                "sig": "client.py " + cmd_name,
                "doc": help_text,
                "full_doc": "",
                "source": src_label,
            })
    return items


def build_html(entries):
    group_counts = {}
    for item in entries:
        grp = item["group"]
        group_counts[grp] = group_counts.get(grp, 0) + 1
    chips = ['<button class="chip active" data-g="">All ({})</button>'.format(len(entries))]
    for grp in sorted(group_counts):
        chips.append('<button class="chip" data-g="{g}">{g} ({c})</button>'.format(
            g=html.escape(grp, quote=True), c=group_counts[grp]))
    rows = []
    for item in entries:
        grp = item["group"]
        name = item["name"]
        doc_text = html.escape(item.get("doc", ""))
        full_doc = item.get("full_doc", "")
        if full_doc:
            summary_html = '<details><summary>{}</summary><pre>{}</pre></details>'.format(
                doc_text or html.escape(name), html.escape(full_doc))
        else:
            summary_html = doc_text
        source = item.get("source", "")
        src_html = '<div class="src">{}</div>'.format(html.escape(source)) if source else ""
        q = " ".join((grp, name, item.get("doc", ""), source)).lower()
        rows.append(
            '<tr id="{anchor}" data-g="{g}" data-q="{q}">'
            '<td><span class="tag">{g_txt}</span>{src}</td>'
            '<td><div class="sigrow"><a class="anchor" href="#{anchor}"><code>{sig}</code></a>'
            '<button class="copy" data-sig="{sig_attr}" title="Copy signature">Copy</button></div></td>'
            '<td>{summary}</td></tr>'.format(
                anchor=html.escape(grp.replace(":", "-") + "-" + name, quote=True),
                g=html.escape(grp, quote=True),
                g_txt=html.escape(grp),
                src=src_html,
                q=html.escape(q, quote=True),
                sig=html.escape(item["sig"]),
                sig_attr=html.escape(item["sig"], quote=True),
                summary=summary_html,
            )
        )
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>blender-ai-first API Reference</title>
<style>
:root{{--bg:#0f1115;--fg:#e6e8ec;--dim:#9ca3af;--card:#171b22;--line:#2b313d;--row:#232833;--code:#7dd3fc;--tagbg:#1f2937;--tagfg:#a5b4fc;color-scheme:dark}}
:root.light{{--bg:#f8fafc;--fg:#0f172a;--dim:#475569;--card:#ffffff;--line:#cbd5e1;--row:#e2e8f0;--code:#0369a1;--tagbg:#e0e7ff;--tagfg:#3730a3;color-scheme:light}}
body{{font-family:system-ui,-apple-system,sans-serif;max-width:1180px;margin:1.5rem auto;padding:0 1rem;background:var(--bg);color:var(--fg);line-height:1.45}}
header{{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.5rem;margin-bottom:.75rem}}
h1{{margin:0;font-size:1.5rem}}
.hright{{display:flex;align-items:center;gap:.6rem;flex-wrap:wrap}}
#meta{{color:var(--dim);font-size:.9rem}}
#theme{{border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:6px;padding:.25rem .6rem;font-size:.82rem;cursor:pointer}}
input{{width:100%;padding:.7rem 1rem;font-size:1rem;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg);margin-bottom:.75rem;box-sizing:border-box}}
.chips{{display:flex;flex-wrap:wrap;gap:.4rem;margin-bottom:1rem}}
.chip{{border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:999px;padding:.25rem .7rem;font-size:.82rem;cursor:pointer;opacity:.85}}
.chip.active{{background:#312e81;border-color:#6366f1;color:#fff;opacity:1}}
table{{width:100%;border-collapse:collapse;font-size:.9rem}}
th,td{{text-align:left;padding:.55rem .6rem;border-bottom:1px solid var(--row);vertical-align:top}}
th{{position:sticky;top:0;background:var(--bg);color:var(--dim);font-weight:600;border-bottom-color:var(--line)}}
tr.hi td{{background:rgba(99,102,241,.16)}}
.sigrow{{display:flex;align-items:flex-start;justify-content:space-between;gap:.4rem}}
.copy{{flex:none;border:1px solid var(--line);background:var(--card);color:var(--dim);border-radius:4px;padding:.1rem .4rem;font-size:.72rem;cursor:pointer;opacity:.65}}
.copy:hover{{opacity:1;color:var(--fg)}}
code{{color:var(--code);word-break:break-word}}
a.anchor{{text-decoration:none}}
a.anchor:hover code{{text-decoration:underline}}
.tag{{display:inline-block;padding:.15rem .45rem;border-radius:4px;background:var(--tagbg);color:var(--tagfg);font-size:.78rem;white-space:nowrap}}
.src{{color:var(--dim);font-size:.74rem;margin-top:.2rem}}
details summary{{cursor:pointer}}
details pre{{white-space:pre-wrap;background:var(--card);border:1px solid var(--row);padding:.6rem;border-radius:6px;margin:.4rem 0 0;font-size:.82rem;color:var(--fg)}}
</style>
</head>
<body>
<header>
  <h1>blender-ai-first Reference ({count} entries)</h1>
  <div class="hright">
    <div id="meta">Showing {count} of {count} &middot; press / to search</div>
    <button id="theme" type="button" title="Toggle light/dark theme">Theme</button>
  </div>
</header>
<input id="q" placeholder="Filter functions, commands, modules, or descriptions..." autofocus>
<div class="chips" id="chips">{chips}</div>
<table><thead><tr><th>Module</th><th>Signature</th><th>Summary</th></tr></thead>
<tbody id="rows">{rows}</tbody></table>
<script>
const q=document.getElementById('q'),meta=document.getElementById('meta'),
rows=[...document.querySelectorAll('#rows tr')],chips=[...document.querySelectorAll('.chip')],
themeBtn=document.getElementById('theme');
let group='';
try{{if(localStorage.getItem('aif_docs_theme')==='light')document.documentElement.classList.add('light');}}catch(e){{}}
themeBtn.addEventListener('click',()=>{{
  const light=document.documentElement.classList.toggle('light');
  try{{localStorage.setItem('aif_docs_theme',light?'light':'dark');}}catch(e){{}}
}});
function apply(){{
  const s=q.value.trim().toLowerCase();let shown=0;
  for(const r of rows){{
    const ok=(!group||r.dataset.g===group)&&(!s||r.dataset.q.includes(s));
    r.style.display=ok?'':'none';if(ok)shown++;
  }}
  meta.textContent='Showing '+shown+' of '+rows.length+' · press / to search';
}}
function focusHash(){{
  const id=decodeURIComponent((location.hash||'').slice(1));
  for(const r of rows)r.classList.remove('hi');
  if(!id)return;
  const target=document.getElementById(id);
  if(!target)return;
  if(target.style.display==='none'){{group='';q.value='';for(const x of chips)x.classList.toggle('active',x.dataset.g==='');apply();}}
  target.classList.add('hi');
  target.scrollIntoView({{block:'center'}});
}}
q.addEventListener('input',apply);
for(const c of chips)c.addEventListener('click',()=>{{
  group=c.dataset.g;for(const x of chips)x.classList.toggle('active',x===c);apply();
}});
document.getElementById('rows').addEventListener('click',(e)=>{{
  const btn=e.target.closest('.copy');if(!btn)return;
  const sig=btn.dataset.sig||'';
  if(navigator.clipboard)navigator.clipboard.writeText(sig).catch(()=>{{}});
  btn.textContent='Copied';setTimeout(()=>{{btn.textContent='Copy';}},1000);
}});
window.addEventListener('hashchange',focusHash);
document.addEventListener('keydown',(e)=>{{
  if(e.key==='/'&&document.activeElement!==q){{e.preventDefault();q.focus();}}
  else if(e.key==='Escape'&&document.activeElement===q){{q.value='';apply();q.blur();}}
}});
focusHash();
</script>
</body>
</html>
""".format(count=len(entries), chips="".join(chips), rows="\n".join(rows))


def gather_default_entries():
    entries = []
    kit_parts = sorted(f for f in os.listdir(ROOT) if f.startswith("kit_") and f.endswith(".py"))
    if kit_parts:
        for fname in kit_parts:
            entries.extend(_collect_functions(os.path.join(ROOT, fname), "kit", source=fname))
    else:
        entries.extend(_collect_functions(os.path.join(ROOT, "kit.py"), "kit"))
    entries.extend(_collect_functions(os.path.join(ROOT, "qc.py"), "qc"))
    ext_dir = os.path.join(ROOT, "extensions")
    if os.path.isdir(ext_dir):
        for fname in sorted(os.listdir(ext_dir)):
            if fname.startswith(("_", ".")):
                continue
            fpath = os.path.join(ext_dir, fname)
            if fname.endswith(".blender.py"):
                entries.extend(_collect_functions(fpath, "extension", source=fname))
            elif fname.endswith(".py"):
                entries.extend(_collect_extension_commands(fpath))
    packs_dir = os.path.join(ROOT, "packs")
    if os.path.isdir(packs_dir):
        for pack in sorted(os.listdir(packs_dir)):
            pdir = os.path.join(packs_dir, pack)
            if not os.path.isdir(pdir):
                continue
            for fname in sorted(os.listdir(pdir)):
                if fname.endswith(".blender.py"):
                    entries.extend(_collect_functions(
                        os.path.join(pdir, fname), "pack:" + pack, source=fname))
    return entries


def main(argv=None):
    import json
    parser = argparse.ArgumentParser(description="Generate static HTML API reference.")
    parser.add_argument("-o", "--output", default=os.path.join(ROOT, "out", "docs", "index.html"),
                        help="output HTML path")
    parser.add_argument("--json", dest="json_out", default="",
                        help="also write structured JSON index to PATH")
    args = parser.parse_args(argv)
    entries = gather_default_entries()
    page = build_html(entries)
    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(page)
    if args.json_out:
        jdir = os.path.dirname(os.path.abspath(args.json_out))
        if jdir:
            os.makedirs(jdir, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump({"count": len(entries), "entries": entries}, fh, indent=2, sort_keys=True)
    print("Generated reference ({} entries) at {}".format(len(entries), args.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
