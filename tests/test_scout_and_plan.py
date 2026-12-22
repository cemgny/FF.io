"""Loading-screen scouting and Claude's game plan from champion select."""

import json
from types import SimpleNamespace

from lolhelper.champselect.panel import ChampSelectPanel
from lolhelper.champselect.plan import PlanController, ask_plan, facts, locked, parse
from lolhelper.champselect.session import ChampSelectView, parse_session
from lolhelper.config import Settings
from lolhelper.scout import (LATE_S, ROLES, ScoutController, ScoutLine, ScoutPanel, live_roles, opponent_of, role_text,
                             row_text, scout, streak_of, streak_text, tier_text, with_roles)


# ---- scouting -------------------------------------------------------------------------------------------
def history(results, champion):
    return {"games": {"games": [{"gameCreation": 100 - i, "participants": [{"championId": c, "stats": {"win": w}}]}
                                for i, (w, c) in enumerate(zip(results, champion))]}}


class Lcu:
    def __init__(self):
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        if path == "/lol-gameflow/v1/session":
            return 200, {"gameData": {
                "teamOne": [{"puuid": "e1", "championId": 64, "selectedPosition": "UTILITY"}, {"puuid": "e2", "championId": 0}],
                "teamTwo": [{"puuid": "me", "championId": 104}, {"puuid": "a2", "championId": 25}],
                "playerChampionSelections": [{"puuid": "E2", "championId": 103}]}}
        if path == "/lol-summoner/v1/current-summoner":
            return 200, {"puuid": "me"}
        if path == "/lol-ranked/v1/ranked-stats/me":
            return 200, {"queueMap": {"RANKED_SOLO_5x5": {"tier": "GOLD", "division": "II", "wins": 60, "losses": 40}}}
        if path == "/lol-ranked/v1/ranked-stats/e1":
            return 200, {"queueMap": {"RANKED_SOLO_5x5": {"tier": "MASTER", "division": "I", "wins": 10, "losses": 30}}}
        if path.startswith("/lol-match-history/v1/products/lol/me/"):
            return 200, history([True, True, True, False], [104, 104, 5, 104])
        if path.startswith("/lol-match-history/v1/products/lol/e1/"):
            return 200, history([False, False, True], [64, 1, 1])
        if path.startswith("/lol-ranked/v1/ranked-stats/a2"):
            raise RuntimeError("odd profile")
        return 404, None


def test_everyone_in_the_loading_game_my_team_first():
    lines = scout(Lcu())
    assert [(ln.ally, ln.champion_id) for ln in lines] == [(True, 104), (True, 25), (False, 64), (False, 103)]
    me, mate, enemy, unknown = lines
    assert me.me and me.tier == "Gold II" and (me.wins, me.losses, me.streak, me.champ_games, me.recent) == (60, 40, 3, 3, 4)
    assert enemy.tier == "Master" and enemy.streak == -2 and enemy.champ_games == 1 and not enemy.me
    assert (enemy.role, enemy.role_sure) == ("SUPPORT", True) and (me.role, me.role_sure) == ("", False)
    assert mate == ScoutLine(True, 25) and unknown.tier == "" and unknown.win_rate is None      # unreadable: blank


def test_the_words_in_a_row():
    assert tier_text({"tier": "EMERALD", "division": "IV"}) == "Emerald IV" and tier_text({"tier": "NONE"}) == ""
    assert tier_text({"tier": "CHALLENGER", "division": "I"}) == "Challenger" and tier_text(None) == ""
    assert streak_of([True, True, False]) == 2 and streak_of([False]) == -1 and streak_of([]) == 0
    line = ScoutLine(True, 104, "Gold II", 60, 40, 3, 3, 4)
    assert row_text(line) == ("Gold II", "60% · 100 games", "3 of last 4 on this champion") and streak_text(line) == "W3"
    assert row_text(ScoutLine(False, 1)) == ("Unranked", "no ranked games", "") and streak_text(ScoutLine(False, 1, streak=-1)) == ""
    assert streak_text(ScoutLine(False, 1, streak=-4)) == "L4"


def make_scout(qtbot, **settings):
    panel = ScoutPanel(lambda cid: f"Champ{cid}")
    qtbot.addWidget(panel)
    asked = []
    c = ScoutController(Settings(**settings), None, panel, run_async=lambda fn: fn(),
                        scout_fn=lambda lcu: (asked.append(1), [ScoutLine(True, 104, me=True), ScoutLine(False, 64)])[1])
    return c, panel, asked


