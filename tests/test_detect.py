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


def test_mirror_match_keeps_both_teams():
    from lolhelper.minimap.detect import Sighting, keep_best

    found = keep_best([
        Sighting("Sion", "ORDER", (1.0, 1.0), 0.99),
        Sighting("Sion", "CHAOS", (2.0, 2.0), 0.90),
        Sighting("Sion", "CHAOS", (3.0, 3.0), 0.95),
    ])
    assert sorted((s.team, s.map_xy) for s in found) == [("CHAOS", (3.0, 3.0)), ("ORDER", (1.0, 1.0))]


def test_single_template_needs_a_higher_score():
    from lolhelper.minimap.detect import MIN_SCORE_SINGLE, Candidate

    rng = np.random.default_rng(1)
    icon = rng.integers(0, 255, (128, 128, 3), dtype=np.uint8)
    m = IconMatcher({"Sion": icon}, 19)
    inner = int(19 * 0.8)
    t = cv2.resize(icon[12:115, 12:115], (2 * inner, 2 * inner), interpolation=cv2.INTER_AREA)
    img = np.full((100, 100, 3), 128, np.uint8)
    img[50 - inner:50 + inner, 50 - inner:50 + inner] = t
    assert m.identify(img, Candidate(50, 50, "red"))[0] == "Sion"
    flat = np.full((100, 100, 3), 120, np.uint8)  # textureless patch: CCORR still scores ~0.8-0.9
    hit = m.identify(flat, Candidate(50, 50, "red"))
    assert hit is None or hit[1] >= MIN_SCORE_SINGLE


def test_unidentified_rings_are_reported_without_a_name():
    from lolhelper.minimap.detect import detect_frame

    img = load_frame(FRAMES[2])
    geom = MinimapGeometry((0, 0, img.shape[1], img.shape[0]))
    sightings, candidates = detect_frame(img, geom, "CHAOS", {}, ALLY_T)   # no enemy icons loaded
    unknown = [s for s in sightings if s.champion_key == "" and s.team == "CHAOS"]
    assert len(unknown) >= 2 and candidates
    named, _ = detect_frame(img, geom, "CHAOS", ENEMY_T, ALLY_T)
    assert {"Sion", "Sona"} <= {s.champion_key for s in named}


def test_minions_never_inside_champion_icons():
    from lolhelper.lane.minions import find_minions
    from lolhelper.minimap.detect import detect_frame

    for name in FRAMES:
        img = load_frame(name)
        geom = MinimapGeometry((0, 0, img.shape[1], img.shape[0]))
        _, candidates = detect_frame(img, geom, "CHAOS", ENEMY_T, ALLY_T)
        dots = find_minions(img, geom, "ORDER", exclude=[(c.x, c.y) for c in candidates])
        for d in dots:
            x, y = geom.map_to_px(*d.xy)
            assert all((x - c.x) ** 2 + (y - c.y) ** 2 > (geom.icon_radius + 1) ** 2 for c in candidates)


def test_a_wrong_skin_icon_does_not_hide_the_champion():
    # Practice-tool bots report a skin they do not wear: the default icon next to it still finds them.
    wrong_first = {k: [255 - v, v] for k, v in ENEMY_T.items()}
    for name in FRAMES:
        img = load_frame(name)
        geom = MinimapGeometry((0, 0, img.shape[1], img.shape[0]))
        found = {s.champion_key for s in detect(img, geom, LABELS["enemy_team"], wrong_first, ALLY_T)
                 if s.team == "CHAOS"}
        assert set(LABELS["frames"][name]["enemies"]) <= found, name


def test_two_icons_of_one_champion_do_not_cancel_each_other():
    # The margin check compares champions, not the icons of one champion.
    twins = {k: [v, v.copy()] for k, v in ENEMY_T.items()}
    img = load_frame(FRAMES[0])
    geom = MinimapGeometry((0, 0, img.shape[1], img.shape[0]))
    found = {s.champion_key for s in detect(img, geom, LABELS["enemy_team"], twins, ALLY_T) if s.team == "CHAOS"}
    assert set(LABELS["frames"][FRAMES[0]]["enemies"]) <= found
