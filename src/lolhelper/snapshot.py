"""Immutable view of one Live Client Data API response."""

from __future__ import annotations

from dataclasses import dataclass

SUPPORTED_MODES = frozenset({"CLASSIC", "PRACTICETOOL", "SWIFTPLAY"})
SUMMONERS_RIFT = 11


@dataclass(frozen=True)
class Player:
    riot_id: str
    game_name: str
    summoner_name: str
    champion: str
    team: str
    position: str
    level: int
    is_dead: bool
    respawn_timer: float
    item_ids: tuple[int, ...]
    has_smite: bool
    champion_key: str = ""  # internal name, e.g. "MonkeyKing" for Wukong
    skin_id: int = 0
    kills: int = 0
    deaths: int = 0
    cs: int = 0

    def matches(self, name: str) -> bool:
        wanted = name.casefold()
        return any(n and n.casefold() == wanted for n in (self.riot_id, self.game_name, self.summoner_name))


@dataclass(frozen=True)
class Event:
    name: str
    time: float
    data: dict


@dataclass(frozen=True)
class GameSnapshot:
    game_time: float
    game_mode: str
    map_number: int
    active_name: str
    current_gold: float
    players: tuple[Player, ...]
    events: tuple[Event, ...]
    hp_frac: float = 1.0
    mana_frac: float | None = None  # None for energy / no-resource champions
    ability_levels: tuple[int, int, int, int] = (0, 0, 0, 0)   # my Q, W, E, R
    my_level: int = 0

    @property
    def active_player(self) -> Player | None:
        if not self.active_name:
            return None
        return next((p for p in self.players if p.matches(self.active_name)), None)

    @property
    def is_supported_mode(self) -> bool:
        return self.map_number == SUMMONERS_RIFT and self.game_mode in SUPPORTED_MODES

    def team_of(self, name: str) -> str | None:
        player = next((p for p in self.players if p.matches(name)), None)
        return player.team if player else None

    def enemies_of(self, team: str) -> tuple[Player, ...]:
        return tuple(p for p in self.players if p.team and p.team != team)

    def jungler_of(self, team: str) -> Player | None:
        return next((p for p in self.players if p.team == team and p.has_smite), None)


def _has_smite(spells: dict) -> bool:
    for spell in (spells or {}).values():
        if isinstance(spell, dict) and "SummonerSmite" in str(spell.get("rawDisplayName", "")):
            return True
    return False


def _champion_key(raw: dict) -> str:
    internal = str(raw.get("rawChampionName", "") or "")
    if internal:
        return internal.rsplit("_", 1)[-1]
    return "".join(ch for ch in str(raw.get("championName", "")) if ch.isalnum())


def _player(raw: dict) -> Player:
    position = str(raw.get("position", "") or "")
    return Player(
        riot_id=str(raw.get("riotId", "")),
        game_name=str(raw.get("riotIdGameName", "")),
        summoner_name=str(raw.get("summonerName", "")),
        champion=str(raw.get("championName", "")),
        team=str(raw.get("team", "")),
        position="" if position.upper() == "NONE" else position,
        level=int(raw.get("level", 0) or 0),
        is_dead=bool(raw.get("isDead", False)),
        respawn_timer=float(raw.get("respawnTimer", 0.0) or 0.0),
        item_ids=tuple(int(i["itemID"]) for i in raw.get("items", []) if isinstance(i, dict) and "itemID" in i),
        has_smite=_has_smite(raw.get("summonerSpells", {})),
        champion_key=_champion_key(raw),
        skin_id=int(raw.get("skinID", 0) or 0),
        kills=int((raw.get("scores") or {}).get("kills", 0) or 0),
        deaths=int((raw.get("scores") or {}).get("deaths", 0) or 0),
        cs=int((raw.get("scores") or {}).get("creepScore", 0) or 0),
    )


def _ability_levels(active: dict) -> tuple[int, int, int, int]:
    abilities = active.get("abilities") or {}
    return tuple(int((abilities.get(slot) or {}).get("abilityLevel", 0) or 0) for slot in "QWER")  # type: ignore[return-value]


def parse_snapshot(raw: dict) -> GameSnapshot | None:
    if not isinstance(raw, dict):
        return None
    game = raw.get("gameData")
    players = raw.get("allPlayers")
    if not isinstance(game, dict) or not players:
        return None
    active = raw.get("activePlayer") or {}
    stats = active.get("championStats") or {}
    max_hp = float(stats.get("maxHealth") or 0.0)
    max_res = float(stats.get("resourceMax") or 0.0)
    events = (raw.get("events") or {}).get("Events") or []
    return GameSnapshot(
        game_time=float(game.get("gameTime", 0.0) or 0.0),
        game_mode=str(game.get("gameMode", "")),
        map_number=int(game.get("mapNumber", 0) or 0),
        active_name=str(active.get("riotId") or active.get("summonerName") or ""),
        current_gold=float(active.get("currentGold", 0.0) or 0.0),
        players=tuple(_player(p) for p in players if isinstance(p, dict)),
        events=tuple(
            Event(name=str(e.get("EventName", "")), time=float(e.get("EventTime", 0.0) or 0.0), data=e)
            for e in events
            if isinstance(e, dict)
        ),
        hp_frac=float(stats.get("currentHealth") or 0.0) / max_hp if max_hp > 0 else 1.0,
        mana_frac=(float(stats.get("resourceValue") or 0.0) / max_res
                   if stats.get("resourceType") == "MANA" and max_res > 0 else None),
        ability_levels=_ability_levels(active),
        my_level=int(active.get("level", 0) or 0),
    )
