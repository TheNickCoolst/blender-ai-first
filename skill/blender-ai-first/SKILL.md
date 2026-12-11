---
name: blender-ai-first
description: >-
  Make 3D scenes, renders, product shots, turntables, animations and physics simulations
  (rigid bodies, cloth) with a headless Blender that the agent drives step by step through
  `python3 client.py`, and checks its own output (composition, dark frames, broken video)
  before delivering images, MP4 videos and .blend files. Use when the user asks for anything
  made in Blender or 3D: a render, a model, an animation, a product visualization, a title,
  a turntable, a scene from a YAML description, or to automate Blender with Python (bpy).
summary: Headless Blender for AI agents. Build, look, check, render and deliver 3D scenes and animations by command, no GUI.
version: 1.0.1
tags: [blender, 3d, rendering, animation, bpy, headless, automation, product-visualization, physics-simulation, video]
keywords: [blender, blender python, bpy, 3d modeling, 3d render, render automation, headless blender, cycles, eevee, turntable, product shot, rigid body, cloth simulation, keyframe animation, mp4, glb, gltf, fbx, usd, blender ai, blender agent, text to 3d scene]
use_cases:
  - Render a product shot or turntable video of an object without opening Blender
  - Build a 3D scene from a short brief or a YAML/JSON scene file and deliver PNG, MP4 and .blend
  - Animate objects with keyframes, cameras, rigs, rigid bodies and cloth, then check the motion by numbers
  - Model simple objects (lathe, boolean, bevel, arrays, props, terrain) with tested helper functions
  - Batch or automate Blender work from an AI agent on a server, in CI or in Docker
  - Import and convert 3D files (glTF/GLB, FBX, OBJ, USD, STL) and export them for web or games
---

# Blender for AI agents (blender-ai-first)

A Blender with no window. It runs in the background and opens a command channel; you drive
it with one shell command per step, `python3 client.py ...`, and see the scene only through
what those commands answer: short text, numbers and small pictures. Every step is small, has
a time limit, can be undone, and is checked. The project is open source (GPL-2.0-or-later):
https://github.com/TheNickCoolst/blender-ai-first

## When to use this skill

- The user wants a picture, a video or a `.blend` file of a 3D scene, model or animation.
- The user describes a scene ("a red mug on a table, soft light, 1280x720") or gives a YAML or
  JSON scene file.
- The user wants Blender automated with Python (bpy) without opening its interface.
- Not for: editing a Blender the user has open with a window (this one is headless and only
  yours), 2D image editing, or game engines.

## Setup (once per machine)

Python 3.13 gives you Blender as a pip package (`bpy`, FFmpeg included). In the user's project:

```sh
pip install "blender-ai-first[bpy] @ git+https://github.com/TheNickCoolst/blender-ai-first"
blender-ai-first init blender-work      # a work folder: client.py, the agent's guide, the MCP config
cd blender-work
python3 client.py doctor               # what works here: Blender, GPU, FFmpeg, disk
python3 client.py start                # the headless Blender, ready in about a second
```

- Another Python, or a Blender 4.2 to 5.3 that is already installed: `pip install
  "blender-ai-first @ git+https://github.com/TheNickCoolst/blender-ai-first"`, then
  `python3 client.py start --blender /path/to/blender`.
- Windows: `py -3.13` or `python` in place of `python3` if that is what the machine has.
- Run every command from inside the work folder (`cd blender-work && python3 client.py ...`
  if your shell does not keep the folder). Everything you make goes into `out/` there.
- More (Docker, macOS, no GPU, problems): `references/setup.md`.

## The rules that matter

1. `python3 client.py help` once per session, `help TOPIC` or `help NAME` when you need more.
   Trust it over what you remember of bpy: Blender 5 renamed much. `api TYPE.PROP` or
   `api find TEXT` shows the real API of this Blender.
2. Only `python3 client.py ...` talks to this Blender. Do not start Blender yourself, do not
   call operators that open a dialog or wait for the mouse: there is no window.
3. Small steps. More than a few lines of code: write them to `out/step.py`, then
   `run out/step.py`. A step that may fail half way: `run --atomic out/step.py`.
4. Look before you render, check before you deliver. Fix every `E`; read every `W` and decide.
5. Numbers before pictures: `scene`, `inspect NAME`, `visible`, `measure A B`, `track NAME`
   cost a few tokens; a picture costs more. Read each picture you make.

## Core workflow

```sh
python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"  # new scene, a step of its own
python3 client.py recipe                         # tested starting code: turntable drop wave product title cloth path ...
python3 client.py recipe turntable --to out/step.py
python3 client.py preset                         # ready looks: oak, steel, glass, studio, cinematic ...
python3 client.py preset oak --on Table          # a material on an object
python3 client.py run out/step.py                # stderr: + added, - removed, ~ moved
python3 client.py do "scene; check; look out/look.jpg --fast"   # several commands, one call
python3 client.py critique                       # composition by rules of thumb, with the fix
python3 client.py render out/frames --draft      # the motion first, half size
python3 client.py render out/frames              # full; only changed frames again later
python3 client.py video out/frames out/film.mp4
python3 client.py check out/frames --video out/film.mp4
python3 client.py sheet out/frames out/sheet.jpg # read it: check finds broken, not ugly
python3 client.py save out/scene.blend
python3 client.py report out/report.md --frames out/frames --video out/film.mp4
```

A still: `still out/shot.png` in place of render/video. A scene from a file:
`build scene.yaml --plan`, then `build scene.yaml` (format: `references/scene-files.md`).

Code in `run` has `bpy`, `math`, `random`, `Vector` and helpers such as `clear(frames)`,
`add(kind, mat, name, loc=...)`, `pbr(name, color, roughness)`, `light(...)`, `lights("product")`,
`camera(loc, target)`, `frame()`, `key(ob, frame, location=...)`, `render_setup(w, h)`. An
existing name is replaced, so a step can run again. `help` lists them all.

## When something goes wrong

- A risky series of steps: `checkpoint NAME` first, back with `restore NAME`; one step back:
  `undo`.
- Subject cut off or tiny: `frame()` or `lens_for("Name", fill=0.5)`, then `visible` for the
  share each object really covers.
- "poll() failed, context is incorrect": `op("mesh.bevel", ob, offset=0.1)` runs the operator
  with selection, active object and mode set.
- A long render: `render` hands the rest to the background by itself; `wait` (100 s at most per
  call) until done, `jobs` shows them. Meanwhile you can keep building.
- Blender crashed: `start` again names the checkpoints left. Blender will not start or EEVEE
  is very slow: `doctor`, `doctor --fix`.
- `Name.001 (copy: step ran twice?)` on stderr: you ran a step again; remove the copy.

More: `references/workflow.md` (the full loop, quality gates, background renders),
`references/commands.md` (every command and helper, as `help` prints it),
`references/troubleshooting.md`.

## Worked examples

- `examples/01-turntable.md`: a vase turning on a table, MP4 with a contact sheet; a `W` that
  is fine to keep, and a critique fix.
- `examples/02-falling-bodies.md`: a ball knocks over a stack of boxes; motion checked with
  `track`.
- `examples/03-product-shot-from-yaml.md` with `examples/mug.yaml`: a product still from a
  scene file, two YAML mistakes and their fixes, the subject made larger.
- `examples/04-shot-list-brief.md`: a three-shot film from a brief with acceptance criteria.

## Deliver

Tell the user what you made and where: the files in `out/` (pictures, `film.mp4`, `.blend`),
and the `report.md` with the check result. Do not `stop` Blender unless the user asks.
