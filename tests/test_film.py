"""film FILE: several scenes as one film, and the plan without Blender.

    python3 tests/test_film.py
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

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


def scene_file(folder, name):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("frames: 24\n")
    return path


def film_file(folder, scenes, extra=""):
    path = os.path.join(folder, "film.yaml")
    lines = ["fps: 24", "size: 640x360", extra, "scenes:"]
    for scene, seconds in scenes:
        lines += ["  - file: " + json.dumps(scene), "    seconds: " + str(seconds)]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def test_spec():
    film = clientlib.film_spec({
        "fps": 24, "size": "640x360",
        "scenes": [{"file": "a.yaml", "seconds": 2},
                   {"file": "b.yaml", "frames": 48, "name": "B"}],
        "music": "m.wav", "accept": ["length 4 s", "no E"],
    }, "test")
    check("film reads fps, size, scenes and seconds",
          film["fps"] == 24 and film["width"] == 640 and film["height"] == 360 and
          film["frames"] == 96 and abs(film["seconds"] - 4.0) < 0.01,
          str(film["frames"]))
    check("film keeps the name of a scene, else the file name",
          [scene["name"] for scene in film["scenes"]] == ["a", "B"], str(film["scenes"]))
    check("film reads its acceptance", film["expected"] == 4.0 and film["check"] is True)

    bad = [
        ({}, "scenes", "no scenes"),
        ({"scenes": []}, "scenes", "empty scenes"),
        ({"scenes": [{"file": "a.yaml"}]}, "seconds or frames", "a scene length"),
        ({"scenes": [{"file": "a.yaml", "seconds": 1, "frames": 2}]}, "not both",
         "two scene lengths"),
        ({"size": "big", "scenes": [{"file": "a.yaml", "frames": 1}]}, "size", "a size"),
        ({"fps": 0, "scenes": [{"file": "a.yaml", "frames": 1}]}, "fps", "an fps"),
        ({"fsp": 30, "scenes": [{"file": "a.yaml", "frames": 1}]}, "fsp", "a typo"),
        ({"scenes": [{"file": "a.yaml", "frames": 1}],
          "accept": ["maybe"]}, "accept", "an acceptance"),
    ]
    for spec, word, label in bad:
        try:
            clientlib.film_spec(spec, "bad.yaml")
            refused = ""
        except clientlib.FilmError as ex:
            refused = str(ex)
        check("film refuses a file with " + label, word in refused, refused)

    one_line = clientlib.film_spec({"scenes": [{"file": "a.yaml", "frames": 1}],
                                    "accept": "no E"}, "test")
    check("film accepts acceptance as one line", one_line["check"] is True)


def test_steps():
    two = clientlib.film_spec({
        "fps": 24, "size": [320, 180],
        "scenes": [{"file": "a.yaml", "seconds": 1}, {"file": "b.yaml", "seconds": 2}],
        "music": "m.wav", "accept": ["no E"],
    }, "test")
    args = clientlib.build_parser().parse_args(["film", "film.yaml"])
    steps, final = clientlib.film_steps(two, args)
    order = [why.split()[0] for _argv, why in steps]
    check("film builds, settings, renders and videos each scene, then joins it",
          order == ["build", "settings", "render", "video", "build", "settings", "render",
                    "video", "film", "check"], str(order))
    join = steps[-2][0]
    check("film joins the parts with the music and the quality",
          join[0] == "concat" and "--quality" in join and "--audio" in join and
          join[-1] == "m.wav", str(join))
    check("film checks the finished video", steps[-1][0] == ["check", "--video", final],
          str(steps[-1][0]))
    check("film sets the film fps and size in each scene",
          "s.render.fps = 24" in steps[1][0][-1] and "s.render.resolution_x = 320" in
          steps[1][0][-1], steps[1][0][-1])
    check("film sets the frame range of each scene",
          "s.frame_end = 24" in steps[1][0][-1] and "s.frame_end = 48" in steps[5][0][-1],
          steps[5][0][-1])
    check("film waits for every frame of a scene", "--wait" in steps[2][0], str(steps[2][0]))

    one = clientlib.film_spec({
        "fps": 24, "size": "320x180",
        "scenes": [{"file": "a.yaml", "seconds": 2}], "music": "m.wav",
    }, "test")
    steps, final = clientlib.film_steps(one, args)
    check("a film of one scene is encoded once, with its music",
          len(steps) == 4 and steps[-1][0][:1] == ["video"] and
          steps[-1][0][-2:] == ["--audio", "m.wav"] and final.endswith(".mp4"),
          str([argv for argv, _why in steps]))

    draft = clientlib.build_parser().parse_args(["film", "film.yaml", "--draft"])
    steps, _final = clientlib.film_steps(one, draft)
    check("film --draft reaches render", any("--draft" in argv for argv, _why in steps),
          str([argv for argv, _why in steps]))


def test_plan_command():
    with tempfile.TemporaryDirectory() as folder:
        first = scene_file(folder, "kitchen.yaml")
        second = scene_file(folder, "street.yaml")
        music = os.path.join(folder, "music.wav")
        with open(music, "w", encoding="utf-8"):
            pass
        path = film_file(folder, [(first, 2), (second, 2)],
                         extra="music: " + json.dumps(music) + "\naccept:\n  - length 4 s\n"
                               "  - no E")
        code, text = run("film", path, "--plan")
        check("film --plan shows scenes, seconds, frames and the film",
              code == 0 and "2 scenes, 4.00 s, 96 frames, 24 fps, 640x360" in text and
              "film out/film.mp4" in text, text.strip())

        code, text = run("film", path, "--plan", "--out", os.path.join(folder, "other"))
        check("film --plan --out names the other film",
              code == 0 and "other.mp4" in text, text.strip())

        os.remove(second)
        code, text = run("film", path, "--plan")
        check("film --plan fails a missing scene", code == 1 and "E no scene" in text,
              text.strip())

        os.remove(music)
        os.remove(path)
        path = film_file(folder, [(first, 2)], extra="music: \"gone.wav\"")
        code, text = run("film", path, "--plan")
        check("film --plan fails a missing music file", code == 1 and "E no music" in text,
              text.strip())

        path = film_file(folder, [(first, 2)], extra="accept:\n  - length 10 s")
        code, text = run("film", path, "--plan")
        check("film --plan fails a length that does not meet the acceptance",
              code == 1 and "E film-length" in text, text.strip())

        with open(path, "w", encoding="utf-8") as fh:
            fh.write("fps: 24\nscenes:\n  - file: {}\n    frames: 95\n"
                     "accept:\n  - length 4 s\n".format(json.dumps(first)))
        code, text = run("film", path, "--plan")
        check("film --plan fails one frame next to the acceptance",
              code == 1 and "E film-length 95 frames" in text, text.strip())

        broken_scene = os.path.join(folder, "bad.yaml")
        with open(broken_scene, "w", encoding="utf-8") as fh:
            fh.write("scenes: [\n")
        path = film_file(folder, [(broken_scene, 2)])
        code, text = run("film", path, "--plan")
        check("film --plan fails a broken scene file",
              code == 1 and "E scene" in text and "bad.yaml" in text, text.strip())


def test_json_and_bad_files():
    with tempfile.TemporaryDirectory() as folder:
        scene = scene_file(folder, "one.yaml")
        path = os.path.join(folder, "film.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"fps": 30, "size": [320, 180],
                       "scenes": [{"file": scene, "frames": 30}]}, fh)
        code, text = run("film", path, "--plan")
        check("film reads JSON too", code == 0 and "30 frames, 30 fps" in text, text.strip())

        broken = os.path.join(folder, "broken.yaml")
        with open(broken, "w", encoding="utf-8") as fh:
            fh.write("scenes: [\n")
        code, text = run("film", broken, "--plan")
        check("film --plan explains a broken file in one line",
              code == 1 and "broken.yaml" in text, text.strip())


def test_command_run():
    with tempfile.TemporaryDirectory() as folder:
        scene = scene_file(folder, "one.yaml")
        path = film_file(folder, [(scene, 1)])
        args = clientlib.build_parser().parse_args(["film", path])

        def quiet(_text, _stream=None):
            pass

        calls = []

        def good(sub):
            calls.append(sub.command)
            return 0, 0

        code, _extra = clientlib.film_command(args, None, quiet, good)
        check("film runs its steps in order",
              code == 0 and calls == ["build", "run", "render", "video"], str(calls))

        calls[:] = []

        def stop(sub):
            calls.append(sub.command)
            return 1, 0

        code, _extra = clientlib.film_command(args, None, quiet, stop)
        check("film stops at the first step that fails", code == 1 and calls == ["build"],
              str(calls))


def test_help():
    code, text = run("help")
    check("film is in the list of commands",
          code == 0 and re.search(r"(?<![\w-])film(?![\w-])", text) is not None, text.strip())
    code, text = run("help", "film")
    check("help film shows the command and the helper",
          code == 0 and "film FILE" in text and "film(transparent" in text, text.strip())


def main():
    test_spec()
    test_steps()
    test_plan_command()
    test_json_and_bad_files()
    test_command_run()
    test_help()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
