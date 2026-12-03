from lolhelper.calls import ObjectiveCalls, PowerSpikes, jungler_away_call, numbers_call, spike_lines
from lolhelper.champselect.session import ChampSelectState, build_view, parse_session
from lolhelper.champselect.stats import Counter
from lolhelper.champselect.team import ban_suggestions, damage_type, team_notes
from lolhelper.config import Settings
from lolhelper.minimap.tracker import JunglerView
from lolhelper.objectives import ObjectiveState
from lolhelper.session import GameSession
from lolhelper.snapshot import parse_snapshot
from tests.helpers import raw

UP_DRAGON = ObjectiveState("dragon", "up", 0.0, 0.0)
BARON_UP = ObjectiveState("baron", "up", 0.0, 0.0)
GRUBS_FAR = ObjectiveState("grubs", "cooldown", 200.0, 480.0)
TOP = (2000.0, 12000.0)
BOT = (12000.0, 2000.0)


def game(t=1300.0, dead=(), levels=None, items=None, kills=()):
    """A raw game: `dead` maps a player name (B1..B5, A1..A5) to its respawn timer."""
    r = raw(t, kills=kills)
    dead = dict(dead)
    for p in r["allPlayers"]:
        name = p["riotIdGameName"]
        if name in dead:
            p["isDead"], p["respawnTimer"] = True, dead[name]
        if levels and name in levels:
            p["level"] = levels[name]
        if items and name in items:
            p["items"] = [{"itemID": i} for i in items[name]]
    return r


def snap_of(r):
    return parse_snapshot(r)


def seen(pos, ago=3.0, status="seen"):
    return JunglerView(status, "LeeSin", pos, ago, 400.0 * ago)


# ---- objective calls ----------------------------------------------------------------------------------

def test_two_more_of_us_alive_and_an_objective_up_is_a_call():
    snap = snap_of(game(dead={"B1": 24.4, "B2": 31.0}))
    assert numbers_call(snap, "ORDER", (UP_DRAGON, BARON_UP)) == "5v3 · 24s · TAKE BARON"
    assert numbers_call(snap, "ORDER", (UP_DRAGON, GRUBS_FAR)) == "5v3 · 24s · TAKE DRAGON"


def test_no_call_without_the_numbers_the_time_or_an_objective():
    assert numbers_call(snap_of(game(dead={"B1": 30.0})), "ORDER", (UP_DRAGON, BARON_UP)) is None        # 5v4
    assert numbers_call(snap_of(game(dead={"B1": 30.0, "B2": 30.0, "A2": 30.0, "A3": 20.0})), "ORDER",
                        (UP_DRAGON, BARON_UP)) is None                                                 # 3v3
    assert numbers_call(snap_of(game(dead={"B1": 6.0, "B2": 30.0})), "ORDER", (UP_DRAGON, BARON_UP)) is None
    nothing_up = (ObjectiveState("dragon", "cooldown", 120.0, 300.0), GRUBS_FAR)
    assert numbers_call(snap_of(game(dead={"B1": 30.0, "B2": 30.0})), "ORDER", nothing_up) is None


def test_baron_needs_a_longer_window_than_a_dragon():
    snap = snap_of(game(dead={"B1": 14.0, "B2": 30.0}))
    assert numbers_call(snap, "ORDER", (UP_DRAGON, BARON_UP)) == "5v3 · 14s · TAKE DRAGON"
    soon = ObjectiveState("dragon", "cooldown", 8.0, 300.0)
    assert numbers_call(snap_of(game(dead={"B1": 25.0, "B2": 30.0})), "ORDER", (soon, GRUBS_FAR)) == \
        "5v3 · 25s · TAKE DRAGON"                                    # spawns while they are still dead


def test_jungler_on_the_other_side_frees_the_objective():
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), seen(TOP), 0.0) == ("dragon", "DRAGON FREE · JUNGLER TOP")
    assert jungler_away_call((ObjectiveState("dragon", "cooldown", 120.0, 300.0), BARON_UP), seen(BOT), 0.0) == \
        ("baron", "BARON FREE · JUNGLER BOT")
    soon = ObjectiveState("dragon", "cooldown", 22.6, 300.0)
    assert jungler_away_call((soon, GRUBS_FAR), seen(TOP), 0.0) == ("dragon", "DRAGON IN 22s · JUNGLER TOP")


