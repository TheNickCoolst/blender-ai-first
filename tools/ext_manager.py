"""Manage blender-ai-first extensions (list, install, enable, disable, remove, new).

    python3 tools/ext_manager.py list
    python3 tools/ext_manager.py install archviz
    python3 tools/ext_manager.py disable archviz
    python3 tools/ext_manager.py enable archviz
    python3 tools/ext_manager.py remove archviz
    python3 tools/ext_manager.py new my_tool

Zero external dependencies, Python 3.8+ compatible.
Disabled extensions are prefixed with `_disabled_` so client.py ignores them.
"""
import argparse
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_EXT_DIR = os.path.join(ROOT, "extensions")
DEFAULT_PACKS_DIR = os.path.join(ROOT, "packs")
DISABLED_PREFIX = "_disabled_"
NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")


def parse_manifest(path):
    """Minimal key = "value" parser for extension.toml (Python 3.8+ safe)."""
    data = {}
    if not os.path.isfile(path):
        return data
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("["):
                continue
            if "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            data[key] = val
    return data


def _core_public_names():
    names = set()
    candidates = [os.path.join(ROOT, f) for f in sorted(os.listdir(ROOT))
                  if (f.startswith("kit_") and f.endswith(".py")) or f == "qc.py"]
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=path)
        except (OSError, SyntaxError):
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not node.name.startswith("_"):
                    names.add(node.name)
    return names


def _check_extension_dir_files(src_dir, copied, ext_dir):
    """Check copied .py files for syntax errors and warn about core name clashes."""
    errors = []
    warnings = []
    core = _core_public_names()
    existing_cmds = set()
    if os.path.isdir(ext_dir):
        for entry in sorted(os.listdir(ext_dir)):
            if entry in copied or not entry.endswith(".py") or entry.endswith(".blender.py"):
                continue
            if entry.startswith(("_", ".")):
                continue
            try:
                text = open(os.path.join(ext_dir, entry), encoding="utf-8").read()
            except OSError:
                continue
            for m in re.finditer(r'command\(\s*["\']([^"\']+)["\']', text):
                existing_cmds.add(m.group(1))
    for entry in copied:
        full = os.path.join(src_dir, entry)
        try:
            with open(full, encoding="utf-8") as fh:
                source = fh.read()
            tree = ast.parse(source, filename=entry)
        except SyntaxError as ex:
            errors.append("{}:{}: {}".format(entry, ex.lineno, ex.msg))
            continue
        if entry.endswith(".blender.py"):
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if node.name in core:
                        warnings.append("{} defines '{}' which clashes with core kit/qc".format(
                            entry, node.name))
        else:
            for m in re.finditer(r'command\(\s*["\']([^"\']+)["\']', source):
                if m.group(1) in existing_cmds:
                    warnings.append("{} registers command '{}' which already exists".format(
                        entry, m.group(1)))
    return errors, warnings


def _extension_names(ext_dir):
    """Return {name: {'enabled': bool, 'files': [str]}} for installed extensions."""
    found = {}
    if not os.path.isdir(ext_dir):
        return found
    for entry in sorted(os.listdir(ext_dir)):
        if not entry.endswith(".py"):
            continue
        disabled = entry.startswith(DISABLED_PREFIX)
        clean = entry[len(DISABLED_PREFIX):] if disabled else entry
        if clean.startswith("_"):
            continue
        base = clean[:-len(".blender.py")] if clean.endswith(".blender.py") else clean[:-3]
        item = found.setdefault(base, {"enabled": not disabled, "files": []})
        if disabled:
            item["enabled"] = False
        item["files"].append(entry)
    return found


def cmd_list(args):
    installed = _extension_names(args.ext_dir)
    print("Installed extensions ({}):".format(args.ext_dir))
    if not installed:
        print("  (none)")
    for name, info in sorted(installed.items()):
        state = "enabled" if info["enabled"] else "disabled"
        manifest = parse_manifest(os.path.join(args.ext_dir, name + ".toml"))
        desc = manifest.get("description", "")
        suffix = " - " + desc if desc else ""
        print("  {} [{}] ({}){}".format(name, state, ", ".join(info["files"]), suffix))

    if os.path.isdir(args.packs_dir):
        packs = sorted(
            d for d in os.listdir(args.packs_dir)
            if os.path.isdir(os.path.join(args.packs_dir, d)) and not d.startswith("_")
        )
        if packs:
            print("\nAvailable bundled packs ({}):".format(args.packs_dir))
            for pack in packs:
                manifest = parse_manifest(os.path.join(args.packs_dir, pack, "extension.toml"))
                ver = manifest.get("version", "0.1.0")
                desc = manifest.get("description", "")
                print("  {} v{}{}".format(pack, ver, (" - " + desc) if desc else ""))
    return 0


