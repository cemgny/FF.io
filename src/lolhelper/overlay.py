"""Transparent, click-through window that draws big alerts over the game."""

from __future__ import annotations

import weakref
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import QWidget

from . import winutil
from .dragon import Alert

COUNTDOWN_MS = 1600  # longer than the worst gap between polls; the next number replaces it anyway
# Placed and sized like the game's own announcements ("An ally has slain…"): upper middle, modest size.
TEXT_Y = 0.20          # top of the text, as a fraction of the overlay height
FONT_HEIGHT = 0.030    # font pixel height, as a fraction of the overlay height
COUNTDOWN_SCALE = 1.15
OUTLINE_PX = 4
ALERT_OUTLINE_PX = 2
LEAGUE_GOLD = QColor(240, 230, 210)   # the game's announcement text colour
LEAGUE_DARK = QColor(1, 10, 19, 235)
ALERT_FONT_FAMILY = "Cinzel"          # free (OFL) look-alike of the game's Beaufort typeface
FONT_FILE = Path(__file__).parent / "assets" / "fonts" / "Cinzel.ttf"
_fonts_loaded = False


def load_fonts() -> bool:
    """Register the bundled fonts once (needs a running QGuiApplication)."""
    global _fonts_loaded
    if not _fonts_loaded:
        _fonts_loaded = QFontDatabase.addApplicationFont(str(FONT_FILE)) >= 0
    return _fonts_loaded


_capture_hidden = False   # the user's "Hide from screen capture" switch (for streaming)
_capture_windows: weakref.WeakSet = weakref.WeakSet()


def apply_capture(w: QWidget) -> None:
    """Whether screen shares / screenshots show this window: hidden when the user asked so, and always for
    windows drawn on the minimap (the jungler tracker reads the minimap from a capture and must not see them)."""
    _capture_windows.add(w)
    if _native_windows():
        winutil.set_capture_hidden(int(w.winId()), bool(getattr(w, "CAPTURE_ALWAYS_HIDDEN", False)) or _capture_hidden)


def set_capture_hidden(on: bool) -> None:
    """Apply the switch to every window we have opened, at once."""
    global _capture_hidden
    _capture_hidden = bool(on)
    for w in list(_capture_windows):
        if w.internalWinId():
            apply_capture(w)


class OverlayWindow(QWidget):
    """Frameless, top-most, transparent window that never takes focus or input."""

    CAPTURE_ALWAYS_HIDDEN = False

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._click_through_applied = False

    def place_on(self, rect: tuple[int, int, int, int]) -> None:
        left, top, right, bottom = rect
        if (self.x(), self.y(), self.width(), self.height()) != (left, top, right - left, bottom - top):
            self.setGeometry(left, top, right - left, bottom - top)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._click_through_applied and _native_windows():
            hwnd = int(self.winId())
            winutil.make_click_through(hwnd)
            apply_capture(self)
            self._click_through_applied = True


NUDGE_KEYS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
FINISH_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape)
FOCUS_DELAY_MS = 150  # let the tray menu close first, or Windows hands the foreground straight back to the game


def move_key(event) -> tuple[int, int] | str | None:
    """Move-mode keys: a (dx, dy) nudge (1 px, Shift 10 px), "finish" (Enter/Esc), or None."""
    if event.key() in FINISH_KEYS:
        return "finish"
    step = NUDGE_KEYS.get(event.key())
    if step is None:
        return None
    k = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
    return step[0] * k, step[1] * k


def _native_windows() -> bool:
    return QGuiApplication.platformName() == "windows"


def draw_outlined_text(painter: QPainter, text: str, pixel_size: int, center_x: float, top_y: float,
                       fill: QColor = QColor(255, 255, 255), outline_px: int = OUTLINE_PX,
                       family: str = "Segoe UI", weight: QFont.Weight = QFont.Weight.Black) -> None:
    """Outlined text centred on center_x, its top at top_y."""
    font = QFont(family, weight=weight)
    font.setPixelSize(max(8, pixel_size))
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, text)
    box = path.boundingRect()
    path.translate(center_x - box.width() / 2 - box.left(), top_y - box.top())
    painter.setPen(QPen(LEAGUE_DARK if family == ALERT_FONT_FAMILY else QColor(0, 0, 0, 230), outline_px * 2,
                        Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(path)
    painter.fillPath(path, fill)


class AlertOverlay(OverlayWindow):
    def __init__(self):
        super().__init__()
        load_fonts()
        self._text: str | None = None
        self._kind = "big"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._expire)

    @property
    def current_text(self) -> str | None:
        return self._text

    def set_scale(self, f: float) -> None:
        """The user's overlay size (1.0 = 100%)."""
        if abs(f - getattr(self, "_user_scale", 1.0)) > 1e-6:
            self._user_scale = f
            self.update()

    def show_alert(self, alert: Alert, duration_ms: int) -> None:
        self._text = alert.text
        self._kind = alert.kind
        self._timer.start(COUNTDOWN_MS if alert.kind == "countdown" else duration_ms)
        if not self.isVisible():
            self.show()
        self.update()

    def _expire(self) -> None:
        self._text = None
        self.hide()

    def paintEvent(self, event):
        if not self._text:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = COUNTDOWN_SCALE if self._kind == "countdown" else 1.0
        size = max(12, int(self.height() * FONT_HEIGHT * scale * getattr(self, "_user_scale", 1.0)))
        self._draw_band(painter, size)
        draw_outlined_text(painter, self._text, size, self.width() / 2, self.height() * TEXT_Y,
                           fill=LEAGUE_GOLD, outline_px=ALERT_OUTLINE_PX,
                           family=ALERT_FONT_FAMILY, weight=QFont.Weight.Bold)
        painter.end()

    def _draw_band(self, painter: QPainter, size: int) -> None:
        """A dark band that fades out sideways, with a gold hairline above and below: the text stays readable
        over bright fights without a box around it."""
        font = QFont(ALERT_FONT_FAMILY, weight=QFont.Weight.Bold)
        font.setPixelSize(size)
        text_w = QFontMetricsF(font).horizontalAdvance(self._text or "")
        half = min(self.width() / 2, text_w / 2 + size * 3.0)
        top, h = self.height() * TEXT_Y - size * 0.3, size * 1.45
        cx = self.width() / 2
        for colour, y, thickness in ((LEAGUE_DARK, top, h), (QColor(200, 170, 110), top, 1.0),
                                     (QColor(200, 170, 110), top + h - 1.0, 1.0)):
            peak = 150 if thickness > 1.0 else 170
            fade = QLinearGradient(cx - half, 0, cx + half, 0)
            edge = QColor(colour)
            edge.setAlpha(0)
            mid = QColor(colour)
            mid.setAlpha(peak)
            fade.setColorAt(0.0, edge)
            fade.setColorAt(0.3, mid)
            fade.setColorAt(0.7, mid)
            fade.setColorAt(1.0, edge)
            painter.fillRect(QRectF(cx - half, y, 2 * half, thickness), fade)
