# Changelog

One entry per wave, newest first, condensed from [ROADMAP.md](ROADMAP.md) (the full lists and
what was measured are there). Waves 1, 2 and 4 have no row in the roadmap table; their entries
come from its summary. Item numbers refer to the list of ideas.

## Unreleased
- Since wave 39, on `main` (PRs #160 to #171 and #172 to #175):
  - `rotate [--every N]`: a fresh session token, the old one stops at once; `--every N` rotates again after N steps that change the scene. `ping` reports `token_age_s` and `rotate_every`, `doctor` prints a `token` line, `BLENDER_AI_FIRST_ROTATE` and `BLENDER_AI_FIRST_TOKEN_AGE` set the defaults at start.
  - `diff-tokens A B [--context N] [--max-tokens N] [--json]`: a unified diff of two text files and what the change costs in tokens; no Blender needed.
  - `report FILE` can post the result to a webhook (`http`/`https` only); never raises.
  - Channel: a fuzzer (`tests/test_fuzz.py`); when a client hangs up mid-step its connection is now closed at once instead of leaving the client waiting for an answer.
  - Tests: `run_all.py --jobs N` runs files side by side; helpers `tests/coverage.py`, `tests/flaky.py`, `tests/throttle.py`, `tests/changelog.py`, `tests/perf_report.py`.
  - `.github/workflows/prompt-to-video.yml`: a prompt in, a video out as an artifact.
  - `mcp_server.py` (zero-dependency MCP stdio server with the same commands, `docs/mcp.md`), `AGENTS.md`, `GEMINI.md`, `.cursor` and `.claude` aligned, `README.en.md`.
- Blender itself is in the repository: `blender/` is the source tree of Blender v5.2.5 with the changes for the AI in it (before: a patch and files to copy into a checkout of Blender next to this one).
  - `source-build/build.sh` fetches Blender's precompiled libraries into `blender/lib/` at the commit v5.2.5 names and builds into `build_ai/`.
  - `source-build/upstream.py` compares `blender/` with the original and names every file that differs (7 changed, 7 added); `--patch` writes the changes as a patch.
  - Not copied: `tests/files/` (793 MB of data for Blender's own tests). The 360 files upstream keeps in Git LFS are ordinary files here.
- What the film left open after its first fixes (`tests/test_film_more.py`):
  - `posture()`: an `animal()` sits (on its haunches, the fore legs straight) or lies down over some frames and stays so; `"stand"` brings it up again before a `gait()`, which says so when it is asked to walk a sitting animal. Dog, cat, horse, cow, sheep, pig.
  - `crowd(motion="walk")`: they walk to and fro across the area and turn round at its border. Straight ahead for the length of the scene they left an 8 m area after seconds, through the houses beside it.
  - `check`: `W subject-lost` when the subject a `shot()` framed is out of its picture at two or more of five frames of the shot: it walks on and the camera stands.
  - `camera()` in a scene that cuts between the cameras of shots warns that it is in no picture; it became the scene's camera and nothing showed it.
  - `road()`: its top lies 3 cm over its points (as over a ground given with `on=`), so a ground at their height is not in one plane with the asphalt (z-fight). A change for scenes that put things on a road by height.
  - `figure()`: its armature keeps the volume of the skin (dual quaternions), as `animal()` does. Every figure that walked had `W volume-loss` at the shins.
  - `render --estimate`: a frame at two small sizes tells the time that grows with the pixels from the time that does not; the quarter alone times 16 said 4.4 s a frame for an EEVEE scene that takes 0.4 s. Estimates of the old kind are not learned from.
  - `concat`: with an ffmpeg program a film of five minutes (720p, music, fades) is cut in 6 s; Blender's sequencer took over four minutes, longer than a step may run. Without the program, or for another ending than .mp4, Blender cuts it as before.
  - Hints for `scene`, `context`, `C` and `D`, names a script of Blender's console has and a step here has not: `hint: scene = bpy.context.scene`.
- Found by making a five-minute film of five scenes with the tool (`tests/test_film.py`):
  - `check` no longer takes the plane of `clouds()` for the ground (every camera was `camera-under`, every object `buried` "under Clouds") nor `fog()` and `smoke()` for closed objects (every lamp in fog was `light-inside`).
  - `gait()`: the animal sets off from standing and stands again at the end. Its legs stayed where the last stride left them, bent in the air, for the rest of the film.
  - `chase(ahead=True)`: the camera goes before what it follows and looks back at its face. While an animal stands, `chase()` is behind its back, not at its side.
  - `shot()`: `side="front"` is before the subject's own front when it has one (a dog along +x, a figure turned round, a car), not always -Y of the world (a change for scenes that chose a side of the world for a turned subject: name the side of the subject now); `framing="close"` and `"extreme"` of a figure or animal are of its head, not of its belly with the head cut off.
  - `outfit()`: shirt, pants, shoes and hair on a `figure()`, which was one skin color all over.
  - `terrain(edge=0.3)`: the hills sink to the ground toward the border, so far mountains do not hang in the air as an open sheet.
  - `music()`: a WAV to lay under a film, made in Blender: chords and a slow tune in a mood (calm sad hopeful happy tense night), with rain, wind, crickets or birds.
  - `concat VIDEO ... FILE [--audio FILE] [--fade S]`: the videos of scenes that were each built, rendered and cut on their own, in one film.
  - `doctor` names the GPU of Cycles on a Mac (Metal). It said "no GPU device": the kinds were read from an enum newer Blenders fill only when asked.
- `prop()`: a kitchen: toaster, kettle, microwave, fridge, pot, pan, apple, bread, cake, pizza. Round street props (lamp_post, trash_can, planter, bollard) no longer claim a front.
- `animal()`: birds: bird (a robin), duck, chicken, with beak, legs and toes, tail feathers, a hen's comb; `gait()` walks them with short steps.
- `interior()`: the chairs of the kitchen and dining room faced away from the table, now they face it. Furniture, props, vehicles and buildings carry a `front` property (an own model: `ob["front"] = "-Y"`); `inspect` says where the front points and what is ahead; `check` warns `tipped` (tipped over, upside down), `faces-away` (a chair with its back to its table) and `faces-wall` (the front against a wall, room behind).
- `interior()`: skirting boards, window frames with crossbars and sills, a door casing, curtains on a rod; daylight from the sun through the windows and a bright sky as well as the ceiling light.
- `prop()`: eight things for outside: bench, lamp_post, mailbox, trash_can, hydrant, planter, bollard, fence.
- Extensions: `extensions/NAME.py` adds commands (`@command(...)`), `extensions/NAME.blender.py` adds helpers, with `help` entries; more folders by `BLENDER_AI_FIRST_EXTENSIONS`. See [docs/extensions.md](docs/extensions.md).
- Tests on a machine that cannot draw (`BLENDER_AI_FIRST_GPU=off`, macOS Intel nightly): what needs drawing is skipped (`skip` lines), not failed.
- `vehicle()`: car, van, truck, bike and boat in their usual sizes, each wheel its own child; `drive()` moves one along its +x or to a point, the wheels rolling without slipping.
- `report FILE`: what a session made, as Markdown for the person who asked: ready or not, the pictures and files of the folder, check, scene, steps, cost.
- `walk_to()`: a figure walks through points at the speed of its steps (feet planted), turns at corners, then stands.
- `idle()` (breathing, weight shift, looped) and `gesture()` (wave, point, cheer, nod, shake).
- `crowd()`: many `figure()`s of a few shared bodies, spaced, idle, walking or standing.
- `chase()`: a camera that follows a moving subject from behind, turning with it.
- Help topic `people`; `tests/test_people.py`.
- Outdoors, help topic `outdoors`: `building()` (storeys of windows set in, a door, flat roof with a parapet or a gable), `road()` (asphalt with a dashed middle line, raised sidewalks, follows a ground), `town()` (blocks of buildings, streets, parks, the same seed the same town).
- `weather()`: rain (streaks along their way, aslant in the wind) or snow, the air full from the first frame; `clouds()`: a cloud layer that drifts and casts shadows, no volume.
- Topic `nature`: `terrain_mat()` (ground colored by height and slope: grass, rock, snow, sand) and `landscape()` (meadow, forest, alpine, desert, island with a sea: terrain, material, trees and rocks in one call).
- tests/test_outdoors.py.
- Props, help topic `props`: `prop()` makes 23 small things of their usual sizes (mug, cup, glass, wine glass, bottle, plate, bowl, vase, book, a row of books, laptop, phone, monitor, tv, potted plant, candle, wall clock, picture frame, rug, crate, barrel, cardboard box, pillow), each one closed object with fitting materials (coffee in the mug, a lit screen); `on=` sets it on a table or shelf.
- `interior()`: a furnished room in one call: living, bedroom, office, kitchen, dining; windows and a door, furniture and props placed, a ceiling light, the camera in a corner.
- `room()` with doors or windows no longer leaves an empty material slot (check said `no-material`).
- `animal()`: dog, cat, horse, cow (spotted), sheep (woolly), pig and fish, rigged with the same bone names for all four-legged ones; `gait()` walks one along its way in a trot (diagonal legs together, tail swaying) or lets the fish swim.
- `surface()`: 22 materials by name (concrete, brick, tiles, asphalt, leather, ceramic, rubber, paper, brushed steel, rusty iron, painted metal, terracotta, marble, wood, grass, sand, snow, water, ice, velvet, carpet, gold) with their patterns and bumps.

## Wave 43: Channel, tests, agents and delivery (ideas 198 to 207, plus 209 and 210)
- Channel fuzzer `tests/test_fuzz.py`; `run_all.py --jobs N` runs test files side by side.
- Helpers `tests/coverage.py`, `tests/flaky.py` (a test three times), `tests/throttle.py` (suite under CPU load), `tests/changelog.py` (changelog from commits).
- `CLAUDE.md` variants for other agents (`AGENTS.md`, `GEMINI.md`, `.cursor`), short English `README.en.md`, MCP server `mcp_server.py`.
- GitHub Action `prompt-to-video.yml`: a prompt in, a video out.
- Idea 209: `report FILE` posts to a webhook. Idea 210: `scene --text FILE` writes the scene as text for git; `scene --diff NAME` compares with a checkpoint or such a file.

## Wave 42: Try first, then do (ideas 188 to 197, most of it)
- `look --gray` (values and dark/middle/light shares for layout checks), `run --dry` (what the code would change, then back).
- Jobs: `jobs --cancel all`, `render ... --missing` fills in what a crashed job left, priority through `BLENDER_AI_FIRST_JOB_PRIORITY`; progress while baking; `checkpoint --prune` removes checkpoints of Blenders that are gone.
- Not on `main`: `--low` for jobs and the benchmark with 24 tasks.

## Wave 41: Compare and save tokens (ideas 178 to 187, partly)
- On `main`: `imgstats --at X Y`, `scene --diff NAME`, examples under `help NAME`, errors with the fixed line (`fix:`), `vars`, `stats --budget`, `try`/`if`/`unless`/`||` in `do`.
- Missing on `main`: `--terse` and `explain`.

## Wave 40: Judging the picture (ideas 168 to 177)
- `relief()`, `reference()`, `silhouette()`, `match_camera()`: how the picture reads, the outline against a photo, the camera turned to it.
- `critique` finds clipping, one color, an empty picture and noise; `imgstats` measures noise; `check` finds `W flicker-region`; `angle A B [C]`; the target of a light or camera can be a name.

## Wave 39: Compositing looks and exchange (ideas 156 to 160, 163 to 167)
- `post(flare=, defocus=)`, `backdrop()`, `shadow_catcher()`, `shot_color()` and `shot(color=)`; checks `W defocus-twice`, `W catcher-engine`, `E backdrop-missing`.
- `export` reads back bones and shape keys, `--for unity unreal godot print`, `printable()`, `library()`.

## Wave 38: Delivery and looks (ideas 146 to 155)
- `video --prores`, `passes()` with multilayer EXR and `exr_channels()`, `camera_360()`, `stereo()`, `social()`, `product_sheet()`, `watermark()`.
- `inbetween`, `check DIR --loop`, `thumbnail`, `tone()`, `grade` with `.cube` LUTs.

## Wave 37: Text, 2D and output (ideas 136 to 145)
- Checks `E node-error`, `api NODE` and `api examples`; `title_card()`, `subtitles()`, `lower_third()`, `credits()`, `titles()`; `sheet` of a video file.
- `draw()`, `chart()`, `video` to GIF, WebM, MOV and MKV; `check --video` compares frames without titles and reads GIFs.

## Wave 36: Simulations and Geometry Nodes (ideas 126 to 135)
- `grass()`, `hair()`, `soft()` (soft bodies), `shatter()` (Voronoi pieces as rigid bodies, breakable joints).
- `simulate` command (bake; `--detach` in a second Blender, `--apply`); check `E sim-explodes`, `E fell-through`.
- `nodes_text()` and `geonodes()` (node trees as text and back), `along()` (copies along a curve).
- Recipes fence, chain and lamps; help topic effects.

## Wave 35: Script to scene (ideas 116 to 125)
- `shot()` and `shot_list()`: cameras by side, framing and move, shots in a row in seconds or frames.
- `accept()` and `criteria`: acceptance criteria kept in the scene, tested by every `check` (`E accept`).
- Commands `shotlist`, `storyboard`, `sheet --shots`; `build` reads `shots:` and `accept:`, `build --plan`.
- `recipe brief`: a scene file with a shot list and criteria to fill in.

## Wave 34: Characters and effects (ideas 106 to 115)
- `figure()` (a rigged person with a face), `expression()`, `lipsync()`, `ik()`, `auto_rig()`.
- BVH `load()` and `retarget()`; `rig()` weights vertices bone heat misses.
- Effects: `emit()` (particles), `smoke()` (smoke and fire), `water()` (Ocean modifier).
- Check `W volume-loss`; the drop recipe in finer steps.

## Wave 33: Animation tools (ideas 96 to 105)
- `walk_cycle()`, `retime()`, `layer()` (NLA), `morph()` (shape keys).
- `beats()` and `on_beat()` from audio onsets, `camera_shake()` presets, `track --csv`.
- Checks `W fast-motion`, `W camera-jerk`, `W intersect` on every frame for what moves.

## Wave 32: Cuts and motion (ideas 86 to 95)
- `lens_for()`, `focus(fstop="auto")`, `ease()`, `bounce()`, `pop()`, `fade()`; help topic motion.
- Checks `W short-shot`, `W cut-jump`, `W tilted`, `W camera-through`, `W title-safe`.

## Wave 31: Shots (ideas 76 to 85)
- `light_link()`, `exposure(every=)`, `hdri(sun=)`.
- Camera moves `dolly()`, `orbit()`, `crane()`, `handheld()` that add up; `compose()` puts the subject on a thirds, golden or center point.
- Help topic shots; check `W no-shadow`, dark and blown-out frames name the stops to fix.

## Wave 30: Look development (ideas 66 to 75)
- `texture_set()` (downloaded map sets into a material), `palette()`, `nodes()` (node trees from text, parsed, never run).
- `kelvin()` and `col("3200K")`, `lights(ratio=)`, `time_of_day()`, `fog()`.
- Checks `W albedo`, `W uv-stretch`, `W no-bloom`; `run_all` reruns a file whose Blender crashed once.

## Wave 29: Shape fixes and materials (ideas 56 to 65)
- `symmetrize()`, `lowpoly()`; `boolean()` says when nothing is left or the surface tears.
- Materials `glass()`, `metal()`, `plastic()`, `fabric()`, `skin()`, `cel()`.
- Surfaces `wood()`, `marble()`, `rust()`, `decal()`, `bake_textures()`.

## Wave 28: Build and arrange (ideas 46 to 55)
- `scatter()` (Geometry Nodes past 300 copies), `align()`, `distribute()`, `fit_inside()`, `bisect()`.
- Parts `pipe()` and `furniture()`; nature `plant()`, `from_heightmap()`; `from_svg()`.

## Wave 27: Modelling helpers (ideas 36 to 45)
- `bevel()`, `subdivide()`, `solidify()`, `decimate()`, `remesh()`: modifiers in world meters, safe to run again.
- `text(bevel=, font=, mesh=True)`; parts `room()`, `stairs()`, `terrain()`, `rock()`.
- Fixed: checkpoint and restore could read freed data and end Blender; a 4.x step waits until every channel thread sleeps; `jobs --cancel` on another machine.

## Wave 26: Speed (ideas 29 to 35)
- `kit.py` and `qc.py` compiled once and cached (`kit-cache/`): first command after `start` 125 to 55 ms.
- Warm-up at the first idle moment: first `look --fast` 609 to 101 ms (5.3).
- `render --draft`, `render --changed`, `render --estimate` learning from `renders.jsonl`, `render --detach A,B` over ssh.
- Fixed: rare segfaults of Blender 4.x in the suites.

## Wave 25: Channel, security, robustness (ideas 19 to 28)
- The channel is a Unix socket (mode 600) where there are such, else 127.0.0.1; oversized requests, too many connections and wrong tokens are refused.
- `start --watch`, `restart`, checkpoint `auto` every 10 steps, memory warnings, `gc`, `history`, `replay`, `--name NAME`.
- `start --sandbox` (audit hook); `render` hands frames past about 80 s to the background.

## Wave 24: Compatibility and platform (ideas 11 to 18)
- Nightly CI against Blender's daily builds and on Windows on ARM.
- `doctor` names what older versions lack; `doctor --fix`; Cycles stands in where Blender cannot draw (`start --no-gpu`).
- `render_setup(device="GPU")`; client.py needs Python 3.8 and says so; `noui.py` measured and removed.

## Wave 23: Blender 4.2 to 4.5, Windows, macOS
- Blender 4.x: channel threads sleep while a step runs, SIGALRM every 0.25 s keeps time limit, stop and progress.
- Many API differences of 4.x and Python 3.11 handled.
- CI on Linux, Windows and macOS (bpy 5.3) and Linux with 4.5 and 4.2; Mesa llvmpipe on Windows.

## Wave 22: First ten of the 200
- Real-agent benchmark `tests/agent_bench.py` (`claude -p`); visual regression `tests/test_visual.py`.
- `recipe NAME`, `critique`, `build scene.yaml`; client start halved (`clientlib.py`).
- pip package, Dockerfile and `init`; `engine="AUTO"` as the default, qc `toon-cycles`.

## Wave 21: Roadmap gaps
- `pick X Y`, `look --views`, `look --shading`, `engine='auto'`, `append()`, `progress()` of long steps.
- qc `z-fight`, `intersect` (moving only), `mesh-health`, `tiny-subject`.

## Wave 20: Evaluation
- Scene briefs as a benchmark, scripted agent runs measuring success, tokens and time.
- A hint when a helper is called through a variable; independent final verification.

## Wave 19: Compatibility
- Missing GPU context reported; Blender 5.2 and 5.3 (undo history, compositor node group, Glare bloom).
- Windows and macOS install paths, `doctor`, a crash hint on GPU errors.

## Wave 18: Parallel
- Frames split across several headless Blenders, merged in order.

## Wave 17: Recovery
- Crash recovery at `start`, detached renders with `jobs` and `wait`, live progress of long steps.

## Wave 16: Tokens
- `do "cmd; cmd"` batches; every command's output measured and cut.
- `look --crop`, `look --shading`.

## Wave 15: Verification
- `visible`, `imgstats`, `diff A B`, `pick X Y`, `measure A B`, `look --views`.
- qc `duplicate`, `floating`, `sunk`, `intersect`, `z-fight`, `mesh-health`, `light-inside`, `size-outlier`, `clip`, `cut-off`, `leaves-view`, `tiny-subject`.

## Wave 14: Assets
- `import FILE --size --ground`, `export FILE` with a round trip, `append`.
- `deliver` (pack, relative paths, manifest); qc `external-file`.

## Wave 13: Compositing
- `post(bloom, vignette, grain, contrast)` with the 5.x compositor.

## Wave 12: Output
- `still FILE`; transparency, motion blur, denoise, time limit; `video --fps --crf --audio`.
- `render --estimate`, engine benchmark and `engine='auto'`, `gpu()`; qc `slow-render`, `transparent-video`.

## Wave 11: Physics
- `rigid()`, `cloth()`, `collider()`, `bake()`; frame jumps show the baked state.
- qc `sim-unbaked`, `sim-range`.

## Wave 10: Rigging
- `rig(ob, bones)` with automatic weights, `pose()`; qc `unweighted`.

## Wave 9: Animation
- `fcurves()`, `loop()`, `shake()` on 5.x channelbags; `track NAME` numbers per frame.
- qc `motion-ends`, `keys-outside`.

## Wave 8: Light and camera
- `lights(style, target)` sized to the subject, `aim()`, `focus()`, `turntable()`, `follow()`.
- `frame(frames='all')`, `exposure()`.

## Wave 7: Materials
- `nodes NAME` as text, `link("A.out -> B.in")`, image textures.
- `hdri(name)` from Blender's studio lights, `sky()`; qc `no-uv`.

## Wave 6: Modelling
- `op()`/`ctx()` context-safe operators, `apply()`, `uv()`, `edit(ob)` with bmesh, `mesh(verts, faces)`.
- `boolean()`, `lathe`/`extrude`/`tube`, bundled node-group assets, linked `dup()`, `place_on()`.

## Wave 5: Discovery
- `api` (properties, defaults, enums, node sockets, operator parameters, find, deprecated).
- Rename hints and did-you-mean for keys; `help TOPIC` with a core-only reference.
- `undo [N]`, `run --atomic`, scene diff after `run`.

## Wave 4: GUI layer
- Blender's own GUI layer stripped at startup (removed again in wave 24: measured, it gave nothing).

## Wave 3: Bugs
- Output format forced to PNG; video size from the frames, even sizes; only frames of the range in video and sheet (qc `extra-frames`).
- A killed client cancels its step; `run`'s default timeout under the agent's 120 s; restore finds checkpoints of a crashed Blender.
- Fixes to `world()`, `frame()`, `key()`, linked images, look scaling, world positions; an end-to-end scene only through `client.py`.

## Wave 2: Headless server
- Headless server, `start`/`stop`, sessions, checkpoints, timeout.
- `frame`, `inspect`, `look --fast`; rounds on server, client, kit and qc.

## Wave 1: AI only
- Patch, window, overlay, labels and demo removed: Blender for an AI only.