def test_the_panel_shows_from_the_loading_screen_until_the_game_is_over(qtbot):
    c, panel, asked = make_scout(qtbot)
    client = (0, 0, 5120, 1440)
    assert not c.tick(client, True, None) and not asked
    c.on_lcu("GameStart")
    c.on_lcu("InProgress")
    assert asked == [1] and len(panel.lines) == 2                         # read once per game
    assert c.tick(client, True, None) and panel.isVisible()
    assert panel.x() + panel.width() < 2560 - 400                         # not over the middle of the screen
    assert c.tick(client, True, 5.0) and c.tick(client, True, 1500.0) and panel.isVisible()
    assert not c.tick(client, False, None) and not c.tick(None, True, None)
    c.on_lcu("EndOfGame")
    assert panel.lines == () and not c.tick(client, True, None)
    c.on_lcu("InProgress")
    assert asked == [1, 1]


class Mouse:
    def __init__(self, c):
        self.c = c

    def click(self, x, y, shift=False):
        for down in (False, True, False):
            self.c.mouse(lambda d=down: (shift, d, (x, y)))

    def press(self, panel, name, **kw):
        r = panel.button_rect(name).center()
        self.click(round(panel.x() + r.x()), round(panel.y() + r.y()), **kw)


def loading(qtbot, **settings):
    c, panel, asked = make_scout(qtbot, **settings)
    c.on_lcu("InProgress")
    c.tick((0, 0, 2560, 1440), True, None)
    return c, panel, asked, Mouse(c)


def test_x_closes_it_for_this_game_and_the_hotkey_brings_it_back(qtbot):
    c, panel, _, mouse = loading(qtbot)
    client = (0, 0, 2560, 1440)
    mouse.click(panel.x() + 50, panel.y() + 80)                           # a click on the rows does nothing
    mouse.press(panel, "close", shift=True)                               # Shift + press is a drag
    assert panel.isVisible()
    mouse.press(panel, "close")
    assert not panel.isVisible() and not c.tick(client, True, 60.0)
    c.on_lcu("Reconnect")                                                 # still the same game
    c.on_lcu("InProgress")
    assert not c.tick(client, True, 300.0)
    c.toggle()
    assert c.tick(client, True, 300.0) and panel.isVisible()
    c.toggle()
    assert not panel.isVisible() and not c.tick(client, True, 301.0)
    c.on_lcu("EndOfGame")
    c.on_lcu("InProgress")
    assert c.tick(client, True, None)                                     # the next game shows it again


def test_the_line_folds_it_to_a_bar_and_a_click_on_the_bar_unfolds_it(qtbot):
    c, panel, _, mouse = loading(qtbot)
    full = panel.size()
    mouse.press(panel, "fold")
    assert panel.folded and panel.isVisible() and panel.height() < 40 and panel.width() < full.width() / 2
    panel.grab()
    mouse.click(panel.x() + 20, panel.y() + 10)
    assert not panel.folded and panel.size() == full


def test_it_sits_where_it_was_dragged_and_stays_on_screen(qtbot):
    c, panel, _, _ = loading(qtbot, scout_bp=[5000, 5000])
    assert (panel.x(), panel.y()) == (1280, 720)
    c._s.scout_bp = [9900, 9900]
    c.tick((0, 0, 2560, 1440), True, None)
    assert panel.x() + panel.width() <= 2560 and panel.y() + panel.height() <= 1440


def test_started_in_the_middle_of_a_game_it_does_not_pop_up(qtbot):
    c, panel, _ = make_scout(qtbot)
    c.on_lcu("InProgress")
    assert not c.tick((0, 0, 2560, 1440), True, LATE_S + 1) and not panel.isVisible()
    c.toggle()
    assert c.tick((0, 0, 2560, 1440), True, LATE_S + 2)


def test_scouting_can_be_switched_off_and_the_plan_shows_under_the_players(qtbot):
    c, panel, asked = make_scout(qtbot, scout_enabled=False)
    c.on_lcu("InProgress")
    assert not asked and not c.tick((0, 0, 1920, 1080), True, None)
    c, panel, _ = make_scout(qtbot)
    c.on_lcu("InProgress")
    before = panel.height()
    c.set_plan((("Win by", "Scale and teamfight"), ("Early", "Start red, gank bot")))
    assert panel.plan[0] == ("Win by", "Scale and teamfight") and panel.height() > before
    panel.grab()                                                          # paints without error


