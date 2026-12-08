"""Helper kit that client.py loads into Blender, so the agent does not have to send it.

The helpers run in a namespace of their own and are copied into the one the agent's code runs
in. So a variable of the agent with the name of a helper (`col`, `key`, `camera`) costs it that
one helper and breaks nothing else. REFERENCE below is what the agent reads to use them: its
core in every session (`client.py help`), a topic or one entry when it needs them. Keep the core
short: it is the price of the kit in every session. Only general helpers belong here, nothing
that is made for one scene.

An agent often runs a step again after an error. So a helper that is given a name that exists
replaces or rebuilds what has it, and the scene does not fill up with copies (Box.001).

This file holds REFERENCE and the core helpers. The others are in kit_*.py by area, loaded after
this one into the same namespace, in the order of BLENDER_SIDE in clientlib.py: a part calls the
helpers of this file and of the other parts as its own. A new helper goes into the part of
its area, its entry into REFERENCE here.
"""

# What `client.py help` prints, read from here without running this file. First the core, which
# the agent reads in every session: keep it short, tests/test_help.py holds its budget. Then the
# topics, each from a line "## NAME: what it holds" on; `help NAME` prints one. In a topic, a
# line with two spaces in front starts the entry of a helper (its signature as in its def, then
# at least three spaces and what it does) or of a command (its arguments as in client.py);
# lines with more spaces go on with it, `help NAME` prints that entry alone. Lines at the left
# are notes of the topic. Every helper and every command has one entry, the core's line of
# commands is made from them. A new helper or command: an entry in the topic of its area. A
# topic without entries is not listed in the core yet.
REFERENCE = """\
`run` code has bpy, math, random, Vector and these helpers. One expression returns its value,
else set `result = ...`; print() works. Paths: relative to your folder.
Colors: "#rrggbb", sRGB (r, g, b) 0-1 or "3200K". rot= in degrees, else as in bpy.
An existing name is replaced, a material rebuilt: steps can run again. A helper's name you
assign is yours (back: key = _aif["key"]).
  clear(frames=1, fps=24)   remove all objects and unused data, set the frame range
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, **op)   new mesh object;
      kind: plane cube circle sphere ico cylinder cone torus monkey grid
  flat(name, color)   toon(name, base, shadow)   pbr(name, color, roughness=0.5, metallic=0)
      materials: unlit; lit and shadow color, needs a light; lit
  light(kind, name, energy, loc=(0,0,0), target=None)   kind: SUN POINT SPOT AREA
  world(color, strength=1)   background color
  camera(loc, target, lens=35)   scene camera, looks at target; frame() fits all
  key(ob, frame, location=(0,0,2), rot_z=90, interp="LINEAR")   keyframe the values
  render_setup(width, height, samples=32, engine="AUTO")   AUTO: EEVEE on a GPU, else CYCLES
## session: the Blender, your code, files
  help [TOPIC|NAME ...]   the core; a topic; the entry of a helper or command
  run [FILE|-c CODE] [--timeout S] [--full] [--atomic] [--quiet]   your Python code in
      Blender, from FILE, CODE or stdin (FILE - or none); stopped after S seconds (100, 0:
      never); --full: long output is not shortened; --atomic: if it fails or is stopped, the
      scene goes back to how it was before; stderr says what it changed: + added, - removed,
      ~ moved, Box.001 copies (did it run twice?); --quiet: not that
  stats [--reset] [--by-command]   what this session cost you so far; --reset: then count from
      zero; --by-command: which commands cost what
  do "CMD; CMD ..."   several commands in one call: one process and connection, and you write
      python3 client.py once; stops at the first that fails
  save FILE   save the scene as a .blend file
  api NAME [--grep TEXT] [--full] | api op ID | api find TEXT   the bpy API of this Blender,
      not as remembered: TYPE[.PROP] (Scene.eevee), a node type's inputs, an op's parameters;
      find: where a name is (properties, sockets, ops); enum items that really work
--pid N or --name NAME before a command talks to that Blender (start --name NAME: several).
Warnings about your code come on stderr: fix them, they mean deprecated or wrong API.
## objects: make, copy, place and remove objects
  clear(frames=1, fps=24)   remove all objects and unused data, set frames 1 to `frames`
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, smooth=None,
      ink_width=None, shadow=None, **op)   new mesh object; kind: plane cube circle sphere
      ico cylinder cone torus monkey grid; scale: a number or (x, y, z); smooth: True, False
      or degrees, sharper edges stay (cylinder, cone: 30); ink_width: an outline;
      shadow=False: casts none; **op goes to the mesh operator (size=, radius=, depth=, ...)
  text(body, mat, name=None, loc=(0,0,0), rot=(90,0,0), size=1, extrude=0.05,
      align="CENTER", bevel=0, font=None, mesh=False)   3D text centered on loc, read from
      -Y; bevel: round edges; font: a .ttf/.otf file; mesh: a mesh object (for modifiers)
  finish(mat, smooth=True, name=None)   give the object a bpy.ops ..._add() just made the
      material, smoothing (as in add) and name; returns it
  parent(child, parent)   child keeps its place in the world; parent None: unparent
  delete(pattern)   remove the objects matching ("Tree*"; or objects, a list) and their unused
      data; returns how many
Helpers that make something return it. Copies at random, on a ground or a circle; objects
lined up, spaced, fitted: help arrange.
## modelling: the shape of objects
  modifier(ob, kind, name=None, **settings)   add a modifier, or set the one of that name:
      modifier(ob, "BEVEL", width=0.1); kind as in bpy or as Blender shows it ("Array");
      returns it
  apply(ob, transform=True, modifiers=False)   bake into the data, the look stays; transform:
      True rotation and scale, "all" location too; modifiers: True (those that render, in
      order) or names
  boolean(ob, cutter, op="DIFFERENCE", apply=False)   Boolean modifier named after the cutter,
      op UNION INTERSECT too, the cutter hidden; apply: baked in, cutter removed; says when
      nothing is left or the cut leaves holes
  join(objects, name=None)   join into the first one; returns it
  separate(ob, by="LOOSE")   split into objects: LOOSE parts, MATERIAL, SELECTED; returns all
      parts, ob first
  dup(ob, loc=None, rot=None, scale=None, linked=True, name=None)   copy sharing the mesh
      (linked=False: its own), placed as given
  place_on(ob, target=None, gap=0.0)   move ob up or down until its lowest point rests on the
      target (first over its middle if not over it), else on what is below it, else z=0;
      a sphere added at z=0 is half sunk
  bisect(ob, point=(0,0,0), normal=(0,0,1), keep="below", fill=True, other=None)   cut at a
      plane: keep "below", "above" or "both" (the rest a new object); fill closes the cut
Mesh data, bmesh, UV, origin, bpy.ops without a context error: help mesh. Round edges,
fewer faces, symmetry: help detail. Rooms, stairs, pipes, furniture: help parts. Trees,
terrain, rocks: help nature.
## mesh: mesh data, bmesh, UV, origin; bpy.ops without "poll() failed, context is incorrect"
  mesh(name, verts, faces=(), edges=(), mat=None, loc=(0,0,0))   object from vertices and
      faces (lists of vertex indices), checked; closed shapes get outward normals
  edit(ob)   with edit(ob) as bm: bmesh of the mesh, written back after the block, closed parts
      with outward normals; no operator, any mode
  uv(ob, method="smart", **params)   UV unwrap: smart cube cylinder sphere unwrap; params go to
      its uv operator (uv.smart_project ...)
  origin(ob, where="BOTTOM")   move the origin, not the shape: BOTTOM, CENTER of its box,
      GEOMETRY (mean of the vertices) or a point (x, y, z) in the world
  op(name, /, objects=None, mode=None, select_all=True, **params)   run any operator
      ("uv.smart_project", params its own) where its poll passes: objects (names too)
      selected, the first active, in mode (None: EDIT for mesh. uv. curve. armature., else
      OBJECT), in EDIT all selected unless select_all=False; all comes back after, also on
      error; returns the active object
  ctx(objects, mode="OBJECT", select_all=True)   the same for several operators:
      with ctx(ob, "EDIT"): bpy.ops.mesh.inset(thickness=0.1); ...
The data API needs no context: prefer it where there is one (ob.location, modifiers, bmesh).
## shapes: solids from a few numbers, Blender's node groups, array, mirror
  lathe(name, profile, mat=None, segments=32, loc=(0,0,0), angle=360, rot=(0,0,0))
      profile [(r, z), ...] turned around Z: vase, glass, column; closed where r is 0; a
      profile that ends where it starts: a ring; normals out, smooth, UVs
  extrude(name, outline, depth, mat=None, loc=(0,0,0), bevel=0, rot=(0,0,0))   closed prism:
      outline [(x, y), ...] filled, z 0 to depth; [outer, hole, ...] for holes; bevel:
      rounded edges (a Bevel modifier)
  tube(name, points, radius, mat=None, closed=False, segments=12, smooth=True)   closed
      mesh along [(x, y, z), ...] or a curve object: cable, pipe, handle; smooth: round
      bends through the points, False: straight, mitered corners
  curve(name, points, mat=None, closed=False, smooth=True)   curve through the points, a
      path; smooth: Bezier, False: straight lines
  essentials(name=None, target=None, **inputs)   node group Blender ships (Curve to Tube,
      Scatter on Surface, Bloom ...), appended once; on an object a modifier, on a node
      tree, material or scene a node; inputs by socket name (profile_resolution=12);
      essentials(): the names
  array(ob, count, offset=(1,0,0), relative=True, merge=False)   Array modifier: offset in
      sizes of ob or (relative=False) meters; merge: weld copies that touch
  mirror(ob, axis="X", bisect=False)   Mirror modifier at the origin, axis "X", "XY" ...;
      bisect: cut at the plane first
Run again, each changes what has its name: no copies.
## detail: round edges, subdivide, thickness, fewer faces, remesh, symmetry
  bevel(ob, width=None, segments=3, angle=30)   round the edges sharper than angle (degrees);
      width in meters, None: 5 % of the thinnest side; smooth, flat sides stay flat
  subdivide(ob, levels=2, simple=False, render=None)   smoother, each level 4 times the
      faces; render: the levels in renders (None: the same); simple: the shape kept
  solidify(ob, thickness=0.02, offset=-1, even=True)   a surface made thick (meters); offset
      -1 behind the normals, 1 in front, 0 both ways
  decimate(ob, ratio=None, faces=None)   fewer faces, the shape kept: ratio of the triangles
      kept, or about faces triangles; the modifier's face_count says how many
  remesh(ob, voxel=None, smooth=True)   one closed surface of even faces, voxel meters (None:
      1/64 of the longest side): overlapping parts become one
  lowpoly(ob, faces=None, ratio=0.3)   the low-poly look: decimate to about faces (or ratio),
      every face flat; returns the modifier
  symmetrize(ob, axis="X", keep="+")   the mesh the same on both sides of its own axis: the
      + half copied onto the - side ("-": the other way); changes the mesh
Each is a modifier, returned and set again when run again. Sizes are meters in the world (an
uneven scale goes into the mesh first); past 2 million faces an error says what fits.
## parts: rooms, stairs, pipes, furniture
  room(width=4, depth=4, height=2.6, wall=0.15, doors=(), windows=(), mat=None, floor=True,
      ceiling=False, name="Room", loc=(0,0,0))   walls round width x depth inside, on loc;
      doors [(side, along, w, h)], windows [(side, along, w, h, sill=0.9)]; side N S E W
      (+y -y +x -x), along: from the wall's middle (x on N S, y on E W); floor, ceiling:
      True, False or a material; returns the walls, floor and ceiling their children
  stairs(steps=10, width=1, rise=0.18, run=0.28, mat=None, name="Stairs", loc=(0,0,0),
      rot_z=0)   solid stairs up along +y from loc, centered on x; the top at steps * rise
  pipe(name, points, radius, mat=None, bend=None, wall=0, flanges=False, segments=16)
      straight runs through the points, round elbows of bend (None: 3 * radius); wall:
      hollow, open ends; flanges: rings at the ends and at each elbow
  furniture(kind=None, mat=None, soft=None, name=None, loc=(0,0,0), rot_z=0, width=None,
      depth=None, height=None)   table desk chair stool shelf bed sofa cabinet lamp in their
      usual sizes, front toward -y, on loc; soft: cushions, mattress; furniture(): the sizes
Run again: replaced.
## nature: trees, terrain, rocks, ground from a picture
  plant(height=4, kind="leafy", seed=0, bark=None, leaves=None, name="Tree", loc=(0,0,0))
      a tree: "leafy" or "pine", standing on loc, exactly height tall; bark, leaves:
      materials
  terrain(size=20, height=2, seed=0, detail=64, roughness=0.5, mat=None, name="Terrain",
      loc=(0,0,0))   hills: size x size meters, detail squares a side, z 0 to height;
      roughness 0 smooth to 1 rugged; UVs
  rock(size=1, seed=0, detail=3, roughness=0.4, mat=None, name="Rock", loc=(0,0,0))   a
      stone size long, flat base resting on loc; detail 1 to 5
  from_heightmap(image, size=20, height=2, detail=128, mat=None, name="Heightmap",
      loc=(0,0,0))   ground from a picture: white high, black low; size along its longer
      side; UVs over it
Stones or trees on it: scatter(ob, n, on=ground), help arrange. The same seed makes the same
shape, another seed another one. Run again: replaced.
## arrange: copies at random or on a circle, line up, space, fit
  scatter(ob, count, area=None, seed=0, scale=(0.8,1.2), rot_z=True, z=None, on=None,
      spacing=None, align=False)   ob and count-1 linked copies at random: in area (x0, x1,
      y0, y1; -5 to 5) at z, or on the surface of on, base down; spacing: meters apart;
      align: along the surface; past 300 on a surface instances by Geometry Nodes (ob hidden,
      the modifier returned)
  ring(ob, count, radius, center=(0,0), face=True)   ob and count-1 linked copies on a
      circle, turned along it; returns them
  align(objects, axis="X", to="min", target=None)   line up by their boxes: to "min"
      "center" "max"; axis "X", "XY"...; target: a number, an object, None: the first
  distribute(objects, axis="X", gap=None)   even gaps between their boxes, first and last
      stay; gap: meters, from the first on
  fit_inside(ob, container, margin=0, keep_ratio=True)   scale and move ob into an object's
      box, two corners or a size (x, y, z) around it
  along(ob, path, count=None, spacing=None, align=True, base=False, name=None)   copies of ob
      on the curve path: count, or one each spacing m; align: turned with it, up stays up;
      base: their bottoms on it (posts); Geometry Nodes, ob hidden; returns their holder
objects: objects, names or patterns ("Chair*"). scatter and ring run again replace their
copies.
## materials: colors and materials
  col(color)   linear (r, g, b) for bpy, from "#rrggbb", "#rgb", sRGB (r, g, b) 0-1 or "3200K"
  flat(name, color, strength=1)   material with one unlit color
  toon(name, base, shadow, split=0.35)   two flat colors, lit and shadow; needs a light
  pbr(name, color, roughness=0.5, metallic=0, emission=None, strength=1)   lit material
      (Principled BSDF); emission: it glows in that color
  gradient(name, stops, axis="Y")   unlit gradient across the object along axis; stops:
      [(position 0-1, color), ...]
  ink(ob, width=0.03)   dark outline around a mesh object; again: the new width
  cel(ob, color, shadow=None, outline=0.02, split=0.35)   cartoon look: toon() colors as its
      material, an ink() outline (0: none); shadow None: the color darker
  glass(name, color="#ffffff", roughness=0, ior=1.45)   clear or tinted, frosted by roughness
  metal(name, color="silver", roughness=0.25)   silver gold copper brass iron steel aluminium
      chrome, or a color
  plastic(name, color, roughness=0.35, coat=0)   coat: clear lacquer on top, 0 to 1
  fabric(name, color, roughness=1)   cloth: soft sheen, no shine
  skin(name, tone="#e0ac8a", roughness=0.45)   light under the surface, red at the edges
  material(name)   (material, node tree) with the tree emptied, to build your own nodes
A material made again with its name is rebuilt in place, its objects keep it. A helper's
mat takes a material, the name of one, or a color: "#c0392b" gets a pbr() of it.
## textures: image files and patterns into a material
  texture(mat_or_name, path, kind="color", projection="UV", scale=1.0)   image file into the
      material: kind color, roughness metal normal bump alpha (read as data); projection
      BOX needs no UV map; a name makes a white pbr() first; returns the material
  noise(mat, scale=5, detail=2, colors=("#ffffff", "#000000"), into="color")   cloudy noise:
      dirt, rock; into: color roughness metal bump alpha; colors may be numbers (0.2, 0.8)
  voronoi(mat, scale=5, colors=("#ffffff", "#000000"), into="color")   cells, first color in
      the middle of each
  checker(mat, scale=5, colors=("#ffffff", "#000000"), into="color")   checkerboard
  bricks(mat, scale=2.5, colors=("#a04a32", "#7c3a2a"), mortar="#c8c0b0", into="color")
      bricks in level rows on walls and floors; into="bump": sunk mortar
  stripes(mat, scale=5, colors=("#ffffff", "#000000"), into="color", axis="Z")   bands of the
      colors along axis (X Y Z, "XY", or (x, y, z))
  texture_set(mat, files, projection="UV", scale=1.0)   a downloaded set of maps: a folder,
      or the start of the names ("tex/Wood049_2K"); each map by its name (color diff,
      roughness, metalness, normal, height disp, opacity); returns {kind: path}
Patterns sit on the object (they move with it, no UV map needed); scale: per unit of the mesh.
A texture again into the same input replaces the one before.
## surfaces: wood, marble, rust, decals, baked textures, palettes
  wood(mat, scale=3, colors=("#c8996b", "#8a5a35"), distortion=4, into="color")   growth
      rings along the X of the mesh, scale per unit
  marble(mat, scale=1, colors=("#f2efe9", "#4e4943"), veins=0.5, into="color")   stone with
      veins of the second color; veins 0 thin to 1 wide
  rust(mat, amount=0.5, color="#8b4a2b", scale=3)   rust patches over what the material is,
      rough there; amount 0 to 1, 0 takes it away
  decal(target, image, at, size=0.5, name="Decal")   a picture stuck on the surface of target
      nearest the point at, upright, its alpha see-through; a child of target
  bake_textures(ob, folder="out/textures", size=1024, kinds=("color", "roughness",
      "normal"))   its materials into PNG files (Cycles; a UV map made if none) and the
      material "Name baked" of them, for export; returns {kind: path}
  palette(name="warm", n=5, harmony="analogous")   n colors that go together, "#rrggbb":
      warm cool pastel earth neon ocean forest sunset gray, or around a color "#rrggbb" by
      harmony analogous complementary triadic split shades
Patterns as in help textures: mat is a material, an object's or a name; again replaces.
## nodes: node trees written as text
  nodes(target, text, clear=True)   a node tree from lines  name = Type(input=value, ...);
      target: a material (or its name), a world, an object's material, a node group;
      clear: emptied first; returns {name: node}
  geonodes(ob, text, name="Nodes")   a Geometry Nodes modifier from text as nodes() reads it:
      i = Input() is ob, Output(...) what it becomes; an object input takes a name
  nodes_text(target)   a node tree as the text nodes() builds again (an object: its Geometry
      Nodes, else its material): read it, change it, build it; red links as # red: lines
api NodeType: the node as a line of text; api examples: Geometry Nodes trees, tested.
Type: a short name (Noise Principled ColorRamp Mix Math Bump Image Coords Output) or the
bl_idname. Inputs by name, spaces as _ (Base_Color=), or in order. A value is a number,
(x, y, z), "#rrggbb" or "3200K", "text", or a node above: noise (its first output),
noise.Fac, noise[1]. Lowercase keywords are settings, set first: operation="multiply",
data_type="RGBA", image="file.png" (data=True: not a color). A node may be made inside
another's arguments: Output(Principled(Base_Color="#c00")). Errors name the line.
Example: n = Noise(Scale=4); r = ColorRamp(n.Fac, stops=[(0.4, "#222"), (0.6, "#ddd")])
         b = Principled(Base_Color=r, Roughness=0.5); Output(b)
## light: lights and the world
  light(kind, name, energy, loc=(0,0,0), rot=(0,0,0), color=None, target=None, **data)
      kind: SUN POINT SPOT AREA; target (x, y, z) or an object aims it; **data sets the
      light: size=, spot_size=, ...
  world(color, strength=1)   background color, it lights the scene too
  lights(style="studio", target=None, strength=1.0, ratio=None)   lights aimed at target
      (None: the subjects), as bright on a coin as on a house; style studio product outdoor
      night; ratio: key to fill, 2 soft, 8 low key
  light_link(light, objects, mode="only", shadows=False)   the light lights only these
      objects (mode "exclude": all but them); shadows: theirs only; objects None: all again
  hdri(name="studio", strength=1.0, rot=0, sun=None)   world lit by an HDRI Blender ships:
      city courtyard forest interior night studio sunrise sunset; or an image file; rot:
      degrees; sun: an azimuth or a sun light, the HDRI's sun turned there
  sky(elevation=35, rotation=0, strength=1.0)   physical daylight sky with its sun, shadows
      in Cycles and EEVEE; elevation over the horizon, rotation clockwise from +Y, degrees
  time_of_day(hour, latitude=48.0, day=172, north=0.0, strength=1.0)   sky() with the sun
      of that hour and day of the year; dark blue at night; returns (elevation, rotation)
  fog(distance=50.0, color="#dde3ea", height=None)   what is that far fades to 5 %; height:
      a layer over the ground; None takes it away
  kelvin(k)   "#rrggbb" of light at k Kelvin: 1900 candle, 2700 bulb, 5500 sun, 10000 sky
## camera: cameras and what they see
  camera(loc, target, lens=35, ortho=None, name="Camera")   scene camera that looks at
      target (point or object); ortho: orthographic with that scale
  frame(objects=None, cam=None, margin=0.1, frames=None)   move the camera along its view
      until the objects (names too) just fit; None: all but big planes; frames="all": fit
      them at every frame, for what moves
  aim(ob, target)   turn a camera, light or object to look at a point or object
  focus(cam=None, target=None, fstop=2.8, blur=0.01)   depth of field, sharp at target
      (object or meters, None: the subjects); smaller fstop, more blur; None: off; "auto":
      what stands behind blurs by blur, a share of the picture's width
  lens_for(target=None, fill=0.6, cam=None)   set the focal length at which target (None:
      the subjects) fills that share of the picture, the camera not moved; returns it
  turntable(objects=None, turns=1, cam=None, height=0.3, lens=50)   the camera circles the
      objects over the frame range, even speed, a clean loop
  follow(ob, path, frames=None, turn=True)   ob moves along the curve path from start to end
      over frames (start, end); turn: faces where it goes
  cut(frame, cam)   cam is the scene camera from frame on
  critique [FILE] [--frame N] [--width W]   the composition by rules of thumb: size, placement,
      headroom, tilt, exposure, separation, room ahead, balance; "-" lines to fix, with the
      fix; no FILE: a render W wide (320)
## shots: camera moves, composition, exposure over time
  dolly(distance=2.0, frames=None, cam=None, ease=True)   the camera moves that far toward
      what it looks at (negative: away) over frames (start, end), the scene's by default
  orbit(degrees=90, frames=None, cam=None, target=None, ease=True)   around target (None:
      what it looks at) on a level circle, counterclockwise seen from above
  crane(height=3.0, frames=None, cam=None, ease=True)   up (negative: down), still aimed
  handheld(strength=1.0, cam=None, seed=0)   the camera in the hand: a slow sway on top of
      its motion; 3 walking, 0 takes it away
  compose(rule="thirds", target=None, at=None, cam=None)   turn the camera, horizon level,
      so the middle of target (None: the subjects) is on a point of thirds, golden, center;
      at: left right top bottom; returns (x, y) on the picture
  exposure(target=0.45, width=48, every=None)   set the view exposure so the picture's mean
      is about target, by small test renders; every=N: keyed every N frames, the
      brightness kept as the light changes; returns the stops
Moves go on top of the motion the camera has and add up; one aimed at a target stays aimed.
## animation: keyframes
  key(ob, frame, *paths, interp="LINEAR", **values)   set values and keyframe them:
      key(ob, 24, location=(0,0,2)); one axis: location_z=2; rot=, rot_z= in degrees;
      energy=, lens= of ob.data, strength=, color= of a material or world are found;
      other paths: key(ob, 24, "data.energy") keys as is, **{"data.energy": 5} sets;
      interp until the next key: BEZIER EASE_IN EASE_OUT CONSTANT ...
  keys(ob, path=None)   the frames ob has keys at: [1, 24]
  fcurves(ob, path=None)   its F-curves, Blender 5 channelbags too ("location", "data.energy")
  loop(ob, path=None, mode="REPEAT", offset=False)   the keys repeat for ever; MIRROR: there
      and back; offset: each round goes on from the last (a walk)
  shake(ob, strength=0.1, scale=8.0, path="location", seed=0)   random shake on top of the
      motion (handheld camera, rumble); strength in meters, degrees for rotation_euler
  retime(factor=None, frames=None, to=None, objects=None)   slower or faster: factor 2 takes
      twice as long; or frames=(1, 48), to=(1, 96); markers and the range follow
  layer(ob, name=None, blend="REPLACE")   its keys now on a layer of their own, new keys go
      on top: key only what changes there (location_z=), the rest comes from below
  track NAME [--start N] [--end N] [--step N] [--csv FILE]   where objects are frame by
      frame: x y z, the lowest point, speed per second; motion checked by numbers
## motion: ready-made motion of objects
  ease(ob, style="in-out", path=None)   how every key of ob (path: those) goes to the next:
      linear in out in-out smooth back bounce elastic constant
  bounce(ob, height=2.0, bounces=3, frames=None, squash=0.2)   falls from height onto where
      it is and bounces, each half as high, squashed as it lands; frames None: as fast as
      things fall, from the start; returns the frames it lands at
  pop(ob, frame=1, frames=8, overshoot=0.15, out=False)   grows from nothing to its size, a
      little past it first; out: shrinks away
  fade(ob, frame=1, frames=12, out=False)   fades in (out: away), its materials mixed with
      transparent by its color's alpha: others with them stay; not in Workbench
  walk_cycle(arm, frames=24, stride=0.5, lift=0.15, start=None)   a walk on the spot for an
      armature facing -Y, legs found by bone names (thigh shin .L .R), arms and hips too;
      looped; returns meters a second: key its location to go forward
  morph(ob, target, frame=1, frames=24)   ob takes the shape of target, a copy reshaped
  beats(file, fps=None)   (bpm, frames) of the beats of a sound file
  on_beat(ob, file, scale=1.15, frames=4)   ob pulses on each beat; video --audio FILE
  camera_shake(preset="handheld", strength=1.0, cam=None, frame=None, frames=None, seed=0)
      shakes at real frequencies: handheld walk run car quake hit (dies away)
Again: replaced. Most key only what they move: the rest stays yours to key.
## rigging: armatures, bones, weights, poses
  rig(ob, bones, name=None, weights="AUTO")   armature for the mesh ob: bones [(name, head,
      tail), (name, head, tail, parent), ...] in world coordinates; ob bound with AUTO
      weights (bone heat, else ENVELOPE), ENVELOPE or NONE; again: replaced
  pose(arm, bone, frame=None, rot=None, loc=None, scale=None)   pose a bone, rot in degrees
      around its own axes; with frame: keyed there
  ik(arm, bone, chain=2, pole=None)   bone (a shin, a forearm) and its parent bend to reach an
      empty "IK <bone>" at its tail: move or key it; pole: where the knee or elbow points
Vertices that bone heat misses go to their nearest bone. check: W volume-loss where skin
thins at a bent joint.
## characters: people, faces, motion capture
  figure(name="Figure", height=1.8, build=1.0, color="#d9a27a", loc=(0,0,0), face=True)
      a simple person facing -Y, rigged (hips spine chest neck head, thigh shin foot,
      upper_arm forearm hand .L .R), arms down; returns (mesh, armature)
  auto_rig(ob, name=None)   rig a person mesh in a T-pose facing -Y as figure() is rigged
  expression(fig, name="neutral", frame=None, amount=1.0)   neutral happy sad angry
      surprised blink on figure()'s face; keyed at frame
  lipsync(ob, file, shape="open", strength=1.0, start=None)   the mouth (figure()'s, or a
      shape key) opens with the loudness of speech in a sound file, shut in pauses
  retarget(source, target, names=None, frames=None, move=True)   the motion of one armature
      (load("x.bvh"), Mixamo FBX) onto another, bones matched by name (LeftUpLeg ~ thigh.L)
Both standing alike at rest (a T-pose); walk_cycle() and ik() work on all of them.
## physics: rigid bodies, cloth, soft bodies, breaking, baking
  rigid(ob, kind="ACTIVE", mass=1.0, shape="CONVEX_HULL", friction=0.5, bounce=0.1)   ob
      falls and collides (ACTIVE) or stays (PASSIVE); shape MESH BOX SPHERE too
  collider(ob, friction=0.5, bounce=0.0)   ob stays and stops what falls: rigid bodies and
      cloth
  cloth(ob, preset="cotton", pin=None, quality=5)   ob drapes over colliders; preset cotton
      silk leather rubber denim; pin: a vertex group that stays; needs a subdivided mesh
  soft(ob, stiffness=0.5, mass=1.0, damping=0.5, pin=None, quality=1.0)   ob wobbles and
      squashes on colliders, springs back: stiffness 0 jelly to 1 rubber; pin: a vertex group
      that holds its place
  shatter(ob, pieces=12, seed=0, when=None, glue=None, mass=1.0, physics=True)   ob broken
      into closed pieces that fall as rigid bodies, at once or from frame when; glue: they
      hold till a hit that strong (1 to 100); ob hidden; returns the pieces
  bake()   compute every simulation over the frames and keep it; run again after changes
  simulate [--detach] [--apply [ID]] [--force]   bake() as a command; --detach: in a second
      Blender, in the background (jobs, wait ID); --apply: load what it baked if the scene
      is as it was (--force: anyway, the changes are dropped)
Unbaked, a frame jumped to (look --frame, render --every) shows the start: bake() first.
Baked, check finds E sim-explodes (too fast, grown) and E fell-through (through a collider).
## effects: particles, smoke, fire, water, grass, hair
  emit(ob, count=200, frames=None, lifetime=48, speed=2.0, size=0.05, shape=None,
      gravity=True, bounce=(), seed=0)   particles from ob's surface, falling, bouncing off
      the objects of bounce; shown as shape (a small sphere); bake() for render --every
  smoke(name="Smoke", at=(0,0,0), size=1.0, color="#9a9a9a", density=1.0, rise=0.5,
      fire=False)   a rising column of smoke (fire: flames) of a volume: no simulation
  water(name="Water", size=20.0, waves=1.0, choppy=1.0, color="#1d4f6e", at=(0,0,0),
      speed=1.0)   a sea: Ocean waves, waves m high, moving; to the horizon: size=300
  grass(ob, height=0.15, density=300, color="#4d7a2b", seed=0, name="Grass")   blades on the
      faces of ob that face up, density a square meter, turned at random; Geometry Nodes;
      returns how many (at most 200000)
  hair(ob, length=0.1, count=2000, color="#3b2a1e", above=None, group=None, curl=0.0,
      clump=0.0, thickness=0.002, seed=0)   strands out of ob's surface, only above a height
      (m) or in a vertex group; curl, clump 0 to 1: twisted, in tufts; Cycles and EEVEE
## render: settings and output
  render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="AUTO",
      device="CPU", quality="final")   engine: AUTO (EEVEE on a real GPU, else Cycles),
      EEVEE, CYCLES (denoised) or WORKBENCH; device GPU: Cycles on the GPU or an error; sizes
      even (video); flat_colors: no tone mapping; quality draft: half size, 8 samples
  render DIR [--start --end --every N --missing --changed --draft --estimate --detach N --wait]
      frames DIR/0001.png ...; --start/--end N: from, to; --every N: every Nth; --missing:
      those without a file; --changed: those whose scene changed; --draft: half size, fewer
      samples; --estimate: the time; --detach N: in N more Blenders, --detach A,B: on these
      machines (ssh); over 80 s: the first frames here, the rest in the background (--wait: all)
  jobs [--cancel ID]   background renders: frames done, time left
  wait [ID] [--timeout 100]   until the jobs are done, at most so long; how far they are
  video DIR FILE [--fps N] [--quality Q] [--audio FILE]   the rendered frames as a video with
      titles: .mp4 .mov .webm (alpha kept) .gif; Q lossless high medium low
  still FILE [--frame N] [--transparent]   one frame at full size to deliver: .png .jpg .exr
      .webp .tif; --transparent: no background (png exr webp tif)
  film(transparent=None, motion_blur=None, time_limit=None, denoise=None)   picture settings,
      None leaves one as it is; time_limit: seconds a frame may take, Cycles (EEVEE 5.3+)
  use_gpu()   Cycles on the GPU if there is one, else the CPU; returns the kind
## compositing: effects on the rendered picture
  post(bloom=0, vignette=0, grain=0, contrast=0, aberration=0)   effects in every frame, look
      and still: bloom glow round bright parts (1 is clear), vignette darker corners 0-1,
      grain 0-1, contrast -1 to 1, aberration color fringes 0-1; post(): none
## check: see the scene and find problems
  scene   short summary of the scene
  inspect NAME   facts about objects (* and ? work), defaults left out
  visible [--frame N]   how much of the picture each object covers, in %, and what is hidden
      behind others: numbers instead of a picture
  imgstats FILE   brightness, contrast, % white, % black, saturation of a picture
  diff A B [--out FILE]   what changed between two pictures: share, where, how much; --out: a
      picture with the change in red
  measure A B   how two objects stand: per axis gap or overlap, which is above, middles apart
  look FILE [--frame N] [--width 480] [--fast] [--crop NAME] [--views] [--shading MODE]   one
      frame as a small picture; --fast: Workbench in solid colors, the layout in a fraction
      of the time; --crop: only the part NAME fills, in detail; --views: camera | front,
      side | top, the camera a red cone; --shading: random xray matcap flat texture cavity
  pick X Y [--frame N] [--width 480]   what is at pixel X Y of a look picture that wide:
      object, point, distance, normal, material
  preview FILE [--count 8] [--columns 4] [--width 240]   frames of the animation in one
      picture, fast like look --fast, nothing rendered
  sheet DIR FILE [--count 8] [--columns 4] [--width 320] [--shots]   rendered frames (DIR: or a
      video) in one picture; --shots: first, middle, last of each shot
  check [DIR] [--video FILE] [--frames N]   quality gate: the scene, rendered frames and their
      video; prints only problems, E must be fixed, W is a hint; --frames: how many there are
## assets: import, export, deliver
  load(path, size=None, ground=True, at=(0,0,0), name=None)   a model file in: obj stl ply fbx
      glb gltf usd usdz abc, bvh (motion), or a .blend's objects; under an empty, the largest
      side size, its middle over at, standing on the ground; returns the empty
  import FILE [--size S] [--at X,Y,Z] [--name N] [--no-ground]   load() as a command, one
      line on what came in
  export FILE [--objects PATTERN] [--no-modifiers]   objects to obj stl ply fbx glb gltf usd
      usdz abc, modifiers applied; read back and compared, one line
  deliver FILE   save a .blend with every image, font and sound packed in: it opens anywhere
  append(path, kind=None, names=None)   materials node_groups worlds objects collections
      actions images meshes texts of a .blend copied in; a name that exists is replaced; no
      kind: prints what the file has
  from_svg(path, depth=0.05, size=1, mat=None, name=None, mesh=False, loc=(0,0,0),
      rot=(90,0,0))   a logo: the filled shapes of an SVG, size across, standing like text();
      its colors as materials "SVG #rrggbb" unless mat; mesh: a mesh object
## graphics: titles, subtitles, credits over the film; drawings, charts
  title_card(text, start=1, length="3 s", sub=None, color="#101010", text_color="#f2f2f2",
      fade=0.5)   a card over the picture, text in its middle, fading in and out (seconds)
  subtitles(lines, size=0.05, color="#ffffff", clear=True)   at the bottom on a dark band:
      lines [(from, to, text)] in seconds, "36 f" or "0:01.5", or a .srt file
  lower_third(title, sub=None, start=1, length="4 s", color="#1d3557", text_color="#ffffff")   a
      name and a role at the bottom left on a band, sliding in and out
  credits(lines, start=None, length="6 s", color="#000000", text_color="#ffffff")   lines
      rolling up over a card; start None: they end with the film
  titles(clear=False)   the titles of the scene, a line each
  draw(name, strokes, color="#111111", thickness=0.02, loc=(0,0,0), rot=(90,0,0), fill=None,
      closed=False)   Grease Pencil lines: strokes [[(x, y), ...], ...] in m, standing as text
  chart(data, kind="bar", x=None, y=None, size=(6.0,3.0), colors=None, name="Chart",
      loc=(0,0,0), grow=None, labels=True)   bars or a line of a .csv or of rows, standing;
      the top value size[1] high; y: a column or a list; grow (start, end): rising, keyed
Times: frames (48), seconds ("2 s", 2.5) or "0:01.5". video sets the titles over the frames,
which stay as rendered: look and render do not show them, sheet out/film.mp4 FILE does.
## recipes: code and scene files to start from
  build FILE [--add] [--code] [--to F] [--timeout S] [--plan]   a new scene (--add: into this
      one) from YAML or JSON: frames fps render world hdri sky materials objects camera steps
      shots frame post bake accept, in that order with the helpers; materials {Red: "#c0392b"};
      objects [{add: cube, name: Box, mat: Red, loc: [0, 0, 1], rigid: {mass: 2}, key: [{frame:
      1, ...}]}]; steps [{turntable: [Box], height: 0.3}]; --code, --to: the code it ran, to go
      on from; --plan: a dry run
  build_scene(spec)   build as a helper: spec a dict as in the file; returns the code it ran
  recipe [NAME] [--to FILE]   tested code to start a common scene from: turntable drop wave
      night product title cloth fence chain lamps path; brief: a scene file with shots and
      criteria to fill in; prints it and the commands after it; --to: writes it
  init [DIR] [--force]   a folder for an agent (.): client.py, CLAUDE.md, .claude/settings.json;
      also as blender-ai-first init after pip install blender-ai-first[bpy]
## script: a script into a scene: shot list, criteria, storyboard
  shot(name, start, end, subject=None, framing="medium", side="front", move="static",
      focus=None, transition="cut", lens=50)   a camera "Shot <name>" cut to at start:
      framing wide full medium close extreme (or a share); side front back left right
      three-quarter high low above; move static push pull orbit crane handheld follow
  shot_list(entries)   shots one after the other: [{name, for: "2 s", subject, framing,
      from, move, focus, transition}]; the range ends with the last
  accept(*lines, clear=False)   criteria kept in the scene, tested by every check: NAME
      visible hidden moves still; NAME fills 10%+; NAME left of NAME; length 5 s; shots 3;
      no E, no W, no CODE; WHEN after them: in shot 2, at 24, 1-48, start, end
  criteria [LINE ...] [--clear]   accept() as a command; no LINE: the criteria there are
  shotlist   the shot list of the scene: frames, camera, lens, what it shows most, the move
  storyboard FILE [--width 240] [--columns 4]   the middle of each shot, fast, in a picture
A script: recipe brief --to brief.yaml (the scene, shots:, accept:), then build --plan, build,
storyboard, check (an unmet criterion is E accept), render --draft, sheet --shots, render.
## recovery: go back, stopped steps, crashes
  checkpoint [NAME]   keep the scene as it is now; no NAME: list them
  restore NAME   back to a checkpoint, your variables follow; old:NAME: of a crashed Blender
  reset   forget your variables, keep bpy and the helpers
  gc   remove data nothing uses (meshes, images ... of deleted objects): memory comes back
  history [N] [--save FILE]   your last N steps that worked; FILE: all, for replay
  replay FILE [--from N] [--timeout S]   run its steps again ("# step" lines), stops at one
      that fails; --timeout: for each step (100)
  progress(done, total=None, what="")   in a loop of a long step: you see "37/100 what"
      while it runs and in the message when it is stopped
  undo [N]   take back your last N run steps that changed the scene (1), queries are passed
      over; your variables follow, it names those whose data is gone; not past a file load
A step stopped by its timeout leaves the scene as far as the code got (run --atomic: as it
was before). A command your tool killed stops its step; the next one says so. render DIR
--missing goes on with a render.
After a crash, start names the checkpoints left. Crashes on render, or EEVEE very slow: doctor.
## blender: start, stop, several, crashes, this machine
  start [--blender PATH] [--no-gpu] [--watch] [--sandbox]   a headless Blender, unless one
      runs; its state; --no-gpu: Cycles in place of EEVEE, Workbench; --watch: restarted
      after a crash or when stuck, with its newest checkpoint; --sandbox: your code may not
      start programs, use the network or ctypes
  stop   quit Blender, only when the user asks
  ping   state of Blender: version, open file, pid, rss_mb (memory), up_s
  restart   a fresh Blender with the newest checkpoint (auto: every 10 steps that change)
A step past half the memory Blender may use says so once: gc, or save and restart.
  doctor [--blender PATH] [--fix]   what this machine can do, with or without a Blender:
      version, what your code meets in it, helpers, FFmpeg, GPU, Cycles devices, disk; E, W say
      what to change; --fix repairs the session folder and keeps a Blender whose drawing
      crashes from drawing
Where Blender cannot draw (no GPU context, start --no-gpu, doctor --fix), Cycles on the CPU
renders in place of EEVEE and Workbench: look, visible, render work, a line on stderr says so.
"""

