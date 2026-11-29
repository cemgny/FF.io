from dataclasses import replace

import cv2
import numpy as np
from PySide6.QtCore import Qt

from lolhelper.champselect.ddragon import Champion
from lolhelper.champselect.panel import ChampSelectPanel, view_icon_urls
from lolhelper.champselect.session import ChampSelectView
from lolhelper.champselect.stats import Build, Counter, ItemChoice, RuneChoice, RunePage

RUNES = RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001))
BUILD = Build(64, "JUNGLE", 0.509, 12345, RUNES, (4, 11), (1101, 2003), (6692, 3071, 6333), (3047,),
              tuple("EQWQQRQWQWRWWEE"))
VIEW = ChampSelectView("JUNGLE", 104, (Counter(203, 0.452, 1234), Counter(59, 0.47, 900)), BUILD)


class Names:
    def champion(self, i):
        return {64: Champion(64, "LeeSin", "Lee Sin")}.get(i)

    def champion_name(self, i):
        return {64: "Lee Sin", 104: "Graves", 203: "Kindred", 59: "Jarvan IV"}.get(i, f"#{i}")

    def item_name(self, i):
        return f"item{i}"

    def rune_name(self, i):
        return {8000: "Precision", 8300: "Inspiration", 8010: "Conqueror"}.get(i, f"rune{i}")

    def stat_shard_name(self, i):
        return f"shard{i}"

    def spell_name(self, i):
        return {4: "Flash", 11: "Smite"}.get(i, f"#{i}")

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
        return (f"{key} {slot} ability", f"u:ability:{key}:{slot}")


class Images:
    def __init__(self, path=None):
        self.path = path

    def local(self, url):
        return self.path


def make(qtbot, view=VIEW, choices=None, status="", images=None):
    p = ChampSelectPanel()
    qtbot.addWidget(p)
    p.show_view(view, Names(), images or Images(), choices, status)
    return p


def tips(tiles):
    return [t.toolTip() for t in tiles]


def test_counters_are_icons_with_our_win_rate(qtbot):
    p = make(qtbot)
    assert p.enemy_label.text() == "vs Graves"
    assert [t.caption for t in p.counter_tiles] == ["54.8%", "53.0%"]
    assert "Kindred" in p.counter_tiles[0].toolTip() and "1,234 games" in p.counter_tiles[0].toolTip()


def test_no_enemy_laner_message(qtbot):
    p = make(qtbot, view=replace(VIEW, enemy_laner=None, counters=()))
    assert p.enemy_label.text() == "Enemy laner not picked yet" and p.counter_tiles == []


def test_build_header(qtbot):
    p = make(qtbot)
    assert p.champion_name_label.text() == "Lee Sin"
    assert p.champion_meta_label.text() == "Jungle · 50.9% WR · 12,345 games"


def test_stale_data_is_marked(qtbot):
    p = make(qtbot, view=replace(VIEW, build=replace(BUILD, stale=True)))
    assert "cached data" in p.champion_meta_label.text()


def test_runes_spells_items_skills_as_icons(qtbot):
    p = make(qtbot)
    rune_tips = tips(p.rune_tiles)
    assert len(p.rune_tiles) == 9 and "Conqueror" in rune_tips[0] and "shard5005" in rune_tips[6]
    assert tips(p.spell_tiles) == ["Flash", "Smite"]
    assert tips(p.item_tiles) == ["item1101", "item2003", "item6692", "item3071", "item6333", "item3047"]
    assert [t.caption for t in p.skill_tiles] == ["Q", "W", "E"]
    assert p.skill_tiles[0].toolTip() == "Q · LeeSin Q ability"


def test_placeholder_when_icon_not_downloaded_yet(qtbot):
    p = make(qtbot)
    assert p.spell_tiles[0].has_image is False


def test_real_icon_is_shown(qtbot, tmp_path):
    png = tmp_path / "a.png"
    cv2.imwrite(str(png), np.full((8, 8, 3), 200, np.uint8))
    p = make(qtbot, images=Images(png))
    assert p.spell_tiles[0].has_image is True


def test_import_button_disabled_without_build(qtbot):
    p = make(qtbot, view=replace(VIEW, build=None))
    assert not p.import_button.isEnabled() and p.rune_tiles == []


def test_chooser_emits_page_id(qtbot):
    p = make(qtbot, choices=[(101, "Main"), (102, "Jungle")])
    assert not p.import_button.isEnabled()
    p.page_combo.setCurrentIndex(1)
    with qtbot.waitSignal(p.page_chosen, timeout=1000) as blocker:
        qtbot.mouseClick(p.choose_button, Qt.MouseButton.LeftButton)
    assert blocker.args == [102]