def _copy_extension_dir(src_dir, ext_dir):
    entries = [e for e in sorted(os.listdir(src_dir))
               if os.path.isfile(os.path.join(src_dir, e)) and e.endswith(".py")
               and not e.startswith((".", "_"))]
    if not entries:
        return [], [], []
    errors, warnings = _check_extension_dir_files(src_dir, entries, ext_dir)
    if errors:
        return [], errors, warnings
    os.makedirs(ext_dir, exist_ok=True)
    manifest_src = os.path.join(src_dir, "extension.toml")
    manifest = parse_manifest(manifest_src)
    pack_name = manifest.get("name") or os.path.basename(os.path.abspath(src_dir))
    copied = []
    for entry in entries:
        shutil.copy2(os.path.join(src_dir, entry), os.path.join(ext_dir, entry))
        copied.append(entry)
    if os.path.isfile(manifest_src) and NAME_RE.match(pack_name):
        shutil.copy2(manifest_src, os.path.join(ext_dir, pack_name + ".toml"))
    return copied, [], warnings


def _print_warnings(warnings):
    for msg in warnings:
        print("Warning: {}".format(msg), file=sys.stderr)


def _valid_name(name):
    if not NAME_RE.match(name):
        print("Invalid extension name '{}': use lowercase a-z, 0-9, _ or -".format(name),
              file=sys.stderr)
        return False
    return True


def cmd_install(args):
    source = args.source
    pack_candidate = os.path.join(args.packs_dir, source)
    if NAME_RE.match(source) and os.path.isdir(pack_candidate):
        copied, errors, warnings = _copy_extension_dir(pack_candidate, args.ext_dir)
        if errors:
            for msg in errors:
                print("Syntax error: {}".format(msg), file=sys.stderr)
            return 1
        _print_warnings(warnings)
        print("Installed pack '{}': {}".format(source, ", ".join(copied)))
        return 0
    if os.path.isdir(source):
        copied, errors, warnings = _copy_extension_dir(source, args.ext_dir)
        if errors:
            for msg in errors:
                print("Syntax error: {}".format(msg), file=sys.stderr)
            return 1
        if not copied:
            print("No .py extension files found in {}".format(source), file=sys.stderr)
            return 1
        _print_warnings(warnings)
        print("Installed from '{}': {}".format(source, ", ".join(copied)))
        return 0
    if os.path.isfile(source) and source.endswith(".py"):
        src_dir = os.path.dirname(os.path.abspath(source))
        entry = os.path.basename(source)
        errors, warnings = _check_extension_dir_files(src_dir, [entry], args.ext_dir)
        if errors:
            for msg in errors:
                print("Syntax error: {}".format(msg), file=sys.stderr)
            return 1
        os.makedirs(args.ext_dir, exist_ok=True)
        shutil.copy2(source, os.path.join(args.ext_dir, entry))
        _print_warnings(warnings)
        print("Installed {}".format(entry))
        return 0
    if source.startswith(("https://", "http://", "git@")):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                res = subprocess.run(
                    ["git", "clone", "--depth", "1", source, tmp],
                    capture_output=True, text=True
                )
            except OSError as ex:
                print("cannot run git: {}".format(ex), file=sys.stderr)
                return 1
            if res.returncode != 0:
                print("git clone failed: {}".format(res.stderr.strip()), file=sys.stderr)
                return 1
            copied, errors, warnings = _copy_extension_dir(tmp, args.ext_dir)
            if errors:
                for msg in errors:
                    print("Syntax error: {}".format(msg), file=sys.stderr)
                return 1
            if not copied:
                print("No .py extension files found in repository", file=sys.stderr)
                return 1
            _print_warnings(warnings)
            print("Installed from git: {}".format(", ".join(copied)))
            return 0
    print("Source not found: {}".format(source), file=sys.stderr)
    return 1


def _toggle(ext_dir, name, enable):
    if not _valid_name(name):
        return 2
    changed = 0
    for suffix in (".py", ".blender.py"):
        enabled_path = os.path.join(ext_dir, name + suffix)
        disabled_path = os.path.join(ext_dir, DISABLED_PREFIX + name + suffix)
        src, dst = (disabled_path, enabled_path) if enable else (enabled_path, disabled_path)
        if os.path.isfile(src):
            os.replace(src, dst)
            changed += 1
    if not changed:
        action = "enable" if enable else "disable"
        print("Nothing to {} for '{}'".format(action, name), file=sys.stderr)
        return 1
    print("{} '{}' ({} file(s))".format("Enabled" if enable else "Disabled", name, changed))
    return 0


