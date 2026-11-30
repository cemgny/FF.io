import json
from pathlib import Path

from lolhelper.config import Settings
from lolhelper.postgame.controller import PostGameController
from tests.test_postgame_report import Info

FIX = Path(__file__).parent / "fixtures" / "postgame"
GAME = json.loads((FIX / "game.json").read_text(encoding="utf-8"))
TIMELINE = json.loads((FIX / "timeline.json").read_text(encoding="utf-8"))
NEW, OLD = GAME["gameId"], 999


class FakeLcu:
    """Match history shows the old game until `after` reads, then the new one."""

    def __init__(self, after=0):
        self.after, self.history_reads, self.calls = after, 0, []

    def get(self, path):
        self.calls.append(path)
        if path == "/lol-summoner/v1/current-summoner":
            return 200, {"puuid": "puuid-me"}
        if path.startswith("/lol-match-history/v1/products/lol/current-summoner/matches"):
            self.history_reads += 1
            newest = NEW if self.history_reads > self.after else OLD
            return 200, {"games": {"games": [{"gameId": newest, "gameCreation": 0}]}}
        if path == f"/lol-match-history/v1/games/{NEW}":
            return 200, GAME
        if path == f"/lol-match-history/v1/game-timelines/{NEW}":
            return 200, TIMELINE
        return 404, None


class FakePanel:
    def __init__(self):
        self.shown, self.visible = [], False

    def show_report(self, report, info, path, players=None):
        self.shown.append((report, path))
        self.players = players
        self.visible = True

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False


def make(tmp_path, lcu=None, settings=None):
    panel, opened = FakePanel(), []
    c = PostGameController(settings or Settings(), lcu or FakeLcu(), info_factory=Info, panel=panel,
                           reports_dir=tmp_path / "reports", place=lambda p: None, run_async=lambda fn: fn(),
                           open_url=opened.append, sleep=lambda s: None)
    return c, panel, opened


def test_report_after_the_game_ends(tmp_path):
    lcu = FakeLcu(after=1)                       # the first history read (during the game) still shows the old game
    c, panel, _ = make(tmp_path, lcu)
    c.on_lcu("InProgress", None)
    c.on_lcu("WaitingForStats", None)
    assert panel.visible and len(panel.shown) == 1
    report, path = panel.shown[0]
    assert report.game_id == NEW and path.exists() and path.suffix == ".html" and "Morgana" in path.read_text("utf-8")


def test_waits_until_the_new_game_shows_up_in_history(tmp_path):
    lcu = FakeLcu(after=4)                       # history lags a few reads behind the end of the game
    c, panel, _ = make(tmp_path, lcu)
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    assert len(panel.shown) == 1 and lcu.history_reads >= 5


def test_one_report_per_game(tmp_path):
    c, panel, _ = make(tmp_path, FakeLcu(after=1))
    c.on_lcu("InProgress", None)
    c.on_lcu("PreEndOfGame", None)
    c.on_lcu("WaitingForStats", None)
    c.on_lcu("EndOfGame", None)
    assert len(panel.shown) == 1 and len(list((tmp_path / "reports").glob("*.html"))) == 1


def test_no_report_when_turned_off(tmp_path):
    lcu = FakeLcu(after=1)
    c, panel, _ = make(tmp_path, lcu, Settings(postgame_report_enabled=False))
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    assert panel.shown == [] and not any("game-timelines" in p for p in lcu.calls)


def test_panel_goes_away_when_the_next_game_starts(tmp_path):
    c, panel, _ = make(tmp_path, FakeLcu(after=1))
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    c.on_lcu("ChampSelect", None)
    assert not panel.visible


def test_full_report_and_last_report_open_the_saved_page(tmp_path):
    c, panel, opened = make(tmp_path, FakeLcu(after=1))
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    c.open_report()
    assert opened == [panel.shown[0][1]]
    assert c.last_report() == panel.shown[0][1]
    c2, _, opened2 = make(tmp_path)                # a fresh start finds the saved report on disk
    c2.open_last_report()
    assert opened2 == [panel.shown[0][1]]


def test_no_report_when_history_never_updates(tmp_path):
    c, panel, _ = make(tmp_path, FakeLcu(after=10_000))
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    assert panel.shown == []


def test_every_players_report_goes_to_the_panel_and_the_page(tmp_path):
    c, panel, _ = make(tmp_path, FakeLcu(after=1))
    c.on_lcu("InProgress", None)
    c.on_lcu("EndOfGame", None)
    assert sorted(panel.players) == list(range(1, 11))
    html = panel.shown[0][1].read_text("utf-8")
    assert all(f'id="p{pid}"' in html for pid in range(1, 11))
