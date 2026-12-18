"""One private settings file shared by account, sync and key management."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

SETTINGS_FILE = Path.home() / ".photo_score" / "settings.json"


def load_settings() -> dict:
    try:
        raw = SETTINGS_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise json.JSONDecodeError("Expected a photo settings object", raw, 0)
    return data


def update_settings(**changes) -> None:
    """Merge updates after network waits and replace the file atomically."""
    settings = load_settings()
    for name, value in changes.items():
        if value is None:
            settings.pop(name, None)
        else:
            settings[name] = value

    SETTINGS_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # NamedTemporaryFile is owner-only on POSIX. Closing before replacement
    # also lets Windows rename it while the app is running.
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=SETTINGS_FILE.parent, delete=False
    ) as temp:
        path = Path(temp.name)
        try:
            json.dump(settings, temp, indent=2)
            temp.close()
            path.replace(SETTINGS_FILE)
        finally:
            path.unlink(missing_ok=True)