def test_jungler_near_the_pit_or_seen_long_ago_frees_nothing():
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), seen(BOT), 0.0) is None
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), seen((7400.0, 7400.0)), 0.0) is None
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), seen(TOP, ago=40.0), 0.0) is None
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), seen(TOP, status="unknown"), 0.0) is None
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), None, 0.0) is None


def test_dead_jungler_frees_it_when_the_timer_is_long_enough():
    dead = JunglerView("dead", "LeeSin", TOP, 0.0, 0.0)
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), dead, 22.0) == ("dragon", "DRAGON FREE · JUNGLER DEAD 22s")
    assert jungler_away_call((UP_DRAGON, GRUBS_FAR), dead, 8.0) is None


def run_calls(settings=None):
    s = settings or Settings()
    shown, played = [], []
    calls = ObjectiveCalls(s, shown.append, played.append)
    session = GameSession(s)
    return s, calls, session, shown, played


def test_a_call_is_raised_once_while_it_stays_true_and_again_after_a_while():
    s, calls, session, shown, played = run_calls()
    session.on_raw(game(t=1300.0, dead={"B1": 40.0, "B2": 40.0}), now=10.0)     # baron is up from 20:00
    assert calls.tick(session, 10.0, True, None) == "5v3 · 40s · TAKE BARON"
    assert calls.tick(session, 10.5, True, None) is None
    assert [a.text for a in shown] == ["5v3 · 40s · TAKE BARON"] and len(played) == 1
    session.on_raw(game(t=1320.0), now=30.0)                                    # they are back
    assert calls.tick(session, 30.0, True, None) is None
    session.on_raw(game(t=1400.0, dead={"B1": 30.0, "B2": 30.0, "B3": 30.0}), now=110.0)
    assert calls.tick(session, 110.0, True, None) == "5v2 · 30s · TAKE BARON"


def test_calls_respect_the_switch_the_focus_and_my_own_death():
    s, calls, session, shown, _ = run_calls(Settings(objective_calls_enabled=False))
    session.on_raw(game(t=1300.0, dead={"B1": 40.0, "B2": 40.0}), now=10.0)
    assert calls.tick(session, 10.0, True, None) is None
    s.objective_calls_enabled = True
    assert calls.tick(session, 10.0, False, None) is None
    session.on_raw(game(t=1300.0, dead={"B1": 40.0, "B2": 40.0, "B3": 40.0, "A1": 30.0}), now=11.0)
    assert calls.tick(session, 11.0, True, None) is None and shown == []


def test_the_jungler_call_reaches_the_screen():
    s, calls, session, shown, _ = run_calls()
    session.on_raw(game(t=400.0), now=10.0)             # first dragon is up from 5:00
    assert calls.tick(session, 10.0, True, seen(TOP)) == "DRAGON FREE · JUNGLER TOP"


# ---- power spikes -------------------------------------------------------------------------------------

class Static:
    COST = {3072: 3400, 6333: 3000, 3047: 1200, 1038: 1300, 3031: 3450, 3094: 2650}

    def item_cost(self, i):
        return self.COST.get(i, 0)

    def item_components(self, i):
        return () if i == 1038 else (1, 2)

    def item_name(self, i):
        return {3072: "Bloodthirster", 6333: "Death's Dance", 3031: "Infinity Edge", 3094: "Rapid Firecannon"}.get(i, "?")


def enemies(r):
    return [p for p in parse_snapshot(r).players if p.team == "CHAOS"]


def test_levels_and_big_items_are_announced_once():
    base, seen_ = spike_lines({}, enemies(game(levels={"B1": 5})), Static())
    assert base == []                                           # first look: a baseline, not news
    lines, seen_ = spike_lines(seen_, enemies(game(levels={"B1": 6}, items={"B2": [3072, 3047, 1038]})), Static())
    assert lines == ["CHAMPB1 HIT 6", "CHAMPB2: BLOODTHIRSTER"]     # boots and components are not spikes
    lines, seen_ = spike_lines(seen_, enemies(game(levels={"B1": 6}, items={"B2": [3072, 3047, 1038]})), Static())
    assert lines == []


