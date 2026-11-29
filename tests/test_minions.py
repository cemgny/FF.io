import json
import time
from pathlib import Path

import cv2
import numpy as np

from lolhelper.lane.geometry import lane_of
from lolhelper.lane.minions import find_minions
from lolhelper.minimap.geometry import MinimapGeometry

FIX = Path(__file__).parent / "fixtures" / "minimap"
LABELS = json.loads((FIX / "labels.json").read_text(encoding="utf-8"))


def frame(name="mm_185502_7.png"):
    l, t, r, b = LABELS["frames"][name]["rect"]
    return cv2.imread(str(FIX / name))[t:b, l:r]


def test_synthetic_dots_and_icon():
    img = np.full((435, 435, 3), (70, 100, 90), np.uint8)
    for i in range(6):
        cv2.circle(img, (120 + 9 * i, 200), 3, (214, 151, 76), -1)      # ally (blue, BGR), away from structures
    cv2.circle(img, (300, 60), 3, (60, 50, 220), -1)                    # enemy (red)
    cv2.circle(img, (200, 200), 19, (214, 151, 76), 3)                  # a champion icon ring
    cv2.circle(img, (200, 200), 16, (35, 30, 30), -1)
    cv2.circle(img, (200, 200), 6, (214, 151, 76), -1)                  # blue blob inside the icon
    dots = find_minions(img, MinimapGeometry((0, 0, 435, 435)), "ORDER")
    assert sorted(d.team for d in dots) == ["CHAOS"] + ["ORDER"] * 6


def test_real_frame_has_ally_waves_in_top_and_bot():
    dots = find_minions(frame(), MinimapGeometry((0, 0, 435, 435)), "ORDER")
    lanes = [lane_of(d.xy) for d in dots if d.team == "ORDER"]
    assert lanes.count("BOT") >= 4 and lanes.count("TOP") >= 4


def test_fast_enough():
    img = frame()
    g = MinimapGeometry((0, 0, 435, 435))
    find_minions(img, g, "ORDER")
    t = time.perf_counter()
    for _ in range(10):
        find_minions(img, g, "ORDER")
    assert (time.perf_counter() - t) / 10 < 0.010


def test_structures_are_never_minions():
    from lolhelper.lane.minions import STRUCTURES

    g = MinimapGeometry((0, 0, 435, 435))
    img = np.full((435, 435, 3), (70, 100, 90), np.uint8)
    for sx, sy in STRUCTURES[:6]:
        x, y = g.map_to_px(sx, sy)
        cv2.circle(img, (int(x), int(y)), 3, (214, 151, 76), -1)
    cv2.circle(img, (200, 230), 3, (214, 151, 76), -1)  # a real minion in the jungle-free middle of nowhere
    dots = find_minions(img, g, "ORDER")
    assert len(dots) == 1


def test_top_inhibitor_is_not_a_permanent_minion_on_real_frames():
    g = MinimapGeometry((0, 0, 435, 435))
    for name in LABELS["frames"]:
        dots = find_minions(frame(name), g, "ORDER")
        assert not any(abs(d.xy[0] - 1171) < 500 and abs(d.xy[1] - 3571) < 500 for d in dots)
