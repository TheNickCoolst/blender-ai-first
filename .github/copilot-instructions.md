# GitHub Copilot Instructions — blender-ai-first

This repository provides a headless Blender control channel for AI agents (`client.py`,
`mcp_server.py`, `server.py`, `kit.py`, `qc.py`). The full rules and the workflow live in
**[`AGENTS.md`](AGENTS.md)** — that file is the source of truth; this file only carries the short
version for GitHub Copilot.

## Core rules

- Drive Blender only via `python3 client.py ...` (or the `blender_*` MCP tools,
  `python3 mcp_server.py`). Do not read `kit.py` (>1 MB), `clientlib.py`, `server.py`, or `qc.py`
  to learn the helpers: run `python3 client.py help` once per session, then `help TOPIC`.
- Start Blender if needed: `ping`, then `start` when it is not running. Do not `stop` Blender
  unless the user asks.
- Keep every generated artifact in `out/` (scripts, previews, `out/frames/`, `.mp4` videos,
  `.blend` files, `out/report.md`).
- Check Blender 5.x API names before guessing: `api find TEXT` / `api TYPE.PROP`.
- Workflow: `ping` / `start` -> `run` in small steps (`--atomic`, `checkpoint`) -> `look`
  (inspect the image) -> `check` (fix every `E`) -> `render` -> `video` -> `sheet` -> `save`.

## Developing this repository

- Lint with `ruff check .` (rules in `ruff.toml`).
- Run the headless suite: `python3 tests/run_all.py /path/to/blender`.
- Every `tests/test_*.py` must be registered in `tests/run_all.py` (`TESTS`).
- Keep `client.py`, `clientlib.py`, and `mcp_server.py` Python 3.8+ with zero external runtime
  dependencies.

Full reference: [`AGENTS.md`](AGENTS.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md).
