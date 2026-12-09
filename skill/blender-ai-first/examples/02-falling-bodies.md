# Example 2: a ball knocks over a stack of boxes (rigid bodies)

**Brief:** "A heavy blue ball falls onto a stack of three crates and knocks them over."

## Build from the recipe

```sh
python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"
python3 client.py recipe drop --to out/step.py
python3 client.py run out/step.py
```

The recipe (`out/step.py`) shows the pattern for any physics shot:

```python
clear(48)
render_setup(640, 360, samples=16, engine="AUTO")
light("SUN", "Sun", 3, rot=(50, 0, 30))
world("#9fb4c8", 0.6)
ground = add("plane", pbr("Floor", "#7a7a7a"), "Ground", size=30)
collider(ground)                                  # stays, stops what falls
for i in range(3):
    box = add("cube", pbr("Crate", "#b5562f"), "Box%d" % i, loc=(0, 0, 0.5 + i * 1.02), size=1)
    rigid(box, shape="BOX")
ball = add("sphere", pbr("Ball", "#2f63b5"), "Ball", loc=(0.6, 0, 6), radius=0.45)
rigid(ball, shape="SPHERE", mass=8)
# A heavy ball: finer steps, else it sinks into the box where it hits.
bpy.context.scene.rigidbody_world.substeps_per_frame = 20
bpy.context.scene.rigidbody_world.solver_iterations = 20
camera((0, -14, 4), (0, 0, 2.8))
bake()                                            # without it a jumped-to frame shows the start
```

## Check the motion by numbers, not by eye

```sh
python3 client.py do "check; track Ball --step 8"
```
```
Ball: frame x y z bottom speed
  1 0.6 0 6 5.55
  9 0.6 0 5.45 5 1.64
  17 0.6 0 3.83 3.38 4.86
  25 0.93 -0.02 2.74 2.29 3.42
  33 1.33 -0.04 0.9 0.45 5.65
  41 1.74 -0.06 0.45 0 1.84
  48 2.1 -0.08 0.45 0 1.23
```

Read it: the ball falls straight until frame ~20, is pushed sideways when it hits the top box
(x grows from 0.6 to 2.1), and comes to rest on the ground (`bottom` 0, z = its radius 0.45).
That is the motion the brief asked for. `track Box2` shows the top crate tumbling the same way.

`check` would report `E sim-explodes` (bodies too fast or grown) or `E fell-through` (through
the ground) if the simulation broke; here it reports nothing.

## Render and deliver

```sh
python3 client.py render out/frames --draft
python3 client.py sheet out/frames out/sheet.jpg      # read: does the stack really fall?
python3 client.py render out/frames
python3 client.py video out/frames out/film.mp4
python3 client.py check out/frames --video out/film.mp4
python3 client.py save out/drop.blend
python3 client.py report out/report.md --frames out/frames --video out/film.mp4
```

After any change to the bodies, run `bake()` again (or `simulate`), else the render shows the
old simulation.
