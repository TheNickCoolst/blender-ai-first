# Example 1: a turntable video of a vase

**Brief from the user:** "Make a short turntable video of a blue ceramic vase on a wooden
table, 640x360."

Everything below ran on Blender 5.3.1 (bpy from pip, CPU only, no GPU). The answers are the
real ones, shortened where marked.

## 1. A new scene and tested starting code

```sh
python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"
python3 client.py recipe turntable --to out/step.py
```

`out/step.py` now holds:

```python
clear(48)
render_setup(640, 360, samples=16, engine="AUTO")
hdri("studio")
table = add("cylinder", pbr("Wood", "#6b4a2e", roughness=0.6), "Table", radius=1.2, depth=0.1)
vase = lathe("Vase", [(0, 0), (0.35, 0.02), (0.45, 0.35), (0.22, 0.85), (0.3, 1.15), (0, 1.15)],
             pbr("Glaze", "#2c6e8f", roughness=0.15))
place_on(vase, table)
turntable([vase], height=0.35)
frame(["Vase", "Table"], frames="all")
```

Change colors, sizes or the profile here if the brief asks for it, then run it:

```sh
python3 client.py run out/step.py
```
```
+ Camera Target, Table, Turntable, Vase; - Cube, Light; ~ 1 moved; + material Glaze, Wood; ...
```

## 2. Look, with numbers first

```sh
python3 client.py do "scene; check; look out/look.jpg --fast"
python3 client.py critique
```
```
frames 1-48 at 24 fps, now 1; render 640x360 cycles; camera Camera
Table mesh at (0, 0, 0)
Vase mesh at (0, 0, 0.05)
...
out/look.jpg 480x270
composition 8/10 at frame 1 (320x180): 1 to fix
- the subjects (0.31) hardly stand out from around them (0.3): a rim light, a darker background or a color that differs
```

Read `out/look.jpg` (open the picture). The critique line starting with `-` is a fix to make.
Add a rim light behind the vase and ask again:

```sh
python3 client.py run -c 'light("AREA", "Rim", 400, loc=(0, 3, 3), target="Vase")'
python3 client.py critique
```
```
composition 10/10 at frame 1 (320x180): nothing to fix
```

## 3. Motion first, cheaply; then the real frames

```sh
python3 client.py check
python3 client.py render out/frames --draft      # half size: 48 frames in 8 s here
python3 client.py render out/frames              # full size: 31 s here
python3 client.py video out/frames out/film.mp4
python3 client.py check out/frames --video out/film.mp4
```
```
W dark: very dark frames: 9-16, 34-41 (mean 0.09: about +5.0 stops, exposure() or more light)
```

A `W` is a hint: decide. Make a contact sheet and read it:

```sh
python3 client.py sheet out/frames out/sheet.jpg
```

The sheet shows the vase well lit in every frame; the dark frames are where the camera faces
the dark side of the studio HDRI behind it. That is fine for a turntable, so keep it and say so
in the report. (To change it: `world("#2a2f36")` in place of the HDRI, or `exposure()`.)

## 4. Deliver

```sh
python3 client.py save out/turntable.blend
python3 client.py report out/report.md --frames out/frames --video out/film.mp4
```
```
wrote out/report.md: 3 steps, 2 problems, 2 pictures
```

Tell the user: `out/film.mp4` (2 s, 640x360), `out/sheet.jpg`, `out/turntable.blend`, and the
two warnings with why they were kept (dark background frames; `external-file`: the HDRI lives
outside the folder, `deliver FILE` packs it into the .blend if the file must travel).
