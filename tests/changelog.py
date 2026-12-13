"""A changelog section built from the commits.

    python3 tests/changelog.py [--since REF] [--all] [--note TEXT] [--write]

Reads `git log` since REF (default: the newest tag, else all commits), groups the subjects
that follow Conventional Commits (`type(scope): subject`) under sections, and prints one
Markdown section. `--write` puts it into CHANGELOG.md: under `## Unreleased` when that
heading is there, else under the title.

Chore and merge commits are left out unless `--all`; subjects that are not conventional
go under "Other". This is a helper, not a test: it is not in tests/run_all.py's TESTS.
"""
import datetime
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")

# Conventional Commit type -> section title, in the order the sections are printed. A type
# that is not here (and not left out) goes under "Other".
SECTIONS = [
    ("feat", "Features"),
    ("fix", "Fixes"),
    ("perf", "Performance"),
    ("refactor", "Refactoring"),
    ("docs", "Docs"),
    ("test", "Tests"),
    ("build", "Build"),
    ("ci", "CI"),
]
# Left out unless --all: bookkeeping nobody reads in a changelog.
NOISE = {"chore", "style", "revert"}

SUBJECT = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<break>!)?: (?P<text>.+)$")


def option(args, flag, convert):
    """The value after flag, both taken out of args; None without the flag. A missing or wrong
    value: ValueError with what to write."""
    if flag not in args:
        return None
    at = args.index(flag)
    if at + 1 >= len(args):
        raise ValueError(flag + " needs a value")
    try:
        value = convert(args[at + 1])
    except ValueError:
        raise ValueError("{:s}: not {:s}".format(flag, args[at + 1]))
    del args[at:at + 2]
    return value


def git(*args):
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def newest_tag():
    return git("describe", "--tags", "--abbrev=0").strip()


def commits(since, all_commits):
    """(subject, short hash) of the commits since `since`, newest first. A commit whose subject
    is not conventional stays as its whole subject under "Other"; merges are left out."""
    spec = "{}..HEAD".format(since) if since else "HEAD"
    # %s = subject only: a body line that looks like a header must not become one.
    out = git("log", "--no-merges", "--pretty=%h\x1f%s", spec)
    rows = []
    for line in out.splitlines():
        if "\x1f" not in line:
            continue
        short, subject = line.split("\x1f", 1)
        subject = subject.strip()
        if not subject:
            continue
        match = SUBJECT.match(subject)
        kind = match.group("type") if match else ""
        if kind in NOISE and not all_commits:
            continue
        rows.append((kind, match, subject, short))
    return rows


def section_markdown(rows, note):
    """One Markdown section: a dated heading, the note, then the groups that have something."""
    title = datetime.date.today().isoformat()
    if note:
        title += " — " + note
    lines = ["## " + title, ""]
    groups = {}
    kinds = dict(SECTIONS)
    for kind, _match, subject, short in rows:
        text = subject
        match = SUBJECT.match(subject)
        if match:
            text = match.group("text")
            if match.group("break"):
                text = "**BREAKING** " + text
        # A section of its own only for the declared types; anything else (unmatched, or a
        # matched type we do not title, or a noise type kept by --all) goes under "Other".
        groups.setdefault(kind if kind in kinds else "Other", []).append((text, short))
    if not groups:
        lines.append("- No user-facing changes.")
        return "\n".join(lines) + "\n"
    # The declared sections first, in order; then "Other".
    order = [kind for kind, _title in SECTIONS if kind in groups]
    order += ["Other"] if "Other" in groups else []
    for kind in order:
        lines.append("### " + kinds.get(kind, kind))
        for text, short in groups[kind]:
            lines.append("- {:s} ({:s})".format(text, short))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_into(text, path):
    """text put into path: after the whole `## Unreleased` block (its bullets stay together)
    when that heading is there, else after the title. The rest of the file is kept.
    (previous text, new text)."""
    with open(path, encoding="utf-8") as fh:
        old = fh.read()
    lines = old.splitlines(keepends=True)
    marker = None
    for at, line in enumerate(lines):
        if line.rstrip("\n") == "## Unreleased":
            marker = at
            break
    if marker is not None:
        # The end of the block: the next heading of the same or a higher level.
        insert = len(lines)
        for at in range(marker + 1, len(lines)):
            if lines[at].startswith("## "):
                insert = at
                break
        new = "".join(lines[:insert]) + "\n" + text + "".join(lines[insert:])
    else:
        head = lines[0] if lines else "# Changelog\n"
        new = head + "\n" + text + "".join(lines[1:])
    return old, new


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        since = option(args, "--since", str)
        note = option(args, "--note", str)
    except ValueError as ex:
        print(str(ex))
        return 2
    all_commits = "--all" in args
    do_write = "--write" in args
    args = [arg for arg in args if arg not in ("--all", "--write")]
    if args:
        print("unknown argument: {:s}".format(args[0]))
        return 2
    if not since:
        since = newest_tag()
    rows = commits(since, all_commits)
    text = section_markdown(rows, note)
    if not do_write:
        sys.stdout.write(text)
        return 0
    old, new = write_into(text, CHANGELOG)
    if new == old:
        print("nothing to write into CHANGELOG.md")
        return 0
    with open(CHANGELOG, "w", encoding="utf-8") as fh:
        fh.write(new)
    print("wrote one section into CHANGELOG.md ({:d} commits since {:s})".format(
        len(rows), since or "the start"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
