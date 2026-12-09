# Example 4: a three-shot film from a brief, judged from the sheet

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
ok accept: 6 of 6 met: Ball visible; Ball moves; Ball fills 40%+ in shot 2 (82-100 % of width or height); length 5 s; shots 3; no E
```

## Draft render; a long one goes to the background by itself

```sh
python3 client.py render out/draft --draft
```

Over about 80 s, the first frames render in the step and the rest in the background, with a
line like `117 of 120 frames in out/draft ... the other 3 render in the background: render-1`.
Then:

```sh
python3 client.py wait                                       # until done, 100 s at most a call
python3 client.py sheet out/draft out/sheet.jpg --shots     # first, middle, last of each shot
```

(`render out/draft --draft --wait` keeps all of it in one step: here 120 frames in 45 s.)

## Read the sheet: check finds broken, not ugly

All criteria are met, and the sheet shows three clean shots: the ball small in the wide shot,
growing in the push-in, sitting on the horizon in the low shot. The low camera stands just
above the floor:

```sh
python3 client.py inspect "Shot Low*"
```
```
Shot Low: camera 47.06 mm at (1.6, -8.49, 0.15)
Shot Low Target: empty at (1.6, 0, 0.5)
```

(A camera below the ground would get `W camera-under` from `check`; move it up with
`run -c 'bpy.data.objects["Shot Low"].location.z = 0.2'`.)

One thing for you to judge: the last frame of the push-in (shot 2) cuts the ball at the right
edge. That can be the point of a push-in, or not what the user wants. `check` does not judge
taste; the sheet is where you see it. With `framing: medium` in place of `close` for shot 2 and
`build` again, the ball fits at the end of the push (`look out/p.jpg --frame 96 --fast`), and
the accept line says `Ball fills 40%+ in shot 2 (65-98 % of width or height)`.

Then the full size film:

```sh
python3 client.py render out/frames
python3 client.py video out/frames out/film.mp4
python3 client.py check out/frames --video out/film.mp4
python3 client.py sheet out/frames out/sheet.jpg --shots
```
