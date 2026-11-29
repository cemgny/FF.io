"""Champion-select session (from the LCU) -> what the panel should show."""

from __future__ import annotations

from dataclasses import dataclass

from .stats import POSITIONS, Build, Counter

ENEMY_LANER_MIN_ROLE_RATE = 0.2
DEFAULT_POSITION = "MID"


@dataclass(frozen=True)
class ChampSelectState:
    my_champion: int
    my_position: str
    my_spells: tuple[int, int]
    summoner_id: int
    enemy_champions: tuple[int, ...]
    unavailable: tuple[int, ...] = ()  # banned or already locked by someone else


@dataclass(frozen=True)
class ChampSelectView:
    position: str
    enemy_laner: int | None
    counters: tuple[Counter, ...]
    build: Build | None


def parse_session(raw: dict | None) -> ChampSelectState | None:
    if not isinstance(raw, dict):
        return None
    try:
        me = next(p for p in raw["myTeam"] if p["cellId"] == raw["localPlayerCellId"])
        enemies = tuple(int(p["championId"]) for p in raw.get("theirTeam") or [] if int(p.get("championId") or 0) > 0)
        champion = int(me.get("championId") or 0) or int(me.get("championPickIntent") or 0)
        bans = raw.get("bans") or {}
        taken = {int(b) for b in (bans.get("myTeamBans") or []) + (bans.get("theirTeamBans") or []) if b}
        taken |= {int(p.get("championId") or 0) for p in (raw.get("myTeam") or []) + (raw.get("theirTeam") or [])
                  if p is not me}
        for turn in raw.get("actions") or []:
            for action in turn if isinstance(turn, list) else []:
                if isinstance(action, dict) and action.get("type") == "ban" and action.get("completed"):
                    taken.add(int(action.get("championId") or 0))
        taken.discard(0)
        return ChampSelectState(
            my_champion=champion,
            my_position=str(me.get("assignedPosition") or ""),
            my_spells=(int(me.get("spell1Id") or 0), int(me.get("spell2Id") or 0)),
            summoner_id=int(me.get("summonerId") or 0),
            enemy_champions=enemies,
            unavailable=tuple(sorted(taken)),
        )
    except (KeyError, TypeError, ValueError, StopIteration):
        return None


def build_view(state: ChampSelectState, stats) -> ChampSelectView:
    position = POSITIONS.get(state.my_position.lower(), "")
    if not position:
        position = (stats.main_position(state.my_champion) if state.my_champion else None) or DEFAULT_POSITION

    rated = [(stats.role_rate(e, position), e) for e in state.enemy_champions]
    best = max(rated, default=(0.0, None))
    enemy_laner = best[1] if best[0] >= ENEMY_LANER_MIN_ROLE_RATE else None

    counters: tuple = ()
    if enemy_laner:
        pool = stats.counters_against(enemy_laner, position, limit=15)
        counters = tuple(c for c in pool if c.champion_id not in state.unavailable)[:5]
    build = stats.build(state.my_champion, position) if state.my_champion else None
    return ChampSelectView(position, enemy_laner, counters, build)
