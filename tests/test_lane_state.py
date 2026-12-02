import pytest

from lolhelper.config import Settings
from lolhelper.lane.minions import MinionDot
from lolhelper.lane.state import (LaneLead, MissTracker, back_advice, gank_ready, jungler_dot, lane_leads, my_lane,
                                  push_read, wave_read,
                                  wave_timer)
from lolhelper.minimap.detect import Sighting
from lolhelper.minimap.tracker import JunglerView
from lolhelper.snapshot import parse_snapshot
from tests.helpers import raw

S = Settings()


def snap_with(position="MIDDLE", t=100.0, events=()):
    r = raw(t, extra_events=events)
    r["allPlayers"][0]["position"] = position  # A1 is the active player
    return parse_snapshot(r)


def test_lane_from_position_and_support_uses_bot():
    assert my_lane(snap_with("TOP"), None) == "TOP"
    assert my_lane(snap_with("MIDDLE"), None) == "MID"
    assert my_lane(snap_with("UTILITY"), None) == "BOT"
    assert my_lane(snap_with("BOTTOM"), None) == "BOT"


def test_support_uses_bot_lane():
    assert my_lane(snap_with("UTILITY"), lambda key: "SUPPORT") == "BOT"


def test_lane_from_main_role_and_jungler_hidden():
    assert my_lane(snap_with(""), lambda key: "ADC") == "BOT"
    assert my_lane(snap_with(""), lambda key: "JUNGLE") is None
    assert my_lane(snap_with("JUNGLE"), lambda key: "MID") is None
    assert my_lane(snap_with(""), None) is None


def test_wave_timer_first_wave_and_cannon():
    ev = [{"EventName": "MinionsSpawning", "EventTime": 30.0}]
    eta, cannon = wave_timer(snap_with(t=40.0, events=ev), "MID", S)
    assert eta == pytest.approx(16.0) and not cannon        # wave 1 reaches mid at 0:56
    eta, cannon = wave_timer(snap_with(t=100.0, events=ev), "MID", S)
    assert eta == pytest.approx(16.0) and cannon            # wave 3 is a cannon wave
    eta, _ = wave_timer(snap_with(t=40.0), "TOP", S)         # no event yet: clock fallback (0:30)
    assert eta == pytest.approx(26.0)


def dots(team, lane_points):
    return [MinionDot(p, team) for p in lane_points]


MID_AT = lambda f: (2300 + f * 10200, 2300 + f * 10200)  # point at progress f on MID (ORDER view)
SAFE_JUNGLER = JunglerView("seen", "Graves", (2000.0, 13000.0), 2.0, 760.0)
UNKNOWN_JUNGLER = JunglerView("unknown", "Graves", (2000.0, 13000.0), 20.0, 7600.0)


def test_no_minions_means_no_push_read():
    assert push_read([], "MID", "ORDER", 1.0, SAFE_JUNGLER) is None


def test_push_needs_our_wave_past_60_percent_with_nothing_ahead():
    wave = dots("ORDER", [MID_AT(0.66), MID_AT(0.64)]) + dots("CHAOS", [MID_AT(0.5)])  # theirs is behind ours
    assert push_read(wave, "MID", "ORDER", 1.0, SAFE_JUNGLER) == "SAFE"
    clash = dots("ORDER", [MID_AT(0.62), MID_AT(0.6)]) + dots("CHAOS", [MID_AT(0.66), MID_AT(0.68)])
    assert push_read(clash, "MID", "ORDER", 1.0, SAFE_JUNGLER) == "EVEN"            # waves meeting: no push
    big = dots("ORDER", [MID_AT(0.62 + i * 0.01) for i in range(6)]) + dots("CHAOS", [MID_AT(0.7)])
    assert push_read(big, "MID", "ORDER", 1.0, SAFE_JUNGLER) == "SAFE"              # ours clearly outnumber
    assert push_read(dots("ORDER", [MID_AT(0.55)]), "MID", "ORDER", 1.0, SAFE_JUNGLER) == "EVEN"


