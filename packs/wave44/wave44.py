"""Wave 44-53 starter extension pack (client side).

Activate via:
    BLENDER_AI_FIRST_EXTENSIONS=packs/wave44 python3 client.py ...

`command` and `clientlib` are injected by the extension loader.
"""
import json
import math
import random
import struct
import wave

REFERENCE = """\
  scene_tree(focus=None, max_depth=4)   compact hierarchy of collections and objects
  prompt_context()   compact scene summary dict for multi-agent handoffs
  cable(a, b, sag=0.3, radius=0.015, segments=24, name="Cable")   sagging 3D cable curve
  array_radial(ob, count=6, radius=1.0, axis="Z", rotate=True)   radial linked copies
  array_grid(ob, nx=3, ny=3, dx=1.0, dy=1.0)   2D grid of linked copies
  explode_view(objects=None, factor=1.5, center=None)   push assembly parts radially apart
  mat_replace(old_mat, new_mat, collection=None, purge=True)   replace material across objects
  orphan_report()   count unused meshes, materials, images and lights
  autofix_scene(dry_run=False)   fix non-uniform scales, orphans and missing active camera
  look_preset(name="studio_clean")   curated world, lighting and tone look preset
"""

SFX_KINDS = ("whoosh", "pop", "click", "impact", "bass_drop", "tone")


def _generate_sfx_wav(kind, path, duration=0.4, freq=440.0, rate=44100):
    """Write a deterministic 16-bit mono PCM WAV for the requested procedural SFX kind."""
    if kind not in SFX_KINDS:
        raise ValueError("unknown sfx kind {!r} (choose from: {})".format(
            kind, ", ".join(SFX_KINDS)))
    duration = max(0.02, min(10.0, float(duration)))
    rate = int(rate)
    n_samples = max(1, int(duration * rate))
    rng = random.Random(42)
    frames = bytearray()
    phase = 0.0
    lp = 0.0

    for i in range(n_samples):
        t = i / rate
        u = i / n_samples
        if kind == "whoosh":
            env = math.sin(math.pi * u) ** 1.5
            noise = rng.uniform(-1.0, 1.0)
            cutoff = 0.05 + 0.35 * math.sin(math.pi * u)
            lp = lp + cutoff * (noise - lp)
            sample = lp * env * 0.9
        elif kind == "pop":
            f = freq * (2.2 - 1.7 * u)
            phase += 2.0 * math.pi * f / rate
            env = math.exp(-t * 18.0)
            sample = math.sin(phase) * env * 0.9
        elif kind == "click":
            env = math.exp(-t * 80.0)
            noise = rng.uniform(-1.0, 1.0)
            sample = (0.6 * noise + 0.4 * math.sin(2.0 * math.pi * freq * 3.0 * t)) * env * 0.9
        elif kind == "impact":
            f = max(40.0, 160.0 * math.exp(-t * 12.0))
            phase += 2.0 * math.pi * f / rate
            env = math.exp(-t * 8.0)
            thump = math.sin(phase)
            grit = rng.uniform(-1.0, 1.0) * math.exp(-t * 30.0)
            sample = (0.75 * thump + 0.25 * grit) * env * 0.95
        elif kind == "bass_drop":
            f = max(32.0, 140.0 * (1.0 - 0.78 * (u ** 0.7)))
            phase += 2.0 * math.pi * f / rate
            env = min(1.0, u * 20.0) * math.exp(-u * 2.5)
            sample = math.sin(phase) * env * 0.95
        else:
            env = min(1.0, u * 20.0) * min(1.0, (1.0 - u) * 20.0)
            sample = math.sin(2.0 * math.pi * freq * t) * env * 0.8

        clamped = max(-1.0, min(1.0, sample))
        frames.extend(struct.pack("<h", int(clamped * 32767.0)))

    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))
    return n_samples


@command("scene-tree", help="compact hierarchy tree of collections and objects",
         arguments=[(("--focus",), dict(default=None, help="collection or object name")),
                    (("--depth",), dict(type=int, default=4, help="max tree depth"))],
         reference="--focus NAME: show only one collection or object subtree")
def cmd_scene_tree(args, blender, out):
    code = "result = scene_tree(focus={!r}, max_depth={!r})".format(args.focus, args.depth)
    out(blender.run(code, kit=True))


@command("prompt-context", help="compact scene snapshot for multi-agent handoffs",
         arguments=[(("--json",), dict(dest="as_json", action="store_true",
                                       help="output machine-readable JSON"))],
         reference="--json: emit structured JSON instead of a terse one-liner")
def cmd_prompt_context(args, blender, out):
    info = blender.run("result = prompt_context()", kit=True)
    if args.as_json:
        out(json.dumps(info, sort_keys=True))
    else:
        line = (
            "blender={blender} engine={engine} res={res} frames={frames} "
            "cam={camera} objs={objects} lights={lights} mats={materials} orphans={orphans}"
        ).format(**info)
        out(line)


@command("sfx-synth", help="generate a procedural WAV sound effect without external deps",
         blender=False,
         arguments=[("kind", dict(choices=SFX_KINDS, help="SFX preset name")),
                    ("path", dict(help="output .wav path")),
                    (("--duration",), dict(type=float, default=0.4, help="seconds")),
                    (("--freq",), dict(type=float, default=440.0, help="base frequency Hz"))],
         reference="kinds: whoosh, pop, click, impact, bass_drop, tone")
def cmd_sfx_synth(args, blender, out):
    dest = clientlib.target(args.path)
    n_samples = _generate_sfx_wav(args.kind, dest, duration=args.duration, freq=args.freq)
    out("sfx-synth: {:s} -> {:s} ({:.2f}s, {:d} samples)".format(
        args.kind, dest, args.duration, n_samples))


@command("orphan-report", help="count unused meshes, materials, images and lights")
def cmd_orphan_report(args, blender, out):
    rep = blender.run("result = orphan_report()", kit=True)
    if rep["total"] == 0:
        out("orphans: none")
    else:
        parts = ["{}={}".format(k, v) for k, v in rep["counts"].items() if v]
        out("W orphan-data: {} total ({})".format(rep["total"], ", ".join(parts)))


@command("autofix", help="auto-fix unapplied non-uniform scales, orphans and active camera",
         arguments=[(("--dry",), dict(action="store_true", help="preview fixes without applying"))],
         reference="--dry: report what would be fixed without changing the scene")
def cmd_autofix(args, blender, out):
    res = blender.run("result = autofix_scene(dry_run={!r})".format(bool(args.dry)), kit=True)
    prefix = "autofix (dry): " if args.dry else "autofix: "
    if not res["actions"]:
        out(prefix + "nothing to fix")
    else:
        out(prefix + "; ".join(res["actions"]))


@command("look-preset", help="apply a curated world, lighting and tone look preset",
         arguments=[("name", dict(choices=("studio_clean", "noir", "warm_sunset", "clay",
                                           "cyberpunk"), help="preset name"))],
         reference="presets: studio_clean, noir, warm_sunset, clay, cyberpunk")
def cmd_look_preset(args, blender, out):
    res = blender.run("result = look_preset({!r})".format(args.name), kit=True)
    out(res)
