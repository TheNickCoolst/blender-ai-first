# AGENTS.md — blender-ai-first

You operate a headless Blender instance through `python3 client.py` (CLI) or the bundled
MCP server (`python3 mcp_server.py` / `blender-ai-first-mcp`). There is no GUI window and
no human at keyboard/mouse. You perceive the scene only through commands and rendered images.

## Golden Rules

- **Do not read `kit.py`, `clientlib.py`, `server.py`, or `qc.py`** when building a scene —
  they are large and waste context tokens. Call `python3 client.py help` (or `blender_help`)
  once per session, and `help TOPIC` / `help NAME` when you need details.
- **Keep all generated artifacts in `out/`** (`.py` scripts, `.jpg` previews, `out/frames/`,
  `.mp4` videos, `.blend` files, `out/report.md`).
- **Start Blender if needed**: check with `ping` (`blender_ping`); if not running, call
  `start` (`blender_start`). Do not `stop` Blender unless the user asks.
- **Check Blender 5.x API names before guessing**: use `api TYPE.PROP`, `api NodeType`,
  `api op ID`, or `api find TEXT` (`blender_api`).
- **Avoid interactive operators**: never call operators that open dialogs or wait for UI input.
  If an operator fails with `poll() failed, context is incorrect`, wrap it with
  `op("mesh.bevel", ob, offset=0.1)`.

## Standard Scene Workflow

1. **Reset cleanly**:
   - Step 1: `run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"`
   - Step 2: `run -c "clear(N)"` (`N` = frame count)
   - For common scenes (turntable, physics, rig, product shot, title, cloth, path), check
     `recipe` (`blender_recipe`) or declarative specs with `build FILE`.
   - For a ready material, light or style, use `preset` (`blender_preset`): oak, steel, glass,
     studio light, cinematic; `preset --on NAME` puts a material on an object.
2. **Build in small, recoverable steps**:
   - Put multi-line code in `out/step.py` and run `run out/step.py` (or `run --atomic` to
     auto-rollback on error).
   - Use `checkpoint NAME` / `restore NAME` before risky changes, and `undo` for one step back.
3. **Inspect before rendering**:
   - Chain cheap checks with `do "scene; check; look out/look.jpg --fast"`.
   - Visually inspect `out/look.jpg` (MCP `blender_look` returns the image inline).
   - Fix framing with `frame()` and evaluate composition with `critique`.
4. **Verify and render**:
   - Run `check` before rendering; fix every `E` error and review every `W` warning.
   - Test motion cheaply with `render out/draft --draft`, then final `render out/frames`
     (incremental — re-renders only changed frames).
   - Encode with `video out/frames out/film.mp4` and verify with
     `check out/frames --video out/film.mp4`.
5. **Visual motion check & deliverable**:
   - Generate `sheet out/frames out/sheet.jpg` (`blender_sheet`) and inspect it.
   - Save `save out/NAME.blend` and optionally generate `report out/report.md`.

## Developing This Repository

- Run the headless test suite: `python3 tests/run_all.py /path/to/blender` (or Python with `bpy`).
- Lint: `ruff check .` (rules in `ruff.toml`: `E9`, `F`).
- Every `tests/test_*.py` file must be registered in `tests/run_all.py` (`TESTS`).
- Keep `client.py`, `clientlib.py`, and `mcp_server.py` Python 3.8+ compatible with zero
  external runtime dependencies.
