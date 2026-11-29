import json
from pathlib import Path

from lolhelper.champselect.session import build_view, parse_session
from lolhelper.champselect.stats import Counter

FIX = Path(__file__).parent / "fixtures" / "lcu"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class FakeStats:
    def __init__(self, role_rates=None, main=None):
        self.role_rates, self.main, self.calls = role_rates or {}, main or {}, []

    def role_rate(self, cid, pos):
        return self.role_rates.get((cid, pos), 0.0)

    def main_position(self, cid):
        return self.main.get(cid)

    def counters_against(self, enemy, pos, limit=5):
        self.calls.append(("counters", enemy, pos))
        return [Counter(203, 0.45, 900)]

    def build(self, cid, pos):
        self.calls.append(("build", cid, pos))
        return f"build:{cid}:{pos}"


def test_parse_pick_session():
    s = parse_session(load("session_pick.json"))
    assert s.my_champion == 64 and s.my_position == "jungle"
    assert s.my_spells == (11, 4) and s.summoner_id == 222
    assert s.enemy_champions == (238, 104)


def test_locked_champion_wins_over_intent():
    raw = load("session_pick.json")
    raw["myTeam"][1]["championId"] = 59
    assert parse_session(raw).my_champion == 59


def test_parse_none_and_garbage():
    assert parse_session(None) is None
    assert parse_session({"myTeam": "x"}) is None
    assert parse_session({"localPlayerCellId": 9, "myTeam": [], "theirTeam": []}) is None


def test_view_guesses_enemy_jungler():
    stats = FakeStats(role_rates={(104, "JUNGLE"): 0.9, (238, "JUNGLE"): 0.0})
    v = build_view(parse_session(load("session_pick.json")), stats)
    assert v.position == "JUNGLE" and v.enemy_laner == 104
    assert v.counters[0].champion_id == 203
    assert v.build == "build:64:JUNGLE"


def test_no_enemy_laner_when_role_rates_are_low():
    stats = FakeStats(role_rates={(104, "JUNGLE"): 0.1})
    v = build_view(parse_session(load("session_pick.json")), stats)
    assert v.enemy_laner is None and v.counters == ()


def test_position_falls_back_to_main_role():
    stats = FakeStats(main={64: "JUNGLE"})
    v = build_view(parse_session(load("session_blind.json")), stats)
    assert v.position == "JUNGLE" and v.build == "build:64:JUNGLE"


def test_no_champion_means_no_build():
    raw = load("session_pick.json")
    raw["myTeam"][1]["championPickIntent"] = 0
    stats = FakeStats()
    v = build_view(parse_session(raw), stats)
    assert v.build is None and not [c for c in stats.calls if c[0] == "build"]


def test_counters_skip_banned_and_picked_champions():
    raw = load("session_pick.json")
    raw["bans"] = {"myTeamBans": [203], "theirTeamBans": []}
    raw["myTeam"][0]["championId"] = 59  # an ally already has Jarvan

    class Stats(FakeStats):
        def counters_against(self, enemy, pos, limit=5):
            return [Counter(203, 0.44, 900), Counter(59, 0.45, 900), Counter(11, 0.46, 900)]

    v = build_view(parse_session(raw), Stats(role_rates={(104, "JUNGLE"): 0.9}))
    assert [c.champion_id for c in v.counters] == [11]
