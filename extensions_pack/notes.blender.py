# Blender side of the `note` extension (idea #237: semantic scene memory).
# Stores key/value design notes directly on bpy.context.scene so they persist in .blend files
# and checkpoints.
import json

_NOTES_KEY = "aif_notes"


def _load_notes():
    raw = bpy.context.scene.get(_NOTES_KEY)
    if not raw:
        return {}
    try:
        data = json.loads(str(raw))
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def _save_notes(data):
    if data:
        bpy.context.scene[_NOTES_KEY] = json.dumps(data, ensure_ascii=False, sort_keys=True)
    elif _NOTES_KEY in bpy.context.scene:
        del bpy.context.scene[_NOTES_KEY]


def note(key, text=None):
    """Read or store a persistent design note in the current scene."""
    if not isinstance(key, str) or not key.strip():
        raise ValueError("note: key must be a non-empty string")
    key = key.strip()
    data = _load_notes()
    if text is None:
        return data.get(key, "")
    value = str(text).strip()
    data[key] = value
    _save_notes(data)
    return value


def unnote(key):
    """Delete a single design note from the current scene. Returns True if it existed."""
    if not isinstance(key, str) or not key.strip():
        raise ValueError("unnote: key must be a non-empty string")
    key = key.strip()
    data = _load_notes()
    if key not in data:
        return False
    del data[key]
    _save_notes(data)
    return True


def notes(clear=False):
    """Return all scene design notes as a dict (or clear them with clear=True)."""
    if clear:
        _save_notes({})
        return {}
    return dict(_load_notes())
