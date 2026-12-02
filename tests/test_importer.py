import json
from pathlib import Path

from lolhelper.champselect.importer import import_item_set, import_runes, import_spells, target_page
from lolhelper.champselect.stats import Build, RunePage

FIX = Path(__file__).parent / "fixtures" / "lcu"
RUNES = RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001))
BUILD = Build(64, "JUNGLE", 0.51, 12345, RUNES, (4, 11), (1101, 2003), (6692, 3071, 6333), (3047,), tuple("QWEQQRQWQWRWWEE"))


class FakeLcu:
    def __init__(self, responses=None, down=False):
        self.responses = responses or {}
        self.down, self.calls = down, []

    def _do(self, method, path, body=None):
        self.calls.append((method, path, body))
        if self.down:
            return (0, None)
        return self.responses.get((method, path), (200, None))

    def get(self, path):
        return self._do("GET", path)

    def put(self, path, json):
        return self._do("PUT", path, json)

    def post(self, path, json):
        return self._do("POST", path, json)

    def patch(self, path, json):
        return self._do("PATCH", path, json)

    def delete(self, path):
        return self._do("DELETE", path)


def pages():
    return (200, json.loads((FIX / "pages.json").read_text(encoding="utf-8")))


def writes(lcu):
    return [(m, p) for m, p, _ in lcu.calls if m != "GET"]


def only(*ids, current=None):
    """The fixture's pages, cut down to `ids`, with `current` selected in the client."""
    status, all_pages = pages()
    kept = [dict(p, current=p["id"] == current) for p in all_pages if p["id"] in ids]
    return status, kept


def test_one_click_overwrites_the_page_selected_in_the_client():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): pages()})          # 101 is the selected page
    result, page_id = import_runes(lcu, 0, RUNES)                      # first import ever: nothing remembered
    assert result.ok and result.message == "Runes imported" and page_id == 101
    assert writes(lcu) == [("PUT", "/lol-perks/v1/pages/101")]
    body = lcu.calls[-1][2]
    assert body["name"] == "Feeder.io" and body["primaryStyleId"] == 8000 and body["subStyleId"] == 8300
    assert body["selectedPerkIds"] == list(RUNES.perks) and body["current"] is True


def test_the_selected_page_wins_over_the_one_written_last_time():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): pages()})
    _, page_id = import_runes(lcu, 102, RUNES)
    assert page_id == 101 and writes(lcu) == [("PUT", "/lol-perks/v1/pages/101")]


def test_a_selected_preset_is_never_written_the_last_written_page_is_used():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): only(102, 103, 900, current=900)})
    _, page_id = import_runes(lcu, 103, RUNES)
    assert page_id == 103 and writes(lcu) == [("PUT", "/lol-perks/v1/pages/103")]
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): only(102, 103, 900, current=900)})
    _, page_id = import_runes(lcu, 777, RUNES)                         # that page is gone: the first one they own
    assert page_id == 102 and writes(lcu) == [("PUT", "/lol-perks/v1/pages/102")]


def test_a_page_is_made_only_when_the_user_owns_none():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): only(900, current=900),
                   ("POST", "/lol-perks/v1/pages"): (200, {"id": 555})})
    result, page_id = import_runes(lcu, 0, RUNES)
    assert result.ok and page_id == 555 and writes(lcu) == [("POST", "/lol-perks/v1/pages")]
    assert lcu.calls[-1][2]["selectedPerkIds"] == list(RUNES.perks)


def test_target_page_order():
    _, all_pages = pages()
    assert target_page(all_pages, 103)["id"] == 101
    assert target_page([p for p in all_pages if p["id"] == 900]) is None


def test_failed_put_never_deletes_or_recreates():
    lcu = FakeLcu({
        ("GET", "/lol-perks/v1/pages"): pages(),
        ("PUT", "/lol-perks/v1/pages/101"): (400, {"message": "no"}),
    })
    result, page_id = import_runes(lcu, 102, RUNES)
    assert not result.ok and page_id == 102
    assert writes(lcu) == [("PUT", "/lol-perks/v1/pages/101")]


def test_put_sends_the_full_page_object():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): pages()})
    import_runes(lcu, 102, RUNES)
    body = lcu.calls[-1][2]
    assert body["id"] == 101 and body["isEditable"] and body["isDeletable"] and "order" in body


def test_invalid_runes_write_nothing():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): pages()})
    result, page_id = import_runes(lcu, 102, RUNES, valid=lambda r: False)
    assert not result.ok and "outdated" in result.message and page_id == 102 and writes(lcu) == []


def test_pages_are_read_once():
    lcu = FakeLcu({("GET", "/lol-perks/v1/pages"): pages()})
    import_runes(lcu, 102, RUNES)
    assert [c for c in lcu.calls if c[0] == "GET"] == [("GET", "/lol-perks/v1/pages", None)]


def test_spells_keep_flash_slot():
    for current, wanted, expected in [((4, 12), (11, 4), (4, 11)), ((12, 4), (4, 11), (11, 4)), ((12, 14), (4, 11), (4, 11))]:
        lcu = FakeLcu()
        assert import_spells(lcu, current, wanted).ok
        assert lcu.calls == [("PATCH", "/lol-champ-select/v1/session/my-selection",
                              {"spell1Id": expected[0], "spell2Id": expected[1]})]


def test_item_set_keeps_user_sets():
    doc = json.loads((FIX / "itemsets.json").read_text(encoding="utf-8"))
    lcu = FakeLcu({("GET", "/lol-item-sets/v1/item-sets/222/sets"): (200, doc)})
    result = import_item_set(lcu, 222, BUILD, "LeeSin", "Lee Sin")
    assert result.ok and result.message == "Item set imported"
    method, path, body = lcu.calls[-1]
    assert (method, path) == ("PUT", "/lol-item-sets/v1/item-sets/222/sets")
    assert body["accountId"] == 42
    uids = [s["uid"] for s in body["itemSets"]]
    assert uids[:2] == ["user-aaa", "user-bbb"] and body["itemSets"][:2] == doc["itemSets"][:2]
    ours = body["itemSets"][2]
    assert len(uids) == 3 and ours["uid"] == "feeder-LeeSin-JUNGLE" and ours["associatedChampions"] == [64]
    assert ours["title"] == "Feeder.io – Lee Sin Jungle"
    assert [b["type"] for b in ours["blocks"]] == ["Starting items", "Core items", "Boots"]
    assert ours["blocks"][1]["items"][0] == {"id": "6692", "count": 1}
    assert ours["blocks"][0]["showIfSummonerSpell"] == "" and ours["blocks"][0]["hideIfSummonerSpell"] == ""


def test_unreachable_client_message():
    lcu = FakeLcu(down=True)
    assert import_runes(lcu, 102, RUNES)[0].message == "Client not reachable"
    assert import_spells(lcu, (4, 12), (4, 11)).message == "Client not reachable"
    assert import_item_set(lcu, 222, BUILD, "LeeSin", "Lee Sin").message == "Client not reachable"


def test_old_lolhelper_item_sets_are_replaced_too():
    doc = json.loads((FIX / "itemsets.json").read_text(encoding="utf-8"))  # contains an old "lolhelper-" set
    lcu = FakeLcu({("GET", "/lol-item-sets/v1/item-sets/222/sets"): (200, doc)})
    import_item_set(lcu, 222, BUILD, "LeeSin", "Lee Sin")
    uids = [s["uid"] for s in lcu.calls[-1][2]["itemSets"]]
    assert not any(u.startswith("lolhelper-") for u in uids) and uids.count("feeder-LeeSin-JUNGLE") == 1
