"""Compact lane HUD under the objective tiles: next wave, push read, back / item advice."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen

from .. import theme
from ..overlay import OverlayWindow
from .jungle import JungleView

WIDTH = 320   # wide enough for a jungle call's detail line; the rows are only as wide as their text
ROW_H = 22
SUB_H = 16
GAP = 3
MARGIN = 4          # same as the objective tiles window margin
BELOW_GAP = 4
BG = theme.with_alpha(theme.INK, 222)
TEXT = theme.TEXT
MUTED = theme.MUTED
GOLD = theme.GOLD
PUSH_COLOURS = {"SAFE": theme.GOOD, "RISKY": theme.WARN, "INCOMING": theme.INFO,
                "UNKNOWN": MUTED, "EVEN": MUTED, None: MUTED}
PUSH_TEXT = {"SAFE": "PUSH SAFE", "RISKY": "PUSH RISKY", "INCOMING": "WAVE INCOMING", "UNKNOWN": "PUSH ? (jungler unknown)",
             "EVEN": "EVEN WAVE", None: "PUSH —"}
BACK_COLOUR = theme.BAD
TONE_COLOURS = {"go": theme.GOOD, "danger": theme.BAD, "info": MUTED}
BASE_H = ROW_H * 3 + SUB_H + GAP * 3 + 2


@dataclass(frozen=True)
class LaneView:
    lane: str
    wave_eta: float | None
    cannon: bool
    push: str | None
    advice: tuple[str, str] | None   # ("BACK", reason) | ("ITEM", "1300g · ...") | None


def _clock(seconds: float) -> str:
    s = max(0, math.ceil(seconds))
    return f"{s // 60}:{s % 60:02d}"


class LaneHud(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._view: LaneView | JungleView | None = None
        self.last_texts: list[str] = []
        self._scale = 1.0
        self.setFixedSize(WIDTH, BASE_H)

    def set_scale(self, f: float) -> None:
        """The user's overlay size (1.0 = 100%)."""
        if abs(f - self._scale) > 1e-6:
            self._scale = f
            self.setFixedSize(round(WIDTH * f), round(BASE_H * f))
            self.update()

    def place_above(self, tiles_pos: tuple[int, int], tile_px: int, client) -> None:
        """Right above the objective tiles (below them is the game's own ability bar), kept on screen."""
        x, y = tiles_pos
        cl, ct, cr, cb = client
        y = y - self.height() - BELOW_GAP
        self.move(max(cl, min(x, cr - self.width() - 1)), max(ct, min(y, cb - self.height() - 1)))

    def set_view(self, view: LaneView | JungleView | None) -> None:
        if view is None:
            self._view = None
            self.hide()
            return
        if view != self._view:
            self._view = view
            self.update()
        if not self.isVisible():
            self.show()

    def _rows(self, v: LaneView | JungleView) -> list[tuple[str, QColor, bool]]:
        if isinstance(v, JungleView):   # the jungler's call: a headline and what it is based on
            return [(v.headline, TONE_COLOURS.get(v.tone, MUTED), False)] + ([(v.detail, MUTED, True)] if v.detail else [])
        rows: list[tuple[str, QColor, bool]] = []
        if v.wave_eta is not None:
            rows.append((f"NEXT WAVE {_clock(v.wave_eta)}" + (" · CANNON" if v.cannon else ""),
                         GOLD if v.cannon else TEXT, False))
        rows.append((PUSH_TEXT.get(v.push, "PUSH —"), PUSH_COLOURS.get(v.push, MUTED), False))
        if v.advice is not None:
            kind, text = v.advice
            if kind == "BACK":
                rows.append(("BACK", BACK_COLOUR, False))
                rows.append((text, MUTED, True))
            else:
                rows.append((f"ITEM {text}", MUTED, False))
        return rows

    def paintEvent(self, event):
        self.last_texts = []
        if self._view is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self._scale
        y = 0.0
        for text, colour, sub in self._rows(self._view):
            h = (SUB_H if sub else ROW_H) * k
            p.setFont(theme.ui_font(11 * k, QFont.Weight.Normal) if sub
                      else theme.num_font(13 * k, QFont.Weight.DemiBold, spacing=0.3 * k))
            width = min(self.width() - 1, p.fontMetrics().horizontalAdvance(text) + (14 if sub else 26) * k)
            r = QRectF(0.5, y + 0.5, width, h - 1)
            if not sub:
                path = theme.rounded(r, 5 * k)
                p.fillPath(path, BG)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(theme.HAIRLINE, 1))
                p.drawPath(path)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(colour)
                p.drawRoundedRect(QRectF(r.left() + 5 * k, r.center().y() - 5 * k, 3 * k, 10 * k), 1.5 * k, 1.5 * k)
            else:   # the detail line: a fainter plate, so it still reads over a bright fight
                p.fillPath(theme.rounded(r, 4 * k), theme.with_alpha(theme.INK, 170))
            p.setPen(QColor(178, 188, 199) if sub else TEXT if colour is MUTED else colour)
            p.drawText(r.adjusted((14 if not sub else 6) * k, 0, 0, 0),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            self.last_texts.append(text)
            y += h + GAP * k
        p.end()
