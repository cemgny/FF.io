"""Dragon spawn timer and the alerts it raises (spec §7.8)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .config import Settings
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

        marks = set(self._s.dragon_thresholds) | set(range(1, self._s.dragon_countdown_from + 1)) | {0}
        crossed = [m for m in marks if prev > m >= remaining]
        if not crossed:
            return []
        mark = min(crossed)
        prefix = "ELDER" if state.is_elder else "DRAGON"
        if mark == 0:
            return [Alert(f"{prefix} SPAWNED", "big")]
        if mark in self._s.dragon_thresholds:
            return [Alert(f"{prefix} IN {mark}s", "big")]
        return [Alert(f"{prefix} {mark}", "countdown")]