import contextlib
import math
import os
import random
import re

import bpy
from mathutils import Matrix, Quaternion, Vector


def col(color):
    """sRGB color to linear RGB: "#rrggbb", "#rgb" (# may be left out), (r, g, b) from 0 to 1, or
    a color temperature: 3200 or "3200K" (Kelvin, kelvin())."""
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    k = _kelvin_of(color)
    if k is not None:
        return _kelvin_linear(k)
    if isinstance(color, str):
        match = re.fullmatch(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", color.strip())
        if not match:
            raise ValueError("bad color {!r}, use '#rrggbb' or '3200K'".format(color))
        text = match.group(1)
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        return tuple(lin(int(text[i:i + 2], 16) / 255.0) for i in (0, 2, 4))
    try:
        rgb = [float(c) for c in color][:3]
    except (TypeError, ValueError):
        rgb = []
    # Colors from 0 to 255 are a common slip, they would all come out white.
    if len(rgb) != 3 or not all(0.0 <= c <= 1.0 for c in rgb):
        raise ValueError("bad color {!r}, use (r, g, b) from 0 to 1, '#rrggbb' or a temperature "
                         "in Kelvin, 1000 to 40000".format(color))
    return tuple(lin(c) for c in rgb)


def _nodes(owner):
    """The node tree of a material or world. Blender 5 always uses it and warns about use_nodes."""
    if bpy.app.version < (5, 0, 0) and not owner.use_nodes:
        owner.use_nodes = True
    return owner.node_tree


def material(name):
    """A material with an empty node tree. The material of that name is reused if there is one:
    the objects that have it keep it, and a step that runs again makes no Name.001."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    tree = _nodes(mat)
    tree.nodes.clear()
    return mat, tree


def toon(name, base, shadow, split=0.35):
    """Two flat colors: lit and shadow. Diffuse light is turned into a hard step. EEVEE only
    (Shader to RGB): a scene whose engine AUTO set to Cycles moves to EEVEE."""
    scene = bpy.context.scene
    if scene.render.engine == 'CYCLES' and scene.get("aif_engine_auto"):
        _engine(scene, "EEVEE", scene.eevee.taa_render_samples)
        scene["aif_engine_auto"] = True
        print("toon(): the scene renders with EEVEE now, Cycles has no toon shading")
    mat, tree = material(name)
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    to_rgb = tree.nodes.new("ShaderNodeShaderToRGB")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*col(shadow), 1)
    ramp.color_ramp.elements[1].position = split
    ramp.color_ramp.elements[1].color = (*col(base), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(diffuse.outputs[0], to_rgb.inputs[0])
    tree.links.new(to_rgb.outputs[0], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    # Workbench (look --fast) shows the display color, it does not read the nodes.
    mat.diffuse_color = (*col(base), 1)
    return mat


def flat(name, color, strength=1.0):
    mat, tree = material(name)
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    emission.inputs["Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    return mat


def gradient(name, stops, axis="Y"):
    """Unlit gradient along one axis of the object, stops are (position 0 to 1, color)."""
    mat, tree = material(name)
    coords = tree.nodes.new("ShaderNodeTexCoord")
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    # By position only: two stops at one place would compare their colors, "#fff" with a tuple.
    stops = sorted(stops, key=lambda stop: stop[0])
    axis = axis.upper()
    elements = ramp.color_ramp.elements
    while len(elements) < len(stops):
        elements.new(1.0)
    for element, (position, color) in zip(elements, stops):
        element.position = position
        element.color = (*col(color), 1)
    emission = tree.nodes.new("ShaderNodeEmission")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(coords.outputs["Generated"], split.inputs[0])
    tree.links.new(split.outputs[axis], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], emission.inputs[0])
    tree.links.new(emission.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(stops[len(stops) // 2][1]), 1)
    return mat


def pbr(name, color, roughness=0.5, metallic=0.0, emission=None, strength=1.0):
    """A lit material (Principled BSDF), optionally glowing in the color `emission`."""
    mat, tree = material(name)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*col(color), 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*col(emission), 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(bsdf.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    mat.roughness = roughness
    mat.metallic = metallic
    return mat


def _radians(angles):
    return tuple(math.radians(a) for a in angles)


def _ink_material(color):
    """The material of ink hulls: the color where a face of the hull looks at the camera,
    nothing where it looks away. EEVEE and Workbench cull those faces; Cycles does not cull,
    the shader makes them transparent there (without it an inked object is a dark blot)."""
    mat, tree = material("Ink")
    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    geometry.name = "Backfacing"
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*col(color), 1)
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    mix = tree.nodes.new("ShaderNodeMixShader")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(geometry.outputs["Backfacing"], mix.inputs[0])
    tree.links.new(emission.outputs[0], mix.inputs[1])
    tree.links.new(clear.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs[0])
    mat.diffuse_color = (*col(color), 1)
    mat.use_backface_culling = True
    # For shadows too. Otherwise the hull shades the object it surrounds, and the object shows
    # nothing but its shadow color.
    mat.use_backface_culling_shadow = True
    return mat


def ink(ob, width=0.03):
    """Ink outline: a second, slightly larger hull that is only visible from the inside. An
    outline the object has already gets the new width, a second one would only cost time."""
    mat = bpy.data.materials.get("Ink")
    if mat is None or "Backfacing" not in [n.name for n in _nodes(mat).nodes]:
        mat = _ink_material("#1c1626")
    materials = ob.data.materials
    if mat.name not in [m.name for m in materials if m]:
        materials.append(mat)
    mod = ob.modifiers.get("Ink") or ob.modifiers.new("Ink", 'SOLIDIFY')
    mod.thickness = width
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.use_rim = False
    mod.material_offset = [m.name if m else "" for m in materials].index(mat.name)
    ob.visible_shadow = True
    return ob


def _remove(objects):
    """Remove the objects, then their data (mesh, curve, light, camera) that no object uses now."""
    data = list(dict.fromkeys(ob.data for ob in objects if ob.data is not None))
    # In one go: one by one, every removal looks through the whole file (1 s for 2000).
    bpy.data.batch_remove(objects)
    bpy.data.batch_remove([d for d in data if d.users == 0])


def _replace(name, ob):
    """Give the new object `ob` the name. An object that has the name already is removed, and
    what pointed to it (a child, a constraint, the scene camera) points to `ob` instead."""
    old = bpy.data.objects.get(name)
    if old is not None and old != ob:
        # `ob` takes the place of the old object in its collections, not a second one there.
        homes = list(ob.users_collection)
        for collection in homes:
            collection.objects.unlink(ob)
        old.user_remap(ob)
        if not ob.users_collection:
            for collection in homes:
                collection.objects.link(ob)
        _remove([old])
    ob.name = name
    _name_data(ob)
    return ob


def _name_data(ob):
    """Name the data after the object, unless other objects share it."""
    if ob.data is not None and ob.data.users == 1:
        ob.data.name = ob.name


def _smooth(mesh, smooth):
    """True: smooth faces, False: flat ones, a number: smooth, but edges between faces at a
    larger angle (degrees) stay sharp, like the rims of a cylinder."""
    if smooth is False or smooth is None:
        mesh.shade_flat()
        return
    mesh.shade_smooth()
    if smooth is True:
        return
    if hasattr(mesh, "set_sharp_from_angle"):
        mesh.set_sharp_from_angle(angle=math.radians(smooth))
    else:
        # Blender 4.0 and older.
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(smooth)


def _object_mode():
    """Leave edit (or another) mode, which code of the agent can leave on. The add operators
    would else put a new mesh into the edited object, and the others refuse to run."""
    if bpy.context.mode != 'OBJECT' and bpy.context.object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')


def _aim_point(target):
    """(x, y, z) of a point, or where an object is in the world."""
    if isinstance(target, bpy.types.Object):
        bpy.context.view_layer.update()
        return target.matrix_world.translation.copy()
    return Vector(target)


def _mat(mat):
    """The material mat stands for: a material, None, the name of one, or a color ("#c0392b",
    (r, g, b)) that gets a lit material of that color. Else one line on what works."""
    if mat is None or isinstance(mat, bpy.types.Material):
        return mat
    if isinstance(mat, str) and bpy.data.materials.get(mat) is not None:
        return bpy.data.materials[mat]
    try:
        col(mat)
    except (ValueError, TypeError):
        raise TypeError("mat {!r} is no material: give pbr(\"Name\", \"#rrggbb\"), flat(...), "
                        "the name of a material there is, or a color".format(mat)) from None
    return pbr(mat if isinstance(mat, str) else "Color " + " ".join(
        "{:.3g}".format(c) for c in mat), mat)


def finish(mat, smooth=True, name=None):
    """Give the object that an operator just added its material and name."""
    ob = bpy.context.active_object
    mat = _mat(mat)
    if mat is not None:
        ob.data.materials.append(mat)
    _smooth(ob.data, smooth)
    if name:
        _replace(name, ob)
    return ob


# Kind: mesh operator, smooth by default (an angle: edges sharper than that stay sharp).
_ADD = {
    "plane": ("primitive_plane_add", False),
    "cube": ("primitive_cube_add", False),
    "circle": ("primitive_circle_add", False),
    "sphere": ("primitive_uv_sphere_add", True),
    "ico": ("primitive_ico_sphere_add", True),
    "cylinder": ("primitive_cylinder_add", 30),
    "cone": ("primitive_cone_add", 30),
    "torus": ("primitive_torus_add", True),
    "monkey": ("primitive_monkey_add", True),
    "grid": ("primitive_grid_add", False),
}


def add(kind, mat, name=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, smooth=None,
        ink_width=None, shadow=None, **op):
    if kind not in _ADD:
        raise ValueError("no kind {!r}, kinds: {:s}".format(kind, " ".join(_ADD)))
    operator, smooth_default = _ADD[kind]
    # Before the operator: a wrong mat leaves no object behind.
    mat = _mat(mat)
    _object_mode()
    getattr(bpy.ops.mesh, operator)(location=loc, rotation=_radians(rot), **op)
    ob = finish(mat, smooth_default if smooth is None else smooth, name)
    if isinstance(scale, (int, float)):
        scale = (scale, scale, scale)
    if scale is not None:
        ob.scale = scale
    if ink_width:
        ink(ob, ink_width)
    if shadow is not None:
        ob.visible_shadow = shadow
    return ob


def text(body, mat, name=None, loc=(0, 0, 0), rot=(90, 0, 0), size=1.0, extrude=0.05,
         align="CENTER", bevel=0.0, font=None, mesh=False):
    """3D text. Standing up by default, so that a camera on the -Y side can read it. bevel:
    rounded edges that deep; font: a .ttf or .otf file; mesh: a mesh object instead of a text
    object, for modifiers, booleans and bmesh (the letters can no longer be edited)."""
    mat = _mat(mat)
    if font is not None and not os.path.isfile(font):
        raise ValueError("text: no font file {:s} (.ttf, .otf)".format(os.path.abspath(font)))
    data = bpy.data.curves.new(name or "Text", 'FONT')
    data.body = body
    data.size = size
    data.extrude = extrude
    data.bevel_depth = bevel
    data.bevel_resolution = 2 if bevel else 0
    data.align_x = align.upper()
    data.align_y = 'CENTER'
    if font is not None:
        data.font = bpy.data.fonts.load(os.path.abspath(font), check_existing=True)
    if mat is not None:
        data.materials.append(mat)
    ob = bpy.data.objects.new(name or "Text", data)
    bpy.context.collection.objects.link(ob)
    if name:
        _replace(name, ob)
    ob.location = loc
    ob.rotation_euler = _radians(rot)
    return _as_mesh(ob) if mesh else ob


def _as_mesh(ob):
    """A mesh object in place of a curve or text object: its shape as it shows, the same name,
    place and materials; the old object and its data go."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    data = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph),
                                           preserve_all_data_layers=True, depsgraph=depsgraph)
    new = bpy.data.objects.new(ob.name, data)
    for collection in ob.users_collection:
        collection.objects.link(new)
    new.matrix_world = ob.matrix_world.copy()
    name = ob.name
    _remove([ob])
    new.name = name
    _name_data(new)
    return new


