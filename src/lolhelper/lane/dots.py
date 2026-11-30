"""A strip of status dots beside the objective tiles: one per enemy role, coloured dead / missing / in lane.

Under TOP / MID / BOT a thin bar shows where that lane's minion waves meet (left = our tower, right = theirs).
For a jungler, a lane worth ganking is framed in gold and its label reads GANK. Next to the TOP / JNG / MID /
BOT dots: our side's level and item-gold lead in that role (green ahead, red behind).
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from ..objective_tiles import GAP as TILE_GAP
from ..objective_tiles import MARGIN, TILE_BG
from ..overlay import OverlayWindow

ROLES = ("TOP", "JNG", "MID", "BOT", "SUP")
WAVE_ROLES = ("TOP", "MID", "BOT")
LEAD_ROLES = ("TOP", "JNG", "MID", "BOT")
LEAD_GOLD_EVEN = 100     # below this, show "="
LEAD_GOLD_COLOUR = 300   # from this on, green / red
AHEAD = QColor(90, 205, 120)
BEHIND = QColor(235, 95, 80)
EVEN = QColor(150, 156, 166)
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
        self._leads: dict = {}
        self._px = 44
        self.last_labels: list[str] = []
        self.lead_texts: dict[str, tuple[str, str]] = {}
        self._resize()

    def _col_w(self, role: str = "") -> int:
        if role in LEAD_ROLES:   # room for the lead next to the dot
            return max(38, round(self._px * 1.3))
        return max(22, round(self._px * 0.64))

    def _widths(self) -> list[int]:
        return [self._col_w(role) for role in ROLES]

    def _resize(self) -> None:
        self.setFixedSize(sum(self._widths()) + 2 * MARGIN, self._px + 2 * MARGIN)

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
                   gank: frozenset[str] = frozenset(), leads: dict | None = None) -> None:
        if states is None:
            self._states = None
            self.last_labels = []
            self.lead_texts = {}
            self.hide()
            return
        waves, leads = dict(waves or {}), dict(leads or {})
        if (states, waves, gank, leads) != (self._states, self._waves, self._gank, self._leads):
            self._states, self._waves, self._gank, self._leads = states, waves, frozenset(gank), leads
            self.last_labels = ["GANK" if label in self._gank else label for label, _ in states]
            self.lead_texts = {role: lead_text(lead) for role, lead in leads.items() if role in LEAD_ROLES}
            self.update()
        if not self.isVisible():
            self.show()

    # ---- geometry (also used by the tests) ------------------------------------------------------------------
    def column_rect(self, i: int) -> QRectF:
        widths = self._widths()
        return QRectF(MARGIN + sum(widths[:i]), MARGIN, widths[i], self._px)

    def _head_w(self, i: int) -> float:
        """Width of the part of column i that holds the label and the dot (the rest is the lead)."""
        col = self.column_rect(i)
        return col.width() * (0.5 if ROLES[i] in LEAD_ROLES else 1.0)

    def dot_center(self, i: int) -> QPointF:
        col = self.column_rect(i)
        return QPointF(col.left() + self._head_w(i) / 2, MARGIN + self._px * 0.62)

    def _track(self, i: int) -> QRectF:
        col, head = self.column_rect(i), self._head_w(i)   # under the dot only: the lead text has the rest
        h = max(2.0, self._px * 0.05)
        return QRectF(col.left() + head * 0.12, MARGIN + self._px * 0.86 - h / 2, head * 0.76, h)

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
            p.drawText(QRectF(col.left(), MARGIN + self._px * 0.06, self._head_w(i), self._px * 0.34),
                       Qt.AlignmentFlag.AlignCenter, "GANK" if gank else label)
            colour = COLOURS.get(status, COLOURS["none"])
            p.setPen(QPen(colour.darker(170), 1.2))
            p.setBrush(colour)
            p.drawEllipse(self.dot_center(i), radius, radius)
            lead = self._leads.get(label)
            if lead is not None and label in self.lead_texts:
                self._draw_lead(p, i, lead, self.lead_texts[label])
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

    def _draw_lead(self, p: QPainter, i: int, lead, texts: tuple[str, str]) -> None:
        col = self.column_rect(i)
        x = col.left() + self._head_w(i) - 2
        w = col.right() - x - 2
        font = QFont("Segoe UI", weight=QFont.Weight.Bold)
        font.setPixelSize(max(7, round(self._px * 0.2)))
        p.setFont(font)
        cy, line = self.dot_center(i).y(), self._px * 0.26
        levels, gold = texts
        p.setPen(_tone(lead.levels, 0.5))
        p.drawText(QRectF(x, cy - line, w, line), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, levels)
        p.setPen(_tone(lead.gold, LEAD_GOLD_COLOUR))
        p.drawText(QRectF(x, cy, w, line), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, gold)


def _tone(value: float, threshold: float) -> QColor:
    return AHEAD if value >= threshold else BEHIND if value <= -threshold else EVEN


def lead_text(lead) -> tuple[str, str]:
    """("+1lv", "+2.5k"): level lead (blank when even) and item-gold lead in thousands ("=" when about even)."""
    whole = int(abs(lead.levels) + 0.5) * (1 if lead.levels >= 0 else -1)   # the bot duo's average, rounded
    levels = f"{whole:+d}lv" if whole else ""
    gold = "=" if abs(lead.gold) < LEAD_GOLD_EVEN else f"{lead.gold / 1000:+.1f}k"
    return levels, gold
