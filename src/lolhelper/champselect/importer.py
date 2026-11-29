"""The three client writes, each only on the user's click.

Runes go only to the one page the user dedicated; item sets touch only our own
"lolhelper-" sets; spells keep Flash on the key the user already uses.
"""

from __future__ import annotations

from dataclasses import dataclass

from .stats import POSITION_TR, Build, RunePage

PAGES = "/lol-perks/v1/pages"
MY_SELECTION = "/lol-champ-select/v1/session/my-selection"
ITEM_SETS = "/lol-item-sets/v1/item-sets/{summoner_id}/sets"
PAGE_NAME = "LoL Helper"
UID_PREFIX = "lolhelper-"
FLASH = 4

MSG_UNREACHABLE = "İstemciye ulaşılamadı"


@dataclass(frozen=True)
class ImportResult:
    ok: bool
    message: str


def _ok(status: int) -> bool:
    return 200 <= status < 300


def editable_pages(lcu) -> list[tuple[int, str]]:
    status, pages = lcu.get(PAGES)
    if not _ok(status) or not isinstance(pages, list):
        return []
    return [(int(p["id"]), str(p.get("name", ""))) for p in pages
            if isinstance(p, dict) and p.get("isEditable") and p.get("isDeletable")]


def import_runes(lcu, page_id: int, runes: RunePage) -> tuple[ImportResult, int]:
    """Returns the result and the page id to remember (it changes if the page had to be re-created)."""
    if not page_id:
        return ImportResult(False, "Rün sayfası seçilmemiş"), 0
    status, _ = lcu.get(PAGES)
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE), page_id
    if page_id not in {pid for pid, _ in editable_pages(lcu)}:
        return ImportResult(False, "LoL Helper sayfası bulunamadı — yeniden seç"), 0
    body = {
        "name": PAGE_NAME,
        "primaryStyleId": runes.primary_style,
        "subStyleId": runes.sub_style,
        "selectedPerkIds": list(runes.perks),
        "current": True,
    }
    status, _ = lcu.put(f"{PAGES}/{page_id}", body)
    if _ok(status):
        return ImportResult(True, "Rünler yüklendi"), page_id
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE), page_id
    # Some client versions refuse edits: re-create *this same* page (never another one).
    status, _ = lcu.delete(f"{PAGES}/{page_id}")
    if not _ok(status):
        return ImportResult(False, "Rünler yüklenemedi"), page_id
    status, created = lcu.post(PAGES, body)
    if _ok(status) and isinstance(created, dict) and created.get("id"):
        return ImportResult(True, "Rünler yüklendi"), int(created["id"])
    return ImportResult(False, "Rünler yüklenemedi — sayfayı yeniden seç"), 0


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
    return ImportResult(_ok(status), "Spell'ler ayarlandı" if _ok(status) else "Spell'ler ayarlanamadı")


def _block(title: str, ids: tuple[int, ...]) -> dict:
    return {"type": title, "items": [{"id": str(i), "count": 1} for i in ids]}


def import_item_set(lcu, summoner_id: int, build: Build, champion_key: str, champion_name: str) -> ImportResult:
    path = ITEM_SETS.format(summoner_id=summoner_id)
    status, doc = lcu.get(path)
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE)
    if not _ok(status) or not isinstance(doc, dict):
        return ImportResult(False, "Item setleri okunamadı")
    kept = [s for s in doc.get("itemSets") or [] if not str(s.get("uid", "")).startswith(UID_PREFIX)]
    ours = {
        "uid": f"{UID_PREFIX}{champion_key}-{build.position}",
        "title": f"LoL Helper – {champion_name} {POSITION_TR.get(build.position, build.position)}",
        "type": "custom",
        "map": "any",
        "mode": "any",
        "sortrank": 0,
        "startedFrom": "blank",
        "associatedChampions": [build.champion_id],
        "associatedMaps": [11],
        "preferredItemSlots": [],
        "blocks": [_block("Başlangıç", build.starter), _block("Çekirdek", build.core), _block("Bot", build.boots)],
    }
    new_doc = dict(doc)
    new_doc["itemSets"] = kept + [ours]
    status, _ = lcu.put(path, new_doc)
    if status == 0:
        return ImportResult(False, MSG_UNREACHABLE)
    return ImportResult(_ok(status), "Item seti yüklendi" if _ok(status) else "Item seti yüklenemedi")