def _strips(editor):
    """The strips of a sequence editor: `strips` since Blender 4.4, `sequences` before."""
    return editor.strips if hasattr(editor, "strips") else editor.sequences


def _fcurves(data):
    """The F-curves of the action of an ID. Blender 4.4 and newer keep them per slot."""
    anim = data.animation_data
    if not anim or not anim.action:
        return ()
    if not hasattr(anim, "action_slot"):
        return anim.action.fcurves
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(anim.action, anim.action_slot)
    return bag.fcurves if bag else ()


def _socket(tree, name):
    """The open input `name` of the shader of a material or world: "strength" is the Strength
    of an Emission or the Emission Strength of a Principled BSDF, "color" its (Base) Color."""
    label = name.replace("_", " ").lower()
    for node in tree.nodes:
        if node.type in {'EMISSION', 'BSDF_PRINCIPLED', 'BACKGROUND'}:
            for socket in node.inputs:
                if not socket.is_linked and socket.name.lower() in (
                        label, "base " + label, "emission " + label):
                    return socket
    return None


def _property(owner, name):
    """(owner, name) of what key() sets: an input of a material or world, a property of the
    data of an object (energy of a light, lens of a camera), or else of the owner itself."""
    tree = getattr(owner, "node_tree", None)
    if tree is not None and isinstance(owner, (bpy.types.Material, bpy.types.World)):
        socket = _socket(tree, name)
        if socket is not None:
            return socket, "default_value"
    data = owner.data if isinstance(owner, bpy.types.Object) else None
    if data is not None and name in data.bl_rna.properties:
        return data, name
    return owner, name


