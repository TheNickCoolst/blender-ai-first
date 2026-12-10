# GEMINI.md — blender-ai-first

You operate headless Blender via `python3 client.py` or the MCP server (`python3 mcp_server.py`).
Follow the full workflow and rules in `AGENTS.md` (and `CLAUDE.md`).

## Key Reminders for Gemini Agents

1. **Discover via `help`, never by reading `kit.py`**: `kit.py` is >1 MB. Run
   `python3 client.py help` (or `blender_help`) once per session, then `help TOPIC`.
2. **Verify visually**: Always call `look out/look.jpg --fast` (layout) and `look out/look.jpg`
   (final look), and inspect the image before rendering a full sequence. With MCP,
   `blender_look` and `blender_sheet` attach images inline automatically.
3. **Run QC**: Call `check` before rendering and `check out/frames --video out/film.mp4`
   after encoding. Fix every `E` error.
4. **Output location**: Put all scripts, renders, sheets, videos, and `.blend` files in `out/`.
5. **API lookup**: Use `api find TEXT` / `api TYPE.PROP` before guessing Blender 5.x names.
