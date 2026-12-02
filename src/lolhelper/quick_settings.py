"""In-game settings: a cogwheel left of the objective tiles opens the tray's switches on screen.

The game keeps mouse clicks while it is in front, so clicks are read from the OS mouse state (read-only, like
the Shift+drag watcher) instead of waiting for Qt events. A Shift+click is a drag, never a click here.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from . import theme
from .objective_tiles import MARGIN, TILE_BG, clamp_into
from .overlay import OverlayWindow

GOLD = theme.GOLD
GOLD_BRIGHT = theme.GOLD_BRIGHT
BORDER = theme.GOLD_DEEP
TEXT = theme.TEXT
MUTED = theme.MUTED
ON = theme.TEAL
OFF = QColor(52, 60, 72)
PANEL_BG = theme.with_alpha(theme.INK, 244)
GAP = 4


def _gear_path(c: QPointF, r: float, teeth: int = 8) -> QPainterPath:
    """A cogwheel outline: teeth around a ring, with a hole in the middle."""
    path = QPainterPath()
    inner, outer = r * 0.72, r
    steps = teeth * 4
    for k in range(steps + 1):
        a = 2 * math.pi * k / steps
        rad = outer if (k % 4) in (1, 2) else inner
        p = QPointF(c.x() + rad * math.cos(a), c.y() + rad * math.sin(a))
        path.moveTo(p) if k == 0 else path.lineTo(p)
    path.closeSubpath()
    hole = QPainterPath()
    hole.addEllipse(c, r * 0.32, r * 0.32)
    return path.subtracted(hole)


@dataclass(frozen=True)
class Stepper:
    """A "label  −  value  +" row of the settings panel."""
    label: str
    get: Callable[[], float]
    set: Callable[[float], None]
    low: float
    high: float
    step: float
    fmt: str = "{}"

    def text(self) -> str:
        v = self.get()
        return self.fmt.format(int(v) if float(v).is_integer() else v)


class Gear(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._open = False
        self.setFixedSize(26, 26)

    def place_left_of(self, tiles_pos: tuple[int, int], tile_px: int, client) -> None:
        size = max(16, round(tile_px * 0.6))
        if size != self.width():
            self.setFixedSize(size, size)
        x = tiles_pos[0] - size - GAP
        y = tiles_pos[1] + MARGIN + (tile_px - size) // 2
        self.move(*clamp_into(client, x, y, size, size))

    def set_open(self, on: bool) -> None:
        if on != self._open:
            self._open = on
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        bg = theme.rounded(r, r.width() / 2)   # round: reads as a button, not as a third objective tile
        p.fillPath(bg, TILE_BG)
        p.setPen(QPen(GOLD if self._open else theme.HAIRLINE, 1.4 if self._open else 1))
        p.drawPath(bg)
        p.fillPath(_gear_path(r.center(), r.width() * 0.31), GOLD_BRIGHT if self._open else theme.MUTED)
        p.end()


class SettingsPanel(OverlayWindow):
    TITLE = "Settings"

    def __init__(self):
        super().__init__()
        self.items: list[tuple[str, bool | None]] = []   # None: a button row (no switch)
        self.stepper_texts: list[tuple[str, str]] = []   # (label, value) rows under the switches
        self.groups: dict[int, str] = {}                 # row index -> heading drawn above that row
        self._hover: tuple[int, int] | None = None       # screen point of the mouse, for the row highlight
        self._px = 44
        self._resize()

    def _row_h(self) -> int:
        return max(18, round(self._px * 0.5))

    def _head_h(self) -> int:
        return max(14, round(self._px * 0.42))

    def _title_h(self) -> int:
        return max(18, round(self._px * 0.56))

    def _heads_before(self, i: int) -> int:
        """How many headings sit above row i (its own included)."""
        return sum(1 for at in self.groups if at <= i and at < len(self.items))

    def _rows_h(self) -> int:
        heads = sum(1 for at in self.groups if at < len(self.items))
        return len(self.items) * self._row_h() + heads * self._head_h()

    def _resize(self) -> None:
        w = max(200, round(self._px * 5.0))
        footer = len(self.stepper_texts) * self._row_h() + 8 if self.stepper_texts else 0
        self.setFixedSize(w, self._title_h() + self._rows_h() + footer + 12)

    def set_scale(self, tile_px: int) -> None:
        if tile_px != self._px:
            self._px = tile_px
            self._resize()

    def set_items(self, items: list[tuple[str, bool | None]], groups: dict[int, str] | None = None) -> None:
        groups = dict(groups or {})
        if items != self.items or groups != self.groups:
            resize = len(items) != len(self.items) or groups != self.groups
            self.items, self.groups = list(items), groups
            if resize:
                self._resize()
            self.update()

    def set_steppers(self, texts: list[tuple[str, str]]) -> None:
        if texts != self.stepper_texts:
            resize = len(texts) != len(self.stepper_texts)
            self.stepper_texts = list(texts)
            if resize:
                self._resize()
            self.update()

    def set_hover(self, point: tuple[int, int] | None) -> None:
        """Where the mouse is (screen coordinates): the row under it lights up."""
        before = self._hover_row()
        self._hover = point
        if self._hover_row() != before:
            self.update()

    def _hover_row(self) -> int | None:
        return self.row_at(*self._hover) if self._hover is not None else None

    def _stepper_rect(self, i: int) -> QRectF:
        top = self._title_h() + 4 + self._rows_h() + 8
        return QRectF(4, top + i * self._row_h(), self.width() - 8, self._row_h())

    def stepper_button(self, i: int, sign: int) -> QRectF:
        """The minus (sign -1) or plus (sign +1) button of stepper row i, in panel coordinates."""
        r = self._stepper_rect(i)
        b = r.height() * 0.8
        plus = QRectF(r.right() - 6 - b, r.center().y() - b / 2, b, b)
        if sign > 0:
            return plus
        return QRectF(plus.left() - b * 2.6 - b, plus.top(), b, b)

    def stepper_at(self, x: int, y: int) -> tuple[int, int] | None:
        """(row, +1 / -1) when a screen point is on a stepper's plus / minus button."""
        local = QPointF(x - self.x(), y - self.y())
        for i in range(len(self.stepper_texts)):
            for sign in (-1, 1):
                if self.stepper_button(i, sign).contains(local):
                    return i, sign
        return None

    def row_rect(self, i: int) -> QRectF:
        top = self._title_h() + 4 + i * self._row_h() + self._heads_before(i) * self._head_h()
        return QRectF(4, top, self.width() - 8, self._row_h())

    def row_at(self, x: int, y: int) -> int | None:
        """Row index under a screen point, or None."""
        local = QPointF(x - self.x(), y - self.y())
        for i in range(len(self.items)):
            if self.row_rect(i).contains(local):
                return i
        return None

    def place_above(self, anchor: tuple[int, int, int, int], client) -> None:
        """Opens upward from the gear (below it is the game's item panel), kept on screen."""
        left, top, _, _ = anchor
        self.move(*clamp_into(client, left, top - self.height() - GAP, self.width(), self.height()))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.paint_panel(p, QRectF(self.rect()), radius=7, alpha=244)
        left = 12.0
        title = QFont(theme.BRAND_FAMILY, weight=QFont.Weight.Bold)
        title.setPixelSize(max(10, round(self._px * 0.27)))
        p.setFont(title)
        p.setPen(GOLD)
        p.drawText(QRectF(left, 3, self.width() - 2 * left, self._title_h()), Qt.AlignmentFlag.AlignVCenter, self.TITLE)
        label_font = theme.ui_font(self._px * 0.27, QFont.Weight.Medium)
        head_font = theme.num_font(self._px * 0.21, QFont.Weight.DemiBold, spacing=1.0)
        hover = self._hover_row()
        for i, (label, on) in enumerate(self.items):
            r = self.row_rect(i)
            if i in self.groups:
                p.setFont(head_font)
                p.setPen(theme.FAINT)
                p.drawText(QRectF(left, r.top() - self._head_h() + 3, r.width(), self._head_h() - 3),
                           Qt.AlignmentFlag.AlignVCenter, self.groups[i].upper())
            if i == hover:
                p.fillPath(theme.rounded(r.adjusted(2, 1, -2, -1), 4), theme.with_alpha(theme.SURFACE_HI, 150))
            p.setFont(label_font)
            if on is None:   # a button: gold label and a chevron, no switch
                p.setPen(GOLD_BRIGHT)
                p.drawText(r.adjusted(left - 4, 0, -24, 0), Qt.AlignmentFlag.AlignVCenter, label)
                cx, cy, c = r.right() - 13, r.center().y(), r.height() * 0.16
                p.setPen(QPen(GOLD, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPolyline([QPointF(cx - c / 2, cy - c), QPointF(cx + c / 2, cy), QPointF(cx - c / 2, cy + c)])
                continue
            h = r.height() * 0.5
            pill = QRectF(r.right() - 8 - h * 1.8, r.center().y() - h / 2, h * 1.8, h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ON if on else OFF)
            p.drawRoundedRect(pill, h / 2, h / 2)
            knob_x = pill.right() - h / 2 if on else pill.left() + h / 2
            p.setBrush(QColor(250, 250, 250) if on else QColor(150, 158, 170))
            p.drawEllipse(QPointF(knob_x, pill.center().y()), h * 0.36, h * 0.36)
            p.setPen(TEXT if on else MUTED)
            room = r.adjusted(left - 4, 0, -(pill.width() + 16), 0)
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, int(room.width())))
        if self.stepper_texts:
            first = self._stepper_rect(0)
            p.setPen(QPen(theme.HAIRLINE, 1))
            p.drawLine(QPointF(first.left() + 6, first.top() - 4), QPointF(first.right() - 6, first.top() - 4))
        for i, (label, value) in enumerate(self.stepper_texts):
            f = self._stepper_rect(i)
            p.setFont(label_font)
            p.setPen(TEXT)
            p.drawText(f.adjusted(left - 4, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, label)
            minus, plus = self.stepper_button(i, -1), self.stepper_button(i, 1)
            for b, sign in ((minus, -1), (plus, 1)):
                p.setPen(QPen(theme.HAIRLINE, 1))
                p.setBrush(theme.SURFACE_HI)
                p.drawRoundedRect(b, b.height() * 0.3, b.height() * 0.3)
                c, arm = b.center(), b.width() * 0.2
                p.setPen(QPen(GOLD_BRIGHT, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(c.x() - arm, c.y()), QPointF(c.x() + arm, c.y()))
                if sign > 0:
                    p.drawLine(QPointF(c.x(), c.y() - arm), QPointF(c.x(), c.y() + arm))
            p.setFont(theme.num_font(self._px * 0.3, QFont.Weight.DemiBold))
            p.setPen(TEXT)
            p.drawText(QRectF(minus.right(), f.top(), plus.left() - minus.right(), f.height()),
                       Qt.AlignmentFlag.AlignCenter, value)
        p.end()


class QuickSettings:
    """Shows the gear while a game is in front; a click on it opens the panel, a click on a row flips that switch
    (the tray's own action, so both stay in step), a click anywhere else closes the panel."""

    def __init__(self, gear: Gear, panel: SettingsPanel, actions: Callable[[], list],
                 read_input: Callable[[], tuple[bool, bool, tuple[int, int]]], steppers: Sequence[Stepper] = (),
                 groups: Callable[[], dict[int, str]] | None = None):
        self._gear, self._panel = gear, panel
        self._groups = groups   # headings between the switches (row index -> title), e.g. the tray's sections
        self._steppers = list(steppers)
        self._actions = actions
        self._read = read_input
        self._was_down = False
        self._active = False
        self._client = None
        self._row_top = 0   # top of the objective tiles row: the panel opens above all of it

    @property
    def is_open(self) -> bool:
        return self._panel.isVisible()

    def place(self, tiles_pos: tuple[int, int], tile_px: int, client) -> None:
        self._client = client
        self._row_top = tiles_pos[1]
        self._gear.place_left_of(tiles_pos, tile_px, client)
        self._panel.set_scale(tile_px)
        if self.is_open:
            self._panel.place_above(self._anchor(), client)

    def set_active(self, on: bool) -> None:
        """In a game with the game in front: show the gear; otherwise hide both."""
        self._active = on
        if on:
            self._gear.show()
        else:
            self._close()
            self._gear.hide()

    def _gear_rect(self) -> tuple[int, int, int, int]:
        g = self._gear
        return g.x(), g.y(), g.x() + g.width(), g.y() + g.height()

    def _anchor(self) -> tuple[int, int, int, int]:
        l, t, r, b = self._gear_rect()
        return l, min(t, self._row_top), r, b

    def _refresh(self) -> None:
        self._panel.set_items([(a.text(), a.isChecked() if a.isCheckable() else None) for a in self._actions()],
                              self._groups() if self._groups else None)
        self._panel.set_steppers([(st.label, st.text()) for st in self._steppers])

    def _open(self) -> None:
        self._refresh()
        self._panel.place_above(self._anchor(), self._client)
        self._panel.show()
        self._gear.set_open(True)

    def _close(self) -> None:
        self._panel.hide()
        self._gear.set_open(False)

    def tick(self) -> None:
        shift, down, (x, y) = self._read()
        pressed = down and not self._was_down
        self._was_down = down
        if self.is_open:
            self._refresh()   # a switch flipped from the tray or a hotkey shows here too
            self._panel.set_hover((x, y))
        if not pressed or shift or not self._active:
            return
        l, t, r, b = self._gear_rect()
        if l <= x < r and t <= y < b:
            self._close() if self.is_open else self._open()
            return
        if not self.is_open:
            return
        hit = self._panel.stepper_at(x, y)
        if hit is not None:
            st = self._steppers[hit[0]]
            now = st.get()
            new = max(st.low, min(st.high, now + hit[1] * st.step))
            if new != now:
                st.set(new)
                self._refresh()
            return
        row = self._panel.row_at(x, y)
        if row is not None:
            actions = self._actions()
            if row < len(actions):
                action = actions[row]
                action.trigger()
                if action.isCheckable():
                    self._refresh()
                else:
                    self._close()   # a button (calibration): get out of its way
            return
        p = self._panel
        if not (p.x() <= x < p.x() + p.width() and p.y() <= y < p.y() + p.height()):
            self._close()