def _split_path(path):
    """'modifiers["A.1"].width' -> ('modifiers["A.1"]', 'width'): at the last dot outside []."""
    depth = 0
    for i in range(len(path) - 1, -1, -1):
        depth += {"]": 1, "[": -1}.get(path[i], 0)
        if path[i] == "." and depth == 0:
            return path[:i], path[i + 1:]
    return "", path


# Names of add() that key() takes too, and whether the values are degrees.
_KEY_ALIASES = {"loc": ("location", False), "rot": ("rotation_euler", True)}


def _key_target(ob, path):
    """(owner, name, index, degrees) of a path of key(): "location", "data.energy",
    "location[2]", "location_z" or ("location", 2). Index -1 is the whole array."""
    index = -1
    if isinstance(path, tuple):
        path, index = path
    match = re.fullmatch(r"(.+)\[(\d+)\]", path) or re.fullmatch(r"(.+)\.([xyzw])", path)
    if match:
        path, number = match.groups()
        index = int(number) if number.isdigit() else "xyzw".index(number)
    head, name = _split_path(path)
    # Blender reads names in double quotes only: modifiers['Bevel'] -> modifiers["Bevel"].
    head = re.sub(r"\['([^'\]]*)'\]", r'["\1"]', head)
    owner = ob
    if head:
        try:
            owner = ob.path_resolve(head)
        except ValueError:
            raise ValueError("no {!r} in {:s}".format(head, ob.name)) from None

    def resolve(name):
        name, degrees = _KEY_ALIASES.get(name, (name, False))
        return (*_property(owner, name), degrees)
    found = resolve(name)
    # One axis: location_z, rot_x, scale_y; unless that is the name of a property (shift_x).
    axis = re.fullmatch(r"(\w+)_([xyzw])", name)
    if index < 0 and axis and not hasattr(found[0], found[1]):
        index = "xyzw".index(axis.group(2))
        found = resolve(axis.group(1))
    return found[0], found[1], index, found[2]


