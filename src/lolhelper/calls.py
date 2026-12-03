"""Two kinds of in-game calls, both read from the game's own player list and our objective timers:

- an objective is there for the taking ("5v3 · 24s · TAKE BARON", "DRAGON FREE · JUNGLER TOP");
- an enemy just got stronger ("ZED HIT 6", "DRAVEN: BLOODTHIRSTER").

Nothing here knows more than the scoreboard and the minimap show: who is dead and for how long, each enemy's
level and items, and where the enemy jungler was last seen.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace

from .dragon import Alert
from .lane.jungle import FRESH_S, map_side
from .objectives import objective_tiles

NAMES = {"dragon": "DRAGON", "elder": "ELDER", "grubs": "VOIDGRUBS", "herald": "HERALD", "baron": "BARON"}
PIT_SIDE = {"dragon": "BOT", "elder": "BOT", "grubs": "TOP", "herald": "TOP", "baron": "TOP"}
BIG = ("baron", "elder")        # these take longer to kill
MIN_WINDOW_S = {True: 20.0, False: 10.0}   # enemies must stay dead this long (big objective / the rest)
MIN_EDGE = 2                    # this many more of us alive than of them
SOON_S = 30.0                   # "spawning soon" for the jungler-away call
MIN_JUNGLER_DEAD_S = 15.0
REPEAT_S = 60.0                 # the same call is not repeated sooner than this


def numbers_call(snap, my_team: str, states) -> str | None:
    """"5v3 · 24s · TAKE BARON": enough enemies are dead, for long enough, while an objective is (about to be) up."""
    ours = [p for p in snap.players if p.team == my_team]
    theirs = [p for p in snap.players if p.team and p.team != my_team]
    if not ours or not theirs:
        return None
    alive_us = sum(1 for p in ours if not p.is_dead)
    dead_them = [p for p in theirs if p.is_dead]
    alive_them = len(theirs) - len(dead_them)
    if alive_us - alive_them < MIN_EDGE or not dead_them:
        return None
    window = min(p.respawn_timer for p in dead_them)    # until the first of them is back
    best = None
    for st in states:
        ready = st.status == "up" or (st.status == "cooldown" and st.remaining + MIN_WINDOW_S[False] <= window)
        if ready and window >= MIN_WINDOW_S[st.kind in BIG] and (best is None or st.kind in BIG):
            best = st
    if best is None:
        return None
    return f"{alive_us}v{alive_them} · {int(window)}s · TAKE {NAMES[best.kind]}"


def jungler_away_call(states, jungler_view, jungler_respawn_s: float) -> tuple[str, str] | None:
    """(objective kind, "DRAGON FREE · JUNGLER TOP"): their jungler is dead or was just seen on the other side of the
    map while the objective is up or about to spawn."""
    status = getattr(jungler_view, "status", "never")
    for st in states:
        if st.status == "up":
            head = f"{NAMES[st.kind]} FREE"
        elif st.status == "cooldown" and st.remaining <= SOON_S:
            head = f"{NAMES[st.kind]} IN {int(st.remaining)}s"
        else:
            continue
        if status == "dead" and jungler_respawn_s >= MIN_JUNGLER_DEAD_S + (st.remaining if st.status == "cooldown" else 0):
            return st.kind, f"{head} · JUNGLER DEAD {int(jungler_respawn_s)}s"
        if status in ("seen", "visible") and jungler_view.pos is not None and jungler_view.seconds_ago <= FRESH_S:
            side = map_side(jungler_view.pos)
            if side != "MID" and side != PIT_SIDE[st.kind]:
                return st.kind, f"{head} · JUNGLER {side}"
    return None


class ObjectiveCalls:
    """Raises a call the moment it becomes true, and not again for a while."""

    def __init__(self, settings, show_alert: Callable[[Alert], None], play_sound: Callable[[Alert], None] = lambda a: None):
        self._s, self._show, self._sound = settings, show_alert, play_sound
        self._last: dict[str, float] = {}     # call key -> game time it was last raised
        self._active: set[str] = set()        # calls that were true on the last tick

    def reset(self) -> None:
        self._last, self._active = {}, set()

    def tick(self, session, now: float, lol_in_front: bool, jungler_view) -> str | None:
        snap = session.snapshot if session is not None else None
        if session is None or session.state != "active" or snap is None:
            self.reset()
            return None
        clock = session.game_clock(now)
        me = snap.active_player
        if not self._s.objective_calls_enabled or not lol_in_front or clock is None or me is None or me.is_dead:
            return None
        states = objective_tiles(replace(snap, game_time=clock), self._s)
        found: dict[str, str] = {}
        text = numbers_call(snap, me.team, states)
        if text:
            found["numbers"] = text
        jungler = snap.jungler_of("CHAOS" if me.team == "ORDER" else "ORDER")
        respawn = jungler.respawn_timer if jungler is not None and jungler.is_dead else 0.0
        view = jungler_view if jungler is None or not jungler.is_dead else _Dead()
        away = jungler_away_call(states, view, respawn)
        if away and "numbers" not in found:     # the bigger call says it all
            found[f"away:{away[0]}"] = away[1]
        raised = None
        for key, text in found.items():
            fresh = key not in self._active and clock - self._last.get(key, -1e9) >= REPEAT_S
            if fresh and raised is None:
                self._last[key] = clock
                raised = text
                alert = Alert(text, "big")
                self._show(alert)
                self._sound(alert)
        self._active = set(found)
        return raised


class _Dead:
    status, pos, seconds_ago = "dead", None, 0.0


# ---- power spikes ---------------------------------------------------------------------------------------
SPIKE_LEVELS = (6, 11, 16)
BIG_ITEM_GOLD = 2000        # completed items from here up (boots and components cost less)
ITEMS_PER_ENEMY = 3         # the first three completed items are the spikes worth a line
SPIKE_GAP_S = 2.8           # one line at a time


@dataclass(frozen=True)
class Spike:
    champion_key: str
    champion: str             # display name
    text: str                 # "Level 6" / "Bloodthirster"
    item_id: int | None = None

    @property
    def line(self) -> str:
        """The one-line form: "ZED HIT 6", "DRAVEN: BLOODTHIRSTER"."""
        name = self.champion.upper()
        return f"{name}: {self.text.upper()}" if self.item_id else f"{name} HIT {self.text.split()[-1]}"


def spike_lines(before: dict, players, static) -> tuple[list[str], dict]:
    found, after = spikes(before, players, static)
    return [s.line for s in found], after


def spikes(before: dict, players, static) -> tuple[list[Spike], dict]:
    """(spikes to announce, the new baseline). `before` maps champion key -> (level, big items owned)."""
    lines: list[Spike] = []
    after: dict = {}
    for p in players:
        big = frozenset(i for i in p.item_ids if static.item_cost(i) >= BIG_ITEM_GOLD and static.item_components(i))
        after[p.champion_key] = (p.level, big)
        old = before.get(p.champion_key)
        if old is None:
            continue    # first look at this player: nothing to compare with
        for level in SPIKE_LEVELS:
            if old[0] < level <= p.level:
                lines.append(Spike(p.champion_key, p.champion, f"Level {level}"))
        if len(old[1]) < ITEMS_PER_ENEMY:
            for item in sorted(big - old[1])[:ITEMS_PER_ENEMY - len(old[1])]:
                lines.append(Spike(p.champion_key, p.champion, static.item_name(item), item))
    return lines, after


class PowerSpikes:
    """Watches the enemy team's levels and items; hands each spike once to `show` (the top-left feed)."""

    def __init__(self, settings, static, show: Callable[[Spike], None]):
        self._s, self._static, self._show = settings, static, show
        self._seen: dict = {}
        self._queue: deque[Spike] = deque()

    def tick(self, session, now: float, lol_in_front: bool) -> None:
        snap = session.snapshot if session is not None else None
        me = snap.active_player if snap is not None else None
        if session is None or session.state != "active" or me is None:
            self._seen, self._queue = {}, deque()
            return
        enemies = [p for p in snap.players if p.team and p.team != me.team and p.champion_key]
        lines, self._seen = spikes(self._seen, enemies, self._static)
        if not self._s.power_spike_alerts_enabled:
            self._queue.clear()
            return
        self._queue.extend(lines)
        while self._queue and lol_in_front:     # news from while the game was in the background waits for it
            self._show(self._queue.popleft())
