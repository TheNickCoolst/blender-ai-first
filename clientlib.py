"""The tool of the agent: drives a headless Blender through its channel (server.py). The agent
runs it as client.py, which only starts this module (kept compiled, so a command starts sooner).

From the shell, one command per step of the agent:

    python3 client.py start                     # a headless Blender, unless one runs already
    python3 client.py ping
    python3 client.py help                      # the helpers that `run` code can use
    python3 client.py run -c "add('cube', flat('Red', '#e8463a'), 'Box')"
    python3 client.py run scene.py
    python3 client.py run --timeout 30 scene.py  # stopped after 30 s (100 by default, 0: never)
    python3 client.py run --atomic scene.py     # an error takes the whole step back
    python3 client.py undo                      # take back the last step that changed the scene
    python3 client.py scene                     # short summary of the scene
    python3 client.py look look.jpg             # small picture of the current frame
    python3 client.py inspect "Ball*"           # facts about objects, defaults left out
    python3 client.py preview motion.jpg        # 8 frames in one picture, fast, nothing rendered
    python3 client.py render frames/            # all frames
    python3 client.py render frames/ --every 4  # a quick look, --missing fills in the rest
    python3 client.py video frames/ film.mp4
    python3 client.py sheet frames/ sheet.jpg   # several frames in one small picture
    python3 client.py check frames/ --video film.mp4   # quality gate, prints only problems
    python3 client.py save film.blend
    python3 client.py stats                     # what this session cost the agent so far
    python3 client.py stats --reset             # the same, then from zero
    python3 client.py checkpoint before-light   # keep the scene as it is now
    python3 client.py restore before-light      # and go back to it, also after a crash
    python3 client.py stop

`start` takes the Blender from --blender, $BLENDER_AI_FIRST_BLENDER or `blender` on the PATH.
A Python with the bpy module from PyPI works too: --blender path/to/python.

As a module:

    from client import Blender
    blender = Blender()                       # newest running session of this user
    blender.run("bpy.ops.mesh.primitive_cube_add()")

The code runs inside Blender on the main thread. The value of the variable `result` comes back.

Everything here is made to cost an agent few tokens: helpers live in kit.py and are loaded into
Blender once, a command is one request, answers are short, error traces are cut down to the
lines of the agent. `stats` counts what the agent wrote and read, so savings can be measured.
"""
import argparse
import contextlib
import json
import math
import os
import re
import shlex
import signal
import socket
import sys
import time
import warnings

try:
    from . import soundlib
except ImportError:  # client.py imports this module by its path, not as a package
    import soundlib

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.join(HERE, "server.py")
BLENDER_SIDE = ("kit.py", "qc.py")
# What an agent types in front of every command, counted as written by it.
COMMAND_PREFIX = "python3 client.py "
OUTPUT_LIMIT = 1500
# All an agent needs to read when there is no Blender, so it is kept short.
NO_BLENDER = "No running AI-first Blender. Start one: python3 client.py start"
START_TIMEOUT = 120.0
# How long a Blender that runs may take to answer `start`, or to quit.
ANSWER_TIMEOUT = 30.0
# Seconds `run` gives code by default. Below the 120 s that the tool of an agent usually waits
# for a command: a step stopped by Blender says so, one whose client the tool kills says nothing.
RUN_TIMEOUT = 100.0
NEW_SCENE = "bpy.ops.wm.read_homefile(use_factory_startup=True)"
CHECKPOINT_NAME = re.compile(r"[A-Za-z0-9_-]+")
# Steps of the agent between two automatic checkpoints ("auto"); BLENDER_AI_FIRST_AUTOSAVE.
AUTOSAVE_EVERY = 10
# The Python of Blender 5.1 and newer, older ones run 3.11. Python syntax only grows: a client on
# this Python or a newer one rejects no code that Blender would run.
BLENDER_PYTHON = (3, 13)
# The oldest Python this client runs on (shlex.join); client.py checks it before it imports this.
MINIMUM_PYTHON = (3, 8)


def session_dir():
    return os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.join(
        os.path.expanduser("~"), ".blender-ai-first")


def pid_alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        return False
    except PermissionError:
        return True
    # A process that has ended, but whose parent has not waited for it yet, is gone as well.
    # Seen where the first process of a container does not reap orphans.
    try:
        with open("/proc/{:d}/stat".format(pid), encoding="utf-8") as fh:
            # Z: ended, not waited for yet; X: being waited for right now.
            return fh.read().rsplit(")", 1)[1].split()[0] not in ("Z", "X")
    except (FileNotFoundError, ProcessLookupError):
        # Where there is /proc: waited for between the kill and the open or the read (systemd
        # does at once). Taken for alive, a stop that worked looked failed in tests.
        if os.path.isdir("/proc/self"):
            return False
    except (OSError, IndexError):
        pass
    if sys.platform == "darwin":
        import subprocess
        # No /proc there: ps says Z for such a one (a cancelled job's Blender, till its
        # Blender reaps it), else a wait for it to end waits out its whole time.
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            stat = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True,
                                  text=True, timeout=5).stdout.strip()
            return bool(stat) and not stat.startswith("Z")
    return True


def _pid_alive_windows(pid):
    # os.kill(pid, 0) would send Ctrl-C there.
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5  # Access denied: it runs, as another user.
    code = ctypes.c_ulong()
    ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    kernel32.CloseHandle(handle)
    return bool(ok) and code.value == 259  # STILL_ACTIVE


def sessions(pid=None, named=True):
    """Sessions of the Blenders whose process runs, newest first; `named`: only the one of the
    name in BLENDER_AI_FIRST_NAME (--name), when it is set.

    A Blender that crashed leaves its session file behind, such files are removed. The process
    ID of one can belong to another program by now, connect() skips those.
    """
    wanted = os.environ.get("BLENDER_AI_FIRST_NAME") if named else None
    directory = session_dir()
    found = []
    for name in os.listdir(directory) if os.path.isdir(directory) else []:
        match = re.match(r"session-(\d+)\.json$", name)
        if not match:
            continue
        path = os.path.join(directory, name)
        if not pid_alive(int(match.group(1))):
            for gone in (path, os.path.join(directory, "channel-{:s}.sock".format(
                    match.group(1)))):
                with contextlib.suppress(OSError):
                    os.remove(gone)
            continue
        if pid is not None and int(match.group(1)) != pid:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                session = json.load(fh)
            found.append((os.path.getmtime(path), session))
        except (OSError, ValueError):
            continue
    found.sort(key=lambda item: item[0], reverse=True)
    return [session for _time, session in found if isinstance(session, dict) and
            (not wanted or session.get("name") == wanted)]


def session_key(session):
    """Names a session in the files next to it. A process ID alone can come back."""
    import hashlib
    return hashlib.sha1(str(session.get("token")).encode("utf-8")).hexdigest()[:12]


def channel(session, timeout):
    """A connection to the channel of a session: its Unix socket, or its port on 127.0.0.1."""
    if session.get("socket"):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect(session["socket"])
        except BaseException:
            sock.close()
            raise
        return sock
    return socket.create_connection(("127.0.0.1", session["port"]), timeout=timeout)


def connect(pid=None, timeout=3600.0):
    """(session, socket) of the newest Blender that takes a connection."""
    for session in sessions(pid):
        try:
            sock = channel(session, 5.0)
        except (OSError, KeyError, TypeError, AttributeError):
            # Nothing listens there: its process ID was given to another program.
            continue
        sock.settimeout(timeout)
        return session, sock
    raise RuntimeError(NO_BLENDER)


def find_session(pid=None):
    """The session of the given process, or of the newest Blender that takes a connection."""
    session, sock = connect(pid, timeout=5.0)
    sock.close()
    return session


# The compiled code of kit.py and qc.py, by their version and the Python of Blender, in this
# folder of the session folder: a Blender loads it in 1 ms instead of compiling 50 to 60 ms, at
# its first command, in each render job and after a restart. The newest KIT_CACHE_KEEP stay.
KIT_CACHE = "kit-cache"
KIT_CACHE_KEEP = 8

# Runs in Blender (a request, a render job): the namespace of the helpers, from the cache or
# compiled from `sources` [(name, text)] and kept there; None when not in the cache and no
# sources were given.
KIT_LOADER = r'''
def _aif_kit_load(version, directory, sources=None, keep=8, root=None):
    import importlib.util
    import marshal
    import os
    path = os.path.join(directory, "kit-{:s}-{:s}.marshal".format(
        version, importlib.util.MAGIC_NUMBER.hex()))
    codes = None
    try:
        with open(path, "rb") as fh:
            codes = marshal.load(fh)
        if not (isinstance(codes, list) and
                all(type(code) is type(_aif_kit_load.__code__) for code in codes)):
            codes = None
    except (OSError, EOFError, ValueError, TypeError):
        codes = None
    if codes is None:
        if sources is None:
            return None
        codes = [compile(text, "<" + name + ">", "exec") for name, text in sources]
        try:
            os.makedirs(directory, mode=0o700, exist_ok=True)
            part = "{:s}.{:d}.part".format(path, os.getpid())
            with open(part, "wb") as fh:
                marshal.dump(codes, fh)
            os.replace(part, path)
            kept = sorted((entry for entry in os.scandir(directory)
                           if entry.name.endswith(".marshal")),
                          key=lambda entry: entry.stat().st_mtime, reverse=True)
            for entry in kept[keep:]:
                os.remove(entry.path)
        except OSError:
            pass
    kit = {"__name__": "aif_kit"}
    if root:
        # kit.py runs from source text: __file__ lets it find soundlib.py next to itself.
        kit["__file__"] = os.path.join(root, "kit.py")
    for code in codes:
        exec(code, kit)
    return kit
'''


def kit_sources():
    """[(name, text)] of kit.py and qc.py, then the Blender side of each extension
    (extensions/NAME.blender.py): they run after the kit, in its namespace."""
    sources = []
    for name in BLENDER_SIDE:
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            sources.append((name, fh.read()))
    for name, path in extension_files(EXTENSION_KIT):
        try:
            with open(path, encoding="utf-8") as fh:
                sources.append(("extensions/" + name + EXTENSION_KIT, fh.read()))
        except (OSError, UnicodeDecodeError) as ex:
            print("extension {:s}: {:s}".format(name, getattr(ex, "strerror", None) or str(ex)),
                  file=sys.stderr)
    return sources


def kit_version(sources=None):
    import hashlib
    sources = kit_sources() if sources is None else sources
    return hashlib.sha1("".join(s for _n, s in sources).encode("utf-8")).hexdigest()[:12]


def blender_side(sources=True):
    """(code that loads kit.py and qc.py into Blender, version of that code). Its result is
    True once they are loaded. With sources=False it sends only the version: they come from
    the cache of compiled code (KIT_CACHE) or not at all, then its result is False.

    Both files run in one namespace of their own, `_aif`. Their public names are then copied
    into the namespace of the agent's code. A variable of the agent with the name of a helper
    can so never break the helpers, they do not look their names up in the agent's namespace.
    """
    texts = kit_sources()
    version = kit_version(texts)
    code = KIT_LOADER + (
        "_aif_found = _aif_kit_load({!r}, {!r}, {!r}, {:d}, {!r})\n"
        "if _aif_found is not None:\n"
        "    _aif = _aif_found\n"
        "    globals().update((name, value) for name, value in _aif.items()\n"
        "                     if not name.startswith('_'))\n"
        "    _aif_kit = {!r}\n"
        "result = _aif_found is not None\n"
        "del _aif_found, _aif_kit_load\n").format(
            version, os.path.join(session_dir(), KIT_CACHE), texts if sources else None,
            KIT_CACHE_KEEP, HERE, version)
    return code, version


def reference():
    """What an agent reads to use the helpers and commands, taken from kit.py without running
    it, so `help` needs no Blender. A Reference."""
    import ast
    with open(os.path.join(HERE, "kit.py"), encoding="utf-8") as fh:
        source = fh.read()
    # Only the string, up to the next three quotes: parsing all of kit.py took 100 ms.
    start = source.find('\nREFERENCE = """') + len("\nREFERENCE = ")
    end = source.find('"""', start + 3)
    if not (start >= len("\nREFERENCE = ") and end > 0):
        for node in ast.parse(source).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "REFERENCE":
                return Reference(node.value.value + extension_reference())
        raise RuntimeError("kit.py has no REFERENCE")
    return Reference(ast.literal_eval(source[start:end + 3]) + extension_reference())


class Reference:
    """kit.REFERENCE in its parts (its format is explained there): the core that `help` prints
    in every session, the topics, and the entry of each helper and command.

    Only the core is read every time, so it stays short; the rest costs tokens only when the
    agent asks for it.
    """
    WIDTH = 96

    def __init__(self, text):
        core, *parts = re.split(r"^## ", text, flags=re.M)
        self.text = core.rstrip("\n")
        # name: [header, line, ...]
        self.topics = {}
        # name: [(topic, [line, ...]), ...]; a name documented twice has two, tests look.
        self.entries = {}
        for part in parts:
            lines = part.rstrip("\n").split("\n")
            topic = lines[0].split(":")[0].strip()
            self.topics[topic] = lines
            entry = None
            for line in lines[1:]:
                head = re.match(r"  ([a-z_][\w-]*)", line)
                if head:
                    entry = [line]
                    self.entries.setdefault(head.group(1), []).append((topic, entry))
                elif entry is not None and line.startswith("   "):
                    entry.append(line)
                else:
                    entry = None

    def listed(self):
        """The topics that hold entries; one still empty is a slot for helpers to come."""
        return [topic for topic in self.topics
                if any(places[0][0] == topic for places in self.entries.values())]

    def commands(self):
        """{name: synopsis} of the command entries in their order, as "look FILE [--fast]"."""
        found = {}
        for name, places in self.entries.items():
            # A name that is both a helper and a command (`film`) has two entries: take the
            # command, not the helper that comes first in the reference.
            command = next((place for place in places
                            if not place[1][0][2:].startswith(name + "(")), None)
            if command is not None:
                found[name] = re.split(r" {3,}", command[1][0][2:])[0]
        return found

    def core(self):
        """The text of `help`: the core of kit.py, the commands without their options, and the
        topics in one line at the end."""
        # Names only: every wave adds commands, `help NAME` gives a command's arguments.
        lines, line = [], "Commands:"
        for name in self.commands():
            if len(line) + 1 + len(name) > self.WIDTH:
                lines.append(line)
                line = " "
            line += " " + name
        lines.append(line)
        lines.append("More: help TOPIC or NAME")
        # Wrapped like the commands: every wave adds a topic, a line has at most WIDTH.
        line = "Topics:"
        for name in self.listed():
            if len(line) + 1 + len(name) > self.WIDTH:
                lines.append(line)
                line = " "
            line += " " + name
        lines.append(line)
        return "\n".join([self.text] + lines)

    def topic(self, name):
        lines = self.topics[name]
        return "\n".join([lines[0].strip()] + lines[1:])

    def entry(self, name):
        places = self.entries[name]
        # The command first, then the helper of the same name, each on its own.
        ordered = sorted(places, key=lambda place: place[1][0][2:].startswith(name + "("))
        return "\n\n".join("\n".join(line[2:] for line in lines) for _topic, lines in ordered)

    def unknown(self, name):
        """One line: the topics and names that come close or mention it, else the topics.
        Names spelled almost alike first, then the entries that say the word where they say
        what they do, then the topics that mention it, then the entries that have it in their
        options: "ground" is landscape and shadow_catcher, not run and undo."""
        import difflib
        close = difflib.get_close_matches(name, list(self.topics) + list(self.entries), 3, 0.75)
        word = re.compile(r"(?<![\w-]){:s}(?![\w-])".format(re.escape(name)), re.I)
        said, topics, options = [], [], []
        for entry, places in self.entries.items():
            lines = places[0][1]
            # What it does: the first line after the signature, and the lines after the first.
            head = re.split(r" {3,}", lines[0].strip(), 1)
            if word.search(head[1] if len(head) > 1 else "") or any(
                    word.search(line) for line in lines[1:]):
                said.append(entry)
            elif word.search(lines[0]):
                options.append(entry)
        for topic, lines in self.topics.items():
            notes = [lines[0]] + [line for line in lines[1:] if not line.startswith("  ")]
            if any(word.search(line) for line in notes):
                topics.append(topic)
        close = list(dict.fromkeys(close + said + topics + options))[:6]
        return "no topic or name {:s}; {:s}".format(
            name, "see " + " ".join(close) if close else "topics: " + " ".join(self.listed()))


# Recipes: code to start a common scene from, each tested (tests/test_recipes.py). name: (what it
# makes, the code, the commands after it).
RECIPE_FILM = ("check; look out/look.jpg; render out/frames; video out/frames out/film.mp4; "
               "check out/frames --video out/film.mp4; sheet out/frames out/sheet.jpg")
RECIPE_STILL = "check; look out/look.jpg; still out/{:s}.png"
RECIPES = {
    'turntable': ('an object on a table, the camera circles it once; 48 frames', '''\
clear(48)
render_setup(640, 360, samples=16, engine="AUTO")
hdri("studio")
table = add("cylinder", pbr("Wood", "#6b4a2e", roughness=0.6), "Table", radius=1.2, depth=0.1)
vase = lathe("Vase", [(0, 0), (0.35, 0.02), (0.45, 0.35), (0.22, 0.85), (0.3, 1.15), (0, 1.15)],
             pbr("Glaze", "#2c6e8f", roughness=0.15))
place_on(vase, table)
turntable([vase], height=0.35)
frame(["Vase", "Table"], frames="all")
''', RECIPE_FILM),
    'drop': ('rigid bodies: a ball falls on a stack of boxes, they tumble; 48 frames', '''\
clear(48)
render_setup(640, 360, samples=16, engine="AUTO")
light("SUN", "Sun", 3, rot=(50, 0, 30))
world("#9fb4c8", 0.6)
ground = add("plane", pbr("Floor", "#7a7a7a"), "Ground", size=30)
collider(ground)
for i in range(3):
    box = add("cube", pbr("Crate", "#b5562f"), "Box%d" % i, loc=(0, 0, 0.5 + i * 1.02), size=1)
    rigid(box, shape="BOX")
ball = add("sphere", pbr("Ball", "#2f63b5"), "Ball", loc=(0.6, 0, 6), radius=0.45)
rigid(ball, shape="SPHERE", mass=8)
# A heavy ball: finer steps, else it sinks into the box where it hits.
bpy.context.scene.rigidbody_world.substeps_per_frame = 20
bpy.context.scene.rigidbody_world.solver_iterations = 20
camera((0, -14, 4), (0, 0, 2.8))
bake()
''', 'track Ball --step 12; ' + RECIPE_FILM),
    'wave': ('a rigged arm waves from the elbow; 48 frames', '''\
clear(48)
render_setup(640, 360, samples=16, engine="AUTO")
add("plane", pbr("Floor", "#d8d2c8"), "Ground", size=20)
arm = add("cylinder", pbr("Skin", "#d9a27e"), "Arm", loc=(0, 0, 1.2), radius=0.15, depth=2.4,
          vertices=16)
op("mesh.subdivide", arm, number_cuts=12)
skeleton = rig(arm, [("Lower", (0, 0, 0), (0, 0, 1.2)),
                     ("Upper", (0, 0, 1.2), (0, 0, 2.4), "Lower")])
for when, angle in ((1, -30), (24, 50), (48, -30)):
    pose(skeleton, "Upper", frame=when, rot=(angle, 0, 0))
camera((7, -2, 2), (0, 0, 1.3))
lights("studio", arm)
''', RECIPE_FILM),
    'night': ('a street lamp that glows at night: a still with bloom and a vignette', '''\
clear(1)
render_setup(640, 360, samples=32, engine="AUTO")
hdri("night", 0.4)
add("plane", pbr("Asphalt", "#2a2a2e", roughness=0.8), "Ground", size=30)
tube("Pole", [(0, 0, 0), (0, 0, 3.2), (0.5, 0, 3.6)], 0.06,
     pbr("Iron", "#202226", roughness=0.4))
add("sphere", pbr("Glow", "#ffe2a8", emission="#ffe2a8", strength=25), "Lamp",
    loc=(0.5, 0, 3.45), radius=0.18)
light("POINT", "Bulb", 300, loc=(0.5, 0, 3.2))
camera((3.5, -6, 1.8), (0.2, 0, 2))
post(bloom=1.2, vignette=0.4)
''', RECIPE_STILL.format('night')),
    'product': ('a product shot: a bottle on a backdrop, soft lights, shallow focus; a still', '''\
clear(1)
render_setup(800, 800, samples=32, engine="AUTO")
add("plane", pbr("Backdrop", "#e8e4de", roughness=0.9), "Ground", size=20)
lathe("Bottle", [(0, 0), (0.3, 0), (0.32, 0.05), (0.32, 0.9), (0.12, 1.1), (0.12, 1.3),
                 (0, 1.3)], pbr("Glass", "#3a7d5c", roughness=0.1))
add("cylinder", pbr("Cap", "#c9a227", metallic=1, roughness=0.3), "Cap", loc=(0, 0, 1.36),
    radius=0.13, depth=0.12)
camera((2.2, -3.2, 1.2), (0, 0, 0.65), lens=60)
frame(["Bottle", "Cap"])
lights("product", "Bottle")
focus(target="Bottle", fstop=4)
''', RECIPE_STILL.format('product')),
    'title': ('a gold 3D title turns into view; 48 frames', '''\
clear(48)
render_setup(640, 360, samples=16, engine="AUTO")
world("#101820", 0.3)
title = text("HELLO", pbr("Gold", "#d4a73a", metallic=1, roughness=0.25), "Title", size=1,
             extrude=0.1)
key(title, 1, rot_z=-70)
key(title, 36, rot_z=0, interp="BEZIER")
camera((0, -6, 0.4), (0, 0, 0.35))
lights("studio", title)
frame(["Title"], frames="all")
''', RECIPE_FILM),
    'cloth': ('a cloth falls and drapes over a ball; 40 frames', '''\
clear(40)
render_setup(640, 360, samples=16, engine="AUTO")
hdri("studio")
ground = add("plane", pbr("Floor", "#8a8a8a"), "Ground", size=20)
collider(ground)
ball = add("sphere", pbr("Ball", "#b5562f"), "Ball", loc=(0, 0, 0.8), radius=0.8)
collider(ball)
drape = add("grid", pbr("Cloth", "#dfe3f0", roughness=0.8), "Cloth", loc=(0, 0, 2.2), size=3,
            x_subdivisions=40, y_subdivisions=40)
cloth(drape, "cotton")
camera((0, -7, 3), (0, 0, 0.8))
bake()
''', 'track Cloth --step 10; ' + RECIPE_FILM),
    'fence': ('a wooden fence along a curved line on grass: posts and two rails; a still', '''\
clear(1)
render_setup(640, 360, samples=16, engine="AUTO")
sky(elevation=35)
ground = add("plane", pbr("Soil", "#4a5a2a", roughness=0.9), "Ground", size=16)
grass(ground, height=0.12, density=250)
line = curve("Fence Line", [(-6, -1, 0), (-2, 1.5, 0), (2, 0, 0), (6, 2, 0)])
wood = pbr("Wood", "#7a5233", roughness=0.8)
stake = add("cube", wood, "Post", size=1, scale=(0.1, 0.1, 1.2))
along(stake, line, spacing=1.4, base=True)
for height in (0.45, 0.95):
    rail = tube("Rail %.2f" % height, line, 0.035, wood)
    rail.location.z = height
camera((-1, -10, 2.6), (0, 0.8, 0.6))
''', RECIPE_STILL.format("fence")),
    'chain': ('a steel chain hangs between two posts, its links at right angles; a still', '''\
clear(1)
render_setup(640, 360, samples=16, engine="AUTO")
hdri("studio")
add("plane", pbr("Floor", "#8a8a8a"), "Ground", size=20)
wood = pbr("Wood", "#6b4a2e", roughness=0.7)
for x in (-3, 3):
    add("cylinder", wood, "Post %+d" % x, loc=(x, 0, 1), radius=0.08, depth=2)
steel = pbr("Steel", "#a4a9ae", metallic=1, roughness=0.3)
# A catenary from post to post, 0.8 m deep; a link every 0.16 m along it.
a, top = 5.8, 1.9
def height(x):
    return top - a * (math.cosh(3 / a) - 1) + a * (math.cosh(x / a) - 1)
spots, x = [], -2.95
while x < 2.95:
    spots.append((x, height(x)))
    dx = 0.16 / math.sqrt(1 + math.sinh(x / a) ** 2)
    x += dx
for i, (x, z) in enumerate(spots):
    slope = math.degrees(math.atan(math.sinh(x / a)))
    add("torus", steel, "Link %d" % i, loc=(x, 0, z), rot=(90 if i % 2 else 0, -slope, 0),
        scale=(1.35, 1, 1), major_radius=0.07, minor_radius=0.016)
camera((0, -7, 1.8), (0, 0, 1.4))
''', RECIPE_STILL.format("chain")),
    'lamps': ('lamps and stepping stones along a winding path, copies on a curve; a still', '''\
clear(1)
render_setup(640, 360, samples=16, engine="AUTO")
sky(elevation=12, strength=0.6)
add("plane", pbr("Grass", "#3f5f2a", roughness=0.9), "Ground", size=40)
points = [(-12, -4, 0), (-5, 2, 0), (2, -1, 0), (10, 4, 0)]
path = curve("Path", points)
stone = add("cylinder", pbr("Stone", "#8d8a84", roughness=0.8), "Stone", radius=0.35,
            depth=0.08)
along(stone, path, spacing=0.9, base=True)
side = curve("Lamp Line", [(x, y + 1.6, z) for x, y, z in points])
pole = lathe("Pole", [(0, 0), (0.09, 0), (0.05, 0.15), (0.04, 2.5), (0.16, 2.55), (0, 2.65)],
             pbr("Iron", "#262626", roughness=0.4))
bulb = add("sphere", pbr("Bulb", "#ffd9a0", emission="#ffcf8a", strength=8), "Bulb",
           loc=(0, 0, 2.45), radius=0.12)
lamp = join([pole, bulb], "Lamp")
along(lamp, side, spacing=4, base=True)
post(bloom=1)
camera((-14, -10, 4), (0, 0.5, 0.8))
''', RECIPE_STILL.format("lamps")),
    'path': ('a car drives along a curved road; 72 frames', '''\
clear(72)
render_setup(640, 360, samples=16, engine="AUTO")
sky(elevation=40)
add("plane", pbr("Grass", "#5d8a3a", roughness=0.9), "Ground", size=40)
points = [(-8, -2), (-3, 3), (3, -3), (8, 2)]
paint = pbr("Paint", "#f2f2f2")
road = curve("Road", [(x, y, 0.35) for x, y in points], paint)
tube("Line", [(x, y, 0.04) for x, y in points], 0.04, paint)
car = add("cube", pbr("Car", "#c0392b", roughness=0.3), "Car", scale=(0.9, 0.45, 0.35))
follow(car, road)
camera((0, -16, 9), (0, 0, 0))
frame(["Line", "Car"])
''', 'track Car --step 24; ' + RECIPE_FILM),
}


# recipe brief: not code but a scene file, as one hands a script over: the scene, a shot list
# and the criteria it must meet (tests/test_script.py builds it and checks it).
BRIEF = """\
# brief: a scene as a shot list with criteria, for build. Write it to a file, change it:
#   recipe brief --to brief.yaml; build brief.yaml --plan; build brief.yaml;
#   storyboard out/board.jpg; check; render out/draft --draft;
#   sheet out/draft out/sheet.jpg --shots; render out/frames; video out/frames out/film.mp4
# objects and steps take any helper with its arguments (help NAME); shots set the range.
fps: 24
render: {width: 640, height: 360, samples: 16, engine: AUTO}
sky: {elevation: 30}
materials:
  Floor: "#7a7a7a"
  Red: {pbr: "#c0392b", roughness: 0.3}
objects:
  - add: plane
    name: Ground
    mat: Floor
    size: 30
  - add: sphere
    name: Ball
    mat: Red
    loc: [-2, 0, 0.5]
    key: [{frame: 1, location: [-2, 0, 0.5]}, {frame: 120, location: [2, 0, 0.5]}]
shots:          # a camera each, one after the other; for: seconds (2 s) or frames (48)
  - {name: Wide, for: 2 s, subject: Ball, framing: wide, from: front}
  - {name: Close, for: 2 s, subject: Ball, framing: close, from: three-quarter, move: push}
  - {name: Low, for: 1 s, subject: Ball, framing: full, from: low, focus: auto}
accept:         # every check tests these; one not met is an E
  - Ball visible
  - Ball moves
  - Ball fills 40%+ in shot 2
  - length 5 s
  - shots 3
  - no E
"""


def _plan_frames(value, fps):
    """Frames of a duration of a shot list, as shot_list() reads it; None when it is none."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return max(1, round(value * fps))
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(s|sec|seconds?|f|frames?)?\s*", str(value))
    if not found:
        return None
    number, unit = float(found.group(1)), found.group(2) or "f"
    return max(1, round(number * fps)) if unit.startswith("s") else max(1, round(number))


# What build_scene() does, in its order (kit.py _BUILD_ORDER), and what makes an object.
PLAN_ORDER = ("frames", "fps", "render", "world", "hdri", "sky", "materials", "objects",
              "camera", "steps", "shots", "frame", "post", "bake", "accept")
PLAN_MAKERS = ("add", "text", "lathe", "tube", "curve", "extrude", "mesh", "load", "light")
# The parts that hold several entries, and how they look (kit.py _BUILD_SHAPES).
PLAN_SHAPES = {
    "materials": (dict, "a mapping of names to materials, {Gold: {pbr: gold}}"),
    "objects": (list, "a list of objects, [{add: cube, name: Box}, ...]"),
    "steps": (list, "a list of steps, [{helper: value, ...}, ...]"),
    "shots": (list, "a list of shots, [{name: Wide, for: 2 s, ...}, ...]"),
    "accept": ((list, str), "a criterion or a list of them, [length 5 s, no E]"),
}


def scene_plan(spec):
    """(a problem or None, lines): what build would do with a scene file, nothing built: the
    parts in build's order, the objects by name, the shots with their frames, the criteria."""
    if not isinstance(spec, dict):
        return "no mapping", ["a scene is a mapping of: " + " ".join(PLAN_ORDER)]
    unknown = [k for k in spec if k not in PLAN_ORDER]
    if unknown:
        import difflib
        close = difflib.get_close_matches(unknown[0], PLAN_ORDER, 1)
        return "unknown", ["no part {:s} in a scene{:s}; there are: {:s}".format(
            unknown[0], " (" + close[0] + "?)" if close else "", " ".join(PLAN_ORDER))]
    for part, (kinds, like) in PLAN_SHAPES.items():
        if spec.get(part) is not None and not isinstance(spec[part], kinds):
            return part, ["{:s}: {:s}, not {!r}".format(part, like, spec[part])]
    fps = spec.get("fps", 24)
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or fps <= 0:
        return "fps", ["fps: frames a second, a number above 0, not {!r}".format(fps)]
    lines = []
    for part in PLAN_ORDER:
        if part not in spec:
            continue
        value = spec[part]
        if part == "materials":
            lines.append("materials: " + ", ".join(str(name) for name in value or ()))
        elif part == "objects":
            names = []
            for entry in value or []:
                maker = next((k for k in entry if k in PLAN_MAKERS), None) if isinstance(
                    entry, dict) else None
                if maker is None:
                    return "objects", lines + ["objects: an entry names none of {:s}: {!r}".format(
                        " ".join(PLAN_MAKERS), entry)]
                names.append("{:s} ({:s} {:s})".format(str(entry.get("name", maker)), maker,
                                                      json.dumps(entry[maker])[:30]))
            lines.append("objects: {:d}: {:s}".format(len(names), ", ".join(names)))
        elif part == "steps":
            lines.append("steps: " + ", ".join(next(iter(e)) if isinstance(e, dict) and e else
                                               "?" for e in value or []))
        elif part == "shots":
            start, rows = 1, []
            for number, entry in enumerate(value or [], 1):
                if not isinstance(entry, dict):
                    return "shots", lines + ["shots[{:d}]: a shot is {{name:, for:, subject:, "
                                             "...}}, not {!r}".format(number - 1, entry)]
                length = _plan_frames(entry.get("for", "2 s"), fps)
                if length is None:
                    return "shots", lines + ["shots[{:d}]: a duration is like 48, \"48 "
                                             "frames\" or \"2 s\", not {!r}".format(
                                                 number - 1, entry.get("for"))]
                subject = entry.get("subject", "the subjects")
                rows.append("  {:d} {:s}  {:d}-{:d} ({:g} s)  {:s} from {:s}, {:s}: {:s}".format(
                    number, str(entry.get("name", number)), start, start + length - 1,
                    round(length / fps, 2), str(entry.get("framing", "medium")),
                    str(entry.get("from", "front")), str(entry.get("move", "static")),
                    " ".join(subject) if isinstance(subject, list) else str(subject)))
                start += length
            lines.append("shots: {:d}, {:d} frames ({:g} s), the range follows them".format(
                len(rows), start - 1, round((start - 1) / fps, 2)))
            lines += rows
        elif part == "accept":
            criteria = [value] if isinstance(value, str) else list(value or [])
            lines.append("accept: {:d} criteria, check tests them".format(len(criteria)))
            lines += ["  " + str(line) for line in criteria]
        else:
            text = json.dumps(value)
            lines.append("{:s}: {:s}".format(part, text if len(text) <= 70 else
                                             text[:67] + "..."))
    lines.append("nothing built: build without --plan builds it")
    return None, lines


