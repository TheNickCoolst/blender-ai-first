# GUI: agents in T3 Code, the scene live in 3D beside them

![The 3D tab in the right panel of T3 Code](screenshot.png)

The agents run in [T3 Code](https://github.com/pingdotgg/t3code) as usual (Claude Code with
your own subscription, Codex, ...). Its right panel, where T3 Code shows diffs and files, opens
in every thread on a **3D** tab: the scene of the headless Blender, updated after every step
of the agent. Orbit with the mouse; what changed lights up briefly; the agent's last steps are
listed below; *Follow* frames the scene after each change, *Camera* looks through the scene
camera, *Play* runs the animation.

```sh
python3 gui/t3code.py setup     # once: Node.js and pnpm in T3 Code's versions, git
python3 gui/t3code.py run       # live view + T3 Code; open the pairing URL it prints
```

`run --desktop` starts the desktop app (Electron) in place of the web app. In T3 Code, add this
folder as a project and talk to the agent; it works with `python3 client.py ...` as
`CLAUDE.md` says. The 3D tab can be reopened from the `+` of the right panel (key `3`).

## The live view alone

```sh
python3 gui/live.py --open      # http://127.0.0.1:8737/ in any browser
```

`live.py` waits for a Blender of `client.py start` and follows the newest one. It asks Blender
for a fingerprint of the scene every 0.5 s (`--every`) and after each step of the agent (the
history), exports the scene as GLB when it changed (a few ms for a small scene) and pushes it
to the page (server-sent events). Its requests are not steps: `undo`, `history`, the agent's
variables and its edit mode stay as they were (`tests/test_live.py`). Standard library only;
three.js comes bundled in `vendor/`, no network needed.

## Files

| File | What |
|---|---|
| `live.py`, `live.html` | the live view: server and page |
| `vendor/` | three.js r170 in one file (MIT, `LICENSE-three.txt`), how it was built |
| `t3code.py` | setup, run, and `diff` to write the patch anew after changes in `t3code-app/` |
| `t3code.patch` | the changes to T3 Code: a `blender` surface of the right panel (`components/blender/BlenderLivePanel.tsx`), open by default |
| `T3CODE_COMMIT` | the T3 Code commit the patch is made for; a newer one: change it, `setup --force`, fix, `diff` |
| `LICENSE-t3code.txt` | T3 Code's MIT license |
| `t3code-app/` | T3 Code itself, made by setup, not in git |

Another port: `run --port N` (passes `VITE_BLENDER_LIVE_URL` on), or set `localStorage
["blender-live-url"]` in T3 Code.

## License and trademarks

T3 Code is MIT licensed, Copyright (c) 2026 T3 Tools Inc. (`LICENSE-t3code.txt`). This folder
holds no T3 Code source, only a patch to it and a script that fetches it from its repository.
The result is an **unofficial** build, based on the T3 Code source code, and not affiliated
with, endorsed by or maintained by T3 Tools Inc. The names T3 Code and T3, their logos and
icons are trademarks of T3 Tools Inc. (their `TRADEMARK.md`): for your own use as is fine; a
build you hand to others needs its own name and icons.
