"""Wave 53 Pipeline, USD, Web-3D Export & Render-Budget helpers (Ideas 301-307)."""
import json
import os
import random
import tempfile
import time
import zipfile

REFERENCE = """\
  export_usd(filepath, selected_only=False, animation=False)               export scene to OpenUSD (.usd/.usdc/.usda)
  import_usd(filepath)                                                     import OpenUSD scene into Blender
  export_web(filepath, viewer_html=True, draco=True)                       export compressed .glb plus standalone HTML 3D viewer
  generate_lods(obj, levels=(1.0, 0.5, 0.2), apply_modifier=True)          generate decimated LOD0/LOD1/LOD2 mesh copies
  seed(value=42)                                                           set deterministic global seed (Python, Cycles, scene)
  pack_project(zip_path, include_blend=True)                               bundle .blend, textures, sounds & manifest into a portable ZIP
  render_budget_guard(out_dir, max_minutes=10.0, frames=None)              render frames until time budget, return speedup advice if cut short
  adaptive_sample_stop(target_noise=0.02, min_samples=16, max_samples=256) configure Cycles adaptive sampling & sample estimator
"""


def _pip_resolve_obj(obj):
    ob = bpy.data.objects.get(obj) if isinstance(obj, str) else obj
    if ob is None:
        raise ValueError("object not found: {!r}".format(obj))
    return ob


def _pip_filter_op_kwargs(op, kwargs):
    try:
        valid = set(op.get_rna_type().properties.keys())
        return {k: v for k, v in kwargs.items() if k in valid}
    except Exception:
        return kwargs


def export_usd(filepath, selected_only=False, animation=False):
    """Export the current Blender scene to OpenUSD (.usd/.usdc/.usda)."""
    if not hasattr(bpy.ops.wm, "usd_export"):
        raise RuntimeError("export_usd: this Blender build has no USD exporter")
    abs_path = os.path.abspath(filepath)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    kwargs = _pip_filter_op_kwargs(bpy.ops.wm.usd_export, {
        "filepath": abs_path,
        "selected_objects_only": bool(selected_only),
        "export_animation": bool(animation),
        "export_materials": True,
        "export_lights": True,
        "export_cameras": True,
    })
    bpy.ops.wm.usd_export(**kwargs)
    size = os.path.getsize(abs_path) if os.path.isfile(abs_path) else 0
    return {"filepath": abs_path, "bytes": size}


def import_usd(filepath):
    """Import an OpenUSD file into the current Blender scene."""
    if not hasattr(bpy.ops.wm, "usd_import"):
        raise RuntimeError("import_usd: this Blender build has no USD importer")
    abs_path = os.path.abspath(filepath)
    if not os.path.isfile(abs_path):
        raise ValueError("import_usd: file not found: {!r}".format(filepath))
    before = set(bpy.data.objects.keys())
    kwargs = _pip_filter_op_kwargs(bpy.ops.wm.usd_import, {"filepath": abs_path})
    bpy.ops.wm.usd_import(**kwargs)
    added = sorted(set(bpy.data.objects.keys()) - before)
    return {"filepath": abs_path, "imported_objects": added}


def export_web(filepath, viewer_html=True, draco=True):
    """Export a web-ready .glb file and optionally generate a standalone index.html viewer."""
    abs_path = os.path.abspath(filepath)
    if not abs_path.lower().endswith(".glb"):
        abs_path += ".glb"
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    kwargs = _pip_filter_op_kwargs(bpy.ops.export_scene.gltf, {
        "filepath": abs_path,
        "export_format": "GLB",
        "export_draco_mesh_compression_enable": bool(draco),
    })
    bpy.ops.export_scene.gltf(**kwargs)
    html_path = None
    if viewer_html:
        html_path = os.path.join(os.path.dirname(abs_path), "index.html")
        glb_name = os.path.basename(abs_path)
        viewer = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script type="module" src="https://unpkg.com/@google/model-viewer/dist/model-viewer.min.js"></script>