def test_push_safe_needs_visible_laner_and_safe_jungler():
    wave = dots("ORDER", [MID_AT(0.66), MID_AT(0.64)])
    assert push_read(wave, "MID", "ORDER", 1.0, SAFE_JUNGLER) == "SAFE"
    assert push_read(wave, "MID", "ORDER", 6.0, SAFE_JUNGLER) == "RISKY"      # laner not seen recently
    assert push_read(wave, "MID", "ORDER", None, SAFE_JUNGLER) == "RISKY"
    near = JunglerView("seen", "Graves", MID_AT(0.68), 2.0, 760.0)
    assert push_read(wave, "MID", "ORDER", 1.0, near) == "RISKY"
    dead = JunglerView("dead", "Graves", None, 0.0, 0.0)
    assert push_read(wave, "MID", "ORDER", 1.0, dead) == "SAFE"


def test_unknown_jungler_means_unknown_not_risky():
    wave = dots("ORDER", [MID_AT(0.66)])
    assert push_read(wave, "MID", "ORDER", 1.0, UNKNOWN_JUNGLER) == "UNKNOWN"
    assert push_read(wave, "MID", "ORDER", 1.0, None) == "UNKNOWN"


def test_enemy_wave_pushing_in_and_even():
    assert push_read(dots("CHAOS", [MID_AT(0.35)]), "MID", "ORDER", 1.0, SAFE_JUNGLER) == "INCOMING"
    even = dots("ORDER", [MID_AT(0.45)]) + dots("CHAOS", [MID_AT(0.5)])
    assert push_read(even, "MID", "ORDER", 1.0, SAFE_JUNGLER) == "EVEN"


def test_push_read_from_red_side():
    wave = dots("CHAOS", [MID_AT(0.34)]) + dots("ORDER", [MID_AT(0.45)])  # we are CHAOS, pushing down
    assert push_read(wave, "MID", "CHAOS", 1.0, JunglerView("dead", "X", None, 0, 0)) == "SAFE"


def name(i):
    return {1036: "Long Sword", 3044: "Phage", 3071: "Black Cleaver"}.get(i, f"#{i}")


def test_gold_alone_is_item_ready_not_back():
    assert back_advice(0.9, 0.8, "MID", (3044, 1100), "EVEN", 20.0, S, False, name) == ("ITEM", "1100g · Phage")


def test_low_hp_needs_a_reason_to_go_back():
    kind, reason = back_advice(0.2, 0.9, "MID", None, "EVEN", 20.0, S, True, name)
    assert kind == "BACK" and reason.startswith("Low HP, jungler missing")
    assert back_advice(0.2, 0.9, "MID", None, "EVEN", 20.0, S, False, name) is None    # low but safe, no gold
    kind, reason = back_advice(0.9, 0.1, "MID", (3044, 1100), "EVEN", 20.0, S, False, name)
    assert kind == "BACK" and reason.startswith("Low mana")
    assert back_advice(0.9, None, "MID", None, None, 20.0, S, False, name) is None     # energy user, healthy


def test_pushed_wave_with_a_meaningful_buy_is_back():
    assert back_advice(0.9, 0.9, "MID", (3044, 1100), "SAFE", 20.0, S, False, name)[0] == "BACK"
    assert back_advice(0.9, 0.9, "MID", (1036, 350), "SAFE", 20.0, S, False, name)[0] == "ITEM"   # 350 g: not worth it


def test_back_timing_through_the_wave_timer():
    ev = [{"EventName": "MinionsSpawning", "EventTime": 30.0}]
    eta_early, _ = wave_timer(snap_with(t=60.0, events=ev), "MID", S)   # next wave reaches mid in 26 s
    kind, reason = back_advice(0.9, 0.9, "MID", (3044, 1100), "SAFE", eta_early, S, False, name)
    assert "catch the next wave" in reason
    eta_late, _ = wave_timer(snap_with(t=80.0, events=ev), "MID", S)    # 6 s
    kind, reason = back_advice(0.9, 0.9, "MID", (3044, 1100), "SAFE", eta_late, S, False, name)
    assert "miss 1 wave" in reason
    eta_top, _ = wave_timer(snap_with(t=40.0, events=ev), "TOP", S)     # 26 s for TOP
    assert "catch the next wave" in back_advice(0.9, 0.9, "TOP", (3044, 1100), "SAFE", eta_top, S, False, name)[1]


def sighting(key, xy, team="CHAOS"):
    return Sighting(key, team, xy, 0.95)


LANERS = {"Zed": "MID"}
MID_POINT = MID_AT(0.5)


