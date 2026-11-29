import pytest

from lolhelper.minimap.geometry import MinimapGeometry, bp_from_rect, geometry_from_bp


def test_px_map_roundtrip_and_axes():
    g = MinimapGeometry((4660, 980, 5105, 1425))  # 445 px
    assert g.px_to_map(0, 445) == (0.0, 0.0)  # bottom-left = map origin
    assert g.px_to_map(445, 0) == pytest.approx((14870, 14870))
    assert g.map_to_px(*g.px_to_map(100, 200)) == pytest.approx((100, 200))
    assert g.icon_radius == 19


def test_units_to_px():
    g = MinimapGeometry((0, 0, 445, 445))
    assert g.units_to_px(14870) == pytest.approx(445)


def test_bp_roundtrip():
    client = (0, 0, 5120, 1440)
    bp = bp_from_rect(client, (4660, 980, 5105, 1425))
    assert geometry_from_bp(client, bp).rect == pytest.approx((4660, 980, 5105, 1425), abs=1)


def test_bp_follows_a_moved_client():
    bp = bp_from_rect((0, 0, 1920, 1080), (1600, 760, 1900, 1060))
    assert geometry_from_bp((100, 50, 2020, 1130), bp).rect == pytest.approx((1700, 810, 2000, 1110), abs=1)


def test_from_bp_rejects_bad_lists():
    c = (0, 0, 1920, 1080)
    for bp in ([], [1, 2, 3], [5000, 0, 4000, 100], [0, 0, 10, 10], [0, 0, 20000, 5000]):
        assert geometry_from_bp(c, bp) is None


def test_calibration_from_another_aspect_ratio_is_rejected():
    bp = bp_from_rect((0, 0, 5120, 1440), (4663, 982, 5098, 1417))  # square on 32:9
    assert geometry_from_bp((0, 0, 5120, 1440), bp) is not None
    assert geometry_from_bp((0, 0, 1920, 1080), bp) is None  # would be 163x326: not a minimap