<style>html,body{{margin:0;height:100%;background:#111}}model-viewer{{width:100%;height:100%}}</style>
</head>
<body>
<model-viewer src="{glb}" camera-controls auto-rotate shadow-intensity="1"></model-viewer>
</body>
</html>
""".format(title=glb_name, glb=glb_name)
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(viewer)
    return {
        "glb": abs_path,
        "bytes": os.path.getsize(abs_path) if os.path.isfile(abs_path) else 0,
        "viewer_html": html_path,
    }


def generate_lods(obj, levels=(1.0, 0.5, 0.2), apply_modifier=True):
    """Generate decimated LOD mesh copies (LOD0, LOD1, ...) from a source mesh object."""
    src = _pip_resolve_obj(obj)
    if src.type != "MESH":
        raise ValueError("generate_lods: '{}' is not a MESH".format(src.name))
    created = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for idx, ratio in enumerate(levels):
        r = max(0.05, min(1.0, float(ratio)))
        lod_name = "{}_LOD{}".format(src.name, idx)
        dup = src.copy()
        dup.data = src.data.copy()
        dup.name = lod_name
        bpy.context.collection.objects.link(dup)
        if r < 0.999:
            mod = dup.modifiers.new("LOD_Decimate", "DECIMATE")
            mod.ratio = r
            if apply_modifier:
                depsgraph.update()
                eval_ob = dup.evaluated_get(depsgraph)
                baked = bpy.data.meshes.new_from_object(eval_ob)
                dup.modifiers.clear()
                dup.data = baked
        created.append({
            "name": dup.name,
            "ratio": r,
            "polys": len(dup.data.polygons),
            "verts": len(dup.data.vertices),
        })
    return created


def seed(value=42):
    """Set a reproducible global seed across Python random, Cycles, and scene metadata."""
    val = int(value)
    random.seed(val)
    sc = bpy.context.scene
    sc["aif_seed"] = val
    cycles_set = False
    if hasattr(sc, "cycles") and hasattr(sc.cycles, "seed"):
        sc.cycles.seed = val
        cycles_set = True
    return {"seed": val, "cycles_seed_set": cycles_set}


def pack_project(zip_path, include_blend=True):
    """Bundle the current .blend, external images/sounds, and a manifest into a portable ZIP."""
    abs_zip = os.path.abspath(zip_path)
    os.makedirs(os.path.dirname(abs_zip), exist_ok=True)
    bundled = []
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(abs_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if include_blend:
                blend_tmp = os.path.join(tmp, "scene.blend")
                bpy.ops.wm.save_as_mainfile(filepath=blend_tmp, copy=True)
                zf.write(blend_tmp, "scene.blend")
                bundled.append("scene.blend")
            for group, items in (("textures", bpy.data.images), ("audio", bpy.data.sounds)):
                for item in items:
                    fpath = bpy.path.abspath(getattr(item, "filepath", ""))
                    if fpath and os.path.isfile(fpath):
                        arc = "{}/{}".format(group, os.path.basename(fpath))
                        if arc not in bundled:
                            zf.write(fpath, arc)
                            bundled.append(arc)
            manifest = {
                "blender_version": bpy.app.version_string,
                "scene": bpy.context.scene.name,
                "objects": len(bpy.context.scene.objects),
                "files": bundled,
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return {"zip_path": abs_zip, "files": bundled, "bytes": os.path.getsize(abs_zip)}


def render_budget_guard(out_dir, max_minutes=10.0, frames=None):
    """Render frames sequentially within a time budget and return speedup recommendations if exceeded."""
    sc = bpy.context.scene
    abs_dir = os.path.abspath(out_dir)
    os.makedirs(abs_dir, exist_ok=True)
    frame_list = list(frames) if frames is not None else list(range(sc.frame_start, sc.frame_end + 1))
    budget_sec = max(0.01, float(max_minutes) * 60.0)
    t0 = time.monotonic()
    rendered = []
    stopped_early = False

    for f in frame_list:
        elapsed = time.monotonic() - t0
        if rendered and elapsed >= budget_sec:
            stopped_early = True
            break
        sc.frame_set(int(f))
        out_file = os.path.join(abs_dir, "frame_{:04d}.png".format(int(f)))
        sc.render.filepath = out_file
        bpy.ops.render.render(write_still=True)
        rendered.append(int(f))

    total_sec = max(0.001, time.monotonic() - t0)
    avg_sec = total_sec / max(1, len(rendered))
    remaining = len(frame_list) - len(rendered)
    advice = None
    if stopped_early and remaining > 0:
        needed_speedup = (avg_sec * len(frame_list)) / budget_sec
        advice = "reduce samples or resolution by {:.1f}x to fit {:.1f} min budget".format(
            needed_speedup, float(max_minutes)
        )
    return {
        "rendered": rendered,
        "remaining": remaining,
        "stopped_early": stopped_early,
        "elapsed_sec": round(total_sec, 3),
        "avg_sec_per_frame": round(avg_sec, 3),
        "advice": advice,
    }


def adaptive_sample_stop(target_noise=0.02, min_samples=16, max_samples=256,
                         measured_noise=None, current_samples=None):
    """Configure Cycles adaptive sampling and optionally compute recommended samples from measured noise."""
    sc = bpy.context.scene
    t_noise = max(0.001, float(target_noise))
    lo = max(1, int(min_samples))
    hi = max(lo, int(max_samples))
    recommended = hi
    if measured_noise is not None and current_samples is not None and float(measured_noise) > 0:
        ratio = float(measured_noise) / t_noise
        est = int(round(int(current_samples) * (ratio * ratio)))
        recommended = max(lo, min(hi, est))
    if hasattr(sc, "cycles"):
        if hasattr(sc.cycles, "use_adaptive_sampling"):
            sc.cycles.use_adaptive_sampling = True
        if hasattr(sc.cycles, "adaptive_threshold"):
            sc.cycles.adaptive_threshold = t_noise
        if hasattr(sc.cycles, "adaptive_min_samples"):
            sc.cycles.adaptive_min_samples = lo
        if hasattr(sc.cycles, "samples"):
            sc.cycles.samples = recommended
    return {
        "target_noise": t_noise,
        "min_samples": lo,
        "max_samples": hi,
        "recommended_samples": recommended,
    }