# ---- roles: rows in role order, me against my opponent ----------------------------------------------------
RATES = {64: {"JUNGLE": 0.95, "TOP": 0.02}, 103: {"MID": 0.97}, 222: {"ADC": 0.98}, 12: {"SUPPORT": 0.96},
         114: {"TOP": 0.9, "MID": 0.05}}
ENEMIES = [ScoutLine(False, c) for c in (222, 114, 12, 64, 103)]


def test_enemy_roles_are_worked_out_from_where_the_champions_are_played():
    lines = with_roles([ScoutLine(True, 104, me=True, role="JUNGLE", role_sure=True), *ENEMIES], RATES)
    enemy = [ln for ln in lines if not ln.ally]
    assert [ln.role for ln in enemy] == list(ROLES) and [ln.champion_id for ln in enemy] == [114, 64, 103, 222, 12]
    assert opponent_of(lines).champion_id == 64 and role_text(opponent_of(lines)) == "JNG?" and role_text(lines[0]) == "JNG"


def test_a_reported_role_beats_the_usual_one():
    odd = [ScoutLine(False, 64, role="TOP", role_sure=True), *ENEMIES[:1], *ENEMIES[2:3], *ENEMIES[4:], ENEMIES[1]]
    by_id = {ln.champion_id: ln.role for ln in with_roles(odd, RATES)}
    assert by_id[64] == "TOP" and by_id[103] == "MID" and by_id[114] == "JUNGLE"      # what is left over
    live = with_roles(ENEMIES, RATES, {(False, 64): "MID", (False, 103): "JUNGLE"})
    assert {ln.champion_id: (ln.role, ln.role_sure) for ln in live}[103] == ("JUNGLE", True)


def test_nothing_known_about_roles_leaves_them_blank():
    lines = with_roles([ScoutLine(True, 104, me=True), *ENEMIES])
    assert [ln.champion_id for ln in lines] == [104, 222, 114, 12, 64, 103] and not any(ln.role for ln in lines)
    assert opponent_of(lines) is None and role_text(lines[0]) == ""


def test_the_running_game_replaces_the_estimate(qtbot):
    def player(key, team, position="", smite=False):
        return SimpleNamespace(champion_key=key, team=team, position=position, has_smite=smite)

    me = player("104", "CHAOS", "JUNGLE")
    snap = SimpleNamespace(active_player=me, players=(me, player("64", "ORDER", "TOP"), player("114", "ORDER", smite=True),
                                                      player("nobody", "ORDER", "UTILITY")))
    ids = lambda key: int(key) if key.isdigit() else None   # noqa: E731
    assert live_roles(snap, ids) == {(True, 104): "JUNGLE", (False, 64): "TOP", (False, 114): "JUNGLE"}
    assert live_roles(SimpleNamespace(active_player=None, players=()), ids) == {}

    panel = ScoutPanel(str)
    qtbot.addWidget(panel)
    c = ScoutController(Settings(), None, panel, run_async=lambda fn: fn(), role_rates=lambda champions: RATES,
                        scout_fn=lambda lcu: [ScoutLine(True, 104, me=True, role="JUNGLE", role_sure=True), *ENEMIES])
    c.on_snapshot(snap, ids)                                              # before the lines are there: nothing
    c.on_lcu("InProgress")
    assert opponent_of(panel.lines).champion_id == 64
    c.on_snapshot(snap, ids)
    assert opponent_of(panel.lines).champion_id == 114 and opponent_of(panel.lines).role_sure
    panel.grab()
    c.on_lcu("EndOfGame")
    c.on_lcu("InProgress")
    assert opponent_of(panel.lines).champion_id == 64                     # the last game's positions are forgotten


def test_no_role_data_still_shows_the_panel(qtbot):
    def broken(champions):
        raise RuntimeError("offline")

    panel = ScoutPanel(str)
    qtbot.addWidget(panel)
    c = ScoutController(Settings(), None, panel, run_async=lambda fn: fn(), role_rates=broken, scout_fn=lambda lcu: ENEMIES)
    c.on_lcu("InProgress")
    assert len(panel.lines) == 5


# ---- game plan ------------------------------------------------------------------------------------------
def session(phase="FINALIZATION", picks_done=True, enemies=(64, 103)):
    return {"localPlayerCellId": 1, "timer": {"phase": phase},
            "myTeam": [{"cellId": 1, "championId": 104, "assignedPosition": "jungle"}, {"cellId": 2, "championId": 25}],
            "theirTeam": [{"cellId": 6 + i, "championId": c} for i, c in enumerate(enemies)],
            "actions": [[{"type": "ban", "completed": True, "championId": 9}],
                        [{"type": "pick", "completed": picks_done, "actorCellId": 1}]]}


