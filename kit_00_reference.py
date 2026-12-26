"""kit_00_reference.py (kit part, loaded with the other kit_*.py parts).

The help text of the kit (REFERENCE); see kit.py.
"""

"""Helper kit that client.py loads into Blender, so the agent does not have to send it.

The helpers run in a namespace of their own and are copied into the one the agent's code runs
in. So a variable of the agent with the name of a helper (`col`, `key`, `camera`) costs it that
one helper and breaks nothing else. REFERENCE below is what the agent reads to use them: its
core in every session (`client.py help`), a topic or one entry when it needs them. Keep the core
short: it is the price of the kit in every session. Only general helpers belong here, nothing
that is made for one scene.

An agent often runs a step again after an error. So a helper that is given a name that exists
replaces or rebuilds what has it, and the scene does not fill up with copies (Box.001).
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
`run` code has bpy, math, random, Vector and these helpers. One expression is the result,
else set `result = ...`; print() works. Paths: from your folder.
Colors: "#rrggbb", "#rgb", sRGB (r,g,b) 0-1 or "3200K". rot= in degrees, else as in bpy.
An existing name is replaced, a material rebuilt: steps may rerun. A helper name you
assign is yours (back: key = _aif["key"]).
  clear(frames=1, fps=24)   remove objects, unused data; frames
  add(kind, mat, name=None, loc=(0,0,0), rot=(0,0,0), scale=None, **op)   new mesh object;
      kind: plane cube circle sphere ico cylinder cone torus monkey grid
  flat(name, color)   toon(name, base, shadow)   pbr(name, color, roughness=0.5, metallic=0)
      materials: unlit; lit, shadow color, needs light; lit
  light(kind, name, energy, loc=(0,0,0), target=None)   kind: SUN POINT SPOT AREA
  world(color, strength=1)   background
  camera(loc, target, lens=35)   aimed at target; frame() fits all
  key(ob, frame, location=(0,0,2), rot_z=90, interp="LINEAR")   keys them
  render_setup(width, height, samples=32, engine="AUTO")   AUTO: EEVEE if GPU, else CYCLES
## session: the Blender, your code, files
  help [TOPIC|NAME ...]   the core; a topic; the entry of a helper or command
  run [FILE|-c CODE] [--timeout S] [--full] [--atomic] [--quiet] [--dry]   your Python code in
      Blender, from FILE, CODE or stdin (FILE - or none); stopped after S seconds (100, 0:
      never); --full: long output is not shortened; --atomic: if it fails or is stopped, the
      scene goes back to how it was before; stderr says what it changed: + added, - removed,
      ~ moved, Box.001 copies (did it run twice?); --quiet: not that; --dry: what it would
      change, then the scene goes back
  stats [--reset] [--by-command] [--budget TOKENS]   your cost so far; --reset: count from
      zero; --by-command: per command; --budget: told at 50, 80, 100% of it
  do "CMD; CMD ..."   several commands in one call: one process and connection, and you write
      python3 client.py once; stops at the first that fails; A || B: B only if A failed;
      try CMD: go on if CMD fails
  save FILE   save the scene as a .blend file
  api NAME [--grep TEXT] [--full] | api op ID | api find TEXT   the bpy API of this Blender,
      not as remembered: TYPE[.PROP] (Scene.eevee), a node type's inputs, an op's parameters;
      find: where a name is (properties, sockets, ops); enum items that really work
--pid N or --name NAME before a command talks to that Blender (start --name NAME: several).
Commands write only into this folder (out/); --allow-outside before a command writes elsewhere.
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
## parts: rooms, stairs, pipes, furniture, cars
  room(width=4, depth=4, height=2.6, wall=0.15, doors=(), windows=(), mat=None, floor=True,
      ceiling=False, name="Room", loc=(0,0,0))   walls round width x depth inside, on loc;
      doors [(side, along, w, h)], windows [(side, along, w, h, sill=0.9)]; side N S E W
      (+y -y +x -x), along: from the wall's middle; floor, ceiling: True, False or a
      material; returns the walls, floor and ceiling their children
  stairs(steps=10, width=1, rise=0.18, run=0.28, mat=None, name="Stairs", loc=(0,0,0),
      rot_z=0)   solid stairs up along +y from loc, centered on x; the top at steps * rise
  pipe(name, points, radius, mat=None, bend=None, wall=0, flanges=False, segments=16)
      straight runs through the points, round elbows of bend (None: 3 * radius); wall:
      hollow, open ends; flanges: rings at the ends and at each elbow
  furniture(kind=None, mat=None, soft=None, name=None, loc=(0,0,0), rot_z=0, width=None,
      depth=None, height=None, lit=None)   table desk chair stool shelf bed sofa cabinet lamp
      in usual sizes, front toward -y, on loc; soft: cushions, mattress; lit: a lamp on (True,
      watts); furniture(): sizes
  vehicle(kind=None, paint=None, name=None, loc=(0,0,0), rot_z=0, length=None, width=None,
      height=None)   car van truck bike boat, usual sizes, toward +x, on loc; each wheel a
      child "NAME wheel N"; vehicle(): the sizes
  drive(ob, distance=None, to=None, frames=None)   distance meters along its +x (or to a
      point, facing it) over frames, the wheels rolling
Run again: replaced.
## props: small things of a room (mugs, books, a laptop, plants) and a street, furnished rooms
  prop(kind=None, mat=None, name=None, loc=(0,0,0), rot_z=0, height=None, on=None, seed=0)
      mug cup glass wine_glass bottle plate bowl vase book books laptop phone monitor tv
      plant candle clock frame rug crate barrel box pillow bench lamp_post mailbox trash_can
      hydrant planter bollard fence toaster kettle microwave fridge pot pan apple bread cake
      pizza; usual sizes, front -y, on loc; on: an object it stands on; height: scaled to
      it; mat: the main material; prop(): the sizes
  interior(kind=None, width=None, depth=None, height=2.6, wall="#e8e6e1", floor=None,
      seed=0, cam=True, lamp=True, name="Interior", loc=(0,0,0))   a furnished room: living
      bedroom office kitchen dining; room() with windows and a door, furniture() and props
      placed, a ceiling light (lamp), the camera in a corner (cam); returns the walls, the
      rest their children; interior(): the sizes
A clock or frame has its back at loc: loc on the face of a wall, rot_z to face the room. Run
again: replaced. A picture in the frames: texture("Picture", "a.png", projection="BOX").
Where things face: inspect says "front toward"; check warns of a chair turned from its table,
a front against a wall, a thing tipped over. Own model: ob["front"] = "-Y" (its front axis).
## outdoors: buildings, streets, a town of blocks, rain, snow, clouds
  building(floors=4, width=10.0, depth=8.0, storey=3.0, roof="flat", window=(1.4, 1.6),
      bay=3.0, door=True, wall="#d8cdb8", glass=None, roof_mat=None, name="Building",
      loc=(0,0,0), rot_z=0)   storeys of windows set in, one each bay m; a door in the
      front (-y); roof "flat" (parapet) or "gable"; one closed mesh on loc
  road(points, width=6.0, sidewalk=2.0, curb=0.15, smooth=True, lines=True, on=None,
      mat=None, side_mat=None, name="Road")   a street along points or a curve: asphalt, a
      dashed middle line, raised sidewalks (0: none); on: a ground it follows; UVs in m
  town(blocks=(3,3), block=40.0, street=10.0, floors=(2,8), lots=2, parks=0.15, seed=0,
      name="Town", loc=(0,0,0))   blocks of buildings (lots x lots a block, random walls,
      floors lowest to highest), streets between, some lots a park with a tree; the
      children of the empty returned
  weather(kind="rain", area=30.0, amount=1.0, height=15.0, at=(0,0,0), wind=(0.0,0.0),
      seed=0, name=None)   "rain" (streaks) or "snow" falling over area x area m from height,
      full from frame one; amount 0.2 light to 3 heavy; wind (x, y) m/s; bake() for --every
  clouds(cover=0.5, height=60.0, size=800.0, scale=80.0, color="#f0f0f0", drift=(3.0,0.0),
      seed=0, name="Clouds")   a layer of soft puffs height m up over cover (0 to 1) of
      the sky, scale m across, moving drift m/s, casting shadows; no volume: fast
The same seed the same town. Run again: replaced. Whole landscapes: help nature.
## nature: trees, terrain, rocks, ground from a picture, whole landscapes
  plant(height=4, kind="leafy", seed=0, bark=None, leaves=None, name="Tree", loc=(0,0,0))
      a tree: "leafy" or "pine", standing on loc, exactly height tall; bark, leaves:
      materials
  terrain(size=20, height=2, seed=0, detail=64, roughness=0.5, mat=None, name="Terrain",
      loc=(0,0,0), edge=0.0)   hills: size x size meters, detail squares a side, z 0 to
      height; roughness 0 smooth to 1 rugged; edge 0.3: the outer 30 % sinks to 0, far
      mountains that meet the ground; UVs
  rock(size=1, seed=0, detail=3, roughness=0.4, mat=None, name="Rock", loc=(0,0,0))   a
      stone size long, flat base resting on loc; detail 1 to 5
  from_heightmap(image, size=20, height=2, detail=128, mat=None, name="Heightmap",
      loc=(0,0,0))   ground from a picture: white high, black low; size along its longer
      side; UVs over it
  terrain_mat(name="Ground", low="#567d38", high="#7d776c", steep="#6b6052", snow=None,
      sand=None, heights=(0.0,10.0), slope=35)   ground colored by world height (low to
      high over heights m), steep rock past slope degrees, snow on high flat parts, sand
      below a height
  landscape(kind="meadow", size=80.0, seed=0, trees=None, rocks=None, detail=96,
      name="Landscape", loc=(0,0,0))   all in one: "meadow" "forest" "alpine" "desert"
      "island" (sea round it): terrain, terrain_mat, trees and rocks on flat ground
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
  col(color)   linear (r, g, b) for bpy, from "#rrggbb", "#rgb", sRGB (r,g,b) 0-1 or "3200K"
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
## surfaces: materials by name, wood, marble, rust, decals, baked textures, palettes
  surface(kind=None, name=None, color=None, scale=1.0)   a material that reads as: concrete
      brick tiles asphalt leather ceramic rubber paper brushed_steel rusty_iron painted_metal
      terracotta marble wood grass sand snow water ice velvet carpet gold; color: another
      base; scale: patterns finer (2), coarser (0.5); surface(): kinds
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
      night (these two: a sky if the world is still grey); ratio: key to fill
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
      until the objects or names just fit, no camera: makes one; None: all but big
      planes; frames="all": fit what moves at every frame
  aim(ob, target)   turn a camera, light or object toward a point or object
  focus(cam=None, target=None, fstop=2.8, blur=0.01)   depth of field, sharp at target
      (object or meters, None: the subjects); smaller fstop, more blur; None: off; "auto":
      what stands behind blurs by blur, a share of the picture's width
  lens_for(target=None, fill=0.6, cam=None)   set the focal length at which target (None:
      the subjects) fills that share of the picture, camera kept; returns it
  turntable(objects=None, turns=1, cam=None, height=0.3, lens=50)   the camera circles the
      objects over the frame range, a clean loop at even speed
  follow(ob, path, frames=None, turn=True)   ob moves along the curve path over frames
      (start, end); turn: it faces ahead
  cut(frame, cam)   cam is the scene camera from frame on
  match_camera(reference, objects=None, reach=20)   turn the camera to a photo's outline
  critique [FILE] [--frame N] [--width W]   composition by rules of thumb (size, placement,
      headroom, tilt, exposure, separation, balance), faults (magenta textures, one flat
      color, grain); "-" lines with the fix; no FILE: a render W wide (320)
## shots: camera moves, composition, exposure over time
  reference(path, objects=None, picture=None)   the outline against a photo's: overlap, which
      way, how much bigger, what to do; picture: both in one
  dolly(distance=2.0, frames=None, cam=None, ease=True)   the camera moves that far toward
      what it looks at (negative: away) over frames (start, end), the scene's by default
  orbit(degrees=90, frames=None, cam=None, target=None, ease=True)   around target (None:
      what it looks at) on a level circle, counterclockwise from above
  crane(height=3.0, frames=None, cam=None, ease=True)   up (negative: down), still aimed
  handheld(strength=1.0, cam=None, seed=0)   the camera in the hand: a slow sway on top of
      its motion; 3 walking, 0 none
  compose(rule="thirds", target=None, at=None, cam=None)   turn the camera, horizon level,
      so the middle of target (None: the subjects) is on a point of thirds, golden, center;
      at: left right top bottom; returns (x, y) on the picture
  exposure(target=0.45, width=48, every=None)   view exposure so the picture's mean is about
      target (test renders); every=N: keyed every N frames as the light changes; the stops
  chase(target, cam=None, distance=5.0, height=1.6, side=0.0, lag=0.5, frames=None,
      look=1.0, ahead=False)   the camera follows target from behind (ahead: before it,
      looking back), turning lag s late; keyed per frame
  relief(picture=None, wide=64)   how the picture reads in depth: near, middle, far, sky
Moves add up on the camera's motion (chase() keys its own); an aimed one stays aimed.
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
  silhouette(objects=None, picture=None, wide=160)   does the pose read in black alone: how
      solid the outline is, gaps through it, cut off; picture: the outline
Vertices that bone heat misses go to their nearest bone. check: W volume-loss where skin
thins at a bent joint.
## characters: people, faces, motion capture, animals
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
Both in a T-pose at rest; walk_cycle() and ik() work on them.
  animal(kind=None, color=None, name=None, loc=(0,0,0), rot_z=0, size=None)   dog cat horse
      cow sheep pig fish bird duck chicken, usual sizes, facing +x, on loc; size: its
      length; rigged (spine neck head tail, front_ back_ thigh shin .L .R; fish spine.1-3
      head; birds leg.L .R); returns the armature; "NAME body" its child
  gait(ob, distance=None, to=None, frames=None, step=None)   an animal() walks distance m
      along its +x (or to a point) over frames; step: meters a stride
  posture(ob, kind="sit", frame=None, frames=12)   an animal() sits or lies down over
      frames from frame on; "stand": up again, before gait()
## people: figures that walk somewhere, stand, gesture; crowds
  walk_to(arm, points, start=None, stride=0.5, frames=24, lift=0.15)   the figure walks from
      where it stands through points [(x, y), ...], turning at corners, feet not sliding,
      then stands; returns the frame it arrives at
  idle(arm, frames=96, amount=1.0, start=None, seed=0)   stands alive: breathes, sways from
      foot to foot; looped; arms and head stay free
  gesture(arm, kind="wave", frame=None, frames=None, side="R")   wave point cheer nod shake
      from frame on, back to how it stood; returns the frame it ends at
  outfit(fig, shirt="#3b6ea5", pants="#2f3640", shoes="#2a2a2a", hair="#3b2a1e")   clothes
      on a figure(): trunk and arms, hips and legs, feet in these colors, hair a cap on the
      head; None: bare; without it one skin color all over
  crowd(count=12, area=(8.0, 8.0), at=(0,0,0), motion="idle", seed=0, name="Crowd",
      variants=3, spacing=0.9, facing=None, on=None)   people of figure() spread over the
      area, motion idle walk (to and fro in the area) stand; on: a ground they are on
Any armature walk_cycle() walks: figure(), auto_rig(), retarget()ed ones.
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
Baked, check finds E sim-explodes (too fast, grown) and E fell-through (through a collider);
E sim-stale: a body made after the bake hangs still, bake() again.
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
Rain, snow, clouds: help outdoors.
## render: settings and output
  render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="AUTO",
      device="AUTO", quality="final")   engine: AUTO (EEVEE on a real GPU, else Cycles),
      EEVEE, CYCLES (denoised) or WORKBENCH; device AUTO: an NVIDIA GPU if any; sizes
      even (video); flat_colors: no tone mapping; quality draft: half size, 8 samples
  render DIR --start --end --every --missing --all --changed --draft --estimate --detach --wait
      (all optional)   frames DIR/0001.png ...; unchanged ones kept (--all: all; --changed:
      even with hair, particles); --every N: every Nth; --missing: those without a file;
      --draft: half size, fewer samples; --estimate: the time; --detach N: in N more Blenders,
      A,B: on these machines (ssh); over 80 s: the rest in the background (--wait: all)
  jobs [--cancel ID]   background renders: frames done, time left; --cancel all; a crashed one
      starts again (twice at most) with the frames it had not written
  wait [ID] [--timeout 100]   until the jobs are done, at most so long; how far they are
  film(transparent=None, motion_blur=None, time_limit=None, denoise=None)   picture settings,
      None leaves one as it is; time_limit: seconds a frame may take, Cycles (EEVEE 5.3+)
  use_gpu()   Cycles on the GPU if there is one, else the CPU; returns the kind
## output: videos, stills, thumbnails, in-betweens, a watermark
  video DIR FILE [--fps N] [--quality Q] [--audio FILE] [--prores]   the rendered frames as a
      video with titles: .mp4 .mov .mkv .webm (alpha kept) .gif; Q lossless high medium low;
      --prores: .mov ProRes 422 HQ, 4444 with alpha (Blender 4.5 on)
  concat VIDEO ... FILE [--audio FILE] [--fade S] [--quality Q]   videos one after the other
      in one film; --audio: under all; --fade: through black
  music(path, parts="calm", seconds=None, seed=0, volume=0.8)   a .wav for --audio, made
      here; parts "mood", "mood+ambience" or (that, seconds), one or a list: calm sad
      hopeful happy tense night; rain wind crickets birds
  still FILE [--frame N] [--transparent]   one frame at full size to deliver: .png .jpg .exr
      .webp .tif; --transparent: no background (png exr webp tif); passes(): multilayer EXR
  sheet DIR FILE [--count 8] [--columns 4] [--width 320] [--shots]   rendered frames (DIR: or a
      video) in one picture; --shots: first, middle, last of each shot
  thumbnail SRC FILE [--frame N] [--title TEXT] [--size 1280x720]   the frame of SRC (a
      folder of frames or a video) with the most to see, cut to size, the title large in it
  inbetween DIR OUT [--factor 2]   frames between the rendered ones, by their motion, not
      rendered: then video OUT FILE; the edges of what moves may smear; retime() is exact
  watermark(text=None, image=None, corner="bottom right", size=0.04, opacity=0.6)   a text
      or a logo file that video puts on every frame, as the titles; neither: none
## formats: sizes for where it goes, 360 and stereo, passes, a product sheet
  social(kind, fit=True)   the picture's size: youtube 1920x1080, short reel story tiktok
      1080x1920, square, portrait 1080x1350, x, cinema; or "4:5"; fit: frame() again
  camera_360(kind="equirect", loc=None, cam=None)   the camera sees all around: equirect
      (2:1, 360 players, VR), dome (fisheye up), mirrorball; Cycles; None: a lens again
  stereo(mode="side", eyes=0.065, focus=None)   a picture for each eye in one file: side,
      over, anaglyph; focus: m where they meet (None: the subjects); mode None: one again
  passes(*names, clear=False)   passes still FILE.exr writes with the picture: depth mist
      normal position vector ao diffuse glossy emission shadow index material uv cryptomatte
  exr_channels(path)   the channels of an EXR file: ["ViewLayer.Depth.Z", ...]
  product_sheet(ob, path, views=("front","right","back","three-quarter","left","top"),
      size=480, title=None, background="#ffffff", columns=3)   ob from all sides at one
      scale, each named, the title over them; ob alone in the scene's light
## compositing: effects on the rendered picture, a photo behind, color per shot, tone, LUTs
  post(bloom=0, vignette=0, grain=0, contrast=0, aberration=0, flare=0, defocus=0)   effects
      in every frame, look and still: bloom glow round bright parts (1 is clear), vignette
      darker corners 0-1, grain 0-1, contrast -1 to 1, aberration color fringes 0-1, flare
      streaks and ghosts of the brightest parts 0-1, defocus depth of field by the render's
      depth, an f-stop (1.4 strong, 8 weak), sharp at the camera's focus; post(): none
  backdrop(path=None, fit="cover")   a photo behind what renders (cover or stretch), the
      film transparent; tone(transform="Standard") keeps its colors; None: none
  shadow_catcher(ob=None)   ob shows only the shadows on it, else transparent: the ground for
      a backdrop; its material lit (pbr); Cycles; None: none
  shot_color(start=None, look=None, exposure=None, saturation=None, warmth=None)   the color
      from frame start (or a shot's name) to the next: look neutral warm cool golden night
      bleach vivid noir dark bright, warmth -1 to 1; shot(color=) too; shot_color(): none
  tone(look="none", transform="AgX", exposure=None)   how light becomes color: transform AgX
      Filmic Standard (flat) "Khronos PBR Neutral" ACES (5.x); look punchy greyscale base
      high low "very high" "very low" "medium high" "medium low"; exposure in stops
  grade SRC OUT --lut FILE.cube [--strength 1]   rendered frames (a folder) or a picture
      through a 3D LUT as graders and cameras make them; OUT a folder or a file
## check: see the scene and find problems
  scene [--diff NAME] [--text FILE]   the scene in short; --diff: changes since checkpoint NAME
      or a --text FILE; --text: a line per object and material, for git
  snapshot [FILE] [--load FILE] [--no-geometry]   the whole scene as deterministic text for
      git: sorted objects, transforms, meshes (UV maps, shape keys, vertex groups and
      weights), materials (with shader node graphs), lights, cameras, curves, text,
      armatures (bones, pose and constraints), keyframes and drivers, modifiers, world,
      render settings; --load: replace the scene with a snapshot (format 1 or 2);
      --no-geometry: mesh counts and hashes, no vertices, faces, UVs, shape key deltas
      or vertex group weights
  diff-tokens A B [--context N] [--max-tokens N] [--json]   two files as text, unified, with
      what the change costs in tokens (-taken +added; a token is a character here); a file or -
      for stdin; --context: lines around each change (3); --json: the numbers alone
  inspect NAME [--why]   facts about objects (* and ? work); --why: why seen or not
  visible [--frame N]   each object's share of the picture (%), what hides behind others
  imgstats FILE [--at X Y]   brightness, contrast, % white, % black, saturation, noise;
      --at: color at pixel X Y, y from the top
  diff A B [--out FILE]   what changed between two pictures: share, where, how much; --out:
      the change in red
  measure A B [C]   gap or overlap per axis, which is above, middles apart; camera or light
      A: how far it aims off B; C: angle at B
  look FILE [--frame N] [--width 480] [--fast] [--crop NAME] [--views] [--shading M] [--gray]
      one frame as a small picture; --fast: Workbench, solid colors, the layout;
      --crop: NAME up close; --views: camera | front, side | top, the camera a red cone;
      --shading: random xray matcap flat texture cavity; --gray: values, % dark, middle, light
  pick X Y [--frame N] [--width 480]   what is at pixel X Y of a look picture that wide:
      object, point, distance, normal, material
  preview FILE [--count 8] [--columns 4] [--width 240]   frames in one picture, as look --fast
  check [DIR] [--video FILE] [--frames N] [--loop]   quality gate: the scene, frames, video;
      prints only problems: E must be fixed, W a hint; --frames: how many there are; --loop:
      the last frame leads into the first
## assets: import, export, deliver
  load(path, size=None, ground=True, at=(0,0,0), name=None)   a model file in: obj stl ply fbx
      glb gltf usd usdz abc, bvh (motion), or a .blend's objects; under an empty, the largest
      side size, its middle over at, standing on the ground; returns the empty
  import FILE [--size S] [--at X,Y,Z] [--name N] [--no-ground] [--probe] [--look PIC]   load()
      as a command, one line on what came in; --probe: only what the file holds (textures
      missing, animation, bones, cm or mm?), scene unchanged; --look: a picture of it alone
  export FILE [--objects P] [--no-modifiers] [--from M] [--look PIC] [--web] [--for ENGINE]
      objects to obj stl ply fbx glb gltf usd usdz abc, modifiers applied; read back and
      compared: points, materials, bones, the shape over the frames; --from MODEL: convert a
      model file, scene unchanged; --web: an .html beside a glb or gltf; --for unity unreal
      godot print (help exchange)
  deliver FILE   save a .blend with every image, font and sound packed in: it opens anywhere
  append(path, kind=None, names=None)   materials node_groups worlds objects collections
      actions images meshes texts of a .blend copied in; a name that exists is replaced; no
      kind: prints what the file has
  from_svg(path, depth=0.05, size=1, mat=None, name=None, mesh=False, loc=(0,0,0),
      rot=(90,0,0))   a logo: the filled shapes of an SVG, size across, standing like text();
      its colors as materials "SVG #rrggbb" unless mat; mesh: a mesh object
## exchange: game engines, 3D printing, a library of your own files
  printable(ob=None, height=None, wall=0.8, bed=(220, 220, 250), fix=False)   can it be 3D
      printed: size, volume, grams of PLA; E holes non-manifold inside-out too-big, W
      intersect thin overhang parts; height: mm tall; fix: merge, close holes, turn faces out
  library(text=None, add=None, kind=None, limit=10)   search your files: .blend contents,
      models, texture sets, HDRIs, Blender's node groups; each hit is the call that brings it
      in; add: a folder, kept; kind object material model texture hdri ...; no text: folders
export FILE --for unity|unreal|godot|print: their settings (unity unreal: .fbx, godot: .glb,
print: .stl), read back, then what to fix first: scale not applied, no UV, texture sizes,
heavy meshes, bones a point follows; print: printable() of each mesh.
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
      objects [{add: cube, name: Box, mat: Red, rigid: {mass: 2}, key: [{frame: 1, ...}]},
      {prop: mug}]; steps [{turntable: [Box]}]; --code, --to: the code it ran; --plan: dry run
  build_scene(spec)   build as a helper: spec a dict as in the file; returns the code it ran
  recipe [NAME] [--to FILE]   tested code to start a common scene from: turntable drop wave
      night product title cloth fence chain lamps path; brief: a scene file with shots and
      criteria to fill in; prints it and the commands after it; --to: writes it
  init [DIR] [--force]   a folder for an agent (.): client.py, CLAUDE.md, .claude/settings.json;
      also as blender-ai-first init after pip install blender-ai-first[bpy]
## script: a script into a scene: shot list, criteria, storyboard
  shot(name, start, end, subject=None, framing="medium", side="front", move="static",
      focus=None, transition="cut", lens=50, color=None)   a camera "Shot <name>" cut to at
      start, color: shot_color() from there:
      framing wide full medium close extreme (or a share; close: the head of a figure);
      side front back left right three-quarter high low above, of the subject's own front;
      move static push pull orbit crane handheld follow
  shot_list(entries)   shots one after the other: [{name, for: "2 s", subject, framing,
      from, move, focus, transition, color}]; the range ends with the last
  accept(*lines, clear=False)   criteria kept in the scene, tested by every check: NAME
      visible hidden moves still; NAME fills 10%+ (width or height; visible: area); NAME
      left of NAME; length 5 s; shots 3; no E, no W, no CODE; WHEN after them: in shot 2,
      at 24, 1-48, start, end
  criteria [LINE ...] [--clear]   accept() as a command; no LINE: the criteria there are
  shotlist   the shot list of the scene: frames, camera, lens, what it shows most, the move
  storyboard FILE [--width 240] [--columns 4]   the middle of each shot, fast, in a picture
A script: recipe brief --to brief.yaml (the scene, shots:, accept:), then build --plan, build,
storyboard, check (an unmet criterion is E accept), render --draft, sheet --shots, render.
## recovery: go back, stopped steps, crashes
  checkpoint [NAME] [--prune]   keep the scene as it is now; no NAME: list them; --prune:
      delete those of Blenders that are gone (old:NAME), say how much that frees
  restore NAME   back to a checkpoint, your variables follow; old:NAME: of a crashed Blender
  reset   forget your variables, keep bpy and the helpers
  vars   your variables: what they hold, Blender data by path
  gc   remove data nothing uses (meshes, images ... of deleted objects): memory comes back
  history [N] [--save FILE]   your last N steps that worked; FILE: all, for replay
  report FILE [--frames DIR] [--video FILE] [--steps N] [--notify URL] [--notify-title TEXT]
      for the user, at the end: Markdown of the check, the pictures and files in FILE's folder,
      the scene, the last N steps (30) and the cost; --notify: POST the result as JSON to URL
      when it is written (a webhook: a person or a pipeline learns the video is done; never
      fails the run)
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
  rotate [--every N]   a fresh session token, the old one stops at once; --every N: also on
      its own every N steps that change the scene (0: never)
A step past half the memory Blender may use says so once: gc, or save and restart.
  doctor [--blender PATH] [--fix]   what this machine can do, with or without a Blender:
      version, what your code meets in it, helpers, FFmpeg, GPU, Cycles devices, disk; E, W say
      what to change; --fix repairs the session folder and keeps a Blender whose drawing
      crashes from drawing
Where Blender cannot draw (no GPU context, start --no-gpu, doctor --fix), Cycles on the CPU
renders in place of EEVEE and Workbench: look, visible, render work, a line on stderr says so.
"""

