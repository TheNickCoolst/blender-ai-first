"""Tests for look's preview on a software GPU (llvmpipe, `_slow_preview` in kit.py): Cycles on
the CPU draws it in place of EEVEE, 24 s -> under 1 s for the default cube at 480 x 270. The
scene keeps EEVEE; toon materials and BLENDER_AI_FIRST_PREVIEW=eevee keep EEVEE for look too.
Where Blender draws on a real GPU or none, look is as before: only that is checked there.
Blender 4.x knows its GPU only after its first picture (no gpu.init), so until then look renders
with EEVEE there.

    python3 tests/test_preview.py /path/to/blender       # or a Python with the bpy module
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import blender_path, check, finish, start, stop  # noqa: E402
from test_qc import cli, run  # noqa: E402

NOTE = "Cycles on the CPU draws look's preview in place of EEVEE"
EEVEE = "bpy.context.scene.render.engine in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT')"


def device():
    return run("import gpu\ntry:\n    result = gpu.platform.device_type_get()\n"
               "except Exception:\n    result = 'NONE'").strip().strip('"')


def slow(setting=""):
    """_slow_preview of the scene as look asks it, with BLENDER_AI_FIRST_PREVIEW=setting."""
    return run("import os\nos.environ['BLENDER_AI_FIRST_PREVIEW'] = {!r}\n"
               "with _aif['_previewing']():\n"
               "    result = _aif['_slow_preview'](bpy.context.scene)\n"
               "os.environ.pop('BLENDER_AI_FIRST_PREVIEW')".format(setting)).strip()


def test(directory):
    run("bpy.ops.wm.read_homefile(use_factory_startup=True)")
    run("bpy.context.scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT'"
        " in [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties['engine']"
        ".enum_items] else 'BLENDER_EEVEE'")
    # Blender 4.x opens its GPU context with the first picture (no gpu.init): before it, the kind
    # of GPU is not known and look renders with EEVEE. The agent looks --fast first anyway.
    cli("look", os.path.join(directory, "fast.jpg"), "--fast")
    began = time.perf_counter()
    code, text = cli("look", os.path.join(directory, "a.jpg"))
    seconds = time.perf_counter() - began
    kind = device()
    check("look of an EEVEE scene answers", code == 0 and "480x270" in text, repr(text[-300:]))
    check("the scene keeps EEVEE after look", run("result = " + EEVEE).strip() == "true")
    if kind != "SOFTWARE":
        check("not a software GPU ({:s}): no preview note".format(kind), NOTE not in text,
              repr(text[-300:]))
        return
    check("software GPU: look says once that Cycles draws the preview", NOTE in text,
          repr(text[-300:]))
    check("software GPU: look of the default cube in under 8 s (EEVEE took 24 s)",
          seconds < 8.0, "{:.1f} s".format(seconds))
    code, text = cli("look", os.path.join(directory, "b.jpg"))
    check("the note comes once", code == 0 and NOTE not in text, repr(text[-300:]))
    # Half the samples of the scene's EEVEE (64), as a look of a Cycles scene: the denoiser
    # hides it at a look's size, a room lit from inside 7 -> 3.5 s.
    run("_aif['preview_samples'] = []\n"
        "def _preview_seen(scene, *args):\n"
        "    _aif['preview_samples'].append(scene.cycles.samples)\n"
        "bpy.app.handlers.render_pre.append(_preview_seen)\n"
        "bpy.data.objects['Cube'].location.x += 0.1")
    try:
        cli("look", os.path.join(directory, "c.jpg"))
    finally:
        seen = run("bpy.app.handlers.render_pre.remove(_preview_seen)\n"
                   "import _cycles\n"
                   "result = [_aif.pop('preview_samples'), bpy.context.scene.eevee"
                   ".taa_render_samples, bool(getattr(_cycles, 'with_openimagedenoise', 0))]")
    samples, eevee, denoise = json.loads(seen)
    check("the preview renders half the scene's EEVEE samples (denoised)",
          samples == [max(8, min(64, eevee) // 2) if denoise else min(64, eevee)],
          seen.strip())
    # A draft is a preview too: Cycles, 4 times faster than EEVEE there; the full render keeps
    # EEVEE (only the engine is checked for it: an EEVEE frame takes seconds here).
    run("_aif['draft_engines'] = []\n"
        "def _draft_seen(scene, *args):\n"
        "    _aif['draft_engines'].append(scene.render.engine)\n"
        "bpy.app.handlers.render_pre.append(_draft_seen)")
    try:
        code, text = cli("render", os.path.join(directory, "draft"), "--draft", "--end", "1")
    finally:
        engines = run("bpy.app.handlers.render_pre.remove(_draft_seen)\n"
                      "result = _aif.pop('draft_engines')").strip()
    check("render --draft: Cycles draws the draft too", code == 0 and engines == '["CYCLES"]',
          engines + " " + repr(text[-200:]))
    check("... and the scene keeps EEVEE", run("result = " + EEVEE).strip() == "true")
    code, text = cli("critique")
    check("critique renders with it too", code == 0 and "composition" in text, repr(text[:200]))
    # Toon: Cycles has no Shader to RGB, EEVEE stays (the test only checks the choice: a
    # render with EEVEE here takes seconds).
    run("ob = bpy.data.objects['Cube']\nob.data.materials.clear()\n"
        "ob.data.materials.append(toon('Toon', '#c0392b', '#401010'))")
    check("toon materials keep EEVEE for the preview",
          slow() == "false")
    run("bpy.data.objects['Cube'].data.materials.clear()")
    check("BLENDER_AI_FIRST_PREVIEW=eevee keeps EEVEE",
          slow("eevee") == "false")
    check("as look renders, without toon: Cycles", slow() == "true")
    check("outside look (render, still) EEVEE stays",
          run("result = _aif['_slow_preview'](bpy.context.scene)").strip() == "false")


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process, _session = start(blender, directory)
        # Commands write only into the folder they run in: the pictures go into work/.
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            test(work)
        finally:
            os.chdir(HERE)
            stop(process)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
