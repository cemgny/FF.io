from PySide6.QtCore import QPoint, Qt

from lolhelper.build.panel import DEFAULT_BP, BuildPanel, item_tooltip
from lolhelper.build.rules import Suggestion

SUGS = [Suggestion(3033, "Anti-heal vs Soraka"), Suggestion(3047, "Armor boots vs physical damage"),
        Suggestion(6333, "Core build (50.0% WR)")]


class Names:
    def item_name(self, i):
        return {3033: "Mortal Reminder", 3047: "Plated Steelcaps", 6333: "Death's Dance"}.get(i, f"#{i}")

    def item_cost(self, i):
        return {3033: 3000, 3047: 1200, 6333: 3300}.get(i, 0)

    def item_description(self, i):
        return "35 Attack Damage\n35% Armor Penetration\n\nSepsis: Grievous Wounds." if i == 3033 else "Stats"

    def item_icon_url(self, i):
        return f"u:{i}"


class Images:
    def local(self, url):
        return None


def make(qtbot, sugs=SUGS):
    p = BuildPanel()
    qtbot.addWidget(p)
    p.place((0, 0, 2000, 1000), [], 36)
    p.set_suggestions(sugs, Names(), Images())
    return p


def test_tiles_and_reasons(qtbot):
    p = make(qtbot)
    assert [t.item_id for t in p.tiles] == [3033, 3047, 6333]
    assert [t.reason for t in p.tiles] == ["Anti-heal vs Soraka", "Armor boots vs physical damage", "Core build (50.0% WR)"]


def test_tooltip_has_name_cost_and_description():
    tip = item_tooltip(3033, Names())
    assert "Mortal Reminder" in tip and "3000g" in tip and "Grievous Wounds" in tip
    assert "<br>" in tip  # line breaks kept for a readable tooltip


def test_tiles_carry_the_tooltip(qtbot):
    p = make(qtbot)
    assert "Mortal Reminder" in p.tiles[0].toolTip()


def test_hidden_without_suggestions(qtbot):
    p = make(qtbot)
    p.show()
    p.set_suggestions([], Names(), Images())
    assert not p.isVisible()


def test_default_position_is_upper_right(qtbot):
    p = make(qtbot)
    assert p.x() == round(DEFAULT_BP[0] * 2000 / 10000) and p.y() == round(DEFAULT_BP[1] * 1000 / 10000)
    assert p.x() > 1000 and p.y() < 500


def test_move_mode_saves_bp(qtbot):
    p = make(qtbot)
    start = (p.x(), p.y())
    p.set_move_mode(True)
    qtbot.mousePress(p, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    qtbot.mouseMove(p, QPoint(-95, 55))
    qtbot.mouseRelease(p, Qt.MouseButton.LeftButton, pos=QPoint(-95, 55))
    with qtbot.waitSignal(p.moved, timeout=1000) as blocker:
        p.set_move_mode(False)
    assert blocker.args[0] == [round((start[0] - 100) * 10000 / 2000), round((start[1] + 50) * 10000 / 1000)]


def test_height_fits_the_rows(qtbot):
    p = make(qtbot)
    assert p.height() == p.layout().totalHeightForWidth(p.width()) or p.height() == p.layout().totalSizeHint().height()
    assert p.height() < 3 * 60 + 60


def test_move_mode_takes_focus_and_gives_it_back(qtbot, monkeypatch):
    from lolhelper.build import panel as bp

    calls = []
    monkeypatch.setattr(bp, "_native_windows", lambda: True)
    monkeypatch.setattr(bp.winutil, "exclude_from_capture", lambda h: None)
    monkeypatch.setattr(bp.winutil, "set_no_activate", lambda h, on=True: calls.append(("no_activate", on)))
    monkeypatch.setattr(bp.winutil, "bring_to_front", lambda h: calls.append(("front", h)))
    p = make(qtbot)
    p.set_move_mode(True)
    assert ("no_activate", False) in calls
    assert not (p.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
    qtbot.waitUntil(lambda: ("front", int(p.winId())) in calls, timeout=1000)
    p.set_move_mode(False)
    assert calls[-1] == ("no_activate", True)
    assert p.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus


def test_panel_arrow_keys_nudge_and_enter_locks(qtbot):
    p = make(qtbot)
    p.set_move_mode(True)
    x, y = p.x(), p.y()
    qtbot.keyClick(p, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
    qtbot.keyClick(p, Qt.Key.Key_Down)
    assert (p.x(), p.y()) == (x - 10, y + 1)
    with qtbot.waitSignal(p.finish_requested, timeout=1000):
        qtbot.keyClick(p, Qt.Key.Key_Enter)