def test_import_click_emits(qtbot):
    p = make(qtbot)
    with qtbot.waitSignal(p.import_all, timeout=1000):
        qtbot.mouseClick(p.import_button, Qt.MouseButton.LeftButton)


def test_view_icon_urls_lists_everything_the_panel_draws():
    urls = set(view_icon_urls(VIEW, Names()))
    assert {"u:champ:104", "u:champ:203", "u:champ:64", "u:rune:8010", "u:shard:5001", "u:spell:11",
            "u:item:6692", "u:ability:LeeSin:Q"} <= urls


def test_place_beside_right_then_left_then_inside(qtbot):
    p = make(qtbot)
    p.place_beside((1920, 360, 3200, 1080), (0, 0, 5120, 1440))
    assert p.x() == 3200 + 8 and p.y() == 360                    # room on the right
    p.place_beside((600, 0, 1920, 720), (0, 0, 1920, 1080))
    assert p.x() == 600 - p.width() - 8                           # no room right, room left
    p.place_beside((100, 0, 1900, 720), (0, 0, 1920, 1080))
    assert p.x() == 1900 - p.width() - 8                          # no room anywhere: inside the right edge


def test_fits_beside_a_1080p_client(qtbot):
    p = make(qtbot)
    p.place_beside((320, 180, 1600, 900), (0, 0, 1920, 1080))     # default 1280x720 client, centred
    assert p.x() + p.width() <= 1920 and p.x() >= 1600


def test_panel_is_tall_enough_for_every_line(qtbot):
    p = make(qtbot, status="ok")
    assert p.height() >= p.layout().totalHeightForWidth(p.width())


def test_panel_has_height_when_shown_with_empty_status_and_grows_while_visible(qtbot):
    p = ChampSelectPanel()
    qtbot.addWidget(p)
    p.show()
    p.show_view(replace(VIEW, build=None), Names(), Images(), None, "")
    small = p.height()
    assert small > 100
    p.show_view(VIEW, Names(), Images(), None, "")
    assert p.height() > small + 150 and p.height() >= p.sizeHint().height()
    p.show_view(replace(VIEW, build=None), Names(), Images(), None, "")
    assert p.height() == small


RUNES2 = RunePage(8100, 8300, (8112, 8139, 8138, 8135, 8304, 8347, 5005, 5008, 5001))
CHOICES_BUILD = replace(
    BUILD,
    rune_choices=(RuneChoice(RUNES, 0.531, 9000, 0.4), RuneChoice(RUNES2, 0.512, 4000, 0.2)),
    core_choices=(ItemChoice((6692, 3071, 6333), 0.54, 5000, 0.3), ItemChoice((3142, 6692, 3071), 0.52, 3000, 0.2),
                  ItemChoice((6610, 3071, 3053), 0.50, 800, 0.06)),
)


def _panel(qtbot):
    p = ChampSelectPanel()
    qtbot.addWidget(p)
    return p


def test_build_options_show_their_win_rates_and_report_clicks(qtbot):
    p = _panel(qtbot)
    p.show_view(replace(VIEW, build=CHOICES_BUILD), Names(), Images(), None, "")
    assert len(p.rune_option_buttons) == 2 and len(p.core_option_buttons) == 3
    assert "53.1%" in p.rune_option_buttons[0].text() and p.rune_option_buttons[0].isChecked()
    with qtbot.waitSignal(p.core_option_chosen, timeout=1000) as blocker:
        p.core_option_buttons[1].click()
    assert blocker.args == [1]
    with qtbot.waitSignal(p.rune_option_chosen, timeout=1000) as blocker:
        p.rune_option_buttons[1].click()
    assert blocker.args == [1]


def test_panel_shows_the_picked_options(qtbot):
    p = _panel(qtbot)
    p.show_view(replace(VIEW, build=CHOICES_BUILD), Names(), Images(), None, "", picked=(1, 1))
    assert p.rune_option_buttons[1].isChecked() and not p.rune_option_buttons[0].isChecked()
    assert "rune8112" in p.rune_tiles[0].toolTip()                     # keystone of the second page
    assert [t.toolTip() for t in p.item_tiles[2:5]] == ["item3142", "item6692", "item3071"]


def test_no_option_buttons_with_a_single_choice(qtbot):
    p = _panel(qtbot)
    p.show_view(VIEW, Names(), Images(), None, "")
    assert p.rune_option_buttons == [] and p.core_option_buttons == []


def test_icons_of_every_option_are_downloaded_too():
    urls = set(view_icon_urls(replace(VIEW, build=CHOICES_BUILD), Names()))
    assert {"u:rune:8112", "u:rune:8135", "u:item:3142", "u:item:6610", "u:item:3053"} <= urls
