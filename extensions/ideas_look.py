"""Ideas 271 to 290: look development and checks.

Client side of extensions/wave50.blender.py and wave51.blender.py.
"""
import json
import sys

REFERENCE = """\
audit   ideas 251, 260, 279, 281 to 289: run every check, print the lines "W code: ..."
qc-safe   idea 290: safe automatic repairs (camera, light, negative scale, empty material)
"""
_AUDIT = """
_checks = [check_axis_cross, check_pbr, check_lead_room, check_silhouette, check_tangent,
           check_scale_mismatch, check_shadow_acne, check_colorblind, check_topo_pinch,
           check_vr_horizon, check_light_leak]
_warnings, _failed = [], []
for _check in _checks:
    try:
        _found = _check()
        if isinstance(_found, str):
            _found = [_found]
        _warnings.extend(_found)
    except Exception as _ex:
        _failed.append("{}: {}".format(_check.__name__, _ex))
result = {"warnings": _warnings, "failed": _failed,
          "checks": [item.__name__ for item in _checks]}
"""


@command("audit", help="run every look and cinema check, warnings as W code lines")
def audit(args, blender, out):
    value = blender.run(_AUDIT, kit=True)
    for line in value["warnings"]:
        out(line)
    for line in value["failed"]:
        out("check failed: " + line, sys.stderr)
    if not value["warnings"] and not value["failed"]:
        out("no warnings ({:d} checks)".format(len(value["checks"])))
    out("audit: {:d} warnings ({:d} checks)".format(len(value["warnings"]),
                                                    len(value["checks"])))
    return 1 if value["warnings"] else 0


@command("qc-safe", help="safe automatic repairs, then check again (idea 290)")
def qc_safe(args, blender, out):
    value = blender.run("result = qc_safe_fix()", kit=True)
    fixes = value.get("fixes", [])
    if fixes:
        for line in fixes:
            out("fixed: " + line)
    else:
        out("nothing to fix")
    out("qc-safe: {:d} fixes, {:d} passes; next: python3 client.py check".format(
        len(fixes), value.get("iterations", 0)))
    out(json.dumps({"fixes": fixes, "safe": True}))
    return 0
