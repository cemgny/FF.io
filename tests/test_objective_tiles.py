import cv2
import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage

from lolhelper.objective_tiles import ObjectiveTiles
from lolhelper.objectives import ObjectiveState

CD = ObjectiveState("dragon", "cooldown", 75.0, 300.0)
UP = ObjectiveState("baron", "up", 0.0, 0.0)


def bright_icon(tmp_path):
    p = tmp_path / "icon.png"
    cv2.imwrite(str(p), np.full((64, 64, 3), 230, np.uint8))
    return {"dragon": p, "baron": p}


def render(w):
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    w.render(img)
    return img


def mean_brightness(img, x0, x1):
    vals = [img.pixelColor(x, y).value() for x in range(x0, x1, 2) for y in range(4, img.height() - 4, 2)
            if img.pixelColor(x, y).alpha() > 0]
    return sum(vals) / max(1, len(vals))


def make(qtbot, tmp_path, states=(CD, UP)):
    w = ObjectiveTiles()
    qtbot.addWidget(w)
    w.place((0, 0, 2000, 1000), [5000, 8000], 44)
    w.set_states(states, bright_icon(tmp_path))
    return w


def test_cooldown_tile_is_darker_than_up_tile(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    img = render(w)
    left, right = w.tile_rect(0), w.tile_rect(1)
    assert mean_brightness(img, left.left(), left.right()) < mean_brightness(img, right.left(), right.right()) - 30


def test_remaining_text_drawn(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    render(w)
    assert w.last_texts == ["1:15", "UP"]


def test_unknown_shows_question_mark(qtbot, tmp_path):
    w = make(qtbot, tmp_path, states=(ObjectiveState("dragon", "unknown", 0, 0), UP))
    render(w)
    assert w.last_texts[0] == "?"


def test_hidden_without_states(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    w.set_states(None, {})
    assert not w.isVisible()


def test_place_uses_default_bp_when_empty(qtbot):
    w = ObjectiveTiles()
    qtbot.addWidget(w)
    w.place((0, 0, 10000, 10000), [], 44)
    assert (w.x(), w.y()) == (5480, 8960)


def test_move_mode_drag_saves_bp(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    assert (w.x(), w.y()) == (1000, 800)
    w.set_move_mode(True)
    assert not w.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    qtbot.mousePress(w, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(w, QPoint(110, -40))
    qtbot.mouseRelease(w, Qt.MouseButton.LeftButton, pos=QPoint(110, -40))
    with qtbot.waitSignal(w.moved, timeout=1000) as blocker:
        w.set_move_mode(False)
    assert blocker.args[0] == [5500, 7500]
    assert w.windowFlags() & Qt.WindowType.WindowTransparentForInput
