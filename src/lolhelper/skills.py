"""Which ability to level next, shown as a bright arrow over it on the game's ability bar.

The order is the champion's most played one (op.gg, the same build the panels use); the levels are the player's
own, from the game's local API. It fits a HUD at scale 100; for another one, Shift + drag moves the four-cell strip
and Shift + right-drag sizes it. It is a picture on top of the game: nothing is clicked for you.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from . import theme
from .minimap.geometry import Rect
from .overlay import OverlayWindow

SLOTS = "QWER"
R_LEVELS = (6, 11, 16)
FREE_R = frozenset({"Karma", "Jayce", "Elise", "Nidalee"})   # their R is there from level 1 and costs no point
NO_POINTS = frozenset({"Aphelios"})                           # levels stats, not abilities


def points_available(level: int, levels, champion_key: str = "") -> int:
    if champion_key in NO_POINTS:
        return 0
    spent = sum(levels) - (1 if champion_key in FREE_R and levels[3] > 0 else 0)
    return max(0, level - spent)


def _allowed(slot: str, levels, level: int, champion_key: str) -> bool:
    i = SLOTS.index(slot)
    if slot == "R":
        cap = sum(1 for at in R_LEVELS if level >= at) + (1 if champion_key in FREE_R else 0)
        return levels[i] < cap
    return levels[i] < min(5, (level + 1) // 2)


def next_skill(order, levels, level: int, champion_key: str = "") -> str | None:
    """The ability the order gives the next point to (None: no point to spend, or nothing known)."""
    if points_available(level, levels, champion_key) <= 0:
        return None
    have = {s: levels[i] for i, s in enumerate(SLOTS)}
    if champion_key in FREE_R:
        have["R"] = max(0, have["R"] - 1)
    counts = dict.fromkeys(SLOTS, 0)
    for slot in order:
        if slot not in counts:
            continue
        counts[slot] += 1
        if counts[slot] > have[slot] and _allowed(slot, levels, level, champion_key):
            return slot
    # past the end of the order (levels 16-18): the ultimate first, then whatever the order maxed first
    ranked = sorted("QWE", key=lambda s: -counts[s])
    return next((s for s in ("R", *ranked) if _allowed(s, levels, level, champion_key)), None)


# ---- the arrow over the ability bar ------------------------------------------------------------------------
# Measured on a 1440 px high game at HUD scale 100: abilities are 78 px squares, 88.7 px apart; Q starts 309 px left
# of the screen's centre and 1267 px down. The HUD is centred and grows with the height, so all are client heights.
CELL, PITCH = 78 / 1440, 88.7 / 1440
DEFAULT_LEFT, DEFAULT_TOP = -309 / 1440, 1267 / 1440
HEAD = 0.95                                # room above the abilities for the arrow, in cells


class SkillMarker(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._next: str | None = None
        self._sample = False
        self._cell, self._pitch = 78.0, 88.7
        self._resize()

    @property
    def next_slot(self) -> str | None:
        return self._next

    @property
    def head(self) -> int:
        return round(self._cell * HEAD)

    def _resize(self) -> None:
        size = (round(3 * self._pitch + self._cell), self.head + round(self._cell))
        if (self.width(), self.height()) != size:
            self.setFixedSize(*size)

    def place(self, client: Rect, bp: list[int] | None, scale: float = 1.0) -> None:
        """`scale` follows the game's own HUD scale only: the overlay size must not pull it off the abilities."""
        cl, ct, cr, cb = client
        h = cb - ct
        cell, pitch = max(16.0, h * CELL * scale), max(18.0, h * PITCH * scale)
        if (cell, pitch) != (self._cell, self._pitch):
            self._cell, self._pitch = cell, pitch
            self._resize()
            self.update()
        if isinstance(bp, list) and len(bp) == 2:
            x, y = cl + round(bp[0] * (cr - cl) / 10000), ct + round(bp[1] * h / 10000)
        else:
            x, y = (cl + cr) // 2 + round(h * DEFAULT_LEFT), ct + round(h * DEFAULT_TOP) - self.head
        x, y = max(cl, min(x, cr - self.width())), max(ct, min(y, cb - self.height()))
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def set_state(self, slot: str | None, sample: bool = False) -> None:
        """`slot`: the ability to level now; `sample`: show all four cells (to line the strip up)."""
        if (slot, sample) != (self._next, self._sample):
            self._next, self._sample = slot, sample
            self.update()
        visible = slot is not None or sample
        if visible != self.isVisible():
            self.setVisible(visible)

    def cell_rect(self, slot: str) -> QRectF:
        return QRectF(SLOTS.index(slot) * self._pitch, self.head, self._cell, self._cell)

    def arrow(self, slot: str) -> QPainterPath:
        """Points down at the middle of the ability; the tip stops just above it."""
        c, r = self._cell, self.cell_rect(slot)
        x, tip = r.center().x(), r.top() - c * 0.05
        top, neck = tip - c * 0.76, tip - c * 0.38
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(x + dx * c, y) for dx, y in (
            (-0.19, top), (0.19, top), (0.19, neck), (0.37, neck), (0, tip), (-0.37, neck), (-0.19, neck))]))
        path.closeSubpath()
        return path

    def _paint_arrow(self, p: QPainter, slot: str) -> None:
        c, path = self._cell, self.arrow(slot)
        box = path.boundingRect()

        def outline(color, width):
            p.strokePath(path, QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                    Qt.PenJoinStyle.RoundJoin))

        for width, alpha in ((0.24, 45), (0.17, 75), (0.11, 130)):        # the glow
            outline(theme.with_alpha(theme.GOLD_BRIGHT, alpha), c * width)
        outline(theme.with_alpha(theme.INK, 235), max(3.0, c * 0.07))     # keeps it readable on a bright map
        fill = QLinearGradient(box.topLeft(), box.bottomLeft())
        fill.setColorAt(0.0, QColor(255, 252, 228))
        fill.setColorAt(0.55, QColor(255, 222, 110))
        fill.setColorAt(1.0, QColor(255, 186, 40))
        p.fillPath(path, fill)
        p.setPen(theme.INK)
        p.setFont(theme.ui_font(max(8, c * 0.32)))
        p.drawText(QRectF(box.left(), box.top() + c * 0.02, box.width(), c * 0.46), Qt.AlignmentFlag.AlignCenter, slot)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._sample:
            for slot in SLOTS:
                r = self.cell_rect(slot)
                p.setPen(QPen(theme.with_alpha(theme.GOLD_BRIGHT, 220), 1.5, Qt.PenStyle.DashLine))
                p.setBrush(theme.with_alpha(theme.INK, 60))
                p.drawRect(r.adjusted(1, 1, -1, -1))
                p.setPen(theme.with_alpha(theme.TEXT, 210))
                p.setFont(theme.ui_font(max(8, self._cell * 0.36)))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, slot)
        if self._next is not None:
            self._paint_arrow(p, self._next)
        p.end()


class SkillController:
    """Shows the arrow while there is a point to spend."""

    def __init__(self, settings, marker):
        self._s, self._marker = settings, marker

    def tick(self, session, client: Rect | None, lol_in_front: bool, order, sample: bool = False) -> str | None:
        snap = session.snapshot if session is not None else None
        me = snap.active_player if snap is not None else None
        on = (self._s.skill_marker_enabled and client is not None and lol_in_front and me is not None
              and session.state == "active")
        if not on:
            self._marker.set_state(None)
            return None
        self._marker.place(client, self._s.skill_arrow_bp, self._s.skill_arrow_scale / 100)
        slot = None
        if order and not me.is_dead:
            slot = next_skill(order, snap.ability_levels, snap.my_level or me.level, me.champion_key)
        self._marker.set_state(slot, sample)
        return slot
