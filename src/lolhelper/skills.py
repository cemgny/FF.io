"""Which ability to level next, shown as a frame around it on the game's ability bar.

The order is the champion's most played one (op.gg, the same build the panels use); the levels are the player's
own, from the game's local API. The frame sits over the HUD, so it has to be lined up once: Shift + drag moves the
four-cell strip, Shift + right-drag sizes it. It is a picture on top of the game: nothing is clicked for you.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPen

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


# ---- the frame on the ability bar --------------------------------------------------------------------------
CELL, GAP, TAB = 0.0463, 0.0065, 0.42     # cell and gap in client heights; the "level up" tab in cells
DEFAULT_LEFT, DEFAULT_TOP = -0.21, 0.912  # strip's left from the screen centre, cells' top: in client heights


class SkillMarker(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._next: str | None = None
        self._sample = False
        self._cell, self._gap = 50, 7
        self.setFixedSize(4 * 50 + 3 * 7, 50 + 21)

    @property
    def next_slot(self) -> str | None:
        return self._next

    def place(self, client: Rect, bp: list[int] | None, scale: float = 1.0) -> None:
        cl, ct, cr, cb = client
        h = cb - ct
        cell, gap = max(16, round(h * CELL * scale)), max(1, round(h * GAP * scale))
        tab = round(cell * TAB)
        size = (4 * cell + 3 * gap, cell + tab)
        if (cell, gap) != (self._cell, self._gap) or (self.width(), self.height()) != size:
            self._cell, self._gap = cell, gap
            self.setFixedSize(*size)
        if isinstance(bp, list) and len(bp) == 2:
            x, y = cl + round(bp[0] * (cr - cl) / 10000), ct + round(bp[1] * h / 10000)
        else:
            x, y = (cl + cr) // 2 + round(h * DEFAULT_LEFT), ct + round(h * DEFAULT_TOP) - tab
        x, y = max(cl, min(x, cr - size[0])), max(ct, min(y, cb - size[1]))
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
        i = SLOTS.index(slot)
        return QRectF(i * (self._cell + self._gap), self.height() - self._cell, self._cell, self._cell)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cell = self._cell
        for slot in SLOTS:
            r = self.cell_rect(slot)
            if slot == self._next:
                for width, alpha in ((cell * 0.16, 70), (cell * 0.09, 140)):       # a soft glow, then the frame
                    p.setPen(QPen(theme.with_alpha(theme.GOLD, alpha), width))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(r.adjusted(width / 2, width / 2, -width / 2, -width / 2), 3, 3)
                p.setPen(QPen(theme.GOLD_BRIGHT, max(2.0, cell * 0.05)))
                p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), 3, 3)
                tab = QRectF(r.left(), 0, r.width(), self.height() - cell - 2)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.with_alpha(theme.INK, 225))
                p.drawPath(theme.rounded(tab, 3))
                p.setPen(theme.GOLD_BRIGHT)
                p.setFont(theme.ui_font(max(8, tab.height() * 0.62)))
                p.drawText(tab, Qt.AlignmentFlag.AlignCenter, f"▲ {slot}")
            elif self._sample:
                p.setPen(QPen(theme.with_alpha(theme.TEXT, 150), 1, Qt.PenStyle.DashLine))
                p.setBrush(theme.with_alpha(theme.INK, 60))
                p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
                p.setPen(theme.with_alpha(theme.TEXT, 210))
                p.setFont(theme.ui_font(max(8, cell * 0.36)))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, slot)
        p.end()


class SkillController:
    """Shows the frame while there is a point to spend."""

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
        self._marker.place(client, self._s.skill_marker_bp, self._s.overlay_scale / 100 * self._s.skill_marker_scale / 100)
        slot = None
        if order and not me.is_dead:
            slot = next_skill(order, snap.ability_levels, snap.my_level or me.level, me.champion_key)
        self._marker.set_state(slot, sample)
        return slot
