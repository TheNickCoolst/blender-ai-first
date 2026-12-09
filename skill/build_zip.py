"""Builds the skill package for skill marketplaces (Agensi and others): one zip with a folder
blender-ai-first/ that holds SKILL.md, references/ and examples/.

    python3 skill/build_zip.py [ZIP]          # default: dist/blender-ai-first-skill.zip

references/commands.md is not kept in the repository: it is written into the zip from `help`
(kit.REFERENCE) as it is now, so the package never describes commands that changed since.
The zip is the same byte for byte for the same sources (fixed dates and order).
"""
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL = os.path.join(HERE, "blender-ai-first")
NAME = "blender-ai-first"
DEFAULT = os.path.join(ROOT, "dist", "blender-ai-first-skill.zip")
# Text only: marketplaces hand the files to the buyer's agent, which reads text.
TEXT = (".md", ".yaml", ".yml", ".json", ".txt", ".py")
DATE = (2026, 1, 1, 0, 0, 0)


def frontmatter(text):
    """The YAML front matter of SKILL.md as {key: text}, without a YAML library: top-level
    keys, a folded `>-` block, [a, b] lists and `- item` lists. Raises ValueError if missing."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise ValueError("SKILL.md starts with no --- front matter ---")
    found, key = {}, None
    for line in match.group(1).split("\n"):
        head = re.match(r"([a-z_]+):\s*(.*)$", line)
        if head:
            key, value = head.group(1), head.group(2).strip()
            if value.startswith("[") and value.endswith("]"):
                found[key] = [item.strip() for item in value[1:-1].split(",") if item.strip()]
            else:
                found[key] = "" if value in (">-", ">", "|") else value
        elif key and line.strip().startswith("- "):
            if not isinstance(found[key], list):
                found[key] = []
            found[key].append(line.strip()[2:])
        elif key and line.strip():
            found[key] = (found[key] + " " + line.strip()).strip()
    return found


def commands_reference():
    """references/commands.md: the core of `help` and every topic, as an agent reads them."""
    sys.path.insert(0, ROOT)
    import clientlib
    ref = clientlib.reference()
    parts = ["# Every command and helper\n",
             "What `python3 client.py help` and `help TOPIC` print, all topics in one file. "
             "In a session `help NAME` shows one entry; this file is for reading ahead.\n",
             "## Core (`help`)\n", "```", ref.core(), "```\n"]
    for topic in ref.listed():
        parts += ["## " + topic + " (`help " + topic + "`)\n", "```", ref.topic(topic), "```\n"]
    return "\n".join(parts)


def files():
    """(name in the zip, bytes) of every file of the package, sorted."""
    found = []
    for folder, dirs, names in os.walk(SKILL):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "__")))
        for name in sorted(names):
            if name.startswith(".") or not name.endswith(TEXT):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, SKILL).replace(os.sep, "/")
            with open(path, "rb") as fh:
                found.append((NAME + "/" + rel, fh.read().replace(b"\r\n", b"\n")))
    found.append((NAME + "/references/commands.md", commands_reference().encode("utf-8")))
    return sorted(found)


def build(target=DEFAULT):
    """Write the zip; returns the names in it."""
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
        meta = frontmatter(fh.read())
    if meta.get("name") != NAME or not meta.get("description"):
        raise ValueError("SKILL.md needs name: {:s} and a description".format(NAME))
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    entries = files()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            info = zipfile.ZipInfo(name, DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)
    return [name for name, _ in entries]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    target = argv[0] if argv else DEFAULT
    names = build(target)
    print("{:s}: {:d} files, {:d} KB".format(
        target, len(names), (os.path.getsize(target) + 1023) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
