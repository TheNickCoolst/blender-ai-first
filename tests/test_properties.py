"""Property tests of the parts of clientlib that read what an agent writes, without Blender.

    python3 tests/test_properties.py [BLENDER]     # BLENDER is not needed, run_all passes it

Not examples but rules that hold for every input, each tried on hundreds of inputs made by a
seeded random generator: scene files (JSON and YAML written back to text and read again, and
broken ones), `do` with quotes and semicolons, `replay` files, `cap`, durations of shots, the
command line of every command, tracebacks, ssh names. A rule that breaks prints the seed and the
smallest input found that breaks it (the generator shrinks it), so the failure can be repeated:

    AIF_PROP_SEED=1234 python3 tests/test_properties.py

$AIF_PROP_RUNS sets the inputs per rule (default 600, CI runs 1500, nightly runs 10000).
No YAML or property library: the generator is here, CI installs nothing for it.
"""
import argparse
import io
import json
import os
import random
import shlex
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, check, finish  # noqa: E402

sys.path.insert(0, ROOT)
import clientlib  # noqa: E402

SEED = int(os.environ.get("AIF_PROP_SEED") or time.time_ns() % 100000)
RUNS = int(os.environ.get("AIF_PROP_RUNS") or 600)

# Characters an agent and a model put into scene files and commands: plain, YAML's own, quotes,
# backslashes, Unicode, a little control.
PLAIN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
SPECIAL = " :#-,[]{}'\"\\;&|$`!*?/.%@=+<>~"
UNICODE = "äöüßé€✓→雪🙂\u00a0"
ALL_CHARS = PLAIN * 3 + SPECIAL + UNICODE + "\t\n"


# --- the generator --------------------------------------------------------------------------

def text(rng, chars=ALL_CHARS, most=12):
    return "".join(rng.choice(chars) for _ in range(rng.randint(0, most)))


def word(rng, most=8):
    return rng.choice(PLAIN[:52]) + "".join(rng.choice(PLAIN) for _ in range(rng.randint(0, most)))


def scalar(rng):
    kind = rng.randrange(7)
    if kind == 0:
        return rng.randint(-10 ** 6, 10 ** 6)
    if kind == 1:
        return round(rng.uniform(-1000, 1000), rng.randint(0, 4))
    if kind == 2:
        return rng.choice([True, False, None])
    if kind == 3:
        return word(rng)
    if kind == 4:
        return "#" + "".join(rng.choice("0123456789abcdef") for _ in range(6))
    return text(rng, PLAIN + SPECIAL + UNICODE)


def data(rng, depth=0):
    """A value as a scene file holds it: mappings with word keys, lists, scalars."""
    kind = rng.randrange(4) if depth < 4 else 3
    if kind == 0:
        return {word(rng): data(rng, depth + 1) for _ in range(rng.randint(1, 4))}
    if kind == 1:
        return [data(rng, depth + 1) for _ in range(rng.randint(1, 4))]
    return scalar(rng)


