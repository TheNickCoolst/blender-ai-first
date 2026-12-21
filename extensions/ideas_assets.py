"""Ideas 241 to 270: asset generation, cinematics and animation commands.

Client side of extensions/wave47.blender.py, wave48.blender.py and wave49.blender.py.
"""
import json

REFERENCE = """\
lipsync-phonemes OBJECT [--text TEXT | --file FILE] [--start F] [--strength S] [--shape open]   idea 253: viseme keyframes on the mouth shape key
"""


@command("lipsync-phonemes", help="viseme lipsync from text or viseme times (idea 253)",
         arguments=[("object", dict()),
                    (("--text",), dict(default=None)),
                    (("--file",), dict(default=None)),
                    (("--start",), dict(type=int, default=None)),
                    (("--strength",), dict(type=float, default=1.0)),
                    (("--shape",), dict(default="open"))])
def lipsync_phonemes(args, blender, out):
    text = args.text
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            text = fh.read().strip()
    if text is None:
        text = "Hallo"
    code = "result = phoneme_lipsync(ob={!r}, text={!r}, start={!r}, strength={!r}, " \
           "shape={!r})".format(args.object, text, args.start, args.strength, args.shape)
    value = blender.run(code, kit=True)
    out(json.dumps(value, sort_keys=True))
    return 0
