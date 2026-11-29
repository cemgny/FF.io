from pathlib import Path

from lolhelper.champselect.ddragon import StaticData
from lolhelper.lane.economy import next_purchase
from tests.test_ddragon import FakeFetch


def static(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    assert s.load()
    return s


def test_item_cost_components_and_description(tmp_path):
    s = static(tmp_path)
    assert s.item_cost(3071) == 3000
    assert set(s.item_components(3071)) == {3044, 3067, 1037}
    assert s.item_cost(99999) == 0 and s.item_components(99999) == ()
    d = s.item_description(3071)
    assert "Attack Damage" in d and "<" not in d


def test_full_item_when_affordable(tmp_path):
    s = static(tmp_path)
    assert next_purchase((3071,), (), 3100, s) == (3071, 3000)


def test_owned_components_reduce_the_price(tmp_path):
    s = static(tmp_path)
    phage, kindle = 3044, 3067
    remaining = 3000 - s.item_cost(phage) - s.item_cost(kindle)
    assert next_purchase((3071,), (phage, kindle), remaining + 5, s) == (3071, remaining)


def test_most_expensive_affordable_component(tmp_path):
    s = static(tmp_path)
    gold = s.item_cost(3044) + 10  # enough for Phage, not for the whole Black Cleaver
    assert next_purchase((3071,), (), gold, s) == (3044, s.item_cost(3044))


def test_skips_core_items_already_owned_and_none_when_broke(tmp_path):
    s = static(tmp_path)
    assert next_purchase((3071, 6333), (3071,), 50, s) is None
    assert next_purchase((3071,), (3071,), 5000, s) is None
