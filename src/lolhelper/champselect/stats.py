"""Champion builds, counters and lane distribution from op.gg's JSON, cached per patch.

op.gg is not an official API: everything here is defensive. A missing or malformed
payload means "no data" (None / []), never an exception.
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from ..fileutil import atomic_write
from .ddragon import http_get

log = logging.getLogger(__name__)

API = "https://lol-api-champion.op.gg/api/global/champions/ranked"
POSITIONS = {"top": "TOP", "jungle": "JUNGLE", "middle": "MID", "bottom": "ADC", "utility": "SUPPORT"}
POSITION_NAME = {"TOP": "Top", "JUNGLE": "Jungle", "MID": "Mid", "ADC": "Bot", "SUPPORT": "Support"}
MIN_PICK_RATE = 0.05
CHOICES = 3   # rune pages and core paths offered in champion select
CACHE_TTL_S = 6 * 3600
COUNTER_MIN_GAMES = 150
COUNTER_MIN_SHARE = 0.02


@dataclass(frozen=True)
class RunePage:
    primary_style: int
    sub_style: int
    perks: tuple[int, ...]  # 4 primary + 2 secondary + 3 stat shards


@dataclass(frozen=True)
class RuneChoice:
    """One rune page from op.gg with its own record."""
    page: RunePage
    win_rate: float
    games: int
    pick_rate: float


@dataclass(frozen=True)
class ItemChoice:
    """One core item path from op.gg with its own record."""
    ids: tuple[int, ...]
    win_rate: float
    games: int
    pick_rate: float


@dataclass(frozen=True)
class Build:
    champion_id: int
    position: str
    win_rate: float
    games: int
    runes: RunePage
    spells: tuple[int, int]
    starter: tuple[int, ...]
    core: tuple[int, ...]
    boots: tuple[int, ...]
    skill_order: tuple[str, ...]
    stale: bool = False
    rune_choices: tuple[RuneChoice, ...] = ()   # best first; runes == rune_choices[0].page
    core_choices: tuple[ItemChoice, ...] = ()   # best first; core == core_choices[0].ids

    def choose(self, rune: int, core: int) -> "Build":
        """This build with the picked rune page and core path (an index out of range keeps the default)."""
        runes = self.rune_choices[rune].page if 0 <= rune < len(self.rune_choices) else self.runes
        items = self.core_choices[core].ids if 0 <= core < len(self.core_choices) else self.core
        return replace(self, runes=runes, core=items)


@dataclass(frozen=True)
class Counter:
    champion_id: int
    enemy_win_rate: float
    games: int


def _rate(o: dict) -> float:
    play = o.get("play") or 0
    return (o.get("win") or 0) / play if play else 0.0


def top_options(options: list[dict], n: int = CHOICES) -> list[dict]:
    """Options picked in at least 5% of games by win rate (rare ones are noise), then the rest by games."""
    common = sorted((o for o in options if (o.get("pick_rate") or 0) >= MIN_PICK_RATE), key=_rate, reverse=True)
    rest = sorted((o for o in options if (o.get("pick_rate") or 0) < MIN_PICK_RATE),
                  key=lambda o: o.get("play") or 0, reverse=True)
    return (common + rest)[:n]


def pick_best(options: list[dict]) -> dict | None:
    """Highest win rate among options picked in at least 5% of games; else the most played one."""
    best = top_options(options, 1)
    return best[0] if best else None


def _rune_choice(r: dict) -> RuneChoice | None:
    perks = tuple(r["primary_rune_ids"]) + tuple(r["secondary_rune_ids"]) + tuple(r["stat_mod_ids"])
    if len(perks) != 9:
        return None
    page = RunePage(int(r["primary_page_id"]), int(r["secondary_page_id"]), tuple(int(p) for p in perks))
    return RuneChoice(page, _rate(r), int(r.get("play") or 0), float(r.get("pick_rate") or 0.0))


def _item_choice(o: dict) -> ItemChoice:
    return ItemChoice(tuple(int(i) for i in o.get("ids", [])), _rate(o), int(o.get("play") or 0),
                      float(o.get("pick_rate") or 0.0))


class StatsService:
    def __init__(self, cache_dir: Path, version: str, tier: str, fetch: Callable[[str], bytes | None] = http_get):
        self._dir = Path(cache_dir) / (version or "unknown")
        self._tier = tier
        self._fetch = fetch
        self._list: list | None = None

    def _get(self, name: str, url: str) -> tuple[object | None, bool]:
        """(payload['data'], stale). Fresh cache wins; then the network; then any stale cache."""
        path = self._dir / name
        cached = _read(path) if path.exists() else None
        if cached is not None and time.time() - path.stat().st_mtime < CACHE_TTL_S:
            return cached, False
        raw = self._fetch(url)
        data = _parse(raw)
        if data is not None:
            atomic_write(path, raw)
            return data, False
        return (cached, True) if cached is not None else (None, False)

    def _champion(self, champion_id: int, position: str) -> tuple[dict | None, bool]:
        data, stale = self._get(f"{champion_id}_{position}.json", f"{API}/{champion_id}/{position}?tier={self._tier}")
        return (data if isinstance(data, dict) else None), stale

    def _champion_list(self) -> list:
        if self._list is None:
            data, _ = self._get("list.json", f"{API}?tier={self._tier}")
            if not isinstance(data, list) or not data:
                return []   # not remembered: the next call tries again
            self._list = data
        return self._list

    def build(self, champion_id: int, position: str) -> Build | None:
        data, stale = self._champion(champion_id, position)
        if data is None:
            return None
        try:
            rune_choices = tuple(c for c in (_rune_choice(r) for r in top_options(data["runes"])) if c)
            core_choices = tuple(c for c in (_item_choice(o) for o in top_options(data.get("core_items", [])))
                                 if c.ids)
            if not rune_choices:
                return None
            spells = tuple(pick_best(data["summoner_spells"])["ids"])
            pos_stats = next((p["stats"] for p in data["summary"].get("positions", []) if p.get("name") == position), None)
            stats = pos_stats or data["summary"]["average_stats"]
            games = int(stats.get("play") or 0)
            skills = data.get("skills") or [{}]
            return Build(
                champion_id=champion_id,
                position=position,
                win_rate=float(stats.get("win_rate") or 0.0),
                games=games,
                runes=rune_choices[0].page,
                spells=(int(spells[0]), int(spells[1])),
                starter=tuple((pick_best(data.get("starter_items", [])) or {}).get("ids", [])),
                core=core_choices[0].ids if core_choices else (),
                boots=tuple((pick_best(data.get("boots", [])) or {}).get("ids", [])),
                skill_order=tuple(skills[0].get("order", [])),
                stale=stale,
                rune_choices=rune_choices,
                core_choices=core_choices,
            )
        except (KeyError, TypeError, ValueError, IndexError):
            log.warning("unexpected op.gg build payload for %s %s", champion_id, position)
            return None

    def avg_kda(self, champion_id: int, position: str) -> float | None:
        """The champion's average KDA in that role (op.gg), for the post-game report."""
        data, _ = self._champion(champion_id, position)
        try:
            stats = next(p["stats"] for p in data["summary"]["positions"] if p.get("name") == position)
            return float(stats["kda"])
        except (KeyError, TypeError, ValueError, StopIteration):
            return None

    def matchup_win_rate(self, champion_id: int, position: str, opponent_id: int) -> float | None:
        """How often the champion beats `opponent_id` in that role (op.gg), or None when not listed."""
        data, _ = self._champion(champion_id, position)
        try:
            row = next(c for c in data.get("counters", []) if int(c["champion_id"]) == opponent_id)
            return _rate(row) if row.get("play") else None
        except (KeyError, TypeError, ValueError, StopIteration, AttributeError):
            return None

    def counters_against(self, enemy_id: int, position: str, limit: int = 5) -> list[Counter]:
        data, _ = self._champion(enemy_id, position)
        if data is None:
            return []
        try:
            rows = [c for c in data.get("counters", []) if int(c["champion_id"]) != enemy_id and c.get("play")]
            total = sum(int(c["play"]) for c in rows)
            min_games = max(COUNTER_MIN_GAMES, COUNTER_MIN_SHARE * total)
            out = [Counter(int(c["champion_id"]), _rate(c), int(c["play"])) for c in rows if c["play"] >= min_games]
        except (KeyError, TypeError, ValueError):
            return []
        return sorted(out, key=lambda c: c.enemy_win_rate)[:limit]

    def _positions(self, champion_id: int) -> list[dict]:
        for c in self._champion_list():
            if isinstance(c, dict) and c.get("id") == champion_id:
                return [p for p in c.get("positions") or [] if isinstance(p, dict)]
        return []

    def main_position(self, champion_id: int) -> str | None:
        positions = [p for p in self._positions(champion_id) if isinstance(p.get("name"), str)]
        if not positions:
            return None
        return max(positions, key=_role_rate).get("name")

    def role_rates(self, champion_ids) -> dict[int, dict[str, float]]:
        """{champion: {role: share of its games there}} for all of them at once (one list, asked for once)."""
        wanted = set(champion_ids)
        return {c["id"]: {p["name"]: _role_rate(p) for p in c.get("positions") or []
                          if isinstance(p, dict) and isinstance(p.get("name"), str)}
                for c in self._champion_list() if isinstance(c, dict) and c.get("id") in wanted}

    def role_rate(self, champion_id: int, position: str) -> float:
        for p in self._positions(champion_id):
            if p.get("name") == position:
                return _role_rate(p)
        return 0.0


def _role_rate(position: dict) -> float:
    stats = position.get("stats")
    try:
        return float(stats.get("role_rate") or 0.0) if isinstance(stats, dict) else 0.0
    except (TypeError, ValueError):
        return 0.0


def _read(path: Path):
    return _parse(path.read_bytes())


def _parse(raw: bytes | None):
    if not raw:
        return None
    try:
        doc = json.loads(raw)
    except ValueError:
        return None
    return doc.get("data") if isinstance(doc, dict) else None
