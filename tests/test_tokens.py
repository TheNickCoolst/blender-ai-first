"""Tests for spending fewer tokens and round trips (wave 16): do, stats --by-command, look --crop.

    python3 tests/test_tokens.py /path/to/blender       # or a Python with the bpy module

Starts one headless Blender and drives it through client.py, the way an agent does; `do` is
also timed against separate calls, as processes.
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
from test_helpers import get, new_scene  # noqa: E402
from test_qc import cli  # noqa: E402

SCENE = '''
add("plane", pbr("Ground", "#808080"), "Ground", size=40)
add("sphere", flat("Ball", "#3070d0"), "Ball", loc=(3, 0, 0.5), radius=0.5)
add("cube", pbr("Box", "#d03030"), "Box", loc=(-2, 0, 1))
camera((0, -12, 3), (0, 0, 1))
light("SUN", "Sun", 3, rot=(40, 0, 30))
render_setup(320, 180, samples=4, engine="CYCLES")
'''

# Share of the picture that is the blue of the ball.
BLUE = '''
px = aif_pixels(os.path.abspath({!r}))[:, :, :3]
result = round(float(((px[:, :, 2] > px[:, :, 0] + 0.2)).mean()), 3)
'''


def process(*argv):
    """client.py as the agent runs it: (exit code, output, seconds)."""
    began = time.monotonic()
    done = subprocess.run([sys.executable, os.path.join(ROOT, "client.py"), *argv],
                          capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr, time.monotonic() - began


def test_do():
    new_scene()
    get(SCENE)
    single = [cli("scene")[1], cli("inspect", "Ball")[1], cli("check")[1]]
    code, text = cli("do", "scene; inspect Ball; check")
    check("do: the answers of the commands, one after the other, as if run one by one",
          code == 0 and text == "".join(single), repr(text[:120]))
    code, text = cli("do", 'run --quiet -c "a = 1; b = 2"; run --quiet -c "a + b"')
    check('a ; inside quotes is part of the code: run -c "a = 1; b = 2"', code == 0 and
          text.strip() == "3", repr(text))
    code, text = cli("do", "inspect Nope; scene")
    check("it stops at the first that fails: exit 1, the next one does not run",
          code == 1 and "no object Nope" in text and "frames" not in text, repr(text[:120]))
    code, text = cli("do", "inspect Nope || inspect Ball; scene")
    check("A || B: B runs when A failed, and after B works do goes on: exit 0",
          code == 0 and "no object Nope" in text and text.count("Ball") >= 1 and
          "frames" in text, repr(text[:160]))
    code, text = cli("do", "inspect Ball || inspect Box; scene")
    check("A || B: B does not run when A works", code == 0 and "Box:" not in text and
          "frames" in text, repr(text[:160]))
    code, text = cli("do", "inspect Nope || inspect Gone; scene")
    check("A || B: when both fail do stops there: exit 1", code == 1 and "frames" not in text,
          repr(text[:160]))
    code, text = cli("do", 'run --quiet -c "print(1 || 2)" || scene')
    check("a || inside quotes is part of the code (a SyntaxError), then scene runs",
          code == 0 and "SyntaxError" in text and "frames" in text,
          repr(text[:160]))
    code, text = cli("do", "try inspect Nope; scene")
    check("try CMD: do goes on after CMD fails and says so, exit 0", code == 0 and
          "no object Nope" in text and "try goes on" in text and "frames" in text,
          repr(text[:200]))
    code, text = cli("do", "try; scene")
    check("try alone: one line, exit 2", code == 2 and "try needs a command" in text,
          text.strip())
    code, text = cli("do", "stop; scene")
    check("start, stop, stats and do are no part of do: one line", code == 1 and
          "do runs commands on the Blender that runs, not stop" in text, text.strip())
    # The best of five of each, taken in turns: a CI runner that shares its cores takes 50 ms
    # now and then. do saves the start of three Pythons, about 40 ms each; on a slow runner the
    # commands themselves take longer, so the saving is a smaller share (0.17 s vs 0.21 s).
    alone, together, runs = float("inf"), float("inf"), []
    for _ in range(5):
        alone = min(alone, sum(process(*argv)[2] for argv in (
            ["scene"], ["inspect", "Ball"], ["check"], ["inspect", "Box"])))
        runs.append(process("do", "scene; inspect Ball; check; inspect Box"))
        together = min(together, runs[-1][2])
    check("one do of four commands takes less time than the four calls",
          all(code == 0 for code, _text, _seconds in runs) and together < 0.9 * alone,
          "{:.2f} s vs {:.2f} s".format(together, alone))


def test_stats():
    cli("stats", "--reset")
    cli("look", "out/look.jpg", "--fast")
    cli("look", "out/look2.jpg", "--fast")
    cli("scene")
    code, text = cli("stats", "--by-command")
    lines = text.strip().split("\n")
    check("stats --by-command: each command, how often, what it cost, the costliest first",
          code == 0 and lines[0].startswith("look 2x: ") and "pixels" in lines[0] and
          any(line.startswith("scene 1x: ") for line in lines), text.strip())


def test_budget():
    cli("stats", "--budget", "0")
    cli("stats", "--reset")
    code, text = cli("stats", "--budget", "600")
    check("stats --budget N: the usual line with the share of the budget",
          code == 0 and text.strip().endswith(", 0% of the budget of 600"), text.strip())
    said = []
    for _ in range(12):
        text = cli("look", "out/budget.jpg", "--fast", "--width", "320")[1]
        said += [line for line in text.splitlines() if line.startswith("budget: ")]
    check("a command that passes 50, 80, 100 percent says so once each, in one line",
          [line.split("%")[0] for line in said if line] and len(said) <= 3 and
          all(line.startswith("budget: ") and "of 600 tokens used" in line for line in said) and
          "finish what you have, then stop" in said[-1], " | ".join(said))
    text = cli("scene")[1]
    check("past 100 percent nothing more is said", "budget: " not in text, text[-120:])
    code, text = cli("stats", "--reset")
    code, text = cli("stats")
    check("stats --reset counts from zero, the budget stays", code == 0 and
          ", 0% of the budget of 600" in text, text.strip())
    code, text = cli("stats", "--budget", "-5")
    check("a budget below 0: one line, exit 2", code == 2 and "0 or more" in text, text.strip())
    cli("stats", "--budget", "0")
    code, text = cli("stats")
    check("stats --budget 0: no budget", code == 0 and "budget" not in text, text.strip())


def test_crop():
    cli("look", "out/whole.jpg", "--width", "320")
    whole = get(BLUE.format("out/whole.jpg"))
    code, text = cli("look", "out/ball.jpg", "--width", "160", "--crop", "Ball")
    near = get(BLUE.format("out/ball.jpg"))
    check("look --crop NAME: the part the ball fills, the ball much larger in a smaller picture",
          code == 0 and text.startswith("out/ball.jpg ") and isinstance(near, float) and
          isinstance(whole, float) and near > 5 * whole,
          "{}; ball {} of the crop, {} of the whole".format(text.strip(), near, whole))
    found = get('render = bpy.context.scene.render\nresult = [render.use_border, '
                'render.use_crop_to_border, render.resolution_percentage]')
    check("and the render border is put back", found == [False, False, 100], str(found))
    get('bpy.data.objects["Ball"].location = (300, 0, 0)')
    code, text = cli("look", "out/none.jpg", "--crop", "Ball")
    check("an object out of the picture: one line", code == 1 and
          "Ball is not in the picture: frame() it first" in text, text.strip()[-80:])


def test_help():
    code, text = cli("help", "session")
    check("help session: do and stats --by-command", code == 0 and '\n  do "CMD; CMD' in text and
          "--by-command" in text, text[:200])


def main():
    blender = blender_path()
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        os.environ.update(BLENDER_AI_FIRST_DIR=directory, BLENDER_AI_FIRST_PORT="0")
        process_, _session = start(blender, directory)
        work = os.path.join(directory, "work")
        os.makedirs(work)
        os.chdir(work)
        try:
            for test in (test_do, test_stats, test_budget, test_crop, test_help):
                test()
        finally:
            os.chdir(HERE)
            stop(process_)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
