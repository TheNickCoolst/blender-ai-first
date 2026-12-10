# GitHub Copilot Instructions — blender-ai-first

This repository provides a headless Blender control channel for AI agents (`client.py`,
`mcp_server.py`, `server.py`, `kit.py`, `qc.py`).

## Operating Blender

- Drive Blender only via `python3 client.py ...` or the `blender_*` MCP tools (`mcp_server.py`).
- Run `python3 client.py help` once per session instead of reading `kit.py` or `clientlib.py`.
- Place all generated files (scripts, previews, frames, videos, `.blend` files) in `out/`.
- Follow the loop: `ping`/`start` -> `run` (small atomic steps) -> `scene` / `look` ->
  `check` -> `render` -> `video` -> `sheet` -> `save`.
- Fix every `E` reported by `check` before finishing.

## Editing Code in This Repository

- Keep `client.py`, `clientlib.py`, and `mcp_server.py` compatible with Python 3.8+ and
  free of third-party runtime dependencies.
- Run `ruff check .` (rules in `ruff.toml`) and `python3 tests/test_static.py`.
- Register any new `tests/test_*.py` file in `tests/run_all.py` (`TESTS`).
- See `AGENTS.md` and `CONTRIBUTING.md` for full guidelines.
