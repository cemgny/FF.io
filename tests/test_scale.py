"""The user's "Overlay size" (overlay_scale, percent) makes every in-game overlay bigger or smaller."""

import pytest

from lolhelper.config import Settings, SettingsStore
from lolhelper.objective_tiles import ObjectiveTiles, row_origin, tile_size, tiles_origin

ITEM_PANEL_TOP = 0.8625
RESOLUTIONS = [(0, 0, 1920, 1080), (0, 0, 2560, 1440), (0, 0, 3440, 1440), (0, 0, 5120, 1440)]


def test_tile_size_follows_the_overlay_size():
    c = (0, 0, 2560, 1440)
    assert tile_size(c, 0) == 44 and tile_size(c, 0, 150) == 66 and tile_size(c, 0, 50) == 22
    assert tile_size(c, 50, 50) == 25    # an explicit size is scaled as well


@pytest.mark.parametrize("scale", [60, 150, 200])
def test_a_resized_row_keeps_its_bottom_edge(scale):
    c = (0, 0, 2560, 1440)
    x0, y0, px0 = row_origin(c, Settings())
    x, y, px = row_origin(c, Settings(overlay_scale=scale))
    assert x == x0 and y + px == y0 + px0          # grows upward, away from the item panel below


@pytest.mark.parametrize("client", RESOLUTIONS)
def test_bigger_tiles_stay_above_the_item_panel_and_on_screen(qtbot, client):
    s = Settings(overlay_scale=150)
    x, y, px = row_origin(client, s)
    tiles = ObjectiveTiles()
    qtbot.addWidget(tiles)
    tiles.place_at(client, x, y, px, lift=px - tile_size(client, 0))
    g = tiles.geometry()
    assert g.bottom() < client[1] + ITEM_PANEL_TOP * (client[3] - client[1]) and g.top() >= client[1]


def test_saved_spot_is_the_same_at_any_size(qtbot):
    from PySide6.QtCore import Qt  # noqa: F401 - Qt is needed by the window

    c = (0, 0, 2560, 1440)
    s = Settings(objective_tiles_pos=[1500, 8000], overlay_scale=150)
    x, y, px = row_origin(c, s)
    tiles = ObjectiveTiles()
    qtbot.addWidget(tiles)
    tiles.place_at(c, x, y, px, lift=px - tile_size(c, 0))
    tiles.set_move_mode(True)
    with qtbot.waitSignal(tiles.moved, timeout=1000) as blocker:
        tiles.set_move_mode(False)
    assert blocker.args[0] == [1500, 8000]         # locking in place at 150% saves the same spot as at 100%


def test_lane_hud_and_build_panel_scale(qtbot):
    from lolhelper.build.panel import WIDTH as PANEL_W
    from lolhelper.build.panel import BuildPanel
    from lolhelper.lane.hud import WIDTH as HUD_W
    from lolhelper.lane.hud import LaneHud

    hud, panel = LaneHud(), BuildPanel()
    qtbot.addWidget(hud)
    qtbot.addWidget(panel)
    h0 = hud.height()
    hud.set_scale(1.5)
    panel.set_scale(1.5)
    assert hud.width() == round(HUD_W * 1.5) and hud.height() == round(h0 * 1.5)
    assert panel.width() == round(PANEL_W * 1.5)
    hud.set_scale(1.0)
    assert hud.width() == HUD_W and hud.height() == h0


def test_dragon_text_scales(qtbot):
    from lolhelper.dragon import Alert
    from lolhelper.overlay import AlertOverlay
    from tests.test_overlay import _ink_rows

    o = AlertOverlay()
    qtbot.addWidget(o)
    o.place_on((0, 0, 2560, 1440))
    o.show_alert(Alert("DRAGON IN 30s", "big"), 2000)
    rows = _ink_rows(o)
    normal = max(rows) - min(rows)
    o.set_scale(1.5)
    o.update()
    rows = _ink_rows(o)
    assert max(rows) - min(rows) > normal * 1.3


def test_overlay_size_is_kept_in_range(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"overlay_scale": 900}', encoding="utf-8")
    assert SettingsStore(path).load().overlay_scale == Settings().overlay_scale
    path.write_text('{"overlay_scale": 10}', encoding="utf-8")
    assert SettingsStore(path).load().overlay_scale == Settings().overlay_scale
    path.write_text('{"overlay_scale": 130}', encoding="utf-8")
    assert SettingsStore(path).load().overlay_scale == 130


def test_tiles_origin_is_unchanged_by_default():
    c = (0, 0, 2560, 1440)
    assert row_origin(c, Settings())[:2] == tiles_origin(c, [])