def shrink_text(value):
    """Shorter strings than value: halves, then one character less."""
    if len(value) > 1:
        yield value[:len(value) // 2]
        yield value[len(value) // 2:]
    for at in range(len(value)):
        yield value[:at] + value[at + 1:]


def shrink_data(value):
    if isinstance(value, dict):
        keys = list(value)
        for key in keys:
            yield {k: v for k, v in value.items() if k != key}
        for key in keys:
            for smaller in shrink_data(value[key]):
                yield dict(value, **{key: smaller})
    elif isinstance(value, list):
        for at in range(len(value)):
            yield value[:at] + value[at + 1:]
        for at, item in enumerate(value):
            for smaller in shrink_data(item):
                yield value[:at] + [smaller] + value[at + 1:]
    elif isinstance(value, str):
        yield from shrink_text(value)
    elif isinstance(value, (int, float)) and not isinstance(value, bool) and value:
        yield 0


def holds(rule, value):
    """(True, None) when the rule holds for value, else (False, what it said)."""
    try:
        problem = rule(value)
    except Exception as ex:  # noqa: BLE001 - a rule that raises is a rule that broke
        problem = "{:s}: {:s}".format(type(ex).__name__, str(ex)[:200])
    return problem is None, problem


def prove(name, make, rule, shrink=shrink_data, runs=None):
    """Check `rule` (None when it holds, else a word on what broke) on `runs` values of
    make(rng). On a break, the smallest value that still breaks it, found by `shrink`."""
    rng = random.Random("{:d}/{:s}".format(SEED, name))
    for number in range(runs or RUNS):
        value = make(rng)
        ok, problem = holds(rule, value)
        if ok:
            continue
        for _ in range(2000):
            for smaller in shrink(value):
                ok, said = holds(rule, smaller)
                if not ok:
                    value, problem = smaller, said
                    break
            else:
                break
        return check(name, False, "seed {:d}, input {:d}: {!r} -> {:s}".format(
            SEED, number, value, problem))
    return check(name, True)


# --- scene files ------------------------------------------------------------------------------

def yaml_scalar(value):
    """A scalar as YAML text: strings always quoted (double, as JSON), so any is allowed."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(value)


def yaml_text(value, indent=0, rng=None):
    """Block YAML of value, the way a person writes it. A mapping as the root."""
    pad = " " * indent
    lines = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                lines.append("{:s}{:s}:".format(pad, key))
                lines.append(yaml_text(item, indent + 2, rng))
            else:
                lines.append("{:s}{:s}: {:s}".format(pad, key, flow(item)))
    else:
        for item in value:
            if isinstance(item, (dict, list)) and item:
                lines.append("{:s}-".format(pad))
                lines.append(yaml_text(item, indent + 2, rng))
            else:
                lines.append("{:s}- {:s}".format(pad, flow(item)))
    return "\n".join(lines)


def flow(value):
    """A value in flow style, on one line: [a, b] and {k: v}."""
    if isinstance(value, dict):
        return "{" + ", ".join("{:s}: {:s}".format(k, flow(v)) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(flow(v) for v in value) + "]"
    return yaml_scalar(value)


KEYWORDS = {"true", "false", "null", "~"}


def plain_flow(value):
    """flow(), with words unquoted: Box, Infinity, nan, true."""
    if isinstance(value, dict):
        return "{" + ", ".join("{:s}: {:s}".format(k, plain_flow(v)) for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(plain_flow(v) for v in value) + "]"
    return value if isinstance(value, str) else yaml_scalar(value)


def plain_root(rng):
    """Data whose strings are words, some of them words that float() or YAML take as more."""
    def leaf():
        return rng.choice([word(rng), rng.choice(["nan", "NaN", "inf", "Infinity", "null", "true",
                                                  "None", "yes", "1_000", "0x1f", "e5", "1e"]),
                           rng.randint(-99, 99), round(rng.uniform(-9, 9), 2)])

    def value(depth):
        kind = rng.randrange(3) if depth < 3 else 2
        if kind == 0:
            return {rng.choice([word(rng), "null", "NaN", "1e3", "true"]): value(depth + 1)
                    for _ in range(rng.randint(1, 3))}
        if kind == 1:
            return [value(depth + 1) for _ in range(rng.randint(1, 3))]
        return leaf()
    return {word(rng): value(0) for _ in range(rng.randint(1, 4))}


def plain_expected(value):
    """What a plain word reads as: YAML's true, false and null; every other word as itself."""
    if isinstance(value, dict):
        return {k: plain_expected(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain_expected(v) for v in value]
    if isinstance(value, str) and value.lower() in KEYWORDS:
        return {"true": True, "false": False}.get(value.lower())
    return value


def plain_rule(value):
    source = "\n".join("{:s}: {:s}".format(k, plain_flow(v)) for k, v in value.items())
    found = clientlib.parse_scene_file(source)
    if not same(found, plain_expected(value)):
        return "read back as {!r} from\n{:s}".format(found, source)
    return None


def root(rng):
    return {word(rng): data(rng) for _ in range(rng.randint(1, 5))}


def same(a, b):
    """Equal as data: 1 and 1.0 are the same number, as for a scene."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def roundtrip(write):
    def rule(value):
        source = write(value)
        found = clientlib.parse_scene_file(source)
        if not same(found, value):
            return "read back as {!r} from\n{:s}".format(found, source)
        return None
    return rule


def only_scene_errors(source):
    """parse_scene_file raises SceneFileError or nothing: `build` turns that into one line,
    anything else into a traceback for the agent."""
    try:
        clientlib.parse_scene_file(source)
    except clientlib.SceneFileError:
        pass
    return None


def broken_yaml(rng):
    """Valid YAML of a scene, then a few characters changed, added or cut."""
    source = list(yaml_text(root(rng)))
    for _ in range(rng.randint(1, 4)):
        at = rng.randrange(len(source) + 1)
        change = rng.randrange(3)
        if change == 0 and at < len(source):
            del source[at]
        elif change == 1:
            source.insert(at, rng.choice(SPECIAL + "\n\t" + UNICODE))
        elif at < len(source):
            source[at] = rng.choice(SPECIAL + "\n" + PLAIN)
    return "".join(source)


def test_scene_files():
    prove("scene file: JSON reads back as the data", root,
          roundtrip(lambda v: json.dumps(v, ensure_ascii=False, indent=2)))
    prove("scene file: block YAML reads back as the data", root,
          roundtrip(lambda v: yaml_text(v)))
    prove("scene file: flow YAML on one line reads back as the data", root,
          roundtrip(lambda v: "\n".join("{:s}: {:s}".format(k, flow(i)) for k, i in v.items())))
    prove("scene file: a comment after any value changes nothing", root,
          roundtrip(lambda v: "# a scene\n" + "\n".join(
              line + "  # note" for line in yaml_text(v).splitlines()) + "\n# end\n"))
    prove("scene file: plain words stay words (nan, Infinity, 1_000 too), keys stay text",
          plain_root, plain_rule)
    for source, expected in (('say: "a \\"b\\" # c"  # note', {"say": 'a "b" # c'}),
                             ("say: 'it''s' # note", {"say": "it's"}),
                             ('v: ["\\\\", "x"]', {"v": ["\\", "x"]}),
                             ("v: [1e3, 07, -2.5, inf]", {"v": [1000.0, 7, -2.5, "inf"]})):
        try:
            found = clientlib.parse_scene_file(source)
        except ValueError as ex:
            found = ex
        check("scene file: {:s}".format(source), same(found, expected), repr(found))
    try:
        clientlib.parse_scene_file("v: [.inf, 1]")
        said = None
    except clientlib.SceneFileError as ex:
        said = str(ex)
    check("scene file: .inf, YAML's infinity, is refused in one line", said is not None, said)
    prove("scene file: a broken YAML file is one SceneFileError, never a traceback",
          broken_yaml, only_scene_errors, shrink_text, RUNS * 3)
    prove("scene file: random text is one SceneFileError, never a traceback",
          lambda rng: text(rng, ALL_CHARS, 60), only_scene_errors, shrink_text, RUNS * 3)


# --- plan of a scene file -------------------------------------------------------------------

def plan_spec(rng):
    spec = {}
    for part in rng.sample(clientlib.PLAN_ORDER, rng.randint(0, 6)):
        spec[part] = data(rng, 2) if rng.random() < 0.5 else rng.choice([
            [], None, [data(rng, 3)], {"add": "cube"}, [{"add": "cube", "name": word(rng)}],
            [{"for": scalar(rng)}], word(rng)])
    return spec


def plan_rule(spec):
    problem, lines = clientlib.scene_plan(spec)
    if not all(isinstance(line, str) for line in lines):
        return "a line is no text: {!r}".format(lines)
    if problem is None and lines[-1] != "nothing built: build without --plan builds it":
        return "no problem, but not the last line: {!r}".format(lines[-1])
    return None


def frames_rule(value):
    found = clientlib._plan_frames(value, 24)
    if found is not None and (not isinstance(found, int) or isinstance(found, bool)):
        return "not a whole number: {!r}".format(found)
    return None


def test_plan():
    prove("build --plan: any scene data gives lines or a problem, never a traceback", plan_spec,
          plan_rule)
    prove("shot duration: any value is frames or None", lambda rng: rng.choice([
        scalar(rng), "{:d} s".format(rng.randint(0, 99)), "{:g} frames".format(rng.uniform(0, 99)),
        text(rng, PLAIN + " .s")]), frames_rule)
    rng = random.Random(SEED)
    for _ in range(50):
        n, fps = rng.randint(1, 500), rng.choice([12, 24, 25, 30, 60])
        if not (clientlib._plan_frames("{:d} frames".format(n), fps) == n and
                clientlib._plan_frames("{:d} s".format(n), fps) == n * fps and
                clientlib._plan_frames(n, fps) == n):
            check("shot duration: n frames, n s and n mean what they say", False,
                  "n {:d} fps {:d}".format(n, fps))
            break
    else:
        check("shot duration: n frames, n s and n mean what they say", True)


# --- do, replay, cap ------------------------------------------------------------------------

def commands(rng):
    """Commands of `do`, each a list of words; words with ; spaces and quotes in them."""
    return [[word(rng)] + [rng.choice([word(rng), text(rng, PLAIN + " ;|'\"$#", 10)])
                           for _ in range(rng.randint(0, 4))]
            for _ in range(rng.randint(1, 4))]


def batch_rule(parts):
    words = [[w for w in part if w] for part in parts]
    joints = [";" if len(part) % 2 else "||" for part in words]
    source = ""
    for at, part in enumerate(words):
        if at:
            source += " {:s} ".format(joints[at])
        source += " ".join(shlex.quote(w) for w in part)
    found = clientlib.batch_parts(source)
    expected = [part for part in words if part]
    if found != expected:
        return "{!r} split into {!r}".format(source, found)
    return None


def step_codes(rng):
    lines = ["x = {:d}".format(rng.randint(0, 9)), "# a comment", "", "print('# step 3')",
             "s = '''\n# step\n'''", "for i in range(3):\n    pass", text(rng, PLAIN + " =()'#")]
    return [("\n".join(rng.choice(lines) for _ in range(rng.randint(1, 4)))).strip("\n") or "pass"
            for _ in range(rng.randint(1, 5))]


def replay_rule(codes):
    steps = [{"code": code, "time": "12:00"} for code in codes]
    found = clientlib.replay_steps(clientlib.history_text(steps, 42))
    if found != codes:
        return "saved {!r}, replay reads {!r}".format(codes, found)
    return None


def cap_rule(value):
    source, limit = value
    found = clientlib.cap(source, limit)
    if len(source) <= limit:
        return None if found == source else "changed a text within the limit"
    if len(found) > limit + 80:
        return "{:d} characters for a limit of {:d}".format(len(found), limit)
    head = source[:limit * 2 // 3].rstrip()
    if not found.startswith(head):
        return "lost the start"
    if not found.endswith(source[-(limit // 3):].lstrip()):
        return "lost the end"
    return None


def test_text_tools():
    prove("do: ; and || split commands, quoted ones do not", commands, batch_rule)
    for source in ('run -c "x', "scene; run -c 'x", "look \\"):
        try:
            clientlib.batch_parts(source)
            said = None
        except ValueError as ex:
            said = str(ex)
        check("do: {:s} is a ValueError, which do says in one line".format(source),
              said is not None, said)
    prove("history --save then replay: the same steps", step_codes, replay_rule)
    prove("cap: short text as it is, long text start and end within the limit",
          lambda rng: (text(rng, ALL_CHARS, rng.choice([10, 200, 5000])), rng.randint(20, 2000)),
          cap_rule, lambda v: ((s, v[1]) for s in shrink_text(v[0])))


# --- the command line -----------------------------------------------------------------------

def argv(rng, names):
    words = [rng.choice(names)]
    for _ in range(rng.randint(0, 5)):
        words.append(rng.choice([
            word(rng), "--" + word(rng), "-" + rng.choice(PLAIN[:52]), str(rng.randint(-5, 99)),
            "out/" + word(rng) + rng.choice([".jpg", ".png", ".blend", ".mp4", ""]), "--full",
            "--fast", "--timeout", "-c", "", "--", text(rng, PLAIN + SPECIAL + UNICODE)]))
    return words


def parse_rule(words):
    """Any command line ends as parsed arguments or as a usage error (exit 2): no traceback."""
    parser = clientlib.build_parser()
    err = io.StringIO()
    saved = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = err
    try:
        parser.parse_args(words)
    except SystemExit as ex:
        if ex.code not in (0, 2):
            return "exit {!r}".format(ex.code)
    except argparse.ArgumentError:
        pass
    finally:
        sys.stdout, sys.stderr = saved
    if "Traceback" in err.getvalue():
        return err.getvalue()[-300:]
    return None


def detach_rule(value):
    try:
        found = clientlib.detach_spec(value)
    except argparse.ArgumentTypeError:
        return None
    if isinstance(found, int):
        return None if found >= 1 else "{!r} gives {:d} Blenders".format(value, found)
    for host in found:
        # A host goes to ssh as a word: it may not be an option or hold the shell's characters.
        if host.startswith("-") or any(c in host for c in " ;&|$`'\"<>\\\n\t*?(){}[]!~#"):
            return "{!r} lets {!r} through to ssh".format(value, host)
    return None


def trim_rule(source):
    found = clientlib.trim_error(source)
    clientlib.command_error(source)
    if not isinstance(found, str):
        return "not text"
    return None


def traceback_text(rng):
    lines = ["Traceback (most recent call last):"]
    for _ in range(rng.randint(0, 5)):
        lines.append('  File "{:s}", line {:d}{:s}'.format(
            rng.choice(["<ai-first>", "<kit.py>", "<qc.py>", "/x/bpy.py", text(rng, PLAIN, 6)]),
            rng.randint(-3, 999), rng.choice(["", ", in <module>", ", in f", ", in "])))
        lines.append("    " + text(rng, PLAIN + " ()=", 20))
    lines.append(text(rng, ALL_CHARS, 40))
    return "\n".join(lines)


def syntax_rule(code):
    said = clientlib.syntax_error(code)
    try:
        compile(code, "<x>", "exec")
        compiles = True
    except SyntaxError:
        compiles = False
    except ValueError:
        return None
    if sys.version_info < clientlib.BLENDER_PYTHON:
        # An older Python here leaves the check to Blender's own (syntax_error says None).
        return None if said is None else "checked on a Python older than Blender's: {!r}".format(
            said)
    if compiles != (said is None):
        return "compiles {!r}, syntax_error says {!r}".format(compiles, said)
    if said and not said.startswith(("line ", "your code")):
        return "does not say where: {!r}".format(said)
    return None


def code_text(rng):
    parts = ["x = 1", "def f(:", "print('a", "if x:\n  y = 2", "  z = 3", "return 4", "(((", "]",
             "x = [1,\n2]", "f'{x'", "\t\tx", "lambda: (yield)", "a b", "x = '雪'", "#", "\\"]
    return "\n".join(rng.choice(parts) for _ in range(rng.randint(1, 4)))


def duration_rule(seconds):
    found = clientlib.duration(seconds)
    number, unit = found.split(" ")
    if unit not in ("s", "min", "h"):
        return "unit {!r}".format(unit)
    float(number)
    if "e" in number:
        return "{!r} for {:g} s".format(found, seconds)
    return None


def test_command_line():
    names = sorted(clientlib.build_parser()._subparsers._group_actions[0].choices)
    check("the parser knows the commands", len(names) > 20, str(len(names)))
    prove("command line: any words are a command or one usage line, never a traceback",
          lambda rng: argv(rng, names), parse_rule, lambda v: (v[:i] + v[i + 1:]
                                                              for i in range(1, len(v))))
    prove("render --detach: only numbers and plain ssh names get through",
          lambda rng: rng.choice([text(rng, PLAIN + SPECIAL + "\n", 20), ",".join(
              rng.choice([word(rng), "-o" + word(rng), word(rng) + "@" + word(rng),
                          word(rng) + ";id", "", " " + word(rng)]) for _ in range(3)),
              str(rng.randint(-3, 9))]), detach_rule, shrink_text)
    prove("tracebacks: any text from Blender is trimmed, never a traceback here",
          traceback_text, trim_rule, shrink_text)
    prove("syntax check: says a mistake exactly when Python finds one, and where",
          code_text, syntax_rule, shrink_text)
    prove("duration: a number and s, min or h for any time",
          lambda rng: rng.choice([rng.uniform(0, 10), rng.uniform(0, 10 ** 7), 59.99, 3599.9,
                                  9.99, 0.0]), duration_rule, lambda v: [])


def test_shapes_same():
    """build --plan (clientlib) and build (kit.py, in Blender) refuse the same shapes."""
    import re
    blocks = []
    for name, file in (("PLAN_SHAPES", "clientlib.py"), ("_BUILD_SHAPES", "kit.py")):
        with open(os.path.join(ROOT, file), encoding="utf-8") as fh:
            source = fh.read()
        found = re.search(r"^" + name + r" = \{\n(.*?)^\}", source, re.M | re.S)
        blocks.append(found.group(1) if found else name + " not found")
    check("build --plan and build check the same shapes of the parts", blocks[0] == blocks[1],
          "clientlib {!r}, kit {!r}".format(*blocks) if blocks[0] != blocks[1] else "")


def test_help():
    ref = clientlib.reference()
    names = sorted(ref.entries)
    out = io.StringIO()

    def say(message="", stream=None):
        out.write(str(message) + "\n")

    def rule(words):
        out.seek(0)
        out.truncate()
        code = clientlib.show_help(words, say)
        if code not in (0, 1):
            return "exit {!r}".format(code)
        if not out.getvalue().strip():
            return "said nothing"
        return None

    empty = [name for name in names if not (ref.entry(name) or "").strip()]
    check("help: every known entry returns non-empty text ({:d} entries)".format(len(names)),
          not empty, ", ".join(empty[:10]))
    prove("help: any names, known or not, give text and exit 0 or 1",
          lambda rng: [rng.choice([rng.choice(names), word(rng), text(rng, PLAIN + SPECIAL, 8),
                                   rng.choice(names).upper(), rng.choice(names)[:-1]])
                       for _ in range(rng.randint(0, 3))], rule,
          lambda v: (v[:i] + v[i + 1:] for i in range(len(v))))


def main():
    print("seed {:d}, {:d} inputs per rule (AIF_PROP_SEED, AIF_PROP_RUNS)".format(SEED, RUNS),
          flush=True)
    started = time.monotonic()
    test_scene_files()
    test_plan()
    test_text_tools()
    test_command_line()
    test_shapes_same()
    test_help()
    print("{:.1f} s".format(time.monotonic() - started), flush=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