def test_a_jump_over_two_levels_and_only_the_first_three_items():
    _, seen_ = spike_lines({}, enemies(game(levels={"B1": 10}, items={"B2": [3072, 6333]})), Static())
    lines, seen_ = spike_lines(seen_, enemies(game(levels={"B1": 16}, items={"B2": [3072, 6333, 3031, 3094]})), Static())
    assert "CHAMPB1 HIT 11" in lines and "CHAMPB1 HIT 16" in lines
    assert [l for l in lines if l.startswith("CHAMPB2")] == ["CHAMPB2: INFINITY EDGE"]      # the third; the fourth is not


def test_spikes_reach_the_feed_with_their_item_and_wait_for_the_game_to_be_in_front():
    s, shown = Settings(), []
    spikes = PowerSpikes(s, Static(), shown.append)
    session = GameSession(s)
    session.on_raw(game(levels={"B1": 5, "B2": 5}), now=10.0)
    spikes.tick(session, 10.0, True)
    session.on_raw(game(levels={"B1": 6, "B2": 6}), now=11.0)
    spikes.tick(session, 11.0, True)
    assert [a.line for a in shown] == ["CHAMPB1 HIT 6", "CHAMPB2 HIT 6"]
    assert (shown[0].text, shown[0].item_id) == ("Level 6", None)
    session.on_raw(game(levels={"B1": 6, "B2": 6}, items={"B2": [3072]}), now=12.0)
    spikes.tick(session, 12.0, False)
    assert len(shown) == 2                                          # alt-tabbed: it waits
    spikes.tick(session, 13.0, True)
    assert (shown[2].champion, shown[2].text, shown[2].item_id) == ("ChampB2", "Bloodthirster", 3072)
    s.power_spike_alerts_enabled = False
    session.on_raw(game(levels={"B1": 11, "B2": 6}, items={"B2": [3072]}), now=20.0)
    spikes.tick(session, 20.0, True)
    assert len(shown) == 3


# ---- champion select: team notes --------------------------------------------------------------------

PROFILES = {
    1: (8, 2, ("Marksman",)), 2: (9, 1, ("Assassin", "Fighter")), 3: (7, 3, ("Fighter", "Tank")),
    4: (2, 9, ("Mage",)), 5: (3, 8, ("Mage", "Support")), 6: (8, 3, ("Fighter",)), 7: (6, 6, ("Assassin",)),
}


def profile(cid):
    return PROFILES.get(cid, (5, 5, ()))


def test_damage_type_from_class_then_ratings():
    assert damage_type(PROFILES[1]) == "AD" and damage_type(PROFILES[4]) == "AP"
    assert damage_type((3, 8, ("Assassin",))) == "AP" and damage_type((8, 3, ("Assassin",))) == "AD"


def test_notes_say_what_the_team_lacks():
    assert team_notes([1, 7, 1], profile) == ("Team is all physical damage: magic damage would help",
                                               "No front line: a tank would help")
    assert team_notes([4, 5, 4], profile) == ("Team is all magic damage: physical damage would help",
                                               "No front line: a tank would help")
    assert team_notes([1, 4, 3], profile) == ()                 # both damage types and a tank
    assert team_notes([2, 6, 4], profile) == ()                 # two fighters hold the front


def test_no_notes_before_three_known_picks():
    assert team_notes([1, 2], profile) == ()
    assert team_notes([1, 2, 99], profile) == ()                # 99 is unknown
    assert team_notes([1, 2, 6], None) == ()


# ---- champion select: ban suggestions ------------------------------------------------------------------

class Stats:
    """My Lee Sin (64) loses to 121 and 107; my Vi (254) loses to 107 and 76."""
    ROWS = {64: [Counter(121, 0.44, 900), Counter(107, 0.46, 1200), Counter(11, 0.52, 800)],
            254: [Counter(107, 0.45, 700), Counter(76, 0.47, 600)],
            99: [Counter(555, 0.30, 5000)]}

    def role_rate(self, cid, pos):
        return {64: 0.9, 254: 0.8, 99: 0.0}.get(cid, 0.0)

    def main_position(self, cid):
        return "JUNGLE"

    def counters_against(self, cid, pos, limit=5):
        return self.ROWS.get(cid, [])[:limit]

    def build(self, cid, pos):
        return None


def state(**kw):
    base = dict(my_champion=0, my_position="jungle", my_spells=(11, 4), summoner_id=1, enemy_champions=(),
                unavailable=(), ally_champions=(), banning=True)
    base.update(kw)
    return ChampSelectState(**base)


