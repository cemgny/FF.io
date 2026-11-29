import pytest

from lolhelper.minimap.detect import Sighting
from lolhelper.minimap.geometry import FOUNTAIN
from lolhelper.minimap.tracker import JunglerTracker


def s(x, y, key="Karthus", team="CHAOS"):
    return Sighting(key, team, (float(x), float(y)), 0.95)


def tracker():
    t = JunglerTracker(speed=380.0, unknown_fraction=0.5)
    t.reset("Karthus", "CHAOS")
    return t


def test_never_then_visible_then_seen():
    t = tracker()
    assert t.view(5).status == "never"
    t.observe(10, [s(3000, 3000)])
    v = t.view(10.2)
    assert v.status == "visible" and v.pos == (3000, 3000)
    v = t.view(13)
    assert v.status == "seen" and v.seconds_ago == pytest.approx(3) and v.reach == pytest.approx(1140)


def test_becomes_unknown_after_half_map():
    t = tracker()
    t.observe(100, [s(7000, 7000)])
    assert t.view(115).status == "seen"
    assert t.view(116.5).status == "unknown"


def test_impossible_jump_needs_confirmation():
    t = tracker()
    t.observe(100, [s(2000, 2000)])
    t.observe(100.5, [s(13000, 13000)])
    assert t.view(100.5).pos == (2000, 2000)
    t.observe(101, [s(13100, 12950)])
    assert t.view(101).pos == (13100, 12950)


def test_single_outlier_is_dropped():
    t = tracker()
    t.observe(100, [s(2000, 2000)])
    t.observe(100.5, [s(13000, 13000)])
    t.observe(101, [s(2100, 2000)])
    assert t.view(101).pos == (2100, 2000)
    t.observe(101.5, [s(2150, 2000)])
    assert t.view(101.5).pos == (2150, 2000)


def test_dead_then_respawn_at_fountain():
    t = tracker()
    t.observe(150, [s(5000, 5000)])
    t.set_dead(200, True)
    assert t.view(210).status == "dead"
    t.set_dead(230, False)
    v = t.view(232)
    assert v.status == "seen" and v.pos == FOUNTAIN["CHAOS"] and v.seconds_ago == pytest.approx(2)


def test_other_champions_ignored():
    t = tracker()
    t.observe(10, [s(3000, 3000, key="Sion"), s(4000, 4000, key="Karthus", team="ORDER")])
    assert t.view(10).status == "never"


def test_reset_clears_state():
    t = tracker()
    t.observe(10, [s(3000, 3000)])
    t.reset("Graves", "CHAOS")
    assert t.view(11).status == "never" and t.view(11).champion_key == "Graves"


def test_no_jungler_known_is_never():
    t = JunglerTracker(380.0, 0.5)
    t.reset(None, None)
    t.observe(10, [s(3000, 3000)])
    assert t.view(10).status == "never"
