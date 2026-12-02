"""Lane logic: which lane is mine, when the next wave arrives, push read, back advice, MISS detection.

All pure functions/classes over the game snapshot and minimap sightings; nothing here draws or plays.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from ..config import Settings
from ..minimap.detect import Sighting
from ..minimap.tracker import JunglerView
from ..modes import SWIFTPLAY, is_swiftplay
from ..snapshot import GameSnapshot
from .geometry import lane_of, lane_progress
from .minions import MinionDot

FIRST_WAVE_S = 30.0                                     # fallback when MinionsSpawning is not seen
WAVE_TRAVEL_S = {"TOP": 36.0, "MID": 26.0, "BOT": 36.0}  # spawn -> lane middle
WALK_S = {"TOP": 30.0, "MID": 22.0, "BOT": 30.0}         # fountain -> lane middle
POSITION_LANE = {"TOP": "TOP", "MIDDLE": "MID", "BOTTOM": "BOT", "UTILITY": "BOT", "JUNGLE": None}
ROLE_LANE = {"TOP": "TOP", "MID": "MID", "ADC": "BOT", "SUPPORT": "BOT", "JUNGLE": None}
LOW_HP, LOW_MANA = 0.35, 0.20
LANER_FRESH_S = 3.0
PUSH_FRONT = 0.6          # our wave front past this share of the lane = pushing
AHEAD_SLACK = 0.03
WORTHWHILE_GOLD = 700     # a recall for less than this is not worth it
WAVE_GRACE_S = 15.0       # a wave can still be farmed this long after it reaches the lane middle
JUNGLE_SLACK = 1500.0
GANK_FRONT = 0.4          # enemy wave front this deep in our half: their laner stands far from his tower


def my_lane(snap: GameSnapshot, main_position: Callable[[str], str | None] | None) -> str | None:
    me = snap.active_player
    if me is None:
        return None
    pos = me.position.upper()
    if pos in POSITION_LANE:
        return POSITION_LANE[pos]
    if main_position is None:
        return None
    return ROLE_LANE.get(main_position(me.champion_key) or "")


def lane_of_position(position: str) -> str | None:
    return POSITION_LANE.get(position.upper())


def wave_timer(snap: GameSnapshot, lane: str, s: Settings) -> tuple[float, bool]:
    """(seconds until the next wave reaches the middle of `lane`, is it a cannon wave)."""
    spawn0 = next((e.time for e in snap.events if e.name == "MinionsSpawning"), FIRST_WAVE_S)
    travel, interval, now = WAVE_TRAVEL_S[lane], s.wave_interval_s, snap.game_time
    if is_swiftplay(snap):   # every 25 s from 12:00; a cannon in every wave from the third on
        spawn, n = spawn0, 1
        while spawn + travel <= now:
            spawn += SWIFTPLAY.fast_wave_interval_s if spawn >= SWIFTPLAY.fast_waves_from_s - 1.0 else interval
            n += 1
        return spawn + travel - now, n >= SWIFTPLAY.cannon_from_wave
    first_arrival = spawn0 + travel
    k = 0 if now < first_arrival else math.floor((now - first_arrival) / interval) + 1
    spawn = spawn0 + k * interval
    n = k + 1
    cannon = True if spawn >= 1500 else (n % 2 == 0 if spawn >= 900 else n % 3 == 0)
    return spawn + travel - now, cannon


def _jungler_far(jv: JunglerView | None, point: tuple[float, float]) -> bool:
    if jv is None:
        return False
    if jv.status == "dead":
        return True
    if jv.status in ("seen", "visible") and jv.pos is not None:
        return math.hypot(jv.pos[0] - point[0], jv.pos[1] - point[1]) > jv.reach + JUNGLE_SLACK
    return False


def push_read(minions: list[MinionDot], lane: str, my_team: str, enemy_laner_seen_ago: float | None,
              jungler: JunglerView | None) -> str | None:
    """'SAFE' / 'RISKY' / 'UNKNOWN' (our wave is pushing), 'INCOMING' (theirs pushes into us), 'EVEN', or None.

    Pushing = our wave front is past PUSH_FRONT with no enemy wave ahead of it (or ours clearly bigger);
    two waves meeting near the middle is not a push. With the enemy jungler's whereabouts unknown the
    read is UNKNOWN, not RISKY (spec: say "unknown" when the jungler is unknown)."""
    ours, theirs = [], []
    for dot in minions:
        lp = lane_progress(lane, dot.xy, my_team)
        if lp is not None:
            (ours if dot.team == my_team else theirs).append((lp[0], dot.xy))
    if not ours and not theirs:
        return None
    if ours:
        front, point = max(ours)
        ahead = [p for p, _ in theirs if p >= front - AHEAD_SLACK]
        if front >= PUSH_FRONT and (not ahead or len(ours) >= 2 * len(theirs)):
            if jungler is None or jungler.status in ("unknown", "never"):
                return "UNKNOWN"
            fresh = enemy_laner_seen_ago is not None and enemy_laner_seen_ago <= LANER_FRESH_S
            return "SAFE" if fresh and _jungler_far(jungler, point) else "RISKY"
    if theirs and min(theirs)[0] <= 0.4:
        return "INCOMING"
    return "EVEN"


def back_advice(hp_frac: float, mana_frac: float | None, lane: str, next_buy: tuple[int, int] | None,
                push: str | None, wave_eta: float, s: Settings, jungler_missing: bool,
                item_name: Callable[[int], str]) -> tuple[str, str] | None:
    """Spec §7.6: BACK only when reasons combine — a worthwhile buy plus low HP/mana or a pushed wave,
    or low HP while the enemy jungler is unaccounted for. A buy on its own is a quiet ITEM hint."""
    reason = ""
    if hp_frac < LOW_HP:
        reason = "Low HP"
    elif mana_frac is not None and mana_frac < LOW_MANA:
        reason = "Low mana"
    if reason and jungler_missing:
        reason += ", jungler missing"
    buy = f"{next_buy[1]}g · {item_name(next_buy[0])}" if next_buy else ""
    worthwhile = next_buy is not None and next_buy[1] >= WORTHWHILE_GOLD
    pushed = push in ("SAFE", "RISKY", "UNKNOWN")
    if (worthwhile and (reason or pushed)) or (reason and jungler_missing):
        need = s.recall_s + WALK_S.get(lane, 30.0)
        missed = max(0, math.ceil((need - WAVE_GRACE_S - wave_eta) / s.wave_interval_s))
        timing = "catch the next wave" if missed == 0 else f"miss {missed} wave" + ("s" if missed > 1 else "")
        return "BACK", " · ".join(p for p in (reason, buy if worthwhile else "", timing) if p)
    if next_buy:
        return "ITEM", buy
    return None


LABEL_LANE = {"TOP": "TOP", "MID": "MID", "BOT": "BOT", "SUP": "BOT"}
COVER_RADIUS = 1900.0   # ~1.5 icon diameters: another icon here may be hiding the laner
COVER_MAX_S = 6.0       # one of our own icons there hides the laner only this long after it was really seen:
                        # an ally trading in lane stands this close all the time and would silence every MISS
VANISH_WINDOW_S = 2.0   # an ally must still be in the lane this soon after the laner disappears
FRAME_GAP_S = 2.0       # no frames for longer than this (alt-tab, tracking off): pause the clock


MARK_MAX_S = 45.0   # an older last-seen spot says nothing about where they are now


class MissTracker:
    """An enemy laner seen in their lane, then unseen for a while, with an ally there to see it happen.

    Silent when unsure: a laner possibly hidden under another icon is not missing, nor is one whose lane
    lost our vision at the same moment (our laner recalled or died), and gaps in the frames do not count.
    """

    def __init__(self, min_unseen_s: float = 10.0, earliest_s: float = 90.0):
        self._min = min_unseen_s
        self._earliest = earliest_s
        self._last_seen: dict[str, float] = {}
        self._real_seen: dict[str, float] = {}   # really seen, not just "maybe under an icon"
        self._last_pos: dict[str, tuple[float, float]] = {}
        self._in_lane: dict[str, bool] = {}
        self._last_in_lane: dict[str, float] = {}  # last time seen (or covered) inside their own lane
        self._watched: dict[str, bool] = {}
        self._alerted: set[str] = set()
        self._last_update: float | None = None

    def set_min_unseen(self, seconds: float) -> None:
        """The MISS time can change during a game (gear panel): it applies from the next frame on."""
        self._min = seconds

    def update(self, game_time: float, sightings: list[Sighting], enemy_laners: dict[str, str],
               ally_in_lane: dict[str, bool], dead: set[str], enemy_team: str | None = None) -> list[str]:
        """`enemy_team` (when known) keeps an ally playing the same champion from counting as the enemy laner."""
        if self._last_update is not None and game_time - self._last_update > FRAME_GAP_S:
            gap = game_time - self._last_update
            self._last_seen = {k: v + gap for k, v in self._last_seen.items()}
            self._last_in_lane = {k: v + gap for k, v in self._last_in_lane.items()}
            self._real_seen = {k: v + gap for k, v in self._real_seen.items()}
        self._last_update = game_time
        seen = {s.champion_key: s for s in sightings
                if s.champion_key in enemy_laners and (enemy_team is None or s.team == enemy_team)}
        missing: list[str] = []
        for key, label in enemy_laners.items():
            lane = LABEL_LANE.get(label, label)
            if key in seen:
                self._last_seen[key] = self._real_seen[key] = game_time
                self._last_pos[key] = seen[key].map_xy
                self._in_lane[key] = lane_of(seen[key].map_xy) == lane
                if self._in_lane[key]:
                    self._last_in_lane[key] = game_time
                self._watched[key] = bool(ally_in_lane.get(lane))
                self._alerted.discard(key)
                continue
            if key in dead:
                self._last_seen[key] = game_time
                self._in_lane[key] = False
                continue
            last = self._last_seen.get(key)
            if last is None:
                continue
            pos = self._last_pos.get(key)
            near = [s for s in sightings
                    if pos is not None and math.hypot(s.map_xy[0] - pos[0], s.map_xy[1] - pos[1]) <= COVER_RADIUS]
            # An unrecognised or enemy icon there may be the laner itself. One of our own champions standing
            # close is just the lane being played: it hides the laner for a moment, not for minutes.
            maybe_them = any(not s.champion_key or enemy_team is None or s.team == enemy_team for s in near)
            if near and (maybe_them or game_time - self._real_seen.get(key, last) <= COVER_MAX_S):
                self._last_seen[key] = game_time  # possibly hidden under another icon right there
                if self._in_lane.get(key):
                    self._last_in_lane[key] = game_time
                continue
            if game_time - last <= VANISH_WINDOW_S and not ally_in_lane.get(lane):
                self._watched[key] = False  # our side lost vision of that lane at the same moment
            if (game_time < self._earliest or key in self._alerted or not self._in_lane.get(key)
                    or not self._watched.get(key)):
                continue
            if game_time - last >= self._min:
                self._alerted.add(key)
                if label not in missing:
                    missing.append(label)
        return missing

    def marks(self, game_time: float, dead: set[str], max_age_s: float = MARK_MAX_S) -> list[tuple[float, float]]:
        """Where each missing laner was last seen: the spots for a "?" on the minimap.

        A laner counts from the moment a MISS call would (unseen for the MISS time), until they show up again, die,
        or the spot is too old to mean anything. Nothing without fresh frames."""
        if self._last_update is None or game_time - self._last_update > FRAME_GAP_S:
            return []
        out = []
        for key, last in self._last_seen.items():
            pos = self._last_pos.get(key)
            if pos is None or key in dead:
                continue
            if self._min <= game_time - last <= max_age_s:
                out.append(pos)
        return out

    def status(self, key: str, game_time: float, dead: bool) -> str:
        """Status dot for one enemy laner: "dead", "ok" (in their lane within the window), "miss", or "none"
        (never seen, or no fresh minimap frames to judge by)."""
        if dead:
            return "dead"
        if self._last_update is None or game_time - self._last_update > FRAME_GAP_S:
            return "none"
        if key not in self._last_seen:
            return "none"
        last = self._last_in_lane.get(key)
        return "ok" if last is not None and game_time - last < self._min else "miss"


def jungler_dot(view: JunglerView | None, fresh_s: float) -> str:
    """Status dot for the enemy jungler: "ok" while visible or seen within fresh_s, else "miss"."""
    status = getattr(view, "status", None)
    if status in (None, "never"):
        return "none"
    if status == "dead":
        return "dead"
    if status == "visible" or (status == "seen" and view.seconds_ago < fresh_s):
        return "ok"
    return "miss"


@dataclass(frozen=True)
class WaveRead:
    pos: float           # where the waves meet along the lane: 0 = our end, 1 = theirs
    pushed_to_us: bool   # the enemy wave is deep in our half


def wave_read(minions: list[MinionDot], lane: str, my_team: str) -> WaveRead | None:
    """Where the minion waves of one lane are, from the minimap dots; None when the lane shows no minions."""
    ours, theirs = [], []
    for dot in minions:
        lp = lane_progress(lane, dot.xy, my_team)
        if lp is not None:
            (ours if dot.team == my_team else theirs).append(lp[0])
    if not ours and not theirs:
        return None
    if ours and theirs:
        pos = (max(ours) + min(theirs)) / 2
    else:
        pos = max(ours) if ours else min(theirs)
    return WaveRead(pos, bool(theirs) and min(theirs) <= GANK_FRONT)


def gank_ready(wave: WaveRead | None, statuses: list[str]) -> bool:
    """A lane worth ganking: their wave pushed into our half, and every enemy laner there is accounted for
    (seen in lane, or dead) with at least one alive. A missing laner may be coming for you: no call."""
    return (wave is not None and wave.pushed_to_us and bool(statuses)
            and all(s in ("ok", "dead") for s in statuses) and "ok" in statuses)


@dataclass(frozen=True)
class LaneLead:
    levels: float   # our side minus theirs (bot: the duo's average level)
    gold: int       # value of the items owned, our side minus theirs (the game shows the same on TAB)


LEAD_ROLES: dict[str, tuple[str, ...]] = {"TOP": ("TOP",), "JNG": ("JUNGLE",), "MID": ("MIDDLE",),
                                          "BOT": ("BOTTOM", "UTILITY")}


def _role(p) -> str:
    pos = p.position.upper()
    if pos in ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"):
        return pos
    return "JUNGLE" if p.has_smite else ""


def lane_leads(snap: GameSnapshot, static) -> dict[str, LaneLead]:
    """Per role, how our player(s) stand against theirs: level and item-gold difference. Roles the game did not
    assign (and no Smite tells the jungler) are left out."""
    me = snap.active_player
    if me is None:
        return {}
    out: dict[str, LaneLead] = {}
    for role, positions in LEAD_ROLES.items():
        ours = [p for p in snap.players if p.team == me.team and _role(p) in positions]
        theirs = [p for p in snap.players if p.team and p.team != me.team and _role(p) in positions]
        if not ours or len(ours) != len(theirs):
            continue
        levels = (sum(p.level for p in ours) - sum(p.level for p in theirs)) / len(ours)
        gold = sum(static.item_cost(i) for p in ours for i in p.item_ids) - \
            sum(static.item_cost(i) for p in theirs for i in p.item_ids)
        out[role] = LaneLead(round(levels, 2), int(gold))
    return out
