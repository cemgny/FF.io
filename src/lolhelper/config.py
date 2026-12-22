"""User settings: one hand-editable JSON file next to the app.

The file belongs to the user. We never overwrite a file we could not parse, we
keep keys we do not know, and we only write back the fields that changed.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import logging
import os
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
    minimap_rect_bp: list[int] = field(default_factory=list)
    vision_fps: float = 6.0
    jungler_speed: float = 380.0
    jungler_unknown_fraction: float = 0.5
    minimap_tracking_enabled: bool = True
    hotkey_calibrate: str = "ctrl+alt+m"
    rune_page_id: int = 0
    stats_tier: str = "emerald_plus"
    champ_select_enabled: bool = True
    league_dir: str = ""
    sound_enabled: bool = True
    sound_volume: int = 70
    voice_calls_enabled: bool = True    # alerts said by a recorded voice ("Top miss") instead of their sound
    voice_name: str = "skye"            # which recorded voice: skye or juno
    voice_off: list[str] = field(default_factory=lambda: ["dragon_one_minute", "elder_one_minute"])  # calls not said
    voice_volume: int = 80
    objective_tiles_enabled: bool = True
    objective_tiles_pos: list[int] = field(default_factory=list)  # [dx, y] in 1/10000 of client height
    objective_tile_px: int = 0  # 0 = scale with the screen height
    grubs_spawn_s: float = 480.0
    grubs_leave_s: float = 885.0
    herald_spawn_s: float = 900.0
    herald_leave_s: float = 1185.0
    baron_spawn_s: float = 1200.0
    baron_respawn_s: float = 360.0
    lane_hud_enabled: bool = True
    objective_calls_enabled: bool = True    # "5v3 · 24s · TAKE BARON", "DRAGON FREE · JUNGLER TOP"
    power_spike_alerts_enabled: bool = True # "ZED HIT 6", "DRAVEN: BLOODTHIRSTER"
    benchmark_enabled: bool = True      # 10:00 and 20:00: CS against a rank target, my average, my opponent
    jungle_route_enabled: bool = True   # the jungler's first clear as 1-2-3 on the minimap, until 3:30
    jungle_route_start: str = "blue"    # "blue" or "red": the buff the clear starts at
    jungle_calls_enabled: bool = True   # for the jungler: where the enemy jungler is and what that leaves open
    miss_alerts_enabled: bool = True
    lane_dots_enabled: bool = True
    overlay_scale: int = 100          # "Overlay size" in percent: every in-game overlay grows or shrinks with it
    # Each element's own size in percent, on top of overlay_scale: Shift + right-drag on the element changes it
    tiles_scale: int = 100            # objective tiles, with the lane dots and the gear beside them
    lane_hud_scale: int = 100
    build_panel_scale: int = 100
    champ_panel_scale: int = 150
    postgame_panel_scale: int = 150
    minimap_mirror_enabled: bool = False   # a live copy of the minimap, placed and sized like any element
    minimap_mirror_bp: list[int] = field(default_factory=list)   # top-left in 1/10000 of the client
    minimap_mirror_scale: int = 100        # percent of the real minimap's size
    feed_bp: list[int] = field(default_factory=list)   # the top-left news feed (power spikes, vision reminders)
    feed_scale: int = 100
    vision_reminders_enabled: bool = True   # "Dragon in 1:15 · no control ward"
    skill_marker_enabled: bool = True       # an arrow over the ability to level next
    # (new names in 0.3.3: the old frame had other proportions, a place and size saved for it would not fit)
    skill_arrow_bp: list[int] = field(default_factory=list)   # top-left of the arrow + four-ability strip
    skill_arrow_scale: int = 100           # 100 = the game's HUD scale 100
    scout_bp: list[int] = field(default_factory=list)   # the scouting panel's top-left in 1/10000 of the client
    scout_scale: int = 100
    hotkey_scout: str = "ctrl+alt+s"        # close / bring back the scouting panel
    update_repo: str = "cemgny/FF.io"                   # "owner/name" on GitHub: where new versions are published ("" = no checks)
    hints_seen: int = 0               # one bit per intro hint that was already shown (0 shows them all again)
    hide_from_capture: bool = False
    ai_review_enabled: bool = False        # after a game, ask the signed-in Claude Code for the one thing to fix
    ai_plan_enabled: bool = False          # in champion select, once the picks are in, ask Claude for a game plan
    scout_enabled: bool = True             # every player's rank, win rate and streak, from the loading screen on
    ai_review_language: str = "Turkish"    # the language Claude writes in ("" or "English": English)
    ai_review_model: str = "claude-opus-5-5"   # passed to `claude --model` ("" = that account's default)
    postgame_report_enabled: bool = True   # summary panel + saved page after each game   # True: screen shares / screenshots skip the overlays (the minimap marks always)
    miss_unseen_s: float = 5.0
    wave_interval_s: float = 30.0
    recall_s: float = 8.0
    build_panel_enabled: bool = True
    build_panel_bp: list[int] = field(default_factory=list)
    hotkey_build_panel: str = "ctrl+alt+b"
    jungler_sound_enabled: bool = True


OVERLAY_SCALE_MIN, OVERLAY_SCALE_MAX, OVERLAY_SCALE_STEP = 60, 200, 10
ELEMENT_SCALE_MIN, ELEMENT_SCALE_MAX, ELEMENT_SCALE_STEP = 50, 300, 10
ELEMENT_SCALES = ("tiles_scale", "lane_hud_scale", "build_panel_scale", "champ_panel_scale", "postgame_panel_scale",
                  "minimap_mirror_scale", "feed_scale", "skill_arrow_scale", "scout_scale")
MISS_UNSEEN_MIN, MISS_UNSEEN_MAX, MISS_UNSEEN_STEP = 3, 30, 1   # seconds unseen before a MISS call

# Largest sensible value per numeric field.
_MAXIMUMS: dict[str, float] = {
    "vision_fps": 15,
    "minimap_rect_bp": 10000,
    "jungler_unknown_fraction": 1.0,
    "sound_volume": 100,
    "voice_volume": 100,
    "objective_tiles_pos": 20000,
    "objective_tile_px": 128,
    "build_panel_bp": 10000,
    "minimap_mirror_bp": 10000,
    "feed_bp": 10000,
    "skill_arrow_bp": 10000,
    "scout_bp": 10000,
    "overlay_scale": OVERLAY_SCALE_MAX,
    "miss_unseen_s": MISS_UNSEEN_MAX,
    "dragon_countdown_from": 60,
    "poll_interval_s": 5,
    "alert_duration_ms": 60000,
    "first_dragon_spawn_s": 3600,
    "dragon_respawn_s": 3600,
    "elder_respawn_s": 3600,
    "wave_interval_s": 120,
    "recall_s": 60,
    "dragon_thresholds": 3600,
    **{name: ELEMENT_SCALE_MAX for name in ELEMENT_SCALES},
}

# Smallest sensible value per numeric field; anything lower falls back to the default.
_MINIMUMS: dict[str, float] = {
    "minimap_rect_bp": 0,
    "rune_page_id": 0,
    "sound_volume": 0,
    "voice_volume": 0,
    "objective_tiles_pos": -20000,
    "objective_tile_px": 0,
    "grubs_spawn_s": 1,
    "grubs_leave_s": 1,
    "herald_spawn_s": 1,
    "herald_leave_s": 1,
    "baron_spawn_s": 1,
    "baron_respawn_s": 1,
    "miss_unseen_s": MISS_UNSEEN_MIN,
    "wave_interval_s": 5,
    "recall_s": 1,
    "build_panel_bp": 0,
    "minimap_mirror_bp": 0,
    "feed_bp": 0,
    "skill_arrow_bp": 0,
    "scout_bp": 0,
    "overlay_scale": OVERLAY_SCALE_MIN,
    "vision_fps": 3,   # below ~2 frames/s the jungler tracker cannot confirm a sighting
    "jungler_speed": 100,
    "jungler_unknown_fraction": 0.05,
    "dragon_thresholds": 1,
    "dragon_countdown_from": 0,
    "first_dragon_spawn_s": 1,
    "dragon_respawn_s": 1,
    "elder_respawn_s": 1,
    "poll_interval_s": 0.1,
    "alert_duration_ms": 200,
    "hints_seen": 0,
    **{name: ELEMENT_SCALE_MIN for name in ELEMENT_SCALES},
}


def settings_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "settings.json"
    return Path(__file__).resolve().parents[2] / "settings.json"


def log_path(name: str = "feeder.log") -> Path | None:
    """The packaged app has no console: it logs to feeder.log next to the exe (friends can send it)."""
    return settings_path().parent / name if getattr(sys, "frozen", False) else None


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _in_range(name: str, v: float) -> bool:
    lo, hi = _MINIMUMS.get(name), _MAXIMUMS.get(name)
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _valid(name: str, value: object, default: object) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return _is_int(value) and _in_range(name, value)
    if isinstance(default, float):
        return (_is_int(value) or isinstance(value, float)) and _in_range(name, value)
    if isinstance(default, str):
        return isinstance(value, str)
    if isinstance(default, list):
        return isinstance(value, list) and all(_is_int(v) and _in_range(name, v) for v in value)
    return False


def _settings_from(data: dict) -> Settings:
    defaults = Settings()
    values = {}
    for f in dataclasses.fields(Settings):
        if f.name not in data:
            continue
        default = getattr(defaults, f.name)
        value = data[f.name]
        if _valid(f.name, value, default):
            values[f.name] = float(value) if isinstance(default, float) else value
        else:
            log.warning("setting %r has invalid value %r; using default %r", f.name, value, default)
    return Settings(**values)


def _write_json(path: Path, data: dict) -> bool:
    try:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError as exc:
        log.warning("could not write settings to %s: %s", path, exc)
        return False


class SettingsStore:
    def __init__(self, path: Path):
        self._path = Path(path)
        self._raw: dict = {}
        self._writable = True
        self._loaded = Settings()

    def load(self) -> Settings:
        if not self._path.exists():
            self._raw = dataclasses.asdict(Settings())
            _write_json(self._path, self._raw)
            self._writable = True
            self._loaded = Settings()
            return Settings()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as exc:
            log.warning("settings file unreadable (%s); using defaults, the file will not be modified", exc)
            self._writable = False
            self._loaded = Settings()
            return Settings()
        self._raw = data
        self._writable = True
        self._loaded = _settings_from(data)
        return copy.deepcopy(self._loaded)

    def save(self, settings: Settings) -> None:
        if not self._writable:
            log.warning("settings file could not be parsed earlier; not saving changes")
            return
        changed = {
            f.name: getattr(settings, f.name)
            for f in dataclasses.fields(Settings)
            if getattr(settings, f.name) != getattr(self._loaded, f.name)
        }
        if not changed:
            return
        self._raw.update(copy.deepcopy(changed))
        if _write_json(self._path, self._raw):
            self._loaded = copy.deepcopy(settings)


def load_settings(path: Path) -> Settings:
    return SettingsStore(path).load()


def save_settings(settings: Settings, path: Path) -> None:
    _write_json(Path(path), dataclasses.asdict(settings))
