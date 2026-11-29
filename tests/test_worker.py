import json
from pathlib import Path

import cv2
from PySide6.QtCore import Qt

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


def test_worker_also_reports_minions(qtbot):
    w = VisionWorker(fps=6, grab=FakeGrab())
    w.set_geometry(MinimapGeometry((0, 0, 435, 435)))
    w.set_targets("CHAOS", _t(LABELS["enemies_in_game"]), _t(LABELS["allies"]))
    with qtbot.waitSignal(w.minions, timeout=1000) as blocker:
        w.step()
    t, dots = blocker.args
    assert any(d.team == "ORDER" for d in dots)