def recipe_example(name):
    """How a recipe calls the helper `name`, as `help NAME` shows it under the entry: the first
    statement of the tested recipes that calls it (3 lines at most), None when none does."""
    for recipe, (_what, code, _then) in RECIPES.items():
        lines = code.split("\n")
        for number, line in enumerate(lines):
            # A call without arguments (bake()) shows nothing the entry does not.
            if line.lstrip().startswith("#") or not re.search(
                    r"(?<![\w.])" + re.escape(name) + r"\((?!\))", line):
                continue
            # The whole statement: on to the line where its brackets close.
            taken, depth = [], 0
            for more in lines[number:number + 3]:
                taken.append(more)
                depth += sum(more.count(c) for c in "([{") - sum(more.count(c) for c in ")]}")
                if depth <= 0:
                    break
            if depth > 0:
                taken[-1] += " ..."
            indent = min(len(t) - len(t.lstrip()) for t in taken if t.strip())
            return "e.g. (recipe {:s}):\n{:s}".format(recipe, "\n".join(
                "    " + t[indent:] for t in taken))
    return None


def recipe_text(name):
    """The code of a recipe with what it makes and the commands before and after it."""
    import textwrap
    if name == "brief":
        return BRIEF
    what, code, then = RECIPES[name]
    then = textwrap.fill(then, 92, initial_indent="#   ", subsequent_indent="#   ",
                         break_on_hyphens=False)
    return ("# recipe {:s}: {:s}.\n# A new scene first: run -c \"bpy.ops.wm.read_homefile("
            "use_factory_startup=True)\".\n# Change what you need, then run it. After it:\n"
            "{:s}\n{:s}").format(name, what, then, code)


class PresetError(ValueError):
    """A preset name or option that does not fit."""


# Ready looks, not a new renderer: each one calls the tested helpers with settings an agent
# would otherwise guess. Materials make one material; lights aim a rig; styles also set the
# world and the color grade. {target} becomes the object the lights are aimed at.
PRESETS = {
    "oak": ("material", "warm oak with fine growth rings",
            '_preset_made = surface("wood", "Oak", scale=2.2)'),
    "walnut": ("material", "dark walnut with open grain",
               '_preset_made = pbr("Walnut", "#4a2f1e", roughness=0.55)\n'
               'wood(_preset_made, scale=2.0, colors=("#7a4f32", "#3a2417"))'),
    "steel": ("material", "brushed steel with soft highlights",
              '_preset_made = surface("brushed_steel", "Steel")'),
    "brass": ("material", "warm brass, lightly polished",
              '_preset_made = metal("Brass", "brass", roughness=0.22)'),
    "gold": ("material", "polished gold",
             '_preset_made = metal("Gold", "gold", roughness=0.18)'),
    "glass": ("material", "clear glass with a cool edge",
              '_preset_made = glass("Glass", "#eaf6ff", roughness=0.0, ior=1.45)'),
    "frosted_glass": ("material", "soft frosted glass",
                      '_preset_made = glass("Frosted Glass", "#f2f7fa", roughness=0.18, '
                      'ior=1.45)'),
    "marble": ("material", "white marble with fine veins",
               '_preset_made = surface("marble", "Marble", scale=1.2)'),
    "studio": ("light", "soft key, fill and rim",
               '_preset_made = lights("studio", {target})'),
    "product": ("light", "soft light from above",
                '_preset_made = lights("product", {target})'),
    "outdoor": ("light", "sun and sky fill",
                '_preset_made = lights("outdoor", {target})'),
    "night": ("light", "moon and a warm lamp",
              '_preset_made = lights("night", {target})'),
    "cinematic": ("style", "warm side key, cool rim, dark world and a warm film grade",
                  '_preset_made = lights("cinematic", {target}, ratio=5)\n'
                  'world("#0a0d12", 0.18)\n'
                  'shot_color(look="warm", exposure=-0.35, saturation=0.9, warmth=0.12)'),
    "noir": ("style", "hard low-key light, black world and a black-and-white grade",
             '_preset_made = lights("studio", {target}, ratio=8)\n'
             'world("#050608", 0.12)\n'
             'shot_color(look="noir", exposure=-0.2)'),
    "golden": ("style", "late sun and a warm golden grade",
               '_preset_made = lights("outdoor", {target})\n'
               'shot_color(look="golden", exposure=0.1)'),
}
# The words an agent tries first: wood and metal are the default materials of their kind.
PRESET_ALIASES = {"wood": "oak", "metal": "steel"}
_PRESET_KINDS = (("material", "Materials"), ("light", "Lights"), ("style", "Styles"))


def preset_name(name):
    """The key of a preset, also for an alias like wood or metal."""
    key = str(name).strip().lower()
    return PRESET_ALIASES.get(key, key)


def preset_aliases(key):
    return [alias for alias, target in PRESET_ALIASES.items() if target == key]


def preset_list():
    """The presets by kind, as `preset` without a name prints them."""
    labels, width = {}, 0
    for key in PRESETS:
        label = key
        aliases = preset_aliases(key)
        if aliases:
            label += " (" + ", ".join(aliases) + ")"
        labels[key] = label
        width = max(width, len(label))
    lines = ["Presets, ready looks: preset NAME [--on OBJ] [--target NAME] [--plan]"]
    for kind, title in _PRESET_KINDS:
        lines.append(title + ":")
        for key, (this, what, _code) in PRESETS.items():
            if this == kind:
                lines.append("  {:<{:d}s}  {:s}".format(labels[key], width, what))
    lines.append("--on: a material on an object; --target: aim lights or a style; "
                 "--plan: the code, nothing changed")
    return "\n".join(lines)


def preset_code_for(name, on=None, target=None):
    """The Python code of a preset, checked, nothing run. --on is for materials only,
    --target for lights and styles. Raises PresetError for a name or option that does not fit."""
    key = preset_name(name)
    if key not in PRESETS:
        raise PresetError("No preset {:s}, there are: {:s} (and wood, metal)".format(
            str(name), " ".join(PRESETS)))
    kind, _what, body = PRESETS[key]
    if on and kind != "material":
        materials = ", ".join(name for name, row in PRESETS.items() if row[0] == "material")
        raise PresetError("preset {:s} is a {:s}, not a material: --on is for {:s}".format(
            key, kind, materials))
    if target and kind == "material":
        raise PresetError("preset {:s} is a material: --target is for lights and styles".format(
            key))
    code = body.replace("{target}", repr(target) if target else "None")
    if target:
        code = ("if bpy.data.objects.get({!r}) is None:\n"
                "    raise ValueError({!r})\n").format(
                    target, "preset {:s}: no object {:s}".format(key, target)) + code
    if kind == "material":
        if on:
            code += "\n_preset_ob = bpy.data.objects.get({!r})".format(on)
            code += "\nif _preset_ob is None:"
            code += "\n    raise ValueError({!r})".format(
                "preset {:s}: no object {:s}".format(key, on))
            code += "\nif _preset_ob.type != 'MESH':"
            code += ("\n    raise ValueError({!r} + _preset_ob.name + {!r} + _preset_ob.type.lower() "
                     "+ {!r})").format("preset {:s}: ".format(key), " is a ", ", not a mesh")
            code += "\nif len(_preset_ob.data.materials):"
            code += "\n    _preset_ob.data.materials[0] = _preset_made"
            code += "\nelse:"
            code += "\n    _preset_ob.data.materials.append(_preset_made)"
        suffix = " + " + repr(" on " + on) if on else ""
        code += '\nprint("preset {:s}: material " + _preset_made.name{:s})'.format(key, suffix)
    elif kind == "light":
        code += ('\nprint("preset {:s}: lights " + ", ".join('
                 'ob.name for ob in _preset_made))').format(key)
    else:
        code += ('\nprint("preset {:s}: lights " + ", ".join('
                 'ob.name for ob in _preset_made) + ", look set")').format(key)
    return code


def preset_plan_command(args, out):
    """`preset` without Blender: the list, or the code of one with --plan."""
    if not args.name:
        out(preset_list())
        return 0
    try:
        out(preset_code_for(args.name, args.on, args.target))
    except PresetError as ex:
        out(str(ex), sys.stderr)
        return 1
    return 0


def preset_command(args, blender, out, run=None):
    """`preset NAME`: run its code as a step, with undo, changes and autosave like `run`.

    run(sub) runs the parsed step; tests pass a fake one, so no Blender is needed.
    """
    if not args.name:
        out(preset_list())
        return 0, 0
    try:
        code = preset_code_for(args.name, args.on, args.target)
    except PresetError as ex:
        out(str(ex), sys.stderr)
        return 1, 0
    if args.plan:
        out(code)
        return 0, 0
    sub = build_parser().parse_args(["run", "-c", code])
    run = run or (lambda step: command(step, blender, out, None))
    return run(sub)


def show_recipe(name, to, out):
    """`recipe`: the list, or the code of one, also written to `to`. Returns the exit code."""
    if not name:
        width = max(len(n) for n in RECIPES)
        out("Recipes, code to start from: recipe NAME [--to out/step.py]\n" + "\n".join(
            "  {:<{:d}s}  {:s}".format(n, width, RECIPES[n][0]) for n in RECIPES) +
            "\n  {:<{:d}s}  {:s}".format("brief", width, "a scene file with a shot list and "
                                         "criteria: recipe brief --to brief.yaml"))
        return 0
    key = name.strip().lower()
    if key not in RECIPES and key != "brief":
        out("No recipe {:s}, there are: {:s} brief".format(name, " ".join(RECIPES)), sys.stderr)
        return 1
    text = recipe_text(key)
    if to:
        with open(target(to), "w", encoding="utf-8") as fh:
            fh.write(text)
    out(text.rstrip("\n") + ("\n# written to {:s}: run {:s}".format(to, to) if to else ""))
    return 0

# Scene files for `build`: YAML of the kind a scene needs, without a YAML library (Blender's
# Python and many others have none). Block mappings and lists by indentation, flow [..] and
# {..}, numbers, true false null, quoted and plain strings, # comments. A color like #c0392b
# needs no quotes here, unlike YAML. JSON is read as JSON.
class SceneFileError(ValueError):
    pass


_HEX_COLOR = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?=$|[\s,\]}])")


def _yaml_uncomment(line):
    """The line without its comment: # at its start or after a space, outside quotes, and not
    a color."""
    quote, escaped = None, False
    for at, char in enumerate(line):
        if quote:
            # In double quotes a backslash escapes the next character: "say \"hi\"".
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#" and (at == 0 or line[at - 1] in " \t[{,") and \
                not _HEX_COLOR.match(line, at):
            return line[:at]
    return line


def _yaml_plain(token):
    token = token.strip()
    if token in ("", "~", "null", "Null", "NULL"):
        return None
    if token in ("true", "True", "TRUE"):
        return True
    if token in ("false", "False", "FALSE"):
        return False
    # Only what looks like a number: float() also takes nan, inf, Infinity and 1_000, which in
    # a scene are names ("name: Infinity").
    if _YAML_INT.fullmatch(token):
        return int(token)
    if _YAML_FLOAT.fullmatch(token):
        return float(token.replace(".inf", "inf").replace(".Inf", "inf").replace(".INF", "inf")
                     .replace(".nan", "nan").replace(".NaN", "nan").replace(".NAN", "nan"))
    return token


_YAML_INT = re.compile(r"[-+]?\d+")
_YAML_FLOAT = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?|[-+]?\.(inf|Inf|INF)|\.(nan|NaN|NAN)")


def _yaml_quoted(text, at, where):
    quote = text[at]
    end = at + 1
    while True:
        if end >= len(text):
            raise SceneFileError("{:s}: a quote that does not end".format(where))
        char = text[end]
        if quote == '"' and char == "\\":
            end += 2
            continue
        if char == quote:
            if quote == "'" and text[end + 1:end + 2] == "'":
                end += 2
                continue
            break
        end += 1
    body = text[at:end + 1]
    if quote == "'":
        return body[1:-1].replace("''", "'"), end + 1
    try:
        # Escapes as in JSON (YAML has a few more: \x41, \e; they are rare in a scene).
        return json.loads(body, strict=False), end + 1
    except ValueError as ex:
        raise SceneFileError("{:s}: {:s} in {:s}".format(where, getattr(ex, "msg", str(ex)),
                                                           body[:40]))


def _yaml_flow(text, at, where, key=False):
    """A value of flow style from text[at]: (value, where it ends)."""
    while at < len(text) and text[at] == " ":
        at += 1
    if at >= len(text):
        raise SceneFileError("{:s}: a value is missing".format(where))
    char = text[at]
    if char in "\"'":
        return _yaml_quoted(text, at, where)
    if char in "[{":
        close, items, pairs = "]" if char == "[" else "}", [], {}
        at += 1
        while True:
            while at < len(text) and text[at] == " ":
                at += 1
            if at >= len(text):
                raise SceneFileError("{:s}: {:s} without {:s}".format(where, char, close))
            if text[at] == close:
                return (items if char == "[" else pairs), at + 1
            if char == "[":
                value, at = _yaml_flow(text, at, where)
                items.append(value)
            else:
                name, at = _yaml_flow(text, at, where, key=True)
                while at < len(text) and text[at] == " ":
                    at += 1
                if text[at:at + 1] != ":":
                    raise SceneFileError("{:s}: {{key: value}} needs the colon after {!r}".format(
                        where, name))
                pairs[str(name)], at = _yaml_flow(text, at + 1, where)
            while at < len(text) and text[at] == " ":
                at += 1
            if text[at:at + 1] == ",":
                at += 1
            elif text[at:at + 1] != close:
                raise SceneFileError("{:s}: expected , or {:s} at {!r}".format(
                    where, close, text[at:at + 12]))
    end = at
    stops = ",]}:" if key else ",]}"
    while end < len(text) and text[end] not in stops:
        end += 1
    # A key stays the text it is: {null: 1} has the key "null", not "None".
    return (text[at:end].strip() if key else _yaml_plain(text[at:end])), end


def _yaml_value(text, where):
    value, end = _yaml_flow(text, 0, where)
    if text[end:].strip():
        if not text.lstrip()[:1] in "[{\"'":
            return _yaml_plain(text), len(text)
        raise SceneFileError("{:s}: more after the value: {!r}".format(where, text[end:].strip()))
    return value, end


def _yaml_key(text):
    """(key, rest) of 'key: rest', or None when the text is no key."""
    if text[:1] in "[{":
        return None
    if text[:1] in "\"'":
        try:
            key, end = _yaml_quoted(text, 0, "")
        except (SceneFileError, ValueError):
            return None
        if text[end:end + 1] == ":" and text[end + 1:end + 2] in ("", " "):
            return key, text[end + 1:].strip()
        return None
    match = re.match(r"([^:#]+?)\s*:(?:\s+|$)", text)
    if not match:
        return None
    return match.group(1), text[match.end():].strip()


def parse_scene_file(text, source="scene"):
    """The data of a scene file: JSON, or the YAML described above."""
    value = _parse_scene_text(text, source)
    where = _not_finite(value)
    if where is not None:
        # 1e999, NaN, Infinity: the code that builds the scene would read inf, an unknown name.
        raise SceneFileError("{:s}: {:s} is not a finite number".format(source, where or "it"))
    return value


def _not_finite(value, where=""):
    """Where in the data a number is inf or nan ("objects[0].loc[0]"), else None."""
    if isinstance(value, float) and not math.isfinite(value):
        return where
    items = value.items() if isinstance(value, dict) else enumerate(value) \
        if isinstance(value, list) else ()
    for key, item in items:
        found = _not_finite(item, "{:s}[{:d}]".format(where, key) if isinstance(key, int)
                            else "{:s}{:s}{}".format(where, "." if where else "", key))
        if found is not None:
            return found
    return None


def _parse_scene_text(text, source):
    if text.lstrip()[:1] in "[{":
        try:
            return json.loads(text)
        except ValueError:
            pass
    lines = []
    pending = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = _yaml_uncomment(raw).rstrip()
        if pending is not None:
            # A flow value over several lines goes on until its brackets close.
            pending = (pending[0], pending[1] + " " + line.strip(), pending[2])
            if _yaml_open(pending[1]) <= 0:
                lines.append(pending)
                pending = None
            continue
        if not line.strip() or line.strip() in ("---", "..."):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if line[:indent + 1].strip() == "\t" or "\t" in line[:indent + 1]:
            raise SceneFileError("{:s} line {:d}: indent with spaces, not tabs".format(
                source, number))
        if _yaml_open(line) > 0:
            pending = (indent, line.strip(), number)
            continue
        lines.append((indent, line.strip(), number))
    if pending is not None:
        raise SceneFileError("{:s} line {:d}: a bracket that does not close".format(
            source, pending[2]))
    if not lines:
        return {}
    value, at = _yaml_block(lines, 0, source)
    if at < len(lines):
        raise SceneFileError("{:s} line {:d}: indented less than its part, or a second "
                             "document".format(source, lines[at][2]))
    return value


def _yaml_open(text):
    """How many brackets stay open at the end of text, outside quotes."""
    depth, quote, escaped = 0, None, False
    for char in text:
        if quote:
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
    return depth


def _yaml_item(text):
    return text == "-" or text.startswith("- ")


def _yaml_block(lines, at, source):
    indent = lines[at][0]
    if _yaml_item(lines[at][1]):
        return _yaml_list(lines, at, indent, source)
    return _yaml_mapping(lines, at, indent, source)


def _yaml_list(lines, at, indent, source):
    items = []
    while at < len(lines) and lines[at][0] == indent and _yaml_item(lines[at][1]):
        text, number = lines[at][1], lines[at][2]
        where = "{:s} line {:d}".format(source, number)
        rest = text[1:].strip()
        if not rest:
            if at + 1 < len(lines) and lines[at + 1][0] > indent:
                value, at = _yaml_block(lines, at + 1, source)
            else:
                value, at = None, at + 1
        elif _yaml_key(rest) is not None:
            # "- key: value": a mapping whose first line starts after the dash.
            column = indent + len(text) - len(rest)
            lines[at] = (column, rest, number)
            value, at = _yaml_mapping(lines, at, column, source)
        else:
            value, _end = _yaml_value(rest, where)
            at += 1
        items.append(value)
    return items, at


def _yaml_mapping(lines, at, indent, source):
    result = {}
    while at < len(lines) and lines[at][0] == indent:
        text, number = lines[at][1], lines[at][2]
        where = "{:s} line {:d}".format(source, number)
        if _yaml_item(text):
            raise SceneFileError("{:s}: a list item among keys".format(where))
        found = _yaml_key(text)
        if found is None:
            raise SceneFileError("{:s}: expected key: value, not {!r}".format(where, text))
        key, rest = found
        if key in result:
            raise SceneFileError("{:s}: the key {:s} a second time".format(where, key))
        at += 1
        if rest:
            result[key], _end = _yaml_value(rest, where)
        elif at < len(lines) and (lines[at][0] > indent or (
                lines[at][0] == indent and _yaml_item(lines[at][1]))):
            result[key], at = _yaml_block(lines, at, source)
        else:
            result[key] = None
    if at < len(lines) and lines[at][0] > indent:
        raise SceneFileError("{:s} line {:d}: indented more than the line before".format(
            source, lines[at][2]))
    return result, at


INIT_LAUNCHER = '''"""The tool of the agent: python3 client.py COMMAND (written by init; the code is {where})."""
import sys

if sys.version_info < (3, 8):
    sys.exit("client.py needs Python 3.8 or newer, this is Python {{:d}}.{{:d}}: run it with "
             "python3 3.8 or newer".format(*sys.version_info[:2]))
{importing}
if __name__ == "__main__":
    sys.exit(clientlib.main())
sys.modules[__name__] = clientlib
'''


GUIDES = {
    "claude": ("CLAUDE.md", os.path.join(".claude", "settings.json")),
    "gemini": ("GEMINI.md", "AGENTS.md"),
    "cursor": (os.path.join(".cursor", "rules", "blender-ai-first.mdc"), "AGENTS.md"),
    "copilot": (os.path.join(".github", "copilot-instructions.md"), "AGENTS.md"),
    "codex": ("AGENTS.md",),
}


def mcp_entry(directory):
    """The blender-ai-first server, as Claude Code and Cursor keep it in their JSON."""
    return {"command": sys.executable,
            "args": [os.path.join(HERE, "mcp_server.py")],
            "env": {"BLENDER_AI_FIRST_WORKDIR": directory}}


def write_mcp_config(path, directory, out):
    """Add the server to a client's MCP config and keep the other servers there. True when
    written; a file that cannot be read stays as it is, with one line."""
    data = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as ex:
            out("{:s} left as it is, its JSON did not read: {:s}".format(path, str(ex)),
                sys.stderr)
            return False
        if not isinstance(data, dict):
            out("{:s} left as it is: not a JSON object".format(path), sys.stderr)
            return False
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        out("{:s} left as it is: mcpServers is not an object".format(path), sys.stderr)
        return False
    servers["blender-ai-first"] = mcp_entry(directory)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2) + "\n")
    return True


def init_folder(directory, force, out, agent="claude"):
    """`init`: a folder an agent works in: client.py, the guide of its agent and, for Claude
    Code and Cursor, the MCP config. Returns the exit code."""
    if __package__:
        importing = "from {:s} import clientlib".format(__package__)
        where = "the package " + __package__
    else:
        importing = "sys.path.insert(0, {!r})\nimport clientlib".format(HERE)
        where = "in " + HERE
    directory = os.path.abspath(directory)
    files = {"client.py": INIT_LAUNCHER.format(where=where, importing=importing)}
    for name in (GUIDES if agent == "all" else (agent,)):
        for guide in GUIDES[name]:
            with open(os.path.join(HERE, guide), encoding="utf-8") as fh:
                files[guide] = fh.read()
    configs = []
    if agent in ("claude", "all"):
        configs.append(".mcp.json")
    if agent in ("cursor", "all"):
        configs.append(os.path.join(".cursor", "mcp.json"))
    if os.path.samefile(directory, HERE) if os.path.isdir(directory) else False:
        out("{:s} is the folder of the code: it has them already".format(directory), sys.stderr)
        return 1
    there = [name for name in files if os.path.exists(os.path.join(directory, name))]
    if there and not force:
        # With / on Windows too: the names as CLAUDE.md and help write them.
        out("There already: {:s}; init --force replaces them".format(
            " ".join(name.replace(os.sep, "/") for name in there)),
            sys.stderr)
        return 1
    for name, text in files.items():
        path = os.path.join(directory, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    written = list(files)
    for name in configs:
        if write_mcp_config(os.path.join(directory, name), directory, out):
            written.append(name)
    out("{:s}: {:s}. Then, in it: python3 client.py start".format(
        directory, ", ".join(written)))
    return 0


def show_help(names, out):
    """`help`: the core, or each topic or entry named. Returns the exit code, 1 when a name
    is unknown: it gets one line on stderr with what comes close."""
    ref = reference()
    if not names:
        out(ref.core())
        return 0
    code = 0
    for name in names:
        # add() as written in code, or Add.
        key = name.strip().lower()
        key = key[:-2] if key.endswith("()") else key
        if key in ref.topics:
            out(ref.topic(key))
        elif key in ref.entries:
            out(ref.entry(key))
            example = recipe_example(key)
            if example:
                out(example)
        else:
            out(ref.unknown(key), sys.stderr)
            code = 1
    return code


def trim_error(error, shift=0):
    """Cut a traceback from Blender down to the frames of the agent's code and the message."""
    files = {"<ai-first>": "your code", "<kit.py>": "kit.py", "<qc.py>": "qc.py"}
    lines = []
    keep = True
    for line in error.rstrip().split("\n"):
        if line.startswith("Traceback (most recent call last)"):
            continue
        match = re.match(r'  File "(.*?)", line (\d+)(?:, in (.*))?$', line)
        if match:
            name, number, function = match.groups()
            if name.startswith("<extensions/"):
                files[name] = name[1:-1]
            keep = name in files
            if keep:
                number = int(number) - (shift if name == "<ai-first>" else 0)
                where = "" if function in (None, "<module>") else " in " + function
                lines.append("line {:d} of {:s}{:s}".format(number, files[name], where))
        elif keep or not line.startswith("    "):
            lines.append(line)
    return "\n".join(lines)


def command_error(error):
    """What went wrong in a command other than `run`. The agent wrote none of its code, so the
    lines of that code and of kit.py would only mislead it: the message is all it gets."""
    return "\n".join(line for line in trim_error(error).split("\n")
                     if not re.match(r"line \d+ of (your code|kit\.py|qc\.py|extensions/)", line))


def blender_python(version):
    """The Python of a Blender by its version ("4.5.17 LTS"): 3.11 before 5.1."""
    numbers = tuple(int(n) for n in re.findall(r"\d+", version or "")[:2])
    return (3, 11) if len(numbers) == 2 and numbers < (5, 1) else BLENDER_PYTHON


def syntax_error(code, python=BLENDER_PYTHON):
    """One line on a mistake in the syntax of the code, and the line of the code with a caret
    when it is short. None for valid code. Checked here, so a typo costs no request to Blender.
    `python`: the version of the Python of Blender.

    Its line numbers are those of the errors that Blender finds when the code runs.
    """
    if sys.version_info < python:
        # An older Python here could reject what Blender runs. Blender finds the mistake then.
        return None
    try:
        with warnings.catch_warnings():
            # Blender would print them to its own output only, where the agent never sees them.
            warnings.simplefilter("ignore")
            compile(code, "<ai-first>", "exec")
    except SyntaxError as ex:
        where = "line {:d} of your code".format(ex.lineno) if ex.lineno else "your code"
        text = "{:s}: {:s}: {:s}".format(where, type(ex).__name__, ex.msg)
        source = (ex.text or "").rstrip()
        shown = source.lstrip()
        if shown and len(shown) <= 100 and ex.offset:
            column = max(0, ex.offset - 1 - (len(source) - len(shown)))
            text += "\n    {:s}\n    {:s}^".format(shown, " " * column)
        return text
    except ValueError:
        # A null byte, on a Python that does not call that a SyntaxError. Blender says it.
        return None
    return None


def cap(text, limit=OUTPUT_LIMIT, full=True):
    """Long output would cost the agent more than it is worth, keep the start and the end.

    `full`: the command has --full, which shows all.
    """
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 3, limit // 3
    return "{:s}\n... {:d} characters left out{:s} ...\n{:s}".format(
        text[:head].rstrip(), len(text) - head - tail, ", --full shows all" if full else "",
        text[-tail:].lstrip())


class BlenderError(RuntimeError):
    pass


class Blender:
    def __init__(self, session=None, pid=None, timeout=3600.0):
        self.timeout = timeout
        if session is None:
            self.session, self.sock = connect(pid, timeout)
        else:
            self.session = session
            self.sock = channel(session, timeout)
        self.stream = self.sock.makefile("rwb")
        self.requests = 0
        # The whole answer of the last `run`.
        self.response = {}
        # Blender's line on what became of the step before, whose client left.
        self.output_note = lambda text: sys.stderr.write(text + "\n")
        # How far a long step is, while it runs.
        self.output_progress = lambda text: (sys.stderr.write("... " + text + "\n"),
                                             sys.stderr.flush())

    def close(self):
        self.stream.close()
        self.sock.close()

    def wait(self, limit):
        """Seconds to wait for an answer when the code may run `limit` seconds.

        Never less than the code may run, plus some time for the queue.
        0 is no limit, so no end of the wait either. None: the wait this client was made with,
        so `start` and `stop` give up on a Blender that does not answer after ANSWER_TIMEOUT.
        """
        if limit == 0 or self.timeout is None:
            return None
        if limit is None:
            return self.timeout
        return max(self.timeout, limit + 60.0)

    def request(self, **request):
        request.setdefault("token", self.session["token"])
        if request.get("type") == "exec":
            # Lines on how far a long step is come before the answer.
            request.setdefault("stream", True)
        if request.get("type") == "exec" and "cwd" not in request:
            # Relative paths in the code then mean what they mean in the agent's shell.
            with contextlib.suppress(OSError):
                request["cwd"] = os.getcwd()
        self.sock.settimeout(self.wait(request.get("timeout")))
        self.requests += 1
        self.stream.write(json.dumps(request).encode("utf-8") + b"\n")
        self.stream.flush()
        while True:
            line = self.stream.readline()
            if not line:
                raise BlenderError("Blender closed the connection")
            response = json.loads(line)
            # How far a long step is, sent while it runs: shown at once, the answer follows.
            if isinstance(response, dict) and "progress" in response and "ok" not in response:
                self.output_progress(response["progress"])
                continue
            break
        if isinstance(response, dict) and response.get("note"):
            self.output_note(response["note"])
        if isinstance(response, dict) and response.get("memory"):
            self.output_note(response["memory"])
        return response

    def ping(self):
        return self.request(type="ping")

    def _kit_file(self):
        return os.path.join(session_dir(), "kit-{:d}".format(self.session["pid"]))

    def key(self):
        """Names this session in the files next to it. A process ID alone can come back."""
        return session_key(self.session)

    def load_kit(self):
        # From the cache first: the sources only when they are not there (once per version).
        code, version = blender_side(sources=False)
        response = self.request(type="exec", code=code)
        if response.get("ok") and response.get("result") is False:
            response = self.request(type="exec", code=blender_side()[0])
        if not response.get("ok"):
            raise BlenderError(response.get("error", "unknown error"))
        with open(self._kit_file(), "w", encoding="utf-8") as fh:
            fh.write(version + self.key())

    def run(self, code, kit=False, timeout=None, **options):
        """Run code in Blender. Returns the value of `result`, raises BlenderError on failure.

        With `kit` the helpers of kit.py and qc.py can be used. They are sent once per Blender
        and again when they changed, never with every request.

        Code that runs longer than `timeout` seconds is stopped (None or 0: no limit).
        `options` go into the request: step=True makes it a step of the agent that `undo` can
        take back, with atomic= and quiet= (server.py). The whole answer is `self.response`.
        """
        if kit:
            version = kit_version()
            try:
                with open(self._kit_file(), encoding="utf-8") as fh:
                    loaded = fh.read() == version + self.key()
            except OSError:
                loaded = False
            if not loaded:
                self.load_kit()
            # Blender runs the code only with these helpers loaded, else it says aif-kit-missing.
            response = self.request(type="exec", code=code, timeout=timeout, kit=version,
                                    **options)
            if not response.get("ok") and "aif-kit-missing" in response.get("error", ""):
                # Blender lost the helpers, for example because another client replaced them.
                self.load_kit()
                response = self.request(type="exec", code=code, timeout=timeout,
                                        kit=version, **options)
        else:
            response = self.request(type="exec", code=code, timeout=timeout, **options)
        self.response = response
        # Also from code that failed: what it printed before shows how far it got.
        if response.get("stdout"):
            self.output(response["stdout"])
        if response.get("stderr"):
            self.output_error(response["stderr"])
        if not response.get("ok"):
            error = response.get("error", "unknown error")
            if kit:
                error += _tried_name_help(error, code)
            raise BlenderError(error)
        return response.get("result")

    def output(self, text):
        sys.stdout.write(text)

    def output_error(self, text):
        sys.stderr.write(cap(text))


def name_help(error, code):
    """
    A line for an error of code that called a helper there is none of (``ground(size=20)``):
    the helpers `help` finds for the word. Empty when Blender already has a fix for it, or
    when the name is not called: a variable spelled wrong has its fix from Python.
    """
    match = re.search(r"NameError: name '(\w+)' is not defined", error)
    if not match or re.search(r"^fix: ", error, re.M):
        return ""
    name = match.group(1)
    if not re.search(r"(?<![\w.]){:s}\s*\(".format(re.escape(name)), code or ""):
        return ""
    found = reference().unknown(name.lower())
    if "; see " not in found:
        return ""
    return "{:s}no helper {:s}(); help: {:s}\n".format(
        "" if error.endswith("\n") else "\n", name, found.partition("; see ")[2])


def _tried_name_help(error, code):
    try:
        return name_help(error, code)
    except Exception:  # A help that can not be read takes nothing from the error.
        return ""


# -----------------------------------------------------------------------------
# What a session costs the agent

def remove_leftovers(directory):
    """Files of Blenders that are gone."""
    for name in os.listdir(directory):
        match = re.match(r"(?:usage-(\d+)\.json|kit-(\d+))$", name)
        if match and not pid_alive(int(match.group(1) or match.group(2))):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(directory, name))


