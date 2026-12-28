"""The few things the GUI remembers between runs"""

import json
import os
from pathlib import Path


def _path():
    override = os.environ.get("MDDL_SETTINGS")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or Path.home() / ".config"
    return Path(base) / "MDDL" / "settings.json"


def load():
    """Saved settings, with defaults for anything missing or unreadable"""
    values = {
        "folder": str(Path.home() / "MangaDex"),
        "dark": False,
        "group_last": False,
        "hide_volume": False,
    }
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
        for key, default in values.items():
            if isinstance(saved.get(key), type(default)):
                values[key] = saved[key]
    except (OSError, ValueError, AttributeError):
        pass
    return values


def save(values):
    """Failing to remember a preference is never worth interrupting the app for"""
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values, indent=2), encoding="utf-8")
    except OSError:
        pass
