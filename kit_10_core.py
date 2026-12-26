"""kit_10_core.py (kit part, loaded with the other kit_*.py parts).

Core helpers: colors, materials, objects, light, world, camera, keys, render settings.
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
    _name_text(name, "material", "Gold")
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
    """Degrees to radians. Angles that all look like radians (a part of one not whole, none past
    6.3) give a warning on the agent's line: rot= is in degrees, 0.35 is no tilt to see."""
    angles = tuple(angles)
    turned = [a for a in angles if a]
    if turned and all(abs(a) < 6.3 for a in turned) and any(a != round(a) for a in turned):
        import sys
        import warnings
        # Only for angles the agent gave a helper (add, light, dup ...) itself: a helper that
        # calls another (landscape turns its trees by dup) means its own small angles.
        caller = sys._getframe(2)
        if caller is None or caller.f_code.co_filename == _radians.__code__.co_filename:
            return tuple(math.radians(a) for a in angles)
        warnings.warn("rot= is in degrees, these look like radians (all under 6.3, not whole): "
                      "math.degrees() them; rot=(90, 0, 0) is a quarter turn", stacklevel=3)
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
    ob = _named(ob)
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
    _name_text(name, "", "Box")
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
    """(x, y, z) of a point, or of an object in the world: the middle of its box when it has a
    shape (a mug, a figure, a lathe() turned from its base: their origin is at the bottom, a
    camera aimed there had the subject above the middle of the picture, and frame() could only
    back away), else where it is (an empty, a light)."""
    if isinstance(target, str):
        target = _object_of(target, "target")
    if isinstance(target, bpy.types.Object):
        bpy.context.view_layer.update()
        if target.type not in {'EMPTY', 'LIGHT', 'CAMERA', 'SPEAKER', 'LIGHT_PROBE',
                               'ARMATURE', 'LATTICE'}:
            depsgraph = bpy.context.evaluated_depsgraph_get()
            shown = target.evaluated_get(depsgraph)
            corners = [shown.matrix_world @ Vector(c) for c in shown.bound_box]
            if max((c - corners[0]).length for c in corners) > 1e-6:
                return sum(corners, Vector()) / len(corners)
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
    ob = _named(ob)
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
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not 0 < fps < 10000:
        raise ValueError("fps: frames a second, a number above 0 like 24 or 29.97, not {!r}"
                         .format(fps))
    render.fps = max(1, round(fps))
    render.fps_base = render.fps / fps


def clear(frames=1, fps=24):
    # Before anything goes: frames 0 gave the range 0-0 with frame 1 shown, fps 0 a division by
    # zero after the scene was gone.
    import numbers
    if isinstance(frames, bool) or not isinstance(frames, numbers.Integral) or frames < 1:
        raise ValueError("clear(frames): a whole number of frames, 1 or more, not {!r}".format(
            frames))
    if isinstance(fps, bool) or not isinstance(fps, numbers.Real) or not 0 < fps < 1000:
        raise ValueError("clear(fps): frames a second, more than 0, not {!r}".format(fps))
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
    cam = _camera_make(loc, target, lens, ortho, name)
    # A scene of shots is seen through the cameras its markers name, frame by frame: this one
    # would be the scene's camera and yet in no picture, and nothing said so.
    cuts = sorted((m.frame, m.camera.name) for m in bpy.context.scene.timeline_markers
                  if m.camera is not None and m.camera != cam)
    if cuts:
        import warnings
        warnings.warn("camera: {:s} is in no picture, the scene cuts between cameras at "
                      "markers ({:s}): cut(frame, cam) puts it in, or move the camera of "
                      "the shot".format(cam.name, _names_short([n for _f, n in cuts])),
                      stacklevel=2)
    return cam


