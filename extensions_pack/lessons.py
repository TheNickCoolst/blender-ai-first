"""Client side of the `lesson` extension (idea #239: recurring error lessons ledger)."""
import json
import os
import time

REFERENCE = """\
  lesson [QUERY]          show top recurring agent error lessons from lessons.jsonl
"""


def _lessons_path():
    base = os.environ.get("BLENDER_AI_FIRST_DIR") or os.path.expanduser("~/.blender-ai-first")
    return os.path.join(base, "lessons.jsonl")


def _read_lessons(path):
    if not os.path.isfile(path):
        return []
    items = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict) and "topic" in obj and "text" in obj:
                    items.append(obj)
            except ValueError:
                continue
    return items


def _write_lessons(path, items):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for item in items:
            fh.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")


@command("lesson", help="store and query recurring agent error lessons (lessons.jsonl)",
         blender=False,
         arguments=[("query", dict(nargs="?", default="")),
                    ("note", dict(nargs="*")),
                    (("--add",), dict(action="store_true")),
                    (("--top",), dict(type=int, default=5)),
                    (("--clear",), dict(action="store_true"))],
         reference="--add TOPIC TEXT...: save/increment a lesson; --top N: show top N; --clear: wipe")
def lesson_cmd(args, blender, out):
    path = _lessons_path()
    if args.clear:
        if os.path.isfile(path):
            os.remove(path)
        out("lessons cleared")
        return 0
    if args.add:
        topic = args.query.strip()
        text = " ".join(args.note).strip()
        if not topic or not text:
            out("lesson --add needs TOPIC and TEXT")
            return 2
        items = _read_lessons(path)
        now = int(time.time())
        for item in items:
            if item["topic"].lower() == topic.lower() and item["text"].lower() == text.lower():
                item["count"] = int(item.get("count", 1)) + 1
                item["updated"] = now
                _write_lessons(path, items)
                out("saved [count={:d}] {:s}: {:s}".format(item["count"], item["topic"], item["text"]))
                return 0
        entry = dict(topic=topic, text=text, count=1, updated=now)
        items.append(entry)
        _write_lessons(path, items)
        out("saved [count=1] {:s}: {:s}".format(topic, text))
        return 0

    items = _read_lessons(path)
    q = args.query.strip().lower()
    if q:
        items = [it for it in items if q in it["topic"].lower() or q in it["text"].lower()]
    if not items:
        out("no lessons")
        return 0
    items.sort(key=lambda it: (-int(it.get("count", 1)), -int(it.get("updated", 0)), it["topic"]))
    for it in items[:max(1, args.top)]:
        out("[{:d}x] {:s}: {:s}".format(int(it.get("count", 1)), it["topic"], it["text"]))
    return 0
