from PySide6.QtCore import Qt

from lolhelper.champselect.panel import ChampSelectPanel
from lolhelper.champselect.session import ChampSelectView
from lolhelper.champselect.stats import Build, Counter, RunePage

RUNES = RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001))
BUILD = Build(64, "JUNGLE", 0.509, 12345, RUNES, (4, 11), (1101, 2003), (6692, 3071, 6333), (3047,),
              tuple("EQWQQRQWQWRWWEE"))


class Names:
    def champion_name(self, i):
        return {64: "Lee Sin", 104: "Graves", 203: "Kindred", 59: "Jarvan IV"}.get(i, f"#{i}")

    def item_name(self, i):
        return f"item{i}"

    def rune_name(self, i):
        return {8000: "Precision", 8300: "Inspiration", 8010: "Conqueror"}.get(i, f"rune{i}")

    def stat_shard_name(self, i):
        return f"shard{i}"


def panel(qtbot):
    p = ChampSelectPanel()
    qtbot.addWidget(p)
    return p


def all_text(p):
    return "\n".join(w.text() for w in p.findChildren(type(p.status_label)))


def test_shows_counters_and_build(qtbot):
    p = panel(qtbot)
    view = ChampSelectView("JUNGLE", 104, (Counter(203, 0.452, 1234), Counter(59, 0.47, 900)), BUILD)
    p.show_view(view, Names(), None, "")
    text = all_text(p)
    assert "Against: Graves" in text and "Kindred" in text and "54.8%" in text and "1,234 games" in text
    assert "Lee Sin · Jungle · 50.9% WR · 12,345 games" in text
    assert "Precision" in text and "Conqueror" in text and "item6692" in text
    assert "Q > W > E" in text
    assert p.import_button.isEnabled()


def test_no_enemy_laner_message(qtbot):
    p = panel(qtbot)
    p.show_view(ChampSelectView("JUNGLE", None, (), BUILD), Names(), None, "")
    assert "Enemy laner not picked yet" in all_text(p)


def test_import_button_disabled_without_build(qtbot):
    p = panel(qtbot)
    p.show_view(ChampSelectView("JUNGLE", None, (), None), Names(), None, "")
    assert not p.import_button.isEnabled()


def test_stale_data_is_marked(qtbot):
    from dataclasses import replace

    p = panel(qtbot)
    p.show_view(ChampSelectView("JUNGLE", None, (), replace(BUILD, stale=True)), Names(), None, "")
    assert "cached data" in all_text(p)


def test_chooser_emits_page_id(qtbot):
    p = panel(qtbot)
    p.show_view(ChampSelectView("JUNGLE", None, (), BUILD), Names(), [(101, "Ana sayfa"), (102, "Orman")], "")
    assert p.chooser.isVisible() or not p.isVisible()
    assert not p.import_button.isEnabled()
    p.page_combo.setCurrentIndex(1)
    with qtbot.waitSignal(p.page_chosen, timeout=1000) as blocker:
        qtbot.mouseClick(p.choose_button, Qt.MouseButton.LeftButton)
    assert blocker.args == [102]


def test_import_click_emits(qtbot):
    p = panel(qtbot)
    p.show_view(ChampSelectView("JUNGLE", None, (), BUILD), Names(), None, "")
    with qtbot.waitSignal(p.import_all, timeout=1000):
        qtbot.mouseClick(p.import_button, Qt.MouseButton.LeftButton)


def test_place_beside_right_or_inside(qtbot):
    p = panel(qtbot)
    p.resize(320, 500)
    p.place_beside((1920, 360, 3200, 1080), (0, 0, 5120, 1440))
    assert p.x() == 3200 + 8 and p.y() == 360
    p.place_beside((600, 0, 1920, 720), (0, 0, 1920, 1080))
    assert p.x() == 1920 - 320 - 8


def test_panel_is_tall_enough_for_every_line(qtbot):
    p = panel(qtbot)
    p.show_view(ChampSelectView("JUNGLE", 104, (Counter(203, 0.452, 1234),) * 5, BUILD), Names(), None, "ok")
    assert p.height() >= p.layout().totalHeightForWidth(320)
    assert p.status_label.geometry().bottom() <= p.height()
