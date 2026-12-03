"""Claude's post-game review: what is sent, how it is asked, and where the answers show."""

import json
import subprocess
from types import SimpleNamespace

from lolhelper.config import Settings
from lolhelper.postgame.controller import PostGameController
from lolhelper.postgame.history import record_from
from lolhelper.postgame.html import render_html
from lolhelper.postgame.panel import PostGamePanel
from lolhelper.postgame.report import build_all, participant_id
from lolhelper.postgame.review import (SYSTEM, GameReview, Review, Verdict, _place, ask, build_prompt, command,
                                       desktop_claude, facts, find_claude, parse, review_game, system_prompt)
from tests.test_postgame_controller import FakeLcu, FakePanel
from tests.test_postgame_report import GAME, TIMELINE, Info

ME = participant_id(GAME, "puuid-7")        # Graves, jungle
MATE = participant_id(GAME, "puuid-me")     # Morgana, support, same team


def row(pid, **over):
    return {"id": pid, "title": "River tourist", "summary": "A rough one.", "did_well": ["Took grubs at 12:35."],
            "to_fix": ["Died alone at 12:59.", "Low vision."], "fix": "Stop dying alone in the river.",
            "why": "Two deaths with Zaahen there.", "next_game": "Ward the river at 7:30.", **over}


ANSWER = {"verdict": {"headline": "Graves farmed, bot lane donated.", "carried": ME, "carried_why": "Most damage.",
                      "fed": MATE, "fed_why": "Nine deaths."},
          "players": [row(ME), row(MATE, title="Walking ward")]}


def game():
    players = build_all(GAME, TIMELINE, Info())
    return players[ME], players


def done(result=None, code=0, is_error=False, stdout=None):
    body = stdout if stdout is not None else json.dumps({"result": json.dumps(result or ANSWER), "is_error": is_error})
    return SimpleNamespace(returncode=code, stdout=body, stderr="boom")


def test_the_facts_cover_every_player_by_champion_and_never_by_name():
    r, players = game()
    for p in players.values():
        p.name = "SecretSummoner#TR1"
    records = [record_from(r, Info())] * 4
    f, text = facts(r, Info(), records, players), build_prompt(r, Info(), records, players)
    assert len(f["players"]) == 10 and {p["side"] for p in f["players"]} == {"blue", "red"}
    me = next(p for p in f["players"] if p.get("is_me"))
    assert me["id"] == ME and me["champion"] == "Graves" and me["role"] == "JUNGLE" and "jungle" in me
    assert len(me["deaths"]) == r.me.deaths and all(":" in d["time"] and d["where"] for d in me["deaths"])
    assert sum(1 for p in f["players"] if p.get("is_me")) == 1
    assert f["game"]["winner"] in ("blue", "red") and f["game"]["objectives"]
    assert f["recent_games"]["of_player"] == ME and f["recent_games"]["count"] == 4
    assert "SecretSummoner" not in text and "puuid" not in text
    assert len(facts(r, Info())["players"]) == 1                      # alone when no one else is given


def test_places_read_like_the_map():
    assert _place((1000, 1000)) == "blue base" and _place((14000, 14000)) == "red base"
    assert _place((1500, 11000)) == "top lane" and _place((11000, 1500)) == "bot lane"
    assert _place((7500, 7500)) == "mid lane" and _place((5200, 9800)) == "top river"
    assert _place((7600, 3800)) == "blue bot jungle" and _place((7400, 11200)) == "red top jungle"