def test_bans_are_what_beats_my_pool_most():
    bans = ban_suggestions(state(), "JUNGLE", Stats(), (64, 254, 99))
    assert [b.champion_id for b in bans] == [107, 121, 76]          # 107 beats two of my champions
    worst = bans[0]
    assert worst.versus_id == 254 and abs(worst.win_rate - 0.55) < 1e-9 and worst.games == 700


def test_a_champion_i_do_not_play_in_this_role_does_not_count_and_taken_ones_are_skipped():
    bans = ban_suggestions(state(unavailable=(107,)), "JUNGLE", Stats(), (99, 64, 254))
    assert [b.champion_id for b in bans] == [121, 76]


def test_the_hovered_champion_weighs_most():
    bans = ban_suggestions(state(my_champion=254), "JUNGLE", Stats(), (64,))
    assert bans[0].champion_id == 107 and bans[0].versus_id == 254


def test_the_view_carries_bans_only_while_my_ban_is_still_to_come():
    v = build_view(state(ally_champions=(1, 2, 6)), Stats(), profile, pool=(64, 254))
    assert [b.champion_id for b in v.bans] == [107, 121, 76]
    assert v.team_notes[0].startswith("Team is all physical damage")
    v = build_view(state(banning=False), Stats(), profile, pool=(64, 254))
    assert v.bans == ()


def test_the_session_tells_allies_and_whether_i_still_ban():
    session = {
        "localPlayerCellId": 2,
        "myTeam": [{"cellId": 0, "championId": 0, "championPickIntent": 86, "assignedPosition": "top"},
                   {"cellId": 1, "championId": 103, "championPickIntent": 0, "assignedPosition": "middle"},
                   {"cellId": 2, "championId": 0, "championPickIntent": 64, "assignedPosition": "jungle",
                    "spell1Id": 11, "spell2Id": 4, "summonerId": 222}],
        "theirTeam": [],
        "actions": [[{"type": "ban", "actorCellId": 2, "completed": False, "championId": 0},
                     {"type": "ban", "actorCellId": 7, "completed": True, "championId": 157}]],
    }
    st = parse_session(session)
    assert st.ally_champions == (86, 103) and st.banning is True and st.my_champion == 64
    session["actions"][0][0]["completed"] = True
    assert parse_session(session).banning is False


def test_the_panel_shows_bans_and_team_notes(qtbot):
    from lolhelper.champselect.panel import ChampSelectPanel
    from lolhelper.champselect.session import ChampSelectView
    from lolhelper.champselect.team import Ban
    from tests.test_champ_panel import Images, Names

    p = ChampSelectPanel()
    qtbot.addWidget(p)
    view = ChampSelectView("JUNGLE", None, (), None, ("No front line: a tank would help",),
                           (Ban(107, 64, 0.548, 1200), Ban(121, 64, 0.56, 900)))
    p.show_view(view, Names(), Images(), None, "")
    assert [t.caption for t in p.ban_tiles] == ["54.8%", "56.0%"]
    assert "against your" in p.ban_tiles[0].toolTip() and "1,200 games" in p.ban_tiles[0].toolTip()
    assert [lbl.text() for lbl in p.team_note_labels] == ["No front line: a tank would help"]
    p.show_view(ChampSelectView("JUNGLE", None, (), None), Names(), Images(), None, "")
    assert p.ban_tiles == [] and p.team_note_labels == []


def test_the_team_note_counts_crowd_control():
    keys = {1: "Jinx", 2: "Fiora", 3: "Malphite", 4: "Lux", 5: "Zed", 6: "Graves", 7: "Kayle"}
    key_of = lambda cid: keys.get(cid, "")                                       # noqa: E731
    assert "No crowd control: a pick with a stun or knock-up would help" in team_notes([1, 2, 6], profile, key_of)
    assert not any("crowd control" in n for n in team_notes([1, 3, 4], profile, key_of))
    assert "Little crowd control: one more stun or knock-up would help" in team_notes([1, 2, 6, 3], profile, key_of)
    assert not any("crowd control" in n for n in team_notes([1, 2, 3], profile, key_of))   # one of three: too early
    assert not any("crowd control" in n for n in team_notes([1, 2, 6], profile))           # no names: no guess
