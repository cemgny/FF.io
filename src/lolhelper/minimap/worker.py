"""Background thread: capture the minimap rectangle, detect icons, emit sightings."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QThread, Signal

from ..lane.minions import find_minions
from .detect import detect_frame
from .geometry import MinimapGeometry, Rect

log = logging.getLogger(__name__)
IDLE_WAIT_S = 0.25


class MssGrab:
    """Screen capture of one rectangle (GDI, like a screenshot). Create and use on one thread."""

    def __init__(self):
        import mss

        self._sct = mss.mss()

    def __call__(self, rect: Rect) -> np.ndarray:
        l, t, r, b = rect
        shot = self._sct.grab({"left": l, "top": t, "width": r - l, "height": b - t})
        return np.ascontiguousarray(np.asarray(shot)[:, :, :3])


class VisionWorker(QThread):
    sightings = Signal(float, list)
    minions = Signal(float, list)

    def __init__(self, fps: float, grab: Callable[[Rect], np.ndarray] | None = None):
        super().__init__()
        self._fps = fps
        self._grab = grab
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._geom: MinimapGeometry | None = None
        self._enemy_team: str | None = None
        self._enemy_t: dict = {}
        self._ally_t: dict = {}

    def set_geometry(self, geom: MinimapGeometry | None) -> None:
        with self._lock:
            self._geom = geom

    def set_targets(self, enemy_team: str | None, enemy_templates: dict, ally_templates: dict) -> None:
        with self._lock:
            self._enemy_team, self._enemy_t, self._ally_t = enemy_team, dict(enemy_templates), dict(ally_templates)

    def set_fps(self, fps: float) -> None:
        self._fps = fps

    def stop(self) -> None:
        self._stop.set()

    def step(self) -> list | None:
        """One capture + detection. Returns the sightings, or None when idle (nothing to do)."""
        with self._lock:
            geom, team, enemy_t, ally_t = self._geom, self._enemy_team, self._enemy_t, self._ally_t
        if geom is None or team is None or not enemy_t:
            return None
        if self._grab is None:
            self._grab = MssGrab()
        img = self._grab(geom.rect)
        found, candidates = detect_frame(img, geom, team, enemy_t, ally_t)
        t = time.monotonic()
        self.sightings.emit(t, found)  # includes nameless rings ("" key) for icons that could not be identified
        ally = "ORDER" if team == "CHAOS" else "CHAOS"
        self.minions.emit(t, find_minions(img, geom, ally, exclude=[(c.x, c.y) for c in candidates]))
        return found

    def run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                did_work = self.step() is not None
            except Exception:  # noqa: BLE001 - a bad frame must not kill tracking for the game
                log.exception("minimap frame failed")
                did_work = True
            wait = (1.0 / max(self._fps, 0.1)) - (time.monotonic() - started) if did_work else IDLE_WAIT_S
            self._stop.wait(max(0.0, wait))
