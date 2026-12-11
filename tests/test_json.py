"""Tests for --json on scene, inspect, check, track and stats. Runs without Blender.

    python3 tests/test_json.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402

import clientlib  # noqa: E402


class FakeBlender:
    """The little of a Blender these commands use; run() gives one canned answer."""

    def __init__(self, answer):
        self.answer = answer
        self.codes = []
        self.session = {"pid": 1}
        self.response = {}
        self.requests = 1

    def key(self):
        return "test-session"

    def run(self, code, **options):
        self.codes.append(code)
        return self.answer


def parsed(*argv):
    return clientlib.build_parser().parse_args(list(argv))


def run_command(argv, answer):
    """clientlib.command with a fake Blender: (exit code, printed text, the Blender)."""
    printed = []

    def out(text, stream=None):
        printed.append(text + ("" if text.endswith("\n") else "\n"))

    blender = FakeBlender(answer)
    code, _extra = clientlib.command(parsed(*argv), blender, out, None)
    return code, "".join(printed), blender


def refused(*argv):
    try:
        parsed(*argv)
    except SystemExit:
        return True
    return False


def test_parser():
    for command, argv in (("scene", ["scene"]), ("inspect", ["inspect", "Ball*"]),
                          ("check", ["check"]), ("track", ["track", "Ball"]),
                          ("stats", ["stats"])):
        check("{:s} takes --json, text stays the default".format(command),
              parsed(*(argv + ["--json"])).json is True and
              parsed(*argv).json is False)
    for command, argv in (("look", ["look", "out/a.jpg"]),
                          ("render", ["render", "out/frames"]),
                          ("video", ["video", "out/frames", "out/film.mp4"])):
        check("{:s} has no --json".format(command), refused(*(argv + ["--json"])))


def test_scene():
    facts = {"frames": [1, 8], "fps": 24, "current": 1, "resolution": [320, 180],
             "scale": 100, "engine": "eevee", "camera": "Camera",
             "objects": [{"name": "Ball", "type": "mesh", "count": 1,
                          "location": [2.5, 0, 1], "animated": [1, 8]}], "more": 0}
    code, text, blender = run_command(["scene", "--json"], facts)
    check("scene --json prints the facts as one JSON line",
          code == 0 and json.loads(text) == facts and text.count("\n") == 1, text)
    check("scene --json asks Blender for the JSON facts, not the text",
          "as_json=True" in blender.codes[0], str(blender.codes))
    code, text, blender = run_command(["scene"], "Ball mesh at (0, 0, 1)\n")
    check("scene without --json prints the text as before",
          code == 0 and text == "Ball mesh at (0, 0, 1)\n" and
          "as_json" not in blender.codes[0], text)


def test_inspect():
    facts = {"pattern": "Ball*", "found": True,
             "objects": [{"name": "Ball", "type": "mesh", "location": [0, 0, 2],
                          "vertices": 8, "faces": 6, "materials": ["Red"]}],
             "more": 0}
    code, text, blender = run_command(["inspect", "Ball*", "--json"], [True, facts])
    check("inspect --json prints the object facts as JSON",
          code == 0 and json.loads(text) == facts and "as_json=True" in blender.codes[0],
          text)
    missing = {"pattern": "Nope", "found": False, "error": "no object Nope", "close": []}
    code, text, _blender = run_command(["inspect", "Nope", "--json"], [False, missing])
    check("inspect --json of a name that is not there: JSON on stdout, exit 1",
          code == 1 and json.loads(text)["found"] is False and "no object" in text, text)


def test_track():
    facts = {"pattern": "Ball", "found": True, "fps": 24, "start": 1, "end": 4, "step": 1,
             "objects": [{"name": "Ball", "frames": [
                 {"frame": 1, "x": 0, "y": 0, "z": 2, "bottom": 0.5, "speed": None},
                 {"frame": 2, "x": 1, "y": 0, "z": 2, "bottom": 0.5, "speed": 24}]}],
             "more_objects": 0, "more_frames": 0}
    code, text, blender = run_command(["track", "Ball", "--json"], [True, facts])
    check("track --json prints every frame as fields",
          code == 0 and json.loads(text) == facts and
          json.loads(text)["found"] is True and "as_json=True" in blender.codes[0],
          text)
    missing = {"pattern": "Nope", "found": False, "error": "no object Nope"}
    code, text, _blender = run_command(["track", "Nope", "--json"], [False, missing])
    check("track --json of a name that is not there: JSON on stdout, exit 1",
          code == 1 and json.loads(text)["found"] is False, text)


def test_check():
    found = [["W", "framing", "Ball at the edge"],
             ["E", "audio-missing", "no sound track"]]
    code, text, _blender = run_command(["check", "--json"], found)
    data = json.loads(text)
    check("check --json keeps every problem, errors first",
          code == 1 and data["ok"] is False and data["errors"] == 1 and
          data["warnings"] == 1 and [row["code"] for row in data["problems"]] ==
          ["audio-missing", "framing"], text)
    check("check --json names level, code and text of each problem",
          data["problems"][0] == {"level": "E", "code": "audio-missing",
                                  "text": "no sound track"}, str(data["problems"][0]))
    code, text, _blender = run_command(["check", "--json"], [])
    check("check --json of a clean scene is ok",
          code == 0 and json.loads(text) == {"ok": True, "errors": 0, "warnings": 0,
                                             "problems": []}, text)


def test_combinations():
    cases = (
        (["scene", "--json", "--diff", "old"],
         "scene --json: not with --diff or --text"),
        (["scene", "--json", "--text", "scene.txt"],
         "scene --json: not with --diff or --text"),
        (["inspect", "Ball", "--json", "--why"], "inspect --json: not with --why"),
        (["track", "Ball", "--json", "--csv", "out/track.csv"],
         "track --json: not with --csv"),
    )
    for argv, message in cases:
        code, text, blender = run_command(argv, None)
        check("{:s} is refused with one line, before Blender".format(" ".join(argv)),
              code == 2 and text == message + "\n" and not blender.codes, text)


def test_stats():
    with tempfile.TemporaryDirectory() as directory:
        old = os.environ.get("BLENDER_AI_FIRST_DIR")
        os.environ["BLENDER_AI_FIRST_DIR"] = directory
        try:
            usage = clientlib.Usage(FakeBlender(None))
            usage.write({"commands": 2, "written": 100, "read": 300, "pictures": 1,
                         "pixels": 78400, "requests": 2})
            facts = usage.facts(by_command=True)
            check("stats facts count the tokens",
                  facts["commands"] == 2 and facts["tokens"] == 200 and
                  facts["image_tokens"] == 100 and facts["budget"] is None and
                  facts["percent"] is None and facts["by_command"] == {}, str(facts))
            usage.write({"commands": 2, "written": 100, "read": 300, "pictures": 1,
                         "pixels": 78400, "requests": 2, "budget": 1000, "said": 0,
                         "by": {"scene": [1, 100, 200, 0]}})
            facts = usage.facts(by_command=True)
            check("stats facts say the budget share and the cost per command",
                  facts["budget"] == 1000 and facts["percent"] == 20 and
                  facts["by_command"] == {"scene": {"commands": 1, "written": 100,
                                                    "read": 200, "pixels": 0}}, str(facts))
        finally:
            if old is None:
                os.environ.pop("BLENDER_AI_FIRST_DIR", None)
            else:
                os.environ["BLENDER_AI_FIRST_DIR"] = old


def test_json_text():
    text = clientlib.json_line({"name": "Käse", "value": 0.5})
    check("json_line writes ASCII that every console takes, and no spaces",
          text == '{"name":"K\\u00e4se","value":0.5}', text)
    try:
        clientlib.json_line({"value": float("nan")})
        refused_nan = False
    except ValueError:
        refused_nan = True
    check("json_line refuses NaN, which no JSON parser takes", refused_nan)


def main():
    test_parser()
    test_scene()
    test_inspect()
    test_track()
    test_check()
    test_combinations()
    test_stats()
    test_json_text()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