def test_miss_fires_once_until_seen_again():
    m = MissTracker()
    assert m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set()) == []
    alerts = []
    for i in range(1, 22):                       # frames twice a second, Zed gone, ally still in mid
        alerts += m.update(200.0 + i * 0.5, [], LANERS, {"MID": True}, set())
    assert alerts == ["MID"]
    assert m.update(211.0, [], LANERS, {"MID": True}, set()) == []
    m.update(211.5, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    again = []
    for i in range(1, 22):
        again += m.update(211.5 + i * 0.5, [], LANERS, {"MID": True}, set())
    assert again == ["MID"]


def test_no_miss_without_ally_vision():
    m = MissTracker()
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": False}, set())
    assert m.update(215.0, [], LANERS, {"MID": False}, set()) == []


def test_no_miss_before_130_or_when_dead_or_seen_outside_lane():
    m = MissTracker()
    m.update(60.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    assert m.update(85.0, [], LANERS, {"MID": True}, set()) == []
    m = MissTracker()
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    assert m.update(215.0, [], LANERS, {"MID": True}, {"Zed"}) == []
    m = MissTracker()
    m.update(200.0, [sighting("Zed", (2000.0, 12000.0))], LANERS, {"MID": True}, set())  # roaming already
    assert m.update(215.0, [], LANERS, {"MID": True}, set()) == []


def unknown_ring(xy, team="CHAOS"):
    return Sighting("", team, xy, 0.0)


ALLY_MID = Sighting("Ally", "ORDER", MID_AT(0.33), 0.95)  # in mid, not on top of Zed


def run(m, frames, laners=LANERS, ally=None):
    """frames: list of (time, sightings, ally_in_lane). Returns all alerts."""
    out = []
    for t, sights, ally_flag in frames:
        out += m.update(t, sights, laners, {"MID": ally_flag} if ally is None else ally, set())
    return out


def test_hidden_under_another_icon_is_not_missing():
    m = MissTracker()
    frames = [(200.0, [sighting("Zed", MID_POINT), ALLY_MID], True)]
    frames += [(200.0 + i * 0.5, [unknown_ring((MID_POINT[0] + 300, MID_POINT[1])), ALLY_MID], True) for i in range(1, 40)]
    assert run(m, frames) == []


def test_ally_leaving_at_the_same_moment_disarms():
    m = MissTracker()
    frames = [(200.0, [sighting("Zed", MID_POINT), ALLY_MID], True)]
    frames += [(200.0 + i * 0.5, [], False) for i in range(1, 30)]   # I recalled: no vision any more
    assert run(m, frames) == []


def test_gap_in_frames_pauses_the_unseen_clock():
    m = MissTracker()
    frames = [(200.0, [sighting("Zed", MID_POINT), ALLY_MID], True), (200.5, [ALLY_MID], True)]
    frames += [(215.0, [ALLY_MID], True)]                               # 14.5 s without frames (alt-tab)
    frames += [(215.0 + i * 0.5, [ALLY_MID], True) for i in range(1, 18)]
    alerts = run(m, frames)
    assert alerts == []
    assert run(m, [(225.5, [ALLY_MID], True)]) == ["MID"]


def test_support_gets_its_own_label():
    m = MissTracker()
    laners = {"Sona": "SUP"}
    bot = (8000.0, 1100.0)
    ally_bot = Sighting("Ally", "ORDER", (5500.0, 1100.0), 0.95)
    frames = [(200.0, [sighting("Sona", bot), ally_bot], True)]
    frames += [(200.0 + i * 0.5, [ally_bot], True) for i in range(1, 22)]
    assert run(m, frames, laners=laners, ally={"BOT": True}) == ["SUP"]


# ---- status dots: one coloured dot per enemy role next to the objective tiles ----------------------------

def test_dot_is_none_until_seen_then_ok_then_miss_after_the_window():
    m = MissTracker(min_unseen_s=10.0)
    assert m.status("Zed", 200.0, dead=False) == "none"
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    assert m.status("Zed", 200.0, dead=False) == "ok"
    for i in range(1, 20):
        m.update(200.0 + i * 0.5, [], LANERS, {"MID": True}, set())
    assert m.status("Zed", 209.5, dead=False) == "ok"
    m.update(210.0, [], LANERS, {"MID": True}, set())
    assert m.status("Zed", 210.0, dead=False) == "miss"


def test_dot_dead_wins_even_without_fresh_frames():
    m = MissTracker()
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    assert m.status("Zed", 201.0, dead=True) == "dead"
    assert m.status("Zed", 260.0, dead=True) == "dead"


def test_dot_turns_orange_after_roaming_out_of_lane_for_the_window():
    m = MissTracker(min_unseen_s=10.0)
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    m.update(201.0, [sighting("Zed", (2000.0, 12000.0))], LANERS, {"MID": True}, set())   # visible, top side
    for i in range(1, 19):
        m.update(201.0 + i * 0.5, [sighting("Zed", (2000.0, 12000.0))], LANERS, {"MID": True}, set())
    assert m.status("Zed", 210.0, dead=False) == "miss"   # out of his lane for 10 s, though visible
    m.update(210.5, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    assert m.status("Zed", 210.5, dead=False) == "ok"     # back in lane


def test_dot_stays_green_while_hidden_under_another_icon():
    m = MissTracker()
    m.update(200.0, [sighting("Zed", MID_POINT), ALLY_MID], LANERS, {"MID": True}, set())
    for i in range(1, 40):
        m.update(200.0 + i * 0.5, [unknown_ring((MID_POINT[0] + 300, MID_POINT[1])), ALLY_MID], LANERS,
                 {"MID": True}, set())
    assert m.status("Zed", 219.5, dead=False) == "ok"


def test_dot_gap_in_frames_does_not_turn_orange():
    m = MissTracker()
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    m.update(215.0, [], LANERS, {"MID": True}, set())   # 15 s without frames (alt-tab)
    assert m.status("Zed", 215.0, dead=False) == "ok"


def test_dot_is_none_when_frames_stop_coming():
    m = MissTracker()
    m.update(200.0, [sighting("Zed", MID_POINT)], LANERS, {"MID": True}, set())
    assert m.status("Zed", 203.0, dead=False) == "none"   # tracking stalled: no fresh information


@pytest.mark.parametrize("view, expected", [
    (None, "none"),
    (JunglerView("never", "Graves", None, 0.0, 0.0), "none"),
    (JunglerView("dead", "Graves", None, 0.0, 0.0), "dead"),
    (JunglerView("visible", "Graves", (7000.0, 7000.0), 0.0, 0.0), "ok"),
    (JunglerView("seen", "Graves", (7000.0, 7000.0), 3.0, 1140.0), "ok"),
    (JunglerView("seen", "Graves", (7000.0, 7000.0), 12.0, 4560.0), "miss"),
    (JunglerView("unknown", "Graves", (7000.0, 7000.0), 30.0, 11400.0), "miss"),
])
def test_jungler_dot(view, expected):
    assert jungler_dot(view, fresh_s=10.0) == expected


# ---- wave position per lane and the gank read (for junglers) -------------------------------------------

def mdot(f, team, lane_at=MID_AT):
    return MinionDot(lane_at(f), team)


def test_wave_read_none_without_minions():
    assert wave_read([], "MID", "ORDER") is None


def test_enemy_wave_deep_in_our_half_is_pushed_to_us():
    w = wave_read([mdot(0.30, "CHAOS"), mdot(0.33, "CHAOS"), mdot(0.25, "ORDER")], "MID", "ORDER")
    assert w.pushed_to_us and w.pos < 0.4


def test_waves_meeting_in_the_middle_are_not_pushed():
    w = wave_read([mdot(0.48, "ORDER"), mdot(0.52, "CHAOS")], "MID", "ORDER")
    assert not w.pushed_to_us and 0.45 < w.pos < 0.55


def test_our_wave_pushing_sits_on_their_side():
    w = wave_read([mdot(0.75, "ORDER"), mdot(0.72, "ORDER")], "MID", "ORDER")
    assert not w.pushed_to_us and w.pos > 0.7


def test_wave_read_from_the_red_side():
    w = wave_read([mdot(0.70, "ORDER"), mdot(0.66, "ORDER")], "MID", "CHAOS")   # blue wave deep on red's half
    assert w.pushed_to_us and w.pos < 0.4


def test_minions_of_other_lanes_are_ignored():
    assert wave_read([MinionDot((1100.0, 9000.0), "CHAOS")], "MID", "ORDER") is None


@pytest.mark.parametrize("statuses, expected", [
    (["ok"], True),
    (["miss"], False),            # he may be on his way to you: no gank call
    (["dead"], False),            # nobody to gank
    (["none"], False),
    (["ok", "dead"], True),       # bot: ADC there, support dead -> even better
    (["ok", "miss"], False),      # support unaccounted for
])
def test_gank_ready_needs_the_wave_on_our_side_and_the_laners_accounted_for(statuses, expected):
    pushed = wave_read([mdot(0.30, "CHAOS")], "MID", "ORDER")
    assert gank_ready(pushed, statuses) is expected


def test_no_gank_when_the_wave_is_not_on_our_side():
    even = wave_read([mdot(0.48, "ORDER"), mdot(0.52, "CHAOS")], "MID", "ORDER")
    assert gank_ready(even, ["ok"]) is False and gank_ready(None, ["ok"]) is False


# ---- gank priority: how each of our laners stands against theirs --------------------------------------

class Costs:
    def item_cost(self, i):
        return {3071: 3000, 3044: 1100, 1055: 450, 3006: 1100, 2003: 50}.get(i, 0)


def lead_snap(edit):
    r = raw(600.0)
    positions = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
    for i, p in enumerate(r["allPlayers"]):
        p["position"] = positions[i % 5]
        p["level"] = 8
    edit(r["allPlayers"])
    return parse_snapshot(r)


def test_lane_leads_compare_each_role():
    def edit(players):
        players[0].update(level=9, items=[{"itemID": 3071}])          # our TOP: a level and 3000 g of items up
        players[5].update(items=[{"itemID": 1055}, {"itemID": 2003}])  # their TOP: 500 g
        players[2].update(level=7)                                    # our MID a level down
        players[3].update(items=[{"itemID": 3006}])                   # our ADC: boots
        players[9].update(level=10)                                   # their support two levels up
    leads = lane_leads(lead_snap(edit), Costs())
    assert leads["TOP"] == LaneLead(1.0, 2500)
    assert leads["MID"] == LaneLead(-1.0, 0)
    assert leads["BOT"] == LaneLead(-1.0, 1100)        # the duo: levels averaged, items summed
    assert leads["JNG"] == LaneLead(0.0, 0)


def test_no_lead_where_roles_are_unknown():
    def edit(players):
        for p in players:
            p["position"] = ""
    assert lane_leads(lead_snap(edit), Costs()) == {}


def test_a_jungler_without_a_position_is_found_by_smite():
    def edit(players):
        players[1]["position"] = "NONE"
        players[1]["summonerSpells"] = {"a": {"rawDisplayName": "GeneratedTip_SummonerSpell_SummonerSmite_DisplayName"}}
        players[1]["level"] = 10
    assert lane_leads(lead_snap(edit), Costs())["JNG"] == LaneLead(2.0, 0)


def test_mirror_match_ally_does_not_count_as_the_enemy_laner():
    m = MissTracker()
    ally_zed = Sighting("Zed", "ORDER", (2000.0, 2000.0), 0.95)   # our own Zed, far from mid
    out = m.update(200.0, [sighting("Zed", MID_POINT), ALLY_MID], LANERS, {"MID": True}, set(), "CHAOS")
    for i in range(1, 60):
        out += m.update(200.0 + i * 0.5, [ally_zed, ALLY_MID], LANERS, {"MID": True}, set(), "CHAOS")
    assert out == ["MID"]


def test_an_ally_standing_close_does_not_silence_miss_forever():
    m = MissTracker()
    close_ally = Sighting("Ally", "ORDER", (MID_POINT[0] - 1200, MID_POINT[1] - 400), 0.95)
    out = m.update(200.0, [sighting("Zed", MID_POINT), close_ally], LANERS, {"MID": True}, set(), "CHAOS")
    for i in range(1, 80):
        out += m.update(200.0 + i * 0.5, [close_ally], LANERS, {"MID": True}, set(), "CHAOS")
    assert out == ["MID"]


def test_an_unrecognised_icon_there_still_keeps_it_quiet_with_the_team_known():
    m = MissTracker()
    out = m.update(200.0, [sighting("Zed", MID_POINT), ALLY_MID], LANERS, {"MID": True}, set(), "CHAOS")
    for i in range(1, 40):
        out += m.update(200.0 + i * 0.5, [unknown_ring((MID_POINT[0] + 300, MID_POINT[1])), ALLY_MID], LANERS,
                        {"MID": True}, set(), "CHAOS")
    assert out == []