def _camera_make(loc, target, lens=35, ortho=None, name="Camera"):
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
    child = _named(child, "child")
    parent = _named(parent, "parent")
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
    ob = _named(ob)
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
    ob = _named(ob)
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
    """What frame() fits by default: every object with a surface, except the background that is
    longer than every solid object: planes (a mesh whose box is under 1 % as thick as it is
    long), such as ground, sky and backdrop; ground of hills (a mesh lying flat, its height
    under a tenth of its width); a room or a dome the camera is inside. A scene of background
    only keeps it all."""
    shown = {ob: ob.evaluated_get(depsgraph) for ob in scene.objects if _has_surface(ob)}
    sides = {ob: sorted(ev.dimensions) for ob, ev in shown.items()}
    eye = scene.camera.matrix_world.translation if scene.camera is not None else None
    back = set()
    for ob, s in sides.items():
        if ob.type != 'MESH':
            continue
        if s[0] < 0.01 * s[2]:
            back.add(ob)
            continue
        corners = [shown[ob].matrix_world @ Vector(c) for c in shown[ob].bound_box]
        low = Vector([min(c[i] for c in corners) for i in range(3)])
        high = Vector([max(c[i] for c in corners) for i in range(3)])
        size = high - low
        if size.z < 0.1 * min(size.x, size.y) or (eye is not None and all(
                low[i] < eye[i] < high[i] for i in range(3))):
            back.add(ob)
    solid = max((s[2] for ob, s in sides.items() if ob not in back), default=None)
    if solid is None:
        return list(sides)
    return [ob for ob, s in sides.items() if ob not in back or s[2] <= solid]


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
    if cam is not None and cam.type != 'CAMERA':
        raise RuntimeError("{:s} is no camera".format(cam.name))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    if objects is None:
        objects = _subjects(scene, depsgraph)
    # One object or names do too.
    if isinstance(objects, (str, bpy.types.Object)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    if cam is None:
        # No camera yet: one from the front, a little to the side and above, aimed at the
        # middle of the objects; how far it stands is what follows.
        points = _frame_points(scene, objects, frames)
        if not points:
            raise ValueError("frame() has no objects to fit")
        low = Vector([min(p[i] for p in points) for i in range(3)])
        high = Vector([max(p[i] for p in points) for i in range(3)])
        middle, size = (low + high) / 2, max((high - low).length, 0.1)
        # A camera that is not the scene's stays: camera() replaces one of its name.
        name = next(n for n in ["Camera"] + ["Camera {:d}".format(i) for i in range(2, 999)]
                    if n not in bpy.data.objects and n + " Target" not in bpy.data.objects)
        cam = camera(middle + Vector((0.45, -1.0, 0.4)) * 2 * size, tuple(middle), name=name)
        depsgraph = bpy.context.evaluated_depsgraph_get()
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
        # The albedo and normal passes that guide the denoiser, cleaned the fast way: at the
        # samples of an agent's render as good as ACCURATE (PSNR 55 dB), a frame twice as fast
        # (640x360, 16 samples, 4 cores: 1.8 -> 0.9 s). film(denoise="accurate") goes back.
        scene.cycles.denoising_prefilter = 'FAST'


# The GPU Cycles renders on with device="AUTO", found once: (kind, names) or None.
_AUTO_GPU = []
# Kinds whose kernels come ready to run: HIP, Metal and oneAPI build theirs at the first render,
# minutes, so AUTO leaves them to device="GPU".
_AUTO_GPU_KINDS = ("OPTIX", "CUDA")


def _nvidia_driver():
    """True where an NVIDIA driver is installed (Linux: /proc/driver/nvidia, Windows: nvcuda.dll):
    elsewhere device="AUTO" asks Cycles for no GPU at all, which costs nothing and starts no
    GPU library in a machine that has none (CI runners, macOS)."""
    import sys
    if sys.platform.startswith("linux"):
        return os.path.exists("/proc/driver/nvidia/version")
    if os.name == "nt":
        root = os.environ.get("SystemRoot", r"C:\Windows")
        return os.path.exists(os.path.join(root, "System32", "nvcuda.dll"))
    return False


def _auto_gpu():
    """A real GPU for Cycles, with ready kernels (_AUTO_GPU_KINDS): its kind, else None. Not a
    virtual machine's (Apple Paravirtual device: a render there never ends), not with
    BLENDER_AI_FIRST_GPU=off. Asked once a session."""
    if not _AUTO_GPU:
        found = None
        addon = bpy.context.preferences.addons.get("cycles")
        if addon is not None and not _gpu_off() and _nvidia_driver():
            prefs = addon.preferences
            before = prefs.compute_device_type
            for kind in _AUTO_GPU_KINDS:
                try:
                    prefs.compute_device_type = kind
                except TypeError:
                    continue
                # Only this kind: asking all of them starts HIP, oneAPI and Metal too.
                prefs.get_devices_for_type(kind)
                devices = [d for d in prefs.devices if d.type == kind and
                           "paravirtual" not in d.name.lower()]
                if devices:
                    found = kind
                    for device in prefs.devices:
                        device.use = device in devices
                    break
            if found is None:
                with contextlib.suppress(TypeError):
                    prefs.compute_device_type = before
        _AUTO_GPU.append(found)
    return _AUTO_GPU[0]


def _device(scene, device):
    """Cycles on the CPU or the GPU (OptiX, CUDA, HIP, Metal, oneAPI: the best there is);
    AUTO: on a GPU with ready kernels where there is one (_auto_gpu), else the CPU."""
    kind = str(device).upper()
    if kind == "AUTO":
        if hasattr(scene, "cycles"):
            scene.cycles.device = 'GPU' if _auto_gpu() else 'CPU'
        return
    if kind not in ("CPU", "GPU"):
        raise ValueError("no device {!r}, use CPU, GPU or AUTO".format(device))
    if kind == "GPU" and use_gpu() == "CPU":
        raise RuntimeError("no GPU for Cycles in this Blender (doctor lists its devices): "
                           "render_setup(..., device=\"CPU\")")
    scene.cycles.device = kind


# A draft (render_setup(quality="draft"), render --draft): samples at most, by engine, and the
# levels of subdivision at render at most. Half the size besides.
_DRAFT_SAMPLES = {"EEVEE": 8, "CYCLES": 16}
_DRAFT_SUBDIVISION = 1


def render_setup(width, height, fps=24, samples=32, flat_colors=True, engine="AUTO",
                 device="AUTO", quality="final"):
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


