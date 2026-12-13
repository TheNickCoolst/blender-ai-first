# CLAUDE.md — blender-ai-first

You operate a headless Blender through `python3 client.py` (CLI) or the MCP server
(`python3 mcp_server.py`). There is no window and nobody else uses it. The full rules and the
workflow live in **[`AGENTS.md`](AGENTS.md)** — that file is the source of truth; this file only
carries the short version for Claude Code.

## Core rules

- Drive Blender only via `python3 client.py ...` (or the `blender_*` MCP tools). Do not read
  `kit.py`, `clientlib.py`, `server.py`, or `qc.py` to learn the helpers: run
  `python3 client.py help` once per session and `help TOPIC` / `help NAME` as needed.
- Start Blender if needed: `python3 client.py ping`, then `python3 client.py start` when it is
  not running. Do not `stop` Blender unless the user asks.
- Keep every generated artifact in `out/` (`.py` scripts, `.jpg` previews, `out/frames/`,
  `.mp4` videos, `.blend` files, `out/report.md`).
- Check Blender 5.x API names before guessing: `python3 client.py api TYPE.PROP` / `api find`.
- Workflow: `ping` / `start` -> `run` in small steps (`--atomic`, `checkpoint`) -> `look`
  (inspect the image) -> `check` (fix every `E`) -> `render` -> `video` -> `sheet` -> `save`.

## Developing this repository

- Lint with `ruff check .` (rules in `ruff.toml`).
- Run the headless suite: `python3 tests/run_all.py /path/to/blender`.
- Every `tests/test_*.py` must be registered in `tests/run_all.py` (`TESTS`).
- Keep `client.py`, `clientlib.py`, and `mcp_server.py` Python 3.8+ with zero external runtime
  dependencies.

Full reference: [`AGENTS.md`](AGENTS.md). Permissions for Claude Code: [`.claude/settings.json`](.claude/settings.json).
