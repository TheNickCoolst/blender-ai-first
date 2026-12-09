# Troubleshooting

| Symptom | Do |
|---|---|
| `ping` finds no Blender | `python3 client.py start` |
| Blender does not start | `doctor` (or `doctor --blender PATH`); `doctor --fix` |
| Crash on render, or EEVEE very slow | `doctor --fix`; a Blender that crashes when it draws renders with Cycles; `start --no-gpu` |
| Blender crashed | `start` names the checkpoints left: `restore NAME`. `restart`: a fresh one with the newest checkpoint (`auto`, every 10 changing steps). `start --watch` does it by itself |
| `previous step stopped: ...` | your shell killed a command; a render: `render DIR --missing` |
| `poll() failed, context is incorrect` | `op("mesh.bevel", ob, offset=0.1)`: selection, active object and mode set |
| Unsure of a bpy name (Blender 5 renamed much: Emission Color, channelbags, compositor nodes) | `api TYPE.PROP`, `api NodeType`, `api op ID`, `api find TEXT` |
| Warnings about your code on stderr | fix them: deprecated or wrong API |
| `Name.001 (copy: step ran twice?)` | delete the copy, or `undo` |
| Stale variables after a long session | `reset` (helpers stay) |
| `rss_mb` in `ping` grows step after step | data piles up: `gc` |
| Jumped-to frame shows the start of a simulation | `bake()` (or `simulate`) after every change to physics |
| Picture all black | `W no-light`: add `light(...)` or `lights("studio")`; flat materials need none |
| Subject tiny | `visible`; `lens_for(name, fill=0.5)` or `frame([name])` |
| A file outside `out/` refused | commands write only inside the work folder; `--allow-outside` before a command if the user wants it |
| Operator opens a dialog / waits for input | do not use it: there is no window |

Never `stop` Blender unless the user asks: the next agent step would have to start it again.
