"""Objective tiles + lane HUD placement across aspect ratios (LoL's HUD is centred and scales with height)."""

import pytest

from lolhelper.lane.dots import LaneDots
from lolhelper.lane.hud import LaneHud, LaneView
from lolhelper.objective_tiles import DEFAULT_POS, ObjectiveTiles, pos_from_point, tile_size, tiles_origin

RESOLUTIONS = {
    "16:9 1080p": (0, 0, 1920, 1080),
    "16:9 1440p": (0, 0, 2560, 1440),
    "21:9 1080p": (0, 0, 2560, 1080),
    "21:9 1440p": (0, 0, 3440, 1440),
    "32:9 1440p": (0, 0, 5120, 1440),
    "21:9 window on a second monitor": (827, -1440, 4267, 0),
}


def size(c):
    return c[2] - c[0], c[3] - c[1]


@pytest.mark.parametrize("name", RESOLUTIONS)
def test_tiles_keep_the_same_spot_relative_to_the_centred_hud(name):
    client = RESOLUTIONS[name]
    w, h = size(client)
    x, y = tiles_origin(client, [])
    assert x - (client[0] + w / 2) == pytest.approx(DEFAULT_POS[0] * h / 10000, abs=1)
    assert y - client[1] == pytest.approx(DEFAULT_POS[1] * h / 10000, abs=1)


@pytest.mark.parametrize("name", RESOLUTIONS)
def test_tiles_scale_with_height(name):
    client = RESOLUTIONS[name]
    assert tile_size(client, 0) == round(44 * size(client)[1] / 1440)
    assert tile_size(client, 50) == 50  # an explicit size from settings wins


@pytest.mark.parametrize("name", RESOLUTIONS)
def test_tiles_and_lane_hud_stay_inside_the_screen(qtbot, name):
    client = RESOLUTIONS[name]
    tiles = ObjectiveTiles()
    qtbot.addWidget(tiles)
    px = tile_size(client, 0)
    tiles.place(client, [], px)
    hud = LaneHud()
    qtbot.addWidget(hud)
    hud.set_view(LaneView("MID", 5.0, True, "SAFE", ("BACK", "1100g · Phage · catch the next wave")))
    hud.place_above((tiles.x(), tiles.y()), px, client)
    for wdg in (tiles, hud):
        g = wdg.geometry()
        assert client[0] <= g.left() and g.right() < client[2] and client[1] <= g.top() and g.bottom() < client[3]
    assert hud.geometry().bottom() < tiles.geometry().top()  # the HUD sits above the tiles


@pytest.mark.parametrize("name", RESOLUTIONS)
def test_saved_position_round_trips(name):
    client = RESOLUTIONS[name]
    point = (client[0] + 300, client[1] + 200)
    assert tiles_origin(client, pos_from_point(client, point)) == pytest.approx(point, abs=1)


def test_a_position_dragged_off_screen_is_pulled_back(qtbot):
    client = RESOLUTIONS["16:9 1080p"]
    tiles = ObjectiveTiles()
    qtbot.addWidget(tiles)
    tiles.place(client, [9000, 12000], 33)   # far right and below the screen
    g = tiles.geometry()
    assert g.right() < client[2] and g.bottom() < client[3]


@pytest.mark.parametrize("name", RESOLUTIONS)
def test_status_dots_sit_beside_the_tiles_inside_the_screen(qtbot, name):
    client = RESOLUTIONS[name]
    tiles = ObjectiveTiles()
    qtbot.addWidget(tiles)
    px = tile_size(client, 0)
    tiles.place(client, [], px)
    dots = LaneDots()
    qtbot.addWidget(dots)
    dots.set_states((("TOP", "ok"), ("JNG", "miss"), ("MID", "dead"), ("BOT", "none"), ("SUP", "ok")))
    dots.place_beside((tiles.x(), tiles.y()), px, client, beside_tiles=True)
    g, t = dots.geometry(), tiles.geometry()
    assert client[0] <= g.left() and g.right() < client[2] and client[1] <= g.top() and g.bottom() < client[3]
    assert not g.intersects(t) and g.top() == t.top()  # same row as the tiles, not on top of them


ITEM_PANEL_TOP = 0.8625   # top edge of LoL's item panel / height, default HUD scale (measured on the user's 32:9)


@pytest.mark.parametrize("name", RESOLUTIONS)
def test_tiles_and_dots_sit_above_the_item_panel_by_default(qtbot, name):
    client = RESOLUTIONS[name]
    tiles = ObjectiveTiles()
    qtbot.addWidget(tiles)
    px = tile_size(client, 0)
    tiles.place(client, [], px)
    panel_top = client[1] + ITEM_PANEL_TOP * size(client)[1]
    assert tiles.geometry().bottom() < panel_top
    assert tiles.geometry().bottom() > panel_top - 0.03 * size(client)[1]   # right above it, not floating mid-screen
