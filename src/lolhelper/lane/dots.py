"""A strip of status dots beside the objective tiles: one per enemy role, coloured dead / missing / in lane."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from ..objective_tiles import GAP as TILE_GAP
from ..objective_tiles import MARGIN, TILE_BG
from ..overlay import OverlayWindow

ROLES = ("TOP", "JNG", "MID", "BOT", "SUP")
COLOURS = {
    "ok": QColor(80, 200, 110),     # in their lane (the jungler: seen recently)
    "miss": QColor(240, 150, 40),   # missing
    "dead": QColor(225, 60, 50),
    "none": QColor(105, 110, 120),  # not seen yet / no fresh minimap frames
}
LABEL = QColor(200, 204, 210)
BORDER = QColor(120, 90, 40)
SIDE_GAP = 4


class LaneDots(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._states: tuple[tuple[str, str], ...] | None = None
        self._px = 44
        self.last_labels: list[str] = []
        self._resize()

    def _col_w(self) -> int:
        return max(22, round(self._px * 0.64))

    def _resize(self) -> None:
        self.setFixedSize(len(ROLES) * self._col_w() + 2 * MARGIN, self._px + 2 * MARGIN)

    def place_beside(self, tiles_pos: tuple[int, int], tile_px: int, client, beside_tiles: bool) -> None:
        """Right of the objective tiles on the same row (left of them when there is no room); in their place
        when the tiles are turned off."""
        if tile_px != self._px:
            self._px = tile_px
            self._resize()
        x, y = tiles_pos
        cl, ct, cr, cb = client
        if beside_tiles:
            tiles_w = 2 * tile_px + TILE_GAP + 2 * MARGIN
            right = x + tiles_w + SIDE_GAP
            x = right if right + self.width() < cr else x - self.width() - SIDE_GAP
        self.move(max(cl, min(x, cr - self.width() - 1)), max(ct, min(y, cb - self.height() - 1)))

    def set_states(self, states: tuple[tuple[str, str], ...] | None) -> None:
        if states is None:
            self._states = None
            self.last_labels = []
            self.hide()
            return
        if states != self._states:
            self._states = states
            self.last_labels = [label for label, _ in states]
            self.update()
        if not self.isVisible():
            self.show()

    def dot_center(self, i: int) -> QPointF:
        w = self._col_w()
        return QPointF(MARGIN + i * w + w / 2, MARGIN + self._px * 0.68)

    def paintEvent(self, event):
        if self._states is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN), 4, 4)
        p.fillPath(path, TILE_BG)
        p.setPen(QPen(BORDER, 1.5))
        p.drawPath(path)
        font = QFont("Segoe UI", weight=QFont.Weight.Bold)
        font.setPixelSize(max(8, round(self._px * 0.24)))
        p.setFont(font)
        w = self._col_w()
        radius = max(3.5, self._px * 0.13)
        for i, (label, status) in enumerate(self._states):
            p.setPen(LABEL)
            p.drawText(QRectF(MARGIN + i * w, MARGIN + self._px * 0.08, w, self._px * 0.34),
                       Qt.AlignmentFlag.AlignCenter, label)
            colour = COLOURS.get(status, COLOURS["none"])
            p.setPen(QPen(colour.darker(170), 1.2))
            p.setBrush(colour)
            p.drawEllipse(self.dot_center(i), radius, radius)
        p.end()
