"""Game session: turns raw API responses into a state and the alerts to show."""

from __future__ import annotations

import time

from .config import Settings
from .dragon import Alert, DragonAlerts
from .snapshot import GameSnapshot, parse_snapshot

NEW_GAME_BACKSTEP_S = 5.0
MISSES_BEFORE_RESET = 6  # ~3 s at 0.5 s polling: one slow request must not cost an alert
CLOCK_CAP_S = 2.0        # never extrapolate the game clock further than this past the last answer


class GameSession:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._dragon = DragonAlerts(settings)
        self._last_game_time: float | None = None
        self._misses = 0
        self._snap_wall: float = 0.0
        self.snapshot: GameSnapshot | None = None
        self.state = "waiting"

    def _reset(self) -> None:
        self._dragon.reset()
        self._last_game_time = None
        self.snapshot = None

    def game_clock(self, now_monotonic: float) -> float | None:
        """Game time now, extrapolated from the last snapshot (capped)."""
        if self.snapshot is None:
            return None
        return round(self.snapshot.game_time + min(CLOCK_CAP_S, max(0.0, now_monotonic - self._snap_wall)), 6)

    def on_raw(self, raw: dict | None, now: float | None = None) -> list[Alert]:
        now = time.monotonic() if now is None else now
        try:
            snap = parse_snapshot(raw) if raw is not None else None
        except (TypeError, ValueError, AttributeError, KeyError):   # half-written data while the game loads
            snap = None
        if snap is None:
            self._misses += 1
            if self.state != "active" or self._misses >= MISSES_BEFORE_RESET:
                self.state = "waiting"
                self._reset()
            return []
        self._misses = 0
        if not snap.is_supported_mode:
            self.state = "unsupported"
            self._reset()
            return []

        if self._last_game_time is not None and snap.game_time < self._last_game_time - NEW_GAME_BACKSTEP_S:
            self._reset()
        self._last_game_time = snap.game_time
        self.snapshot = snap
        self._snap_wall = now
        self.state = "active"

        if not self._settings.dragon_alerts_enabled:
            self._dragon.reset()  # re-enabling later starts from a clean rebase, no stale burst
            return []
        return self._dragon.update(snap)
