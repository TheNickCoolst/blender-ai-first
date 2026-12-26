# Wave 45 Architecture Pack (`packs/wave45`)

Opt-in extension pack implementing Ideas 221–230 (Wave 45: Architecture, Interiors & Urban):

| Idea | Helper / Command | What it does |
|---|---|---|
| 221 | `floorplan()` | Multi-room 2D floorplan generator (floors + walls) |
| 222 | `roof()` | Procedural roofs (`gable`, `hip`, `shed`, `flat`) with overhang |
| 223 | `window()`, `door()` | Detailed window frames/panes/sill and hinged doors (`open=0..90`) |
| 224 | `building()` / `arch-building` | Parametric multi-story buildings with ledges and lit windows |
| 225 | `road()`, `intersection()` | Roads with curbs, sidewalks, lane dashes, and 3/4-way intersections |
| 226 | `bridge()` | Procedural `arch`, `beam`, or `suspension` bridges between two points |
| 227 | `city_block()` / `arch-city` | Urban block with varied buildings and perimeter street lamps |
| 228 | `interior_dress()` / `arch-room-dress` | Automatic room furnishing (`office`, `living`, `kitchen`, `bedroom`) |
| 229 | `curtain()`, `rug()` | Pleated curtains with rod and bordered rugs |
| 230 | `wire()` | Multi-anchor sagging 3D wire/cable polyline |

## Usage

```sh
BLENDER_AI_FIRST_EXTENSIONS=packs/wave45 python3 client.py help
BLENDER_AI_FIRST_EXTENSIONS=packs/wave45 python3 client.py arch-building --floors 5
BLENDER_AI_FIRST_EXTENSIONS=packs/wave45 python3 client.py arch-city --count 6
BLENDER_AI_FIRST_EXTENSIONS=packs/wave45 python3 client.py arch-room-dress office
```
