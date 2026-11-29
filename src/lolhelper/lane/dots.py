"""A strip of status dots beside the objective tiles: one per enemy role, coloured dead / missing / in lane.

Under TOP / MID / BOT a thin bar shows where that lane's minion waves meet (left = our tower, right = theirs).
For a jungler, a lane worth ganking is framed in gold and its label reads GANK.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from ..objective_tiles import GAP as TILE_GAP
from ..objective_tiles import MARGIN, TILE_BG
from ..overlay import OverlayWindow

ROLES = ("TOP", "JNG", "MID", "BOT", "SUP")
WAVE_ROLES = ("TOP", "MID", "BOT")
COLOURS = {
    "ok": QColor(80, 200, 110),     # in their lane (the jungler: seen recently)
    "miss": QColor(240, 150, 40),   # missing
    "dead": QColor(225, 60, 50),
    "none": QColor(105, 110, 120),  # not seen yet / no fresh minimap frames
}
LABEL = QColor(200, 204, 210)
BORDER = QColor(120, 90, 40)
GOLD = QColor(236, 196, 92)
TRACK = QColor(70, 76, 86)
TICK = QColor(245, 245, 245)
SIDE_GAP = 4


class LaneDots(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._states: tuple[tuple[str, str], ...] | None = None
        self._waves: dict[str, float | None] = {}
        self._gank: frozenset[str] = frozenset()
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

    def set_states(self, states: tuple[tuple[str, str], ...] | None, waves: dict[str, float | None] | None = None,
                   gank: frozenset[str] = frozenset()) -> None:
        if states is None:
            self._states = None
            self.last_labels = []
            self.hide()
            return
        waves = dict(waves or {})
        if (states, waves, gank) != (self._states, self._waves, self._gank):
            self._states, self._waves, self._gank = states, waves, frozenset(gank)
            self.last_labels = ["GANK" if label in self._gank else label for label, _ in states]
            self.update()
        if not self.isVisible():
            self.show()

    # ---- geometry (also used by the tests) ------------------------------------------------------------------
    def column_rect(self, i: int) -> QRectF:
        w = self._col_w()
        return QRectF(MARGIN + i * w, MARGIN, w, self._px)

    def dot_center(self, i: int) -> QPointF:
        w = self._col_w()
        return QPointF(MARGIN + i * w + w / 2, MARGIN + self._px * 0.62)

    def _track(self, i: int) -> QRectF:
        col = self.column_rect(i)
        h = max(2.0, self._px * 0.05)
        return QRectF(col.left() + col.width() * 0.18, MARGIN + self._px * 0.86 - h / 2, col.width() * 0.64, h)

    def wave_marker(self, i: int, pos: float) -> QPointF:
        t = self._track(i)
        return QPointF(t.left() + max(0.0, min(1.0, pos)) * t.width(), t.center().y())

    def wave_columns(self) -> list[int]:
        if self._states is None:
            return []
        return [i for i, (label, _) in enumerate(self._states)
                if label in WAVE_ROLES and self._waves.get(label) is not None]

    # ---- drawing ---------------------------------------------------------------------------------------------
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
        radius = max(3.5, self._px * 0.12)
        for i, (label, status) in enumerate(self._states):
            col = self.column_rect(i)
            gank = label in self._gank
            font = QFont("Segoe UI", weight=QFont.Weight.Bold)
            font.setPixelSize(max(7, round(self._px * (0.18 if gank else 0.24))))
            p.setFont(font)
            if gank:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(GOLD, 2))
                p.drawRoundedRect(col.adjusted(1, 1, -1, -1), 3, 3)
            p.setPen(GOLD if gank else LABEL)
            p.drawText(QRectF(col.left(), MARGIN + self._px * 0.06, col.width(), self._px * 0.34),
                       Qt.AlignmentFlag.AlignCenter, "GANK" if gank else label)
            colour = COLOURS.get(status, COLOURS["none"])
            p.setPen(QPen(colour.darker(170), 1.2))
            p.setBrush(colour)
            p.drawEllipse(self.dot_center(i), radius, radius)
        for i in self.wave_columns():
            label = self._states[i][0]
            track = self._track(i)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(TRACK)
            p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
            m = self.wave_marker(i, self._waves[label])
            half_w, half_h = max(1.5, self._px * 0.035), max(3.0, self._px * 0.09)
            p.setBrush(GOLD if label in self._gank else TICK)
            p.drawRoundedRect(QRectF(m.x() - half_w, m.y() - half_h, 2 * half_w, 2 * half_h), 1, 1)
        p.end()
