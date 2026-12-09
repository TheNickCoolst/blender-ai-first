# Example 4: a three-shot film from a brief, and a fault only the sheet shows

**Brief:** "A red ball rolls across the floor. Three shots: wide, close push-in, low angle.
Five seconds."

## Start from the brief template

```sh
python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"
python3 client.py recipe brief --to out/brief.yaml
```

The template already is that brief (edit it for another):

```yaml
fps: 24
render: {width: 640, height: 360, samples: 16, engine: AUTO}
sky: {elevation: 30}
materials:
  Floor: "#7a7a7a"
  Red: {pbr: "#c0392b", roughness: 0.3}
objects:
  - {add: plane, name: Ground, mat: Floor, size: 30}
  - add: sphere
    name: Ball
    mat: Red
    loc: [-2, 0, 0.5]
    key: [{frame: 1, location: [-2, 0, 0.5]}, {frame: 120, location: [2, 0, 0.5]}]
shots:          # a camera each, one after the other; for: seconds or frames
  - {name: Wide, for: 2 s, subject: Ball, framing: wide, from: front}
  - {name: Close, for: 2 s, subject: Ball, framing: close, from: three-quarter, move: push}
  - {name: Low, for: 1 s, subject: Ball, framing: full, from: low, focus: auto}
accept:         # every check tests these; one not met is an E
  - Ball visible
  - Ball moves
  - Ball fills 40%+ in shot 2
  - length 5 s
  - shots 3
  - no E
```

```sh
python3 client.py build out/brief.yaml --plan
python3 client.py build out/brief.yaml
python3 client.py do "storyboard out/board.jpg; check"
```
```
1 Wide  1-48, frame 24 shown
2 Close  49-96, frame 72 shown
3 Low  97-120, frame 108 shown
ok accept: 6 of 6 met: Ball visible; Ball moves; Ball fills 40%+ in shot 2; length 5 s; shots 3; no E
```

## Draft render; a long one goes to the background by itself

```sh
python3 client.py render out/draft --draft
```
```
117 of 120 frames in out/draft, 0.35 s a frame: ... the other 3 render in the background: render-1 ...
```
```sh
python3 client.py wait
python3 client.py sheet out/draft out/sheet.jpg --shots     # first, middle, last of each shot
```

## Read the sheet: all checks passed, but shot 3 is wrong

The third row of the sheet is almost black, the ball seen from below the floor. Numbers
confirm it:

```sh
python3 client.py inspect "Shot Low*"
```
```
Shot Low: camera 47.18 mm at (1.6, -8.49, -0.35)
Shot Low Target: empty at (1.6, 0, 0.5)
```

The camera is at z = -0.35, under the ground plane at z = 0. Raise it and look again:

```sh
python3 client.py run -c 'bpy.data.objects["Shot Low"].location.z = 0.2'
python3 client.py look out/low.jpg --frame 108 --fast
```

Now the ball sits on the horizon, seen from just above the floor. Render again (only changed
frames are rendered), then the full size film:

```sh
python3 client.py render out/draft --draft
python3 client.py render out/frames
python3 client.py video out/frames out/film.mp4
python3 client.py check out/frames --video out/film.mp4
python3 client.py sheet out/frames out/sheet.jpg --shots
```

The lesson: `check` finds broken output (black frames, missing files, a broken video,
criteria not met), not a wrong picture. Always read the sheet.
