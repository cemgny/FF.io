"""Glue between the game session, the vision worker, the tracker and the minimap overlay."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from ..config import Settings
from .geometry import Rect, geometry_from_bp
from .tracker import JunglerTracker


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="icon-loader", daemon=True).start()


class MinimapController(QObject):
    _icons_ready = Signal(object)

    def __init__(self, settings: Settings, store, worker, tracker: JunglerTracker, overlay,
                 run_async: Callable[[Callable[[], None]], None] = start_thread):
        super().__init__()
        self._s = settings
        self._store = store
        self._worker = worker
        self._tracker = tracker
        self._overlay = overlay
        self._run_async = run_async
        self._roster: tuple | None = None
        self._session = None
        self._active = False
        self.needs_calibration = False
        self._icons_ready.connect(self._apply_icons)

    def _hide(self) -> None:
        self._worker.set_geometry(None)
        self._overlay.set_geometry(None)

    def on_raw(self, session, client: Rect | None, now: float) -> None:
        self._session = session
        snap = session.snapshot
        me = snap.active_player if snap else None
        self._active = session.state == "active" and snap is not None and client is not None and me is not None
        if not self._active:
            self._roster = None if snap is None else self._roster
            self.needs_calibration = False
            self._hide()
            return

        geom = geometry_from_bp(client, self._s.minimap_rect_bp)
        self.needs_calibration = geom is None
        shown = geom if self._s.minimap_tracking_enabled else None
        self._worker.set_geometry(shown)
        self._overlay.set_geometry(shown)

        enemy_team = "CHAOS" if me.team == "ORDER" else "ORDER"
        roster = tuple(sorted((p.team, p.champion_key, p.skin_id) for p in snap.players))
        if roster != self._roster:
            self._roster = roster
            self._load_icons(roster, snap, enemy_team)

        jungler = snap.jungler_of(enemy_team)
        clock = session.game_clock(now)
        if jungler is not None and clock is not None:
            self._tracker.set_dead(clock, jungler.is_dead)

    def _load_icons(self, roster: tuple, snap, enemy_team: str) -> None:
        enemies = [p for p in snap.players if p.team == enemy_team]
        allies = [p for p in snap.players if p.team != enemy_team]
        jungler = snap.jungler_of(enemy_team)
        jungler_key = jungler.champion_key if jungler else None

        def work() -> None:
            def load(players):
                out = {}
                for p in players:
                    icon = self._store.icon(p.champion_key, p.skin_id)
                    if icon is not None:
                        out[p.champion_key] = icon
                return out

            self._icons_ready.emit((roster, enemy_team, load(enemies), load(allies), jungler_key))

        self._run_async(work)

    def _apply_icons(self, payload) -> None:
        roster, enemy_team, enemy_t, ally_t, jungler_key = payload
        if roster != self._roster:
            return  # a newer game started while these were loading
        self._worker.set_targets(enemy_team, enemy_t, ally_t)
        self._tracker.reset(jungler_key, enemy_team)

    def on_sightings(self, t: float, sightings: list) -> None:
        if self._session is None or not self._active:
            return
        clock = self._session.game_clock(t)
        if clock is not None:
            self._tracker.observe(clock, sightings)

    def tick(self, now: float) -> None:
        if not self._active or not self._s.minimap_tracking_enabled or self._session is None:
            self._overlay.set_view(None)
            return
        clock = self._session.game_clock(now)
        self._overlay.set_view(None if clock is None else self._tracker.view(clock))
