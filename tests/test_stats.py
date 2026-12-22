import pytest
import json
import os
import time
from pathlib import Path

from lolhelper.champselect.stats import StatsService, pick_best, top_options

FIX = Path(__file__).parent / "fixtures" / "opgg"


class FakeFetch:
    def __init__(self, offline=False, html=False):
        self.offline, self.html, self.calls = offline, html, []

    def __call__(self, url):
        self.calls.append(url)
        if self.offline:
            return None
        if self.html:
            return b"<html>blocked</html>"
        if "/ranked/64/JUNGLE" in url:
            return (FIX / "leesin_jungle.json").read_bytes()
        if "/ranked/59/JUNGLE" in url:
            return (FIX / "jarvan_jungle.json").read_bytes()
        if url.split("?")[0].endswith("/champions/ranked"):
            return (FIX / "list.json").read_bytes()
        return None


def svc(tmp_path, **kw):
    return StatsService(tmp_path, "16.23.1", "emerald_plus", fetch=FakeFetch(**kw))


def test_pick_best_prefers_win_rate_above_min_pick_rate():
    options = [
        {"ids": [1], "play": 100, "win": 70, "pick_rate": 0.01},
        {"ids": [2], "play": 3000, "win": 1590, "pick_rate": 0.30},
        {"ids": [3], "play": 5000, "win": 2500, "pick_rate": 0.50},
    ]
    assert pick_best(options)["ids"] == [2]


def test_pick_best_falls_back_to_most_played():
    options = [{"ids": [1], "play": 10, "win": 9, "pick_rate": 0.01}, {"ids": [2], "play": 40, "win": 10, "pick_rate": 0.04}]
    assert pick_best(options)["ids"] == [2]
    assert pick_best([]) is None


def test_build_from_lee_fixture(tmp_path):
    b = svc(tmp_path).build(64, "JUNGLE")
    assert b.champion_id == 64 and b.position == "JUNGLE" and not b.stale
    assert len(b.runes.perks) == 9 and b.runes.primary_style == 8000
    assert 4 in b.spells and 11 in b.spells
    assert b.starter and b.core and b.boots
    assert len(b.skill_order) == 15
    assert 0.3 < b.win_rate < 0.7 and b.games > 1000


def test_counters_against_lee(tmp_path):
    cs = svc(tmp_path).counters_against(64, "JUNGLE")
    assert len(cs) == 5
    rates = [c.enemy_win_rate for c in cs]
    assert rates == sorted(rates)
    assert all(c.games >= 150 for c in cs)
    assert all(c.champion_id != 64 for c in cs)


def test_counters_empty_when_no_enemy_laner(tmp_path):
    assert svc(tmp_path).counters_against(238, "JUNGLE") == []


def test_main_position_and_role_rate(tmp_path):
    s = svc(tmp_path)
    assert s.main_position(64) == "JUNGLE"
    assert s.role_rate(64, "JUNGLE") > 0.5 and s.role_rate(64, "ADC") == 0.0
    assert s.main_position(99999) is None


def test_bad_payload_is_treated_as_no_data(tmp_path):
    s = svc(tmp_path, html=True)
    assert s.build(64, "JUNGLE") is None
    assert s.counters_against(64, "JUNGLE") == []
    assert s.main_position(64) is None


def test_stale_cache_used_when_offline(tmp_path):
    svc(tmp_path).build(64, "JUNGLE")
    for f in tmp_path.rglob("*.json"):
        old = time.time() - 7 * 3600
        os.utime(f, (old, old))
    b = svc(tmp_path, offline=True).build(64, "JUNGLE")
    assert b is not None and b.stale


def test_fresh_cache_is_not_refetched(tmp_path):
    svc(tmp_path).build(64, "JUNGLE")
    s = svc(tmp_path)
    s.build(64, "JUNGLE")
    assert s._fetch.calls == []


def test_odd_list_shapes_do_not_raise(tmp_path):
    import json

    odd = json.dumps({"data": [{"id": 64, "positions": [{"name": "JUNGLE", "stats": ["x"]}, "junk"]}]}).encode()
    s = StatsService(tmp_path, "16.23.1", "emerald_plus", fetch=lambda url: odd)
    assert s.role_rate(64, "JUNGLE") == 0.0 and s.main_position(64) in (None, "JUNGLE")


def test_top_options_rank_common_ones_by_win_rate_then_the_rest_by_games():
    options = [
        {"ids": [1], "play": 100, "win": 70, "pick_rate": 0.01},
        {"ids": [2], "play": 3000, "win": 1590, "pick_rate": 0.30},
        {"ids": [3], "play": 5000, "win": 2500, "pick_rate": 0.50},
        {"ids": [4], "play": 400, "win": 260, "pick_rate": 0.04},
    ]
    assert [o["ids"] for o in top_options(options, 3)] == [[2], [3], [4]]
    assert top_options([], 3) == [] and pick_best(options)["ids"] == [2]


def test_build_offers_the_top_three_rune_pages_and_core_paths(tmp_path):
    b = svc(tmp_path).build(64, "JUNGLE")
    assert len(b.rune_choices) == 3 and len(b.core_choices) == 3
    assert b.runes == b.rune_choices[0].page and b.core == b.core_choices[0].ids
    common = [c.win_rate for c in b.core_choices if c.pick_rate >= 0.05]
    assert common == sorted(common, reverse=True)
    assert all(c.games > 0 and len(c.page.perks) == 9 for c in b.rune_choices)


def test_choose_swaps_in_the_picked_runes_and_items(tmp_path):
    b = svc(tmp_path).build(64, "JUNGLE")
    picked = b.choose(1, 2)
    assert picked.runes == b.rune_choices[1].page and picked.core == b.core_choices[2].ids
    assert picked.spells == b.spells and picked.starter == b.starter and picked.boots == b.boots
    assert b.choose(9, 9) == b and b.choose(0, 0) == b


def test_average_kda_for_a_champion_in_a_role(tmp_path):
    s = svc(tmp_path)
    data = json.loads((FIX / "leesin_jungle.json").read_text(encoding="utf-8"))["data"]
    want = next(p["stats"]["kda"] for p in data["summary"]["positions"] if p["name"] == "JUNGLE")
    assert s.avg_kda(64, "JUNGLE") == pytest.approx(want)
    assert s.avg_kda(99999, "JUNGLE") is None


def test_matchup_win_rate_from_the_champions_own_counters(tmp_path):
    s = svc(tmp_path)
    data = json.loads((FIX / "leesin_jungle.json").read_text(encoding="utf-8"))["data"]
    row = max(data["counters"], key=lambda c: c["play"])
    assert s.matchup_win_rate(64, "JUNGLE", row["champion_id"]) == pytest.approx(row["win"] / row["play"])
    assert s.matchup_win_rate(64, "JUNGLE", 99999) is None


def test_role_rates_of_a_whole_team_take_one_request(tmp_path):
    s = svc(tmp_path)
    rates = s.role_rates([64, 59, 999999])
    assert set(rates) <= {64, 59} and max(rates[64], key=rates[64].get) == "JUNGLE" == s.main_position(64)
    assert len(s._fetch.calls) == 1
    assert svc(tmp_path / "x", offline=True).role_rates([64]) == {}
