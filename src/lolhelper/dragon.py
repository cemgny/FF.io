"""Dragon spawn timer and the alerts it raises (spec §7.8)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .config import Settings
from .modes import SWIFTPLAY, is_swiftplay
from .snapshot import GameSnapshot

SOUL_KILLS = 4


@dataclass(frozen=True)
class DragonState:
    next_spawn: float
    is_elder: bool


@dataclass(frozen=True)
class Alert:
    text: str
    kind: str  # "big" | "countdown"


def compute_dragon_state(snap: GameSnapshot, s: Settings) -> DragonState | None:
    """Next spawn time, or None when we cannot tell whether a soul was taken (stay silent)."""
    if is_swiftplay(snap):
        return _swiftplay_state(snap)
    kills = sorted((e for e in snap.events if e.name == "DragonKill"), key=lambda e: e.time)
    if not kills:
        return DragonState(next_spawn=s.first_dragon_spawn_s, is_elder=False)

    per_team: Counter[str] = Counter()
    unknown = 0
    elder_seen = False
    for kill in kills:
        if str(kill.data.get("DragonType", "")) == "Elder":
            elder_seen = True  # an Elder only spawns after a soul, so Elder it stays
            continue
        team = snap.team_of(str(kill.data.get("KillerName", "")))
        if team:
            per_team[team] += 1
        else:
            unknown += 1

    last = kills[-1]
    best = max(per_team.values(), default=0)
    if elder_seen or best >= SOUL_KILLS:
        return DragonState(next_spawn=last.time + s.elder_respawn_s, is_elder=True)
    if best + unknown >= SOUL_KILLS:
        return None
    return DragonState(next_spawn=last.time + s.dragon_respawn_s, is_elder=False)


def _swiftplay_state(snap: GameSnapshot) -> DragonState:
    """Two elemental dragons, then Elder at 15:00 and 6 minutes after each Elder kill; a dragon still in the pit
    (or one that would respawn after 15:00) makes way for Elder."""
    t = SWIFTPLAY
    kills = sorted((e for e in snap.events if e.name == "DragonKill"), key=lambda e: e.time)
    elders = [k for k in kills if str(k.data.get("DragonType", "")) == "Elder"]
    if elders:
        return DragonState(next_spawn=elders[-1].time + t.elder_respawn_s, is_elder=True)
    elementals = [k for k in kills if k not in elders]
    if len(elementals) >= t.elemental_dragons:
        return DragonState(next_spawn=t.elder_spawn_s, is_elder=True)
    nxt = elementals[-1].time + t.dragon_respawn_s if elementals else t.first_dragon_s
    if nxt >= t.elder_spawn_s or snap.game_time >= t.elder_spawn_s:
        return DragonState(next_spawn=t.elder_spawn_s, is_elder=True)
    return DragonState(next_spawn=nxt, is_elder=False)


class DragonAlerts:
    """Turns successive snapshots into at most one alert per update.

    A mark (threshold, countdown second or spawn) fires when the remaining time
    crosses it between two updates. The first update after construction, reset()
    or a new kill only records where we are, so stale alerts never burst out.
    """

    def __init__(self, s: Settings):
        self._s = s
        self.reset()

    def reset(self) -> None:
        self._prev_remaining: float | None = None
        self._next_spawn: float | None = None

    def update(self, snap: GameSnapshot) -> list[Alert]:
        state = compute_dragon_state(snap, self._s)
        if state is None:
            self.reset()
            return []
        remaining = state.next_spawn - snap.game_time
        prev = self._prev_remaining
        rebase = prev is None or self._next_spawn != state.next_spawn
        self._prev_remaining = remaining
        self._next_spawn = state.next_spawn
        if rebase:
            return []

        # No "spawned" alert: the game announces the spawn itself.
        marks = set(self._s.dragon_thresholds) | set(range(1, self._s.dragon_countdown_from + 1))
        crossed = [m for m in marks if prev > m >= remaining]
        if not crossed:
            return []
        mark = min(crossed)
        prefix = "ELDER" if state.is_elder else "DRAGON"
        if mark in self._s.dragon_thresholds:
            return [Alert(f"{prefix} IN {mark}s", "big")]
        return [Alert(f"{prefix} {mark}", "countdown")]
