import json
import os
import time
from pathlib import Path

from lolhelper.champselect.stats import StatsService, pick_best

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