def test_the_answer_is_read_from_json_even_inside_other_text():
    got = parse("Here you go:\n```json\n" + json.dumps(ANSWER) + "\n```")
    assert got and set(got.players) == {ME, MATE}
    assert got.players[ME] == Review(
        "Stop dying alone in the river.", "Two deaths with Zaahen there.", "Ward the river at 7:30.", "A rough one.",
        ("Took grubs at 12:35.",), ("Died alone at 12:59.", "Low vision."), "River tourist")
    assert got.verdict == Verdict("Graves farmed, bot lane donated.", ME, "Most damage.", MATE, "Nine deaths.")
    assert not parse("no idea") and not parse("[1]") and not parse('{"players": "x"}')
    assert not parse(json.dumps({"players": [{"id": "x", "fix": "a"}, {"fix": "no id"}, {"id": 3}]}))
    long = parse(json.dumps({"players": [row(1, fix="x" * 2000, to_fix=["a"] * 9, did_well="one string")]})).players[1]
    assert len(long.fix) == 600 and len(long.to_fix) == 4 and long.did_well == ("one string",)


def test_a_verdict_only_names_players_that_were_reviewed():
    got = parse(json.dumps({"verdict": {"headline": "gg", "carried": 99, "carried_why": "x", "fed": str(MATE),
                                        "fed_why": "y"}, "players": [row(MATE)]}))
    assert got.verdict == Verdict("gg", None, "", MATE, "y")
    assert parse(json.dumps({"players": [row(MATE)]})).verdict is None


def test_the_tone_is_banter_about_the_play_only():
    assert "banter" in SYSTEM and "never the person" in SYSTEM and "no slurs" in SYSTEM
    assert "who carried and who fed" in SYSTEM


def test_claude_is_asked_without_tools_and_gets_the_game_on_stdin():
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        return done()

    got = ask("the game", "claude.cmd", "sonnet", run)
    cmd, kw = calls[0]
    assert got.players[ME].fix and kw["input"] == "the game" and kw["timeout"] > 0
    assert cmd[:2] == ["claude.cmd", "-p"] and cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd
    assert "--no-session-persistence" in cmd and cmd[-2:] == ["--model", "sonnet"]
    assert cmd[cmd.index("--effort") + 1] == "low"
    assert "--model" not in command("claude")


def test_a_failed_or_missing_claude_means_no_review():
    def timeout(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 1)

    assert not ask("x", "claude", run=lambda cmd, **kw: done(code=1))
    assert not ask("x", "claude", run=lambda cmd, **kw: done(is_error=True))
    assert not ask("x", "claude", run=lambda cmd, **kw: done(stdout="not json"))
    assert not ask("x", "claude", run=timeout)
    ran, (r, players) = [], game()
    assert not review_game(r, Info(), which=lambda name: None, run=lambda *a, **k: ran.append(1),
                           desktop=lambda: None) and not ran


def test_reviews_for_players_who_were_not_in_the_game_are_dropped():
    r, players = game()
    answer = {"verdict": {"headline": "gg", "carried": 77, "carried_why": "x", "fed": MATE, "fed_why": "y"},
              "players": [row(ME), row(MATE), row(77)]}
    got = review_game(r, Info(), players=players, which=lambda name: "claude", run=lambda cmd, **kw: done(answer))
    assert set(got.players) == {ME, MATE} and got.verdict.carried is None and got.verdict.fed == MATE


def test_the_reviews_and_the_verdict_show_on_the_page_and_the_panel(qtbot):
    r, players = game()
    assert "Claude" not in render_html(r, Info(), players)
    got = parse(json.dumps(ANSWER))
    for pid, review in got.players.items():
        players[pid].review = review
    players[ME].review = Review("Fix <this>", "Because", "Do that", "Summary here", ("Good thing",), ("Bad thing",), "Tag")
    r.verdict = got.verdict
    page = render_html(r, Info(), players)
    assert "Claude's verdict" in page and "Graves farmed, bot lane donated." in page
    assert "Carried" in page and "Most damage." in page and "Fed" in page and "Nine deaths." in page
    assert f"href='#p{ME}'" in page and f"href='#p{MATE}'" in page
    assert "Fix &lt;this&gt;" in page and "Next game: Do that" in page and "Summary here" in page
    assert "Good thing" in page and "Bad thing" in page and "“Tag”" in page and "“Walking ward”" in page
    panel = PostGamePanel()
    qtbot.addWidget(panel)
    panel.show_report(r, Info(), None, players)
    assert panel.review_lines == ["Fix <this>", "Next game: Do that"]
    assert panel.verdict_lines[0] == "Graves farmed, bot lane donated."
    assert panel.verdict_lines[1].startswith("Carried: Graves ") and panel.verdict_lines[2].startswith("Fed: Morgana ")
    assert "Claude's verdict" in panel.all_text()


