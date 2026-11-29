"""Builders for test snapshots. ORDER players are A1..A5, CHAOS players B1..B5."""

from __future__ import annotations

from lolhelper.snapshot import Event, GameSnapshot, Player, parse_snapshot

ORDER = [f"A{i}" for i in range(1, 6)]
CHAOS = [f"B{i}" for i in range(1, 6)]


def _kill_event(i: int, kill: tuple) -> dict:
    time, killer, *rest = kill
    return {
        "EventID": i,
        "EventName": "DragonKill",
        "EventTime": float(time),
        "DragonType": rest[0] if rest else "Fire",
        "Stolen": "False",
        "KillerName": killer,
        "Assisters": [],
    }


def raw(game_time: float, kills=(), mode: str = "CLASSIC", map_number: int = 11, extra_events=()) -> dict:
    players = []
    for team, names in (("ORDER", ORDER), ("CHAOS", CHAOS)):
        for name in names:
            players.append(
                {
                    "championName": f"Champ{name}",
                    "riotId": f"{name}#TST",
                    "riotIdGameName": name,
                    "summonerName": f"{name}#TST",
                    "team": team,
                    "position": "",
                    "level": 1,
                    "isDead": False,
                    "respawnTimer": 0.0,
                    "items": [],
                    "summonerSpells": {},
                }
            )
    events = [{"EventID": 0, "EventName": "GameStart", "EventTime": 0.0}]
    events += [_kill_event(i + 1, k) for i, k in enumerate(kills)]
    events += [dict(e, EventID=100 + i) for i, e in enumerate(extra_events)]
    return {
        "activePlayer": {"riotId": "A1#TST", "currentGold": 500.0},
        "allPlayers": players,
        "events": {"Events": events},
        "gameData": {"gameMode": mode, "gameTime": float(game_time), "mapNumber": map_number},
    }


def snap(game_time: float, kills=(), mode: str = "CLASSIC", map_number: int = 11, extra_events=()) -> GameSnapshot:
    s = parse_snapshot(raw(game_time, kills, mode, map_number, extra_events))
    assert s is not None
    return s


__all__ = ["Event", "GameSnapshot", "Player", "raw", "snap"]
