"""Riot Data Dragon static data (English names for champions, items and runes), cached per patch."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests

from ..fileutil import atomic_write
from .item_groups import Groups, conflicts, dump, load_dump, parse_item_groups

log = logging.getLogger(__name__)

BASE = "https://ddragon.leagueoflegends.com"
VERSIONS_URL = f"{BASE}/api/versions.json"
DATA_URL = BASE + "/cdn/{version}/data/en_US/{file}"
FILES = ("champion.json", "item.json", "runesReforged.json", "summoner.json")
# Which items exclude each other in the shop (one Last Whisper item, one pair of boots, ...): only the game's
# own data says; ~16 MB, so it is boiled down to a small file cached per patch.
ITEM_GROUPS_URL = "https://raw.communitydragon.org/latest/game/items.cdtb.bin.json"
GROUPS_FILE = "item_groups.json"
IMG = BASE + "/cdn/{version}/img"
RUNE_IMG = BASE + "/cdn/img/"
SHARD_IMG = "https://raw.communitydragon.org/latest/game/assets/perks/statmods/{name}.png"
CHAMPION_URL = BASE + "/cdn/{version}/data/en_US/champion/{key}.json"
ABILITY_SLOTS = {"Q": 0, "W": 1, "E": 2, "R": 3}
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
SHARD_ROWS = ({5008, 5005, 5007}, {5008, 5010, 5001}, {5011, 5013, 5001})  # client's offense/flex/defense rows
STAT_SHARD_ICONS = {
    5001: "statmodshealthscalingicon",
    5005: "statmodsattackspeedicon",
    5007: "statmodscdrscalingicon",
    5008: "statmodsadaptiveforceicon",
    5010: "statmodsmovementspeedicon",
    5011: "statmodshealthplusicon",
    5013: "statmodstenacityicon",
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


def _plain(html: str) -> str:
    """Data Dragon descriptions are HTML-ish: keep line breaks, drop tags."""
    import re

    text = re.sub(r"<br\s*/?>", "\n", html)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _version_tuple(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(p) for p in v.split("."))
    except ValueError:
        return ()


def _write_atomic(path: Path, data: bytes) -> None:
    atomic_write(path, data)


class StaticData:
    def __init__(self, cache_dir: Path, fetch: Callable[[str], bytes | None] = http_get):
        self._dir = Path(cache_dir)
        self._fetch = fetch
        self.version = ""
        self._champions: dict[int, Champion] = {}
        self._items: dict[int, str] = {}
        self._item_cost: dict[int, int] = {}
        self._item_from: dict[int, tuple[int, ...]] = {}
        self._item_desc: dict[int, str] = {}
        self._runes: dict[int, str] = {}
        self._rune_icons: dict[int, str] = {}
        self._style_slots: dict[int, list[set[int]]] = {}
        self._spells: dict[int, tuple[str, str]] = {}
        self._abilities: dict[str, list[tuple[str, str]] | None] = {}
        self._groups: Groups = {}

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
                self._parse(*files, version=version)
                self.version = version
                self._groups = self._load_groups(version)
                return True
        return False

    def _load_groups(self, version: str) -> Groups:
        """This patch's cached groups; else download them; else any older patch's (better than none)."""
        path = self._dir / version / GROUPS_FILE
        cached = [path] + sorted((p for p in self._dir.glob(f"*/{GROUPS_FILE}") if p != path),
                                 key=lambda p: _version_tuple(p.parent.name), reverse=True)
        if path.exists():
            try:
                return load_dump(path.read_bytes())
            except (ValueError, TypeError, OSError):
                pass
        groups = parse_item_groups(self._fetch(ITEM_GROUPS_URL))
        if groups:
            _write_atomic(path, dump(groups))
            return groups
        for older in cached[1:]:
            try:
                return load_dump(older.read_bytes())
            except (ValueError, TypeError, OSError):
                continue
        return {}

    def item_conflicts(self, item: int, others) -> bool:
        """True when the shop would lock `item` next to `others` (same one-only group). Never True without data."""
        return conflicts(item, others, self._groups)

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

    def _parse(self, champions: bytes, items: bytes, runes: bytes, summoner: bytes, version: str = "") -> None:
        # Build everything in locals, then swap: readers on other threads see old or new, never half.
        champs, profiles = {}, {}
        for c in json.loads(champions).get("data", {}).values():
            cid = int(c["key"])
            champs[cid] = Champion(cid, c["id"], c["name"])
            info = c.get("info") or {}
            profiles[cid] = (int(info.get("attack", 5)), int(info.get("magic", 5)), tuple(c.get("tags") or ()))
        item_data = {int(k): v for k, v in json.loads(items).get("data", {}).items() if k.isdigit()}
        rune_names, rune_icons, style_slots = {}, {}, {}
        for style in json.loads(runes):
            rune_names[style["id"]] = style["name"]
            rune_icons[style["id"]] = style.get("icon", "")
            style_slots[style["id"]] = [{r["id"] for r in slot.get("runes", [])} for slot in style.get("slots", [])]
            for slot in style.get("slots", []):
                for rune in slot.get("runes", []):
                    rune_names[rune["id"]] = rune["name"]
                    rune_icons[rune["id"]] = rune.get("icon", "")
        spells = {}
        for spell in json.loads(summoner).get("data", {}).values():
            if str(spell.get("key", "")).isdigit():
                spells.setdefault(int(spell["key"]), (spell["name"], spell["image"]["full"]))
        self._champions = champs
        self._profiles = profiles
        self._item_tags = {k: tuple(v.get("tags") or ()) for k, v in item_data.items()}
        self._item_buyable = {k: bool((v.get("gold") or {}).get("purchasable", True))
                              and bool((v.get("maps") or {}).get("11", True)) for k, v in item_data.items()}
        self._items = {k: v.get("name", "") for k, v in item_data.items()}
        self._item_cost = {k: int((v.get("gold") or {}).get("total") or 0) for k, v in item_data.items()}
        self._item_from = {k: tuple(int(c) for c in v.get("from") or [] if str(c).isdigit()) for k, v in item_data.items()}
        self._item_desc = {k: _plain(v.get("description", "")) for k, v in item_data.items()}
        self._runes, self._rune_icons, self._style_slots, self._spells = rune_names, rune_icons, style_slots, spells
        if version != self.version:
            self._abilities = {}

    def champion(self, id: int) -> Champion | None:
        return self._champions.get(id)

    def champion_profile(self, id: int) -> tuple[int, int, tuple[str, ...]]:
        """(attack 0-10, magic 0-10, class tags) from Data Dragon; neutral when unknown."""
        return getattr(self, "_profiles", {}).get(id, (5, 5, ()))

    def item_tags(self, id: int) -> tuple[str, ...]:
        return getattr(self, "_item_tags", {}).get(id, ())

    def item_purchasable(self, id: int) -> bool:
        return getattr(self, "_item_buyable", {}).get(id, False)

    def champion_id_for_key(self, key: str) -> int | None:
        wanted = key.casefold()
        return next((c.id for c in self._champions.values() if c.key.casefold() == wanted), None)

    def champion_name(self, id: int) -> str:
        c = self._champions.get(id)
        return c.name if c else f"#{id}"

    def item_name(self, id: int) -> str:
        return self._items.get(id) or f"#{id}"

    def rune_page_valid(self, page) -> bool:
        """Does this page fit the current rune trees? (stale stats after a patch can name removed runes)"""
        primary, sub = self._style_slots.get(page.primary_style), self._style_slots.get(page.sub_style)
        perks = list(page.perks)
        if not primary or not sub or page.primary_style == page.sub_style or len(perks) != 9 or len(primary) < 4:
            return False
        if any(perks[i] not in primary[i] for i in range(4)):
            return False
        sub_slots = [next((i for i, slot in enumerate(sub) if p in slot), None) for p in perks[4:6]]
        if None in sub_slots or 0 in sub_slots or sub_slots[0] == sub_slots[1]:
            return False
        return all(perks[6 + i] in row for i, row in enumerate(SHARD_ROWS))

    def item_cost(self, id: int) -> int:
        return self._item_cost.get(id, 0)

    def item_components(self, id: int) -> tuple[int, ...]:
        return self._item_from.get(id, ())

    def item_description(self, id: int) -> str:
        return self._item_desc.get(id, "")

    def rune_name(self, id: int) -> str:
        return self._runes.get(id) or f"#{id}"

    def stat_shard_name(self, id: int) -> str:
        return STAT_SHARDS.get(id, f"#{id}")

    # ---- names / icons for the panel -------------------------------------------------------
    def spell_name(self, id: int) -> str:
        s = self._spells.get(id)
        return s[0] if s else f"#{id}"

    def spell_icon_url(self, id: int) -> str | None:
        s = self._spells.get(id)
        return f"{IMG.format(version=self.version)}/spell/{s[1]}" if s else None

    def champion_icon_url(self, id: int) -> str | None:
        c = self._champions.get(id)
        return f"{IMG.format(version=self.version)}/champion/{c.key}.png" if c else None

    def item_icon_url(self, id: int) -> str | None:
        return f"{IMG.format(version=self.version)}/item/{id}.png" if id in self._items else None

    def rune_icon_url(self, id: int) -> str | None:
        icon = self._rune_icons.get(id)
        return RUNE_IMG + icon if icon else None

    def shard_icon_url(self, id: int) -> str | None:
        name = STAT_SHARD_ICONS.get(id)
        return SHARD_IMG.format(name=name) if name else None

    def ability(self, champion_key: str, slot: str, fetch: bool = True) -> tuple[str, str] | None:
        """(name, icon url) of a champion's Q/W/E/R, from its per-champion file (cached on disk).
        `fetch=False` never touches the network (for the GUI thread)."""
        if champion_key not in self._abilities:
            loaded = self._load_abilities(champion_key, fetch)
            if loaded is None:
                return None   # not remembered: a later call may find it
            self._abilities[champion_key] = loaded
        spells = self._abilities[champion_key]
        idx = ABILITY_SLOTS.get(slot.upper())
        if not spells or idx is None or idx >= len(spells):
            return None
        return spells[idx]

    def ability_local(self, champion_key: str, slot: str) -> tuple[str, str] | None:
        """ability() from memory or disk only."""
        return self.ability(champion_key, slot, fetch=False)

    def _load_abilities(self, key: str, fetch: bool = True) -> list[tuple[str, str]] | None:
        path = self._dir / self.version / "champion" / f"{key}.json"
        if path.exists():
            data = path.read_bytes()
        elif fetch:
            data = self._fetch(CHAMPION_URL.format(version=self.version, key=key))
        else:
            return None
        try:
            champ = json.loads(data)["data"][key] if data else None
        except (ValueError, KeyError, TypeError):
            return None
        if champ is None:
            return None
        if not path.exists():
            _write_atomic(path, data)
        img = IMG.format(version=self.version)
        return [(s["name"], f"{img}/spell/{s['image']['full']}") for s in champ.get("spells", [])]
