# blender-ai-first skill

A skill that lets an AI coding agent (Claude Code, Cursor, GitHub Copilot, Codex, Gemini CLI,
Windsurf and others with a shell) make 3D scenes, renders and animations in a headless Blender,
check them and deliver PNG, MP4 and .blend files. No Blender window, no add-on.

## What is in here

| File | For |
|---|---|
| `SKILL.md` | what the agent reads: when to use it, setup, the rules, the workflow, commands |
| `references/setup.md` | install with pip (Blender as `bpy`), with your own Blender, in Docker |
| `references/workflow.md` | the full loop: build, look, check, render, judge, deliver |
| `references/commands.md` | every command and helper function, as `help` prints it |
| `references/scene-files.md` | scenes described in YAML or JSON (`build FILE`) |
| `references/troubleshooting.md` | symptoms and what to do |
| `examples/` | four worked sessions with real output, and a scene file (`mug.yaml`) |

## Install

Put the folder where your agent looks for skills, for example `~/.claude/skills/blender-ai-first/`
for Claude Code, or `.claude/skills/blender-ai-first/` in a project. For agents without skill
folders, point the agent at `SKILL.md` (for example from `AGENTS.md` or a rules file).

The agent sets up the tool itself on first use (`references/setup.md`): Python 3.13 and

```sh
pip install "blender-ai-first[bpy] @ git+https://github.com/TheNickCoolst/blender-ai-first"
```

## License

The tool is open source under GPL-2.0-or-later:
https://github.com/TheNickCoolst/blender-ai-first