def cmd_enable(args):
    return _toggle(args.ext_dir, args.name, True)


def cmd_disable(args):
    return _toggle(args.ext_dir, args.name, False)


def cmd_remove(args):
    if not _valid_name(args.name):
        return 2
    removed = []
    for prefix in ("", DISABLED_PREFIX):
        for suffix in (".py", ".blender.py"):
            path = os.path.join(args.ext_dir, prefix + args.name + suffix)
            if os.path.isfile(path):
                os.remove(path)
                removed.append(os.path.basename(path))
    manifest_path = os.path.join(args.ext_dir, args.name + ".toml")
    if os.path.isfile(manifest_path):
        os.remove(manifest_path)
        removed.append(os.path.basename(manifest_path))
    if not removed:
        print("Extension '{}' is not installed in {}".format(args.name, args.ext_dir),
              file=sys.stderr)
        return 1
    print("Removed '{}': {}".format(args.name, ", ".join(removed)))
    return 0


def cmd_new(args):
    name = args.name
    if not _valid_name(name):
        return 2
    target_dir = args.out_dir or args.ext_dir
    os.makedirs(target_dir, exist_ok=True)
    py_name = name.replace("-", "_")
    cmd_name = name.replace("_", "-")

    client_path = os.path.join(target_dir, py_name + ".py")
    blender_path = os.path.join(target_dir, py_name + ".blender.py")
    manifest_path = os.path.join(target_dir, "extension.toml" if args.out_dir else py_name + ".toml")

    if os.path.exists(client_path) or os.path.exists(blender_path):
        print("Extension '{}' already exists in {}".format(name, target_dir), file=sys.stderr)
        return 1

    with open(client_path, "w", encoding="utf-8") as fh:
        fh.write(
            '"""Client command for extension {name}."""\n\n\n'
            '@command("{cmd}", help="run {name} helper in Blender")\n'
            'def {fn}(args, blender, out):\n'
            '    out(str(blender.run("result = {fn}_hello()", kit=True)))\n'.format(
                name=name, cmd=cmd_name, fn=py_name
            )
        )
    with open(blender_path, "w", encoding="utf-8") as fh:
        fh.write(
            '"""Blender helpers for extension {name}."""\n\n'
            'REFERENCE = """\\\n'
            '  {fn}_hello()   example helper from extension {name}\n'
            '"""\n\n\n'
            'def {fn}_hello():\n'
            '    """Return a status line from Blender."""\n'
            '    return "{name} active on Blender " + bpy.app.version_string\n'.format(
                name=name, fn=py_name
            )
        )
    with open(manifest_path, "w", encoding="utf-8") as fh:
        fh.write(
            'name = "{name}"\n'
            'version = "0.1.0"\n'
            'blender_min = "4.2"\n'
            'description = "Custom blender-ai-first extension {name}"\n'.format(name=name)
        )
    print("Created extension '{}' in {}".format(name, target_dir))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="ext_manager.py",
        description="Manage blender-ai-first extensions and bundled packs."
    )
    parser.add_argument("--ext-dir", default=DEFAULT_EXT_DIR, help="extensions folder")
    parser.add_argument("--packs-dir", default=DEFAULT_PACKS_DIR, help="bundled packs folder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="list installed extensions and bundled packs")
    p_list.set_defaults(func=cmd_list)

    p_inst = sub.add_parser("install", help="install extension from pack name, path or git URL")
    p_inst.add_argument("source")
    p_inst.set_defaults(func=cmd_install)

    p_en = sub.add_parser("enable", help="enable a disabled extension")
    p_en.add_argument("name")
    p_en.set_defaults(func=cmd_enable)

    p_dis = sub.add_parser("disable", help="disable an installed extension")
    p_dis.add_argument("name")
    p_dis.set_defaults(func=cmd_disable)

    p_rm = sub.add_parser("remove", aliases=["uninstall"], help="remove an installed extension")
    p_rm.add_argument("name")
    p_rm.set_defaults(func=cmd_remove)

    p_new = sub.add_parser("new", help="scaffold a new extension")
    p_new.add_argument("name")
    p_new.add_argument("--out-dir", default="", help="target directory (default: --ext-dir)")
    p_new.set_defaults(func=cmd_new)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
