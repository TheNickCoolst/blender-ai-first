# Wave 46 Hard-Surface & Mechanics Pack (`packs/wave46`)

Opt-in extension pack implementing Ideas 231–240 (Wave 46: Procedural Modeling & Hard-Surface):

| Idea | Helper / Command | What it does |
|---|---|---|
| 231 | `panel_cut()` | Inset hard-surface panel lines and recessed grooves on mesh faces |
| 232 | `greeble()` | Deterministic micro-detail boxes oriented along surface normals |
| 233 | `array_linear()` | Linear array with per-step offset, rotation, and scale progression |
| 234 | `gear()`, `bolt()`, `spring()` / `hs-gear`, `hs-bolt`, `hs-spring` | Parametric mechanical parts (toothed gear with bore, hex bolt, 3D helix spring) |
| 235 | `packaging()` / `hs-packaging` | Product packaging shapes (`box`, `bottle`, `can`, `tube`) |
| 236 | `sign()`, `neon()` | Illuminated sign box and emissive 3D neon tube along points |
| 237 | `loft()`, `sweep()` | Surface skinning across profile loops and 2D-along-3D path sweeping |
| 238 | `retopo_quad()` | Voxel remesh modifier wrapper for clean topology |
| 239 | `lod()` / `hs-lod` | Automatic Level-of-Detail chain (`_LOD1`..`_LODn`) with Decimate modifiers |
| 240 | `explode_lines()` | Technical leader lines connecting original and exploded-view positions |

## Usage

```sh
BLENDER_AI_FIRST_EXTENSIONS=packs/wave46 python3 client.py hs-gear --teeth 20
BLENDER_AI_FIRST_EXTENSIONS=packs/wave46 python3 client.py hs-spring --turns 8
BLENDER_AI_FIRST_EXTENSIONS=packs/wave46 python3 client.py hs-packaging bottle
```