# Easing of the interpolation, for the names that are not one of Blender.
_EASE = {"EASE_IN": ("SINE", 'EASE_IN'), "EASE_OUT": ("SINE", 'EASE_OUT')}


def _interpolate(owner, name, index, frame, interp):
    """Set the interpolation of the keys at that frame, from them to the next key."""
    kind, easing = _EASE.get(interp, (interp, 'AUTO'))
    path = owner.path_from_id(name)
    for curve in _fcurves(owner.id_data):
        if curve.data_path != path or index >= 0 and curve.array_index != index:
            continue
        # Keys are sorted by frame and mostly made in order: from the end it is a short way.
        for point in reversed(curve.keyframe_points):
            if point.co.x < frame - 0.01:
                break
            if point.co.x < frame + 0.01:
                point.interpolation = kind
                point.easing = easing


def key(ob, frame, *paths, interp="LINEAR", **values):
    """Keyframe the given paths as they are, and the given values after setting them.

    Blender 5 gives keys made from Python a Bezier curve, whatever the preferences say, so the
    interpolation is always set here."""
    interp = (interp or "LINEAR").upper()
    kinds = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items.keys()
    if interp not in kinds and interp not in _EASE:
        raise ValueError("no interp {!r}, use LINEAR, BEZIER, EASE_IN, EASE_OUT, CONSTANT, "
                         "BOUNCE ...".format(interp))
    targets = [_key_target(ob, path)[:3] for path in paths]
    for path, value in values.items():
        owner, name, index, degrees = _key_target(ob, path)
        if degrees:
            value = math.radians(value) if index >= 0 else _radians(value)
        current = getattr(owner, name)
        if isinstance(value, str) and not isinstance(current, str) and index < 0:
            # A color, for a property of 3 values (light) or 4 (node input).
            value = (*col(value), 1.0)[:len(current)]
        if index >= 0:
            current[index] = value
        else:
            setattr(owner, name, value)
        targets.append((owner, name, index))
    for owner, name, index in targets:
        owner.keyframe_insert(name, index=index, frame=frame)
        _interpolate(owner, name, index, frame, interp)
    return ob


