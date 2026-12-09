"""One CI shard of the tests: python .github/shard.py K N [ARGS of run_all.py ...] runs the
test files of shard K of N with run_all.py (its exit code); without ARGS it prints their names.

Every file of run_all.TESTS goes to exactly one shard. The slowest first, each to the shard
with the least seconds so far (run_all.SLOW, else DEFAULT; a SERIAL file counts twice: it runs
alone, not beside the others). N = 1: all of them.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import run_all  # noqa: E402

DEFAULT = 12.0


def weight(name):
    seconds = run_all.SLOW.get(name, DEFAULT)
    return seconds * 2 if name in run_all.SERIAL else seconds


def shards(count):
    names = [name for name in run_all.TESTS
             if os.path.exists(os.path.join(run_all.HERE, name))]
    groups = [[] for _ in range(count)]
    load = [0.0] * count
    for name in sorted(names, key=lambda name: (-weight(name), name)):
        k = load.index(min(load))
        groups[k].append(name)
        load[k] += weight(name)
    return groups


def main(argv):
    k, n = int(argv[1]), int(argv[2])
    if not 1 <= k <= n:
        print("shard {:d} of {:d}: K must be 1..N".format(k, n), file=sys.stderr)
        return 2
    names = shards(n)[k - 1]
    if len(argv) == 3:
        print(" ".join(names))
        return 0
    print("shard {:d} of {:d}: {:d} files".format(k, n, len(names)), flush=True)
    return run_all.main(argv[3:] + names)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