def make(tmp_path, reviewer, **settings):
    panel = FakePanel()
    c = PostGameController(Settings(**settings), FakeLcu(after=1), info_factory=Info, panel=panel,
                           reports_dir=tmp_path / "reports", place=lambda p: None, run_async=lambda fn: fn(),
                           sleep=lambda s: None, reviewer=reviewer)
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    return panel


def test_the_report_comes_first_and_the_reviews_are_added_when_they_arrive(tmp_path):
    asked = []

    def reviewer(report, info, records, model, players, language=""):
        asked.append((len(records), model, report.review, len(players), language))
        return parse(json.dumps({**ANSWER, "players": [row(report.me.participant_id, fix="Fix it"), row(ME)]}))

    panel = make(tmp_path, reviewer, ai_review_enabled=True, ai_review_model="opus")
    assert asked == [(1, "opus", None, 10, "Turkish")] and len(panel.shown) == 2      # shown once, then again with the reviews
    report, path = panel.shown[-1]
    page = path.read_text("utf-8")
    assert report.review.fix == "Fix it" and report.verdict.headline and panel.players[ME].review is not None
    assert "Fix it" in page and "Claude's verdict" in page


def test_no_review_unless_switched_on_and_a_failure_keeps_the_report(tmp_path):
    asked = []
    assert Settings().ai_review_enabled is False
    panel = make(tmp_path, lambda *a, **k: asked.append(a))
    assert not asked and len(panel.shown) == 1

    def broken(*a, **k):
        raise RuntimeError("no claude")

    panel = make(tmp_path, broken, ai_review_enabled=True)
    assert len(panel.shown) == 1 and panel.shown[0][0].review is None
    panel = make(tmp_path, lambda *a, **k: GameReview({}), ai_review_enabled=True)
    assert len(panel.shown) == 1


def test_the_desktop_apps_claude_code_is_the_fallback(tmp_path):
    assert desktop_claude(str(tmp_path)) is None and desktop_claude("") is None
    for ver, build in (("2.1.99", "aaa"), ("2.1.334", "bbb"), ("2.1.330", "ccc")):
        folder = tmp_path / "Claude" / "claude-code" / ver / build
        folder.mkdir(parents=True)
        (folder / "claude.exe").write_bytes(b"")
    (tmp_path / "Claude" / "claude-code" / "2.2.0").mkdir()               # a download that never finished
    newest = desktop_claude(str(tmp_path))
    assert newest.endswith("claude.exe") and "2.1.334" in newest          # by version number, not by spelling
    assert find_claude(lambda name: "C:/npm/claude.cmd", lambda: newest) == "C:/npm/claude.cmd"
    assert find_claude(lambda name: None, lambda: newest) == newest
    used, (r, players) = [], game()
    review_game(r, Info(), which=lambda name: None, desktop=lambda: newest,
                run=lambda cmd, **kw: (used.append(cmd[0]), done())[1])
    assert used == [newest]


def test_the_answers_come_in_the_chosen_language():
    assert Settings().ai_review_language == "Turkish"
    assert system_prompt() == SYSTEM == system_prompt("english") == system_prompt("  ")
    turkish = system_prompt("Turkish")
    assert turkish.startswith(SYSTEM) and "in Turkish" in turkish and "JSON keys in English" in turkish
    seen, (r, players) = [], game()
    review_game(r, Info(), which=lambda name: "claude", language="Turkish",
                run=lambda cmd, **kw: (seen.append(cmd[cmd.index("--system-prompt") + 1]), done())[1])
    assert seen == [turkish]