class Usage:
    """Counts per Blender what the agent wrote and read, in usage-<pid>.json next to the session."""
    KEYS = ("commands", "written", "read", "pictures", "pixels", "requests")

    def __init__(self, blender):
        self.session = blender.key()
        self.path = os.path.join(session_dir(), "usage-{:d}.json".format(blender.session["pid"]))

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        if data.get("session") != self.session:
            data = {}
        return {key: int(data.get(key, 0)) for key in self.KEYS}

    # Shares of a budget (stats --budget) that are said once each when a command passes them.
    BUDGET_MARKS = (50, 80, 100)

    def raw(self):
        """The file of this session as it is, {} for none or another session's."""
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) and data.get("session") == self.session else {}

    def write(self, data):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(dict(data, session=self.session), fh)

    @staticmethod
    def tokens(data):
        """About how many tokens the counts cost: 4 characters or 28x28 pixels each."""
        return round((data["written"] + data["read"]) / 4 + data["pixels"] / 784)

    def add(self, name=None, **counts):
        """Count a command. Returns the line that says a share of the budget was passed by it,
        else None."""
        kept = self.raw()
        data = self.read()
        for key, value in counts.items():
            data[key] += value
        by = self.by_command()
        if name is not None:
            row = by.setdefault(name, [0, 0, 0, 0])
            for index, key in enumerate(("commands", "written", "read", "pixels")):
                row[index] += counts.get(key, 0)
        budget, said = int(kept.get("budget") or 0), int(kept.get("said") or 0)
        line = None
        if budget > 0:
            used = self.tokens(data)
            passed = [mark for mark in self.BUDGET_MARKS if 100 * used >= mark * budget]
            if passed and passed[-1] > said:
                said = passed[-1]
                line = ("budget: {:d}% of {:d} tokens used (about {:d}){:s}; stats --by-command "
                        "says where they went").format(
                            round(100 * used / budget), budget, used,
                            ": finish what you have, then stop" if said >= 100 else "")
        self.write(dict(data, by=by, budget=budget, said=said))
        remove_leftovers(os.path.dirname(self.path))
        return line

    def set_budget(self, tokens):
        kept = self.raw()
        data = self.read()
        used = self.tokens(data)
        said = max([m for m in self.BUDGET_MARKS if tokens and 100 * used >= m * tokens] or [0])
        self.write(dict(data, by=kept.get("by", {}), budget=max(0, tokens), said=said))

    def by_command(self):
        """{command: [times, written, read, pixels]} of this session."""
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return {}
        return data.get("by", {}) if data.get("session") == self.session else {}

    def text_by_command(self):
        rows = sorted(self.by_command().items(),
                      key=lambda item: -(item[1][1] + item[1][2] + item[1][3] / 784 * 4))
        return "\n".join("{:s} {:d}x: {:d} written, {:d} read{:s}".format(
            name, times, written, read, ", {:d} pixels".format(pixels) if pixels else "")
            for name, (times, written, read, pixels) in rows) or "nothing counted yet"

    def reset(self):
        """From zero, for a fresh measurement; a budget stays."""
        budget = int(self.raw().get("budget") or 0)
        self.write({"budget": budget} if budget else {})

    def text(self):
        data = self.read()
        budget = int(self.raw().get("budget") or 0)
        return ("{commands:d} commands, {written:d} characters written, {read:d} characters read, "
                "{pictures:d} pictures with {pixels:d} pixels (about {tokens:d} tokens at one per "
                "28x28 pixels), {requests:d} requests to Blender; about {total:d} tokens in all{"
                "budget}").format(
                    tokens=round(data["pixels"] / 784), total=self.tokens(data),
                    budget=", {:d}% of the budget of {:d}".format(
                        round(100 * self.tokens(data) / budget), budget) if budget else "",
                    **data)

    def facts(self, by_command=False):
        """The counts as a dict for stats --json: the tokens, and the budget if one is set."""
        data = self.read()
        budget = int(self.raw().get("budget") or 0)
        used = self.tokens(data)
        facts = dict(data, tokens=used, image_tokens=round(data["pixels"] / 784),
                     budget=budget or None,
                     percent=round(100 * used / budget) if budget else None)
        if by_command:
            facts["by_command"] = {
                name: {"commands": row[0], "written": row[1], "read": row[2],
                       "pixels": row[3]}
                for name, row in self.by_command().items()}
        return facts


class Output:
    """Prints and counts what the agent gets to read.

    `full`: None for a command without --full, else whether it was given.
    """

    def __init__(self, full=None):
        self.full = full
        self.read = 0
        self.pictures = 0
        self.pixels = 0

    def __call__(self, text, stream=None):
        # Errors are cut like other output: a huge trace or message must not flood the agent.
        if stream is not None and not self.full:
            text = cap(text, full=self.full is not None)
        if text and not text.endswith("\n"):
            text += "\n"
        self.read += len(text)
        (stream or sys.stdout).write(text)

    def picture(self, path, size):
        self.pictures += 1
        self.pixels += size[0] * size[1]
        self("{:s} {:d}x{:d}".format(path, *size))


def state_line(state):
    return json.dumps(state, separators=(",", ":"))


def json_line(value):
    """One line of JSON for an agent: compact and ASCII (a Windows console takes it too), no
    NaN that its parser would refuse."""
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def check_json(found):
    """check --json: the findings, errors first, and ok only without E (like the exit code)."""
    findings = sorted(found, key=lambda finding: finding[0])
    errors = sum(1 for level, _code, _text in findings if level == "E")
    return {"ok": not errors, "errors": errors,
            "warnings": sum(1 for level, _code, _text in findings if level == "W"),
            "problems": [{"level": level, "code": code, "text": text}
                         for level, code, text in findings]}


# -----------------------------------------------------------------------------
# Starting and ending Blender

def install_patterns(system=sys.platform, environ=os.environ, home="~"):
    """Where the installers of Blender put it, as glob patterns: for a Blender that is not on
    the PATH, as on Windows and macOS it seldom is."""
    home = os.path.expanduser(home)
    if system == "darwin":
        return ["/Applications/Blender*.app/Contents/MacOS/Blender",
                os.path.join(home, "Applications", "Blender*.app", "Contents", "MacOS", "Blender")]
    if system.startswith("win"):
        roots = [environ.get(n) for n in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        return [os.path.join(root, "Blender Foundation", "Blender*", "blender.exe")
                for root in roots if root]
    return ["/opt/blender*/blender", os.path.join(home, "blender*", "blender"),
            "/snap/blender/current/blender"]


def blender_version(path):
    """Numbers of the version in the folder names of an installed Blender, for sorting."""
    numbers = []
    for part in re.split(r"[\\/]", path):
        if part.lower().startswith("blender"):
            numbers += [int(n) for n in re.findall(r"(?<![a-z0-9])\d+", part.lower())]
    return numbers


def installed_blenders(patterns):
    """The Blenders found at the patterns, newest first."""
    import glob
    found = {path for pattern in patterns for path in glob.glob(pattern)
             if os.path.isfile(path) and os.access(path, os.X_OK)}
    return sorted(found, key=lambda path: (blender_version(path), path), reverse=True)


def find_blender(given=None):
    """(path of the Blender to start, None), or (None, one line that says what to do)."""
    import shutil
    given = given or os.environ.get("BLENDER_AI_FIRST_BLENDER")
    path = shutil.which(os.path.expanduser(given or "blender"))
    if path:
        return os.path.abspath(path), None
    if not given:
        # Not on the PATH: where its installer puts it.
        for path in installed_blenders(install_patterns()):
            return os.path.abspath(path), None
        python = module_python()
        if python:
            return python, None
    return None, "No Blender {:s}. Give its path: python3 client.py start --blender PATH".format(
        "at " + given if given else "on the PATH")


def module_python():
    """This Python if it has the bpy module (pip install blender-ai-first[bpy]), else None."""
    import importlib.util
    if importlib.util.find_spec("bpy") is not None and \
            os.path.basename(sys.executable).lower().startswith("python"):
        return sys.executable
    return None


def headless_command(blender):
    if os.path.basename(blender).lower().startswith("python"):
        # A Python with the bpy module from PyPI.
        return [blender, MODULE]
    return [blender, "-b", "--factory-startup", "--python", MODULE]


def _open_output(path):
    """The file Blender writes its output to. On Windows opened so that it can be renamed and
    removed while Blender has it open (FILE_SHARE_DELETE), as on Linux and macOS."""
    if os.name != "nt":
        return open(path, "wb")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                         wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                         wintypes.HANDLE]
        # GENERIC_WRITE; share read, write and delete; CREATE_ALWAYS; FILE_ATTRIBUTE_NORMAL.
        handle = kernel32.CreateFileW(path, 0x40000000, 0x7, None, 2, 0x80, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise ctypes.WinError(ctypes.get_last_error())
        return os.fdopen(msvcrt.open_osfhandle(handle, os.O_WRONLY), "wb")
    except (OSError, AttributeError):
        return open(path, "wb")


# Background jobs (render --detach, simulate --detach) run at a lower priority than the Blender
# the agent works with: while a render takes every core, look and run stay quick (a look took
# 2.6x as long beside a render at the same priority, 4 cores), and the job loses nothing while
# the agent waits. BLENDER_AI_FIRST_JOB_PRIORITY=normal: the same priority.
JOB_NICE = 10


def _lower_priority():
    with contextlib.suppress(OSError):
        os.nice(JOB_NICE)
    # Linux with autogroups: a new session is a group of its own, and the kernel shares the CPU
    # between groups first; a nice inside the group changes nothing against the agent's Blender.
    # Without root the kernel takes one such change in 100 ms on the whole machine, else EAGAIN
    # (jobs started together): try again, for a second at most.
    for _attempt in range(50):
        try:
            with open("/proc/self/autogroup", "w") as fh:
                fh.write(str(JOB_NICE))
            return
        except BlockingIOError:
            time.sleep(0.02)
        except OSError:
            return


def job_priority():
    """Keyword arguments for launch(): the priority of a background job."""
    if os.environ.get("BLENDER_AI_FIRST_JOB_PRIORITY", "low").lower() == "normal":
        return {}
    return dict(low=True)


def launch(command, directory, environ=None, low=False):
    """Start Blender so that it outlives this client. Returns (process, file of its output).
    `environ`: its environment, None for that of this client. `low`: at a lower priority (its
    children too)."""
    import subprocess
    os.makedirs(directory, mode=0o700, exist_ok=True)
    # Named after the process ID of Blender once that is known.
    output = os.path.join(directory, "blender-start-{:d}.out".format(os.getpid()))
    if os.name == "nt":
        detach = dict(creationflags=subprocess.DETACHED_PROCESS |
                      subprocess.CREATE_NEW_PROCESS_GROUP |
                      (subprocess.BELOW_NORMAL_PRIORITY_CLASS if low else 0))
    else:
        detach = dict(start_new_session=True)
        if low:
            # In the child before Blender starts: the threads it starts later inherit it.
            detach["preexec_fn"] = _lower_priority
    try:
        with _open_output(output) as fh:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=fh,
                                       stderr=subprocess.STDOUT, env=environ, **detach)
    except OSError:
        os.remove(output)
        raise
    path = os.path.join(directory, "blender-{:d}.out".format(process.pid))
    try:
        os.replace(output, path)
    except OSError:
        # Windows does not rename a file that another process has open.
        path = output
    return process, path


def wait_answer(process, timeout=START_TIMEOUT):
    """State of the Blender just started, once it answers. None if it ended or took too long."""
    session = os.path.join(session_dir(), "session-{:d}.json".format(process.pid))
    end = time.monotonic() + timeout
    while process.poll() is None and time.monotonic() < end:
        if os.path.exists(session):
            try:
                blender = Blender(pid=process.pid, timeout=10.0)
                try:
                    return blender.ping()["result"]
                finally:
                    blender.close()
            except (RuntimeError, OSError, ValueError, KeyError):
                pass
        # Short: start answers that much sooner, on average half of it (a look costs ~10 us).
        time.sleep(0.01)
    return None


def last_lines(path, count=10):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = [line.rstrip()[:200] for line in fh if line.strip()]
    except OSError:
        return "(no output)"
    return "\n".join(lines[-count:]) or "(no output)"


def crash_report():
    """One line on the newest Blender that crashed since the last start, None if none did.

    A Blender that crashed (or was killed) leaves its output behind, `stop` removes it. Called
    before a Blender starts, which could get the process ID of that one. The output is renamed,
    so the next start does not tell it again. Only the newest is kept.
    """
    directory = session_dir()
    crashed = []
    for name in os.listdir(directory) if os.path.isdir(directory) else []:
        match = re.match(r"blender-(\d+)\.out$", name)
        if match and not pid_alive(int(match.group(1))):
            path = os.path.join(directory, name)
            with contextlib.suppress(OSError):
                crashed.append((os.path.getmtime(path), int(match.group(1)), path))
    if not crashed:
        return None
    crashed.sort()
    for name in os.listdir(directory):
        if re.match(r"crash-\d+\.out$", name):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(directory, name))
    for _time, _pid, path in crashed[:-1]:
        with contextlib.suppress(OSError):
            os.remove(path)
    _time, pid, path = crashed[-1]
    kept = os.path.join(directory, "crash-{:d}.out".format(pid))
    try:
        os.replace(path, kept)
    except OSError:
        kept = path
    names = list(old_checkpoints(""))
    # Its last words were about the GPU: it may have none that can render.
    gpu = re.search(r"EGL|OpenGL|Vulkan|GPU|GLX", last_lines(kept, 3))
    return "The last Blender crashed. {:s}Its output: {:s}{:s}".format(
        "Checkpoints to restore: {:s}. ".format(" ".join(names)) if names else "", kept,
        "; it ends with GPU errors: python3 client.py doctor" if gpu else "")


def start_blender(args, out):
    """Start a headless Blender, unless one answers already. Prints its state."""
    try:
        blender = Blender(pid=args.pid, timeout=ANSWER_TIMEOUT)
    except RuntimeError:
        blender = None
    if blender is not None:
        blender.output_note = lambda text: out(text, sys.stderr)
        try:
            out(state_line(blender.ping()["result"]))
            return 0
        except socket.timeout:
            out("Blender {:d} runs but does not answer. End it: python3 client.py stop".format(
                blender.session["pid"]), sys.stderr)
            return 1
        except (BlenderError, OSError, ValueError, KeyError):
            # Another program listens on the port of a Blender that is gone.
            pass
        finally:
            blender.close()

    path, hint = find_blender(args.blender)
    if path is None:
        out(hint, sys.stderr)
        return 1
    crash = crash_report()
    if crash:
        out(crash, sys.stderr)
    with contextlib.suppress(OSError):
        remove_old_jobs(session_dir())
    state = bring_up(path, args.no_gpu, out, args.sandbox)
    if state is None:
        return 1
    out(state_line(state))
    if args.watch:
        watcher(state["pid"])
    return 0


def egl_missing():
    """Linux without a loadable libEGL, through which Blender draws: its first picture ends it
    (gpu.init aborts). The server skips its warm-up there (`_egl_loadable`)."""
    if not sys.platform.startswith("linux"):
        return False
    import ctypes

    for name in ("libEGL.so.1", "libEGL.so"):
        try:
            ctypes.CDLL(name)
            return False
        except OSError:
            pass
    return True


def bring_up(path, no_gpu, out, sandbox=False):
    """Start the Blender at `path` and wait until it answers. Returns its state; None when it
    did not come up, said in lines on stderr."""
    environ = dict(os.environ)
    environ.pop("BLENDER_AI_FIRST_SANDBOX", None)
    if sandbox:
        environ["BLENDER_AI_FIRST_SANDBOX"] = "1"
    why = "start --no-gpu" if no_gpu else gpu_remembered(path)
    if why:
        environ["BLENDER_AI_FIRST_GPU"] = "off"
        if not no_gpu:
            out("no GPU drawing ({:s}, doctor --fix found it): Cycles on the CPU renders in place "
                "of EEVEE and Workbench".format(why), sys.stderr)
    elif egl_missing():
        out("no libEGL here: look, visible and renders of EEVEE and Workbench may end Blender; "
            "install libegl1 or start --no-gpu", sys.stderr)
    for attempt in range(2):
        try:
            process, output = launch(headless_command(path), session_dir(), environ)
        except OSError as ex:
            out("{:s} could not be started: {:s}".format(path, ex.strerror or str(ex)),
                sys.stderr)
            return None
        state = wait_answer(process)
        if state is not None:
            return state
        # Windows on ARM, now and then: the bpy module does not load, the next time it does.
        if attempt or process.poll() is None or "DLL load failed" not in last_lines(output):
            break
    if process.poll() is None:
        # Of no use to the agent, and the next start would add one more.
        process.kill()
        process.wait()
        text = "Blender did not answer within {:.0f} s".format(START_TIMEOUT)
    else:
        text = "Blender ended while starting, exit code {:d}".format(process.returncode)
    out("{:s}. Its last output:\n{:s}".format(text, last_lines(output)), sys.stderr)
    return None


def wait_gone(pid, timeout):
    end = time.monotonic() + timeout
    while pid_alive(pid):
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def runs_channel(pid):
    """Checked before a process is ended by force, its ID may have gone to another program.

    Every Blender that start() brings up has the channel module on its command line.
    """
    import subprocess
    if os.name == "nt":
        # A ps there (Git's, MSYS) knows other process IDs: Windows itself is asked. Without
        # the command line, the program it runs has to do.
        command = _process_command_windows(pid)
        if command is not None:
            return os.path.basename(MODULE) in command
        image = _process_image_windows(pid)
        return image is None or os.path.basename(image).lower().startswith(("python", "blender"))
    try:
        with open("/proc/{:d}/cmdline".format(pid), "rb") as fh:
            command = fh.read().decode("utf-8", "replace")
    except OSError:
        try:
            command = subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                                     capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return False
    return os.path.basename(MODULE) in command


def _process_command_windows(pid):
    """The command line of a process on Windows 8.1 and newer, None if it can not be read."""
    import ctypes
    from ctypes import wintypes

    class Text(ctypes.Structure):  # UNICODE_STRING
        _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort),
                    ("Buffer", ctypes.c_void_p)]

    try:
        kernel32, ntdll = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
        kernel32.OpenProcess.restype = wintypes.HANDLE
        ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                    ctypes.c_void_p, wintypes.ULONG,
                                                    ctypes.POINTER(wintypes.ULONG)]
        ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    except (OSError, AttributeError):
        return None
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = wintypes.ULONG(0)
        # ProcessCommandLineInformation (60): first the size, then the text.
        ntdll.NtQueryInformationProcess(handle, 60, None, 0, ctypes.byref(size))
        if not size.value:
            return None
        buffer = ctypes.create_string_buffer(size.value)
        if ntdll.NtQueryInformationProcess(handle, 60, buffer, size, ctypes.byref(size)) != 0:
            return None
        text = Text.from_buffer(buffer)
        return ctypes.wstring_at(text.Buffer, text.Length // 2) if text.Buffer else ""
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


def _process_image_windows(pid):
    """The path of the program of a process on Windows, None if it can not be read."""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, buffer,
                                                   ctypes.byref(size)):
            return None
        return buffer.value
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


def end_process(pid):
    """For a Blender stuck in code that does not return. True once the process is gone."""
    # SIGTERM still lets a headless Blender remove its session file, SIGKILL is for one that
    # is stuck in C code. On Windows both end the process at once.
    for number in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        with contextlib.suppress(OSError):
            os.kill(pid, number)
        if wait_gone(pid, 5.0):
            return True
    return False


def forget(pid, key, checkpoints=True):
    """Remove the files of a Blender that was ended on purpose.

    Not those of one that crashed: its checkpoints are the only copy of the work then, and its
    output says what happened. Nor the checkpoints of one that was ended by force (`checkpoints`
    False), for the same reason.
    """
    import shutil
    directory = session_dir()
    # Its kit and usage files too: remove_leftovers takes only those of processes that are gone,
    # and a Blender that was just told to stop may still be ending (test_e2e saw kit-PID left).
    for name in ("session-{:d}.json", "blender-{:d}.out", "kit-{:d}", "usage-{:d}.json"):
        with contextlib.suppress(OSError):
            os.remove(os.path.join(directory, name.format(pid)))
    if checkpoints:
        shutil.rmtree(os.path.join(directory, "checkpoints-" + key), ignore_errors=True)
    remove_leftovers(directory)
    remove_old_jobs(directory)


def remove_old_jobs(directory):
    """The job folders of Blenders that are gone, once no job in them runs: their scripts, output
    and the copies of the scene the jobs load (one .blend each, left behind by a job that was
    killed). Nothing reads them after their Blender, they piled up session after session."""
    import shutil
    live = {"jobs-" + session_key(session) for session in sessions(named=False)}
    for name in os.listdir(directory) if os.path.isdir(directory) else []:
        folder = os.path.join(directory, name)
        if not name.startswith("jobs-") or name in live:
            continue
        running = False
        with contextlib.suppress(OSError):
            for entry in os.listdir(folder):
                if entry.endswith(".pid"):
                    with contextlib.suppress(OSError, ValueError):
                        with open(os.path.join(folder, entry), encoding="utf-8") as fh:
                            running = running or pid_alive(int(fh.read().strip()))
        if not running:
            shutil.rmtree(folder, ignore_errors=True)


# -----------------------------------------------------------------------------
# restart and the watchdog of start --watch

# Seconds between two looks of the watchdog.
WATCH_EVERY = 15.0
# Seconds a step may run past its time limit before it counts as stuck: the limit stops Python
# code, a long C call (a render, a bake) runs on to its end.
WATCH_GRACE = 120.0
# A step without a time limit (render, --timeout 0), or a Blender that does not answer whether
# a step runs (4.x while one runs): stuck after so many seconds.
WATCH_STUCK = 1800.0
# The line the watchdog leaves for the agent's next command.
WATCH_NOTE = "watch-note.txt"
# The process ID of the watchdog of a Blender, in the session directory.
WATCHER = "watch-{:d}.pid"
# The process ID of the watchdog while it restarts a Blender: commands wait meanwhile.
RESTARTING = "restarting.pid"
# Seconds a command waits for that at most: starting Blender and loading the checkpoint.
RESTART_WAIT = 60.0


def _setting(name, default):
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def newest_checkpoint(key):
    """(name, path) of the newest checkpoint of a session, (None, None) when it has none."""
    directory = os.path.join(session_dir(), "checkpoints-" + key)
    names = checkpoint_names(directory)
    if not names:
        return None, None
    return names[-1], os.path.join(directory, names[-1] + ".blend")


def restart(session, why, out):
    """End the Blender of `session` (if it still runs), start one like it and restore its
    newest checkpoint. Returns the line that says so, None when no Blender came up."""
    pid, key = session["pid"], session_key(session)
    if pid_alive(pid):
        try:
            blender = Blender(session=session, timeout=5.0)
            blender.output_note = lambda text: None
            blender.request(type="quit")
            blender.close()
        except (BlenderError, OSError, ValueError):
            pass
        if not wait_gone(pid, 10.0) and runs_channel(pid):
            end_process(pid)
            wait_gone(pid, 10.0)
    # Its checkpoints stay: they are what the new one restores.
    forget(pid, key, checkpoints=False)
    for name in ("crash-{:d}.out".format(pid),):
        with contextlib.suppress(OSError):
            os.remove(os.path.join(session_dir(), name))
    if session.get("name"):
        os.environ["BLENDER_AI_FIRST_NAME"] = session["name"]
    state = bring_up(session["executable"], session.get("gpu") == "off", out,
                     session.get("sandbox", False))
    if state is None:
        return None
    restored = ", nothing to restore: no checkpoint"
    blender = Blender(pid=state["pid"], timeout=ANSWER_TIMEOUT)
    # The new one carries on the work: its checkpoints are those of the old one (restore NAME).
    with contextlib.suppress(OSError):
        if not os.path.exists(os.path.join(session_dir(), "checkpoints-" + blender.key())):
            os.replace(os.path.join(session_dir(), "checkpoints-" + key),
                       os.path.join(session_dir(), "checkpoints-" + blender.key()))
    name, path = newest_checkpoint(blender.key())
    if not path:
        blender.close()
    else:
        try:
            blender.run(RESTORE + "_aif_restore(globals(), {!r}, {!r})\n"
                        "del _aif_paths, _aif_restore\n".format(name, path))
            restored = ", checkpoint {:s} of {:s} restored".format(
                name, time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(path))))
            history_to(blender.key(), name)
        except BlenderError as ex:
            restored = ", checkpoint {:s} not restored: {!s}".format(name, ex)
        finally:
            blender.close()
    return "restarted ({:s}): Blender {:d} ended, Blender {:d} runs{:s}; your variables are " \
        "gone".format(why, pid, state["pid"], restored)


def restart_blender(args, out):
    """`restart`: a fresh Blender with the scene of the newest checkpoint."""
    found = sessions(args.pid)
    if not found:
        out("No AI-first Blender running: start, then restore old:NAME", sys.stderr)
        return 1
    # Its watchdog would take the end of the old one for a crash: the new one gets its own.
    watched = unwatch(found[0]["pid"])
    line = restart(found[0], "asked", out)
    if line is None:
        return 1
    if watched:
        watcher(int(re.search(r"Blender (\d+) runs", line).group(1)))
    out(line)
    return 0


def watcher_of(pid):
    """The process ID of the watchdog of the Blender `pid`, None when it has none."""
    try:
        with open(os.path.join(session_dir(), WATCHER.format(pid)), encoding="utf-8") as fh:
            found = int(fh.read().strip())
    except (OSError, ValueError):
        return None
    if not pid_alive(found):
        return None
    try:
        # Not another program that got the process ID of a watchdog that is gone.
        with open("/proc/{:d}/cmdline".format(found), "rb") as fh:
            if b"watch_loop" not in fh.read():
                return None
    except OSError:
        pass
    return found


def unwatch(pid):
    """End the watchdog of the Blender `pid` (before it is stopped or restarted on purpose).
    True when it had one."""
    found = watcher_of(pid)
    with contextlib.suppress(OSError):
        os.remove(os.path.join(session_dir(), WATCHER.format(pid)))
    if found is None:
        return False
    with contextlib.suppress(OSError):
        os.kill(found, signal.SIGTERM)
    wait_gone(found, 5.0)
    return True


def watcher(pid):
    """Start the watchdog of the Blender `pid`: a process of its own that outlives the client
    (watch_loop)."""
    import subprocess
    if __package__:
        importing = "from {:s} import clientlib".format(__package__)
    else:
        importing = "sys.path.insert(0, {!r}); import clientlib".format(HERE)
    code = "import sys; {:s}; sys.exit(clientlib.watch_loop({:d}))".format(importing, pid)
    if os.name == "nt":
        detach = dict(creationflags=subprocess.DETACHED_PROCESS |
                      subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        detach = dict(start_new_session=True)
    subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **detach)


