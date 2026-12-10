# MCP Server (`mcp_server.py`)

`blender-ai-first` includes a zero-dependency **Model Context Protocol (MCP)** stdio server so
any MCP-capable AI agent (Claude Desktop, Claude Code, Cursor, VS Code Copilot, Windsurf,
OpenAI Codex, Gemini CLI) can control headless Blender without shell access.

## Key Advantage: Inline Visual Feedback

When an agent calls `blender_look` or `blender_sheet`, `mcp_server.py` automatically attaches
the rendered JPEG/PNG as an inline base64 MCP `image` content block alongside the text output.
Vision-capable agents see the 3D scene immediately in one tool call — no extra file-read step.

## Quick Setup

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
| Discovery | `blender_help`, `blender_api`, `blender_recipe` |
| Build & State | `blender_run`, `blender_do`, `blender_build`, `blender_save`, `blender_load`, `blender_checkpoint`, `blender_restore`, `blender_undo` |
| Inspection & QC | `blender_scene`, `blender_inspect`, `blender_look` *(inline image)*, `blender_critique`, `blender_check` |
| Render & Delivery | `blender_render`, `blender_video`, `blender_sheet` *(inline image)*, `blender_jobs`, `blender_wait` |
| Escape Hatch | `blender_cmd` (any `client.py` command + optional `image_path`) |

## Resources & Prompts

- **Resources**: `blender://guide` (operating guide), `blender://recipes` (starter recipes)
- **Prompts**: `blender_create_scene` (guided step-by-step workflow for a target scene)
