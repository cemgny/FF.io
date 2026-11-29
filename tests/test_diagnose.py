from types import SimpleNamespace

import numpy as np

from lolhelper.config import Settings
from lolhelper.diagnose import diagnose
from lolhelper.minimap.calibrate import DEFAULT_MINIMAP_BP
from lolhelper.minimap.detect import Sighting
from tests.helpers import raw

CLIENT = (0, 0, 5120, 1440)


def run(settings, game=None, hwnd=11, saved=None):
    calls = {}

    def detect(img, geom, team, enemy_t, ally_t):
        calls["detect"] = (img.shape, geom.rect, team, sorted(enemy_t))
        return [Sighting("ChampB1", "CHAOS", (5000.0, 5000.0), 0.93), Sighting("", "ORDER", (100.0, 100.0), 0.0)], [1, 2]

    lines = diagnose(
        settings, "cache", find_window=lambda: hwnd, client_rect=lambda h: CLIENT, foreground=lambda: hwnd,
        fetch_game=lambda: game, icon=lambda key, skin: [np.zeros((4, 4, 4), np.uint8)],
        grab=lambda rect: np.zeros((rect[3] - rect[1], rect[2] - rect[0], 3), np.uint8), detect=detect,
        save_png=(lambda path, img: saved.append(path)) if saved is not None else None)
    return lines, calls


def test_reports_what_the_tracker_would_see():
    saved = []
    lines, calls = run(Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP)), game=raw(300.0), saved=saved)
    text = "\n".join(lines)
    assert "(4663, 982, 5098, 1417)" in text and "2 icon rings, 1 recognised" in text
    assert "seen ChampB1 CHAOS" in text and calls["detect"][2] == "CHAOS"
    assert saved and saved[0].name == "diagnose_minimap.png"


def test_says_what_is_missing():
    lines, _ = run(Settings(), hwnd=None)
    assert "NOT FOUND" in lines[0]
    lines, calls = run(Settings(minimap_rect_bp=[]), game=raw(300.0))
    assert any("NOT CALIBRATED" in ln for ln in lines) and "detect" not in calls
    lines, _ = run(Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP)), game=None)
    assert any("NOT AVAILABLE" in ln for ln in lines)
