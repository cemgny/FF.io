import json
from dataclasses import replace
from pathlib import Path

from lolhelper.champselect.controller import ChampSelectController
from lolhelper.champselect.ddragon import Champion
from lolhelper.config import Settings
from tests.test_importer import BUILD, FakeLcu, pages

FIX = Path(__file__).parent / "fixtures" / "lcu"
SESSION = json.loads((FIX / "session_pick.json").read_text(encoding="utf-8"))
ITEMSETS = json.loads((FIX / "itemsets.json").read_text(encoding="utf-8"))


class FakePanel:
    def __init__(self):
        self.views, self.hidden, self.visible = [], 0, False

    def show_view(self, view, names, images, choices, status, picked=(0, 0)):
        self.views.append((view, choices, status))
        self.picked = picked
        self.images = images

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False
        self.hidden += 1


class FakeStats:
    def __init__(self):
        self.builds = 0
        self.result = BUILD
        self.fail_once = False
        self.last_champion = None

    def role_rate(self, cid, pos):
        return 0.9 if cid == 104 else 0.0

    def main_position(self, cid):
        return "JUNGLE"

    def counters_against(self, enemy, pos, limit=5):
        return []

    def build(self, cid, pos):
        if self.fail_once:
            self.fail_once = False
            raise PermissionError("cache file in use")
        self.builds += 1
        self.last_champion = cid
        return replace(self.result, champion_id=cid)


class FakeStatic:
    version = "16.23.1"

    def champion_icon_url(self, i):
        return f"u:champ:{i}"

    def item_icon_url(self, i):
        return f"u:item:{i}"

    def rune_icon_url(self, i):
        return f"u:rune:{i}"

    def shard_icon_url(self, i):
        return f"u:shard:{i}"

    def spell_icon_url(self, i):
        return f"u:spell:{i}"

    def ability(self, key, slot):
        return (slot, f"u:ability:{key}:{slot}")

    def load(self):
        return True

    def champion(self, cid):
        return Champion(64, "LeeSin", "Lee Sin") if cid == 64 else None


class FakeImages:
    def __init__(self):
        self.prefetched = []

    def prefetch(self, urls):
        self.prefetched += [u for u in urls if u]

    def local(self, url):
        return None


def make(settings=None, lcu=None):
    s = settings or Settings()
    saved = []
    stats = FakeStats()
    lcu = lcu or FakeLcu({
        ("GET", "/lol-perks/v1/pages"): pages(),
        ("GET", "/lol-item-sets/v1/item-sets/222/sets"): (200, ITEMSETS),
    })
    panel = FakePanel()
    images = FakeImages()
    c = ChampSelectController(s, lambda: saved.append(s.rune_page_id), lcu, FakeStatic(), lambda v: stats, panel,
                              run_async=lambda fn: fn(), place=lambda p: None, images=images)
    c.test_images = images
    return c, s, panel, lcu, stats, saved


def test_panel_shown_in_champ_select_and_hidden_after():
    c, _, panel, _, _, _ = make()
    c.on_lcu("ChampSelect", SESSION)
    assert panel.visible and panel.views[-1][0].build == BUILD and panel.views[-1][0].enemy_laner == 104
    c.on_lcu("InProgress", None)
    assert not panel.visible


def test_same_state_not_recomputed():
    c, _, _, _, stats, _ = make()
    c.on_lcu("ChampSelect", SESSION)
    c.on_lcu("ChampSelect", json.loads(json.dumps(SESSION)))
    assert stats.builds == 1


def test_disabled_setting_hides_panel():
    c, _, panel, _, _, _ = make(Settings(champ_select_enabled=False))
    c.on_lcu("ChampSelect", SESSION)
    assert not panel.visible and panel.views == []


def test_import_without_page_shows_chooser_then_imports_after_choice():
    c, s, panel, lcu, _, saved = make()
    c.on_lcu("ChampSelect", SESSION)
    c.on_import_all()
    view, choices, status = panel.views[-1]
    assert choices == [(101, "Ana sayfa"), (102, "Orman"), (103, "Destek")]
    assert [m for m, _, _ in lcu.calls if m != "GET"] == []  # nothing written before the user chose
    c.on_page_chosen(102)
    assert s.rune_page_id == 102 and saved[-1] == 102
    writes = [(m, p) for m, p, _ in lcu.calls if m != "GET"]
    assert ("PUT", "/lol-perks/v1/pages/102") in writes
    assert ("PATCH", "/lol-champ-select/v1/session/my-selection") in writes
    assert ("PUT", "/lol-item-sets/v1/item-sets/222/sets") in writes
    assert panel.views[-1][1] is None
    assert panel.views[-1][2] == "Runes imported · Spells set · Item set imported"


def test_failed_rune_write_keeps_the_page_and_says_so():
    lcu = FakeLcu({
        ("GET", "/lol-perks/v1/pages"): pages(),
        ("PUT", "/lol-perks/v1/pages/102"): (400, None),
        ("GET", "/lol-item-sets/v1/item-sets/222/sets"): (200, ITEMSETS),
    })
    c, s, panel, _, _, _ = make(Settings(rune_page_id=102), lcu)
    c.on_lcu("ChampSelect", SESSION)
    c.on_import_all()
    assert s.rune_page_id == 102
    assert panel.views[-1][2].startswith("Runes could not be imported")
    assert not any(m in ("DELETE", "POST") for m, _, _ in lcu.calls)


