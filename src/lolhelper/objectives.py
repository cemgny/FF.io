"""Objective timeline for the two cooldown tiles: Dragon/Elder, and Voidgrubs → Rift Herald → Baron.

Timings are Season 16 (patch 26.x) defaults and live in Settings. Only DragonKill, HeraldKill and
BaronKill are known event names; any event mentioning "Horde"/"Grub" counts as a grub kill, otherwise
the clock decides (grubs leave at 14:45 on their own).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .config import Settings
from .dragon import compute_dragon_state
from .modes import SWIFTPLAY, is_swiftplay
from .snapshot import GameSnapshot

GRUBS_PER_CAMP = 3


@dataclass(frozen=True)
class ObjectiveState:
    kind: str     # "dragon" | "elder" | "grubs" | "herald" | "baron"
    status: str   # "cooldown" | "up" | "unknown"
    remaining: float
    total: float
    element: str = ""


def format_remaining(seconds: float) -> str:
    s = max(0, math.ceil(seconds))
    return f"{s // 60}:{s % 60:02d}" if s >= 60 else str(s)


def _timer(kind: str, now: float, spawn: float, since: float) -> ObjectiveState:
    remaining = spawn - now
    if remaining <= 0:
        return ObjectiveState(kind, "up", 0.0, 0.0)
    return ObjectiveState(kind, "cooldown", remaining, max(1.0, spawn - since))


def _dragon_tile(snap: GameSnapshot, s: Settings) -> ObjectiveState:
    state = compute_dragon_state(snap, s)
    if state is None:
        return ObjectiveState("dragon", "unknown", 0.0, 0.0)
    kind = "elder" if state.is_elder else "dragon"
    kills = [e for e in snap.events if e.name == "DragonKill"]
    since = max((e.time for e in kills), default=0.0)
    return _timer(kind, snap.game_time, state.next_spawn, since)


def _event_times(snap: GameSnapshot, *needles: str) -> list[float]:
    return sorted(e.time for e in snap.events if any(n in e.name for n in needles))


def _second_tile(snap: GameSnapshot, s: Settings) -> ObjectiveState:
    now = snap.game_time
    if is_swiftplay(snap):   # no Voidgrubs, no Rift Herald: Baron from the start
        baron_kills = _event_times(snap, "BaronKill")
        if baron_kills:
            return _timer("baron", now, baron_kills[-1] + SWIFTPLAY.baron_respawn_s, baron_kills[-1])
        return _timer("baron", now, SWIFTPLAY.baron_spawn_s, 0.0)
    grub_kills = _event_times(snap, "Horde", "Grub")
    grubs_end = grub_kills[GRUBS_PER_CAMP - 1] if len(grub_kills) >= GRUBS_PER_CAMP else s.grubs_leave_s
    if now < grubs_end:
        return _timer("grubs", now, s.grubs_spawn_s, 0.0)

    herald_kills = _event_times(snap, "HeraldKill")
    herald_end = herald_kills[0] if herald_kills else s.herald_leave_s
    if now < herald_end:
        return _timer("herald", now, s.herald_spawn_s, grubs_end)

    baron_kills = _event_times(snap, "BaronKill")
    if baron_kills:
        last = baron_kills[-1]
        return _timer("baron", now, last + s.baron_respawn_s, last)
    return _timer("baron", now, s.baron_spawn_s, herald_end)


def objective_tiles(snap: GameSnapshot, s: Settings) -> tuple[ObjectiveState, ObjectiveState]:
    return _dragon_tile(snap, s), _second_tile(snap, s)