def light(kind, name, energy, loc=(0, 0, 0), rot=(0, 0, 0), color=None, target=None, **data):
    _object_mode()
    bpy.ops.object.light_add(type=kind.upper(), location=loc, rotation=_radians(rot))
    ob = _replace(name, bpy.context.active_object)
    ob.data.energy = energy
    if color is not None:
        ob.data.color = col(color)
    if target is not None:
        # A light shines along its -Z axis.
        direction = _aim_point(target) - Vector(loc)
        ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    for path, value in data.items():
        setattr(ob.data, path, value)
    return ob


def world(color, strength=1.0):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    tree = _nodes(scene.world)
    background = next((n for n in tree.nodes if n.type == 'BACKGROUND'), None)
    if background is None:
        # A tree the agent emptied or built without one: a background at the world output.
        background = tree.nodes.new("ShaderNodeBackground")
        out = next((n for n in tree.nodes if n.type == 'OUTPUT_WORLD' and n.is_active_output),
                   None) or tree.nodes.new("ShaderNodeOutputWorld")
        tree.links.new(background.outputs[0], out.inputs["Surface"])
    background.inputs["Color"].default_value = (*col(color), 1)
    background.inputs["Strength"].default_value = strength
    # The background of Workbench (look --fast).
    scene.world.color = col(color)


# Data that is removed with the objects once nothing uses it. Materials before images, which
# they use.
_UNUSED = ("meshes", "curves", "cameras", "lights", "materials", "node_groups", "textures",
           "images", "actions")


def _purge():
    """Remove the data that nothing uses, so that names start clean. Removing a material can
    leave its image unused, so again a few times. Before Blender 4.3 the file holds the brushes,
    whose grease pencil brushes keep materials ("Dots Stroke"): they let go of them first."""
    for brush in getattr(bpy.data, "brushes", ()):
        settings = getattr(brush, "gpencil_settings", None)
        if settings is not None and getattr(settings, "material", None) is not None:
            settings.material = None
    for _round in range(8):
        unused = [d for kind in _UNUSED for d in getattr(bpy.data, kind) if d.users == 0]
        if not unused:
            return
        bpy.data.batch_remove(unused)


def _set_fps(render, fps):
    """A frame rate such as 24 or 29.97: Blender keeps it as fps / fps_base."""
    render.fps = max(1, round(fps))
    render.fps_base = render.fps / fps


def clear(frames=1, fps=24):
    _remove(list(bpy.data.objects))
    _purge()
    scene = bpy.context.scene
    scene.timeline_markers.clear()
    scene.frame_start = 1
    scene.frame_end = frames
    _set_fps(scene.render, fps)
    # Straight moves between keyframes unless the agent asks for something else, also for the
    # keyframe operators.
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'


def camera(loc, target, lens=35, ortho=None, name="Camera"):
    # Before the old target goes, which may be the object given.
    point = _aim_point(target)
    _object_mode()
    aim = bpy.data.objects.new(name + " Target", None)
    bpy.context.collection.objects.link(aim)
    aim = _replace(name + " Target", aim)
    aim.location = point
    bpy.ops.object.camera_add(location=loc)
    cam = _replace(name, bpy.context.active_object)
    cam.data.lens = lens
    if ortho:
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = ortho
    track = cam.constraints.new('TRACK_TO')
    track.target = aim
    track.track_axis = 'TRACK_NEGATIVE_Z'
    track.up_axis = 'UP_Y'
    bpy.context.scene.camera = cam
    return cam


def cut(frame, cam):
    """From `frame` on the scene is seen through `cam`: a marker bound to the camera. Before the
    first cut the camera of the first cut is used."""
    markers = bpy.context.scene.timeline_markers
    marker = next((m for m in markers if m.frame == frame), None) or markers.new(
        cam.name, frame=frame)
    marker.name = cam.name
    marker.camera = cam
    return marker


def delete(pattern):
    """Remove the objects whose names match the pattern (* ? [ ] work), or the objects given,
    and their data that no object uses now. Returns how many objects were removed."""
    import fnmatch
    objects = []
    # A list may hold names and patterns too.
    for item in [pattern] if isinstance(pattern, (str, bpy.types.Object)) else pattern:
        if isinstance(item, str):
            objects += [ob for ob in bpy.data.objects if fnmatch.fnmatchcase(ob.name, item)]
        else:
            objects.append(item)
    objects = list(dict.fromkeys(objects))
    _remove(objects)
    return len(objects)


def parent(child, parent):
    """Parent the child, or unparent it with None. It stays where it is in the world."""
    bpy.context.view_layer.update()
    world = child.matrix_world.copy()
    child.parent = parent
    # So the location of the child keeps the numbers it has in the world.
    child.matrix_parent_inverse = parent.matrix_world.inverted() if parent else Matrix()
    child.matrix_world = world
    return child


def _copies(ob, count):
    """[ob] and count - 1 linked copies of it in its collections. Copies that were made of ob
    before are removed first, so that a step that runs again does not double them."""
    _remove([o for o in bpy.data.objects if o.get("aif_copy_of") == ob.name and o != ob])
    # The name of the data may have been taken by the data of the old copies.
    _name_data(ob)
    copies = [ob]
    for i in range(1, count):
        copy = ob.copy()
        copy["aif_copy_of"] = ob.name
        for collection in ob.users_collection:
            collection.objects.link(copy)
        copies.append(copy)
    return copies


def scatter(ob, count, area=None, seed=0, scale=(0.8, 1.2), rot_z=True, z=None, on=None,
            spacing=None, align=False):
    """ob and count - 1 linked copies at random places, the same places for the same seed.
    Without on: in area (x from, x to, y from, y to; -5 to 5 by default) at the height z (that
    of ob). on: an object whose surface they stand on, base down (area limits them in x and
    y); spacing: meters at least between them; align: upright along the surface, else up.
    Past SCATTER_COPIES on a surface no copies are made: Geometry Nodes on the surface show
    ob that often (about count; ob is hidden) and the modifier is returned. ob keeps its own
    size and turn, so that running the step again changes nothing."""
    import warnings
    ob = _object_of(ob)
    if not isinstance(count, int) or count < 1:
        raise ValueError("scatter: count is a whole number of 1 or more, not {!r}".format(count))
    if spacing is not None and spacing <= 0:
        raise ValueError("scatter: spacing is meters over 0, not {!r}".format(spacing))
    rng = random.Random(seed)
    surface = None
    if on is not None:
        surface = _object_of(on, "surface")
        if surface == ob:
            raise ValueError("scatter: ob can not stand on itself")
        if surface.type != 'MESH':
            raise ValueError("scatter: on is a mesh to stand on, {:s} is a {:s}".format(
                surface.name, surface.type))
        if count > SCATTER_COPIES:
            return _scatter_nodes(ob, surface, count, seed, scale, rot_z, spacing, align)
    _scatter_nodes_off(ob)
    size, turn = ob.scale.copy(), ob.rotation_euler.z
    if surface is None:
        area = (-5, 5, -5, 5) if area is None else area
        height = ob.location.z if z is None else z
        places = [((rng.uniform(area[0], area[1]), rng.uniform(area[2], area[3]), height), None)
                  for _i in range(count)]
    else:
        places = _surface_points(surface, count, rng, spacing, area)
        if len(places) < count:
            warnings.warn("scatter: room for {:d} of {:d} on {:s} with spacing {:g}".format(
                len(places), count, surface.name, spacing), stacklevel=2)
    copies = _copies(ob, len(places))
    # The lowest point of ob below its origin: that goes onto the surface.
    bottom = min(corner[2] for corner in ob.bound_box)
    own = ob.rotation_euler.to_quaternion()
    for i, (item, (point, normal)) in enumerate(zip(copies, places)):
        factor, angle = rng.uniform(*scale), rng.uniform(0.0, 2.0 * math.pi)
        if i:
            item.scale = size * factor
        if normal is None:
            item.location = point
            if i and rot_z:
                item.rotation_euler.z = turn + angle
            continue
        up = normal if align and i else Vector((0.0, 0.0, 1.0))
        if i:
            twist = Quaternion((0.0, 0.0, 1.0), angle if rot_z else 0.0)
            item.rotation_euler = (Vector((0.0, 0.0, 1.0)).rotation_difference(up) @ twist @
                                   own).to_euler()
        item.location = Vector(point) - up * bottom * item.scale.z
    return copies


# More copies than this on a surface: Geometry Nodes instances instead (scatter).
SCATTER_COPIES = 300


def _surface_points(surface, count, rng, spacing, area):
    """[(point, normal)] in the world: random on the faces of the surface as it renders, as many
    on each face as its area gives; spacing apart (fewer when there is no room)."""
    import bisect as bisection
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    shown = surface.evaluated_get(depsgraph)
    mesh = shown.to_mesh()
    try:
        matrix = shown.matrix_world.copy()
        mesh.calc_loop_triangles()
        corners = [matrix @ vert.co for vert in mesh.vertices]
        triangles, totals, total = [], [], 0.0
        for tri in mesh.loop_triangles:
            a, b, c = (corners[i] for i in tri.vertices)
            size = (b - a).cross(c - a).length / 2
            if size > 1e-12:
                total += size
                triangles.append((a, b, c))
                totals.append(total)
    finally:
        shown.to_mesh_clear()
    if not triangles:
        raise ValueError("scatter: {:s} has no faces to stand on".format(surface.name))
    cells, found = {}, []
    tries = 0
    while len(found) < count and tries < 30 * count + 100:
        tries += 1
        a, b, c = triangles[min(bisection.bisect_right(totals, rng.random() * total),
                                len(triangles) - 1)]
        u, v = rng.random(), rng.random()
        if u + v > 1.0:
            u, v = 1.0 - u, 1.0 - v
        point = a + (b - a) * u + (c - a) * v
        if area is not None and not (area[0] <= point.x <= area[1] and
                                     area[2] <= point.y <= area[3]):
            continue
        if spacing:
            key = tuple(int(math.floor(value / spacing)) for value in point)
            near = (cells.get((key[0] + i, key[1] + j, key[2] + k), ())
                    for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1))
            if any((point - other).length < spacing for group in near for other in group):
                continue
            cells.setdefault(key, []).append(point)
        normal = (b - a).cross(c - a).normalized()
        found.append((point, normal if normal.z >= 0 else -normal))
    return found


def _scatter_nodes_off(ob):
    """Remove the Geometry Nodes scatter of ob (from any surface), show ob again."""
    name = "Scatter " + ob.name
    for other in bpy.data.objects:
        mod = other.modifiers.get(name)
        if mod is not None and mod.type == 'NODES':
            other.modifiers.remove(mod)
    tree = bpy.data.node_groups.get(name)
    if tree is not None and tree.users == 0:
        bpy.data.node_groups.remove(tree)
    if ob.get("aif_scatter_hidden"):
        ob.hide_render = False
        ob.hide_viewport = False
        del ob["aif_scatter_hidden"]


