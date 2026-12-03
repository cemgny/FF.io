"""When the NEXT ITEMS panel shows, and what it suggests (recomputed when items change)."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from ..config import Settings
from ..lane.controller import OPGG_POSITION
from .path import plan, plan_items
from .rules import RULES_FILE, load_rules, suggest


def _start_thread(fn) -> None:
    threading.Thread(target=fn, name="build-profile", daemon=True).start()


BASE_RETRY_S = 30.0


class BuildController(QObject):
    _build_ready = Signal(object)

    def __init__(self, settings: Settings, panel, static, images,
                 base_build_loader: Callable[[str, str | None], object],
                 run_async=_start_thread, rules: dict | None = None, on_move_end=None):
        super().__init__()
        self._s = settings
        self._on_move_end = on_move_end   # the app unchecks the tray item (which calls set_move_mode(False))
        self._game_on = False
        self._panel = panel
        self._static = static
        self._images = images
        self._load_build = base_build_loader
        self._run = run_async
        self._rules = rules or load_rules(RULES_FILE)
        self._key: str | None = None
        self._retry_at: float | None = None   # when to ask again for a base build that failed to load
        self._now = 0.0
        self._base = None
        self._inputs = None
        self._suggestions: list = []
        self._move_mode = False
        self._build_ready.connect(self._on_build)

    def _on_build(self, payload) -> None:
        key, build = payload
        if key == self._key:
            self._base = build
            self._inputs = None  # recompute with the base build
            self._retry_at = self._now + BASE_RETRY_S if build is None else None

    def _hide(self) -> None:
        self._panel.set_suggestions([], self._static, self._images)

    def _set_plan(self, snap, me) -> None:
        """The way to the first suggestion: its components and the gold still missing (follows the gold live)."""
        first = self._suggestions[0].item_id if self._suggestions else None
        self._panel.set_plan(plan(first, me.item_ids, snap.current_gold, self._static) if first else None)

    def set_move_mode(self, on: bool, client) -> None:
        self._move_mode = on
        if client is not None:
            self._panel.place(client, self._s.build_panel_bp)
        self._panel.set_move_mode(on)

    def tick(self, session, client, now: float, lol_in_front: bool) -> None:
        game_on = session.state == "active"
        game_ended, self._game_on = self._game_on and not game_on, game_on
        if self._move_mode and game_ended:  # never leave a dashed, focus-taking panel over the client after a match
            if self._on_move_end is not None:
                self._on_move_end()
            else:
                self.set_move_mode(False, client)
        snap = session.snapshot
        me = snap.active_player if snap else None
        playing = session.state == "active" and snap is not None and me is not None
        in_game = self._s.build_panel_enabled and playing
        self._now = now
        if session.state != "active" and self._key is not None:
            self._key, self._base, self._inputs, self._retry_at = None, None, None, None   # next game: load again
        if playing:   # also with the panel off: the skill marker uses the same build
            if self._base is None and self._retry_at is not None and now >= self._retry_at:
                self._key, self._retry_at = None, None
            self._update(snap, me)  # always, also in move mode: it must follow a new champion and new items
            self._set_plan(snap, me)
        if self._move_mode:  # the user is dragging it into place: keep it up, whatever has focus
            self._panel.set_suggestions(self._suggestions, self._static, self._images)
            return
        if not in_game or client is None or not lol_in_front:
            self._hide()
            return
        self._panel.place(client, self._s.build_panel_bp)
        self._panel.set_suggestions(self._suggestions, self._static, self._images)

    def _update(self, snap, me) -> None:
        """Load the base build when the champion/role changes; recompute suggestions when items change."""
        profile_key = (me.champion_key, OPGG_POSITION.get(me.position.upper()))
        if profile_key != self._key:
            self._key, self._base, self._inputs = profile_key, None, None
            key = profile_key

            def work() -> None:
                try:
                    build = self._load_build(*key)
                except Exception:  # noqa: BLE001 - no stats: counters still work
                    build = None
                self._build_ready.emit((key, build))

            self._run(work)
        enemies = [p for p in snap.players if p.team and p.team != me.team]
        inputs = (me.item_ids, tuple((p.champion_key, p.item_ids, p.kills, p.deaths) for p in enemies), self._base)
        if inputs != self._inputs:
            self._inputs = inputs
            my_id = self._static.champion_id_for_key(me.champion_key) or 0
            self._suggestions = suggest(my_id, self._base, me.item_ids, enemies, self._static, self._rules)
            urls = [self._static.item_icon_url(s.item_id) for s in self._suggestions]
            if self._suggestions:
                urls += [self._static.item_icon_url(i) for i in plan_items(self._suggestions[0].item_id, self._static)]

            def fetch_icons() -> None:
                for url in urls:
                    if url:
                        self._images.fetch(url)

            self._run(fetch_icons)

    @property
    def base_build(self):
        """This game's op.gg build for my champion and role (None until it is loaded)."""
        return self._base

    def toggle(self) -> bool:
        self._s.build_panel_enabled = not self._s.build_panel_enabled
        return self._s.build_panel_enabled
