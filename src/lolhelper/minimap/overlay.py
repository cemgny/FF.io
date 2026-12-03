"""Draws the enemy jungler's last-seen spot and reach, and a "?" where a missing laner was last seen, on top of
the real minimap. Nothing is sent to the game: these are our own marks, visible only to this player."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen

from ..overlay import OverlayWindow, draw_outlined_text
from .geometry import MinimapGeometry
from .tracker import JunglerView

REACH_FILL = QColor(230, 40, 40, 50)
REACH_EDGE = QColor(230, 40, 40, 200)
MARKER = QColor(255, 60, 60, 255)
TEXT_UNKNOWN = "JUNGLER ?"
TEXT_DEAD = "JUNGLER DEAD"
MISS_MARK = QColor(255, 214, 64)   # the yellow of the game's own "enemy missing" ping
ROUTE_LINE = QColor(240, 200, 110, 150)
ROUTE_DISC = QColor(12, 16, 24, 225)
ROUTE_EDGE = QColor(240, 200, 110, 255)
ROUTE_TEXT = QColor(255, 236, 190)


def paint_route(painter: QPainter, g: MinimapGeometry, stops) -> None:
    """The first clear: a thin line from camp to camp and a numbered disc on each (1 = where to start)."""
    if not stops:
        return
    r = max(6.0, g.icon_radius * 0.62)
    points = [QPointF(*g.map_to_px(*s.xy)) for s in stops]
    painter.setBrush(QBrush())
    painter.setPen(QPen(ROUTE_LINE, max(1.5, r * 0.22), Qt.PenStyle.DashLine))
    for a, b in zip(points, points[1:]):
        painter.drawLine(a, b)
    font = QFont(painter.font())
    font.setPixelSize(max(8, round(r * 1.25)))
    font.setBold(True)
    painter.setFont(font)
    for s, c in zip(stops, points):
        painter.setPen(QPen(ROUTE_EDGE, max(1.0, r * 0.16)))
        painter.setBrush(QBrush(ROUTE_DISC))
        painter.drawEllipse(c, r, r)
        painter.setPen(ROUTE_TEXT)
        painter.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(s.number))


def paint_marks(painter: QPainter, g: MinimapGeometry, v: JunglerView | None, marks, width: float) -> None:
    """Our marks in minimap pixels: a "?" where a missing laner was last seen, and the jungler's spot and reach."""
    r_icon = g.icon_radius
    for mx, my in marks:
        cx, cy = g.map_to_px(mx, my)
        size = max(12, r_icon * 2.2)
        draw_outlined_text(painter, "?", int(size), cx, cy - size * 0.62, fill=MISS_MARK, outline_px=2)
    if v is None or v.status in ("never", "visible"):
        return
    if v.status in ("unknown", "dead"):
        text = TEXT_UNKNOWN if v.status == "unknown" else TEXT_DEAD
        draw_outlined_text(painter, text, r_icon, width / 2, 4, fill=MARKER, outline_px=2)
    elif v.status == "seen" and v.pos is not None:
        cx, cy = g.map_to_px(*v.pos)
        reach_px = g.units_to_px(v.reach)
        painter.setPen(QPen(REACH_EDGE, 2))
        painter.setBrush(QBrush(REACH_FILL))
        painter.drawEllipse(QPointF(cx, cy), reach_px, reach_px)
        painter.setBrush(QBrush())
        painter.setPen(QPen(MARKER, 3))
        painter.drawEllipse(QPointF(cx, cy), r_icon, r_icon)
        draw_outlined_text(painter, f"{int(v.seconds_ago)}s", r_icon, cx, cy - r_icon * 2.2,
                           fill=MARKER, outline_px=2)


class MinimapOverlay(OverlayWindow):
    CAPTURE_ALWAYS_HIDDEN = True   # drawn on the minimap the tracker captures: it would track its own marks

    def __init__(self):
        super().__init__()
        self._geom: MinimapGeometry | None = None
        self._view: JunglerView | None = None
        self._marks: tuple[tuple[float, float], ...] = ()
        self._route: tuple = ()

    @property
    def current_view(self) -> JunglerView | None:
        return self._view

    def set_geometry(self, geom: MinimapGeometry | None) -> None:
        self._geom = geom
        if geom is None:
            self.hide()
            return
        self.place_on(geom.rect)
        if not self.isVisible():
            self.show()
        self.update()

    def set_view(self, view: JunglerView | None) -> None:
        if view != self._view:
            self._view = view
            self.update()

    @property
    def marks(self) -> tuple[tuple[float, float], ...]:
        return self._marks

    def set_marks(self, spots) -> None:
        """Map positions where a missing enemy laner was last seen."""
        spots = tuple(spots)
        if spots != self._marks:
            self._marks = spots
            self.update()

    @property
    def route(self) -> tuple:
        return self._route

    def set_route(self, stops) -> None:
        """The jungler's first clear as numbered stops (lane.route.Stop); empty to draw none."""
        stops = tuple(stops)
        if stops != self._route:
            self._route = stops
            self.update()

    def paintEvent(self, event):
        if self._geom is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_route(painter, self._geom, self._route)
        paint_marks(painter, self._geom, self._view, self._marks, self.width())
        painter.end()
