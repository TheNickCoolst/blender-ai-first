"""Helper kit that client.py loads into Blender, so the agent does not have to send it.

The kit is split into the parts kit_00_reference.py to kit_95_api.py next to this file, by
area (core, mesh, shapes, parts, materials, light, animation, figure, shots, build, api ...).
The client sends the parts in file order and they run in one namespace, so in Blender every
public helper, every private one and REFERENCE are there exactly as before; error lines keep
the name kit.py. `_aif` is that namespace.

Without Blender (import kit, docs, tests) this file runs the parts in its own namespace in the
same order, so `kit.add`, `kit.REFERENCE` and the rest are here as before. In Blender this
file itself is not run. See the part of the area you change; the helpers share one namespace.
"""
import os as _os

_HERE = _os.path.dirname(_os.path.abspath(__file__))
_NAME = None
_FH = None
for _NAME in sorted(_entry for _entry in _os.listdir(_HERE)
                    if _entry.startswith("kit_") and _entry.endswith(".py")):
    with open(_os.path.join(_HERE, _NAME), encoding="utf-8") as _FH:
        exec(compile(_FH.read(), "<kit.py>", "exec"), globals())
del _os, _HERE, _NAME, _FH
