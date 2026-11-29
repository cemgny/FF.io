from PySide6.QtGui import QColor, QImage

from lolhelper.lane.hud import LaneHud, LaneView


def render(w):
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    w.render(img)
    return img


def make(qtbot, view):
    w = LaneHud()
    qtbot.addWidget(w)
    w.place_above((1000, 800), 44, (0, 0, 2560, 1440))
    w.set_view(view)
    return w


def test_texts_for_a_full_view(qtbot):
    w = make(qtbot, LaneView("MID", 12.2, True, "SAFE", ("BACK", "1100g · Phage · catch the next wave")))
    render(w)
    assert w.last_texts == ["NEXT WAVE 0:13 · CANNON", "PUSH SAFE", "BACK", "1100g · Phage · catch the next wave"]


def test_item_ready_and_no_push_read(qtbot):
    w = make(qtbot, LaneView("TOP", 75.0, False, None, ("ITEM", "1300g · B. F. Sword")))
    render(w)
    assert w.last_texts == ["NEXT WAVE 1:15", "PUSH —", "ITEM 1300g · B. F. Sword"]


def test_push_labels(qtbot):
    for state, text in (("RISKY", "PUSH RISKY"), ("INCOMING", "WAVE INCOMING"), ("EVEN", "EVEN WAVE")):
        w = make(qtbot, LaneView("BOT", 5.0, False, state, None))
        render(w)
        assert w.last_texts[1] == text and len(w.last_texts) == 2


def test_hidden_without_view(qtbot):
    w = make(qtbot, LaneView("MID", 5.0, False, None, None))
    assert w.isVisible()
    w.set_view(None)
    assert not w.isVisible()


def test_sits_right_above_the_objective_tiles(qtbot):
    w = make(qtbot, LaneView("MID", 5.0, False, None, None))
    assert (w.x(), w.y()) == (1000, 800 - w.height() - 4)


def test_unknown_push_text(qtbot):
    w = make(qtbot, LaneView("MID", 5.0, False, "UNKNOWN", None))
    render(w)
    assert w.last_texts[1] == "PUSH ? (jungler unknown)"
