"""User settings: one hand-editable JSON file next to the app."""

from __future__ import annotations

import dataclasses
import json
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class Settings:
    cursor_lock_enabled: bool = True
    dragon_alerts_enabled: bool = True
    dragon_thresholds: list[int] = field(default_factory=lambda: [60, 30, 15])
    dragon_countdown_from: int = 10
    first_dragon_spawn_s: float = 300.0
    dragon_respawn_s: float = 300.0
    elder_respawn_s: float = 360.0
    poll_interval_s: float = 0.5
    alert_duration_ms: int = 2500
    hotkey_cursor_lock: str = "ctrl+alt+l"
    hotkey_dragon: str = "ctrl+alt+d"


def settings_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "settings.json"
    return Path(__file__).resolve().parents[2] / "settings.json"


def _valid(value: object, default: object) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str)
    if isinstance(default, list):
        return isinstance(value, list) and all(
            isinstance(v, int) and not isinstance(v, bool) for v in value
        )
    return False


def load_settings(path: Path) -> Settings:
    defaults = Settings()
    if not path.exists():
        save_settings(defaults, path)
        return defaults
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("settings file unreadable (%s); using defaults, file left untouched", exc)
        return defaults
    if not isinstance(data, dict):
        log.warning("settings file is not a JSON object; using defaults")
        return defaults

    values = {}
    for f in dataclasses.fields(Settings):
        default = getattr(defaults, f.name)
        if f.name not in data:
            continue
        value = data[f.name]
        if _valid(value, default):
            values[f.name] = float(value) if isinstance(default, float) else value
        else:
            log.warning("setting %r has invalid value %r; using default %r", f.name, value, default)
    return Settings(**values)


def save_settings(settings: Settings, path: Path) -> None:
    path.write_text(
        json.dumps(dataclasses.asdict(settings), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
