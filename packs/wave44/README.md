# Wave 44–53 Starter Pack (`packs/wave44`)

Opt-in extension pack implementing the first 10 features from ideas 211–310 (Waves 44–53)
without modifying `kit.py` or `clientlib.py`:

| Idea | Command / Helper | What it does |
|---|---|---|
| 211 | `scene-tree` / `scene_tree()` | Compact hierarchy tree of collections and objects (optional `--focus`) |
| 217 | `prompt-context` / `prompt_context()` | One-line JSON/terse scene snapshot for multi-agent handoffs |
| 230 | `cable()` | Catenary-sagging 3D cable/wire curve between two points or objects |
| 233 | `array_radial()`, `array_grid()` | Linked radial and grid object arrays in world space |
| 240 | `explode_view()` | Radial exploded-view offset for assemblies (returns original locations) |
| 250 | `mat_replace()` | Global or per-collection material replacement with optional orphan purge |
| 261 | `sfx-synth` | Dependency-free procedural WAV SFX generator (`whoosh`, `pop`, `click`, `impact`, `bass_drop`, `tone`) |
| 281 | `autofix` / `autofix_scene()` | Auto-fixes non-uniform mesh scales, orphan datablocks, missing active camera (`--dry` supported) |
| 288 | `orphan-report` / `orphan_report()` | Reports unused meshes, materials, images, and lights |
| 306 | `look-preset` / `look_preset()` | Curated scene lighting/world/color-management presets (`studio_clean`, `noir`, `warm_sunset`, `clay`, `cyberpunk`) |

## Usage

```sh
BLENDER_AI_FIRST_EXTENSIONS=packs/wave44 python3 client.py help
BLENDER_AI_FIRST_EXTENSIONS=packs/wave44 python3 client.py sfx-synth whoosh out/whoosh.wav
BLENDER_AI_FIRST_EXTENSIONS=packs/wave44 python3 client.py scene-tree
BLENDER_AI_FIRST_EXTENSIONS=packs/wave44 python3 client.py prompt-context --json
BLENDER_AI_FIRST_EXTENSIONS=packs/wave44 python3 client.py autofix --dry
```
