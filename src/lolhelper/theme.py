"""One look for every Feeder.io surface: colours, typefaces and the shared panel chrome.

The idea: dark glass with a hairline edge, and gold only where it means something (the brand line on top of a
panel, an objective that is up, a lane worth ganking). Numbers are set in Bahnschrift (Windows' DIN face): narrow,
even-width digits that stay readable at HUD sizes. Cinzel is kept for the brand and the big announcements.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen

# ---- colour ---------------------------------------------------------------------------------------------------
INK = QColor(6, 11, 17)             # panel base
INK_TOP = QColor(17, 25, 35)        # the top of a panel's gradient
SURFACE = QColor(25, 33, 44)        # wells, icon backs, buttons
SURFACE_HI = QColor(38, 48, 62)
HAIRLINE = QColor(255, 255, 255, 30)
GOLD = QColor(200, 170, 110)
GOLD_BRIGHT = QColor(240, 230, 210)
GOLD_DEEP = QColor(120, 90, 40)
TEAL = QColor(18, 196, 180)         # switches that are on, things you can press
TEXT = QColor(230, 235, 240)
MUTED = QColor(140, 152, 165)
FAINT = QColor(88, 99, 112)
GOOD = QColor(72, 205, 130)
BAD = QColor(232, 88, 76)
WARN = QColor(240, 166, 60)
INFO = QColor(104, 164, 236)

# ---- type -----------------------------------------------------------------------------------------------------
UI_FAMILY = "Segoe UI"
NUM_FAMILY = "Bahnschrift"
BRAND_FAMILY = "Cinzel"


def ui_font(px: float, weight: QFont.Weight = QFont.Weight.DemiBold) -> QFont:
    f = QFont(UI_FAMILY, weight=weight)
    f.setPixelSize(max(7, round(px)))
    return f


def num_font(px: float, weight: QFont.Weight = QFont.Weight.DemiBold, spacing: float = 0.0) -> QFont:
    """Timers, gold, labels on the HUD."""
    f = QFont()
    f.setFamilies([NUM_FAMILY, UI_FAMILY])
    f.setWeight(weight)
    f.setPixelSize(max(7, round(px)))
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def css(c: QColor) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})"


def with_alpha(c: QColor, alpha: int) -> QColor:
    out = QColor(c)
    out.setAlpha(alpha)
    return out


# ---- chrome ---------------------------------------------------------------------------------------------------
def rounded(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def paint_panel(p: QPainter, rect: QRectF, radius: float = 10, alpha: int = 240, accent: QColor | None = GOLD,
                moving: bool = False) -> QPainterPath:
    """The shared panel: dark glass, a hairline edge and a gold line fading out along the top.
    `moving` draws the dashed gold edge of move mode instead. Returns the panel's outline."""
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    path = rounded(r, radius)
    fill = QLinearGradient(r.topLeft(), r.bottomLeft())
    fill.setColorAt(0.0, with_alpha(INK_TOP, alpha))
    fill.setColorAt(min(1.0, 90 / max(1.0, r.height())), with_alpha(INK, alpha))
    fill.setColorAt(1.0, with_alpha(INK, alpha))
    p.fillPath(path, fill)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if moving:
        p.setPen(QPen(GOLD, 1.2, Qt.PenStyle.DashLine))
        p.drawPath(path)
        return path
    p.setPen(QPen(HAIRLINE, 1))
    p.drawPath(path)
    if accent is not None:
        line = QLinearGradient(QPointF(r.left(), 0), QPointF(r.right(), 0))
        line.setColorAt(0.0, with_alpha(accent, 0))
        line.setColorAt(0.25, with_alpha(accent, 230))
        line.setColorAt(0.75, with_alpha(accent, 230))
        line.setColorAt(1.0, with_alpha(accent, 0))
        p.setPen(QPen(line, 1.4))
        p.drawLine(QPointF(r.left() + radius, r.top() + 0.2), QPointF(r.right() - radius, r.top() + 0.2))
    return path
