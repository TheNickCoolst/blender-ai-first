"""The per-agent config files stay short, consistent pointers to the shared AGENTS.md rules.

Every agent this repository claims (Claude Code, Gemini, Cursor, GitHub Copilot) has a config
file. This test fails when one of them is deleted, emptied, or drifts away from the shared
markers: each must reference AGENTS.md as the source of truth and name the same core facts
(client.py, out/, ruff / tests/run_all.py). AGENTS.md itself stays the full source.

    python3 tests/test_agent_configs.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

# One entry per agent config: the file, the agent, and the markers it must carry.
CONFIGS = {
    "CLAUDE.md": "Claude Code",
    "GEMINI.md": "Gemini",
    os.path.join(".cursor", "rules", "blender-ai-first.mdc"): "Cursor",
    os.path.join(".github", "copilot-instructions.md"): "GitHub Copilot",
}
# The core facts every config must repeat: AGENTS.md is the source of truth, and the few rules
# an agent needs before it reads the full file.
MARKERS = ("AGENTS.md", "client.py", "out/", "ruff", "tests/run_all.py")
# The source of truth itself is not a pointer and must stay.
SOURCE = "AGENTS.md"
# Every agent here drives Blender through client.py. A config that sends the agent to the MCP
# tools instead contradicts AGENTS.md (and .claude/settings.json denies mcp__blender__*). The
# MCP tool names all read `blender_something`; naming one in backticks advertises it.
FORBIDDEN = ("mcp__blender", "`blender_")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def main():
    source = read(SOURCE)
    check("{:s} exists and is the full source (>1 KB)".format(SOURCE), len(source) > 1024,
          "{:d} bytes".format(len(source)))
    for path, agent in sorted(CONFIGS.items()):
        full = os.path.join(ROOT, path)
        exists = os.path.isfile(full)
        check("{:s} config for {:s} exists".format(agent, path), exists)
        if not exists:
            continue
        text = read(path)
        check("{:s} is not empty".format(path), len(text.strip()) > 0,
              "{:d} bytes".format(len(text)))
        missing = [marker for marker in MARKERS if marker not in text]
        check("{:s} carries the shared markers".format(path), not missing,
              "missing: " + ", ".join(missing))
        # A pointer, not a second copy of the rules: the full source stays in AGENTS.md.
        check("{:s} is short (< 4000 bytes) and defers to AGENTS.md".format(path),
              len(text) < 4000 and "source of truth" in text,
              "{:d} bytes".format(len(text)))
        # The config must not advertise tools AGENTS.md forbids (client.py is the only channel).
        found = [bad for bad in FORBIDDEN if bad in text]
        check("{:s} sends the agent to client.py only".format(path), not found,
              "mentions: " + ", ".join(found))
        # A config inside a subdirectory must link out to the root files with ../ (not bare).
        for target in ("AGENTS.md", "CONTRIBUTING.md"):
            bare = "](" + target + ")"
            if bare in text and os.path.dirname(path):
                check("{:s} links {:s} relative to the repo root".format(path, target), False,
                      bare + " does not resolve from " + os.path.dirname(path))
            else:
                check("{:s} links {:s} relative to the repo root".format(path, target), True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
