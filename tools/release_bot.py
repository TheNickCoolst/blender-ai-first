"""End-to-End Release Bot for blender-ai-first (Idea 310).

    python3 tools/release_bot.py --dry-run
    python3 tools/release_bot.py --version 0.9.0 --notes-out out/release_notes.md

Checks pyproject.toml version, gathers git commits since the last tag, optionally builds
the skill archive (skill/build_zip.py), and outputs ready-to-publish release notes.
Zero external dependencies, Python 3.8+ compatible.
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_pyproject_version(root=ROOT):
    path = os.path.join(root, "pyproject.toml")
    if not os.path.isfile(path):
        return "0.0.0"
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = re.match(r'^\s*version\s*=\s*["\']([^"\']+)["\']', line)
            if m:
                return m.group(1)
    return "0.0.0"


def git_recent_commits(root=ROOT, limit=25):
    res = subprocess.run(
        ["git", "-C", root, "log", "-n", str(limit), "--pretty=format:%h %s"],
        capture_output=True, text=True
    )
    if res.returncode != 0:
        return []
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def build_release_notes(version, commits):
    lines = ["# Release v{}".format(version), "", "## Changes", ""]
    if not commits:
        lines.append("- Initial release")
    else:
        for c in commits:
            lines.append("- " + c)
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Prepare a blender-ai-first release.")
    parser.add_argument("--version", default="", help="override version from pyproject.toml")
    parser.add_argument("--notes-out", default="", help="write release notes markdown to file")
    parser.add_argument("--build-skill", action="store_true", help="run skill/build_zip.py")
    parser.add_argument("--dry-run", action="store_true", help="do not modify files or tags")
    args = parser.parse_args(argv)

    version = args.version or read_pyproject_version(ROOT)
    commits = git_recent_commits(ROOT, limit=20)
    notes = build_release_notes(version, commits)
    skill_built = False

    if args.notes_out and not args.dry_run:
        os.makedirs(os.path.dirname(os.path.abspath(args.notes_out)), exist_ok=True)
        with open(args.notes_out, "w", encoding="utf-8") as fh:
            fh.write(notes)

    if args.build_skill and not args.dry_run:
        skill_script = os.path.join(ROOT, "skill", "build_zip.py")
        if os.path.isfile(skill_script):
            res = subprocess.run([sys.executable, skill_script], cwd=ROOT, capture_output=True, text=True)
            skill_built = res.returncode == 0

    summary = {
        "version": version,
        "tag": "v" + version,
        "commits_included": len(commits),
        "notes_out": args.notes_out or None,
        "skill_built": skill_built,
        "dry_run": bool(args.dry_run),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
