# Scene files (`build FILE`)

YAML or JSON. Keys, applied in this order: `frames fps render world hdri sky materials
objects camera steps shots frame post bake accept`.

```sh
python3 client.py build scene.yaml --plan   # dry run
python3 client.py build scene.yaml          # a new scene (fails as a whole: "(rolled back)")
python3 client.py build scene.yaml --add    # into the current scene
python3 client.py build scene.yaml --code   # also print the code it ran (--to F: write it)
```

## The one rule

Each entry of `objects` and `steps` is a helper call: **the first key names the helper, its
value is the helper's first argument**, every other key is a keyword argument.

```yaml
objects:
  - {add: cube, name: Box, mat: Red, loc: [0, 0, 1], rigid: {mass: 2}}   # add("cube", name="Box", ...)
  - lathe: [[0, 0], [0.4, 0], [0.4, 1], [0, 1]]                          # lathe(profile) needs name:
    name: Mug
steps:
  - {turntable: [Box], height: 0.3}       # turntable([Box], height=0.3)
  - {lights: product}                     # lights("product")
  - {focus: null, target: Box, fstop: 2.8}  # first argument (cam) left as None
```

`help NAME` shows a helper's arguments in order. Extra keys on an object: `mat`, `loc`,
`rot`, `scale`, `key: [{frame: 1, location: [...]}, ...]`, `rigid: {...}`, `collider`, `cloth`, `parent`, `follow`, `ink`.

## Other keys

```yaml
frames: 48            # or set by shots
fps: 24
render: {width: 1280, height: 720, samples: 64, engine: AUTO}
world: {color: "#20242a", strength: 0.3}     # or hdri: studio / sky: {elevation: 30}
materials:
  Floor: "#7a7a7a"                           # a color: pbr() of it
  Red: {pbr: "#c0392b", roughness: 0.3}      # or flat, toon, glass, metal, plastic, fabric ...
camera: {loc: [2.6, -3.4, 1.6], target: Mug, lens: 70}
shots:          # a camera each, one after the other
  - {name: Wide, for: 2 s, subject: Ball, framing: wide, from: front}
  - {name: Close, for: 2 s, subject: Ball, framing: close, from: three-quarter, move: push}
accept:         # tested by every check; one not met is an E
  - Ball visible
  - Ball moves
  - Ball fills 40%+ in shot 2
  - length 5 s
  - shots 2
  - no E
```

`accept` lines: `NAME visible|hidden|moves|still`, `NAME fills 10%+` (share of the picture's
width or height, not its area as `visible` gives), `NAME left of NAME`,
`length 5 s`, `shots 3`, `no E`, `no W`, `no CODE`; after them `in shot 2`, `at 24`,
`1-48`, `start`, `end`.

Examples: `examples/mug.yaml` (a still) and `python3 client.py recipe brief` (a film with shots).
