import pytest

from lolhelper.build.controller import BuildController
from lolhelper.champselect.ddragon import StaticData
from lolhelper.champselect.stats import Build, RunePage
from lolhelper.config import Settings
from lolhelper.session import GameSession
from tests.helpers import raw
from tests.test_ddragon import FakeFetch

RUNES = RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001))
LEE = Build(64, "JUNGLE", 0.5, 1000, RUNES, (4, 11), (1101,), (6692, 3071, 6333), (3047,), ())
FULL_AD = [{"itemID": i} for i in (3071, 6333, 3036)]


class FakePanel:
    def __init__(self):
        self.calls, self.placed = [], []

    def set_suggestions(self, sugs, names, images):
        self.calls.append([s.item_id for s in sugs])

    def place(self, client, bp, icon=36):
        self.placed.append(client)

    def set_plan(self, plan):
        self.plan = plan


class FakeImages:
    def __init__(self):
        self.fetched = []

    def fetch(self, url):
        self.fetched.append(url)

    def local(self, url):
        return None


@pytest.fixture
def static(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    return s


def game(enemy_items=(), enemy_key="Soraka"):
    r = raw(900.0)
    r["allPlayers"][0]["rawChampionName"] = "game_character_displayname_LeeSin"
    r["allPlayers"][5]["rawChampionName"] = f"game_character_displayname_{enemy_key}"
    r["allPlayers"][5]["championName"] = enemy_key
    r["allPlayers"][5]["items"] = list(enemy_items)
    r["allPlayers"][6]["rawChampionName"] = "game_character_displayname_Aatrox"
    r["allPlayers"][6]["championName"] = "Aatrox"
    r["allPlayers"][6]["items"] = list(enemy_items)
    return r


def make(static, settings=None):
    panel, images, loads = FakePanel(), FakeImages(), []

    def loader(key, position):
        loads.append(key)
        return LEE

    c = BuildController(settings or Settings(), panel, static, images, base_build_loader=loader, run_async=lambda fn: fn())
    return c, panel, images, loads


def tick(c, raw_game, front=True):
    s = GameSession(Settings())
    s.on_raw(raw_game, now=1.0)
    c.tick(s, (0, 0, 2000, 1000), 1.0, front)


def test_base_build_early_then_counters_when_enemies_have_items(static):
    c, panel, images, loads = make(static)
    tick(c, game())
    assert panel.calls[-1] == [6692, 3047, 3071, 6333] and loads == ["LeeSin"]
    tick(c, game(FULL_AD))
    assert panel.calls[-1][0] in (3033, 6609)
    assert any("3033" in u or "6609" in u for u in images.fetched)


def test_hidden_when_not_in_front_or_disabled(static):
    c, panel, _, _ = make(static)
    tick(c, game(), front=False)
    assert panel.calls[-1] == []
    c, panel, _, _ = make(static, Settings(build_panel_enabled=False))
    tick(c, game())
    assert panel.calls[-1] == []


def test_build_loaded_once_per_champion(static):
    c, _, _, loads = make(static)
    for _ in range(3):
        tick(c, game())
    assert loads == ["LeeSin"]


def test_move_mode_keeps_the_panel_up_even_when_lol_is_not_in_front(static):
    c, panel, _, _ = make(static)
    tick(c, game())
    moves = []
    panel.set_move_mode = moves.append
    c.set_move_mode(True, (0, 0, 2000, 1000))
    tick(c, game(), front=False)
    assert moves == [True] and panel.calls[-1] == [6692, 3047, 3071, 6333]
    c.set_move_mode(False, (0, 0, 2000, 1000))
    tick(c, game(), front=False)
    assert moves == [True, False] and panel.calls[-1] == []


def test_move_mode_ends_by_itself_when_the_game_ends(static):
    ended, panel = [], FakePanel()
    panel.set_move_mode = lambda on: None
    c = BuildController(Settings(), panel, static, FakeImages(), base_build_loader=lambda key, position: LEE,
                        run_async=lambda fn: fn(), on_move_end=lambda: ended.append(1))
    tick(c, game())
    c.set_move_mode(True, (0, 0, 2000, 1000))
    tick(c, game(), front=False)
    assert ended == []
    c.tick(GameSession(Settings()), None, 2.0, False)   # left the match: no game data any more
    assert ended == [1]


def test_move_mode_never_freezes_the_suggestions(static):
    # Move mode once stayed on into the next game and kept showing the last champion's items.
    c, panel, _, loads = make(static)
    panel.set_move_mode = lambda on: None
    tick(c, game())
    before = panel.calls[-1]
    c.set_move_mode(True, (0, 0, 2000, 1000))
    tick(c, game(enemy_items=FULL_AD), front=False)            # enemies bought armour-pen items
    assert panel.calls[-1] != before
    r = game()
    r["allPlayers"][0]["rawChampionName"] = "game_character_displayname_Ahri"
    r["allPlayers"][0]["championName"] = "Ahri"
    tick(c, r, front=False)                                    # next game, another champion
    assert loads[-1] == "Ahri"
