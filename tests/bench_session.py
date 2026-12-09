"""A typical agent session end to end, timed command by command.

    python3 tests/bench_session.py [--out DIR] [--json FILE] [--frames N]

Starts a fresh Blender, builds the turntable recipe, runs the look/check/critique loop an
agent runs (three edits), renders the frames, cuts the video, checks it, makes the sheet,
saves and exports. Prints one line per command and the total wall time; --json writes them.
Not a test: tests/run_all.py does not run it (no test_ prefix).
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    args = sys.argv[1:]
    out = "out/bench"
    js = None
    frames = 48
    while args:
        a = args.pop(0)
        if a == "--out":
            out = args.pop(0)
        elif a == "--json":
            js = args.pop(0)
        elif a == "--frames":
            frames = int(args.pop(0))
    step = os.path.join(out, "step.py")
    os.makedirs(out, exist_ok=True)
    recipe = subprocess.run([sys.executable, "client.py", "recipe", "turntable"], cwd=HERE,
                            capture_output=True, text=True).stdout
    recipe = recipe.replace("clear(48)", "clear(%d)" % frames)
    with open(os.path.join(HERE, step), "w") as f:
        f.write(recipe)
    o = out
    session = [
        ("stop", ["stop"]),
        ("start", ["start"]),
        ("help", ["help"]),
        ("new scene", ["run", "-c", "bpy.ops.wm.read_homefile(use_factory_startup=True)"]),
        ("build", ["run", step]),
        ("scene", ["scene"]),
        ("look --fast", ["look", o + "/l1.jpg", "--fast"]),
        ("look", ["look", o + "/l2.jpg"]),
        ("critique", ["critique"]),
        ("look again", ["look", o + "/l2b.jpg"]),
        ("edit 1", ["run", "-c", "bpy.data.objects['Vase'].scale.z = 1.1"]),
        ("look --fast", ["look", o + "/l3.jpg", "--fast"]),
        ("edit 2", ["run", "-c", "pbr('Glaze', '#8f2c4e', roughness=0.2)"]),
        ("look", ["look", o + "/l4.jpg"]),
        ("visible", ["visible"]),
        ("check", ["check"]),
        ("render --draft", ["render", o + "/draft", "--draft", "--wait"]),
        ("sheet draft", ["sheet", o + "/draft", o + "/sheet_draft.jpg"]),
        ("render", ["render", o + "/frames", "--wait"]),
        ("render again", ["render", o + "/frames", "--wait"]),
        ("video", ["video", o + "/frames", o + "/film.mp4"]),
        ("check video", ["check", o + "/frames", "--video", o + "/film.mp4"]),
        ("sheet", ["sheet", o + "/frames", o + "/sheet.jpg"]),
        ("still", ["still", o + "/still.png"]),
        ("save", ["save", o + "/scene.blend"]),
        ("export glb", ["export", o + "/scene.glb"]),
    ]
    rows = []
    t_all = time.perf_counter()
    for label, cmd in session:
        t = time.perf_counter()
        p = subprocess.run([sys.executable, "client.py"] + cmd, cwd=HERE,
                           capture_output=True, text=True)
        dt = time.perf_counter() - t
        rows.append({"step": label, "cmd": " ".join(cmd), "s": round(dt, 3), "rc": p.returncode})
        bad = "" if p.returncode == 0 or label == "stop" else "  FAILED: " + (
            p.stderr or p.stdout).strip().splitlines()[-1][:100]
        print("%-16s %7.2f s%s" % (label, dt, bad), flush=True)
    total = time.perf_counter() - t_all
    print("%-16s %7.2f s" % ("TOTAL", total))
    if js:
        with open(js, "w") as f:
            json.dump({"total_s": round(total, 3), "steps": rows}, f, indent=1)


if __name__ == "__main__":
    main()
