# Setup

blender-ai-first is a small Python client (`client.py`, standard library only, Python 3.8+)
and a channel that runs inside a headless Blender. Blender comes either as the `bpy` module
from PyPI or as a Blender program you already have.

## Option A: everything from pip (recommended)

Needs Python 3.13 (the `bpy` 5.x wheels are built for it) on Linux x64, Windows x64 or macOS
on Apple silicon. About 400 MB download.

```sh
python3.13 -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install "blender-ai-first[bpy] @ git+https://github.com/TheNickCoolst/blender-ai-first"
blender-ai-first init blender-work
cd blender-work
python3 client.py doctor
python3 client.py start
```

`init` writes `client.py`, `CLAUDE.md` (the same rules as this skill, for Claude Code started
in that folder) and `.claude/settings.json` (lets Claude Code run `python3 client.py` without
asking). With a venv, run the client with the venv's Python, so it finds `bpy`.

## Option B: a Blender you already have (4.2 LTS to 5.3)

```sh
pip install "blender-ai-first @ git+https://github.com/TheNickCoolst/blender-ai-first"
blender-ai-first init blender-work && cd blender-work
python3 client.py doctor --blender /path/to/blender
python3 client.py start --blender /path/to/blender
```

Paths: Windows `C:\Program Files\Blender Foundation\Blender 4.5\blender.exe`, macOS
`/Applications/Blender.app/Contents/MacOS/Blender`, Linux the `blender` in the unpacked folder.
`start` takes the Blender from `--blender`, else `$BLENDER_AI_FIRST_BLENDER`, else `blender`
on the PATH: set the variable once and plain `start` works.

## Option C: from a clone, or in Docker

```sh
git clone https://github.com/TheNickCoolst/blender-ai-first && cd blender-ai-first
pip install bpy && python3 client.py start --blender "$(which python3)"

docker build -t blender-ai-first .
docker run --rm -it -v "$PWD/work:/work" blender-ai-first bash
```

In the container Cycles renders on the CPU.

## What `doctor` tells you

```
ok blender: 5.3.1, bpy module, Python 3.13.18 (tested)
ok kit: kit.py and qc.py load, 61 commands
ok video: FFmpeg built in
ok cycles: CPU with 4 cores, OpenImageDenoise; no GPU device
W gpu: software only (llvmpipe ...): EEVEE is slow here, its first frame can take 30 s; Workbench, or Cycles at low samples, renders faster
ok disk: 58.6 GB free
```

No GPU (servers, CI, containers) works: `render_setup(engine="AUTO")` picks Cycles on the CPU
then, and `look` previews with Cycles too. `start --no-gpu` forces it. `doctor --fix` repairs
the session folder and keeps a Blender whose drawing crashes from drawing.

## Agents

- Claude Code: start `claude` in the work folder; `CLAUDE.md` is read by itself. This skill
  works in any folder too.
- Cursor, Copilot, Codex, Gemini CLI, Windsurf and other agents with a shell: the commands are
  plain shell commands. Allow `python3 client.py *` in the agent's command allowlist so it
  does not ask at every step.
- Several agents at once: `start --name NAME` and `--name NAME` before each command give each
  its own Blender.
