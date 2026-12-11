"""Tests for a headless AI-first Blender doing the work of an agent, operators included.

    python3 tests/test_headless.py /path/to/blender       # or a Python with the bpy module

Starts one headless AI-first Blender and drives it by bpy.ops, as an agent's code does:
objects, modifiers, modes, materials, keys, a preset, three render engines, glTF and FBX, a
video. In the end Blender quits, and its output must not have a single error trace.

(Until wave 24 noui.py removed Blender's interface here. Measured, it gave the agent nothing:
the same memory, 12 ms more at the start, and no line less in what `api` shows, which leaves
the interface out by itself. It is gone; this is what its test kept of the work.)
"""
import contextlib
import io
import os
import re
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import NO_GPU, blender_path, check, finish, skip, start, stop  # noqa: E402
import client  # noqa: E402
import soundlib  # noqa: E402

NEW_FILE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"

WORK = '''
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
scene = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 1))
cube = bpy.context.active_object
bpy.ops.object.modifier_add(type='BEVEL')
cube.modifiers.new("Smooth", 'SUBSURF')
bpy.ops.object.shade_smooth()
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.subdivide()
bpy.ops.object.mode_set(mode='SCULPT')
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 1))
ball = bpy.context.active_object
bpy.ops.object.shade_smooth()
bpy.ops.node.new_geometry_nodes_modifier()
bpy.ops.mesh.primitive_monkey_add(location=(-3, 0, 1))
bpy.ops.mesh.primitive_plane_add(size=30)
bpy.ops.object.text_add(location=(0, -3, 0))
bpy.ops.object.armature_add(location=(5, 0, 0))
bpy.ops.object.mode_set(mode='POSE')
bpy.ops.object.mode_set(mode='OBJECT')
for i, ob in enumerate(ob for ob in scene.objects if ob.type in {'MESH', 'FONT'}):
    mat, tree = material("Paint %d" % i)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.8, 0.3 * i % 1, 0.2, 1)
    tree.links.new(bsdf.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    ob.data.materials.append(mat)
scene.frame_start, scene.frame_end = 1, 4
scene.frame_set(1)
bpy.ops.object.select_all(action='DESELECT')
ball.select_set(True)
bpy.context.view_layer.objects.active = ball
bpy.ops.anim.keyframe_insert_by_name(type="Location")
key(ball, 4, location=(3, 0, 3))
light('SUN', "Sun", 3.0, rot=(45, 0, 30))
bpy.ops.object.camera_add(location=(0, -14, 5), rotation=(1.3, 0, 0))
scene.camera = bpy.context.active_object
bpy.ops.object.select_all(action='SELECT')
bpy.ops.view3d.camera_to_view_selected()
scene.render.resolution_x, scene.render.resolution_y = 160, 90
heights = []
for frame in (1, 4):
    scene.frame_set(frame)
    heights.append(round(ball.location.z, 3))
result = {
    "objects": sorted(ob.type for ob in scene.objects),
    "modifiers": [mod.type for mod in cube.modifiers] + [mod.type for mod in ball.modifiers],
    "smooth": bool(ball.data.polygons[0].use_smooth),
    "edited": len(cube.data.vertices),
    "heights": heights,
}
'''

RENDER = '''
import numpy as np
scene = bpy.context.scene
engine = {engine!r}
if engine == 'BLENDER_EEVEE' and bpy.app.version < (5, 0, 0):
    engine = 'BLENDER_EEVEE_NEXT'
scene.render.engine = engine
scene.eevee.taa_render_samples = 4
scene.cycles.samples = 4
scene.cycles.device = 'CPU'
path = os.path.join({directory!r}, {engine!r} + ".png")
scene.render.filepath = path
bpy.ops.render.render(write_still=True)
pixels = aif_pixels(path)[:, :, :3]
result = [list(pixels.shape), float(pixels.std())]
'''

EXPORT = '''
path = os.path.join({directory!r}, "scene")
bpy.ops.export_scene.gltf(filepath=path + ".glb", export_format='GLB')
bpy.ops.export_scene.fbx(filepath=path + ".fbx")
before = len(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=path + ".glb")
from_gltf = len(bpy.data.objects) - before
before = len(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=path + ".fbx")
result = [os.path.getsize(path + ".glb"), from_gltf, os.path.getsize(path + ".fbx"),
          len(bpy.data.objects) - before]
'''

PRESET = '''
scene = bpy.context.scene
scene.render.fps = 30
done = bpy.ops.script.execute_preset(filepath=bpy.utils.preset_find("24", "framerate"),
                                     menu_idname="RENDER_MT_framerate_presets")
result = [sorted(done), scene.render.fps]
'''

# A Python exception in the output of Blender.
ERRORS = re.compile(r"Traceback|Exception in|\w+Error: ")


def run(blender, code, _label="Test"):
    return blender.run(code, kit=True)


