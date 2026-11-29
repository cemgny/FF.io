"""Riot Data Dragon static data (English names for champions, items and runes), cached per patch."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests

log = logging.getLogger(__name__)

BASE = "https://ddragon.leagueoflegends.com"
VERSIONS_URL = f"{BASE}/api/versions.json"
DATA_URL = BASE + "/cdn/{version}/data/en_US/{file}"
FILES = ("champion.json", "item.json", "runesReforged.json")
USER_AGENT = "feeder.io"

# Stat shards are not in runesReforged.json.
STAT_SHARDS = {
    5001: "Health Scaling",
    5005: "Attack Speed",
    5007: "Ability Haste",
    5008: "Adaptive Force",
    5010: "Move Speed",
    5011: "Health",
    5013: "Tenacity and Slow Resist",
}


def http_get(url: str) -> bytes | None:
    """Body on 200, None on anything else (treated as 'not available right now')."""
    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": USER_AGENT})
    except requests.RequestException:
        return None
    return resp.content if resp.status_code == 200 else None


@dataclass(frozen=True)
class Champion:
    id: int
    key: str
    name: str


def _version_tuple(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(p) for p in v.split("."))
    except ValueError:
        return ()


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class StaticData:
    def __init__(self, cache_dir: Path, fetch: Callable[[str], bytes | None] = http_get):
        self._dir = Path(cache_dir)
        self._fetch = fetch
        self.version = ""
        self._champions: dict[int, Champion] = {}
        self._items: dict[int, str] = {}
        self._runes: dict[int, str] = {}

    def load(self) -> bool:
        candidates: list[str] = []
        raw = self._fetch(VERSIONS_URL)
        try:
            versions = json.loads(raw) if raw else []
            if versions and isinstance(versions[0], str):
                candidates.append(versions[0])
        except ValueError:
            pass
        cached = sorted((p.name for p in self._dir.glob("*") if p.is_dir()), key=_version_tuple, reverse=True)
        candidates += [v for v in cached if v not in candidates]
        for version in candidates:
            files = self._files(version)
            if files is not None:
                self._parse(*files)
                self.version = version
                return True
        return False

    def _files(self, version: str) -> list[bytes] | None:
        out = []
        for name in FILES:
            path = self._dir / version / name
            if path.exists():
                out.append(path.read_bytes())
                continue
            data = self._fetch(DATA_URL.format(version=version, file=name))
            if not data:
                return None
            try:
                json.loads(data)
            except ValueError:
                return None
            _write_atomic(path, data)
            out.append(data)
        return out

    def _parse(self, champions: bytes, items: bytes, runes: bytes) -> None:
        self._champions = {}
        for c in json.loads(champions).get("data", {}).values():
            cid = int(c["key"])
            self._champions[cid] = Champion(cid, c["id"], c["name"])
        self._items = {int(k): v.get("name", "") for k, v in json.loads(items).get("data", {}).items() if k.isdigit()}
        self._runes = {}
        for style in json.loads(runes):
            self._runes[style["id"]] = style["name"]
            for slot in style.get("slots", []):
                for rune in slot.get("runes", []):
                    self._runes[rune["id"]] = rune["name"]

    def champion(self, id: int) -> Champion | None:
        return self._champions.get(id)

    def champion_name(self, id: int) -> str:
        c = self._champions.get(id)
        return c.name if c else f"#{id}"

    def item_name(self, id: int) -> str:
        return self._items.get(id) or f"#{id}"

    def rune_name(self, id: int) -> str:
        return self._runes.get(id) or f"#{id}"

    def stat_shard_name(self, id: int) -> str:
        return STAT_SHARDS.get(id, f"#{id}")
