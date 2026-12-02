"""Glue between the game session, the vision worker, the tracker and the minimap overlay."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from ..config import Settings
from .geometry import Rect, geometry_from_bp
from .tracker import JunglerTracker


ICON_RETRY_S = 30.0
OUT_OF_SIGHT_S = 3.0        # the jungler must have been out of view this long to count as "appearing"
CAUTION_COOLDOWN_S = 10.0   # never more than one caution sound per 10 s  # retry icons that failed to download (CDN hiccup) this often during a game


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="icon-loader", daemon=True).start()


class MinimapController(QObject):
    _icons_ready = Signal(object)

    def __init__(self, settings: Settings, store, worker, tracker: JunglerTracker, overlay,
                 run_async: Callable[[Callable[[], None]], None] = start_thread,
                 on_jungler_spotted: Callable[[], None] | None = None):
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
        self._loading = False
        self._icons_missing = False
        self._next_retry = 0.0
        self._now = 0.0
        self.needs_calibration = False
        self._on_spotted = on_jungler_spotted
        self._last_visible: float | None = None
        self._last_caution: float | None = None
        self._icons_ready.connect(self._apply_icons)

    def _hide(self) -> None:
        self._worker.set_geometry(None)
        self._overlay.set_geometry(None)

    def on_raw(self, session, client: Rect | None, now: float, lol_in_front: bool = True) -> None:
        self._session = session
        self._now = now
        snap = session.snapshot
        me = snap.active_player if snap else None
        self._active = session.state == "active" and snap is not None and client is not None and me is not None
        if not self._active:
            if snap is None:  # game over: the next game starts from a clean slate
                self._roster = None
                self._worker.set_targets(None, {}, {})   # never match the next game with these
                self._icons_missing = False
                self._tracker.reset(None, None)
                self._last_visible = self._last_caution = None
            self.needs_calibration = False
            self._hide()
            return

        geom = geometry_from_bp(client, self._s.minimap_rect_bp)
        self.needs_calibration = geom is None
        shown = geom if self._s.minimap_tracking_enabled else None
        self._worker.set_geometry(shown)  # keeps tracking while alt-tabbed
        self._overlay.set_geometry(shown if lol_in_front else None)  # but never draws over other apps

        enemy_team = "CHAOS" if me.team == "ORDER" else "ORDER"
        roster = tuple(sorted((p.team, p.champion_key, p.skin_id) for p in snap.players))
        retry_due = self._icons_missing and not self._loading and now >= self._next_retry
        if roster != self._roster or retry_due:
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
                    icons = self._store.icons(p.champion_key, p.skin_id)   # skin and default
                    if icons:
                        out[p.champion_key] = icons
                return out

            enemy_t, ally_t = load(enemies), load(allies)
            missing = len(enemy_t) + len(ally_t) < len(enemies) + len(allies)
            self._icons_ready.emit((roster, enemy_team, enemy_t, ally_t, jungler_key, missing))

        self._loading = True
        self._run_async(work)

    def _apply_icons(self, payload) -> None:
        roster, enemy_team, enemy_t, ally_t, jungler_key, missing = payload
        self._loading = False
        if roster != self._roster:
            return  # a newer game started while these were loading
        self._icons_missing = missing
        self._next_retry = self._now + ICON_RETRY_S
        first_load = self._tracker.view(0.0).champion_key != (jungler_key or "")
        self._worker.set_targets(enemy_team, enemy_t, ally_t)
        if first_load:
            self._tracker.reset(jungler_key, enemy_team)

    def on_sightings(self, t: float, sightings: list) -> None:
        if self._session is None or not self._active:
            return
        clock = self._session.game_clock(t)
        if clock is not None:
            self._tracker.observe(clock, sightings)

    def jungler_view(self, clock: float):
        return self._tracker.view(clock) if self._active else None

    def tick(self, now: float) -> None:
        if not self._active or not self._s.minimap_tracking_enabled or self._session is None:
            self._overlay.set_view(None)
            return
        clock = self._session.game_clock(now)
        view = None if clock is None else self._tracker.view(clock)
        self._overlay.set_view(view)
        if view is not None and view.status == "visible":
            appeared = self._last_visible is None or now - self._last_visible >= OUT_OF_SIGHT_S
            cooled = self._last_caution is None or now - self._last_caution >= CAUTION_COOLDOWN_S
            if appeared and cooled and self._s.jungler_sound_enabled and self._on_spotted is not None:
                self._last_caution = now
                self._on_spotted()
            self._last_visible = now
