from PySide6.QtGui import QColor, QImage

from lolhelper.minimap.geometry import MinimapGeometry
from lolhelper.minimap.overlay import MinimapOverlay
from lolhelper.minimap.tracker import JunglerView

GEOM = MinimapGeometry((100, 100, 545, 545))  # 445 px


def render(o: MinimapOverlay) -> QImage:
    img = QImage(o.width(), o.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    o.render(img)
    return img


def make(qtbot, view):
    o = MinimapOverlay()
    qtbot.addWidget(o)
    o.set_geometry(GEOM)
    o.set_view(view)
    return o


def test_hidden_without_geometry(qtbot):
    o = MinimapOverlay()
    qtbot.addWidget(o)
    o.set_geometry(GEOM)
    o.set_view(JunglerView("seen", "Karthus", (7000.0, 7000.0), 3.0, 1140.0))
    assert o.isVisible()
    o.set_geometry(None)
    assert not o.isVisible()


def test_geometry_matches_minimap_rect(qtbot):
    o = make(qtbot, None)
    g = o.geometry()
    assert (g.x(), g.y(), g.width(), g.height()) == (100, 100, 445, 445)


def test_seen_view_draws_red_pixels_inside_reach(qtbot):
    view = JunglerView("seen", "Karthus", (7435.0, 7435.0), 3.0, 1140.0)
    o = make(qtbot, view)
    assert o.current_view == view
    x, y = GEOM.map_to_px(7435.0 + 600, 7435.0)  # inside the reach circle, away from the ring and text
    c = render(o).pixelColor(int(x), int(y))
    assert c.alpha() > 0 and c.red() > c.blue()


def test_unknown_draws_text_not_circle(qtbot):
    o = make(qtbot, JunglerView("unknown", "Karthus", (7435.0, 7435.0), 20.0, 7600.0))
    x, y = GEOM.map_to_px(7435.0 + 600, 7435.0)
    img = render(o)
    assert img.pixelColor(int(x), int(y)).alpha() == 0
    assert any(img.pixelColor(px, py).alpha() > 0 for px in range(150, 300) for py in range(0, 40))


def test_visible_draws_nothing(qtbot):
    o = make(qtbot, JunglerView("visible", "Karthus", (7435.0, 7435.0), 0.1, 38.0))
    img = render(o)
    assert all(img.pixelColor(px, py).alpha() == 0 for px in range(0, 445, 20) for py in range(0, 445, 20))
