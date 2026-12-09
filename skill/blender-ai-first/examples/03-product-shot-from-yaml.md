# Example 3: a product still from a scene file

**Brief:** "A red ceramic mug on a light seamless backdrop, studio light, 1280x720 PNG."

A scene file keeps the whole shot in one place, so it can be changed and built again. The
finished file is `mug.yaml` next to this one: copy it into the work folder as `out/mug.yaml`.

## Plan, then build

```sh
python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"
python3 client.py build out/mug.yaml --plan  # a dry run: what it would build
python3 client.py build out/mug.yaml
```
```
built out/mug.yaml: 12 helper calls
+ Camera Target, Fill, Floor, Key +2 more; - Cube, Light; ~ 1 moved; + material Backdrop, Glaze; ...
```

`build out/mug.yaml --code` prints the helper calls it ran, a good start for `out/step.py` when the
scene needs more than the file format offers.

## Two mistakes worth knowing (a failed build changes nothing: "(rolled back)")

1. Each entry's first key is the helper, its value the helper's **first argument**. `lathe`'s
   first argument is the name, so this was wrong:

   ```yaml
   - lathe: Mug
     profile: [[0, 0], ...]
   ```
   ```
   ValueError: objects[1] (lathe): lathe('Lathe', 'Mug', mat='Glaze'): not enough values to unpack
   ```
   Right: `- lathe: [[0, 0], ...]` with `name: Mug` as a key of its own.

2. A step's value is the first argument too, the rest are keywords. `focus(cam=None, target=...)`:

   ```yaml
   - {focus: {target: Mug, fstop: 2.8}}      # wrong: the dict becomes cam
   - {focus: null, target: Mug, fstop: 2.8}  # right
   ```

`help NAME` shows each helper's arguments in order.

## Make the subject big enough

The first version used `{frame: [Mug], margin: 0.25}`. Numbers showed the mug too small:

```sh
python3 client.py visible
```
```
Floor 95.45%, Mug 2.82%; background 1.73%
```

`lens_for` zooms (the camera stays) until the subject fills a share of the width:

```yaml
steps:
  - {lights: product}
  - {lens_for: Mug, fill: 0.45}
  - {focus: null, target: Mug, fstop: 2.8}
```
```
Floor 84.03%, Mug 8.32%; background 7.66%
ok accept: 3 of 3 met: Mug visible; Mug fills 15%+; no E
```

## Deliver a still

```sh
python3 client.py still out/mug.png       # full size, the real render
python3 client.py imgstats out/mug.png     # brightness, contrast, clipping as numbers
python3 client.py save out/mug.blend
```

Read `out/mug.png` before you hand it over. `accept:` in the file turns the brief into checks:
every `check` tests them and a criterion not met is an `E`.
