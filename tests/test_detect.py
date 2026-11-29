import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from lolhelper.minimap.detect import IconMatcher, find_candidates, detect
from lolhelper.minimap.geometry import MinimapGeometry

FIX = Path(__file__).parent / "fixtures"
LABELS = json.loads((FIX / "minimap" / "labels.json").read_text(encoding="utf-8"))
FRAMES = sorted(LABELS["frames"])


def _templates(names):
    return {n: cv2.imread(str(FIX / "icons" / f"{n.lower()}.png"), cv2.IMREAD_UNCHANGED)[:, :, :3] for n in names}


ENEMY_T = _templates(LABELS["enemies_in_game"])
ALLY_T = _templates(LABELS["allies"])


def load_frame(name):
    l, t, r, b = LABELS["frames"][name]["rect"]
    return cv2.imread(str(FIX / "minimap" / name))[t:b, l:r]


def run_detect(img):
    geom = MinimapGeometry((0, 0, img.shape[1], img.shape[0]))
    return geom, detect(img, geom, LABELS["enemy_team"], ENEMY_T, ALLY_T)


@pytest.mark.parametrize("name", FRAMES)
def test_finds_every_labelled_enemy(name):
    geom, sightings = run_detect(load_frame(name))
    found = {s.champion_key: s for s in sightings if s.team == "CHAOS"}
    for champ, (x, y) in LABELS["frames"][name]["enemies"].items():
        assert champ in found, f"{champ} missing in {name}: {sightings}"
        px = geom.map_to_px(*found[champ].map_xy)
        assert abs(px[0] - x) <= 6 and abs(px[1] - y) <= 6, (champ, px, (x, y))


@pytest.mark.parametrize("name", FRAMES)
def test_no_unlabelled_enemy_reported(name):
    _, sightings = run_detect(load_frame(name))
    frame = LABELS["frames"][name]
    allowed = set(frame["enemies"]) | set(frame["maybe"])
    assert {s.champion_key for s in sightings if s.team == "CHAOS"} <= allowed


def test_at_most_one_sighting_per_champion():
    _, sightings = run_detect(load_frame(FRAMES[1]))
    keys = [s.champion_key for s in sightings]
    assert len(keys) == len(set(keys))


def test_detection_is_fast_enough():
    img = load_frame(FRAMES[0])
    run_detect(img)  # warm-up
    t = time.perf_counter()
    for _ in range(10):
        run_detect(img)
    assert (time.perf_counter() - t) / 10 < 0.030


def _ring_icon(canvas, center, ring_bgr):
    # like the real icons: bright saturated ring around a dark portrait
    cv2.circle(canvas, center, 19, ring_bgr, 3)
    cv2.circle(canvas, center, 16, (35, 30, 30), -1)
    cv2.circle(canvas, center, 8, (200, 200, 200), -1)


def test_ring_colour_on_synthetic_icons():
    img = np.full((200, 300, 3), (60, 90, 70), np.uint8)
    _ring_icon(img, (80, 100), (40, 40, 230))   # red ring (BGR)
    _ring_icon(img, (220, 100), (230, 160, 40))  # blue ring
    assert sorted(c.ring for c in find_candidates(img, 19)) == ["blue", "red"]


def test_matcher_rejects_ambiguous_patch():
    t = {"A": np.full((128, 128, 3), 120, np.uint8), "B": np.full((128, 128, 3), 121, np.uint8)}
    img = np.full((100, 100, 3), 120, np.uint8)
    from lolhelper.minimap.detect import Candidate

    assert IconMatcher(t, 19).identify(img, Candidate(50, 50, "red")) is None
