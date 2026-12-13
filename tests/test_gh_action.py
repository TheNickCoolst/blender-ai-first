"""The prompt-to-video action and its workflow stay usable: a workflow_dispatch that takes a
prompt, a composite action that runs it headless, and the flags of client.py it calls.

No YAML parser here on purpose (the repository keeps zero runtime dependencies): the files are
read as text and the few things that must be true are looked for. `python3 tests/test_gh_action.py`.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import check, finish  # noqa: E402

ROOT = os.path.dirname(HERE)
ACTION = os.path.join(ROOT, ".github", "actions", "render-video", "action.yml")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "prompt-to-video.yml")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def top_keys(text):
    """The keys of the document at column 0, the way a small workflow or action has them."""
    return [m.group(1) for m in re.finditer(r"^([A-Za-z_][\w-]*):", text, re.M)]


def main():
    check("the action file is there", os.path.exists(ACTION), ACTION)
    check("the workflow file is there", os.path.exists(WORKFLOW), WORKFLOW)
    if not (os.path.exists(ACTION) and os.path.exists(WORKFLOW)):
        return finish()
    action = read(ACTION)
    workflow = read(WORKFLOW)

    keys = top_keys(action)
    check("the action has a name, a description and runs", {"name", "description", "runs"} <= set(keys),
          ", ".join(keys))
    check("the action is composite", "using: composite" in action)
    check("the action takes the prompt as an input", "  code:" in action and "required: true" in action)
    check("the action has a default out and frames", "default: out/film.mp4" in action
          and "default: \"48\"" in action)

    # The flags of client.py the action calls, as kit.py documents them.
    check("it starts and stops Blender", "client.py start" in action and "client.py stop" in action)
    check("it runs the prompt with run -c", "client.py run -c" in action)
    check("it renders a range the way render wants it", "--start 1 --end" in action)
    check("it encodes with video DIR FILE --fps", 'client.py video out/frames "$AIF_OUT" --fps' in action)
    check("it fails the step when the video is missing", "test -s" in action)

    wkeys = top_keys(workflow)
    check("the workflow has on, permissions and jobs", {"on", "permissions", "jobs"} <= set(wkeys),
          ", ".join(wkeys))
    check("it is only run by hand", re.search(r"^  workflow_dispatch:", workflow, re.M) is not None)
    check("it does not run on push or pull_request",
          re.search(r"^  (push|pull_request):", workflow, re.M) is None)
    check("it takes a code input", re.search(r"^      code:", workflow, re.M) is not None
          and "required: true" in workflow)
    check("it calls the action", "uses: ./.github/actions/render-video" in workflow)
    check("it keeps the video as an artifact", "actions/upload-artifact" in workflow
          and "out/film.mp4" in workflow)
    # The action builds the image only when it is absent, so its default tag must be the one
    # the workflow builds, or the action silently rebuilds a second image each run.
    check("the action's image default is the tag the workflow builds",
          'default: blender-ai-first' in action and "docker build -t blender-ai-first ." in workflow)
    check("it pins the runner and the timeout", "runs-on: ubuntu-latest" in workflow
          and "timeout-minutes:" in workflow)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
