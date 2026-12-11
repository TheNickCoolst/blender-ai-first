"""Tests for `init`: the folder an agent works in, its guide and its MCP config.

    python3 tests/test_init.py

Needs no Blender: init only copies files of this folder.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402
import client  # noqa: E402


def run_init(*argv):
    """`client.py init ...`, as an agent runs it. Returns (exit code, what it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = client.main(list(argv))
    return code, out.getvalue() + err.getvalue()


def files_under(folder):
    found = []
    for base, _dirs, names in os.walk(folder):
        for name in names:
            found.append(os.path.relpath(os.path.join(base, name), folder).replace(os.sep, "/"))
    return sorted(found)


def test_agents():
    with tempfile.TemporaryDirectory() as folder:
        code, text = run_init("init", folder, "--agent", "codex")
        names = files_under(folder)
        check("init --agent codex writes client.py and AGENTS.md, not CLAUDE.md",
              code == 0 and "client.py" in names and "AGENTS.md" in names
              and "CLAUDE.md" not in names, "%s %s" % (code, names))

    with tempfile.TemporaryDirectory() as folder:
        code, text = run_init("init", folder, "--agent", "cursor")
        rule = os.path.join(folder, ".cursor", "rules", "blender-ai-first.mdc")
        config = os.path.join(folder, ".cursor", "mcp.json")
        data = {}
        if os.path.isfile(config):
            with open(config, encoding="utf-8") as fh:
                data = json.load(fh)
        server = data.get("mcpServers", {}).get("blender-ai-first", {})
        check("init --agent cursor writes the rule and .cursor/mcp.json",
              code == 0 and os.path.isfile(rule) and os.path.isfile(config)
              and os.path.isfile(server.get("args", [""])[0])
              and server.get("env", {}).get("BLENDER_AI_FIRST_WORKDIR") == folder,
              "%s %s" % (code, data))

    with tempfile.TemporaryDirectory() as folder:
        code, text = run_init("init", folder, "--agent", "all")
        names = files_under(folder)
        wanted = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".claude/settings.json",
                  ".cursor/mcp.json", ".cursor/rules/blender-ai-first.mdc",
                  ".github/copilot-instructions.md", ".mcp.json", "client.py"]
        missing = [name for name in wanted if name not in names]
        check("init --agent all writes every guide and both MCP configs",
              code == 0 and not missing, "missing=%s" % missing)

    with tempfile.TemporaryDirectory() as folder:
        code, _text = run_init("init", folder, "--agent", "codex")
        code, text = run_init("init", folder, "--agent", "codex")
        check("init a second time keeps the files without --force",
              code == 1 and "There already" in text, text.strip())
        code, text = run_init("init", folder, "--agent", "codex", "--force")
        check("init --force replaces them", code == 0, text.strip())

    with tempfile.TemporaryDirectory() as folder:
        code, text = run_init("init", folder)
        names = files_under(folder)
        check("init without --agent writes the Claude Code files",
              code == 0 and "CLAUDE.md" in names and ".mcp.json" in names, str(names))


def test_existing_mcp_config():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, ".mcp.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"other": {"command": "other"}}}, fh)
        code, text = run_init("init", folder)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        servers = data.get("mcpServers", {})
        check("init adds its server to an existing .mcp.json and keeps the others",
              code == 0 and "other" in servers and "blender-ai-first" in servers,
              "%s %s" % (code, data))

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, ".mcp.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        code, text = run_init("init", folder)
        with open(path, encoding="utf-8") as fh:
            kept = fh.read()
        check("init leaves a .mcp.json it cannot read untouched",
              code == 0 and kept == "{not json" and "left as it is" in text,
              "%s %r" % (code, kept))


def test_code_folder():
    code, text = run_init("init", ROOT)
    check("init of the folder of the code changes nothing",
          code == 1 and "folder of the code" in text, text.strip())


def main():
    test_agents()
    test_existing_mcp_config()
    test_code_folder()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
