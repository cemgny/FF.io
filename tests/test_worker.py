import json
from pathlib import Path

import cv2
from PySide6.QtCore import Qt

from lolhelper.minimap.calibrate import DEFAULT_MINIMAP_BP, CalibrationWindow
from lolhelper.minimap.geometry import MinimapGeometry
from lolhelper.minimap.worker import VisionWorker

FIX = Path(__file__).parent / "fixtures"
LABELS = json.loads((FIX / "minimap" / "labels.json").read_text(encoding="utf-8"))


def _t(names):
    return {n: cv2.imread(str(FIX / "icons" / f"{n.lower()}.png"), cv2.IMREAD_UNCHANGED)[:, :, :3] for n in names}


def _frame():
    l, t, r, b = LABELS["frames"]["mm_185502_7.png"]["rect"]
    return cv2.imread(str(FIX / "minimap" / "mm_185502_7.png"))[t:b, l:r]


class FakeGrab:
    def __init__(self):
        self.calls = []

    def __call__(self, rect):
        self.calls.append(rect)
        return _frame()


def test_worker_idles_without_geometry():
    grab = FakeGrab()
    w = VisionWorker(fps=6, grab=grab)
    w.set_targets("CHAOS", _t(LABELS["enemies_in_game"]), _t(LABELS["allies"]))
    assert w.step() is None and grab.calls == []


def test_worker_idles_without_templates():
    grab = FakeGrab()
    w = VisionWorker(fps=6, grab=grab)
    w.set_geometry(MinimapGeometry((0, 0, 435, 435)))
    assert w.step() is None and grab.calls == []


def test_worker_emits_detect_results(qtbot):
    w = VisionWorker(fps=6, grab=FakeGrab())
    w.set_geometry(MinimapGeometry((0, 0, 435, 435)))
    w.set_targets("CHAOS", _t(LABELS["enemies_in_game"]), _t(LABELS["allies"]))
    with qtbot.waitSignal(w.sightings, timeout=1000) as blocker:
        w.step()
    t, sightings = blocker.args
    assert t > 0 and "Sion" in {s.champion_key for s in sightings if s.team == "CHAOS"}


def test_configure_is_applied_between_frames():
    grab = FakeGrab()
    w = VisionWorker(fps=6, grab=grab)
    w.set_targets("CHAOS", _t(LABELS["enemies_in_game"]), _t(LABELS["allies"]))
    w.set_geometry(MinimapGeometry((10, 20, 445, 455)))
    w.step()
    w.set_geometry(MinimapGeometry((0, 0, 435, 435)))
    w.step()
    assert grab.calls == [(10, 20, 445, 455), (0, 0, 435, 435)]


def test_calibration_drag_then_enter_saves_bp(qtbot):
    win = CalibrationWindow((0, 0, 1000, 500), [])
    qtbot.addWidget(win)
    win.show()
    with qtbot.waitSignal(win.saved, timeout=1000) as blocker:
        qtbot.mousePress(win, Qt.MouseButton.LeftButton, pos=_pt(800, 300))
        qtbot.mouseMove(win, _pt(950, 450))
        qtbot.mouseRelease(win, Qt.MouseButton.LeftButton, pos=_pt(950, 450))
        qtbot.keyClick(win, Qt.Key.Key_Return)
    assert blocker.args[0] == [8000, 6000, 9500, 9000]


def test_calibration_starts_from_default_and_escape_cancels(qtbot):
    win = CalibrationWindow((0, 0, 5120, 1440), [])
    qtbot.addWidget(win)
    assert win.current_bp() == DEFAULT_MINIMAP_BP
    with qtbot.waitSignal(win.cancelled, timeout=1000):
        qtbot.keyClick(win, Qt.Key.Key_Escape)


def _pt(x, y):
    from PySide6.QtCore import QPoint

    return QPoint(x, y)


def test_calibration_box_still_takes_clicks(qtbot):
    # A fully transparent box lets Windows send clicks to the game underneath.
    from PySide6.QtGui import QColor, QImage

    win = CalibrationWindow((0, 0, 1000, 500), [8000, 6000, 9500, 9000])
    qtbot.addWidget(win)
    img = QImage(1000, 500, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    win.render(img)
    assert img.pixelColor(870, 370).alpha() >= 1


def test_calibration_single_click_keeps_the_box(qtbot):
    win = CalibrationWindow((0, 0, 1000, 500), [8000, 6000, 9500, 9000])
    qtbot.addWidget(win)
    win.show()
    qtbot.mouseClick(win, Qt.MouseButton.LeftButton, pos=_pt(870, 370))
    assert win.current_bp() == [8000, 6000, 9500, 9000]


def test_calibration_closed_any_way_reports_cancel(qtbot):
    win = CalibrationWindow((0, 0, 1000, 500), [])
    qtbot.addWidget(win)
    win.show()
    with qtbot.waitSignal(win.cancelled, timeout=1000):
        win.close()


def test_worker_also_reports_minions(qtbot):
    w = VisionWorker(fps=6, grab=FakeGrab())
    w.set_geometry(MinimapGeometry((0, 0, 435, 435)))
    w.set_targets("CHAOS", _t(LABELS["enemies_in_game"]), _t(LABELS["allies"]))
    with qtbot.waitSignal(w.minions, timeout=1000) as blocker:
        w.step()
    t, dots = blocker.args
    assert any(d.team == "ORDER" for d in dots)
