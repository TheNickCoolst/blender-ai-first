# GUI: agents in T3 Code, the scene live in 3D beside them

![The 3D tab in the right panel of T3 Code](screenshot.jpg)

The agents run in "AI-first Studio", an unofficial build of
[T3 Code](https://github.com/pingdotgg/t3code), as usual (Claude Code with your own
subscription, Codex, ...). Its right panel, where T3 Code shows diffs and files, opens in every
thread on a **3D** tab: the scene of the headless Blender, updated after every step of the
agent.

- Orbit with the mouse; what changed lights up briefly.
- **Click an object**: which step of the agent made it and which changed it last, with the code.
- **Objects** (key `O`): every object of the scene as a tree, with a search field; click selects,
  double-click (or `F`) frames it, the eye hides it in this view only (Blender keeps it).
- **Click a step** in the list below (the last 60): what it made or changed lights up.
- **Steps that failed** stand red in the list, where they happened; click: the code and the
  whole error (the last 10, from `failed.json` next to the history; `client.py run` writes it).
- **Timeline**: drag back to any earlier state of the scene (120 kept), *Back to live* returns.
- **Picture**: the newest picture or video the agent made (`look`, `still`, `render`, `video`,
  in `out/`), click to enlarge; a video plays and can be scrubbed there.
- **Renders in the background** (`render` hands long ones to `jobs`): how many frames are done
  and about how long it takes yet, a bar each; green when done, red when it failed.
- **Animation**: a bar in Blender's frames (frame range and fps of the scene): play, pause
  (Space), drag to any frame.
- *agent working…* while a step runs; *Follow* frames the scene after each change, *Camera* (`C`)
  looks through the scene camera, framed like the render (its size, bars around it), *Wire* shows the wireframe.

Start: double-click `gui/start.command` (macOS) or `gui/start.cmd` (Windows), or

```sh
python3 gui/t3code.py run       # sets T3 Code up on the first start, opens the browser
```

After a `git pull` that changed the GUI (`t3code.patch`, `T3CODE_COMMIT`) `run` sets T3 Code up
again by itself. Ctrl-C, or closing the window, ends T3 Code and the live view with everything
they started; a live view that runs already on the port is used, not started twice.

It needs git, Python 3 and Node.js 26 (https://nodejs.org); pnpm comes through `npx` when it is
not installed. `run --desktop` starts the desktop app (Electron) in place of the web app. In T3 Code, add this
folder as a project and talk to the agent; it works with `python3 client.py ...` as
`CLAUDE.md` says. The 3D tab can be reopened from the `+` of the right panel (key `3`).

## The live view alone

```sh
python3 gui/live.py --open      # http://127.0.0.1:8737/ in any browser
```

`live.py` waits for a Blender of `client.py start` and follows the newest one (`--pictures DIR`
for pictures somewhere else than `out/` of the folder Blender was started in). It asks Blender
for a fingerprint of the scene every 0.5 s (`--every`) and after each step of the agent (the
history), exports the scene as GLB when it changed (a few ms for a small scene) and pushes it
to the page (server-sent events). A big scene is exported less often, so that at most a third
of Blender's time goes to the view. Its requests are not steps: `undo`, `history`, the agent's
variables and its edit mode stay as they were (`tests/test_live.py`). Standard library only;
three.js comes bundled in `vendor/`, no network needed.

## Files

| File | What |
|---|---|
| `live.py`, `live.html` | the live view: server and page |
| `vendor/` | three.js r170 in one file (MIT, `LICENSE-three.txt`), how it was built |
| `t3code.py`, `start.command`, `start.cmd`, `start.sh` | setup, run, and `diff` to write the patch anew after changes in `t3code-app/`; the start files run `t3code.py run` |
| `t3code.patch` | the changes to T3 Code: a `blender` surface of the right panel (`components/blender/BlenderLivePanel.tsx`), open by default; name "AI-first Studio" and a cube icon in place of the T3 name and logo (title, sidebar, splash, favicon, manifest) |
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
icons are trademarks of T3 Tools Inc. (their `TRADEMARK.md`). The patch replaces them where the
app shows its name and logo; texts inside the app still mention T3 Code, and the desktop app
(`--desktop`) keeps T3's icons. Before you hand a build to others, check that nothing of T3's
branding is left.
