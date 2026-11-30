"""Post-game analysis from the client's match details and timeline (anonymised real ranked game, 29 min)."""

import json
from pathlib import Path

import pytest

from lolhelper.postgame.report import build_report

FIX = Path(__file__).parent / "fixtures" / "postgame"
GAME = json.loads((FIX / "game.json").read_text(encoding="utf-8"))
TIMELINE = json.loads((FIX / "timeline.json").read_text(encoding="utf-8"))


def frame(minute, pid):
    return TIMELINE["frames"][minute]["participantFrames"][str(pid)]


def stats(pid):
    return next(p["stats"] for p in GAME["participants"] if p["participantId"] == pid)


class Info:
    """What the app knows about champions (names, classes, op.gg averages and matchups)."""

    def name(self, cid):
        return {25: "Morgana", 89: "Leona", 104: "Graves", 904: "Zaahen"}.get(cid, f"#{cid}")

    def tags(self, cid):
        return {25: ("Mage", "Support"), 89: ("Tank", "Support"), 104: ("Marksman",)}.get(cid, ())

    def avg_kda(self, cid, role):
        return {(25, "SUPPORT"): 2.5, (104, "JUNGLE"): 2.8}.get((cid, role))

    def matchup(self, cid, role, opp):
        return None


@pytest.fixture
def support():
    return build_report(GAME, TIMELINE, "puuid-me", Info())  # participant 10: Morgana support, won


@pytest.fixture
def jungler():
    return build_report(GAME, TIMELINE, "puuid-7", Info())   # participant 7: Graves jungle, same team


def test_header_and_my_line(support):
    s = stats(10)
    assert support.win and support.queue_id == 420 and support.duration_s == GAME["gameDuration"]
    assert support.me.champion_id == 25 and support.me.role == "SUPPORT"
    assert (support.me.kills, support.me.deaths, support.me.assists) == (s["kills"], s["deaths"], s["assists"])
    assert support.me.cs == s["totalMinionsKilled"] + s["neutralMinionsKilled"]
    team_kills = sum(stats(p)["kills"] for p in range(6, 11))
    assert support.kill_participation == pytest.approx((s["kills"] + s["assists"]) / team_kills)


def test_opponent_is_the_same_role_on_the_other_team(support, jungler):
    assert support.opponent.champion_id == 89 and support.opponent.role == "SUPPORT"
    assert jungler.opponent.champion_id == 904 and jungler.me.role == "JUNGLE"


def test_at_10_and_15_against_the_opponent(support):
    me, opp = frame(10, 10), frame(10, 5)
    assert support.at10.gold == me["totalGold"] - opp["totalGold"]
    assert support.at10.cs == (me["minionsKilled"] + me["jungleMinionsKilled"]) - (opp["minionsKilled"] + opp["jungleMinionsKilled"])
    assert support.at10.level == me["level"] - opp["level"]
    assert support.at15.gold == frame(15, 10)["totalGold"] - frame(15, 5)["totalGold"]


def test_team_gold_difference_per_minute(support):
    minute = 20
    ours = sum(frame(minute, p)["totalGold"] for p in range(6, 11))
    theirs = sum(frame(minute, p)["totalGold"] for p in range(1, 6))
    assert len(support.team_gold_diff) == len(TIMELINE["frames"])
    assert support.team_gold_diff[minute] == ours - theirs


def test_deaths_with_killer_place_and_whether_the_jungler_came(support):
    mine = [e for f in TIMELINE["frames"] for e in f["events"] if e["type"] == "CHAMPION_KILL" and e["victimId"] == 10]
    assert len(support.deaths) == len(mine) == stats(10)["deaths"]
    first = support.deaths[0]
    assert first.time == pytest.approx(mine[0]["timestamp"] / 1000)
    assert first.xy == (mine[0]["position"]["x"], mine[0]["position"]["y"])
    involved = {mine[0]["killerId"], *mine[0]["assistingParticipantIds"]}
    assert first.by_jungler == (2 in involved)                 # participant 2 is their jungler


def test_objectives_in_order_with_side_and_involvement(support):
    kinds = [o.kind for o in support.objectives]
    assert "dragon" in kinds and "tower" in kinds
    assert [o.time for o in support.objectives] == sorted(o.time for o in support.objectives)
    dragon = next(o for o in support.objectives if o.kind == "dragon")
    assert dragon.detail == "Fire" and dragon.ours                # participant 7 (ours) took the first: Fire
    towers_ours = sum(1 for o in support.objectives if o.kind == "tower" and o.ours)
    assert towers_ours == next(t for t in GAME["teams"] if t["teamId"] == 200)["towerKills"]


def test_jungler_gets_a_gank_map_and_camp_counts(jungler):
    s = stats(7)
    assert jungler.jungle.camps == s["neutralMinionsKilled"]
    assert jungler.jungle.opponent_camps == stats(2)["neutralMinionsKilled"]
    assert jungler.jungle.own_camps is None                  # this client no longer splits own / enemy jungle
    assert set(jungler.ganks) <= {"TOP", "MID", "BOT"} and sum(jungler.ganks.values()) >= 1
    early = [t for t in jungler.takedowns if t.time < 900 and t.lane in ("TOP", "MID", "BOT")]
    assert sum(jungler.ganks.values()) == len(early)


def test_no_jungle_section_for_laners(support):
    assert support.jungle is None and support.ganks == {}


def test_praise_and_tips_fit_the_champion_and_role(support, jungler):
    # Morgana support: KDA 3.3 vs a 2.5 average; vision 1.3/min (Leona 1.8) where supports aim for 2.0
    assert any("KDA 3.3" in t and "Morgana supports" in t for t in support.praise)
    assert any(t.startswith("Vision 1.3/min") and "Leona" in t for t in support.tips)
    # Graves jungle: KDA 5.2 vs 2.8, 6.9 CS/min on target
    assert any("Graves junglers" in t for t in jungler.praise)
    assert any("CS/min" in t for t in jungler.praise)
    for r in (support, jungler):
        assert r.praise and r.tips
        assert all(isinstance(t, str) and len(t) < 90 for t in r.praise + r.tips)


def test_notes_stay_generic_without_champion_data():
    r = build_report(GAME, TIMELINE, "puuid-me")
    assert r.praise or r.tips
    assert not any("average for" in t for t in r.praise + r.tips)


def test_unknown_player_gives_no_report():
    assert build_report(GAME, TIMELINE, "puuid-nobody") is None


def test_mixed_signals_at_10_are_not_called_ahead_or_behind(jungler):
    # Graves at 10:00: -282 gold but +18 CS against Zaahen: neither "ahead" nor "behind"
    assert not any("at 10:00" in t for t in jungler.praise + jungler.tips)
    assert all("jungles" not in t for t in jungler.praise + jungler.tips)


def test_a_report_for_every_player_for_the_team_review():
    from lolhelper.postgame.report import build_all

    reports = build_all(GAME, TIMELINE, Info())
    assert sorted(reports) == list(range(1, 11))
    for pid, r in reports.items():
        assert r.me.participant_id == pid and (r.praise or r.tips)
    assert reports[10].name == "Me" and reports[7].name == "Player7"
    assert reports[7].opponent.participant_id == 2 and reports[2].opponent.participant_id == 7   # junglers
