"""The skill package (skill/): what a marketplace and the buyer's agent get must work with the
client as it is now. No Blender needed.

    python3 tests/test_skill.py

- SKILL.md has the front matter marketplaces read (name, description, tags, use cases).
- Every `python3 client.py CMD` in the skill names a command that exists, every `recipe NAME`
  a recipe, every `help NAME` an entry or topic, every helper a scene file calls a helper.
- skill/build_zip.py builds a zip of text files under one folder, with the full command
  reference, the same bytes twice.
"""
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "skill"))
import build_zip  # noqa: E402
import clientlib  # noqa: E402

SKILL = os.path.join(ROOT, "skill", "blender-ai-first")


def skill_texts():
    """{relative path: text} of the skill's own files."""
    found = {}
    for folder, _dirs, names in os.walk(SKILL):
        for name in names:
            if name.endswith((".md", ".yaml")):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as fh:
                    found[os.path.relpath(path, SKILL).replace(os.sep, "/")] = fh.read()
    return found


def recipes():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "client.py"), "recipe"],
                         capture_output=True, text=True, cwd=ROOT)
    return set(re.findall(r"^  (\w+) ", out.stdout, re.M)) | {"brief"}


def main():
    texts = skill_texts()
    meta = build_zip.frontmatter(texts["SKILL.md"])
    check("SKILL.md: name is blender-ai-first (lowercase, hyphens, at most 64)",
          meta.get("name") == "blender-ai-first", meta.get("name"))
    description = meta.get("description", "")
    check("SKILL.md: a description of 200 to 1024 characters that says when to use it",
          200 <= len(description) <= 1024 and "Use when" in description, len(description))
    check("SKILL.md: tags, keywords and use cases for the marketplace's search",
          len(meta.get("tags", [])) >= 5 and len(meta.get("keywords", [])) >= 5
          and len(meta.get("use_cases", [])) >= 3,
          {k: len(meta.get(k, [])) for k in ("tags", "keywords", "use_cases")})
    check("SKILL.md: a version", re.match(r"\d+\.\d+\.\d+$", meta.get("version", "")),
          meta.get("version"))

    ref = clientlib.reference()
    commands = set(ref.commands())
    used = {}
    for path, text in texts.items():
        for name in re.findall(r"python3 client\.py ([a-z][\w-]*)", text):
            used.setdefault(name, path)
        for chain in re.findall(r'do "([^"]+)"', text):
            for part in re.split(r";|\|\|", chain):
                words = part.split()
                words = words[1:] if words[:1] == ["try"] else words
                if words:
                    used.setdefault(words[0], path)
    unknown = {name: path for name, path in used.items() if name not in commands}
    check("every `python3 client.py CMD` and `do` command in the skill exists",
          used and not unknown, unknown)

    known = recipes()
    named = {name: path for path, text in texts.items()
             for name in re.findall(r"(?:client\.py |`)recipe (\w+)", text) if name != "NAME"}
    check("every `recipe NAME` in the skill is a recipe", named and set(named) <= known,
          {n: p for n, p in named.items() if n not in known})

    helped = {name: path for path, text in texts.items()
              for name in re.findall(r"(?:client\.py |`)help ([a-z_]+)", text)
              if name not in ("NAME", "TOPIC")}
    check("every `help NAME` in the skill is a topic or an entry",
          all(n in ref.topics or n in ref.entries for n in helped),
          {n: p for n, p in helped.items() if n not in ref.topics and n not in ref.entries})

    with open(os.path.join(SKILL, "examples", "mug.yaml"), encoding="utf-8") as fh:
        scene = fh.read()
    calls = set(re.findall(r"^  - \{?(\w+):", scene, re.M)) - {"name"}
    check("every helper the example scene file calls is a helper",
          calls and calls <= set(ref.entries), sorted(calls - set(ref.entries)))
    helpers = set(re.findall(r"\b([a-z_]+)\(", texts["SKILL.md"]))
    helpers -= {"read_homefile", "poll"}  # bpy.ops.wm.read_homefile; "poll() failed"
    check("every helper SKILL.md shows is one", helpers and helpers <= set(ref.entries),
          sorted(helpers - set(ref.entries)))

    folder = tempfile.mkdtemp(prefix="aif-skill-")
    first, second = os.path.join(folder, "a.zip"), os.path.join(folder, "b.zip")
    names = build_zip.build(first)
    build_zip.build(second)
    with open(first, "rb") as a, open(second, "rb") as b:
        check("the zip is the same byte for byte when built twice", a.read() == b.read())
    with zipfile.ZipFile(first) as zf:
        listed = zf.namelist()
        reference = zf.read("blender-ai-first/references/commands.md").decode("utf-8")
    check("the zip holds one folder blender-ai-first/ with SKILL.md in it",
          listed == names and all(n.startswith("blender-ai-first/") for n in listed)
          and "blender-ai-first/SKILL.md" in listed, listed)
    check("the zip holds only text files, examples and references",
          all(n.endswith(build_zip.TEXT) for n in listed)
          and any("/examples/" in n for n in listed) and any("/references/" in n for n in listed),
          listed)
    missing = [t for t in ref.listed() if "## " + t + " (`help " + t + "`)" not in reference]
    check("references/commands.md has the core and every topic of help",
          ref.core() in reference and not missing, missing)
    check("the zip stays small (under 5 MB, the limit for an upload from an agent)",
          os.path.getsize(first) < 5 * 1024 * 1024, os.path.getsize(first))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