def cli(*argv):
    """client.py in this session, as an agent calls it; returns (exit code, output)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = client.main(list(argv))
    return code, buffer.getvalue()


def test_work(blender, directory):
    run(blender, NEW_FILE, "New scene")
    made = run(blender, WORK, "Build a scene")
    check("objects, modifiers, edit and sculpt mode, smooth shading, materials and keys",
          made["objects"].count("MESH") == 4 and "FONT" in made["objects"] and
          "ARMATURE" in made["objects"] and made["modifiers"] == ["BEVEL", "SUBSURF", "NODES"] and
          made["smooth"] and made["edited"] > 8 and made["heights"] == [1.0, 3.0], str(made))
    for engine in ("BLENDER_WORKBENCH", "BLENDER_EEVEE", "CYCLES"):
        if NO_GPU and engine != "CYCLES":
            # bpy.ops.render.render of a drawn engine, no stand-in: it ends a Blender that
            # cannot draw (macOS Intel). The kit's renders below have Cycles stand in.
            skip("renders with " + engine)
            continue
        shape, spread = run(blender, RENDER.format(engine=engine, directory=directory), "Render")
        check("renders with " + engine, shape == [90, 160, 3] and spread > 0.01,
              "%s, spread %.3f" % (shape, spread))
    sizes = run(blender, EXPORT.format(directory=directory), "Export")
    check("glTF and FBX export, and import again", sizes[0] > 1000 and sizes[1] > 0 and
          sizes[2] > 1000 and sizes[3] > 0, str(sizes))

    frames = os.path.join(directory, "frames")
    video = os.path.join(directory, "film.mp4")
    run(blender, "scene = bpy.context.scene\nscene.render.engine = 'BLENDER_WORKBENCH'\n"
                 "for frame in range(1, 5):\n"
                 "    aif_render_frame(frame, os.path.join({!r}, '%04d.png' % frame))".format(frames))
    count = run(blender, "result = aif_encode({!r}, {!r})".format(frames, video), "Video")
    check("a video cut in the sequencer, H.264", count == 4 and os.path.getsize(video) > 1000,
          "%s frames, %d bytes" % (count, os.path.getsize(video) if os.path.exists(video) else 0))
    trimmed = os.path.join(directory, "trimmed.mp4")
    made = run(blender, "result = aif_trim({!r}, {!r}, 0.0, 0.08)".format(video, trimmed),
               "Trim")
    length = run(blender, "clip = bpy.data.movieclips.load({!r})\n"
                          "result = clip.frame_duration\n"
                          "bpy.data.movieclips.remove(clip)".format(trimmed))
    check("a video trimmed to its first two frames",
          made[0] == 2 and abs(made[1] - 0.08) < 0.01 and length == 2 and
          os.path.getsize(trimmed) > 1000, "%s, %s frames" % (made, length))
    cut = os.path.join(directory, "cut.mp4")
    made = run(blender, "result = aif_cut({!r}, {!r}, 0.04, 0.08)".format(video, cut), "Cut")
    length = run(blender, "clip = bpy.data.movieclips.load({!r})\n"
                          "result = clip.frame_duration\n"
                          "bpy.data.movieclips.remove(clip)".format(cut))
    check("a video cut in the middle keeps the rest",
          made[0] == 3 and abs(made[1] - 0.12) < 0.01 and length == 3 and
          os.path.getsize(cut) > 1000, "%s, %s frames" % (made, length))
    cli_trim = os.path.join(directory, "cli-trim.mp4")
    code, text = cli("--allow-outside", "trim", video, cli_trim, "--start", "0",
                     "--end", "0.08")
    check("client.py trim writes a video",
          code == 0 and os.path.getsize(cli_trim) > 1000 and "2 frames" in text,
          text.strip())
    code, text = cli("--allow-outside", "trim", video, os.path.join(directory, "bad.mp4"),
                     "--start", "0.1", "--end", "0.05")
    check("client.py trim refuses an end before its start",
          code == 1 and "after --start" in text, text.strip())
    cli_cut = os.path.join(directory, "cli-cut.mp4")
    code, text = cli("--allow-outside", "cut", video, cli_cut, "--start", "0.04",
                     "--end", "0.08")
    check("client.py cut writes a video",
          code == 0 and os.path.getsize(cli_cut) > 1000 and "3 frames" in text,
          text.strip())
    code, text = cli("--allow-outside", "cut", video, os.path.join(directory, "all.mp4"),
                     "--start", "0", "--end", "1")
    check("client.py cut refuses the whole video",
          code == 1 and "whole video" in text, text.strip())
    if run(blender, "result = bool(bpy.app.build_options.audaspace)"):
        wav = os.path.join(directory, "tone.wav")
        soundlib.write(wav, 1, 8000, [[0.1] * 1600])
        with_audio = os.path.join(directory, "with-audio.mp4")
        run(blender, "result = aif_encode({!r}, {!r}, audio={!r})".format(
            frames, with_audio, wav), "Video with sound")
        audio_trim = os.path.join(directory, "audio-trim.mp4")
        made = run(blender, "result = aif_trim({!r}, {!r}, 0.0, 0.08)".format(
            with_audio, audio_trim), "Trim with sound")
        audio_cut = os.path.join(directory, "audio-cut.mp4")
        cut_made = run(blender, "result = aif_cut({!r}, {!r}, 0.04, 0.08)".format(
            with_audio, audio_cut), "Cut with sound")
        check("trim and cut keep the sound of a video",
              made[0] == 2 and cut_made[0] == 3 and
              os.path.getsize(audio_trim) > 1000 and os.path.getsize(audio_cut) > 1000,
              "%s %s" % (made, cut_made))
    else:
        skip("trim and cut keep the sound of a video", "this Blender has no Audaspace")
    check("a preset operator finds its menu", run(blender, PRESET) == [["FINISHED"], 24])


def main():
    blender_exe = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender_exe, directory)
        # Read what Blender prints while it runs, a full pipe would stop it.
        output = []
        reader = threading.Thread(target=lambda: output.extend(process.stdout), daemon=True)
        reader.start()
        ended = False
        try:
            blender = client.Blender(pid=process.pid)
            test_work(blender, directory)
            blender.close()
        finally:
            ended = stop(process)
            reader.join(10)
        errors = [line.rstrip() for line in output if ERRORS.search(line)]
        check("Blender quits by itself", ended and process.returncode == 0,
              "exit %s" % process.returncode)
        check("no error trace in the output of Blender, also not at the end", not errors,
              " | ".join(errors[:6]))
    return finish()


if __name__ == "__main__":
    sys.exit(main())
