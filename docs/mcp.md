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

## Available Tools (34)

| Category | Tools |
|---|---|
| Lifecycle | `blender_start`, `blender_stop`, `blender_ping`, `blender_doctor` *(supports `json`)* |
| Discovery | `blender_help` *(supports `json`)*, `blender_api`, `blender_recipe` *(supports `search`)* |
| Build & State | `blender_reset`, `blender_run`, `blender_do`, `blender_build` *(offline `plan` + `json`)*, `blender_import`, `blender_export`, `blender_save`, `blender_load`, `blender_snapshot` *(offline `summary` / `diff` + `json`)*, `blender_history`, `blender_checkpoint`, `blender_restore`, `blender_undo` |
| Inspection & QC | `blender_scene`, `blender_inspect`, `blender_measure`, `blender_look` *(inline image)*, `blender_still` *(inline image)*, `blender_diff` *(inline image)*, `blender_critique`, `blender_check` |
| Render & Delivery | `blender_render`, `blender_video`, `blender_sheet` *(inline image)*, `blender_jobs`, `blender_wait` |
| Escape Hatch | `blender_cmd` (any `client.py` command + optional `image_path`) |

## Offline Capabilities

These work without a running Blender session:

- `blender_doctor` (`json: true`) — check Blender, FFmpeg, GPU, and disk readiness.
- `blender_help` (`topic`, `json: true`) — search reference topics and helpers.
- `blender_recipe` (`search`, `recipe_name`) — discover starter recipes by keyword.
- `blender_build` (`file`, `plan: true`, `json: true`) — validate YAML/JSON scene files and inspect the build plan.
- `blender_snapshot` (`summary`, `diff: [A, B]`, `json: true`) — summarize or structurally diff saved snapshot JSON files.

## Resources, Templates & Prompts

- **Resources**:
  - `blender://guide` — operating guide (`AGENTS.md` / `CLAUDE.md`)
  - `blender://recipes` — starter recipes list
  - `blender://scene` — live summary of the active scene
  - `blender://extensions` — loaded extensions reference
  - `blender://doctor` — environment diagnostics
- **Resource Templates**:
  - `blender://objects/{name}` — inspect transform, bounds, modifiers, and materials of a named object
- **Prompts**:
  - `blender_create_scene` — step-by-step build, check, and render workflow
  - `blender_product_shot` — studio product lighting, framing, and delivery workflow
  - `blender_review_scene` — scene inspection, critique, and audit workflow

## CLI Flags

- `python3 mcp_server.py --version` — print server name and version
- `python3 mcp_server.py --list-tools` — list all registered MCP tool names
- `python3 mcp_server.py --help` — show usage summary

The stdio loop also supports JSON-RPC 2.0 batch request arrays.
