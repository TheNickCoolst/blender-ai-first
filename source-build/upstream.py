#!/usr/bin/env python3
"""Is blender/ still Blender v5.2.5 plus the changes named here, and nothing else?

    python3 source-build/upstream.py          # fetches v5.2.5 into a temporary folder (350 MB)
    python3 source-build/upstream.py DIR      # compares with a checkout of v5.2.5 that is there
    python3 source-build/upstream.py --patch [DIR] > ai.patch    # the changes as a patch
    python3 source-build/upstream.py --write-patch FILE [DIR]    # the changes written to FILE
    python3 source-build/upstream.py --apply PATCHFILE DIR       # apply a patch to a checkout


blender/ is the source tree of blender/blender at tag v5.2.5 (TAG, COMMIT). CHANGED are the
files of Blender that differ here, ADDED the files Blender does not have, LEFT_OUT what is not
copied. Any other difference is an error: a file changed by accident, or a change that belongs
in one of the lists. A checkout whose big files are still Git LFS pointers (a clone of the
GitHub mirror) will do: the pointer names the SHA-256 of the file, and that is compared.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

TAG = "v5.2.5"
COMMIT = "5f2fd03c4701bff02694e06c861d9a4658155710"
URL = "https://github.com/blender/blender.git"

CHANGED = {
    # GPU without a window on macOS: the headless Blender gets a Metal context that shows nothing.
    "intern/ghost/intern/GHOST_ContextMTL.mm",
    "intern/ghost/intern/GHOST_SystemHeadless.hh",
    # Operators that add an object do not recompute the scene until something could see it.
    "source/blender/python/intern/bpy_operator_function.cc",
    "source/blender/python/intern/bpy_operator_function.hh",
    "source/blender/python/intern/bpy_rna.cc",
    "source/blender/python/intern/bpy_rna_anim.cc",
    # Binary files are ordinary files here, upstream keeps them in Git LFS.
    ".gitattributes",
}

ADDED = {
    "build_files/cmake/config/blender_ai.cmake",
    "build_files/cmake/config/blender_ai_slim.cmake",
    "scripts/modules/bl_ai/__init__.py",
    "scripts/modules/bl_ai/helpers.py",
    "scripts/modules/bl_ai/server.py",
    "scripts/modules/bl_ai/session.py",
    "scripts/modules/bl_ai/stage.py",
    "scripts/startup/bl_ai_command.py",
}

# tests/files/: 793 MB of data for Blender's own regression tests. lib/: the precompiled
# libraries, submodules upstream, cloned by build.sh and not part of this repository.
LEFT_OUT = ("tests/files/", "lib/")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "blender")
POINTER = b"version https://git-lfs.github.com/spec/v1\n"


def git(*args, cwd=None, env=None):
    return subprocess.run(("git",) + args, cwd=cwd, env=env, check=True,
                          stdout=subprocess.PIPE).stdout


def tracked(folder, prefix=""):
    names = git("ls-files", "-z", cwd=folder).decode("utf-8").split("\0")
    return {name for name in names if name and not name.startswith(LEFT_OUT)} if not prefix else \
        {name[len(prefix):] for name in names if name.startswith(prefix)
         and not name[len(prefix):].startswith(LEFT_OUT)}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def same(theirs, ours):
    """Is the file of upstream the one here? `theirs` may be the Git LFS pointer to it."""
    with open(theirs, "rb") as fh:
        head = fh.read(1024)
    if head.startswith(POINTER):
        fields = dict(line.split(" ", 1) for line in head.decode("ascii").splitlines() if " " in line)
        return fields.get("oid") == "sha256:" + sha256(ours) and \
            int(fields.get("size", -1)) == os.path.getsize(ours)
    if os.path.getsize(theirs) != os.path.getsize(ours):
        return False
    with open(theirs, "rb") as a, open(ours, "rb") as b:
        while True:
            block = a.read(1 << 20)
            if block != b.read(1 << 20):
                return False
            if not block:
                return True


def fetch(folder):
    print("fetching Blender {:s} from {:s} ...".format(TAG, URL), file=sys.stderr)
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
    subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "--quiet", "--depth", "1",
                    "--branch", TAG, URL, folder], check=True, env=env)


def patch_text(upstream):
    """The changes of blender/ against the upstream checkout as one patch text."""
    parts = []
    # `git diff --no-index` of each file: the paths in the patch are those in Blender's tree.
    for name in sorted(CHANGED - {".gitattributes"}):
        done = subprocess.run(
            ["git", "diff", "--no-index", "--no-color", os.path.join(upstream, name),
             os.path.join(HERE, name)], stdout=subprocess.PIPE)
        text = done.stdout.decode("utf-8")
        for path in (os.path.join(upstream, name), os.path.join(HERE, name)):
            text = text.replace(path.replace(os.sep, "/").lstrip("/"), name)
        parts.append(text)
    return "".join(parts)


def check_commit(upstream):
    """Stop unless the checkout is at COMMIT: a patch only fits that revision."""
    head = git("rev-parse", "HEAD", cwd=upstream).decode().strip()
    if head != COMMIT:
        sys.exit("{:s} is at {:s}, blender/ was made from {:s} ({:s})".format(
            upstream, head[:12], COMMIT[:12], TAG))


def apply_patch(upstream, patch_file):
    """Apply a patch (from --patch / --write-patch) to an upstream checkout."""
    check_commit(upstream)
    patch_file = os.path.abspath(patch_file)
    if not os.path.isfile(patch_file):
        sys.exit("no patch file {:s}".format(patch_file))
    done = subprocess.run(["git", "apply", "--whitespace=nowarn", patch_file], cwd=upstream,
                          capture_output=True, text=True)
    if done.returncode != 0:
        sys.stderr.write(done.stderr)
        print("E git apply failed for {:s}".format(patch_file))
        return 1
    print("applied {:s} to {:s} (Blender {:s}); the new files of ADDED are not in the patch"
          .format(os.path.basename(patch_file), upstream, TAG))
    return 0


def compare(upstream, patch):
    check_commit(upstream)
    theirs, ours = tracked(upstream), tracked(ROOT, "blender/")
    if patch:
        sys.stdout.write(patch_text(upstream))
        return 0
    changed = {name for name in theirs & ours
               if not same(os.path.join(upstream, name), os.path.join(HERE, name))}
    wrong = []
    for title, found, expected in (("changed", changed, CHANGED), ("added", ours - theirs, ADDED),
                                   ("missing", theirs - ours, set())):
        for name in sorted(found - expected):
            wrong.append("{:s}, not in the list: blender/{:s}".format(title, name))
        for name in sorted(expected - found):
            wrong.append("in the list of {:s} files, but not {:s}: blender/{:s}".format(
                title, title, name))
    print("blender/ against Blender {:s} ({:s}): {:d} files the same, {:d} changed, {:d} added"
          .format(TAG, COMMIT[:8], len(theirs & ours) - len(changed), len(changed),
                  len(ours - theirs)))
    for line in wrong:
        print("E " + line)
    if not wrong:
        print("ok: only the files named in source-build/upstream.py differ")
    return 1 if wrong else 0


def main(argv):
    argv = list(argv)
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    write_to = None
    if "--write-patch" in argv:
        at = argv.index("--write-patch")
        if at + 1 >= len(argv):
            print("--write-patch needs a FILE")
            return 2
        write_to = argv[at + 1]
        del argv[at:at + 2]
    apply_file = None
    if "--apply" in argv:
        at = argv.index("--apply")
        if at + 1 >= len(argv):
            print("--apply needs a PATCHFILE and a DIR")
            return 2
        apply_file = argv[at + 1]
        del argv[at:at + 2]
    patch = "--patch" in argv
    rest = [arg for arg in argv if arg != "--patch"]
    if apply_file is not None:
        if len(rest) != 1:
            print("--apply PATCHFILE DIR: give the checkout of Blender {:s}".format(TAG))
            return 2
        return apply_patch(os.path.abspath(rest[0]), apply_file)
    if len(rest) > 1:
        print(__doc__.strip())
        return 2
    if write_to is not None:
        with tempfile.TemporaryDirectory(prefix="blender-upstream-") as folder:
            source_dir = os.path.abspath(rest[0]) if rest else folder
            if not rest:
                fetch(folder)
            check_commit(source_dir)
            text = patch_text(source_dir)
        with open(write_to, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote {:s} ({:d} bytes)".format(os.path.abspath(write_to), len(text)))
        return 0
    if rest:
        return compare(os.path.abspath(rest[0]), patch)
    with tempfile.TemporaryDirectory(prefix="blender-upstream-") as folder:
        fetch(folder)
        return compare(folder, patch)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
