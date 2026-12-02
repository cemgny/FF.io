"""Glue for the lane features: snapshots + minimap sightings/minions -> lane HUD view and MISS alerts."""

from __future__ import annotations

import math
import threading
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QObject, Signal

from ..config import Settings
from ..dragon import Alert
from ..minimap.geometry import FOUNTAIN
from .economy import next_purchase
from .geometry import lane_of
from .hud import LaneView
from .jungle import JungleView, jungle_call
from .dots import ROLES as DOT_ROLES
from .dots import WAVE_ROLES
from .state import (MissTracker, back_advice, gank_ready, jungler_dot, lane_leads, lane_of_position, my_lane,
                    push_read, wave_read, wave_timer)

OPGG_POSITION = {"TOP": "TOP", "JUNGLE": "JUNGLE", "MIDDLE": "MID", "BOTTOM": "ADC", "UTILITY": "SUPPORT"}
POSITION_LABEL = {"TOP": "TOP", "MIDDLE": "MID", "BOTTOM": "BOT", "UTILITY": "SUP"}
DOT_POSITION = {"TOP": "TOP", "MID": "MIDDLE", "BOT": "BOTTOM", "SUP": "UTILITY"}  # JNG comes from the tracker
LANE_DOT_ROLES = {"TOP": ("TOP",), "MID": ("MID",), "BOT": ("BOT", "SUP")}         # whose dots a gank call needs

MINIONS_FRESH_S = 2.0  # no fresh minion frame (tracking off, game hidden): no push read
PUSH_HOLD_S = 2.5
ADVICE_FROM_S = 90.0   # no item/back hints before 1:30 (starting items are bought at the start)
BASE_RADIUS = 3000.0
ME_POS_FRESH_S = 3.0    # my own icon not matched for longer than this: where I am is unknown


def _start_thread(fn) -> None:
    threading.Thread(target=fn, name="lane-profile", daemon=True).start()


