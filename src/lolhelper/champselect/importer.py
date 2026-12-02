"""The three client writes, each only on the user's click.

Runes overwrite the rune page that is selected in the client (one click, nothing to choose); item sets touch
only our own "feeder-" sets; spells keep Flash on the key the user already uses.
"""

from __future__ import annotations

from dataclasses import dataclass

from .stats import POSITION_NAME, Build, RunePage

PAGES = "/lol-perks/v1/pages"
MY_SELECTION = "/lol-champ-select/v1/session/my-selection"
ITEM_SETS = "/lol-item-sets/v1/item-sets/{summoner_id}/sets"
PAGE_NAME = "Feeder.io"
UID_PREFIX = "feeder-"
OWN_PREFIXES = ("feeder-", "lolhelper-")  # our sets, incl. ones made before the rename
FLASH = 4

MSG_UNREACHABLE = "Client not reachable"


@dataclass(frozen=True)
class ImportResult:
    ok: bool
    message: str


def _ok(status: int) -> bool:
    return 200 <= status < 300


def _editable(pages) -> list[dict]:
    return [p for p in pages if isinstance(p, dict) and p.get("isEditable") and p.get("isDeletable")
            and p.get("id") is not None]


def target_page(pages, remembered: int = 0) -> dict | None:
    """The page an import overwrites: the one selected in the client; when that is a preset (not editable),
    the page we wrote last time; else the first page the user owns. None when they own no page at all."""
    editable = _editable(pages)
    current = next((p for p in editable if p.get("current")), None)
    ours = next((p for p in editable if p.get("id") == remembered), None)
    return current or ours or (editable[0] if editable else None)


def import_runes(lcu, page_id: int, runes: RunePage, valid=None) -> tuple[ImportResult, int]:
    """Write the runes over the page selected in the client (see target_page), with the full page object; a new
    page is made only when the user owns none. Never deletes a page.

    `page_id` is the page written last time (0: none yet). Returns the result and the id of the page written."""
    status, pages = lcu.get(PAGES)
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE), page_id
    if not _ok(status) or not isinstance(pages, list):
        return ImportResult(False, "Runes could not be imported"), page_id
    if valid is not None and not valid(runes):
        return ImportResult(False, "Runes could not be imported (outdated build data)"), page_id
    ours = {
        "name": PAGE_NAME,
        "primaryStyleId": runes.primary_style,
        "subStyleId": runes.sub_style,
        "selectedPerkIds": list(runes.perks),
        "current": True,
    }
    page = target_page(pages, page_id)
    if page is None:   # only the client's preset pages exist: make our own
        status, made = lcu.post(PAGES, ours)
        if _ok(status):
            new_id = made.get("id") if isinstance(made, dict) else None
            return ImportResult(True, "Runes imported"), int(new_id) if new_id else page_id
    else:
        target = int(page["id"])
        status, _ = lcu.put(f"{PAGES}/{target}", {**page, **ours})
        if _ok(status):
            return ImportResult(True, "Runes imported"), target
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE), page_id
    return ImportResult(False, "Runes could not be imported"), page_id


def spells_for(current: tuple[int, int], wanted: tuple[int, int]) -> tuple[int, int]:
    if FLASH in current and FLASH in wanted:
        other = wanted[0] if wanted[1] == FLASH else wanted[1]
        return (FLASH, other) if current[0] == FLASH else (other, FLASH)
    return wanted


def import_spells(lcu, current: tuple[int, int], wanted: tuple[int, int]) -> ImportResult:
    s1, s2 = spells_for(current, wanted)
    status, _ = lcu.patch(MY_SELECTION, {"spell1Id": s1, "spell2Id": s2})
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE)
    return ImportResult(_ok(status), "Spells set" if _ok(status) else "Spells could not be set")


def _block(title: str, ids: tuple[int, ...]) -> dict:
    return {"type": title, "items": [{"id": str(i), "count": 1} for i in ids],
            "showIfSummonerSpell": "", "hideIfSummonerSpell": ""}


def import_item_set(lcu, summoner_id: int, build: Build, champion_key: str, champion_name: str) -> ImportResult:
    path = ITEM_SETS.format(summoner_id=summoner_id)
    status, doc = lcu.get(path)
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE)
    if not _ok(status) or not isinstance(doc, dict):
        return ImportResult(False, "Item sets could not be read")
    kept = [s for s in doc.get("itemSets") or [] if not str(s.get("uid", "")).startswith(OWN_PREFIXES)]
    ours = {
        "uid": f"{UID_PREFIX}{champion_key}-{build.position}",
        "title": f"Feeder.io – {champion_name} {POSITION_NAME.get(build.position, build.position)}",
        "type": "custom",
        "map": "any",
        "mode": "any",
        "sortrank": 0,
        "startedFrom": "blank",
        "associatedChampions": [build.champion_id],
        "associatedMaps": [11],
        "preferredItemSlots": [],
        "blocks": [_block("Starting items", build.starter), _block("Core items", build.core), _block("Boots", build.boots)],
    }
    new_doc = dict(doc)
    new_doc["itemSets"] = kept + [ours]
    status, _ = lcu.put(path, new_doc)
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE)
    return ImportResult(_ok(status), "Item set imported" if _ok(status) else "Item set could not be imported")