def watch_loop(pid):
    """Watch the Blender `pid` until it is stopped: one that crashed, or is stuck in a step
    past its time limit, is restarted with its newest checkpoint. Its line waits in WATCH_NOTE
    for the agent's next command."""
    every = _setting("BLENDER_AI_FIRST_WATCH_EVERY", WATCH_EVERY)
    grace = _setting("BLENDER_AI_FIRST_WATCH_GRACE", WATCH_GRACE)
    stuck = _setting("BLENDER_AI_FIRST_WATCH_STUCK", WATCH_STUCK)
    directory = session_dir()

    def load(pid):
        try:
            with open(os.path.join(directory, "session-{:d}.json".format(pid)),
                      encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    session = load(pid)
    silent = None
    with open(os.path.join(directory, WATCHER.format(pid)), "w", encoding="utf-8") as fh:
        fh.write(str(os.getpid()))
    try:
        while session is not None:
            time.sleep(every)
            why = None
            if not pid_alive(pid):
                # stop removes its output; a crash leaves it (crash-PID.out once start saw it).
                if not any(os.path.exists(os.path.join(directory, name.format(pid)))
                           for name in ("blender-{:d}.out", "crash-{:d}.out")):
                    return 0
                why = "it crashed"
            else:
                try:
                    blender = Blender(session=session, timeout=5.0)
                    try:
                        state = blender.request(type="alive").get("result") or {}
                    finally:
                        blender.close()
                    silent = None
                except (OSError, ValueError, BlenderError):
                    state = {}
                    silent = silent or time.monotonic()
                busy, limit = state.get("busy"), state.get("limit")
                if busy is not None and (busy > limit + grace if limit else busy > stuck):
                    why = "stuck {:.0f} s in a step".format(busy)
                elif silent is not None and time.monotonic() - silent > stuck:
                    why = "no answer for {:.0f} s".format(time.monotonic() - silent)
            if why is None:
                continue
            # A command meanwhile would find the new Blender before its scene is back.
            marker = os.path.join(directory, RESTARTING)
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write(str(os.getpid()))
            try:
                line = restart(session, why, lambda text, stream=None: None)
                with open(os.path.join(directory, WATCH_NOTE), "a", encoding="utf-8") as fh:
                    fh.write("the watchdog " + (line or "found Blender {:d} {:s} and could not "
                                                "start another".format(pid, why)) + "\n")
            finally:
                with contextlib.suppress(OSError):
                    os.remove(marker)
            if line is None:
                return 1
            old, pid = pid, int(re.search(r"Blender (\d+) runs", line).group(1))
            with contextlib.suppress(OSError):
                os.replace(os.path.join(directory, WATCHER.format(old)),
                           os.path.join(directory, WATCHER.format(pid)))
            session, silent = load(pid), None
        return 0
    finally:
        path = os.path.join(directory, WATCHER.format(pid))
        try:
            with open(path, encoding="utf-8") as fh:
                ours = fh.read().strip() == str(os.getpid())
        except OSError:
            ours = False
        if ours:
            with contextlib.suppress(OSError):
                os.remove(path)


def restart_wait(seconds=RESTART_WAIT):
    """While the watchdog restarts a Blender: wait until its scene is back and its note written,
    `seconds` at most. A marker whose watchdog is gone is removed."""
    path = os.path.join(session_dir(), RESTARTING)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with open(path, encoding="utf-8") as fh:
                pid = int(fh.read().strip())
        except (OSError, ValueError):
            return
        if not pid_alive(pid):
            with contextlib.suppress(OSError):
                os.remove(path)
            return
        time.sleep(0.1)


def watch_note():
    """What the watchdog did since the last command, once; "" when nothing."""
    path = os.path.join(session_dir(), WATCH_NOTE)
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read().strip()
        os.remove(path)
    except OSError:
        return ""
    return text


def stop_blender(args, out):
    """Quit Blender and wait until its process is gone. Prints nothing when that worked."""
    end = time.monotonic() + ANSWER_TIMEOUT
    try:
        blender = Blender(pid=args.pid, timeout=ANSWER_TIMEOUT)
    except RuntimeError:
        out("No AI-first Blender running")
        return 0
    pid, key = blender.session["pid"], blender.key()
    # Its watchdog would take the end for a crash.
    unwatch(pid)
    # On the step before, which ends with Blender anyway.
    blender.output_note = lambda text: None
    try:
        answer = blender.request(type="quit")
    except (BlenderError, OSError, ValueError):
        # Gone before the answer was read, or stuck in code that does not return.
        answer = {"ok": True}
    blender.close()
    if not answer.get("ok"):
        # Another program has the process ID and the port of a Blender that is gone.
        out("Blender {:d} refused to quit: {:s}".format(pid, answer.get("error", "")),
            sys.stderr)
        return 1
    if not wait_gone(pid, end - time.monotonic()):
        if not (runs_channel(pid) and end_process(pid)):
            out("Blender {:d} did not quit within {:.0f} s".format(pid, ANSWER_TIMEOUT),
                sys.stderr)
            return 1
        # Its scene is gone: the checkpoints stay, restore finds them in the next Blender.
        kept = checkpoint_names(os.path.join(session_dir(), "checkpoints-" + key))
        out("Blender {:d} did not quit within {:.0f} s and was ended{:s}".format(
            pid, ANSWER_TIMEOUT, ". Its checkpoints stay: " + " ".join(kept) if kept else ""))
        forget(pid, key, checkpoints=False)
        return 0
    forget(pid, key)
    return 0


# -----------------------------------------------------------------------------
# Checkpoints

# Opening a checkpoint replaces all data in Blender, so what the variables of the agent point to
# (`ball = add(...)`) is gone. They are pointed to the data of the same path in the checkpoint,
# `bpy.data.objects['Ball']`: the path they have now or, for data removed since the checkpoint,
# the one they had then. The helpers and all other variables stay as they are.
PATHS = '''\
def _aif_paths(namespace):
    """Where variables point to: bpy.data.objects['Ball'], "" for data that was removed; a
    list of them for a list or tuple. The channel's _safe_paths takes no path of data inside an
    ID that is gone: that would read freed memory and end Blender."""
    safe = globals().get("_aif", {}).get("_safe_paths")
    if safe is None:
        # No kit loaded yet: the IDs alone.
        def text(value):
            if not isinstance(value, bpy.types.ID):
                return None
            try:
                return repr(value)
            except ReferenceError:
                return ""
        found = {}
        for name, value in namespace.items():
            if type(value) in (list, tuple):
                found[name] = [text(item) for item in value]
            elif isinstance(value, (bpy.types.bpy_struct, bpy.types.bpy_prop_collection)):
                found[name] = text(value)
    else:
        found = safe(namespace)
    def where(text):
        if text is None or text == "" or text.startswith("bpy.data."):
            return text
        return "" if text.endswith(" invalid>") else None
    paths = {}
    for name, text in found.items():
        if isinstance(text, list):
            items = [where(item) for item in text]
            if any(item is not None for item in items):
                paths[name] = items
        elif where(text) is not None:
            paths[name] = where(text)
    return paths
'''


RESTORE = PATHS + '''\
def _aif_restore(namespace, name, path):
    before = namespace.get("_aif_points", {}).get(name, {})
    now = _aif_paths(namespace)
    bpy.ops.wm.open_mainfile(filepath=path)
    def again(text, old, value):
        text = text or (old if text == "" else None)
        try:
            return eval(text, {"bpy": bpy}) if text else value
        except Exception:
            return value
    for var, text in now.items():
        value, old = namespace[var], before.get(var)
        if isinstance(text, list):
            old = old if isinstance(old, list) else []
            items = [again(text[i], old[i] if i < len(old) else None, item)
                     for i, item in enumerate(value)]
            if type(value) is list:
                value[:] = items
            else:
                namespace[var] = tuple(items)
        else:
            namespace[var] = again(text, old if isinstance(old, str) else None, value)
'''


def checkpoint_names(directory):
    """Names of the checkpoints, oldest first."""
    try:
        files = [name for name in os.listdir(directory) if name.endswith(".blend")]
    except OSError:
        return []
    files.sort(key=lambda name: os.path.getmtime(os.path.join(directory, name)))
    return [name[:-len(".blend")] for name in files]


def old_checkpoints(key):
    """{name: path} of the checkpoints of Blenders that are gone, oldest first; of a name the
    newest. A Blender that crashed, or was ended by force, leaves them: the only copy of its work.

    `key`: of the session that asks, its own checkpoints are not old.
    """
    directory = session_dir()
    live = {"checkpoints-" + session_key(session) for session in sessions(named=False)}
    live.add("checkpoints-" + key)
    found = []
    for folder in os.listdir(directory) if os.path.isdir(directory) else []:
        if not folder.startswith("checkpoints-") or folder in live:
            continue
        with contextlib.suppress(OSError):
            for name in os.listdir(os.path.join(directory, folder)):
                path = os.path.join(directory, folder, name)
                if name.endswith(".blend"):
                    found.append((os.path.getmtime(path), name[:-len(".blend")], path))
    paths = {}
    for _time, name, path in sorted(found):
        paths.pop(name, None)
        paths[name] = path
    return paths


def prune_checkpoints(key):
    """Delete the checkpoints of the Blenders that are gone (every copy of a name, not only the
    newest old_checkpoints lists) and their folders. Returns the line for the agent."""
    directory = session_dir()
    live = {"checkpoints-" + session_key(session) for session in sessions(named=False)}
    live.add("checkpoints-" + key)
    count = size = 0
    for folder in os.listdir(directory) if os.path.isdir(directory) else []:
        if not folder.startswith("checkpoints-") or folder in live:
            continue
        where = os.path.join(directory, folder)
        with contextlib.suppress(OSError):
            for name in os.listdir(where):
                path = os.path.join(where, name)
                if name.endswith(".blend"):
                    with contextlib.suppress(OSError):
                        size += os.path.getsize(path)
                        os.remove(path)
                        count += 1
            # Gone with its last file; what else it holds is kept, so is the folder then.
            with contextlib.suppress(OSError):
                os.rmdir(where)
    if not count:
        return "no old checkpoints"
    return "{:d} old checkpoint{:s} deleted, {:.1f} MB freed".format(
        count, "" if count == 1 else "s", size / 1e6)


def checkpoint(args, blender, out):
    """checkpoint NAME, restore NAME, or the names of the checkpoints. Returns the exit code.

    Those of a Blender that is gone are listed as old:NAME. restore NAME takes one of them when
    this Blender has no NAME, so the work survives a crash.
    """
    directory = os.path.join(session_dir(), "checkpoints-" + blender.key())
    names = checkpoint_names(directory)
    old = old_checkpoints(blender.key())
    listed = names + ["old:" + name for name in old]
    if getattr(args, "prune", False):
        if args.name is not None:
            out("checkpoint --prune takes no NAME", sys.stderr)
            return 1
        out(prune_checkpoints(blender.key()))
        return 0
    if args.name is None:
        out(" ".join(listed) or "no checkpoints")
        return 0
    path = os.path.join(directory, args.name + ".blend")
    if args.command == "restore":
        if args.name not in names:
            path = old.get(args.name[len("old:"):] if args.name.startswith("old:") else args.name)
        if path is None:
            out("No checkpoint {:s}, there are{:s}".format(
                args.name, ": " + " ".join(listed) if listed else " none"), sys.stderr)
            return 1
        blender.run(RESTORE + "_aif_restore(globals(), {!r}, {!r})\n"
                    "del _aif_paths, _aif_restore\n".format(args.name, path))
        if args.name in names:
            history_to(blender.key(), args.name)
        return 0
    if not CHECKPOINT_NAME.fullmatch(args.name):
        out("A checkpoint name has only A-Z a-z 0-9 _ -", sys.stderr)
        return 1
    save_checkpoint(blender, args.name)
    return 0


def scene_diff(blender, out, name):
    """scene --diff NAME: the scene against checkpoint NAME's numbers. Returns the exit code."""
    if os.path.isfile(name) and not re.match(r"^[\w.-]+$", name) or \
            name.endswith((".txt", ".jsonl")) and os.path.isfile(name):
        # A file of scene --text, from git (git show HEAD:scene.txt > old.txt) or kept.
        out(blender.run("result = _aif['aif_scene_diff']({!r}, {!r}, is_file=True)".format(
            os.path.abspath(name), name), kit=True))
        return 0
    directory = os.path.join(session_dir(), "checkpoints-" + blender.key())
    path = os.path.join(directory, name + ".json")
    if not os.path.isfile(path):
        names = checkpoint_names(directory)
        if name in names:
            out("checkpoint {:s} has no numbers to compare (an older version made it): "
                "restore {:s}, then checkpoint {:s} again".format(name, name, name), sys.stderr)
        else:
            out("No checkpoint {:s}, there are{:s}".format(
                name, ": " + " ".join(names) if names else " none"), sys.stderr)
        return 1
    out(blender.run("result = _aif['aif_scene_diff']({!r}, {!r})".format(path, name), kit=True))
    return 0


def save_checkpoint(blender, name):
    """Keep the scene as checkpoint `name` of this Blender (a copy: its open file stays)."""
    directory = os.path.join(session_dir(), "checkpoints-" + blender.key())
    path = os.path.join(directory, name + ".blend")
    os.makedirs(directory, mode=0o700, exist_ok=True)
    # In the same request: its numbers, for scene --diff NAME, never a reason to fail.
    numbers = os.path.join(directory, name + ".json")
    blender.run(PATHS + "bpy.ops.wm.save_as_mainfile(filepath={!r}, copy=True)\n"
                "_aif_points = globals().get('_aif_points', {{}})\n"
                "_aif_points[{!r}] = _aif_paths(globals())\n"
                "del _aif_paths\n"
                "try:\n"
                "    _aif['aif_scene_print_save']({!r})\n"
                "except Exception:\n"
                "    import os as _aif_os\n"
                "    if _aif_os.path.exists({!r}):\n"
                "        _aif_os.remove({!r})\n"
                "    del _aif_os\n".format(path, name, numbers, numbers, numbers))
    # Blender keeps a file it replaces as NAME.blend1, a checkpoint needs no history.
    with contextlib.suppress(OSError):
        os.remove(path + "1")
    # How far the history was: restore NAME takes the steps after it out.
    with contextlib.suppress(OSError):
        with open(os.path.join(directory, name + ".steps"), "w", encoding="utf-8") as fh:
            fh.write(str(len(history_steps(blender.key()))))


def autosave_every():
    """Steps between two automatic checkpoints: BLENDER_AI_FIRST_AUTOSAVE, 0 for none."""
    try:
        return max(0, int(os.environ.get("BLENDER_AI_FIRST_AUTOSAVE", AUTOSAVE_EVERY)))
    except ValueError:
        return AUTOSAVE_EVERY


def autosave(blender):
    """Count a step that worked; every autosave_every() steps keep the scene as checkpoint
    "auto", replaced each time: after a crash, restore old:auto. Never a reason to fail."""
    every = autosave_every()
    if not every:
        return
    directory = os.path.join(session_dir(), "checkpoints-" + blender.key())
    counter = os.path.join(directory, "steps")
    try:
        with open(counter, encoding="utf-8") as fh:
            steps = int(fh.read().strip() or 0) + 1
    except (OSError, ValueError):
        steps = 1
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        with open(counter, "w", encoding="utf-8") as fh:
            fh.write(str(steps))
        if steps % every == 0:
            save_checkpoint(blender, "auto")
    except (OSError, BlenderError) as ex:
        blender.output_note("no automatic checkpoint: {!s}".format(ex))


# -----------------------------------------------------------------------------
# history and replay

# Every step that worked (run, build), in the checkpoint folder of its Blender: one JSON line
# each, {"code", "time", "changed"}. undo and restore take steps out again, restart carries it on.
HISTORY = "history.jsonl"
# Where a step starts in a file that replay runs, as history --save writes it.
STEP_MARK = re.compile(r"^# step \d+\b.*$", re.M)


def history_path(key):
    return os.path.join(session_dir(), "checkpoints-" + key, HISTORY)


def history_steps(key):
    """The steps of the history of a Blender, oldest first."""
    try:
        with open(history_path(key), encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
    except (OSError, ValueError):
        return []


def history_keep(key, count):
    """Keep the first `count` steps of the history."""
    steps = history_steps(key)
    if count >= len(steps):
        return
    with contextlib.suppress(OSError):
        with open(history_path(key), "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(step) + "\n" for step in steps[:count])


def history_add(blender, code, changed):
    """A step that worked goes into the history. Never a reason to fail."""
    path = history_path(blender.key())
    with contextlib.suppress(OSError):
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"code": code, "time": time.strftime("%H:%M:%S"),
                                 "changed": bool(changed)}) + "\n")


# The last steps that failed, for the live view of the GUI (gui/live.py): a JSON list of
# {"code", "time", "error", "text", "after"}: error the line that names it, text all of it,
# after the steps in the history when it failed.
FAILED = "failed.json"
FAILED_KEPT = 20


def failed_path(key):
    return os.path.join(session_dir(), "checkpoints-" + key, FAILED)


def failed_steps(key):
    try:
        with open(failed_path(key), encoding="utf-8") as fh:
            steps = json.load(fh)
        return steps if isinstance(steps, list) else []
    except (OSError, ValueError):
        return []


def failed_add(blender, code, error):
    """A step that failed, kept for the live view. Never a reason to fail."""
    key = blender.key()
    path = failed_path(key)
    text = str(error).strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    # The line that names the error (NameError: ...), else the last one.
    named = [line for line in lines if re.search(r"\w(Error|Exception|Interrupt)\b", line)]
    steps = failed_steps(key)[-(FAILED_KEPT - 1):] + [{
        "code": code, "time": time.strftime("%H:%M:%S"), "after": len(history_steps(key)),
        "error": (named or lines or ["failed"])[-1][:300], "text": text[:3000]}]
    with contextlib.suppress(OSError):
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(steps, fh)
        os.replace(path + ".tmp", path)


def history_undo(key, count):
    """undo took the last `count` steps that changed the scene back: out of the history with
    them, and the steps after them."""
    steps = history_steps(key)
    keep = len(steps)
    while count and keep:
        keep -= 1
        count -= bool(steps[keep].get("changed"))
    history_keep(key, keep)


def history_to(key, name):
    """The scene is checkpoint `name` again: the history as it was then."""
    with contextlib.suppress(OSError, ValueError):
        with open(os.path.join(session_dir(), "checkpoints-" + key, name + ".steps"),
                  encoding="utf-8") as fh:
            history_keep(key, int(fh.read().strip()))


def first_line(code, width=72):
    """The first line of code that is not a comment, shortened; and how many lines follow."""
    lines = [line for line in code.splitlines() if line.strip()]
    shown = next((line for line in lines if not line.lstrip().startswith("#")), "")
    more = len(lines) - 1
    if len(shown) > width:
        shown = shown[:width - 3] + "..."
    return shown + (" (+{:d} lines)".format(more) if more > 0 else "")


def history_text(steps, pid):
    """A file replay runs: a "# step N" line before the code of each step."""
    parts = ["# {:d} steps of Blender {:d}; python3 client.py replay FILE runs them again\n"
             .format(len(steps), pid)]
    for number, step in enumerate(steps, 1):
        parts.append("# step {:d} ({:s})\n{:s}\n".format(number, step.get("time", ""),
                                                        step["code"].rstrip("\n")))
    return "\n".join(parts)


# Files a report shows or links, found in its folder: pictures inline, the rest as links.
REPORT_PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
REPORT_LINKED = (".mp4", ".webm", ".mov", ".mkv", ".blend", ".glb", ".gltf", ".fbx", ".obj",
                 ".stl", ".usdz", ".py")


def report_files(folder, report, limit=12):
    """What the folder of a report holds: [(name, kind, size, mtime)] of its files, newest first
    (kind "picture", "file"), and [(name, count)] of its folders of rendered frames."""
    files, folders = [], []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return files, folders
    for entry in entries:
        name = entry.name
        if entry.is_dir():
            with contextlib.suppress(OSError):
                count = sum(1 for inner in os.scandir(entry.path)
                            if inner.name.lower().endswith(REPORT_PICTURES))
                if count:
                    folders.append((name, count))
            continue
        lower = name.lower()
        if os.path.abspath(entry.path) == report or not lower.endswith(
                REPORT_PICTURES + REPORT_LINKED):
            continue
        with contextlib.suppress(OSError):
            info = entry.stat()
            files.append((name, "picture" if lower.endswith(REPORT_PICTURES) else "file",
                          info.st_size, info.st_mtime))
    files.sort(key=lambda item: -item[3])
    pictures = [item for item in files if item[1] == "picture"][:limit]
    return pictures + [item for item in files if item[1] == "file"], sorted(folders)


def report_text(path, summary, steps, found, usage, state, args):
    """The Markdown of `report`: for a person who wants to see in a minute what the agent did."""
    folder = os.path.dirname(path)

    def size(count):
        return ("{:.1f} MB".format(count / 1e6) if count >= 1e6 else
                "{:.0f} KB".format(count / 1e3))

    def link(name):
        return name.replace(" ", "%20").replace("(", "%28").replace(")", "%29")

    errors = [item for item in found if item[0] == "E"]
    times = [step.get("time", "") for step in steps if step.get("time")]
    changed = sum(bool(step.get("changed")) for step in steps)
    # Named after the saved .blend, else after the file unless that is just "report".
    title = os.path.splitext(os.path.basename(state.get("file") or path))[0]
    if title.lower() == "report":
        title = ""
    lines = ["# Report" + (": " + title if title else ""), "",
             "{:s}, Blender {:s}, up {:s}.".format(
                 time.strftime("%Y-%m-%d %H:%M"), str(state.get("blender", "?")),
                 duration(float(state.get("up_s", 0) or 0))), ""]
    lines.append("**{:s}.** {:d} steps ({:d} changed the scene){:s}; check: {:s}.".format(
        "Ready" if not errors else "Not ready", len(steps), changed,
        ", {:s} to {:s}".format(times[0], times[-1]) if times else "",
        "no problems" if not found else "{:d} error{:s}, {:d} warning{:s}".format(
            len(errors), "s" * (len(errors) != 1), len(found) - len(errors),
            "s" * (len(found) - len(errors) != 1))))
    files, folders = report_files(folder, path)
    pictures = [item for item in files if item[1] == "picture"]
    if pictures or folders or len(files) > len(pictures):
        lines += ["", "## Output", ""]
        for name, _kind, count, _mtime in pictures:
            lines += ["![{:s}]({:s})".format(name, link(name)), "",
                      "`{:s}`, {:s}".format(name, size(count)), ""]
        for name, kind, count, _mtime in files:
            if kind == "file":
                lines.append("- [{:s}]({:s}), {:s}".format(name, link(name), size(count)))
        for name, count in folders:
            lines.append("- `{:s}/`: {:d} frames".format(name, count))
    lines += ["", "## Check", ""]
    if args.frames or args.video:
        lines.append("Of the scene{:s}{:s}.".format(
            ", the frames in `{:s}`".format(args.frames) if args.frames else "",
            ", the video `{:s}`".format(args.video) if args.video else ""))
        lines.append("")
    lines += ["- {:s} `{:s}`: {:s}".format(level, code, text)
              for level, code, text in sorted(found, key=lambda item: item[0])] or [
        "No problems found."]
    lines += ["", "## Scene", "", "```", summary.rstrip(), "```", "", "## Steps", ""]
    if steps:
        shown = list(enumerate(steps, 1))[-max(1, args.steps):]
        if len(shown) < len(steps):
            lines.append("The last {:d} of {:d}; `history --save FILE` keeps all.".format(
                len(shown), len(steps)))
            lines.append("")
        lines += ["| # | time | | first line |", "|---|---|---|---|"]
        lines += ["| {:d} | {:s} | {:s} | `{:s}` |".format(
            number, step.get("time", ""), "~" if step.get("changed") else "",
            first_line(step["code"]).replace("|", "\\|").replace("`", "'"))
            for number, step in shown]
    else:
        lines.append("No steps in the history.")
    lines += ["", "## Cost", "", usage + ".", ""]
    return "\n".join(lines)


def replay_steps(text):
    """The steps of a file for replay: the code between its "# step" lines; a file without
    them is one step. Comments before the first one are no step."""
    marks = list(STEP_MARK.finditer(text))
    if not marks:
        return [text] if text.strip() else []
    head = text[:marks[0].start()]
    steps = [head] if any(line.strip() and not line.lstrip().startswith("#")
                          for line in head.splitlines()) else []
    for number, mark in enumerate(marks):
        end = marks[number + 1].start() if number + 1 < len(marks) else len(text)
        steps.append(text[mark.end():end].strip("\n"))
    return steps


class Parser(argparse.ArgumentParser):
    """A mistake in a command costs the agent one short line, not a block of usage."""

    def error(self, message):
        import difflib
        match = re.match(r"argument command: invalid choice: '?(.*?)'? \(choose from (.*)\)$",
                         message)
        if match:
            close = difflib.get_close_matches(match.group(1),
                                              re.findall(r"[\w-]+", match.group(2)), 1)
            message = "unknown command {:s}{:s}".format(
                match.group(1), ", did you mean {:s}?".format(close[0]) if close else "")
        self.exit(2, "{:s}: {:s}; see python3 client.py help\n".format(self.prog, message))


def positive(text):
    """A whole number of 1 or more. Checked here, Blender would fail with a long trace."""
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("{:s} is less than 1".format(text))
    return value


def positive_number(text):
    """A number more than 0: video --fps 0 made the film at the scene's rate without a word."""
    value = float(text)
    if not 0 < value < 1000:
        raise argparse.ArgumentTypeError("{:s} is not between 0 and 1000".format(text))
    return value


def detach_spec(text):
    """render --detach: N more Blenders here, or the machines A,B (ssh names; here: this one)."""
    if text.strip().isdigit():
        return positive(text)
    hosts = [host.strip() for host in text.split(",")]
    for host in hosts:
        # Not an option of ssh (-oProxyCommand=...), not a command of the shell.
        if not re.match(r"[\w@][\w.@-]*$", host):
            raise argparse.ArgumentTypeError(
                "{!r}: a number, or machines as ssh names them: A,B".format(host))
    return hosts


# Extensions: new commands and helpers without editing clientlib.py or kit.py. Each file
# extensions/NAME.py (and each in the folders of BLENDER_AI_FIRST_EXTENSIONS, separated by
# os.pathsep) runs here when a command starts, with `command` and `clientlib` given:
#
#     @command("hello", help="say hello", arguments=[("who", dict(nargs="?", default="you"))])
#     def hello(args, blender, out):
#         out(blender.run("result = hello_text({!r})".format(args.who), kit=True))
#
# extensions/NAME.blender.py runs in Blender after kit.py and qc.py, in their namespace: its
# public functions are helpers in `run` like add() or camera(). docs/extensions.md has it all.
EXTENSION_KIT = ".blender.py"
# name: Extension, filled by load_extensions().
EXTENSIONS = {}
_EXTENSIONS_LOADED = []
# The extension being loaded: what its @command calls are filed under.
_EXTENSION_LOADING = []


def extension_dirs():
    """The folders extensions come from: extensions/ next to this file, then those of
    BLENDER_AI_FIRST_EXTENSIONS. A name found twice: the first one counts."""
    dirs = [os.path.join(HERE, "extensions")]
    dirs += [path for path in os.environ.get("BLENDER_AI_FIRST_EXTENSIONS", "").split(os.pathsep)
             if path.strip()]
    return dirs


def extension_files(suffix=".py"):
    """[(name, path)] of the extension files ending in `suffix`, sorted by name. ".py": the
    client side (not NAME.blender.py); EXTENSION_KIT: the Blender side. Names starting with _
    are left out (a place for code the extensions share)."""
    found = {}
    for directory in extension_dirs():
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue
        for file_name in names:
            if not file_name.endswith(suffix) or file_name.startswith(("_", ".")):
                continue
            if suffix != EXTENSION_KIT and file_name.endswith(EXTENSION_KIT):
                continue
            found.setdefault(file_name[:-len(suffix)], os.path.join(directory, file_name))
    return sorted(found.items())


class Extension:
    """A command an extension adds: its function(args, blender, out), the help line, the
    arguments as argparse takes them, whether it needs a running Blender, and its entry for
    `help NAME` (made from the arguments when the extension gives none)."""

    def __init__(self, name, function, help, arguments, blender, reference, origin):
        self.name = name
        self.function = function
        self.help = help or (function.__doc__ or "").strip().split("\n")[0]
        self.arguments = []
        for flags, options in arguments:
            self.arguments.append(((flags,) if isinstance(flags, str) else tuple(flags),
                                   dict(options)))
        self.blender = blender
        self.reference = reference
        self.origin = origin
        # The REFERENCE of its file: lines for `help`, the helpers of its Blender side.
        self.notes = None

    def synopsis(self):
        """hello WHO [--loud]: as the entries of the built-in commands begin."""
        words = [self.name]
        for flags, options in self.arguments:
            if flags[0].startswith("-"):
                words.append("[{:s}]".format(flags[0]))
            else:
                word = options.get("metavar") or flags[0].upper()
                words.append("[{:s}]".format(word) if options.get("nargs") in ("?", "*")
                             else word)
        return " ".join(words)

    def call(self, args, blender, out):
        """Run it. Returns (exit code, characters of code read from a file), as command()."""
        done = self.function(args, blender, out)
        if isinstance(done, tuple):
            return done
        return (0 if done is None else int(done)), 0


def extension_command(name, help="", arguments=(), blender=True, reference=None):
    """`command` in an extension: files the function under `name` as a client.py command.
    arguments: [(flags, options)], flags "who" or ("-l", "--loud"), options as for argparse's
    add_argument. blender=False: it runs without a Blender (then its `blender` is None).
    reference: the lines of `help NAME` after the first, each indented by 4 spaces."""
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        raise ValueError("a command name has only a-z 0-9 -: {!r}".format(name))

    def register(function):
        origin = _EXTENSION_LOADING[-1] if _EXTENSION_LOADING else "?"
        if name in EXTENSIONS:
            raise ValueError("{:s} is a command of the extension {:s} already".format(
                name, EXTENSIONS[name].origin))
        EXTENSIONS[name] = Extension(name, function, help, arguments, blender, reference,
                                     origin)
        return function
    return register


def load_extensions():
    """Run the client side of every extension once: {name: Extension} of the commands they
    add. One that fails is left out with a line on stderr; the rest and the tool go on."""
    if _EXTENSIONS_LOADED:
        return EXTENSIONS
    _EXTENSIONS_LOADED.append(True)
    module = sys.modules[__name__]
    for name, path in extension_files():
        namespace = {"__name__": "aif_extension_" + name.replace("-", "_"), "__file__": path,
                     "command": extension_command, "clientlib": module}
        before = dict(EXTENSIONS)
        _EXTENSION_LOADING.append(name)
        try:
            with open(path, encoding="utf-8") as fh:
                code = compile(fh.read(), path, "exec")
            exec(code, namespace)
        except Exception as ex:  # noqa: BLE001, an extension must not break the tool
            EXTENSIONS.clear()
            EXTENSIONS.update(before)
            print("extension {:s} not loaded: {:s}: {:s}".format(name, type(ex).__name__, str(ex)),
                  file=sys.stderr)
        finally:
            _EXTENSION_LOADING.pop()
        for added in set(EXTENSIONS) - set(before):
            EXTENSIONS[added].notes = namespace.get("REFERENCE")
    return EXTENSIONS


def extension_reference():
    """The topic `extensions` of `help`: an entry for each command the extensions add, and the
    lines an extension gives in its REFERENCE (its helpers). Empty without extensions."""
    extensions = load_extensions()
    if not extensions:
        return ""
    lines, notes = [], []
    for extension in extensions.values():
        lines.append("  {:s}   {:s}".format(extension.synopsis(), extension.help))
        for line in (extension.reference or "").strip("\n").split("\n"):
            if line.strip():
                lines.append("      " + line.strip())
        text = getattr(extension, "notes", None)
        if text and text not in notes:
            notes.append(text)
    for text in notes:
        lines += [line for line in text.strip("\n").split("\n") if line.strip()]
    return "\n## extensions: commands and helpers of extensions/ (docs/extensions.md)\n" + \
        "\n".join(lines) + "\n"


