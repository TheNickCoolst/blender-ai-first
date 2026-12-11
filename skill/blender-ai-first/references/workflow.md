# The full workflow

## Session

```sh
python3 client.py ping            # is a Blender running? (rss_mb: its memory)
python3 client.py start           # if not
python3 client.py help            # once per session: helpers, commands, topics
python3 client.py help TOPIC      # session objects modelling mesh shapes detail parts props
                                  # outdoors nature arrange materials textures surfaces nodes
                                  # light camera shots animation motion rigging characters
                                  # people physics effects render output formats compositing
                                  # check assets exchange graphics recipes script recovery blender
```

## 1. A new scene

```sh
python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"   # its own step
python3 client.py run -c "clear(48)"          # empty, 48 frames (clear(N, fps=24))
```

Start from a recipe when the scene is a common kind: `recipe` lists turntable, drop (falling
bodies), wave (rigged arm), night, product, title, cloth, fence, chain, lamps, path, and
`brief` (a scene file with shots and acceptance criteria). For a ready material, light or
style, `preset` lists oak, steel, glass, studio, cinematic, noir and golden; `preset oak
--on Table` puts a material on an object, `preset cinematic --target Subject` aims a look.

## 2. Build in small steps

- Code goes in `out/step.py`, then `run out/step.py`. One expression is the result, else set
  `result = ...`; `print()` works.
- stderr after each run: `+ added`, `- removed`, `~ N moved`. `Box.001 (copy: step ran
  twice?)` means a step ran again: names are replaced, but `.001` copies are not.
- `run --atomic` for a step that may fail half way: the scene goes back if it fails.
- `run --dry`: what it would change, then back.
- `checkpoint NAME` before risky steps, `restore NAME`; `undo [N]` takes back run steps.
- `run` stops code after 100 s (`--timeout S`); the scene stays as far as the code got.
- Several commands in one call: `do "scene; check; look out/a.jpg --fast"`; `A || B`;
  `try CMD` goes on after a failure.

## 3. Look

| Command | Answers |
|---|---|
| `scene` | objects, frames, render size, camera, in a few lines |
| `inspect NAME` | facts about objects (`*`, `?` work) |
| `visible` | share of the picture each object covers, what hides behind what |
| `measure A B` | gap or overlap per axis |
| `track NAME --step N` | position and speed over frames |
| `look out/look.jpg --fast` | the layout in solid colors, fast |
| `look out/look.jpg` | the real picture, small |
| `look FILE --views` | camera, front, side, top in one picture |
| `pick X Y` | what is at a pixel of a look picture |
| `critique` | composition score with fixes (`-` lines) |
| `preview FILE` | frames of the animation in one picture, nothing rendered |

Subject cut off or out of view: `frame()`; too small: `lens_for(name, fill=0.5)`.

## 4. Quality gate, then render

```sh
python3 client.py check                       # the scene: E must be fixed, W read and decide
python3 client.py render out/draft --draft    # the motion, half size
python3 client.py sheet out/draft out/sheet.jpg
python3 client.py render out/frames           # again later: only changed frames (--all: all)
python3 client.py video out/frames out/film.mp4
python3 client.py check out/frames --video out/film.mp4
```

- A render longer than ~80 s: the first frames render in the step, the rest in the
  background by themselves; `wait` (100 s at most each call), `jobs`. `video` waits for them.
- `render --estimate` says how long it will take. `render DIR --missing` continues a stopped
  render.
- Stills: `still out/shot.png` (`--transparent`), `thumbnail`, `social("youtube")` for sizes.
- Common `check` codes: `E accept` (a criterion of the brief not met), `E sim-explodes`,
  `E fell-through`, `W dark`, `W no-light`, `W no-animation`, `W external-file`, `W draft`.

## 5. Judge, save, report

- `sheet` and read it: `check` finds broken output, not ugly output. Judge motion from it.
- `save out/NAME.blend`; `deliver FILE` packs external files into it.
- `report out/report.md --frames out/frames --video out/film.mp4`: Markdown for the user with
  the check, pictures, scene, steps and cost.
- `history --save out/session.py` keeps the steps that worked; `replay` runs them again.
- `export out/model.glb` (obj stl ply fbx glb gltf usd usdz abc; `--web` an HTML viewer,
  `--for unity|unreal|godot|print`).

## Costs

`stats` says what the session cost in tokens. Pictures cost the most; numbers (`visible`,
`track`, `measure`, `imgstats`) cost little. `look --fast` is cheap, `look` costs a render.
