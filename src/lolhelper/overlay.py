"""Transparent, click-through window that draws big alerts over the game."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import winutil
from .dragon import Alert

COUNTDOWN_MS = 1600  # longer than the worst gap between polls; the next number replaces it anyway
TEXT_Y = 0.30          # text baseline area, as a fraction of the overlay height
FONT_HEIGHT = 0.08     # font pixel height, as a fraction of the overlay height
COUNTDOWN_SCALE = 1.3
OUTLINE_PX = 4


class OverlayWindow(QWidget):
    """Frameless, top-most, transparent window that never takes focus or input."""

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
            winutil.exclude_from_capture(hwnd)
            self._click_through_applied = True


def _native_windows() -> bool:
    return QGuiApplication.platformName() == "windows"


def draw_outlined_text(painter: QPainter, text: str, pixel_size: int, center_x: float, top_y: float,
                       fill: QColor = QColor(255, 255, 255), outline_px: int = OUTLINE_PX) -> None:
    """White text with a black outline, centred on center_x, its top at top_y."""
    font = QFont("Segoe UI", weight=QFont.Weight.Black)
    font.setPixelSize(max(8, pixel_size))
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, text)
    box = path.boundingRect()
    path.translate(center_x - box.width() / 2 - box.left(), top_y - box.top())
    painter.setPen(QPen(QColor(0, 0, 0, 230), outline_px * 2, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(path)
    painter.fillPath(path, fill)


class AlertOverlay(OverlayWindow):
    def __init__(self):
        super().__init__()
        self._text: str | None = None
        self._kind = "big"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._expire)

    @property
    def current_text(self) -> str | None:
        return self._text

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
        size = max(12, int(self.height() * FONT_HEIGHT * scale))
        draw_outlined_text(painter, self._text, size, self.width() / 2, self.height() * TEXT_Y)
        painter.end()
