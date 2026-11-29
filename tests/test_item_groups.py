"""Items the shop lets you own only one of (Last Whisper, Lifeline, boots, ...), from the game's own item data."""

import json
from pathlib import Path

from lolhelper.champselect.ddragon import ITEM_GROUPS_URL, StaticData
from lolhelper.champselect.item_groups import conflicts, parse_item_groups
from tests.test_ddragon import FakeFetch

FIX = Path(__file__).parent / "fixtures" / "ddragon" / "items.cdtb.bin.json"


def groups():
    return parse_item_groups(FIX.read_bytes())


def test_only_groups_that_limit_ownership_are_kept():
    g = groups()
    assert ("Items/ItemGroups/LastWhisper", 1) in g[3071] and ("Items/ItemGroups/LastWhisper", 1) in g[3036]
    assert all(name != "Items/ItemGroups/Default" for name, _ in g[3071])     # "Default" has no limit


def test_conflicts():
    g = groups()
    assert conflicts(3036, {3071}, g)            # Lord Dominik's next to Black Cleaver: Last Whisper
    assert conflicts(3033, {3071}, g)            # Mortal Reminder too
    assert conflicts(3111, {3047}, g)            # second pair of boots
    assert conflicts(6673, {3053}, g)            # two Lifeline items
    assert not conflicts(6333, {3071}, g)        # Death's Dance next to Black Cleaver: fine
    assert not conflicts(3036, set(), g) and not conflicts(99999, {3071}, g)


def test_bad_payloads_give_no_groups():
    assert parse_item_groups(b"<html>") == {} and parse_item_groups(None) == {}
    assert parse_item_groups(json.dumps({"x": {"__type": "ItemData", "itemID": "?"}}).encode()) == {}


def test_static_data_loads_and_caches_the_groups(tmp_path):
    fetch = FakeFetch()
    s = StaticData(tmp_path, fetch=fetch)
    assert s.load()
    assert s.item_conflicts(3036, {3071}) and not s.item_conflicts(6333, {3071})
    assert fetch.calls.count(ITEM_GROUPS_URL) == 1
    again = FakeFetch()
    s2 = StaticData(tmp_path, fetch=again)
    s2.load()
    assert s2.item_conflicts(3036, {3071}) and ITEM_GROUPS_URL not in again.calls   # from the compact cache


def test_without_the_group_data_nothing_conflicts(tmp_path):
    class NoGroups(FakeFetch):
        def __call__(self, url):
            return None if url == ITEM_GROUPS_URL else super().__call__(url)

    s = StaticData(tmp_path, fetch=NoGroups())
    assert s.load() and not s.item_conflicts(3036, {3071})