def test_runes_are_validated_against_static_data():
    c, s, panel, lcu, _, _ = make(Settings(rune_page_id=102))
    c._static.rune_page_valid = lambda page: False
    c.on_lcu("ChampSelect", SESSION)
    c.on_import_all()
    assert "outdated" in panel.views[-1][2]
    assert not any(m == "PUT" and "perks" in p for m, p, _ in lcu.calls)


def test_deleted_dedicated_page_asks_again():
    c, s, panel, lcu, _, _ = make(Settings(rune_page_id=777))
    c.on_lcu("ChampSelect", SESSION)
    c.on_import_all()
    assert s.rune_page_id == 0
    assert panel.views[-1][1] == [(101, "Ana sayfa"), (102, "Orman"), (103, "Destek")]
    assert not any(m == "PUT" and "pages" in p for m, p, _ in lcu.calls)


def test_import_ignored_without_build():
    c, _, panel, lcu, _, _ = make()
    c.on_import_all()
    assert lcu.calls == [] and panel.views == []


def test_icons_are_downloaded_before_the_view_is_shown():
    c, _, panel, _, _, _ = make()
    c.on_lcu("ChampSelect", SESSION)
    assert "u:champ:64" in c.test_images.prefetched and "u:ability:LeeSin:Q" in c.test_images.prefetched
    assert panel.images is c.test_images


def _deferred():
    jobs = []
    return jobs, jobs.append


def test_one_worker_and_the_latest_state_wins():
    import copy

    jobs, run = _deferred()
    s = Settings()
    panel = FakePanel()
    stats = FakeStats()
    c = ChampSelectController(s, lambda: None, FakeLcu(), FakeStatic(), lambda v: stats, panel,
                              run_async=run, place=lambda p: None, images=FakeImages())
    first = copy.deepcopy(SESSION)
    second = copy.deepcopy(SESSION)
    second["myTeam"][1]["championPickIntent"] = 59
    c.on_lcu("ChampSelect", first)
    c.on_lcu("ChampSelect", second)
    assert len(jobs) == 1  # never two builds at once
    jobs[0]()
    assert panel.views and panel.views[-1][0].build is not None
    assert stats.last_champion == 59


def test_failed_build_is_retried_on_the_next_poll():
    c, _, panel, _, stats, _ = make()
    stats.fail_once = True
    c.on_lcu("ChampSelect", SESSION)
    assert panel.views == []
    c.on_lcu("ChampSelect", SESSION)
    assert panel.views


def test_not_shown_outside_summoners_rift():
    import copy

    c, _, panel, _, _, _ = make()
    aram = copy.deepcopy(SESSION)
    aram["_mapId"] = 12
    c.on_lcu("ChampSelect", aram)
    assert panel.views == [] and not panel.visible
    rift = copy.deepcopy(SESSION)
    rift["_mapId"] = 11
    c.on_lcu("ChampSelect", rift)
    assert panel.visible


def test_panel_hides_when_the_client_is_not_in_front():
    c, _, panel, _, _, _ = make()
    c.on_lcu("ChampSelect", SESSION)
    assert panel.visible
    c.on_focus(False)
    assert not panel.visible
    c.on_focus(True)
    assert panel.visible



def _with_choices():
    from lolhelper.champselect.stats import ItemChoice, RuneChoice, RunePage

    other = RunePage(8100, 8300, (8112, 8139, 8138, 8135, 8304, 8347, 5005, 5008, 5001))
    return replace(BUILD, rune_choices=(RuneChoice(BUILD.runes, 0.53, 9000, 0.4), RuneChoice(other, 0.51, 4000, 0.2)),
                   core_choices=(ItemChoice(BUILD.core, 0.54, 5000, 0.3), ItemChoice((3142, 6692, 3071), 0.52, 3000, 0.2)))


def test_import_uses_the_picked_runes_and_items():
    c, s, panel, lcu, stats, _ = make(Settings(rune_page_id=102))
    stats.result = _with_choices()
    c.on_lcu("ChampSelect", SESSION)
    c.on_rune_option(1)
    c.on_core_option(1)
    assert panel.picked == (1, 1)
    c.on_import_all()
    page = next(b for m, p, b in lcu.calls if (m, p) == ("PUT", "/lol-perks/v1/pages/102"))
    assert page["primaryStyleId"] == 8100 and page["selectedPerkIds"][0] == 8112
    sets = next(b for m, p, b in lcu.calls if (m, p) == ("PUT", "/lol-item-sets/v1/item-sets/222/sets"))
    assert '"3142"' in json.dumps(sets)
    assert c.chosen_core(64) == (3142, 6692, 3071)       # the in-game NEXT ITEMS panel follows this pick


def test_picks_start_over_for_another_champion():
    c, _, panel, _, stats, _ = make()
    stats.result = _with_choices()
    c.on_lcu("ChampSelect", SESSION)
    c.on_core_option(1)
    other = json.loads(json.dumps(SESSION))
    me = next(p for p in other["myTeam"] if p["cellId"] == other["localPlayerCellId"])
    me["championPickIntent"] = 59
    c.on_lcu("ChampSelect", other)
    assert panel.picked == (0, 0) and c.chosen_core(59) is None


def test_out_of_range_picks_are_ignored():
    c, _, panel, _, stats, _ = make()
    stats.result = _with_choices()
    c.on_lcu("ChampSelect", SESSION)
    c.on_core_option(7)
    c.on_rune_option(-1)
    assert panel.picked == (0, 0)