def _scatter_nodes(ob, surface, count, seed, scale, rot_z, spacing, align):
    """scatter past SCATTER_COPIES: a node group on the surface that puts instances of ob on
    its faces. Returns the modifier."""
    _copies(ob, 1)
    _scatter_nodes_off(ob)
    name = "Scatter " + ob.name
    tree = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, 'GeometryNodeTree')
    tree.nodes.clear()
    tree.interface.clear()
    tree.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    tree.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nodes, links = tree.nodes, tree.links
    bpy.context.view_layer.update()
    # The nodes work in the space of the surface: its scale divides sizes and spacing.
    stretch = surface.matrix_world.to_scale()
    local_area = sum(face.area for face in surface.data.polygons) or 1.0
    source, sink = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    spread = nodes.new("GeometryNodeDistributePointsOnFaces")
    spread.distribute_method = 'POISSON' if spacing else 'RANDOM'
    spread.inputs["Seed"].default_value = seed
    if spacing:
        spread.inputs["Distance Min"].default_value = spacing / (sum(stretch) / 3)
        # Poisson takes the points that are too close away: count or fewer.
        spread.inputs["Density Max"].default_value = count / local_area
    else:
        spread.inputs["Density"].default_value = count / local_area
    links.new(source.outputs[0], spread.inputs["Mesh"])
    info = nodes.new("GeometryNodeObjectInfo")
    info.transform_space = 'ORIGINAL'
    info.inputs["Object"].default_value = ob
    info.inputs["As Instance"].default_value = True
    place = nodes.new("GeometryNodeInstanceOnPoints")
    links.new(spread.outputs["Points"], place.inputs["Points"])
    links.new(info.outputs["Geometry"], place.inputs["Instance"])
    factor = _random_float(nodes, scale[0], scale[1], seed + 1)
    sized = nodes.new("ShaderNodeVectorMath")
    sized.operation = 'SCALE'
    sized.inputs[0].default_value = Vector([s / t for s, t in zip(ob.scale, stretch)])
    links.new(factor, sized.inputs["Scale"])
    links.new(sized.outputs[0], place.inputs["Scale"])
    own = nodes.new("FunctionNodeEulerToRotation")
    own.inputs[0].default_value = ob.rotation_euler
    rotation = own.outputs[0]
    if rot_z:
        angle = _random_float(nodes, 0.0, 2.0 * math.pi, seed + 2)
        axis = nodes.new("ShaderNodeCombineXYZ")
        links.new(angle, axis.inputs["Z"])
        twist = nodes.new("FunctionNodeEulerToRotation")
        links.new(axis.outputs[0], twist.inputs[0])
        turned = nodes.new("FunctionNodeRotateRotation")
        turned.rotation_space = 'GLOBAL'
        links.new(rotation, turned.inputs["Rotation"])
        links.new(twist.outputs[0], turned.inputs["Rotate By"])
        rotation = turned.outputs[0]
    if align:
        upright = nodes.new("FunctionNodeRotateRotation")
        upright.rotation_space = 'GLOBAL'
        links.new(rotation, upright.inputs["Rotation"])
        links.new(spread.outputs["Rotation"], upright.inputs["Rotate By"])
        rotation = upright.outputs[0]
    links.new(rotation, place.inputs["Rotation"])
    # Base down: the lowest point of ob onto the surface, in the space of each instance.
    lift = nodes.new("GeometryNodeTranslateInstances")
    lift.inputs["Local Space"].default_value = True
    lift.inputs["Translation"].default_value = (0.0, 0.0, -min(c[2] for c in ob.bound_box))
    links.new(place.outputs[0], lift.inputs["Instances"])
    join_node = nodes.new("GeometryNodeJoinGeometry")
    links.new(lift.outputs[0], join_node.inputs[0])
    links.new(source.outputs[0], join_node.inputs[0])
    links.new(join_node.outputs[0], sink.inputs[0])
    mod = surface.modifiers.new(name, 'NODES')
    mod.node_group = tree
    # ob is what they show: not itself in the picture.
    ob.hide_render = True
    ob.hide_viewport = True
    ob["aif_scatter_hidden"] = True
    return mod


def _random_float(nodes, low, high, seed):
    """The output of a new Random Value node of numbers from low to high. Its sockets differ:
    one set for each type before Blender 5, those of the type only since."""
    node = nodes.new("FunctionNodeRandomValue")
    node.data_type = 'FLOAT'
    numbers = [socket for socket in node.inputs if socket.type == 'VALUE' and
               socket.name in ("Min", "Max")]
    numbers[0].default_value, numbers[1].default_value = low, high
    node.inputs["Seed"].default_value = seed
    return next(socket for socket in node.outputs if socket.type == 'VALUE')

def ring(ob, count, radius, center=(0, 0), face=True):
    """ob and count - 1 linked copies on a circle around center, at the height of ob unless
    center has a z. With face, each is turned by its angle on the circle (+X points out)."""
    turn = ob.rotation_euler.z
    height = center[2] if len(center) > 2 else ob.location.z
    copies = _copies(ob, count)
    for i, item in enumerate(copies):
        angle = 2.0 * math.pi * i / count
        item.location = (center[0] + radius * math.cos(angle),
                         center[1] + radius * math.sin(angle), height)
        if face:
            item.rotation_euler.z = turn + angle
    return copies


def _bounds(ob, depsgraph):
    """(low, high): the box in the world of ob as it renders, its children with it; the place
    of an object without a surface."""
    import numpy as np
    group = [item for item in [ob] + _descendants(ob)
             if item.type in _GEOMETRY_TYPES and not item.hide_render]
    if not group:
        point = ob.matrix_world.translation
        return point.copy(), point.copy()
    points = np.concatenate([_points_of(item, depsgraph) for item in group])
    return Vector(points.min(axis=0).tolist()), Vector(points.max(axis=0).tolist())


def _axes_of(axis, what):
    """[0, 1, 2] indices of "X", "XY", ... (one letter each)."""
    text = str(axis).upper()
    if not text or any(letter not in "XYZ" for letter in text) or len(set(text)) != len(text):
        raise ValueError("{:s}: axis is X, Y, Z or some of them (\"XY\"), not {!r}".format(
            what, axis))
    return ["XYZ".index(letter) for letter in text]


def _move_world(ob, delta):
    """Move ob by delta in the world, also when it has a parent."""
    ob.matrix_world = Matrix.Translation(delta) @ ob.matrix_world


def _arranged(objects, what):
    """The objects of a list (names, patterns as delete takes them), each once, without those
    whose parent is among them: they move with it."""
    import fnmatch
    found = []
    for item in [objects] if isinstance(objects, (str, bpy.types.Object)) else objects:
        if isinstance(item, str) and any(c in item for c in "*?["):
            found += sorted((ob for ob in bpy.data.objects if fnmatch.fnmatchcase(ob.name, item)),
                            key=lambda ob: ob.name)
        else:
            found.append(_object_of(item))
    found = list(dict.fromkeys(found))
    if not found:
        raise ValueError("{:s}: no objects".format(what))
    inside = set(found)
    return [ob for ob in found if not any(up in inside for up in _ancestors(ob))]


def _ancestors(ob):
    found, up = [], ob.parent
    while up is not None:
        found.append(up)
        up = up.parent
    return found


def align(objects, axis="X", to="min", target=None):
    """Line the objects up along axis (X, Y, Z or some: "XY") by their boxes in the world:
    to "min" (their low sides), "center" or "max". target: where (a number), an object (its
    side), None: where the first one is. Children move with their parent. Returns them."""
    obs = _arranged(objects, "align")
    sides = {"min": 0, "center": 1, "max": 2}
    if to not in sides:
        raise ValueError("align: to is \"min\", \"center\" or \"max\", not {!r}".format(to))
    axes = _axes_of(axis, "align")
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def side(box, index):
        low, high = box
        return (low[index], (low[index] + high[index]) / 2, high[index])[sides[to]]

    boxes = [_bounds(ob, depsgraph) for ob in obs]
    if isinstance(target, (int, float)):
        goal = {index: float(target) for index in axes}
    else:
        box = boxes[0] if target is None else _bounds(_object_of(target, "target"), depsgraph)
        goal = {index: side(box, index) for index in axes}
    for ob, box in zip(obs, boxes):
        delta = Vector((0.0, 0.0, 0.0))
        for index in axes:
            delta[index] = goal[index] - side(box, index)
        _move_world(ob, delta)
    return obs


def distribute(objects, axis="X", gap=None):
    """Space the objects evenly along axis by their boxes in the world, in the order they are
    along it now. gap None: the first and the last stay, the gaps between the boxes are made
    equal; a gap in meters: the first stays, each next one starts gap after the one before.
    Returns them in that order."""
    obs = _arranged(objects, "distribute")
    index = _axes_of(axis, "distribute")
    if len(index) != 1:
        raise ValueError("distribute: one axis, X, Y or Z, not {!r}".format(axis))
    index = index[0]
    if len(obs) < 2:
        return obs
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    boxes = {ob: _bounds(ob, depsgraph) for ob in obs}
    obs.sort(key=lambda ob: (boxes[ob][0][index] + boxes[ob][1][index]) / 2)
    lengths = [boxes[ob][1][index] - boxes[ob][0][index] for ob in obs]
    start = boxes[obs[0]][0][index]
    if gap is None:
        span = boxes[obs[-1]][1][index] - start
        gap = (span - sum(lengths)) / (len(obs) - 1)
    at = start
    for ob, length in zip(obs, lengths):
        delta = Vector((0.0, 0.0, 0.0))
        delta[index] = at - boxes[ob][0][index]
        _move_world(ob, delta)
        at += length + gap
    return obs


def fit_inside(ob, container, margin=0.0, keep_ratio=True):
    """Scale and move ob so that its box in the world fills the container's, margin meters
    inside each side, centered in it. container: an object, two corners ((x, y, z), (x, y, z))
    or a size (x, y, z) around where ob is now. keep_ratio: one scale for all axes (it touches
    the container on the tightest one), False: each axis fills (an object not turned).
    Returns it."""
    ob = _object_of(ob)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    low, high = _bounds(ob, depsgraph)
    middle = (low + high) / 2
    if isinstance(container, (bpy.types.Object, str)):
        box_low, box_high = _bounds(_object_of(container, "container"), depsgraph)
    else:
        values = list(container)
        if len(values) == 2 and all(len(corner) == 3 for corner in values):
            corners = [Vector(corner) for corner in values]
            box_low = Vector([min(c[i] for c in corners) for i in range(3)])
            box_high = Vector([max(c[i] for c in corners) for i in range(3)])
        elif len(values) == 3 and all(isinstance(v, (int, float)) for v in values):
            half = Vector(values) / 2
            box_low, box_high = middle - half, middle + half
        else:
            raise ValueError("fit_inside: container is an object, two corners or a size "
                             "(x, y, z), not {!r}".format(container))
    room = (box_high - box_low) - Vector((2 * margin,) * 3)
    if min(room) <= 0:
        raise ValueError("fit_inside: the margin {:g} leaves no room in a container of {:s}"
                         .format(margin, ", ".join("{:.3g}".format(v) for v in box_high - box_low)))
    size = high - low
    factors = [room[i] / size[i] if size[i] > 1e-9 else None for i in range(3)]
    if all(factor is None for factor in factors):
        raise ValueError("fit_inside: {:s} has no size".format(ob.name))
    if keep_ratio:
        scale = Vector((min(factor for factor in factors if factor is not None),) * 3)
    else:
        turn = ob.matrix_world.to_3x3().normalized()
        if any(max(abs(value) for value in row) < 1 - 1e-4 for row in turn):
            raise ValueError("fit_inside: {:s} is turned, so keep_ratio=False would shear it: "
                             "apply(ob) first, or keep_ratio=True".format(ob.name))
        scale = Vector([factor if factor is not None else 1.0 for factor in factors])
    goal = (box_low + box_high) / 2
    ob.matrix_world = (Matrix.Translation(goal) @ Matrix.Diagonal(scale.to_4d()) @
                       Matrix.Translation(-middle) @ ob.matrix_world)
    return ob