class Static:
    def champion_name(self, cid):
        return {104: "Graves", 25: "Morgana", 64: "Lee Sin", 103: "Ahri"}.get(cid, f"#{cid}")

    def champion_profile(self, cid):
        return (1, 1, ("Marksman",) if cid == 104 else ("Mage",))


ANSWER = {"win_condition": "Out-scale and win teamfights around Morgana's bindings.", "early_game": "Start red, path to bot.",
          "play_toward": "Bot lane: Morgana sets up easy ganks.", "watch_out": "Lee Sin invades at level 3.",
          "spikes": "You spike at two items; they are stronger before 15 minutes."}


def test_the_draft_is_done_in_finalization_or_when_every_pick_is_made():
    assert locked(session()) and locked(session("BAN_PICK")) and not locked(session("BAN_PICK", picks_done=False))
    assert not locked(None) and not locked({"actions": []})


def test_the_plan_is_asked_with_champions_and_roles_only_and_read_back_as_lines():
    state = parse_session(session())
    f = facts(state, Static())
    assert f["me"] == {"champion": "Graves", "classes": ["Marksman"], "role": "jungle"}
    assert [c["champion"] for c in f["enemy_team"]] == ["Lee Sin", "Ahri"] and f["my_team"][0]["champion"] == "Morgana"
    assert facts(parse_session(session(enemies=())), Static())["enemy_team"].startswith("not shown")
    seen = []

    def run(cmd, **kw):
        seen.append((cmd, kw["input"]))
        return SimpleNamespace(returncode=0, stdout=json.dumps({"result": "Sure:\n" + json.dumps(ANSWER)}), stderr="")

    plan = ask_plan(state, Static(), "claude-opus-5-5", "Turkish", which=lambda n: "claude", run=run)
    cmd, prompt = seen[0]
    assert plan[0] == ("Win by", ANSWER["win_condition"]) and [label for label, _ in plan][-1] == "Spikes" and len(plan) == 5
    assert "Graves" in prompt and cmd[-2:] == ["--model", "claude-opus-5-5"] and cmd[cmd.index("--tools") + 1] == ""
    assert "in Turkish" in cmd[cmd.index("--system-prompt") + 1]
    assert parse("nope") == () and parse('{"early_game": "x"}') == (("Early", "x"),)
    assert ask_plan(state, Static(), which=lambda n: None, desktop=lambda: None, run=run) == () and len(seen) == 1


def make_plan(**settings):
    shown, asked = [], []
    c = PlanController(Settings(**settings), Static(), shown.append, run_async=lambda fn: fn(),
                       asker=lambda state, static, model, language: (asked.append((state.my_champion, model, language)),
                                                                     (("Win by", "x"),))[1])
    return c, shown, asked


def test_one_question_per_finished_draft_and_the_plan_lasts_until_the_game_is_over():
    c, shown, asked = make_plan(ai_plan_enabled=True)
    c.on_lcu("ChampSelect", session("BAN_PICK", picks_done=False))
    assert not asked
    c.on_lcu("ChampSelect", session())
    c.on_lcu("ChampSelect", session())
    assert asked == [(104, "claude-opus-5-5", "Turkish")] and shown == [(("Win by", "x"),)]
    c.on_lcu("InProgress", None)
    assert c.plan and len(shown) == 1                                     # still there for the loading screen
    c.on_lcu("EndOfGame", None)
    assert c.plan == () and shown[-1] == ()
    c, shown, asked = make_plan()
    c.on_lcu("ChampSelect", session())
    assert not asked and Settings().ai_plan_enabled is False              # opt-in


def test_the_plan_shows_in_the_champion_select_panel(qtbot):
    panel = ChampSelectPanel()
    qtbot.addWidget(panel)
    panel.set_plan((("Win by", "Scale"),))                                # before any view: kept for the next one
    view = ChampSelectView(position="JUNGLE", enemy_laner=None, counters=(), build=None)

    class Names(Static):
        def champion_icon_url(self, cid):
            return None

    class Images:
        def local(self, url):
            return None

    panel.show_view(view, Names(), Images(), None, "")
    assert [lbl.text() for lbl in panel.plan_labels] == ["Win by: Scale"]
    panel.set_plan((("Early", "Start red"), ("Watch out", "Lee Sin")))
    assert [lbl.text() for lbl in panel.plan_labels] == ["Early: Start red", "Watch out: Lee Sin"]
    panel.set_plan(())
    assert panel.plan_labels == []