class LaneController(QObject):
    _profile_ready = Signal(object)

    def __init__(self, settings: Settings, hud, static,
                 profile_loader: Callable[[str, str | None], tuple[str | None, tuple]],
                 jungler_view: Callable[[float], object], show_alert: Callable[[Alert], None],
                 play_sound: Callable[[Alert], None], run_async=_start_thread, dots=None):
        super().__init__()
        self._s = settings
        self._hud = hud
        self._static = static
        self._load_profile = profile_loader
        self._jungler_view = jungler_view
        self._show_alert = show_alert
        self._play_sound = play_sound
        self._run = run_async
        self._dots = dots
        self._profile_ready.connect(self._on_profile)
        self._reset_game()

    def _reset_game(self) -> None:
        self._session = None
        self._front = False
        self._anchor: tuple | None = None  # (tiles x, tiles y, tile px, client rect)
        self._profile_key: str | None = None
        self._main_position: str | None = None
        self._core: tuple[int, ...] = ()
        self._minions: list = []
        self._minions_at = -1e9
        self._push_shown: str | None = None
        self._push_seen = False
        self._push_pending: str | None = None
        self._push_since = 0.0
        self._me_pos: tuple[float, float] | None = None
        self._me_pos_at = 0.0   # game clock of that sighting
        self._enemy_seen: dict[str, float] = {}
        self._miss = MissTracker(min_unseen_s=self._s.miss_unseen_s)

    # ---- inputs ------------------------------------------------------------------------
    def on_raw(self, session, now: float, lol_in_front: bool, anchor: tuple | None) -> None:
        snap = session.snapshot
        if snap is None:
            if self._session is not None:
                self._reset_game()
            return
        self._session, self._front, self._anchor = session, lol_in_front, anchor
        me = snap.active_player
        profile_key = (me.champion_key, OPGG_POSITION.get(me.position.upper())) if me is not None else None
        if me is not None and profile_key != self._profile_key:
            self._profile_key = profile_key
            self._main_position, self._core = None, ()
            key = profile_key

            def work() -> None:
                try:
                    position, core = self._load_profile(*key)
                except Exception:  # noqa: BLE001 - no stats: lane HUD still works without item hints
                    position, core = None, ()
                self._profile_ready.emit((key, position, tuple(core)))

            self._run(work)

    def _on_profile(self, payload) -> None:
        key, position, core = payload
        if key == self._profile_key:
            self._main_position, self._core = position, core

    def on_minions(self, t: float, dots: list) -> None:
        self._minions = list(dots)
        self._minions_at = t

    def on_sightings(self, t: float, sightings: list) -> None:
        if self._session is None or self._session.snapshot is None or not self._front:
            return  # frames taken while another app is in front show that app, not the minimap
        clock = self._session.game_clock(t)
        snap = self._session.snapshot
        me = snap.active_player
        if clock is None or me is None:
            return
        my_team = me.team
        for s in sightings:
            if s.team != my_team and s.champion_key:
                self._enemy_seen[s.champion_key] = clock
            elif s.team == my_team and s.champion_key == me.champion_key:
                self._me_pos, self._me_pos_at = s.map_xy, clock
        enemy_laners = {p.champion_key: label for p in snap.players
                        if p.team and p.team != my_team and (label := POSITION_LABEL.get(p.position.upper()))}
        ally_in_lane: dict[str, bool] = {}
        for s in sightings:
            if s.team == my_team and s.champion_key and (lane := lane_of(s.map_xy)):
                ally_in_lane[lane] = True
        dead = {p.champion_key for p in snap.players if p.team != my_team and p.is_dead}
        self._miss.set_min_unseen(self._s.miss_unseen_s)
        enemy_team = next((p.team for p in snap.players if p.team and p.team != my_team), None)
        missing = self._miss.update(clock, sightings, enemy_laners, ally_in_lane, dead, enemy_team)  # always current
        if not self._s.miss_alerts_enabled:
            return
        for label in missing:
            alert = Alert(f"{label} MISSING", "big")
            self._show_alert(alert)
            self._play_sound(alert)

    def miss_marks(self, now: float) -> list[tuple[float, float]]:
        """Map spots where a missing enemy laner was last seen (for the "?" marks on the minimap)."""
        session = self._session
        if not self._s.miss_alerts_enabled or session is None or session.state != "active" or not self._front:
            return []
        snap, clock = session.snapshot, session.game_clock(now)
        me = snap.active_player if snap else None
        if clock is None or me is None:
            return []
        dead = {p.champion_key for p in snap.players if p.team != me.team and p.is_dead}
        return self._miss.marks(clock, dead)

    # ---- output ------------------------------------------------------------------------
    def tick(self, now: float) -> None:
        view = self._view(now)
        if view is not None and self._anchor is not None:
            x, y, px, client = self._anchor
            self._hud.place_above((x, y), px, client)
        self._hud.set_view(view)
        if self._dots is not None:
            dots = self._dot_view(now)
            if dots is None:
                self._dots.set_states(None)
                return
            x, y, px, client = self._anchor
            self._dots.place_beside((x, y), px, client, beside_tiles=self._s.objective_tiles_enabled)
            states, waves, gank, leads = dots
            self._dots.set_states(states, waves=waves, gank=gank, leads=leads)

    def _dot_view(self, now: float):
        """(one status per enemy role, where each lane's waves meet, lanes worth ganking, each role's lead) or None.

        Statuses and waves are for every player; gank calls only when I am the jungler."""
        states = self._dot_states(now)
        if states is None:
            return None
        me = self._session.snapshot.active_player
        minions = self._minions if now - self._minions_at <= MINIONS_FRESH_S else []
        reads = {lane: wave_read(minions, lane, me.team) for lane in WAVE_ROLES}
        status = dict(states)
        i_jungle = me.has_smite or me.position.upper() == "JUNGLE" or self._main_position == "JUNGLE"
        # a support never seen (or without a role in this game) does not block a bot gank; the lane's own laner must
        # be accounted for
        gank = frozenset(lane for lane, read in reads.items()
                         if i_jungle and gank_ready(read, [status[r] for r in LANE_DOT_ROLES[lane]
                                                          if status[r] != "none" or r == lane]))
        leads = lane_leads(self._session.snapshot, self._static)
        return states, {lane: (read.pos if read else None) for lane, read in reads.items()}, gank, leads

    def _dot_states(self, now: float) -> tuple[tuple[str, str], ...] | None:
        """One status per enemy role, for every player (laners and junglers alike)."""
        session = self._session
        if (not self._s.lane_dots_enabled or session is None or session.state != "active" or not self._front
                or self._anchor is None):
            return None
        snap = session.snapshot
        clock = session.game_clock(now)
        me = snap.active_player if snap else None
        if snap is None or clock is None or me is None:
            return None
        enemies = {p.position.upper(): p for p in snap.players if p.team and p.team != me.team and p.position}
        states = []
        for role in DOT_ROLES:
            if role == "JNG":
                states.append((role, jungler_dot(self._jungler_view(clock), self._s.miss_unseen_s)))
                continue
            p = enemies.get(DOT_POSITION[role])
            states.append((role, "none" if p is None else self._miss.status(p.champion_key, clock, p.is_dead)))
        return tuple(states)

    def _view(self, now: float) -> LaneView | JungleView | None:
        session = self._session
        if not self._s.lane_hud_enabled or session is None or session.state != "active" or not self._front:
            return None
        snap = session.snapshot
        clock = session.game_clock(now)
        me = snap.active_player if snap else None
        if snap is None or clock is None or me is None:
            return None
        lane = my_lane(snap, lambda key: self._main_position)
        if lane is None:
            return self._jungle_view(snap, me, clock)
        now_snap = replace(snap, game_time=clock)
        eta, cannon = wave_timer(now_snap, lane, self._s)
        laners = [p.champion_key for p in snap.players
                  if p.team != me.team and lane_of_position(p.position) == lane]
        seen = [clock - self._enemy_seen[k] for k in laners if k in self._enemy_seen]
        laner_seen_ago = min(seen) if seen else None
        jungler = self._jungler_view(clock)
        minions = self._minions if now - self._minions_at <= MINIONS_FRESH_S else []
        push = self._steady_push(push_read(minions, lane, me.team, laner_seen_ago, jungler), now)
        in_base = self._me_pos is not None and clock - self._me_pos_at <= ME_POS_FRESH_S and math.hypot(
            self._me_pos[0] - FOUNTAIN[me.team][0], self._me_pos[1] - FOUNTAIN[me.team][1]) <= BASE_RADIUS
        advice = None
        if not me.is_dead and clock >= ADVICE_FROM_S:
            buy = next_purchase(self._core, me.item_ids, snap.current_gold, self._static) if self._core else None
            jungler_missing = jungler is not None and getattr(jungler, "status", "never") in ("unknown", "never")
            advice = back_advice(snap.hp_frac, snap.mana_frac, lane, buy, push, eta, self._s, jungler_missing,
                                 self._static.item_name)
            if advice is not None and advice[0] == "BACK" and in_base:
                advice = None  # already home
        return LaneView(lane, eta, cannon, push, advice)

    def _jungle_view(self, snap, me, clock: float) -> JungleView | None:
        """The jungler's call (see lane/jungle.py); nothing for other roles or while I am dead."""
        i_jungle = me.has_smite or me.position.upper() == "JUNGLE" or self._main_position == "JUNGLE"
        if not i_jungle or not self._s.jungle_calls_enabled or me.is_dead:
            return None
        jv = self._jungler_view(clock)
        key = getattr(jv, "champion_key", "")
        them = next((p for p in snap.players if p.team and p.team != me.team and p.champion_key == key), None)
        return jungle_call(jv, me.team, clock, them.respawn_timer if them is not None and them.is_dead else 0.0)

    def _steady_push(self, read: str | None, now: float) -> str | None:
        """A push read must hold for PUSH_HOLD_S before the HUD changes (no flicker at the clash line)."""
        if not self._push_seen:
            self._push_seen, self._push_shown = True, read
        elif read == self._push_shown:
            self._push_pending = None
        elif read != self._push_pending:
            self._push_pending, self._push_since = read, now
        elif now - self._push_since >= PUSH_HOLD_S:
            self._push_shown, self._push_pending = read, None
        return self._push_shown