def bisect(ob, point=(0, 0, 0), normal=(0, 0, 1), keep="below", fill=True, other=None):
    """Cut the mesh of ob at the plane through point (world) facing along normal. keep: the
    part "below" the plane (against the normal), "above" or "both" (the part above becomes a
    new object, named other or "Name above"). fill: closes the cut of a closed mesh. The mesh
    changes: run it once (a mesh other objects share gets its own). Returns ob, or both."""
    import bmesh
    ob = _object_of(ob)
    if ob.type != 'MESH':
        raise ValueError("bisect: {:s} is a {:s}, not a mesh".format(ob.name, ob.type))
    if keep not in ("below", "above", "both"):
        raise ValueError("bisect: keep is \"below\", \"above\" or \"both\", not {!r}".format(
            keep))
    normal = Vector(normal)
    if normal.length < 1e-9:
        raise ValueError("bisect: normal has no direction")
    normal.normalize()
    if keep == "both":
        name = other or ob.name + " above"
        twin = ob.copy()
        twin.data = ob.data.copy()
        for collection in ob.users_collection:
            collection.objects.link(twin)
        _replace(name, twin)
        bisect(ob, point, normal, "below", fill)
        bisect(twin, point, normal, "above", fill)
        return [ob, twin]
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    bpy.context.view_layer.update()
    matrix = ob.matrix_world
    inverse = matrix.inverted()
    local_point = inverse @ Vector(point)
    local_normal = (matrix.to_3x3().transposed() @ normal).normalized()
    _object_mode()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    closed = all(edge.is_manifold for edge in bm.edges)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    done = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=local_point,
                                  plane_no=local_normal, clear_outer=keep == "below",
                                  clear_inner=keep == "above")
    if fill and closed:
        edges = [item for item in done["geom_cut"] if isinstance(item, bmesh.types.BMEdge)
                 and item.is_valid and item.is_boundary]
        if edges:
            made = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=True, edges=edges,
                                           normal=local_normal)
            # The cap looks out of the part that is kept: toward the side that went.
            out = local_normal if keep == "below" else -local_normal
            for face in made["geom"]:
                if isinstance(face, bmesh.types.BMFace):
                    face.smooth = False
                    face.normal_update()
                    if face.normal.dot(out) < 0:
                        face.normal_flip()
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def modifier(ob, kind, name=None, **settings):
    """Add a modifier and set its settings. The one of that name is set again instead, so that
    running a step again does not stack a second one."""
    kind = kind.upper().replace(" ", "_")
    kinds = bpy.types.Modifier.bl_rna.properties["type"].enum_items
    # The names Blender shows work too: "Subdivision Surface" is SUBSURF, "Geometry Nodes" NODES.
    shown = {item.name.upper().replace(" ", "_"): item.identifier for item in kinds}
    kind = kind if kind in kinds else shown.get(kind, kind)
    if kind not in kinds:
        import difflib
        close = difflib.get_close_matches(kind, list(dict.fromkeys([*kinds.keys(), *shown])), 3)
        raise ValueError("no modifier kind {!r}{:s}".format(
            kind, ", close: " + " ".join(close) if close else ""))
    name = name or kinds[kind].name
    mod = ob.modifiers.get(name)
    if mod is not None and mod.type != kind:
        ob.modifiers.remove(mod)
        mod = None
    mod = mod or ob.modifiers.new(name, kind)
    for path, value in settings.items():
        setattr(mod, path, value)
    return mod


_GEOMETRY_TYPES = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}

def _has_surface(ob):
    if ob.hide_render or ob.type not in _GEOMETRY_TYPES or _volume_only(ob):
        return False
    return ob.type != 'MESH' or len(ob.data.polygons) > 0


def _subjects(scene, depsgraph):
    """What frame() fits by default: every object with a surface, except planes (a mesh whose
    box is under 1 % as thick as it is long) that are longer than every solid object, such as
    ground, sky and backdrop. A scene of planes only keeps them all."""
    sides = {ob: sorted(ob.evaluated_get(depsgraph).dimensions) for ob in scene.objects
             if _has_surface(ob)}
    flat = {ob for ob, s in sides.items() if ob.type == 'MESH' and s[0] < 0.01 * s[2]}
    solid = max((s[2] for ob, s in sides.items() if ob not in flat), default=None)
    if solid is None:
        return list(sides)
    return [ob for ob, s in sides.items() if ob not in flat or s[2] <= solid]


def _aim(cam):
    """The point a TRACK_TO or DAMPED_TRACK constraint keeps the camera looking at, or None."""
    for con in cam.constraints:
        if (con.type in {'TRACK_TO', 'DAMPED_TRACK'} and con.target and not con.mute and
                con.influence > 0):
            return con.target.matrix_world.translation
    return None


def _frame_points(scene, objects, frames):
    """World corners of the boxes of the objects: at the current frame, or at the frames given
    ("all": the first, the last and 10 between), the frame put back after."""
    if frames is None:
        frames = [scene.frame_current]
    elif frames == "all":
        span = scene.frame_end - scene.frame_start
        frames = sorted({scene.frame_start + round(i * span / 11) for i in range(12)})
    now = scene.frame_current
    points = []
    try:
        for number in frames:
            if number != scene.frame_current:
                scene.frame_set(number)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            points += [ob.matrix_world @ Vector(corner)
                       for ob in (o.evaluated_get(depsgraph) for o in objects)
                       for corner in ob.bound_box]
    finally:
        if scene.frame_current != now:
            scene.frame_set(now)
    return points


def frame(objects=None, cam=None, margin=0.1, frames=None):
    """Move the camera along its view until the boxes of the objects (at the current frame) just
    fit into the picture, with `margin` of its width and height free at each side. The camera
    keeps its direction: a tracking camera moves on the line to its target, and stops before
    it. An orthographic camera gets a new scale. frames "all" or [numbers]: the boxes at those
    frames, so something that moves stays in the picture all the way."""
    if not 0 <= margin < 0.5:
        raise ValueError("margin is a share of the picture, 0 to 0.5")
    scene = bpy.context.scene
    cam = cam or scene.camera
    if cam is None or cam.type != 'CAMERA':
        raise RuntimeError("no camera: make one with camera(...)" if cam is None else
                           "{:s} is no camera".format(cam.name))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    # One object or names do too.
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    # The orientation that the constraints give, in view coordinates: the camera looks along -Z.
    view = cam.evaluated_get(depsgraph).matrix_world.normalized()
    to_view = view.inverted()
    points = [to_view @ point for point in _frame_points(scene, objects, frames)]
    if not points:
        raise ValueError("frame() has no objects to fit")
    data = cam.data
    corners = data.view_frame(scene=scene)
    xs, ys = [v.x for v in corners], [v.y for v in corners]
    dx, dy = margin * (max(xs) - min(xs)), margin * (max(ys) - min(ys))
    left, right, bottom, top = min(xs) + dx, max(xs) - dx, min(ys) + dy, max(ys) - dy
    near = data.clip_start * 1.1
    if data.type == 'ORTHO':
        # The frame grows with the scale, the distance does not matter.
        data.ortho_scale *= max(1e-6, max(max(p.x / right, p.x / left, p.y / top, p.y / bottom)
                                          for p in points))
        forward = min(0.0, min(-p.z - near for p in points))
    else:
        depth = -corners[0].z
        left, right, bottom, top = (s / depth for s in (left, right, bottom, top))
        # A point is inside at a distance of x / right or more (and so on for each side). Moving
        # forward takes the same off the distance of every point.
        forward = min(-p.z - max(p.x / right, p.x / left, p.y / top, p.y / bottom, near)
                      for p in points)
    target = _aim(cam)
    if target is not None:
        # Past its target, the constraint would turn the camera around.
        ahead = -(to_view @ target).z
        forward = min(forward, ahead - max(near, 0.01 * ahead))
    step = view.to_3x3() @ Vector((0.0, 0.0, -forward))
    if cam.parent:
        step = (cam.parent.matrix_world @ cam.matrix_parent_inverse).to_3x3().inverted() @ step
    cam.location += step
    data.clip_end = max(data.clip_end, 1.1 * (max(-p.z for p in points) - forward))
    bpy.context.view_layer.update()
    return cam


def _engine(scene, engine, samples):
    """Set the render engine: EEVEE, CYCLES or WORKBENCH (BLENDER_EEVEE and the like work too);
    AUTO: EEVEE on a real GPU, else Cycles."""
    name = engine.upper().replace("BLENDER_", "").replace("_NEXT", "")
    # Kept: toon() moves a scene whose engine AUTO chose to EEVEE, one chosen by name it leaves.
    scene["aif_engine_auto"] = name == "AUTO"
    if name == "AUTO":
        name = _auto_engine()
    # The engines are tried by name. The list of the property is no help: Blender fills it by a
    # function that bl_rna does not call, it names EEVEE alone in Blender 5.
    names = {"EEVEE": ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'), "CYCLES": ('CYCLES',),
             "WORKBENCH": ('BLENDER_WORKBENCH',)}
    if name not in names:
        raise ValueError("no engine {!r}, use EEVEE, CYCLES, WORKBENCH or AUTO".format(engine))
    for identifier in names[name]:
        # BLENDER_EEVEE_NEXT in Blender 4.2 to 4.5, BLENDER_EEVEE before and after.
        with contextlib.suppress(TypeError):
            scene.render.engine = identifier
            break
    else:
        raise RuntimeError("this Blender has no " + name.title())
    if name == "CYCLES":
        # A GPU can not be counted on in a headless Blender: render_setup(device="GPU").
        scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        import _cycles
        scene.cycles.use_denoising = bool(getattr(_cycles, "with_openimagedenoise", False))


def _device(scene, device):
    """Cycles on the CPU or the GPU (OptiX, CUDA, HIP, Metal, oneAPI: the best there is)."""
    kind = str(device).upper()
    if kind not in ("CPU", "GPU"):
        raise ValueError("no device {!r}, use CPU or GPU".format(device))
    if kind == "GPU" and use_gpu() == "CPU":
        raise RuntimeError("no GPU for Cycles in this Blender (doctor lists its devices): "
                           "render_setup(..., device=\"CPU\")")
    scene.cycles.device = kind


# A draft (render_setup(quality="draft"), render --draft): samples at most, by engine, and the
# levels of subdivision at render at most. Half the size besides.
_DRAFT_SAMPLES = {"EEVEE": 8, "CYCLES": 16}
_DRAFT_SUBDIVISION = 1


def render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="AUTO",
                 device="CPU", quality="final"):
    scene = bpy.context.scene
    kind = str(quality).lower()
    if kind not in ("final", "draft"):
        raise ValueError("quality is \"final\" or \"draft\", not {!r}".format(quality))
    draft = kind == "draft"
    _engine(scene, engine, samples)
    _device(scene, device)
    # Even: H.264 takes no odd width or height, and the frames are rendered before the video.
    # A draft is half of it: a multiple of 4 then, so that the half is even too.
    unit = 4 if draft else 2
    scene.render.resolution_x = unit * math.ceil(width / unit)
    scene.render.resolution_y = unit * math.ceil(height / unit)
    scene.render.resolution_percentage = 50 if draft else 100
    if draft or scene.get("aif_quality") == "draft":
        scene.render.use_simplify = draft
        scene.render.simplify_subdivision_render = _DRAFT_SUBDIVISION if draft else 6
    if draft and hasattr(scene, "cycles"):
        scene.cycles.samples = min(samples, _DRAFT_SAMPLES["CYCLES"])
    scene["aif_quality"] = kind
    _set_fps(scene.render, fps)
    image = scene.render.image_settings
    if hasattr(image, "media_type"):
        # Blender 5: a video output knows no PNG, the type comes first.
        image.media_type = 'IMAGE'
    image.file_format = 'PNG'
    scene.eevee.taa_render_samples = min(samples, _DRAFT_SAMPLES["EEVEE"]) if draft else samples
    if flat_colors:
        # No tone mapping, so the colors on screen are the colors that were chosen.
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
    return scene.render.engine
