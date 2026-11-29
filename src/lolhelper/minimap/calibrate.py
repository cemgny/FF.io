"""One-time minimap calibration: the user drags a box over the minimap's map area."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import winutil
from ..overlay import _native_windows, draw_outlined_text
from .geometry import BP, Rect, bp_from_rect, geometry_from_bp

MIN_DRAG_PX = 4

# Measured on 5120x1440 with the default minimap scale (map area 4663,982 -> 5098,1417).
DEFAULT_MINIMAP_BP = [9107, 6819, 9957, 9840]
HELP = "Drag a box that exactly covers the minimap's map area  ·  Enter: save  ·  Esc: cancel"


class CalibrationWindow(QWidget):
    """Covers the LoL client; unlike the overlays it takes input, because the user opened it."""

    saved = Signal(list)
    cancelled = Signal()

    def __init__(self, client: Rect, bp: list[int]):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._client = client
        l, t, r, b = client
        self.setGeometry(l, t, r - l, b - t)
        geom = geometry_from_bp(client, bp) or geometry_from_bp(client, DEFAULT_MINIMAP_BP)
        gl, gt, gr, gb = geom.rect if geom else (l, t, l + 200, t + 200)
        self._box: Rect = (gl - l, gt - t, gr - l, gb - t)  # window coords, right/bottom exclusive
        self._drag_from: QPoint | None = None
        self._finished = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def current_bp(self) -> list[int]:
        l, t, _, _ = self._client
        x0, y0, x1, y1 = self._box
        return bp_from_rect(self._client, (x0 + l, y0 + t, x1 + l, y1 + t))

    def _qbox(self) -> QRect:
        x0, y0, x1, y1 = self._box
        return QRect(x0, y0, x1 - x0, y1 - y0)

    def showEvent(self, event):
        super().showEvent(event)
        if _native_windows():
            winutil.exclude_from_capture(int(self.winId()))
        self.activateWindow()
        self.setFocus()

    def closeEvent(self, event):
        if not self._finished:
            self._finished = True
            self.cancelled.emit()  # Alt+F4 or any other close counts as cancel
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self._drag_from is None:
            return
        end = event.position().toPoint()
        if (end - self._drag_from).manhattanLength() < MIN_DRAG_PX:
            return  # a click, not a drag: keep the current box
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            side = max(abs(end.x() - self._drag_from.x()), abs(end.y() - self._drag_from.y()))
            end = QPoint(self._drag_from.x() + (side if end.x() >= self._drag_from.x() else -side),
                         self._drag_from.y() + (side if end.y() >= self._drag_from.y() else -side))
        a = self._drag_from
        self._box = (min(a.x(), end.x()), min(a.y(), end.y()), max(a.x(), end.x()), max(a.y(), end.y()))
        self.update()

    def mouseReleaseEvent(self, event):
        if self._drag_from is not None:
            self.mouseMoveEvent(event)
        self._drag_from = None

    def mouseDoubleClickEvent(self, event):
        self._save()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._save()
        elif event.key() == Qt.Key.Key_Escape:
            self.close()  # closeEvent reports the cancel

    def _save(self) -> None:
        bp = self.current_bp()
        if geometry_from_bp(self._client, bp) is None or not all(0 <= v <= BP for v in bp):
            return  # too small or outside: keep the window open
        self._finished = True
        self.saved.emit(bp)
        self.close()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        # alpha 1, not 0: fully transparent pixels would let clicks fall through to the game
        p.fillRect(self._qbox(), QColor(0, 0, 0, 1))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setPen(QPen(QColor(255, 210, 60), 2))
        p.drawRect(self._qbox())
        draw_outlined_text(p, HELP, max(16, self.height() // 40), self.width() / 2, self.height() * 0.12)
        p.end()
