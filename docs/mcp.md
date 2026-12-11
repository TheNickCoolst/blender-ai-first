# MCP Server (`mcp_server.py`)

`blender-ai-first` includes a zero-dependency **Model Context Protocol (MCP)** stdio server so
any MCP-capable AI agent (Claude Desktop, Claude Code, Cursor, VS Code Copilot, Windsurf,
OpenAI Codex, Gemini CLI) can control headless Blender without shell access.

## Key Advantage: Inline Visual Feedback

When an agent calls `blender_look`, `blender_sheet`, `blender_still` or `blender_preview`,
`mcp_server.py` automatically attaches the rendered JPEG/PNG as an inline base64 MCP `image`
content block alongside the text output. Vision-capable agents see the 3D scene immediately in
one tool call — no extra file-read step.

## Quick Setup

`blender-ai-first init DIR --agent claude|cursor|gemini|copilot|codex|all` writes that
agent's guide. Claude Code and Cursor also get their MCP config: `.mcp.json` and
`.cursor/mcp.json`.

### Claude Code

```sh
claude mcp add blender-ai-first -- python3 /path/to/blender-ai-first/mcp_server.py
```

### Claude Desktop / Cursor / Windsurf (`mcpServers` JSON)

```json
{
  "mcpServers": {
    "blender-ai-first": {
      "command": "python3",
      "args": ["/path/to/blender-ai-first/mcp_server.py"],
      "env": {
        "BLENDER_AI_FIRST_WORKDIR": "/path/to/your/work-folder"
      }
    }
  }
}
```

If installed via `pip install blender-ai-first`:

```json
{
  "mcpServers": {
    "blender-ai-first": {
      "command": "blender-ai-first-mcp",
      "env": {
        "BLENDER_AI_FIRST_WORKDIR": "/path/to/your/work-folder"
      }
    }
  }
}
```

## Available Tools

| Category | Tools |
|---|---|
| Lifecycle | `blender_start`, `blender_stop`, `blender_ping`, `blender_doctor` |
| Discovery | `blender_help`, `blender_api`, `blender_recipe`, `blender_preset` |
| Build & State | `blender_run`, `blender_do`, `blender_build`, `blender_save`, `blender_load`, `blender_import`, `blender_init`, `blender_checkpoint`, `blender_restore`, `blender_undo` |
| Story & Session | `blender_criteria`, `blender_shotlist`, `blender_storyboard` *(inline image)*, `blender_stats`, `blender_reset`, `blender_vars`, `blender_gc`, `blender_history`, `blender_replay`, `blender_restart` |
| Inspection & QC | `blender_scene`, `blender_inspect`, `blender_look` *(inline image)*, `blender_critique`, `blender_check`, `blender_visible`, `blender_measure`, `blender_track`, `blender_imgstats`, `blender_diff` *(inline image)*, `blender_pick`, `blender_preview` *(inline image)* |
| Render & Delivery | `blender_render`, `blender_video`, `blender_sheet` *(inline image)*, `blender_still` *(inline png/jpg/webp)*, `blender_export`, `blender_concat`, `blender_trim`, `blender_cut`, `blender_thumbnail` *(inline image)*, `blender_inbetween`, `blender_grade` *(inline for one picture)*, `blender_simulate`, `blender_film`, `blender_deliver`, `blender_report`, `blender_jobs`, `blender_wait` |
| Sound | `blender_audio`, `blender_waveform` *(inline image)*, `blender_mix` (with `loop`, `duck` and `length`), `blender_sfx` |
| Escape Hatch | `blender_cmd` (any `client.py` command + optional `image_path`) |

All 61 commands of `client.py` have a typed tool. `blender_cmd` stays for flags that have no
argument yet. The sound tools work without Blender; `blender_audio` reads 8 to 32-bit PCM WAV
and MP4 track metadata, and with ffmpeg the samples for clipping; without a decoder an unchecked
MP4 track is an error. `blender_check` with `audio` decodes an MP4 track in Blender and reports a
missing, clipped or too short track. `blender_scene`, `blender_inspect`, `blender_check`,
`blender_track` and `blender_stats` take `json: true` for one JSON object instead of text.

`tools/list` shows a core set of 27 tools by default: the build, inspect, check, render,
delivery and save/load steps, plus recipe/preset, checkpoint/restore/undo, jobs/wait and
`blender_cmd`. Set `BLENDER_AI_FIRST_MCP_TOOLS=all` to list all 62. Every tool can still be
called by name; the table above and `blender_help` name them. The core list is 12.7 KB of
JSON, all is 30 KB.

## Resources & Prompts

- **Resources**: `blender://guide` (operating guide), `blender://recipes` (starter recipes)
- **Prompts**: `blender_create_scene` (guided step-by-step workflow for a target scene)
