import pytest

from lolhelper.lane.geometry import lane_of, lane_progress


def test_progress_along_mid_from_each_side():
    p, d = lane_progress("MID", (7400.0, 7400.0), "ORDER")
    assert p == pytest.approx(0.5, abs=0.02) and d < 50
    assert lane_progress("MID", (3000.0, 3000.0), "ORDER")[0] < 0.1
    assert lane_progress("MID", (3000.0, 3000.0), "CHAOS")[0] > 0.9


def test_progress_follows_the_corner_of_side_lanes():
    top_corner = lane_progress("TOP", (1100.0, 13700.0), "ORDER")[0]
    assert 0.45 < top_corner < 0.55
    assert lane_progress("BOT", (13700.0, 11000.0), "ORDER")[0] > 0.9


def test_far_points_are_not_in_a_lane():
    assert lane_progress("TOP", (7000.0, 7000.0), "ORDER") is None
    assert lane_of((5000.0, 9000.0)) is None


def test_lane_of():
    assert lane_of((1100.0, 8000.0)) == "TOP"
    assert lane_of((13700.0, 5000.0)) == "BOT"
    assert lane_of((6000.0, 6100.0)) == "MID"


def test_inner_corner_of_bot_lane_is_bot():
    assert lane_of((12066.0, 2290.0)) == "BOT"   # where the enemy support stood in the real frames
    assert lane_of((9866.0, 4414.0)) is None     # dragon pit is not a lane
