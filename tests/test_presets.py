"""Presets for materials, lights and styles: the list and the code, without Blender.

    python3 tests/test_presets.py
"""
import contextlib
import io
import sys
import os
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from harness import check, finish  # noqa: E402
import clientlib  # noqa: E402


def run(*argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = clientlib.main(list(argv))
    return code, buffer.getvalue()


class Thing:
    def __init__(self, name, kind="MESH"):
        self.name = name
        self.type = kind
        self.data = types.SimpleNamespace(materials=[])


def helpers(calls):
    """The helpers a preset calls, as far as its code goes: what it asked and what it made."""
    def surface(kind=None, name=None, color=None, scale=1.0):
        calls.append(("surface", kind, name, color, scale))
        return Thing(name or str(kind).title())

    def pbr(name, color=None, roughness=0.5, metallic=0.0, emission=None, strength=1.0):
        calls.append(("pbr", name, color, roughness, metallic))
        return Thing(name)

    def wood(mat, scale=3, colors=None, distortion=4, into="color"):
        calls.append(("wood", mat.name, scale, colors))
        return mat

    def metal(name, color="silver", roughness=0.25):
        calls.append(("metal", name, color, roughness))
        return Thing(name)

    def glass(name, color="#ffffff", roughness=0.0, ior=1.45):
        calls.append(("glass", name, color, roughness, ior))
        return Thing(name)

    def lights(style="studio", target=None, strength=1.0, ratio=None):
        calls.append(("lights", style, target, ratio))
        return [Thing(style.title() + " Key"), Thing(style.title() + " Fill")]

    def world(color, strength=1.0):
        calls.append(("world", color, strength))

    def shot_color(**values):
        calls.append(("shot_color", values))

    return {"surface": surface, "pbr": pbr, "wood": wood, "metal": metal, "glass": glass,
            "lights": lights, "world": world, "shot_color": shot_color}


def test_catalog():
    names = clientlib.PRESETS
    check("presets have a material, a light and a style",
          {"oak", "steel", "glass", "studio", "cinematic"} <= set(names))
    check("the common words reach their default preset",
          clientlib.preset_name("wood") == "oak" and
          clientlib.preset_name("Metal") == "steel" and
          clientlib.preset_name("oak") == "oak")
    for name, (kind, what, body) in names.items():
        check("preset {:s} is a material, light or style with a line of text".format(name),
              kind in ("material", "light", "style") and bool(what) and bool(body), kind)


def test_code_runs():
    for name, (kind, _what, _body) in clientlib.PRESETS.items():
        calls = []
        namespace = helpers(calls)
        target = "Chair" if kind != "material" else None
        if target:
            namespace["bpy"] = types.SimpleNamespace(
                data=types.SimpleNamespace(objects={"Chair": Thing("Chair")}))
        code = clientlib.preset_code_for(name, target=target)
        try:
            compile(code, "preset " + name, "exec")
            valid = True
        except SyntaxError as ex:
            valid = str(ex)
        check("the code of preset {:s} is Python".format(name), valid is True, str(valid))
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            exec(code, namespace)
        check("preset {:s} runs and says what it made".format(name),
              text.getvalue().startswith("preset {:s}:".format(name)), text.getvalue().strip())
        check("preset {:s} calls a helper".format(name), bool(calls), str(calls))
        if kind == "light" or kind == "style":
            check("preset {:s} aims its lights".format(name),
                  any(call[0] == "lights" and call[2] == "Chair" for call in calls), str(calls))
        if kind == "style":
            check("preset {:s} sets a grade".format(name),
                  any(call[0] == "shot_color" for call in calls), str(calls))


def test_assignment():
    calls = []
    namespace = helpers(calls)
    cup = Thing("Cup")
    namespace["bpy"] = types.SimpleNamespace(data=types.SimpleNamespace(objects={"Cup": cup}))
    code = clientlib.preset_code_for("oak", on="Cup")
    compile(code, "preset oak on Cup", "exec")
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        exec(code, namespace)
    check("preset ... --on puts the material into the first slot",
          cup.data.materials == [namespace["_preset_made"]], str(cup.data.materials))
    check("and says on which object", text.getvalue().rstrip().endswith("on Cup"),
          text.getvalue().strip())

    cup.data.materials = [Thing("Old"), Thing("Second")]
    exec(code, namespace)
    check("an existing first material is replaced, the other slots stay",
          cup.data.materials[0] is namespace["_preset_made"] and
          cup.data.materials[1].name == "Second", str([m.name for m in cup.data.materials]))

    lamp = Thing("Lamp", kind="LIGHT")
    namespace["bpy"].data.objects = {"Lamp": lamp}
    try:
        exec(clientlib.preset_code_for("oak", on="Lamp"), namespace)
        refused = ""
    except ValueError as ex:
        refused = str(ex)
    check("--on on a light says it is not a mesh, not an AttributeError",
          "Lamp is a light, not a mesh" in refused, refused)

    namespace["bpy"].data.objects = {}
    try:
        exec(clientlib.preset_code_for("studio", target="Chair"), namespace)
        refused = ""
    except ValueError as ex:
        refused = str(ex)
    check("a missing --target object is one clear line", "no object Chair" in refused, refused)

    namespace["bpy"].data.objects = {}
    try:
        exec(code, namespace)
        refused = ""
    except ValueError as ex:
        refused = str(ex)
    check("a missing object is one clear line", "no object Cup" in refused, refused)


def test_command_path():
    args = clientlib.build_parser().parse_args(["preset", "oak", "--on", "Cup"])
    seen = []

    def quiet(_text, _stream=None):
        pass

    def good(sub):
        seen.append((sub.command, sub.code))
        return 0, 0

    code, _extra = clientlib.preset_command(args, None, quiet, good)
    check("preset runs its code as a run step, with no Blender in the test",
          code == 0 and seen and seen[0][0] == "run" and "preset oak" in seen[0][1],
          str(seen))

    def stop(sub):
        seen.append((sub.command, sub.code))
        return 1, 0

    code, _extra = clientlib.preset_command(args, None, quiet, stop)
    check("preset passes a failed run step through", code == 1 and len(seen) == 2, str(seen))


def test_cli():
    code, text = run("preset")
    check("preset without a name lists the looks without Blender",
          code == 0 and "Materials:" in text and "Lights:" in text and "Styles:" in text and
          "oak (wood)" in text and "steel (metal)" in text and "cinematic" in text, text.strip())

    code, text = run("preset", "wood", "--plan")
    check("preset --plan prints the code of wood, without Blender",
          code == 0 and 'surface("wood", "Oak"' in text and 'print("preset oak' in text,
          text.strip())
    alias = text
    code, text = run("preset", "oak", "--plan")
    check("wood is oak", code == 0 and text == alias, text.strip())

    code, text = run("preset", "cinematic", "--plan")
    check("cinematic shows its own light, world and grade",
          code == 0 and 'lights("cinematic"' in text and "ratio=5" in text and
          "world(" in text and "shot_color(" in text and "look=\"warm\"" in text,
          text.strip())

    code, text = run("preset", "studio", "--on", "Cup", "--plan")
    check("--on is only for a material",
          code == 1 and "--on is for" in text, text.strip())
    code, text = run("preset", "oak", "--target", "Cup", "--plan")
    check("--target is only for a light or a style",
          code == 1 and "--target is for" in text, text.strip())
    code, text = run("preset", "nope", "--plan")
    check("an unknown preset lists the names",
          code == 1 and "No preset nope" in text and "oak" in text, text.strip())

    check("preset is in the command list", "preset" in clientlib.reference().commands())
    code, text = run("help", "preset")
    check("help preset shows the command", code == 0 and "preset [NAME]" in text, text.strip())
    missing = [name for name in clientlib.PRESETS if name not in text]
    check("help preset names every preset", not missing, str(missing))


def main():
    test_catalog()
    test_code_runs()
    test_assignment()
    test_command_path()
    test_cli()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
