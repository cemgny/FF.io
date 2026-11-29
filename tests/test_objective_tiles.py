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
    w.place((0, 0, 2000, 1000), [0, 8000], 44)   # centre x, 80% down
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


def test_place_uses_default_pos_when_empty(qtbot):
    w = ObjectiveTiles()
    qtbot.addWidget(w)
    w.place((0, 0, 10000, 10000), [], 44)
    assert (w.x(), w.y()) == (5000 + 1700, 8960)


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
    assert blocker.args[0] == [1000, 7500]   # +100 px right of centre, 750 px down, in 1/10000 of 1000 px
    assert w.windowFlags() & Qt.WindowType.WindowTransparentForInput


class FakeTiles:
    def __init__(self):
        self.states, self.placed, self.move = [], [], False

    def set_states(self, states, icons):
        self.states.append(states)

    def place(self, client, bp, px):
        self.placed.append((client, list(bp), px))


class FakeSession:
    def __init__(self, raw_game_time=None):
        from lolhelper.snapshot import parse_snapshot
        from tests.helpers import raw

        self.snapshot = parse_snapshot(raw(raw_game_time)) if raw_game_time is not None else None
        self.state = "active" if self.snapshot else "waiting"

    def game_clock(self, now):
        return None if self.snapshot is None else self.snapshot.game_time + (now - 100.0)


def test_controller_shows_states_only_in_game_and_in_front():
    from lolhelper.config import Settings
    from lolhelper.objective_tiles import ObjectiveTilesController

    tiles = FakeTiles()
    c = ObjectiveTilesController(Settings(), tiles, icons_loader=lambda: {})
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=101.0, lol_in_front=True)
    assert tiles.states[-1][0].remaining == 59  # extrapolated by the game clock
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=101.0, lol_in_front=False)
    assert tiles.states[-1] is None
    c.tick(FakeSession(None), None, now=101.0, lol_in_front=True)
    assert tiles.states[-1] is None


def test_controller_respects_disabled_setting():
    from lolhelper.config import Settings
    from lolhelper.objective_tiles import ObjectiveTilesController

    tiles = FakeTiles()
    c = ObjectiveTilesController(Settings(objective_tiles_enabled=False), tiles, icons_loader=lambda: {})
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=100.0, lol_in_front=True)
    assert tiles.states[-1] is None


def test_controller_retries_missing_icons():
    from lolhelper.config import Settings
    from lolhelper.objective_tiles import ObjectiveTilesController

    calls = []

    def loader():
        calls.append(1)
        return {"dragon": None} if len(calls) == 1 else {"dragon": "p"}

    c = ObjectiveTilesController(Settings(), FakeTiles(), icons_loader=loader, run_async=lambda fn: fn())
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=100.0, lol_in_front=True)
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=110.0, lol_in_front=True)
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=131.0, lol_in_front=True)
    c.tick(FakeSession(240), (0, 0, 2000, 1000), now=170.0, lol_in_front=True)
    assert len(calls) == 2  # retried once after 30 s, then complete


def test_tiles_origin_matches_place(qtbot):
    from lolhelper.objective_tiles import tiles_origin

    w = ObjectiveTiles()
    qtbot.addWidget(w)
    w.place((100, 50, 2100, 1050), [0, 8000], 44)
    assert tiles_origin((100, 50, 2100, 1050), [0, 8000]) == (w.x(), w.y())
    assert tiles_origin((0, 0, 10000, 10000), []) == (6700, 8960)


def test_cooldown_sweep_uncovers_clockwise_from_12_like_league(qtbot, tmp_path):
    w = make(qtbot, tmp_path, states=(ObjectiveState("dragon", "cooldown", 75.0, 100.0), UP))  # a quarter elapsed
    img = render(w)
    r = w.tile_rect(0)
    cx, cy, q = r.center().x(), r.center().y(), r.width() // 4
    top_right = img.pixelColor(cx + q, cy - q).value()
    top_left = img.pixelColor(cx - q, cy - q).value()
    assert top_right > top_left + 40   # the elapsed quarter (12 to 3 o'clock) is already lit