def build_parser():
    parser = Parser(prog="client.py", description=__doc__.split("\n")[0])
    parser.add_argument("--pid", type=int, help="process ID of the Blender to talk to")
    parser.add_argument("--name", dest="blender_name", metavar="NAME",
                        help="the Blender of that name, start --name starts it: several at once")
    parser.add_argument("--allow-outside", action="store_true",
                        help="commands may write outside this folder (else only in it, out/)")
    commands = parser.add_subparsers(dest="command", required=True)
    built_in = commands
    start = commands.add_parser("start", help="start a headless Blender, unless one runs")
    start.add_argument("--blender", help="the Blender to start, or a Python with bpy")
    start.add_argument("--no-gpu", action="store_true", help="never draw: Cycles on the CPU in "
                       "place of EEVEE and Workbench")
    start.add_argument("--watch", action="store_true", help="a watchdog restarts it after a "
                       "crash or when stuck, with its newest checkpoint")
    start.add_argument("--sandbox", action="store_true", help="your code may not start "
                       "programs, use the network or ctypes")
    commands.add_parser("restart", help="end Blender, start a fresh one with the scene of its "
                        "newest checkpoint")
    commands.add_parser("stop", help="quit Blender")
    commands.add_parser("ping", help="state of Blender")
    doctor_parser = commands.add_parser("doctor", help="what this machine and Blender can do")
    doctor_parser.add_argument("--blender", help="that Blender, else the running or the one start "
                               "takes")
    doctor_parser.add_argument("--fix", action="store_true", help="repair what can be: the "
                               "session folder, a GPU that cannot draw")
    commands.add_parser("help", help="the core reference; or topics, helpers and commands "
                        "named").add_argument("names", nargs="*", metavar="TOPIC|NAME")
    init = commands.add_parser("init", help="a folder for an agent: client.py, its guide and "
                               "the MCP config")
    init.add_argument("directory", nargs="?", default=".")
    init.add_argument("--force", action="store_true", help="replace those files if there")
    init.add_argument("--agent", default="claude",
                      choices=("claude", "gemini", "cursor", "copilot", "codex", "all"),
                      help="whose guide and MCP config (%(default)s)")
    build = commands.add_parser("build", help="a scene from a YAML or JSON file")
    build.add_argument("file")
    build.add_argument("--add", action="store_true", help="into the scene, not a new one")
    build.add_argument("--code", action="store_true", help="print the code it ran")
    build.add_argument("--to", metavar="FILE", help="write the code it ran to FILE")
    build.add_argument("--plan", action="store_true", help="say what it would build, build "
                       "nothing")
    build.add_argument("--timeout", type=float, default=RUN_TIMEOUT, metavar="S",
                       help="stop it after S seconds, 0 for no limit (%(default)g)")
    film = commands.add_parser("film", help="several scenes as one film: fps, size, music, "
                                               "accept")
    film.add_argument("file")
    film.add_argument("--plan", action="store_true", help="say what it would do, render nothing")
    film.add_argument("--out", metavar="DIR", help="parts and film go here (out/film)")
    film.add_argument("--draft", action="store_true", help="half size and fewer samples")
    film.add_argument("--quality", choices=("lossless", "high", "medium", "low"),
                      default="high")
    film.add_argument("--timeout", type=float, default=RUN_TIMEOUT, metavar="S",
                      help="for one build, 0 for no limit (%(default)g)")
    recipe = commands.add_parser("recipe", help="code to start a common scene from")
    recipe.add_argument("name", nargs="?", help="no name: the list")
    recipe.add_argument("--to", metavar="FILE", help="write the code to FILE too")
    preset = commands.add_parser("preset", help="a ready material, light or style")
    preset.add_argument("name", nargs="?", help="no name: the list")
    preset.add_argument("--plan", action="store_true", help="print the code, change nothing")
    preset.add_argument("--on", metavar="OBJ", help="material: put it on this object")
    preset.add_argument("--target", metavar="NAME", help="light or style: aim it at this object")
    scene = commands.add_parser("scene", help="short summary of the scene")
    scene.add_argument("--diff", metavar="NAME", help="what changed since checkpoint NAME or "
                       "a file of scene --text")
    scene.add_argument("--text", metavar="FILE", help="the scene as text for git: a line each")
    scene.add_argument("--json", action="store_true", help="the same facts as JSON for agents")
    commands.add_parser("gc", help="remove data nothing uses, memory comes back")
    history = commands.add_parser("history", help="the steps that worked, as replay runs them")
    history.add_argument("count", nargs="?", type=int, default=20, metavar="N",
                         help="the last N (%(default)s)")
    history.add_argument("--save", metavar="FILE", help="all of them as a file for replay")
    replay = commands.add_parser("replay", help="run the steps of a file again, one by one")
    replay.add_argument("file", help="history --save wrote it, or code with \"# step\" lines")
    replay.add_argument("--from", dest="start", type=int, default=1, metavar="N",
                        help="from step N on")
    replay.add_argument("--timeout", type=float, default=RUN_TIMEOUT, metavar="S",
                        help="for each step, 0 for no limit (%(default)g)")
    stats = commands.add_parser("stats", help="what the session cost the agent so far")
    stats.add_argument("--reset", action="store_true", help="then count from zero")
    stats.add_argument("--by-command", action="store_true", help="which commands cost what")
    stats.add_argument("--budget", type=int, metavar="TOKENS",
                       help="warn at 50, 80 and 100 percent of it; 0: no budget")
    stats.add_argument("--json", action="store_true", help="the counts as JSON for agents")

    batch = commands.add_parser("do", help="several commands in one call")
    batch.add_argument("commands", help='"scene; check; look out/a.jpg --fast"')

    run = commands.add_parser("run", help="run Python code in Blender")
    run.add_argument("-c", "--code", help="Python code to run")
    run.add_argument("--timeout", type=float, default=RUN_TIMEOUT, metavar="S",
                     help="stop the code after S seconds, 0 for no limit (%(default)g)")
    run.add_argument("--full", action="store_true", help="do not shorten long output")
    run.add_argument("--atomic", action="store_true",
                     help="an error or a stop puts the scene back as it was before the step")
    run.add_argument("--quiet", action="store_true", help="no line on what the step changed")
    run.add_argument("--dry", action="store_true", help="say what the code would change, then "
                     "put the scene back: a try with nothing to undo")
    run.add_argument("file", nargs="?", help="file with Python code, '-' or nothing for stdin")
    commands.add_parser("reset", help="forget your variables, keep bpy and the helpers")
    commands.add_parser("vars", help="your variables in Blender and what they hold")
    commands.add_parser("undo", help="take back your last N run steps that changed the scene"
                        ).add_argument("steps", nargs="?", type=positive, default=1, metavar="N")

    look = commands.add_parser("look", help="small picture of one frame")
    look.add_argument("file")
    look.add_argument("--frame", type=int)
    look.add_argument("--width", type=positive, default=480)
    look.add_argument("--fast", action="store_true", help="Workbench, solid colors: the layout")
    look.add_argument("--crop", metavar="NAME", help="only the part this object fills")
    look.add_argument("--views", action="store_true",
                      help="the camera's picture and the front, side and top in one")
    look.add_argument("--shading", metavar="MODE",
                      help="Workbench: random xray matcap flat texture cavity")
    look.add_argument("--gray", action="store_true",
                      help="the values alone: gray, and how much is dark, middle, light")

    pick = commands.add_parser("pick", help="what the camera sees at a pixel of the picture")
    pick.add_argument("x", type=float)
    pick.add_argument("y", type=float)
    pick.add_argument("--frame", type=int)
    pick.add_argument("--width", type=positive, default=480)

    preview = commands.add_parser("preview", help="frames of the animation in one small "
                                  "picture, fast like look --fast, nothing else rendered")
    preview.add_argument("file")
    preview.add_argument("--count", type=positive, default=8)
    preview.add_argument("--columns", type=positive, default=4)
    preview.add_argument("--width", type=positive, default=240, help="of one frame")

    inspect = commands.add_parser("inspect", help="facts about objects, defaults left out")
    inspect.add_argument("name", help="object name, * and ? work")
    inspect.add_argument("--why", action="store_true", help="why it is or is not seen in "
                       "the camera's picture")
    inspect.add_argument("--json", action="store_true", help="the facts as JSON for agents")

    track = commands.add_parser("track", help="where objects are, frame by frame")
    track.add_argument("name", help="object name, * and ? work")
    track.add_argument("--start", type=int)
    track.add_argument("--end", type=int)
    track.add_argument("--step", type=positive)
    track.add_argument("--csv", metavar="FILE", help="every frame of every object, comma "
                       "separated, into FILE")
    track.add_argument("--json", action="store_true", help="the same rows as JSON for agents")

    importer = commands.add_parser("import", help="a model file in, scaled and on the ground")
    importer.add_argument("file")
    importer.add_argument("--size", type=float, help="the largest side, in meters")
    importer.add_argument("--at", default="0,0,0", metavar="X,Y,Z")
    importer.add_argument("--name")
    importer.add_argument("--no-ground", action="store_true", help="leave its height as it is")
    importer.add_argument("--probe", action="store_true", help="only say what the file holds, "
                          "the scene stays as it is")
    importer.add_argument("--look", metavar="PICTURE", help="a picture of the model alone")

    exporter = commands.add_parser("export", help="objects into a model file, read back")
    exporter.add_argument("file")
    exporter.add_argument("--objects", metavar="PATTERN", help="names, * and ? work")
    exporter.add_argument("--no-modifiers", action="store_true")
    exporter.add_argument("--from", dest="source", metavar="MODEL", help="convert that model "
                          "file, the scene stays as it is")
    exporter.add_argument("--look", metavar="PICTURE", help="a picture of what was read back")
    exporter.add_argument("--web", action="store_true", help="glb, gltf: a page beside it "
                          "that shows the model in a browser")
    exporter.add_argument("--for", dest="engine", choices=("unity", "unreal", "godot", "print"),
                          help="the settings a game engine or a 3D printer takes, read back, "
                          "then what to fix first")

    deliver = commands.add_parser("deliver", help="a .blend with all its files packed in")
    deliver.add_argument("file")

    visible = commands.add_parser("visible", help="how much of the picture each object covers")
    visible.add_argument("--frame", type=int)

    imgstats = commands.add_parser("imgstats", help="numbers of a picture instead of looking")
    imgstats.add_argument("file")
    imgstats.add_argument("--at", nargs=2, type=int, action="append", metavar=("X", "Y"),
                          help="the color at pixel X Y, y from the top; again for more")

    critique = commands.add_parser("critique", help="the composition judged by rules of thumb")
    critique.add_argument("file", nargs="?", help="a picture of the camera; else a small render")
    critique.add_argument("--frame", type=int)
    critique.add_argument("--width", type=int, default=320, help="of the render (320)")

    diff = commands.add_parser("diff", help="what changed between two pictures")
    diff.add_argument("first")
    diff.add_argument("second")
    diff.add_argument("--out", metavar="FILE", help="a picture of the change")

    measure = commands.add_parser("measure", help="how two objects stand to each other")
    measure.add_argument("first")
    measure.add_argument("second")
    measure.add_argument("third", nargs="?",
                         help="the angle at the second between the first and it")

    api = commands.add_parser("api", help="the Python API of this Blender, not as remembered")
    api.add_argument("name", nargs="+", help="TYPE[.PROP], a node type, op MODULE.NAME or "
                     "find TEXT")
    api.add_argument("--grep", metavar="TEXT", help="only what has TEXT in its name")
    api.add_argument("--full", action="store_true", help="do not shorten long answers")

    render = commands.add_parser("render", help="render the frames as PNG files")
    render.add_argument("directory")
    render.add_argument("--start", type=int)
    render.add_argument("--end", type=int)
    render.add_argument("--every", type=positive, default=1, metavar="N",
                        help="every Nth frame only, for a quick look")
    render.add_argument("--missing", action="store_true",
                        help="only the frames without a file, to go on after a stop")
    render.add_argument("--estimate", action="store_true",
                        help="how long it would take, from one small frame; renders nothing")
    render.add_argument("--detach", nargs="?", const=1, type=detach_spec, metavar="N|A,B",
                        help="in N Blenders in the background (1), or on the machines A,B over "
                        "ssh (here: this one); each every Nth frame")
    render.add_argument("--wait", action="store_true",
                        help="all frames in this step, however long they take")
    render.add_argument("--draft", action="store_true",
                        help="half the size, fewer samples, to check the motion; the scene stays")
    render.add_argument("--changed", action="store_true",
                        help="only the frames whose scene changed since the last render, also "
                        "where the scene has hair, curves or particles")
    render.add_argument("--all", action="store_true",
                        help="every frame, also those whose scene did not change")

    jobs = commands.add_parser("jobs", help="renders in the background")
    jobs.add_argument("--cancel", metavar="ID", help="stop that job; all: every one that runs")

    wait = commands.add_parser("wait", help="until the background renders are done")
    simulate = commands.add_parser("simulate", help="bake the simulations, here or in the "
                                   "background")
    simulate.add_argument("--detach", action="store_true", help="in a second Blender, in the "
                          "background")
    simulate.add_argument("--apply", nargs="?", const="", metavar="ID", help="load what "
                          "simulate --detach baked")
    simulate.add_argument("--force", action="store_true", help="--apply though the scene changed")
    wait.add_argument("id", nargs="?")
    wait.add_argument("--timeout", type=float, default=100.0, metavar="S")

    still = commands.add_parser("still", help="one frame at full size, to deliver")
    still.add_argument("file", help=".png .jpg .exr .webp .tif")
    still.add_argument("--frame", type=int)
    still.add_argument("--transparent", action="store_true", help="no background")

    video = commands.add_parser("video", help="cut rendered frames into an H.264 video")
    video.add_argument("directory")
    video.add_argument("file")
    video.add_argument("--fps", type=positive_number,
                       help="frames per second, the scene's by default")
    video.add_argument("--quality", choices=("lossless", "high", "medium", "low"),
                       default="high")
    video.add_argument("--audio", metavar="FILE", help="a sound file underneath")
    video.add_argument("--prores", action="store_true", help=".mov in ProRes (4444 with alpha)")

    concat = commands.add_parser("concat", help="videos one after the other in one film")
    concat.add_argument("files", nargs="+", metavar="VIDEO",
                        help="the videos in their order, the last name is the film to write")
    concat.add_argument("--audio", metavar="FILE", help="a sound file under all of it")
    concat.add_argument("--fade", type=float, default=0.0, metavar="S",
                        help="seconds each part fades from and to black")
    concat.add_argument("--quality", choices=("lossless", "high", "medium", "low"),
                        default="high")

    trim = commands.add_parser("trim", help="keep a part of a video or WAV")
    trim.add_argument("file")
    trim.add_argument("out")
    trim.add_argument("--start", type=float, default=0.0, metavar="S",
                       help="first second to keep (0)")
    trim.add_argument("--end", type=float, metavar="S", help="second after the last to keep")
    trim.add_argument("--quality", choices=("lossless", "high", "medium", "low"),
                      default="high", help="of a video")

    cut = commands.add_parser("cut", help="remove a part of a video or WAV")
    cut.add_argument("file")
    cut.add_argument("out")
    cut.add_argument("--start", type=float, default=0.0, metavar="S",
                     help="first second to remove (0)")
    cut.add_argument("--end", type=float, metavar="S", help="second after the last to remove")
    cut.add_argument("--quality", choices=("lossless", "high", "medium", "low"),
                     default="high", help="of a video")

    audio = commands.add_parser("audio", help="what a WAV or the sound track of an MP4 holds: "
                               "peak, silence, clipping")
    audio.add_argument("file")
    audio.add_argument("--expect", type=positive_number, metavar="S",
                       help="the seconds it should have")

    waveform = commands.add_parser("waveform", help="the wave of a WAV as a picture")
    waveform.add_argument("file")
    waveform.add_argument("out", help="the .png to write")
    waveform.add_argument("--width", type=positive, default=960)
    waveform.add_argument("--height", type=positive, default=240)

    mixer = commands.add_parser("mix", help="WAV files together into one, normalized")
    mixer.add_argument("out", help="the .wav to write")
    mixer.add_argument("files", nargs="+", metavar="FILE")
    mixer.add_argument("--volume", type=float, default=0.95, help="peak, 0 to 1")
    mixer.add_argument("--fade", type=float, default=0.0, metavar="S",
                       help="seconds in and out")
    mixer.add_argument("--at", action="append", default=[], metavar="FILE=S",
                       help="start FILE at S seconds; repeat")
    mixer.add_argument("--gain", action="append", default=[], metavar="FILE=DB",
                       help="FILE louder or quieter by DB; repeat")
    mixer.add_argument("--loop", action="append", default=[], metavar="FILE",
                       help="repeat FILE until the mix ends; repeat")
    mixer.add_argument("--duck", action="append", default=[], metavar="FILE=DB",
                       help="lower FILE by DB while another track plays; repeat")
    mixer.add_argument("--length", type=float, metavar="S",
                       help="output seconds; --loop fills to it")

    sfx = commands.add_parser("sfx", help="a sound effect, made here")
    sfx.add_argument("effect", choices=soundlib.EFFECTS)
    sfx.add_argument("out", help="the .wav to write")
    sfx.add_argument("--seconds", type=positive_number, default=1.0)
    sfx.add_argument("--seed", type=int, default=0)
    sfx.add_argument("--volume", type=float, default=0.9, help="peak, 0 to 1")

    thumb = commands.add_parser("thumbnail", help="the frame with the most to see, cut to size")
    thumb.add_argument("source", help="a folder of frames or a video")
    thumb.add_argument("file")
    thumb.add_argument("--frame", type=int, help="this frame, not the best")
    thumb.add_argument("--title", help="large letters at the bottom left")
    thumb.add_argument("--size", default="1280x720", help="WIDTHxHEIGHT")

    grade = commands.add_parser("grade", help="pictures through a 3D LUT (.cube)")
    grade.add_argument("source", help="a folder of frames or a picture")
    grade.add_argument("out", help="a folder, or a file for one picture")
    grade.add_argument("--lut", required=True, metavar="FILE.cube")
    grade.add_argument("--strength", type=float, default=1.0, help="0 to 1")

    tween = commands.add_parser("inbetween", help="frames between rendered frames, by motion")
    tween.add_argument("directory")
    tween.add_argument("out")
    tween.add_argument("--factor", type=int, default=2, help="2 to 8 times the frames")

    sheet = commands.add_parser("sheet", help="several frames in one small picture")
    sheet.add_argument("directory")
    sheet.add_argument("file")
    sheet.add_argument("--count", type=positive, default=8)
    sheet.add_argument("--columns", type=positive, default=4)
    sheet.add_argument("--width", type=positive, default=320, help="of one frame")
    sheet.add_argument("--shots", action="store_true", help="the first, middle and last frame "
                       "of each shot, a shot a row")
    accept = commands.add_parser("criteria", help="criteria the scene must meet, tested by "
                                 "check")
    accept.add_argument("lines", nargs="*", metavar="LINE", help='e.g. "Ball visible in shot 2"')
    accept.add_argument("--clear", action="store_true", help="drop the criteria first")
    commands.add_parser("shotlist", help="the shot list of the scene: frames, camera, what it "
                        "shows")
    board = commands.add_parser("storyboard", help="the middle of each shot in one picture")
    board.add_argument("file")
    board.add_argument("--width", type=positive, default=240, help="of one shot")
    board.add_argument("--columns", type=positive, default=4)

    opener = commands.add_parser("load", help="open a .blend file: its scene, undo starts "
                                "again")
    opener.add_argument("file")
    commands.add_parser("save", help="save the .blend file").add_argument("file")

    check = commands.add_parser("check", help="quality gate, prints only problems")
    check.add_argument("directory", nargs="?", help="rendered frames")
    check.add_argument("--video", help="video made from the frames")
    check.add_argument("--frames", type=int, help="number of frames there should be")
    check.add_argument("--loop", action="store_true", help="the film plays round: the last "
                       "frame leads into the first")
    check.add_argument("--audio", nargs="?", const=True, metavar="FILE",
                       help="check the sound track of FILE, or of --video when FILE is left out; "
                       "missing, clipped and too short are E")
    check.add_argument("--json", action="store_true", help="the problems as JSON for agents")

    report = commands.add_parser("report", help="what this session made, as Markdown for a "
                                 "person: scene, steps, check, pictures, cost")
    report.add_argument("file", help="the .md file, pictures linked from its folder")
    report.add_argument("--frames", metavar="DIR", help="rendered frames, checked too")
    report.add_argument("--video", metavar="FILE", help="the video of them, checked too")
    report.add_argument("--steps", type=int, default=30, metavar="N",
                        help="the last N steps listed (%(default)s), all counted")

    point = commands.add_parser("checkpoint", help="keep the scene to go back to it later")
    point.add_argument("name", nargs="?", help="letters, digits, _ and -; none: list them")
    point.add_argument("--prune", action="store_true", help="delete the checkpoints of "
                       "Blenders that are gone (old:NAME)")
    commands.add_parser("restore", help="go back to a checkpoint").add_argument("name")
    # The commands of the extensions (extensions/NAME.py), after the built-in ones: a name
    # that is taken already is refused when the extension loads.
    for name, extension in list(load_extensions().items()):
        if name in built_in.choices:
            print("extension {:s}: {:s} is a built-in command, left out".format(
                extension.origin, name), file=sys.stderr)
            del EXTENSIONS[name]
            continue
        sub = built_in.add_parser(name, help=extension.help)
        for flags, options in extension.arguments:
            sub.add_argument(*flags, **options)
    return parser


def agent_code(args, stdin, python=BLENDER_PYTHON):
    """(code to run, characters of it read from a file or stdin, problem). The problem is None,
    or a few short lines on a file that can not be read or on code that is no valid Python."""
    if args.code is not None:
        return args.code, 0, syntax_error(args.code, python)
    if args.file in (None, "-"):
        code = sys.stdin.read() if stdin is None else stdin
    else:
        try:
            # utf-8-sig: an editor on Windows (Notepad) starts the file with a BOM.
            with open(args.file, encoding="utf-8-sig") as fh:
                code = fh.read()
        except (OSError, UnicodeDecodeError) as ex:
            return None, 0, "{:s}: {:s}".format(args.file, getattr(ex, "strerror", None) or str(ex))
    return code, len(code), syntax_error(code, python)


# Commands write into the folder they run in (the agent's project, out/ in it) and nowhere
# else: `save /tmp/../etc/x.blend` wrote to /etc. --allow-outside or this variable lifts it.
WRITE_ANYWHERE = "BLENDER_AI_FIRST_WRITE_ANYWHERE"


class OutsideFolder(RuntimeError):
    """A command was to write outside the folder it runs in."""


def inside_folder(path):
    """The path, absolute; raises OutsideFolder if it is not in the current folder (links
    followed, .. resolved), unless writing anywhere is allowed."""
    path = os.path.abspath(path)
    if os.environ.get(WRITE_ANYWHERE, "").strip() not in ("", "0"):
        return path
    here = os.path.realpath(os.getcwd())
    real = os.path.realpath(path)
    if os.path.normcase(real) != os.path.normcase(here) and not os.path.normcase(real).startswith(
            os.path.normcase(os.path.join(here, ""))):
        raise OutsideFolder(
            "{:s} is outside this folder ({:s}): commands write here, into out/. To write "
            "there anyway: python3 client.py --allow-outside COMMAND ..., or set {:s}=1".format(
                path, here, WRITE_ANYWHERE))
    return path


def target(path):
    """The absolute path of a file that a command writes. Its folder is made when missing.
    Raises OutsideFolder for a path outside the current folder."""
    path = inside_folder(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def target_folder(path):
    """target() for a folder that a command writes into (render): made when missing."""
    path = inside_folder(path)
    os.makedirs(path, exist_ok=True)
    return path


def picture_ok(path, out):
    """True when path is None or ends as a picture look writes (.jpg, .png); else one line."""
    if path is None or os.path.splitext(path)[1].lower() in (".jpg", ".jpeg", ".png"):
        return True
    out("--look writes a .jpg or .png picture, not {:s}".format(path), sys.stderr)
    return False


# The viewer of web_page(): Google's <model-viewer>, a version that stays as it is.
MODEL_VIEWER = "https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js"
# Larger .glb files are not put into the page: it would load slowly and be hard to send.
WEB_INLINE_MB = 20


def web_page(model):
    """An HTML page beside a .glb or .gltf file that shows it in a browser, turning with the
    mouse. A .glb under WEB_INLINE_MB goes into the page, one file to send; else the page
    names the file next to it. The viewer is loaded from the web when the page opens.
    Returns the path of the page."""
    import base64
    import html
    page = os.path.splitext(model)[0] + ".html"
    name = os.path.basename(model)
    if model.lower().endswith(".glb") and os.path.getsize(model) <= WEB_INLINE_MB * 1e6:
        with open(model, "rb") as fh:
            source = "data:model/gltf-binary;base64," + base64.b64encode(fh.read()).decode()
    else:
        source = name
    title = html.escape(os.path.splitext(name)[0])
    text = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script type="module" src="{viewer}"></script>
<style>
html, body {{ margin: 0; height: 100%; background: #1d1f22; color: #ddd; font: 14px sans-serif; }}
model-viewer {{ width: 100%; height: calc(100% - 2em); --poster-color: transparent; }}
p {{ margin: 0; height: 2em; line-height: 2em; text-align: center; }}
</style>
</head>
<body>
<model-viewer src="{source}" alt="{title}" camera-controls auto-rotate shadow-intensity="1"
  exposure="1" environment-image="neutral" ar></model-viewer>
<p>{title} &middot; drag to turn, scroll to zoom</p>
</body>
</html>
""".format(title=title, viewer=MODEL_VIEWER, source=html.escape(source, quote=True))
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(text)
    return page


def duration(seconds):
    """0.4 s, 12 s, 3.5 min, 1.2 h."""
    if seconds < 60:
        return "{:.2g} s".format(seconds) if seconds < 10 else "{:.0f} s".format(seconds)
    if seconds < 3600:
        return "{:.2g} min".format(seconds / 60)
    hours = seconds / 3600
    # .2g would write 480 hours as 4.8e+02.
    return "{:.2g} h".format(hours) if hours < 10 else "{:.0f} h".format(hours)


def no_folder(path, out):
    """True, and one line for the agent, when a folder that a command reads is not there."""
    if os.path.isdir(path):
        return False
    out("No folder {:s}".format(path), sys.stderr)
    return True


def frame_count(directory):
    return sum(1 for name in os.listdir(directory) if name.endswith(".png"))


def _load_code(path):
    """The code that opens path in Blender, and one line on what came in."""
    return ("bpy.ops.wm.open_mainfile(filepath=" + repr(path) + ")\n"
            "result = 'opened {:s}: {:d} objects, frames {:d}-{:d}'.format("
            "bpy.path.basename(bpy.data.filepath), len(bpy.data.objects), "
            "bpy.context.scene.frame_start, bpy.context.scene.frame_end)")


def mix_tracks(files, at_values, gain_values):
    """(file, seconds, dB) for each file; --at FILE=S and --gain FILE=DB set them."""
    def values(items, what):
        found = {}
        for item in items:
            if "=" not in item:
                raise soundlib.SoundError("{} takes FILE=VALUE, not {:s}".format(what, item))
            name, value = item.rsplit("=", 1)
            try:
                found[name] = float(value)
            except ValueError:
                raise soundlib.SoundError("{} {:s}: no number".format(what, item))
        return found

    ats = values(at_values, "--at")
    gains = values(gain_values, "--gain")
    return [(path, ats.get(path, 0.0), gains.get(path, 0.0)) for path in files]


def duck_values(items):
    """{file: dB} from --duck FILE=DB."""
    found = {}
    for item in items:
        if "=" not in item:
            raise soundlib.SoundError("--duck takes FILE=DB, not {:s}".format(item))
        name, value = item.rsplit("=", 1)
        try:
            found[name] = float(value)
        except ValueError:
            raise soundlib.SoundError("--duck {:s}: no number".format(item))
    return found


def sound_command(args, out):
    """audio, waveform, mix, sfx, trim and cut of a WAV: files only, no Blender."""
    try:
        if args.command in ("trim", "cut"):
            ending = os.path.splitext(args.file)[1].lower()
            if ending != ".wav":
                raise soundlib.SoundError(
                    "{} reads .wav or a video (.mp4 .mov .mkv .webm), not {:s}".format(
                        args.command, ending or "a file without an ending"))
            path = inside_folder(args.out)
            if os.path.splitext(path)[1].lower() != ".wav":
                raise soundlib.SoundError("{} writes a .wav, not {:s}".format(
                    args.command, os.path.splitext(path)[1] or "a file without an ending"))
            if os.path.abspath(args.file) == os.path.abspath(path):
                raise soundlib.SoundError("{}: the output is the input: another name".format(
                    args.command))
            if args.command == "trim":
                seconds = soundlib.trim(args.file, path, args.start, args.end)
            else:
                seconds = soundlib.cut(args.file, path, args.start, args.end)
            out("wrote {:s}: {:.2f} s".format(args.out, seconds))
            return 0
        if args.command == "sfx":
            path = inside_folder(args.out)
            seconds = soundlib.effect_to_file(args.effect, path, args.seconds, args.seed,
                                              args.volume)
            out("wrote {:s}: {:.2f} s {:s}".format(args.out, seconds, args.effect))
            return 0
        if args.command == "mix":
            path = inside_folder(args.out)
            tracks = mix_tracks(args.files, args.at, args.gain)
            seconds = soundlib.mix(tracks, path, args.volume, args.fade, args.loop,
                                   duck_values(args.duck), args.length)
            out("wrote {:s}: {:.2f} s from {:d} file{:s}".format(
                args.out, seconds, len(args.files), "" if len(args.files) == 1 else "s"))
            return 0
        if args.command == "waveform":
            path = inside_folder(args.out)
            width, height = soundlib.waveform_png(args.file, path, args.width, args.height)
            out("wrote {:s}: {:d}x{:d}".format(args.out, width, height))
            return 0
        return audio_report(args, out)
    except OutsideFolder as ex:
        out(str(ex), sys.stderr)
        return 2
    except (soundlib.SoundError, OSError) as ex:
        out("{}: {}".format(args.command, ex), sys.stderr)
        return 1


def audio_report(args, out):
    """The facts about one WAV or MP4 sound track, problems as E and W lines. Returns 1 for
    an E."""
    facts = soundlib.analyze_media(args.file)
    if facts.get("media"):
        if not facts.get("audio_tracks"):
            out("{:s}  {:.2f} s audio  no sound track".format(args.file, facts["seconds"]))
        elif facts["rate"]:
            out("{:s}  {:.2f} s audio  {:d} Hz  {:s}  peak {:.1f} dBFS  RMS {:.1f} "
                "dBFS".format(args.file, facts["seconds"], facts["rate"],
                              "stereo" if facts["channels"] == 2 else "mono",
                              facts["peak_db"], facts["rms_db"]))
        else:
            out("{:s}  {:.2f} s audio  not decoded".format(args.file, facts["seconds"]))
    else:
        out("{:s}  {:.2f} s  {:d} Hz  {:s}  peak {:.1f} dBFS  RMS {:.1f} dBFS".format(
            args.file, facts["seconds"], facts["rate"],
            "stereo" if facts["channels"] == 2 else "mono",
            facts["peak_db"], facts["rms_db"]))
    code = 0
    if args.expect is not None and abs(facts["seconds"] - args.expect) > 0.25:
        out("W length {:.2f} s, expected {:.2f} s".format(facts["seconds"], args.expect))
    for level, text in facts["problems"]:
        out("{} {}".format(level, text))
        if level == "E":
            code = 1
    return code


class FilmError(ValueError):
    """A film file that cannot be read or does not describe a film."""


def _film_number(value, what, source, whole=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FilmError("{}: {} is a number".format(source, what))
    if not math.isfinite(value):
        raise FilmError("{}: {} is not a finite number".format(source, what))
    if whole and int(value) != value:
        raise FilmError("{}: {} is a whole number".format(source, what))
    return int(value) if whole else float(value)


def _film_size(value, source):
    """(width, height) from [w, h] or "WxH"."""
    if isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", value)
        if not match:
            raise FilmError("{}: size is WxH, not {!r}".format(source, value))
        width, height = int(match.group(1)), int(match.group(2))
    elif isinstance(value, (list, tuple)) and len(value) == 2:
        width, height = value
        if isinstance(width, bool) or not isinstance(width, int) or \
                isinstance(height, bool) or not isinstance(height, int):
            raise FilmError("{}: size is two whole numbers".format(source))
    else:
        raise FilmError("{}: size is [W, H] or WxH, not {!r}".format(source, value))
    if width < 16 or height < 16:
        raise FilmError("{}: size {}x{} is too small".format(source, width, height))
    return width, height


def _film_keys(spec, allowed, where):
    unknown = sorted(set(spec) - set(allowed))
    if unknown:
        raise FilmError("{}: no {:s} in a film; there are: {:s}".format(
            where, unknown[0], " ".join(allowed)))


def film_spec(spec, source):
    """A checked film: fps, width, height, scenes, music, accept, out, seconds, frames."""
    if not isinstance(spec, dict):
        raise FilmError("{}: a film file is a mapping with scenes".format(source))
    _film_keys(spec, ("fps", "size", "scenes", "music", "out", "accept"), source)
    fps = _film_number(spec.get("fps", 24), "fps", source, whole=True)
    if not 1 <= fps <= 240:
        raise FilmError("{}: fps is 1 to 240".format(source))
    width, height = _film_size(spec.get("size", [1280, 720]), source)
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise FilmError("{}: scenes is a list with one scene or more".format(source))
    checked = []
    for number, entry in enumerate(scenes, 1):
        where = "{} scene {}".format(source, number)
        if not isinstance(entry, dict):
            raise FilmError("{}: a mapping with file and seconds or frames".format(where))
        _film_keys(entry, ("file", "name", "seconds", "frames"), where)
        path = entry.get("file")
        if not isinstance(path, str) or not path.strip():
            raise FilmError("{}: file is missing".format(where))
        if entry.get("frames") is not None and entry.get("seconds") is not None:
            raise FilmError("{}: seconds or frames, not both".format(where))
        if entry.get("frames") is not None:
            frames = _film_number(entry["frames"], "frames", where, whole=True)
            if frames < 1:
                raise FilmError("{}: frames is 1 or more".format(where))
        elif entry.get("seconds") is not None:
            seconds = _film_number(entry["seconds"], "seconds", where)
            if seconds <= 0:
                raise FilmError("{}: seconds is more than 0".format(where))
            frames = max(1, int(round(seconds * fps)))
        else:
            raise FilmError("{}: seconds or frames is missing".format(where))
        name = entry.get("name") or os.path.splitext(os.path.basename(path))[0]
        name = re.sub(r"[^A-Za-z0-9_-]+", "-", str(name)).strip("-") or "scene"
        checked.append({"file": path, "name": name, "frames": frames, "where": where})
    music = spec.get("music")
    if music is not None and (not isinstance(music, str) or not music.strip()):
        raise FilmError("{}: music is a file".format(source))
    out_dir = spec.get("out", "out/film")
    if not isinstance(out_dir, str) or not out_dir.strip():
        raise FilmError("{}: out is a folder".format(source))
    accept = spec.get("accept", [])
    if accept is None:
        accept = []
    if isinstance(accept, str):
        accept = accept.splitlines()
    if not isinstance(accept, list) or any(not isinstance(line, str) for line in accept):
        raise FilmError("{}: accept is a line or a list of lines".format(source))
    expected, check = None, False
    for line in accept:
        words = line.split()
        if not words:
            continue
        if words[0].lower() == "length":
            if len(words) not in (2, 3) or (len(words) == 3 and words[2].lower() != "s"):
                raise FilmError("{}: accept {:s} is 'length S'".format(source, line))
            try:
                expected = float(words[1])
            except ValueError:
                raise FilmError("{}: accept {:s}: no number".format(source, line))
            if expected <= 0:
                raise FilmError("{}: accept {:s}: more than 0 s".format(source, line))
        elif line.strip().lower() == "no e":
            check = True
        else:
            raise FilmError("{}: accept {:s} is 'length S' or 'no E'".format(source, line))
    total = sum(scene["frames"] for scene in checked)
    return {"fps": fps, "width": width, "height": height, "scenes": checked,
            "music": music, "accept": accept, "expected": expected, "check": check,
            "out": out_dir, "frames": total, "seconds": total / float(fps)}


def read_film(path):
    """The checked film in the YAML or JSON file. Raises FilmError."""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as ex:
        raise FilmError("{}: {}".format(path, getattr(ex, "strerror", None) or ex))
    try:
        spec = parse_scene_file(text, path)
    except SceneFileError as ex:
        raise FilmError(str(ex))
    return film_spec(spec, path)


def film_problems(film):
    """Missing or broken scenes and music, or frames the film file does not meet."""
    problems = []
    for scene in film["scenes"]:
        path = scene["file"]
        if not os.path.isfile(path):
            problems.append("E no scene {:s}".format(path))
            continue
        try:
            with open(path, encoding="utf-8-sig") as fh:
                spec = parse_scene_file(fh.read(), path)
        except (OSError, UnicodeDecodeError, SceneFileError) as ex:
            problems.append("E scene {:s}: {}".format(
                path, getattr(ex, "strerror", None) or ex))
            continue
        problem, lines = scene_plan(spec)
        if problem is not None:
            problems.append("E scene {:s}: {:s}".format(path, lines[-1]))
    if film["music"] and not os.path.isfile(film["music"]):
        problems.append("E no music {:s}".format(film["music"]))
    if film["expected"] is not None:
        want = int(round(film["expected"] * film["fps"]))
        if film["frames"] != want:
            problems.append("E film-length {:d} frames ({:.2f} s), the file says {:d} frames "
                            "({:.2f} s)".format(film["frames"], film["seconds"], want,
                                                want / float(film["fps"])))
    return problems


def film_plan_lines(film, out_dir=None):
    """The plan of the film as short lines, nothing rendered."""
    work = (out_dir or film["out"]).rstrip("/\\") or os.sep
    lines = ["{:d} scene{:s}, {:.2f} s, {:d} frames, {:d} fps, {:d}x{:d}".format(
        len(film["scenes"]), "" if len(film["scenes"]) == 1 else "s", film["seconds"],
        film["frames"], film["fps"], film["width"], film["height"])]
    for scene in film["scenes"]:
        lines.append("  {:s}  {:.2f} s  {:d} frames".format(
            scene["file"], scene["frames"] / float(film["fps"]), scene["frames"]))
    if film["music"]:
        lines.append("music " + film["music"])
    if film["accept"]:
        lines.append("accept " + "; ".join(film["accept"]))
    lines.append("film {:s}".format(work + ".mp4"))
    return lines


def film_plan(film, out_dir=None):
    """(exit code, lines) of film --plan: the plan and its problems."""
    problems = film_problems(film)
    return (1 if problems else 0), film_plan_lines(film, out_dir) + problems


def film_steps(film, args):
    """(steps, final): the client commands for the film, nothing run."""
    work = os.path.abspath(args.out or film["out"])
    fps = film["fps"]
    width, height = film["width"], film["height"]
    clips = []
    steps = []
    single = len(film["scenes"]) == 1
    for number, scene in enumerate(film["scenes"], 1):
        stem = "{:02d}-{}".format(number, scene["name"])
        frames_dir = os.path.join(work, stem, "frames")
        clip = os.path.join(work, stem + ".mp4")
        clips.append(clip)
        steps.append((["build", scene["file"], "--timeout", "{:g}".format(args.timeout)],
                      "build " + scene["file"]))
        settings = ("import bpy\n"
                    "s = bpy.context.scene\n"
                    "s.render.fps = {:d}\n"
                    "s.render.fps_base = 1.0\n"
                    "s.render.resolution_x = {:d}\n"
                    "s.render.resolution_y = {:d}\n"
                    "s.render.resolution_percentage = 100\n"
                    "s.frame_start = 1\n"
                    "s.frame_end = {:d}\n").format(fps, width, height, scene["frames"])
        steps.append((["run", "-c", settings], "settings " + scene["name"]))
        render = ["render", frames_dir] + (["--draft"] if args.draft else []) + ["--wait"]
        steps.append((render, "render " + frames_dir))
        if not single:
            steps.append((["video", frames_dir, clip, "--fps", str(fps), "--quality",
                           args.quality], "video " + clip))
    final = work + ".mp4"
    if single:
        last = ["video", frames_dir, final, "--fps", str(fps), "--quality", args.quality]
        if film["music"]:
            last += ["--audio", film["music"]]
        steps.append((last, "film " + final))
    else:
        last = ["concat"] + clips + [final, "--quality", args.quality]
        if film["music"]:
            last += ["--audio", film["music"]]
        steps.append((last, "film " + final))
    if film["check"]:
        steps.append((["check", "--video", final], "check " + final))
    return steps, final


def film_plan_command(args, out):
    """film --plan: no Blender needed. Returns the exit code."""
    try:
        film = read_film(args.file)
    except FilmError as ex:
        out(str(ex), sys.stderr)
        return 1
    code, lines = film_plan(film, args.out)
    out("\n".join(lines), sys.stderr if code else None)
    return code


def film_command(args, blender, out, run=None):
    """film: build each scene, render it, join the parts, check. Returns (code, extra).

    run(sub) runs one parsed step; tests pass a fake one, so the order is checked without Blender.
    """
    try:
        film = read_film(args.file)
    except FilmError as ex:
        out(str(ex), sys.stderr)
        return 1, 0
    problems = film_problems(film)
    if problems:
        out("\n".join(problems), sys.stderr)
        return 1, 0
    steps, final = film_steps(film, args)
    parser = build_parser()
    run = run or (lambda sub: command(sub, blender, out, None))
    for argv, what in steps:
        out("film: " + what, sys.stderr)
        sub = parser.parse_args(argv)
        code, _extra = run(sub)
        if code:
            out("film stopped at " + what, sys.stderr)
            return code, 0
    out("film {:s}: {:d} scene{:s}, {:.2f} s".format(
        final, len(film["scenes"]), "" if len(film["scenes"]) == 1 else "s",
        film["seconds"]))
    return 0, 0


def command(args, blender, out, stdin):
    """Run one command. Returns (exit code, characters of code read from a file or stdin)."""
    name = args.command
    # What Blender prints by itself ("Info: Saved ...") is of no use to the agent. What the
    # helpers say on stderr is ("no GPU drawing ..."), and counted.
    blender.output = lambda text: None
    blender.output_error = lambda text: out(text, sys.stderr)
    if name in ("render", "track") and None not in (args.start, args.end) and \
            args.start > args.end:
        # render said "0 frames in DIR" and ended well: the agent took it for done.
        out("--start {:d} comes after --end {:d}".format(args.start, args.end), sys.stderr)
        return 2, 0
    if name in EXTENSIONS:
        return EXTENSIONS[name].call(args, blender, out)
    if name in ("help", "recipe"):
        # Printed already, Blender or not: here it is only counted.
        return args.help_exit, 0
    elif name == "ping":
        out(state_line(blender.ping()["result"]))
    elif name in ("checkpoint", "restore"):
        return checkpoint(args, blender, out), 0
    elif name == "run":
        code, extra, problem = agent_code(args, stdin,
                                          blender_python(blender.session.get("blender")))
        if problem:
            out(problem, sys.stderr)
            if code:
                failed_add(blender, code, problem)
            return 1, extra
        printed, warned = [], []
        blender.output, blender.output_error = printed.append, warned.append
        short = (lambda text: text) if args.full else cap
        # A step of the agent: `undo` can take it back.
        options = dict(step=True, atomic=args.atomic, quiet=args.quiet and not args.dry,
                       dry=args.dry)
        try:
            result = blender.run(code, kit=True, timeout=args.timeout, **options)
        except BlenderError as ex:
            out(short("".join(printed)))
            out(short("".join(warned)), sys.stderr)
            out(short(trim_error(str(ex))), sys.stderr)
            failed_add(blender, code, trim_error(str(ex)))
            # Taken back with --atomic, else what the step left of its work.
            for line in (blender.response.get("rollback"), blender.response.get("changes")):
                if line:
                    out(line, sys.stderr)
            return 1, extra
        out(short("".join(warned)), sys.stderr)
        text = "".join(printed)
        if result is not None:
            text += json.dumps(result, separators=(",", ":"))
        out(short(text))
        # One line on what the step changed in the scene, none when it changed nothing.
        changes = blender.response.get("changes")
        rollback = blender.response.get("rollback") if args.dry else None
        if args.dry and rollback and rollback.startswith("(rolled back"):
            # A try: not in the history, nothing to save; the line says it is taken back.
            out("dry: {:s} {:s}".format(changes or "no change to the scene", rollback),
                sys.stderr)
            return 0, extra
        if rollback:
            out(rollback, sys.stderr)
        if changes:
            out(changes, sys.stderr)
        history_add(blender, code, changes or args.quiet)
        if changes or args.quiet:
            # A step that changed the scene (--quiet: not told, so any).
            autosave(blender)
        return 0, extra
    elif name == "build":
        try:
            with open(args.file, encoding="utf-8-sig") as fh:
                text = fh.read()
            spec = parse_scene_file(text, args.file)
        except (OSError, UnicodeDecodeError) as ex:
            out("{:s}: {:s}".format(args.file, getattr(ex, "strerror", None) or
                                    "not UTF-8 text: " + str(ex)), sys.stderr)
            return 1, 0
        except SceneFileError as ex:
            out(str(ex), sys.stderr)
            return 1, len(text)
        if args.plan:
            problem, lines = scene_plan(spec)
            out("\n".join(lines), sys.stderr if problem else None)
            return (1 if problem else 0), len(text)
        printed, warned = [], []
        blender.output, blender.output_error = printed.append, warned.append
        try:
            if not args.add:
                # A new scene as a step of its own, as CLAUDE.md does it.
                blender.run(NEW_SCENE, kit=True, step=True)
                history_add(blender, NEW_SCENE, True)
                if isinstance(spec, dict) and "frames" not in spec and "fps" not in spec:
                    # A new scene starts empty, also without frames: not with the cube, light
                    # and camera of the factory scene (an add: cube became Cube.001).
                    spec = dict({"frames": 1}, **spec)
            built = "result = build_scene({!r})".format(spec)
            code = blender.run(built, kit=True, timeout=args.timeout, step=True, atomic=True)
            history_add(blender, built, True)
        except BlenderError as ex:
            out(cap("".join(warned)), sys.stderr)
            out(cap(trim_error(str(ex))), sys.stderr)
            if blender.response.get("rollback"):
                out(blender.response["rollback"], sys.stderr)
            return 1, len(text)
        out(cap("".join(warned)), sys.stderr)
        if args.to:
            with open(target(args.to), "w", encoding="utf-8") as fh:
                fh.write("# built from {:s}\n{:s}\n".format(args.file, code))
        calls = len(code.splitlines())
        out("built {:s}: {:d} helper calls{:s}".format(
            args.file, calls, ", the code in " + args.to if args.to else "") +
            ("\n" + code if args.code else ""))
        if blender.response.get("changes"):
            out(blender.response["changes"], sys.stderr)
        autosave(blender)
        return 0, len(text)
    elif name == "preset":
        return preset_command(args, blender, out)
    elif name == "film":
        return film_command(args, blender, out)
    elif name == "undo":
        undone, line = blender.run("result = _aif['_undo']({:d})".format(args.steps), kit=True)
        history_undo(blender.key(), undone)
        out(line, None if undone else sys.stderr)
        return (0 if undone else 1), 0
    elif name == "reset":
        response = blender.request(type="reset")
        if not response.get("ok"):
            raise BlenderError(response.get("error", "unknown error"))
    elif name == "history":
        steps = history_steps(blender.key())
        if not steps:
            out("No steps yet: the history keeps every run and build step that worked",
                sys.stderr)
            return 1, 0
        if args.save:
            with open(target(args.save), "w", encoding="utf-8") as fh:
                fh.write(history_text(steps, blender.session["pid"]))
            out("saved {:d} steps to {:s}: replay {:s} runs them again".format(
                len(steps), args.save, args.save))
            return 0, 0
        shown = list(enumerate(steps, 1))[-max(1, args.count):]
        lines = ["{:3d} {:s} {:s} {:s}".format(number, step.get("time", ""),
                                               "~" if step.get("changed") else " ",
                                               first_line(step["code"]))
                 for number, step in shown]
        if len(shown) < len(steps):
            lines.append("{:d} steps before; history --save FILE has all".format(
                len(steps) - len(shown)))
        out("\n".join(lines))
    elif name == "replay":
        try:
            with open(args.file, encoding="utf-8-sig") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as ex:
            out("{:s}: {:s}".format(args.file, getattr(ex, "strerror", None) or str(ex)),
                sys.stderr)
            return 1, 0
        steps = replay_steps(text)
        if not steps or not 1 <= args.start <= len(steps):
            out("No step {:d} in {:s}, it has {:d}".format(args.start, args.file, len(steps)),
                sys.stderr)
            return 1, len(text)
        began, python = time.monotonic(), blender_python(blender.session.get("blender"))
        printed, warned = [], []
        blender.output, blender.output_error = printed.append, warned.append
        for number, code in enumerate(steps[args.start - 1:], args.start):
            problem = syntax_error(code, python)
            try:
                if problem:
                    raise BlenderError(problem)
                blender.run(code, kit=True, timeout=args.timeout, step=True)
            except BlenderError as ex:
                out(cap("".join(warned)), sys.stderr)
                out(cap(trim_error(str(ex))), sys.stderr)
                out("replay stopped at step {:d} of {:d} ({:s}): the scene as far as it got; "
                    "replay {:s} --from {:d} once it is fixed".format(
                        number, len(steps), first_line(code, 40), args.file, number),
                    sys.stderr)
                return 1, len(text)
            changes = blender.response.get("changes")
            history_add(blender, code, changes)
            if changes:
                autosave(blender)
        out(cap("".join(warned)), sys.stderr)
        count = len(steps) - args.start + 1
        out("replayed {:d} step{:s} of {:s} in {:s}".format(
            count, "" if count == 1 else "s", args.file, duration(time.monotonic() - began)))
        return 0, len(text)
    elif name == "gc":
        before = blender.ping()["result"].get("rss_mb")
        line = blender.run("result = _aif['aif_gc']()", kit=True)
        after = blender.ping()["result"].get("rss_mb")
        out("{:s}; Blender {} -> {} MB".format(line, before, after))
    elif name == "scene" and args.diff and args.text:
        out("scene: --diff or --text, not both", sys.stderr)
        return 2, 0
    elif name == "scene" and args.json and (args.diff or args.text):
        out("scene --json: not with --diff or --text", sys.stderr)
        return 2, 0
    elif name == "scene" and args.diff:
        return scene_diff(blender, out, args.diff), 0
    elif name == "scene" and args.text:
        out("{:s}: {:s}".format(args.text, blender.run("result = _aif['aif_scene_text']({!r})"
                                                         .format(target(args.text)), kit=True)))
    elif name == "scene":
        facts = blender.run("result = _aif['aif_summary']({:s})".format(
            "as_json=True" if args.json else ""), kit=True)
        out(json_line(facts) if args.json else facts)
    elif name == "vars":
        out(blender.run("result = _aif['aif_vars'](globals())", kit=True))
    elif name == "look":
        if args.gray and args.views:
            out("look: --gray or --views, not both", sys.stderr)
            return 2, 0
        found = blender.run(
            "result = _aif['aif_look']({!r}, {:d}, {!r}, {!r}, {!r}, {!r}, {!r}, {!r})".format(
                target(args.file), args.width, args.frame, args.fast, args.crop, args.views,
                args.shading, args.gray), kit=True)
        out.picture(args.file, found[:2])
        if len(found) > 2:
            out(found[2])
    elif name == "pick":
        out(blender.run("result = _aif['aif_pick']({!r}, {!r}, {:d}, {!r})".format(
            args.x, args.y, args.width, args.frame), kit=True))
    elif name == "preview":
        out.picture(args.file, blender.run(
            "result = _aif['aif_preview']({!r}, {:d}, {:d}, {:d})".format(
                target(args.file), args.count, args.columns, args.width), kit=True))
    elif name == "inspect" and args.json and args.why:
        out("inspect --json: not with --why", sys.stderr)
        return 2, 0
    elif name == "inspect" and args.why:
        out("\n".join(blender.run("result = _aif['aif_why']({!r})".format(args.name), kit=True)))
    elif name == "inspect":
        found, facts = blender.run("result = _aif['aif_inspect']({!r}{:s})".format(
            args.name, ", as_json=True" if args.json else ""), kit=True)
        if args.json:
            out(json_line(facts))
            return (0 if found else 1), 0
        out(facts, None if found else sys.stderr)
        return (0 if found else 1), 0
    elif name == "track" and args.json and args.csv:
        out("track --json: not with --csv", sys.stderr)
        return 2, 0
    elif name == "track":
        found, facts = blender.run(
            "result = _aif['aif_track']({!r}, {!r}, {!r}, {!r}, csv={!r}{:s})".format(
                args.name, args.start, args.end, args.step, bool(args.csv),
                ", as_json=True" if args.json else ""), kit=True)
        if args.json:
            out(json_line(facts))
            return (0 if found else 1), 0
        if found and args.csv:
            with open(target(args.csv), "w") as f:
                f.write(facts)
            out("{:d} rows to {:s}".format(facts.count("\n") - 1, args.csv))
            return 0, 0
        out(facts, None if found else sys.stderr)
        return (0 if found else 1), 0
    elif name == "import":
        try:
            at = tuple(float(v) for v in args.at.split(","))
        except ValueError:
            at = ()
        if len(at) != 3:
            out("--at is X,Y,Z, like 0,0,0", sys.stderr)
            return 1, 0
        if not picture_ok(args.look, out):
            return 1, 0
        if args.look:
            target(args.look)
        if args.probe:
            out(blender.run("result = _aif['aif_probe']({!r}, {!r})".format(
                args.file, args.look), kit=True, timeout=0))
            return 0, 0
        out(blender.run("result = _aif['aif_import']({!r}, {!r}, {!r}, {!r}, {!r}, {!r})".format(
            args.file, args.size, not args.no_ground, at, args.name, args.look), kit=True,
            timeout=0))
        if args.look:
            out("picture: {:s}".format(args.look))
    elif name == "export":
        ending = os.path.splitext(args.file)[1].lower()
        if args.web and ending not in (".glb", ".gltf"):
            out("--web shows a .glb or .gltf file, not {:s}".format(ending or args.file),
                sys.stderr)
            return 1, 0
        if args.source and args.objects:
            out("--from converts a whole file: --objects picks in the scene", sys.stderr)
            return 1, 0
        if not picture_ok(args.look, out):
            return 1, 0
        target(args.file)
        if args.look:
            target(args.look)
        # Relative, as the agent typed it: Blender runs in the agent's directory, and the line
        # it reads back is shorter.
        if args.source:
            code = "result = _aif['aif_convert']({!r}, {!r}, {!r}, {!r}, {!r})".format(
                args.source, args.file, not args.no_modifiers, args.look, args.engine)
        else:
            code = "result = _aif['aif_export']({!r}, {!r}, {!r}, {!r}, {!r})".format(
                args.file, args.objects, not args.no_modifiers, args.look, args.engine)
        out(blender.run(code, kit=True, timeout=0))
        if args.look:
            out("picture: {:s}".format(args.look))
        if args.web:
            out("page: {:s}".format(web_page(args.file)))
    elif name == "deliver":
        if not args.file.lower().endswith(".blend"):
            out("deliver writes a .blend file", sys.stderr)
            return 1, 0
        target(args.file)
        out(blender.run("result = _aif['aif_deliver']({!r})".format(args.file), kit=True,
                        timeout=0))
    elif name == "visible":
        out(blender.run("result = _aif['aif_visible']({!r})".format(args.frame), kit=True,
                        timeout=0))
    elif name == "imgstats":
        if not os.path.isfile(args.file):
            out("No file {:s}".format(args.file), sys.stderr)
            return 1, 0
        out(blender.run("result = _aif['aif_imgstats']({!r}, {!r})".format(
            os.path.abspath(args.file), [tuple(at) for at in args.at or []]), kit=True))
    elif name == "critique":
        if args.file and not os.path.isfile(args.file):
            out("No file {:s}".format(args.file), sys.stderr)
            return 1, 0
        lines = blender.run("result = _aif['aif_critique']({!r}, {!r}, {:d})".format(
            os.path.abspath(args.file) if args.file else None, args.frame, args.width),
            kit=True)
        out("\n".join(lines))
    elif name == "diff":
        for path in (args.first, args.second):
            if not os.path.isfile(path):
                out("No file {:s}".format(path), sys.stderr)
                return 1, 0
        out(blender.run("result = _aif['aif_diff']({!r}, {!r}, {!r})".format(
            os.path.abspath(args.first), os.path.abspath(args.second),
            args.out and target(args.out)), kit=True))
    elif name == "measure":
        out(blender.run("result = _aif['aif_measure']({!r}, {!r}, {!r})".format(
            args.first, args.second, args.third), kit=True))
    elif name == "api":
        # Looked up in the Blender that runs: Blender 5 renamed much that the agent remembers.
        found, text = blender.run("result = _aif['aif_api']({!r}, {!r}, {!r})".format(
            args.name, args.grep, args.full), kit=True)
        out(text, None if found else sys.stderr)
        return (0 if found else 1), 0
    elif name == "render" and args.detach:
        args.changed = render_changed(args)
        return detach_render(args, blender, out), 0
    elif name == "jobs":
        return show_jobs(blender, out, args.cancel), 0
    elif name == "simulate":
        if args.apply is not None:
            return apply_simulate(blender, out, args.apply, args.force), 0
        if args.detach:
            return detach_simulate(blender, out), 0
        began = time.monotonic()
        count, first, last = blender.run(
            "result = [bake(), bpy.context.scene.frame_start, bpy.context.scene.frame_end]",
            kit=True)
        out("{:d} simulations baked over frames {:d}-{:d} in {:s}".format(
            count, first, last, duration(time.monotonic() - began)))
    elif name == "wait":
        return wait_jobs(blender, out, args.id, args.timeout), 0
    elif name == "render" and args.estimate:
        seconds, frames, learned = blender.run(
            "result = _aif['aif_estimate']({!r}, {!r}, {:d}, {!r})".format(
                args.start, args.end, args.every, args.draft), kit=True, timeout=0)
        out("about {:s} a frame, {:s} for {:d} frames{:s}".format(
            duration(seconds), duration(seconds * frames), frames,
            "; learned from {:d} render{:s} after an estimate".format(
                learned, "" if learned == 1 else "s") if learned else ""))
    elif name == "still":
        width, height = blender.run("result = _aif['aif_still']({!r}, {!r}, {!r})".format(
            target(args.file), args.frame, args.transparent), kit=True, timeout=0)
        # A picture to deliver: the agent need not read it, it is not counted as one.
        out("{:s} {:d}x{:d}".format(args.file, width, height))
    elif name == "render":
        directory = target_folder(args.directory)
        time_start = time.monotonic()
        # All frames in one request, without a time limit; unless they would take longer than
        # the agent's tool waits: then the frames so far, and the rest in the background.
        budget = 0.0 if args.wait else render_budget()
        args.changed = render_changed(args)
        found = blender.run("result = _aif['aif_render']({!r}, {!r}, {!r}, {:d}, {!r}, {!r}, "
                            "{!r}, {!r})".format(directory, args.start, args.end, args.every,
                                                 args.missing, budget or None, args.draft,
                                                 args.changed), kit=True, timeout=0)
        count, total = found[:2] if budget or args.changed else (found, found)
        kept = ", {:d} unchanged kept{:s}".format(
            found[2], " (render --all: all)" if args.changed == "auto" else "") \
            if args.changed is True or (args.changed and found[2]) else ""
        if args.changed == "auto":
            # What the scene allowed: frames kept by their prints, or all of them.
            args.changed = bool(found[3])
        seconds = time.monotonic() - time_start
        if count == total:
            out("{:d} frames in {:s}{:s}, {:.0f} s".format(count, args.directory, kept, seconds))
            return 0, 0
        rest = argparse.Namespace(**vars(args))
        # The rest: those without a file; with --changed those that changed, which the frames
        # rendered here are not anymore.
        rest.missing, rest.detach = not args.changed, 1
        said = []
        code = detach_render(rest, blender, lambda text, stream=None: said.append(text))
        each = seconds / max(1, count)
        out("{:d} of {:d} frames in {:s}, {:s} a frame: all would take about {:s}, the other "
            "{:d} render in the background{:s} (render --wait: all in the step)".format(
                count, total, args.directory, duration(each), duration(each * total),
                total - count, ": " + said[0] if code == 0 and said else ""),
            None if code == 0 else sys.stderr)
        if code:
            out(" ".join(said), sys.stderr)
        return code, 0
    elif name == "video":
        if no_folder(args.directory, out) or frames_rendering(blender, args.directory, out):
            return 1, 0
        frames = blender.run("result = _aif['aif_encode']({!r}, {!r}, {!r}, {!r}, {!r}, "
                             "{!r})".format(os.path.abspath(args.directory), target(args.file),
                                            args.fps, args.quality, args.audio and
                                            os.path.abspath(args.audio), args.prores),
                             kit=True, timeout=0)
        out("{:s}, {:d} frames".format(args.file, frames))
    elif name == "concat":
        if len(args.files) < 2:
            out("concat VIDEO [VIDEO ...] FILE: the videos, then the film to write", sys.stderr)
            return 1, 0
        missing = [path for path in args.files[:-1] if not os.path.isfile(path)]
        if missing:
            out("no video {:s}".format(", ".join(missing)), sys.stderr)
            return 1, 0
        frames, seconds, parts = blender.run(
            "result = _aif['aif_concat']({!r}, {!r}, {!r}, {!r}, {!r})".format(
                [os.path.abspath(path) for path in args.files[:-1]], target(args.files[-1]),
                args.audio and os.path.abspath(args.audio), args.fade, args.quality),
            kit=True, timeout=0)
        out("{:s}, {:d} frames, {:s} from {:d} video{:s}".format(
            args.files[-1], frames, duration(seconds), parts, "" if parts == 1 else "s"))
    elif name in ("trim", "cut"):
        if not os.path.isfile(args.file):
            out("No file {:s}".format(args.file), sys.stderr)
            return 1, 0
        path = target(args.out)
        if os.path.abspath(args.file) == path:
            out("{}: the output is the input: another name".format(name), sys.stderr)
            return 1, 0
        frames, seconds = blender.run(
            "result = _aif['aif_{}']({!r}, {!r}, {!r}, {!r}, {!r})".format(
                name, os.path.abspath(args.file), path, args.start, args.end, args.quality),
            kit=True, timeout=0)
        out("{:s}, {:d} frames, {:s}".format(args.out, frames, duration(seconds)))
    elif name == "thumbnail":
        size = re.fullmatch(r"(\d+)x(\d+)", args.size)
        if not size or not all(8 <= int(v) <= 8192 for v in size.groups()):
            out("--size is WIDTHxHEIGHT, 1280x720, not {:s}".format(args.size), sys.stderr)
            return 1, 0
        if not os.path.exists(args.source):
            out("no folder or video {:s}".format(args.source), sys.stderr)
            return 1, 0
        number, width, height = blender.run(
            "result = _aif['aif_thumbnail']({!r}, {!r}, {!r}, {!r}, {!r})".format(
                os.path.abspath(args.source), target(args.file), args.frame, args.title,
                [int(v) for v in size.groups()]), kit=True, timeout=0)
        out("{:s} {:d}x{:d}, frame {:d}".format(args.file, width, height, number))
    elif name == "grade":
        count = blender.run("result = _aif['aif_grade']({!r}, {!r}, {!r}, {!r})".format(
            os.path.abspath(args.source), target(args.out), os.path.abspath(args.lut),
            args.strength), kit=True, timeout=0)
        out("{:s}: {:d} picture{:s} graded".format(args.out, count, "" if count == 1 else "s"))
    elif name == "inbetween":
        if no_folder(args.directory, out):
            return 1, 0
        count, rate = blender.run("result = _aif['aif_inbetween']({!r}, {!r}, {!r})".format(
            os.path.abspath(args.directory), os.path.abspath(args.out), args.factor), kit=True,
            timeout=0)
        out("{:d} frames in {:s} at {:g} a second: video {:s} FILE".format(
            count, args.out, rate, args.out))
    elif name == "sheet":
        if os.path.isfile(args.directory) and os.path.splitext(args.directory)[1].lower() in (
                ".mp4", ".mov", ".mkv", ".webm", ".gif", ".avi"):
            out.picture(args.file, blender.run(
                "result = _aif['aif_sheet_video']({!r}, {!r}, {:d}, {:d}, {:d})".format(
                    os.path.abspath(args.directory), target(args.file), args.count,
                    args.columns, args.width), kit=True, timeout=0))
            return 0, 0
        if no_folder(args.directory, out):
            return 1, 0
        if args.shots:
            picks = blender.run("result = _aif['aif_shot_frames']({!r})".format(
                os.path.abspath(args.directory)), kit=True)
            if not picks:
                out("no frames of the shots in {:s}".format(args.directory), sys.stderr)
                return 1, 0
            out.picture(args.file, blender.run(
                "result = _aif['aif_sheet']({!r}, {!r}, {:d}, 3, {:d}, frames={!r})".format(
                    os.path.abspath(args.directory), target(args.file), len(picks),
                    args.width, picks), kit=True))
            return 0, 0
        # No more columns than frames: empty cells would cost the agent pixels for nothing.
        columns = max(1, min(args.columns, args.count, frame_count(args.directory)))
        out.picture(args.file, blender.run(
            "result = _aif['aif_sheet']({!r}, {!r}, {:d}, {:d}, {:d})".format(
                os.path.abspath(args.directory), target(args.file), args.count, columns,
                args.width), kit=True))
    elif name == "load":
        path = os.path.abspath(os.path.expanduser(args.file))
        if not os.path.isfile(path):
            out("no file {:s}".format(args.file), sys.stderr)
            return 1, 0
        out(blender.run(_load_code(path), timeout=100))
    elif name == "save":
        blender.run("bpy.ops.wm.save_as_mainfile(filepath={!r})".format(target(args.file)))
    elif name == "criteria":
        found = blender.run("result = accept(*{!r}, clear={!r})".format(
            args.lines, args.clear), kit=True)
        out("{:d} criteria{:s}".format(len(found), ":\n" + "\n".join(
            "  " + line for line in found) if found else ": criteria \"Ball visible in shot 2\" "
            "adds one"))
    elif name == "shotlist":
        out("\n".join(blender.run("result = _aif['aif_shots']()", kit=True)))
    elif name == "storyboard":
        size, lines = blender.run("result = _aif['aif_storyboard']({!r}, {:d}, {:d})".format(
            target(args.file), args.width, args.columns), kit=True)
        out.picture(args.file, size)
        out("\n".join(lines))
    elif name == "report":
        if args.frames and no_folder(args.frames, out):
            return 1, 0
        path = target(args.file)
        found = blender.run("result = _aif['qc_run']({!r}, {!r}, None)".format(
            args.frames and os.path.abspath(args.frames),
            args.video and os.path.abspath(args.video)), kit=True)
        text = report_text(path, blender.run("result = _aif['aif_summary']()", kit=True),
                           history_steps(blender.key()), found, Usage(blender).text(),
                           blender.ping().get("result") or {}, args)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        errors = sum(level == "E" for level, _code, _text in found)
        out("wrote {:s}: {:d} steps, {:d} problems{:s}, {:d} pictures".format(
            args.file, len(history_steps(blender.key())), len(found),
            " ({:d} E)".format(errors) if errors else "", text.count("\n![")))
    elif name == "check":
        if args.directory and no_folder(args.directory, out):
            return 1, 0
        if args.loop and not args.directory:
            out("check --loop looks at rendered frames: check DIR --loop", sys.stderr)
            return 1, 0
        if args.audio is True and not args.video:
            out("check --audio needs --video FILE or --audio FILE", sys.stderr)
            return 1, 0
        if isinstance(args.audio, str) and not os.path.isfile(args.audio):
            out("no sound file {:s}".format(args.audio), sys.stderr)
            return 1, 0
        audio = os.path.abspath(args.audio) if isinstance(args.audio, str) else args.audio
        found = blender.run("result = _aif['qc_run']({!r}, {!r}, {!r}, {!r}, {!r})".format(
            args.directory and os.path.abspath(args.directory),
            args.video and os.path.abspath(args.video), args.frames, args.loop, audio), kit=True)
        status = 1 if any(level == "E" for level, _code, _text in found) else 0
        if args.json:
            out(json_line(check_json(found)))
            return status, 0
        # Nothing to say when all is well. Errors first.
        for level, code, text in sorted(found, key=lambda finding: finding[0]):
            out("{:s} {:s}: {:s}".format(level, code, text))
        return status, 0
    return 0, 0


# The second Blender of render --detach: opens the copy of the scene, renders frame after frame,
# writes how far it is after each, stops when its cancel file appears.
# The first lines of a job script (JOB_SCRIPT, SIM_SCRIPT). Windows on ARM, now and then (about
# 1 start in 100 on CI): the bpy module does not load, "DLL load failed while importing bpy", and
# the job ended at 0 frames; the next process loads it (start retries the same way). The job runs
# once more in a process of its own, which this one waits for: the process ID the client keeps
# stays alive while the job runs, its output goes on in the same file.
JOB_IMPORT = r'''
import json, os, sys, time, traceback
try:
    import bpy
except ImportError as ex:
    _tries = int(os.environ.get("AIF_JOB_TRIES", "0"))
    if "DLL load failed" not in str(ex) or _tries >= 2:
        raise
    import subprocess
    print("bpy did not load, once more: " + str(ex), flush=True)
    time.sleep(0.5)
    sys.exit(subprocess.call([sys.executable] + sys.argv,
                             env=dict(os.environ, AIF_JOB_TRIES=str(_tries + 1))))
'''


JOB_SCRIPT = JOB_IMPORT + r'''JOB = json.loads({job!r})
if JOB.get("relative"):
    # On another machine (render --detach A,B): its files are next to this script.
    for name in ("directory", "blend", "state", "here", "cache"):
        JOB[name] = os.path.join(os.path.dirname(os.path.abspath(__file__)), JOB[name])
    os.makedirs(JOB["directory"], exist_ok=True)
{loader}

def write(**state):
    state.update(id=JOB["id"], total=len(JOB["frames"]), pid=os.getpid(),
                 directory=JOB["shown"], started=JOB["started"], skipped=skipped)
    if os.environ.get("AIF_JOB_RESTARTED"):
        state.update(restarts=int(os.environ.get("AIF_JOB_RESTARTS", "1")),
                     restarted=os.environ["AIF_JOB_RESTARTED"])
    with open(JOB["state"] + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    for attempt in range(50):
        try:
            os.replace(JOB["state"] + ".tmp", JOB["state"])
            break
        except PermissionError:
            # Windows: while the client reads the state file, it cannot be replaced (WinError
            # 5). The client reads it in a moment: try again, for a second at most.
            if attempt == 49:
                raise
            time.sleep(0.02)
    # For the job on this side of ssh (render --detach A,B), which reads what this one prints.
    print("AIF-JOB " + json.dumps(state), flush=True)

# Started again after a crash (job_restart): the frames this job wrote before stay, but the last
# of them, which the crash may have cut short.
frames, skipped = JOB["frames"], 0
if os.environ.get("AIF_JOB_RESTARTED"):
    written = [f for f in frames if os.path.exists(os.path.join(JOB["directory"], "%04d.png" % f))
               and os.path.getmtime(os.path.join(JOB["directory"], "%04d.png" % f)) >=
               JOB["started"] - 1]
    keep = set(written[:-1])
    frames, skipped = [f for f in frames if f not in keep], len(keep)
done = skipped
try:
    write(state="running", done=done)
    bpy.ops.wm.open_mainfile(filepath=JOB["blend"])
    kit = _aif_kit_load(JOB["kit"], JOB["cache"], root=JOB["here"])
    if kit is None:
        sources = []
        for name in ("kit.py", "qc.py"):
            with open(os.path.join(JOB["here"], name), encoding="utf-8") as fh:
                sources.append((name, fh.read()))
        kit = _aif_kit_load(JOB["kit"], JOB["cache"], sources, root=JOB["here"])
    scene = bpy.context.scene
    if scene.render.engine == 'CYCLES' and scene.cycles.device == 'GPU':
        # The GPU is a preference of Blender, not saved in the file: chosen again here.
        kit["use_gpu"]()
    # Cycles keeps what stays the same from frame to frame (aif_render): this copy of the
    # scene ends with the job.
    scene.render.use_persistent_data = True
    began = time.time()
    # A draft is a preview: Cycles draws it where only a software GPU would (look, aif_render).
    import contextlib
    with kit["_png"](scene.render.image_settings), (
            kit["_previewing"]() if JOB.get("draft") else contextlib.nullcontext()):
        for frame in frames:
            if os.path.exists(JOB["state"] + ".cancel"):
                write(state="cancelled", done=done, seconds=time.time() - began)
                break
            kit["aif_render_frame"](frame, os.path.join(JOB["directory"], "%04d.png" % frame))
            done += 1
            write(state="running", done=done, seconds=time.time() - began)
        else:
            write(state="done", done=done, seconds=time.time() - began)
except BaseException:
    write(state="failed", done=done, error=traceback.format_exc().strip().split("\n")[-1])
finally:
    try:
        os.remove(JOB["blend"])
    except OSError:
        pass
'''


# render --detach A,B: a job on this machine for each other one. It copies the scene, a job script
# (JOB_SCRIPT, its paths next to it) and the helpers there with scp, runs Blender there with
# ssh, keeps the state file here as the job there prints it, and copies the frames back.
REMOTE_SCRIPT = r'''
import json, os, queue, shlex, signal, subprocess, sys, threading, time
JOB = json.loads({job!r})
SSH = shlex.split(JOB["ssh"]) + [JOB["host"]]
SCP = shlex.split(JOB["scp"])
began = time.time()


class Cancelled(Exception):
    pass


cancelling = []


def cancelled(*_):
    # Once: jobs --cancel writes the cancel file and sends SIGTERM; the second of them, while the
    # job there is being stopped, would cut that short (frames not fetched, its folder left).
    if not cancelling:
        cancelling.append(True)
        raise Cancelled()


# jobs --cancel ends this process with SIGTERM: the job there is stopped first.
signal.signal(signal.SIGTERM, cancelled)


def write(**state):
    state.update(id=JOB["id"], total=len(JOB["frames"]), pid=os.getpid(), host=JOB["host"],
                 directory=JOB["shown"], started=JOB["started"])
    with open(JOB["state"] + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    for attempt in range(50):
        try:
            os.replace(JOB["state"] + ".tmp", JOB["state"])
            break
        except PermissionError:
            # Windows: while the client reads the state file, it cannot be replaced (WinError
            # 5). The client reads it in a moment: try again, for a second at most.
            if attempt == 49:
                raise
            time.sleep(0.02)


def run(argv, what):
    done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        lines = (done.stderr + done.stdout).strip().splitlines() or ["exit %d" % done.returncode]
        raise RuntimeError("%s on %s: %s" % (what, JOB["host"], lines[-1]))
    return done.stdout


def fetch():
    run(SCP + [JOB["host"] + ":" + remote + "/frames/*.png", JOB["directory"] + "/"], "scp")


done, remote, process, there = 0, None, None, {{}}
try:
    write(state="starting", done=0)
    remote = run(SSH + ["mktemp -d"], "ssh").strip().splitlines()[-1]
    files = [os.path.join(JOB["stage"], name) for name in ("scene.blend", "job.py")]
    files += [os.path.join(JOB["here"], name) for name in ("kit.py", "qc.py")]
    run(SCP + files + [JOB["host"] + ":" + remote + "/"], "scp")
    blender = JOB["blender"]
    command = [blender, "job.py"] if os.path.basename(blender).startswith("python") else \
        [blender, "-b", "--factory-startup", "--python", "job.py"]
    # Its temporary files in that folder too: a Blender stopped by jobs --cancel leaves them.
    process = subprocess.Popen(
        SSH + ["cd {{0}} && TMPDIR={{0}} {{1}}".format(shlex.quote(remote),
                                                     " ".join(map(shlex.quote, command)))],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True)
    lines, tail = queue.Queue(), []

    def read():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    while True:
        if os.path.exists(JOB["state"] + ".cancel"):
            cancelled()
        try:
            line = lines.get(timeout=0.5)
        except queue.Empty:
            continue
        if line is None:
            break
        tail = (tail + [line.rstrip()])[-5:]
        if line.startswith("AIF-JOB "):
            there = json.loads(line[8:])
            done = there.get("done", done)
            write(state="running", done=done, seconds=time.time() - began)
    process.wait()
    if there.get("state") != "done":
        raise RuntimeError(there.get("error") or "Blender on %s ended: %s" % (
            JOB["host"], (tail or ["no output"])[-1]))
    fetch()
    write(state="done", done=done, seconds=time.time() - began)
except Cancelled:
    if there.get("pid"):
        # Until it has ended (5 s at most): a frame it writes later would make its folder again.
        subprocess.run(SSH + ["kill {{0}}; i=0; while kill -0 {{0}} 2>/dev/null && [ $i -lt 50 ]; "
                              "do sleep 0.1; i=$((i+1)); done".format(there["pid"])],
                       capture_output=True, stdin=subprocess.DEVNULL)
    if process:
        process.kill()
    # The frames done there, as render --detach keeps them.
    try:
        if done:
            fetch()
    except Exception:
        pass
    write(state="cancelled", done=done, seconds=time.time() - began)
except Exception as ex:
    write(state="failed", done=done, error=str(ex))
finally:
    if process and process.poll() is None:
        process.kill()
    if remote:
        subprocess.run(SSH + ["rm -rf " + shlex.quote(remote)], capture_output=True,
                       stdin=subprocess.DEVNULL)
    for name in ("scene.blend", "job.py"):
        try:
            os.remove(os.path.join(JOB["stage"], name))
        except OSError:
            pass
    try:
        os.rmdir(JOB["stage"])
    except OSError:
        pass
'''


def remote_settings():
    """(ssh, scp, Blender there) for render --detach A,B: BLENDER_AI_FIRST_SSH, _SCP (programs with
    their options), _REMOTE_BLENDER (blender on the PATH there by default)."""
    return (os.environ.get("BLENDER_AI_FIRST_SSH") or "ssh -o BatchMode=yes",
            os.environ.get("BLENDER_AI_FIRST_SCP") or "scp -q -o BatchMode=yes",
            os.environ.get("BLENDER_AI_FIRST_REMOTE_BLENDER") or "blender")


def jobs_dir(blender):
    return os.path.join(session_dir(), "jobs-" + blender.key())


# Seconds a render may take in the step: once its frames say it would take longer, the rest
# goes on in the background (render --detach --missing). Below the 120 s a tool waits.
RENDER_BUDGET = 80.0


def render_budget():
    """RENDER_BUDGET, or BLENDER_AI_FIRST_RENDER_BUDGET; 0: no limit."""
    try:
        return max(0.0, float(os.environ.get("BLENDER_AI_FIRST_RENDER_BUDGET", RENDER_BUDGET)))
    except ValueError:
        return RENDER_BUDGET


def render_changed(args):
    """What render passes to aif_render as `changed`: True with --changed; False with --all or
    --missing; else "auto": the frames whose scene did not change since they were rendered are
    kept, where the fingerprint sees all of the scene (kit _print_complete)."""
    if args.changed:
        return True
    return False if args.all or args.missing else "auto"


def detach_render(args, blender, out):
    """render --detach: a second Blender renders the scene as it is now. Returns the exit code."""
    import shutil
    executable = blender.session.get("executable")
    if not executable:
        out("This Blender did not say what runs it: start it again with python3 client.py start",
            sys.stderr)
        return 1
    hosts = args.detach if isinstance(args.detach, list) else None
    folder = jobs_dir(blender)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    number = 1 + max([int(m.group(1)) for m in (re.match(r"render-(\d+)\.json$", n)
                                                 for n in os.listdir(folder)) if m] or [0])
    directory = target_folder(args.directory)
    first = os.path.join(folder, "render-{:d}.blend".format(number))
    frames = blender.run("result = _aif['aif_detach']({!r}, {!r}, {!r}, {!r}, {:d}, {!r}, {!r}, "
                         "{!r})".format(directory, first, args.start, args.end, args.every,
                                        args.missing, getattr(args, "draft", False),
                                        getattr(args, "changed", False)), kit=True, timeout=0)
    if not frames:
        out("nothing to render: the frames in {:s} are there{:s}".format(
            args.directory, ", unchanged" if getattr(args, "changed", False) else ""))
        return 0
    # With hosts one part on each, frames shared out as to parts.
    parts = len(hosts[:len(frames)]) if hosts else max(1, min(args.detach, len(frames)))
    # Each part takes every core, the system shares them out. A fixed share (a quarter of the
    # cores for each of 4) made Cycles of Blender 4.x twice as slow, 4 parts slower than one.
    names = []
    version = kit_version()
    ssh, scp, remote_blender = remote_settings()
    for part in range(parts):
        job_id = "render-{:d}".format(number + part)
        host = hosts[part] if hosts else "here"
        # Every Nth frame, so each part has some of the start and of the end of the film.
        mine = frames[part::parts]
        state = os.path.join(folder, job_id + ".json")
        started = time.time()
        script = os.path.join(folder, job_id + ".py")
        if host == "here":
            blend = os.path.join(folder, job_id + ".blend")
            if blend != first:
                # A copy each: a job removes its copy when it ends, while others may still load.
                shutil.copyfile(first, blend)
            job = dict(id=job_id, frames=mine, directory=directory, shown=args.directory,
                       blend=blend, state=state, here=HERE, started=started, kit=version,
                       cache=os.path.join(session_dir(), KIT_CACHE),
                       draft=bool(getattr(args, "draft", False)))
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(JOB_SCRIPT.format(job=json.dumps(job), loader=KIT_LOADER))
            command = [executable, script] if blender.session.get("module") else \
                [executable, "-b", "--factory-startup", "--python", script]
            environ = dict(os.environ, BLENDER_AI_FIRST_GPU="off") \
                if blender.session.get("gpu") == "off" else None
        else:
            # What goes to the host, with paths next to the job script there.
            stage = os.path.join(folder, job_id + ".stage")
            os.makedirs(stage, mode=0o700, exist_ok=True)
            shutil.copyfile(first, os.path.join(stage, "scene.blend"))
            job = dict(id=job_id, frames=mine, directory="frames", shown=args.directory,
                       blend="scene.blend", state="state.json", here=".", started=started,
                       kit=version, cache=KIT_CACHE, relative=True,
                       draft=bool(getattr(args, "draft", False)))
            with open(os.path.join(stage, "job.py"), "w", encoding="utf-8") as fh:
                fh.write(JOB_SCRIPT.format(job=json.dumps(job), loader=KIT_LOADER))
            local = dict(id=job_id, frames=mine, directory=directory, shown=args.directory,
                         state=state, here=HERE, stage=stage, started=started, host=host,
                         ssh=ssh, scp=scp, blender=remote_blender)
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(REMOTE_SCRIPT.format(job=json.dumps(local)))
            command, environ = [sys.executable, script], None
        with open(state, "w", encoding="utf-8") as fh:
            json.dump(dict(id=job_id, state="starting", done=0, total=len(mine), host=host,
                           directory=args.directory, started=started), fh)
        process, _output = launch(command, folder, environ, **job_priority())
        # In a file of its own: the job writes its state file meanwhile.
        with open(os.path.join(folder, job_id + ".pid"), "w", encoding="utf-8") as fh:
            fh.write(str(process.pid))
        if host == "here":
            # How to start it again after a crash (job_restart).
            with open(os.path.join(folder, job_id + ".launch"), "w", encoding="utf-8") as fh:
                json.dump(dict(command=command, gpu_off=environ is not None, restarts=0), fh)
        names.append(job_id)
    if hosts and hosts[0] != "here":
        # No job here loads it.
        with contextlib.suppress(OSError):
            os.remove(first)
    where = " on " + ", ".join(hosts[:parts]) if hosts else ""
    if parts == 1:
        out("{:s}: {:d} frames to {:s} in the background{:s}; jobs, wait".format(
            names[0], len(frames), args.directory, where))
    else:
        out("{:s} to {:s}: {:d} frames in {:d} parts to {:s} in the background{:s}; jobs, "
            "wait".format(names[0], names[-1], len(frames), parts, args.directory, where))
    return 0


# simulate --detach: a second Blender bakes the simulations of a copy of the scene and saves it
# baked; simulate --apply loads that file in place of the scene when the scene is as it was.
SIM_SCRIPT = JOB_IMPORT + r'''JOB = json.loads({job!r})
{loader}

def write(**state):
    state.update(id=JOB["id"], kind="bake", total=JOB["total"], pid=os.getpid(),
                 started=JOB["started"], print=JOB["print"], baked=JOB["baked"],
                 sims=JOB["sims"], directory="")
    with open(JOB["state"] + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    for attempt in range(50):
        try:
            os.replace(JOB["state"] + ".tmp", JOB["state"])
            break
        except PermissionError:
            # Windows: while the client reads the state file, it cannot be replaced (WinError
            # 5). The client reads it in a moment: try again, for a second at most.
            if attempt == 49:
                raise
            time.sleep(0.02)

began = time.time()
shown = [0.0]
try:
    write(state="running", done=0)
    bpy.ops.wm.open_mainfile(filepath=JOB["blend"])
    kit = _aif_kit_load(JOB["kit"], JOB["cache"], root=JOB["here"])
    if kit is None:
        sources = []
        for name in ("kit.py", "qc.py"):
            with open(os.path.join(JOB["here"], name), encoding="utf-8") as fh:
                sources.append((name, fh.read()))
        kit = _aif_kit_load(JOB["kit"], JOB["cache"], sources, root=JOB["here"])

    def progress(scene, *rest):
        now = time.time()
        if now - shown[0] > 0.5:
            shown[0] = now
            write(state="running", done=max(0, scene.frame_current - scene.frame_start + 1),
                  seconds=now - began)
    bpy.app.handlers.frame_change_post.append(progress)
    kit["bake"]()
    bpy.app.handlers.frame_change_post.remove(progress)
    bpy.ops.wm.save_as_mainfile(filepath=JOB["baked"], copy=True)
    write(state="done", done=JOB["total"], seconds=time.time() - began)
except BaseException:
    write(state="failed", done=0, error=traceback.format_exc().strip().split("\n")[-1])
finally:
    try:
        os.remove(JOB["blend"])
    except OSError:
        pass
'''


def detach_simulate(blender, out):
    """simulate --detach: the scene now, baked by a second Blender. Returns the exit code."""
    executable = blender.session.get("executable")
    if not executable:
        out("This Blender did not say what runs it: start it again with python3 client.py start",
            sys.stderr)
        return 1
    folder = jobs_dir(blender)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    number = 1 + max([int(m.group(1)) for m in (re.match(r"bake-(\d+)\.json$", n)
                                                 for n in os.listdir(folder)) if m] or [0])
    job_id = "bake-{:d}".format(number)
    blend = os.path.join(folder, job_id + ".blend")
    info = blender.run("result = _aif['aif_sim_detach']({!r})".format(blend), kit=True, timeout=0)
    first, last = info["frames"]
    state = os.path.join(folder, job_id + ".json")
    started = time.time()
    job = dict(id=job_id, blend=blend, baked=os.path.join(folder, job_id + ".baked.blend"),
               state=state, here=HERE, started=started, kit=kit_version(),
               cache=os.path.join(session_dir(), KIT_CACHE), total=last - first + 1,
               print=info["print"], sims=info["sims"])
    script = os.path.join(folder, job_id + ".py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(SIM_SCRIPT.format(job=json.dumps(job), loader=KIT_LOADER))
    with open(state, "w", encoding="utf-8") as fh:
        json.dump(dict(id=job_id, kind="bake", state="starting", done=0, total=job["total"],
                       started=started, print=info["print"], baked=job["baked"],
                       sims=info["sims"], directory=""), fh)
    command = [executable, script] if blender.session.get("module") else \
        [executable, "-b", "--factory-startup", "--python", script]
    process, _output = launch(command, folder, **job_priority())
    with open(os.path.join(folder, job_id + ".pid"), "w", encoding="utf-8") as fh:
        fh.write(str(process.pid))
    out("{:s}: {:d} simulations over frames {:d}-{:d} baked in the background; go on, then "
        "wait {:s} and simulate --apply".format(job_id, info["sims"], first, last, job_id))
    return 0


def apply_simulate(blender, out, job_id, force=False):
    """simulate --apply: the scene that a simulate --detach baked, loaded in place of this one
    when this one is as it was then (force: anyway). Returns the exit code."""
    bakes = [s for s in job_states(blender) if s.get("kind") == "bake"]
    if not bakes:
        out("No simulate --detach to apply: simulate --detach first", sys.stderr)
        return 1
    if job_id:
        state = next((s for s in bakes if s["id"] == job_id), None)
        if state is None:
            out("No job {:s}, there are: {:s}".format(job_id, " ".join(
                s["id"] for s in bakes)), sys.stderr)
            return 1
    else:
        state = bakes[-1]
    if state["state"] in ("starting", "running"):
        out("{:s} is not done: wait {:s}".format(state["id"], state["id"]), sys.stderr)
        return 1
    if state["state"] != "done" or not os.path.exists(state.get("baked", "")):
        out("{:s}: nothing to apply ({:s}): simulate --detach again".format(
            state["id"], job_line(state)), sys.stderr)
        return 1
    now = blender.run("result = _aif['aif_sim_print']()", kit=True, timeout=0)
    if now != state.get("print") and not force:
        out("The scene changed after simulate --detach ({:s} baked it as it was then): "
            "simulate --detach again, or simulate --apply --force loads that scene, baked, and "
            "drops the changes".format(state["id"]), sys.stderr)
        return 1
    blender.run(RESTORE + "_aif_restore(globals(), {!r}, {!r})\n"
                "del _aif_paths, _aif_restore\n".format(state["id"], state["baked"]))
    state["state"] = "applied"
    with open(os.path.join(jobs_dir(blender), state["id"] + ".json"), "w",
              encoding="utf-8") as fh:
        json.dump(state, fh)
    out("{:s} applied: {:d} simulations baked over {:d} frames".format(
        state["id"], state.get("sims", 0), state.get("total", 0)))
    return 0


def read_job_state(path):
    """The state file of a job, None when it is gone or unreadable. On Windows a job that
    replaces its state file makes it unreadable for a moment (PermissionError): read again,
    for a second at most, so that a job is not missed (wait said "no jobs" while it ran)."""
    for attempt in range(20):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            if attempt == 19:
                return None
            time.sleep(0.05)


def job_states(blender):
    folder = jobs_dir(blender)
    states = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if re.match(r"(render|bake)-\d+\.json$", name):
            state = read_job_state(os.path.join(folder, name))
            if state is not None:
                states.append(state)
    for state in states:
        if not state.get("pid"):
            with contextlib.suppress(OSError, ValueError):
                with open(os.path.join(folder, state["id"] + ".pid"), encoding="utf-8") as fh:
                    state["pid"] = int(fh.read())
        # A job whose process ended without saying so has died. Read once more first: its last
        # state ("done") may have come between the read above and its end (seen on Windows).
        if state.get("state") in ("starting", "running") and state.get("pid") and \
                not pid_alive(state["pid"]):
            state.update(read_job_state(os.path.join(folder, state["id"] + ".json")) or {})
            if state.get("state") in ("starting", "running"):
                state["state"] = "failed"
                state.setdefault("error", "the render process ended without finishing" +
                                 job_output_end(folder, state["pid"]))
                job_restart(folder, state)
    return sorted(states, key=lambda state: (int(state["id"].split("-")[1]), state["id"]))


JOB_RESTARTS = 2


def job_restart(folder, state):
    """A render job here whose Blender crashed (a segfault, killed for memory) starts again, at
    most JOB_RESTARTS times: it renders the frames it had not written. Changes `state` to the
    new run's when it did."""
    path = os.path.join(folder, state["id"] + ".launch")
    try:
        with open(path, encoding="utf-8") as fh:
            how = json.load(fh)
    except (OSError, ValueError):
        return False
    blend = os.path.join(folder, state["id"] + ".blend")
    if how["restarts"] >= JOB_RESTARTS or not os.path.exists(blend) or \
            os.path.exists(os.path.join(folder, state["id"] + ".json.cancel")):
        return False
    how["restarts"] += 1
    # The last line Blender printed says why only when it is a crash's (a killed process prints
    # nothing more: its last line is an ordinary one).
    why = state["error"].partition(": ")[2]
    if not re.search(r"fault|killed|abort|error|memory|signal|exception", why, re.I):
        why = "it ended without a word"
    environ = dict(os.environ, AIF_JOB_RESTARTED=why[:120], AIF_JOB_RESTARTS=str(
        how["restarts"]), **({"BLENDER_AI_FIRST_GPU": "off"} if how["gpu_off"] else {}))
    try:
        process, _output = launch(how["command"], folder, environ, **job_priority())
    except OSError:
        return False
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(how, fh)
    with open(os.path.join(folder, state["id"] + ".pid"), "w", encoding="utf-8") as fh:
        fh.write(str(process.pid))
    state.update(state="starting", pid=process.pid, restarts=how["restarts"], restarted=why)
    state.pop("error", None)
    with open(os.path.join(folder, state["id"] + ".json"), "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    return True


def job_output_end(folder, pid):
    """The last line Blender printed before a job's process ended, as ": LINE" (a crash says
    why there: Segmentation fault, Killed, an error), else ""."""
    try:
        with open(os.path.join(folder, "blender-{:d}.out".format(pid)), "rb") as fh:
            fh.seek(max(0, os.fstat(fh.fileno()).st_size - 4096))
            lines = [line.strip() for line in fh.read().decode("utf-8", "replace").splitlines()]
    except OSError:
        return ""
    lines = [line for line in lines if line and not line.startswith("AIF-JOB ")]
    return ": " + lines[-1][:200] if lines else ""


def job_line(state):
    done, total = state.get("done", 0), state.get("total", 0)
    seconds = state.get("seconds") or 0
    if state.get("kind") == "bake" and state["state"] == "done":
        return "{:s}: done, {:d} simulations over {:d} frames in {:s}: simulate --apply " \
            "loads them".format(state["id"], state.get("sims", 0), total, duration(seconds))
    if state.get("kind") == "bake" and state["state"] == "applied":
        return "{:s}: applied".format(state["id"])
    if state.get("host", "here") != "here":
        state = dict(state, id="{:s} on {:s}".format(state["id"], state["host"]))
    if state["state"] == "done":
        return "{:s}: done, {:d} frames in {:s} to {:s}".format(
            state["id"], done, duration(seconds), state.get("directory", "?")) + \
            restarted_note(state)
    if state["state"] == "failed":
        return "{:s}: failed at {:d}/{:d}: {:s}".format(state["id"], done, total,
                                                       state.get("error", "?")) + \
            restarted_note(state)
    if state["state"] == "cancelled":
        return "{:s}: cancelled at {:d}/{:d}".format(state["id"], done, total)
    line = "{:s}: {:d}/{:d} frames".format(state["id"], done, total)
    new = done - state.get("skipped", 0)
    if new > 0:
        each = seconds / new
        line += ", {:s} a frame, about {:s} left".format(duration(each),
                                                         duration(each * (total - done)))
    return line + restarted_note(state)


def restarted_note(state):
    """What job_line adds for a job started again after a crash."""
    if not state.get("restarts"):
        return ""
    return " (started again after a crash{:s}: {:s})".format(
        "" if state["restarts"] == 1 else " {:d} times".format(state["restarts"]),
        state.get("restarted", "?"))


def cancel_jobs(blender, states):
    """Stop the jobs that start or run, all at once, and mark them cancelled; those that ended
    stay as they are."""
    states = [s for s in states if s["state"] in ("starting", "running")]
    for state in states:
        open(os.path.join(jobs_dir(blender), state["id"] + ".json.cancel"), "w").close()
        if state.get("pid") and pid_alive(state["pid"]):
            with contextlib.suppress(OSError):
                os.kill(state["pid"], signal.SIGTERM)
    # Waited for together. A job on another machine stops the Blender there and fetches its
    # frames first.
    end = time.monotonic() + (30 if any(s.get("host", "here") != "here" for s in states)
                              else 5)
    waiting = [s for s in states if s.get("pid")]
    while waiting and time.monotonic() < end:
        waiting = [s for s in waiting if pid_alive(s["pid"])]
        if waiting:
            time.sleep(0.1)
    for state in states:
        state["state"] = "cancelled"
        with open(os.path.join(jobs_dir(blender), state["id"] + ".json"), "w",
                  encoding="utf-8") as fh:
            json.dump(state, fh)
    return states


def show_jobs(blender, out, cancel=None):
    states = job_states(blender)
    if cancel == "all":
        # A job may be called all too: that one alone, as named.
        if not any(s["id"] == "all" for s in states):
            running = cancel_jobs(blender, states)
            out("\n".join(job_line(state) for state in running) or "no job runs")
            return 0
    if cancel is not None:
        state = next((s for s in states if s["id"] == cancel), None)
        if state is None:
            out("No job {:s}, there are: {:s}".format(
                cancel, " ".join(s["id"] for s in states) or "none"), sys.stderr)
            return 1
        cancel_jobs(blender, [state])
        out(job_line(state))
        return 0
    out("\n".join(job_line(state) for state in states) or "no jobs")
    return 0


def frames_rendering(blender, directory, out, timeout=100.0):
    """Wait for the background renders into directory, at most `timeout` seconds: video right
    after render cuts all the frames, with no jobs or wait between. True (and says so) where
    some still render then: the video would miss frames."""
    where = os.path.realpath(directory)
    end = time.monotonic() + timeout
    while True:
        mine = [s for s in job_states(blender) if s.get("kind", "render") == "render" and
                s.get("directory") and os.path.realpath(s["directory"]) == where]
        running = [s for s in mine if s["state"] in ("starting", "running")]
        if not running or time.monotonic() >= end:
            break
        time.sleep(0.25)
    bad = running
    if bad:
        out("frames of {:s} are not all there: {:s}; wait, or render {:s} --missing".format(
            directory, "; ".join(job_line(s) for s in bad), directory), sys.stderr)
    return bool(bad)


def wait_jobs(blender, out, job_id=None, timeout=100.0):
    """Until the job (or all) is done, at most `timeout` seconds: under the 120 s an agent's
    tool waits. Says how far they are."""
    end = time.monotonic() + timeout
    while True:
        states = [s for s in job_states(blender) if job_id is None or s["id"] == job_id]
        if job_id is not None and not states:
            out("No job {:s}".format(job_id), sys.stderr)
            return 1
        running = [s for s in states if s["state"] in ("starting", "running")]
        if not running or time.monotonic() >= end:
            break
        time.sleep(0.5)
    out("\n".join(job_line(state) for state in states) or "no jobs")
    return 1 if any(s["state"] == "failed" for s in states) else 0


# -----------------------------------------------------------------------------
# doctor: what this machine and its Blender can do

# Versions of Blender the tests ran on (bpy module).
TESTED = ((4, 2), (4, 4), (4, 5), (5, 2), (5, 3))
# What Blenders of some versions do differently, for the agent's own code: the helpers of kit.py
# take care of it themselves. (lowest, highest) as (major, minor), both included.
VERSION_NOTES = (
    ((4, 2), (4, 5), "the engine is BLENDER_EEVEE_NEXT, not BLENDER_EEVEE: render_setup(..., "
                     "engine=\"EEVEE\") takes the right one"),
    ((0, 0), (4, 5), "a material or world needs use_nodes = True before its node_tree "
                     "(material(name) does it)"),
    ((0, 0), (4, 5), "compositing is in scene.node_tree with scene.use_nodes, not "
                     "compositing_node_group; post() has no grain"),
    ((0, 0), (4, 3), "sequence_editor.sequences, not strips; F-curves in action.fcurves, there "
                     "are no slots or channelbags"),
    ((0, 0), (5, 0), "Python 3.11: no syntax of 3.12 (type statements, the same quotes inside "
                     "an f-string)"),
    ((4, 4), (4, 4), "the bpy module needs numpy below 2: pip install \"numpy<2\""),
)
# A Blender of its own: starting a GPU context can crash one that has none.
DOCTOR_TIMEOUT = 90.0
DOCTOR_SCRIPT = r'''
import json, os, sys, time
import bpy


def say(tag, facts):
    print(tag + " " + json.dumps(facts), flush=True)


facts = dict(version=bpy.app.version_string, numbers=list(bpy.app.version[:2]),
             module=not bpy.app.binary_path, python=sys.version.split()[0],
             ffmpeg=bool(bpy.app.build_options.codec_ffmpeg),
             sound=bool(getattr(bpy.app.build_options, "audaspace", True)))
try:
    import _cycles
    facts["oidn"] = bool(getattr(_cycles, "with_openimagedenoise", False))
    prefs = bpy.context.preferences.addons["cycles"].preferences
    # The kinds this build has. Blender fills the list as it is asked (get_device_types): read
    # as an enum of the type it is empty in newer Blenders, a Mac with Metal then had "no GPU
    # device".
    try:
        kinds = [item[0] for item in prefs.get_device_types(bpy.context)]
    except Exception:
        kinds = [item.identifier for item in
                 prefs.bl_rna.properties["compute_device_type"].enum_items]
    kinds = [kind for kind in kinds if kind != "NONE"] or [
        "OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"]
    before = prefs.compute_device_type
    devices = []
    for kind in kinds:
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        devices += [kind + " " + d.name for d in prefs.devices if d.type == kind]
    try:
        prefs.compute_device_type = before
    except TypeError:
        pass
    facts["devices"] = sorted(set(devices))
except Exception as ex:
    facts["cycles"] = "{}: {}".format(type(ex).__name__, ex)
kit = {"__name__": "aif_kit"}
try:
    for name in ("kit.py", "qc.py"):
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            exec(compile(fh.read(), "<" + name + ">", "exec"), kit)
    facts["kit"] = len([n for n in kit if n.startswith("aif_")])
except Exception as ex:
    facts["kit_error"] = "{}: {}".format(type(ex).__name__, ex)
say("AIF-DOCTOR", facts)

import gpu
began = time.time()
try:
    try:
        gpu.platform.backend_type_get()
    except Exception:
        if hasattr(gpu, "init"):
            gpu.init()
        else:
            # A Blender without gpu.init starts its GPU context with the first picture.
            scene = bpy.context.scene
            scene.render.engine = "BLENDER_WORKBENCH"
            scene.render.resolution_x = scene.render.resolution_y = 8
            bpy.ops.render.render()
    say("AIF-GPU", dict(backend=gpu.platform.backend_type_get(),
                        renderer=gpu.platform.renderer_get(),
                        device=gpu.platform.device_type_get(),
                        seconds=round(time.time() - began, 2)))
    drawing = True
except Exception as ex:
    say("AIF-GPU", dict(error="{}: {}".format(type(ex).__name__, ex)))
    drawing = False

# Drawing too: a GPU context can open and its shaders still end Blender (Mesa 26 on Windows).
if drawing:
    began = time.time()
    try:
        scene = bpy.context.scene
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.render.resolution_x = scene.render.resolution_y = 8
        bpy.ops.render.render()
        say("AIF-DRAW", dict(seconds=round(time.time() - began, 2)))
    except Exception as ex:
        say("AIF-DRAW", dict(error="{}: {}".format(type(ex).__name__, ex)))

# A GPU of Cycles renders a small frame: listed is not the same as working (drivers).
if facts.get("devices"):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = scene.render.resolution_y = 32
    scene.cycles.samples = 4
    scene.cycles.device = "GPU"
    found = kit["use_gpu"]() if "use_gpu" in kit else "CPU"
    began = time.time()
    try:
        if found == "CPU":
            raise RuntimeError("use_gpu() found none")
        bpy.ops.render.render()
        say("AIF-CYCLES", dict(kind=found, seconds=round(time.time() - began, 2)))
    except Exception as ex:
        say("AIF-CYCLES", dict(kind=found, error="{}: {}".format(type(ex).__name__, ex)))
'''


def probe_blender(executable, module):
    """Facts of a Blender from a process of its own: {"blender": {...}, "gpu": {...}, "code":
    exit code or None when it took too long, "tail": its last lines of other output}."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        script = os.path.join(folder, "doctor.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("HERE = {!r}\n".format(HERE) + DOCTOR_SCRIPT)
        command = [executable, script] if module else \
            [executable, "-b", "--factory-startup", "--python", script]
        try:
            done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=DOCTOR_TIMEOUT, cwd=folder)
            text, code = done.stdout, done.returncode
        except subprocess.TimeoutExpired as ex:
            text, code = ex.stdout or b"", None
        except OSError as ex:
            return dict(error=ex.strerror or str(ex))
    facts, rest = dict(code=code), []
    for line in text.decode("utf-8", "replace").splitlines():
        for tag, key in (("AIF-DOCTOR ", "blender"), ("AIF-GPU ", "gpu"), ("AIF-DRAW ", "draw"),
                         ("AIF-CYCLES ", "cycles_gpu")):
            if line.startswith(tag):
                with contextlib.suppress(ValueError):
                    facts[key] = json.loads(line[len(tag):])
                break
        else:
            if line.strip():
                rest.append(line.strip()[:160])
    facts["tail"] = rest[-3:]
    return facts


def free_memory():
    """Bytes of memory free for new programs, None where that is not known."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    if os.name == "nt":
        return _free_memory_windows()
    if sys.platform == "darwin":
        return _free_memory_mac()
    return None


def _free_memory_windows():
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in (
                "ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]

    status = Status()
    status.dwLength = ctypes.sizeof(Status)
    try:
        if ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullAvailPhys
    except (OSError, AttributeError):
        pass
    return None


def _free_memory_mac():
    """Free, inactive and speculative pages of vm_stat: what macOS gives to a new program."""
    import re
    import subprocess
    try:
        text = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    size = re.search(r"page size of (\d+) bytes", text)
    pages = [int(n) for n in re.findall(
        r"^Pages (?:free|inactive|speculative):\s+(\d+)\.", text, re.M)]
    return int(size.group(1)) * sum(pages) if size and pages else None


def _gpu_file():
    return os.path.join(session_dir(), "gpu.json")


def _gpu_key(executable):
    return os.path.normcase(os.path.abspath(executable))


def gpu_remembered(executable):
    """Why this Blender cannot draw, as `doctor --fix` found it; None if it can or nobody knows.
    start then has Cycles render in place of EEVEE and Workbench (BLENDER_AI_FIRST_GPU=off)."""
    try:
        with open(_gpu_file(), encoding="utf-8") as fh:
            why = json.load(fh).get(_gpu_key(executable))
    except (OSError, ValueError, AttributeError):
        return None
    return why if isinstance(why, str) and why else None


def gpu_remember(executable, why):
    """Note (`why` a text) or forget (None) that this Blender cannot draw."""
    try:
        with open(_gpu_file(), encoding="utf-8") as fh:
            known = json.load(fh)
        if not isinstance(known, dict):
            known = {}
    except (OSError, ValueError):
        known = {}
    if why:
        known[_gpu_key(executable)] = why
    else:
        known.pop(_gpu_key(executable), None)
    if known:
        os.makedirs(session_dir(), mode=0o700, exist_ok=True)
        with open(_gpu_file(), "w", encoding="utf-8") as fh:
            json.dump(known, fh, indent=1)
    else:
        with contextlib.suppress(OSError):
            os.remove(_gpu_file())


def gpu_trouble(probe):
    """What the probe found of the GPU: (kind, why). kind None: it draws; "context": no context,
    Cycles stands in by itself (kit.py); "draw": the context opens, drawing fails or ends
    Blender, and "crash": opening the context ends Blender. These two need start to keep Blender
    from drawing (doctor --fix)."""
    tail = " | ".join(probe.get("tail") or []) or "(no output)"
    ended = ("Blender ended with code {}: {:s}".format(probe.get("code"), tail)
             if probe.get("code") is not None else
             "no answer within {:.0f} s".format(DOCTOR_TIMEOUT))
    gpu = probe.get("gpu")
    if gpu is None:
        return "crash", ended
    if gpu.get("error"):
        return "context", gpu["error"]
    draw = probe.get("draw")
    if (draw or {}).get("error"):
        return "draw", draw["error"]
    if draw is None and probe.get("code") != 0:
        return "draw", ended
    return None, ""


def doctor_fix(facts):
    """Repair what doctor found and can be repaired; `facts` are changed to how things are now.
    Returns a line for each thing done."""
    done = []
    session = facts["session"]
    path = session["path"]
    try:
        if not session["exists"]:
            os.makedirs(path, mode=0o700, exist_ok=True)
            session.update(exists=True, mode=0o700, writable=os.access(path, os.W_OK))
            done.append("session: made {:s}, yours alone".format(path))
        elif session.get("mode", 0) & 0o077 and os.name != "nt":
            os.chmod(path, 0o700)
            session["mode"] = os.stat(path).st_mode & 0o777
            done.append("session: chmod 700 {:s}".format(path))
    except OSError as ex:
        done.append("session: not repaired, {:s}: set BLENDER_AI_FIRST_DIR to a folder of "
                    "yours".format(ex.strerror or str(ex)))
    probe, executable = facts.get("probe"), facts.get("executable")
    if probe is not None and executable and probe.get("blender") is not None:
        kind, why = gpu_trouble(probe)
        before = gpu_remembered(executable)
        try:
            if kind in ("draw", "crash"):
                gpu_remember(executable, why)
                done.append("gpu: start keeps this Blender from drawing, Cycles on the CPU "
                            "renders in place of EEVEE and Workbench")
            elif before:
                gpu_remember(executable, None)
                done.append("gpu: it draws again, start no longer keeps it from drawing")
        except OSError as ex:
            done.append("gpu: not remembered, {:s}".format(ex.strerror or str(ex)))
        facts["gpu_off"] = gpu_remembered(executable)
    return done


def doctor_facts(args, out):
    """What doctor_lines() reads: gathered here, made up in tests."""
    import shutil
    facts = dict(cores=os.cpu_count() or 1, memory=free_memory(), cwd=os.getcwd())
    with contextlib.suppress(OSError):
        facts["disk"] = shutil.disk_usage(facts["cwd"]).free
    directory = session_dir()
    facts["session"] = dict(path=directory, exists=os.path.isdir(directory))
    if facts["session"]["exists"]:
        # Windows has no such modes: its folders under the home are the user's own.
        facts["session"].update(mode=os.stat(directory).st_mode & 0o777 if os.name != "nt" else
                                0o700, writable=os.access(directory, os.W_OK))
    executable = module = None
    try:
        blender = Blender(pid=args.pid, timeout=ANSWER_TIMEOUT)
    except (RuntimeError, OSError):
        blender = None
    if blender is not None:
        try:
            facts["running"] = blender.ping()["result"]
            facts["jobs"] = sum(1 for s in job_states(blender)
                                if s["state"] in ("starting", "running"))
            executable, module = blender.session.get("executable"), blender.session.get("module")
        except (BlenderError, OSError, ValueError, KeyError):
            pass
        finally:
            blender.close()
    if args.blender or not executable:
        executable, hint = find_blender(args.blender)
        if executable is None:
            facts["missing"] = hint
            return facts
        module = os.path.basename(executable).lower().startswith("python")
    facts["executable"] = executable
    facts["gpu_off"] = gpu_remembered(executable)
    out("probing {:s} (up to {:.0f} s) ...".format(executable, DOCTOR_TIMEOUT), sys.stderr)
    facts["probe"] = probe_blender(executable, module)
    return facts


def gigabytes(count):
    return "{:.1f} GB".format(count / 1024 ** 3)


def doctor_lines(facts):
    """[(level, name, text)], level "ok", "W" (works, but read it) or "E" (does not work)."""
    lines = []
    running = facts.get("running")
    if running:
        lines.append(("ok", "running", "Blender {}, pid {}, {} MB, {} render jobs".format(
            running.get("blender", "?"), running.get("pid", "?"), running.get("rss_mb", "?"),
            facts.get("jobs", 0))))
    else:
        lines.append(("ok", "running", "no Blender: python3 client.py start"))
    if facts.get("missing"):
        lines.append(("E", "blender", facts["missing"]))
    probe = facts.get("probe")
    if probe is not None:
        lines += probe_lines(facts["executable"], probe, facts.get("cores", 1),
                             facts.get("gpu_off"))
    session = facts["session"]
    if not session["exists"]:
        lines.append(("ok", "session", "{:s} (made by start)".format(session["path"])))
    elif not session.get("writable"):
        lines.append(("E", "session", "cannot write {:s}: set BLENDER_AI_FIRST_DIR to a folder "
                      "of yours".format(session["path"])))
    elif session.get("mode", 0) & 0o077:
        lines.append(("W", "session", "others can open {0:s}, it holds the key of the channel: "
                      "chmod 700 {0:s}".format(session["path"])))
    else:
        lines.append(("ok", "session", "{:s}, yours alone".format(session["path"])))
    disk = facts.get("disk")
    if disk is not None:
        text = "{:s} free in {:s}".format(gigabytes(disk), facts["cwd"])
        if disk < 0.2 * 1024 ** 3:
            lines.append(("E", "disk", text + ": no room for renders"))
        elif disk < 2 * 1024 ** 3:
            lines.append(("W", "disk", text + ": a 1080p frame is about 3 MB, a film of "
                          "240 frames about 0.7 GB"))
        else:
            lines.append(("ok", "disk", text))
    memory = facts.get("memory")
    if memory is not None:
        text = "{:s} free".format(gigabytes(memory))
        if memory < 1024 ** 3:
            lines.append(("W", "memory", text + ": big scenes and Cycles may be ended by the "
                          "system; ping shows rss_mb"))
        else:
            lines.append(("ok", "memory", text))
    return lines


def probe_lines(executable, probe, cores, gpu_off=None):
    """The lines of what the Blender at `executable` said of itself. `gpu_off`: why start keeps
    it from drawing (doctor --fix), None if it does not."""
    if probe.get("error"):
        return [("E", "blender", "{:s} could not be started: {:s}".format(
            executable, probe["error"]))]
    tail = " | ".join(probe.get("tail") or []) or "(no output)"
    info = probe.get("blender")
    if info is None:
        if probe.get("code") is None:
            text = "{:s} did not answer within {:.0f} s".format(executable, DOCTOR_TIMEOUT)
        else:
            text = "{:s} ended with code {:d}".format(executable, probe["code"])
        return [("E", "blender", text + ": " + tail)]
    lines = []
    numbers = tuple(info.get("numbers", ()))
    text = "{:s}, {:s}, Python {:s}, {:s}".format(
        info.get("version", "?"), "bpy module" if info.get("module") else "program",
        info.get("python", "?"), executable)
    tested = ", ".join("{:d}.{:d}".format(*v) for v in TESTED)
    if numbers in TESTED:
        lines.append(("ok", "blender", text + " (tested)"))
    elif numbers > max(TESTED):
        lines.append(("W", "blender", text + ": newer than the tested {:s}; a helper that "
                      "fails may meet a renamed API: api NAME".format(tested)))
    elif numbers < min(TESTED):
        lines.append(("W", "blender", text + ": older than the tested {:s}; helpers may fail, "
                      "Blender {:s} or newer is safe".format(tested, tested.split(",")[0])))
    else:
        lines.append(("W", "blender", text + ": not tested itself, the versions around it are: "
                      "{:s}".format(tested)))
    if info.get("kit_error"):
        lines.append(("E", "kit", "the helpers do not load in this Blender: " +
                      info["kit_error"]))
    else:
        lines.append(("ok", "kit", "kit.py and qc.py load, {} commands".format(
            info.get("kit", "?"))))
    if info.get("ffmpeg"):
        lines.append(("ok", "video", "FFmpeg built in{:s}".format(
            "" if info.get("sound", True) else "; no sound (no Audaspace): video --audio fails, "
            "add the sound with ffmpeg -i FILM -i SOUND -c:v copy -shortest OUT")))
    else:
        lines.append(("E", "video", "this Blender has no FFmpeg: video and preview cannot "
                      "make films; render PNG frames"))
    notes = [text for low, high, text in VERSION_NOTES if numbers and low <= numbers <= high]
    if notes:
        lines.append(("W", "versions", "for your code in Blender {:s}: {:s}".format(
            info.get("version", "?"), "; ".join(notes))))
    rendered = probe.get("cycles_gpu") or {}
    if info.get("cycles"):
        lines.append(("W", "cycles", "devices not known: " + info["cycles"]))
    elif rendered.get("error"):
        lines.append(("W", "cycles", "CPU with {:d} cores; the GPU {:s} does not render ({:s}): "
                      "render_setup(..., device=\"CPU\"), and see to its driver".format(
                          cores, ", ".join(info.get("devices") or []), rendered["error"])))
    else:
        devices = info.get("devices") or []
        lines.append(("ok", "cycles", "CPU with {:d} cores{:s}; {:s}{:s}".format(
            cores, ", OpenImageDenoise" if info.get("oidn") else ", no denoiser",
            "GPU: " + ", ".join(devices) if devices else "no GPU device",
            " (renders, {:g} s: render_setup(..., device=\"GPU\"))".format(rendered["seconds"])
            if "seconds" in rendered else "")))
    gpu = probe.get("gpu")
    kind, why = gpu_trouble(probe)
    if kind == "context":
        lines.append(("W", "gpu", "no GPU context ({:s}): Cycles on the CPU renders in place of "
                      "EEVEE and Workbench (look, render), slower than a GPU".format(why)))
    elif kind in ("draw", "crash"):
        text = ("no GPU context, opening one ends Blender ({:s})".format(why) if kind == "crash"
                else "{:s}, {:s} opens, but drawing fails ({:s})".format(
                    gpu.get("renderer", "?"), gpu.get("backend", "?"), why))
        if gpu_off:
            lines.append(("W", "gpu", text + ": start keeps it from drawing (doctor --fix), "
                          "Cycles on the CPU renders in place of EEVEE and Workbench"))
        else:
            lines.append(("E", "gpu", text + "; EEVEE, Workbench and look end Blender here: "
                          "doctor --fix has start keep it from drawing, Cycles renders in their "
                          "place (or start --no-gpu)"))
    elif gpu.get("device") == "SOFTWARE":
        lines.append(("W", "gpu", "software only ({:s}, {:s}): EEVEE is slow here, its first "
                      "frame can take 30 s; Workbench, or Cycles at low samples, renders "
                      "faster".format(gpu.get("renderer", "?"), gpu.get("backend", "?"))))
    else:
        lines.append(("ok", "gpu", "{:s}, {:s}".format(gpu.get("renderer", "?"),
                                                        gpu.get("backend", "?"))))
    return lines


def doctor(args, out):
    """Prints a line for each thing this machine needs, E and W say what to change. --fix repairs
    what it can first; the lines then say how things are after it."""
    facts = doctor_facts(args, out)
    fixed = doctor_fix(facts) if args.fix else []
    lines = doctor_lines(facts)
    out("\n".join(["{:s} {:s}: {:s}".format(*line) for line in lines] +
                  ["fixed " + text for text in fixed]))
    return 1 if any(level == "E" for level, _name, _text in lines) else 0


def batch_parts(text):
    """The commands of `do`, split at the ; and || outside quotes: run -c "a; b" stays one
    command, and so does run -c ';' (shlex gives a quoted ; as the same token as a bare one)."""
    return [words for _joint, words in batch_steps(text)]


def batch_steps(text):
    """(joint, words) for each command of `do`; joint is how it follows the one before: ";"
    (only if that one did not fail) or "||" (only if it failed)."""
    parts, start, quote, at, joints, joint = [], 0, None, 0, [], ";"
    while at < len(text):
        char = text[at]
        if quote:
            if char == quote:
                quote = None
            elif char == "\\" and quote == '"':
                at += 1
        elif char in "\"'":
            quote = char
        elif char == "\\":
            at += 1
        elif char == ";" or text.startswith("||", at):
            parts.append(text[start:at])
            joints.append(joint)
            joint = ";" if char == ";" else "||"
            at += len(joint) - 1
            start = at + 1
        at += 1
    parts.append(text[start:])
    joints.append(joint)
    found = []
    for joint, part in zip(joints, parts):
        words = shlex.split(part, posix=True)
        if words:
            found.append((joint, words))
        elif found and joint == "||":
            # "a || ; b": nothing to run when a fails, b still follows a.
            continue
    return found


def run_batch(args, blender, out, stdin):
    """Several commands in one call: one process, one connection. Stops at the first that fails;
    A || B runs B only if A failed (and goes on if B works); try CMD goes on if CMD fails.
    Returns (exit code, characters of code read from files)."""
    parser = build_parser()
    extra = 0
    try:
        parts = batch_steps(args.commands)
    except ValueError as ex:
        # shlex: No closing quotation, No escaped character.
        out("do: {:s} in {:s}".format(str(ex).lower(), args.commands), sys.stderr)
        return 2, extra
    code = 0
    for joint, words in parts:
        if joint == "||" and not code:
            continue
        if joint == ";" and code:
            return code, extra
        tolerant = words[0] == "try"
        if tolerant:
            words = words[1:]
            if not words:
                out("do: try needs a command after it", sys.stderr)
                return 2, extra
        if words[0] in ("start", "stop", "restart", "do", "stats"):
            out("do runs commands on the Blender that runs, not {:s}".format(words[0]),
                sys.stderr)
            return 1, extra
        try:
            sub = parser.parse_args(words)
        except SystemExit:
            return 2, extra
        sub.pid = args.pid
        out.full = getattr(sub, "full", None)
        if sub.command == "help":
            code, more = show_help(sub.names, out), 0
        elif sub.command == "recipe":
            code, more = show_recipe(sub.name, sub.to, out), 0
        else:
            try:
                code, more = command(sub, blender, out, stdin)
            except BlenderError as ex:
                out(command_error(str(ex)), sys.stderr)
                code, more = 1, 0
            except OutsideFolder as ex:
                out(str(ex), sys.stderr)
                code, more = 2, 0
        extra += more
        if code and tolerant:
            out("do: {:s} failed (exit {:d}), try goes on".format(words[0], code), sys.stderr)
            code = 0
    return code, extra


def main(argv=None, stdin=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    args = build_parser().parse_args(argv)
    if args.blender_name is not None:
        if not CHECKPOINT_NAME.fullmatch(args.blender_name):
            print("A name of a Blender has only A-Z a-z 0-9 _ -", file=sys.stderr)
            return 2
        # Read by sessions(), and passed on to the Blender that start brings up.
        os.environ["BLENDER_AI_FIRST_NAME"] = args.blender_name
    if args.allow_outside:
        # Read by inside_folder(), also for the commands of `do`.
        os.environ[WRITE_ANYWHERE] = "1"
    out = Output(getattr(args, "full", None))
    try:
        return main_command(args, argv, out, stdin)
    except OutsideFolder as ex:
        out(str(ex), sys.stderr)
        return 2


def main_command(args, argv, out, stdin):
    if args.command not in ("help", "recipe", "preset", "doctor", "init", "film", "audio",
                            "waveform", "mix", "sfx"):
        restart_wait()
    note = watch_note()
    if note:
        out(note, sys.stderr)
    # These work without Blender: files and the client itself.
    if args.command in ("audio", "waveform", "mix", "sfx") or (
            args.command in ("trim", "cut") and os.path.splitext(args.file)[1].lower()
            not in (".mp4", ".mov", ".mkv", ".webm")):
        return sound_command(args, out)
    # These bring a Blender up and end it, they work without one.
    if args.command == "start":
        return start_blender(args, out)
    if args.command == "restart":
        return restart_blender(args, out)
    if args.command == "stop":
        return stop_blender(args, out)
    if args.command == "doctor":
        # Without a Blender too: it is for when none starts or one crashes.
        return doctor(args, out)
    if args.command == "init":
        return init_folder(args.directory, args.force, out, args.agent)
    if args.command == "film" and args.plan:
        # A plan reads files only: no Blender, nothing rendered.
        return film_plan_command(args, out)
    if args.command == "preset" and (not args.name or args.plan):
        # The list and the code of a preset read no scene: no Blender needed.
        return preset_plan_command(args, out)
    if args.command == "help":
        # From kit.py, so it works without a Blender. One that runs counts it in `stats`.
        args.help_exit = show_help(args.names, out)
    if args.command == "recipe":
        args.help_exit = show_recipe(args.name, args.to, out)
    if args.command in EXTENSIONS and not EXTENSIONS[args.command].blender:
        return EXTENSIONS[args.command].call(args, None, out)[0]
    try:
        blender = Blender(pid=args.pid)
    except (RuntimeError, OSError) as ex:
        if args.command in ("help", "recipe"):
            return args.help_exit
        print(ex, file=sys.stderr)
        return 2
    blender.output_note = lambda text: out(text, sys.stderr)
    blender.output_progress = lambda text: out("... " + text, sys.stderr)
    usage = Usage(blender)
    if args.command == "stats":
        if args.budget is not None:
            if args.budget < 0:
                print("stats --budget takes tokens, 0 or more", file=sys.stderr)
                return 2
            usage.set_budget(args.budget)
        if args.json:
            print(json_line(usage.facts(by_command=args.by_command)))
        else:
            print(usage.text_by_command() if args.by_command else usage.text())
        if args.reset:
            usage.reset()
        return 0

    extra = 0
    try:
        if args.command == "do":
            code, extra = run_batch(args, blender, out, stdin)
        else:
            code, extra = command(args, blender, out, stdin)
    except BlenderError as ex:
        out(command_error(str(ex)), sys.stderr)
        code = 1
    except OutsideFolder as ex:
        out(str(ex), sys.stderr)
        code = 2
    counts = dict(commands=1, written=len(COMMAND_PREFIX + shlex.join(argv)) + extra,
                  read=out.read, pictures=out.pictures, pixels=out.pixels,
                  requests=blender.requests)
    passed = usage.add(args.command, **counts)
    if passed:
        print(passed, file=sys.stderr)
    blender.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
