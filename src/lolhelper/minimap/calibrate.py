"""One-time minimap calibration: the user drags a box over the minimap's map area, then presses SAVE.

In game the game keeps mouse clicks and keys while it is in front, so this window never needs focus: it lets
clicks through and reads the OS mouse state instead (read-only, like the Shift+drag watcher). Enter/Esc would
open the chat or the game menu, so SAVE / CANCEL are buttons on screen.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import winutil
from ..overlay import _native_windows, draw_outlined_text
from .geometry import BP, Rect, bp_from_rect, geometry_from_bp

MIN_DRAG_PX = 4
POLL_MS = 16

# Measured on 5120x1440 with the default minimap scale (map area 4663,982 -> 5098,1417).
DEFAULT_MINIMAP_BP = [9107, 6819, 9957, 9840]
# The same, as shares of the client height: LoL's minimap is a bottom-right square that scales with height.
MINIMAP_SIZE, MINIMAP_RIGHT, MINIMAP_BOTTOM = 435 / 1440, 22 / 1440, 23 / 1440


def default_minimap_rect(client: Rect) -> Rect:
    """Where the minimap sits at the default minimap scale, at any resolution (the box to start from)."""
    l, t, r, b = client
    h = b - t
    size = round(MINIMAP_SIZE * h)
    right, bottom = r - round(MINIMAP_RIGHT * h), b - round(MINIMAP_BOTTOM * h)
    return right - size, bottom - size, right, bottom
HELP = "Drag a box that exactly covers the minimap's map area  ·  Shift: square  ·  then SAVE"
GOLD = QColor(255, 210, 60)


class CalibrationWindow(QWidget):
    """Covers the LoL client; draws the box and the buttons, never takes input or focus."""

    saved = Signal(list)
    cancelled = Signal()

    def __init__(self, client: Rect, bp: list[int],
                 read_input: Callable[[], tuple[bool, bool, tuple[int, int]]] | None = None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._client = client
        l, t, r, b = client
        self.setGeometry(l, t, r - l, b - t)
        geom = geometry_from_bp(client, bp)
        gl, gt, gr, gb = geom.rect if geom else default_minimap_rect(client)
        self._box: Rect = (gl - l, gt - t, gr - l, gb - t)  # window coords, right/bottom exclusive
        self._read = read_input or winutil.drag_input
        self._was_down = True        # a button still held from the click that opened this is not a drag
        self._drag_from: QPoint | None = None
        self._finished = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)

    def current_bp(self) -> list[int]:
        l, t, _, _ = self._client
        x0, y0, x1, y1 = self._box
        return bp_from_rect(self._client, (x0 + l, y0 + t, x1 + l, y1 + t))

    def _qbox(self) -> QRect:
        x0, y0, x1, y1 = self._box
        return QRect(x0, y0, x1 - x0, y1 - y0)

    def button_rect(self, name: str) -> QRectF:
        """The SAVE / CANCEL buttons, in window coordinates (under the help text, top middle)."""
        h = max(28, self.height() // 30)
        w = h * 4
        y = self.height() * 0.12 + max(16, self.height() // 40) * 1.8
        cx = self.width() / 2
        x = cx - w - h * 0.25 if name == "save" else cx + h * 0.25
        return QRectF(x, y, w, h)

    # ---- input --------------------------------------------------------------------------------------------
    def poll(self) -> None:
        shift, down, (sx, sy) = self._read()
        pressed, released = down and not self._was_down, self._was_down and not down
        self._was_down = down
        here = QPoint(sx - self.x(), sy - self.y())
        if pressed:
            if self.button_rect("save").contains(here.toPointF()):
                self._save()
                return
            if self.button_rect("cancel").contains(here.toPointF()):
                self.close()  # closeEvent reports the cancel
                return
            self._drag_from = here
            return
        if self._drag_from is None:
            return
        if down or released:
            self._drag_to(here, shift)
        if released:
            self._drag_from = None

    def _drag_to(self, end: QPoint, square: bool) -> None:
        if (end - self._drag_from).manhattanLength() < MIN_DRAG_PX:
            return  # a click, not a drag: keep the current box
        a = self._drag_from
        if square:
            side = max(abs(end.x() - a.x()), abs(end.y() - a.y()))
            end = QPoint(a.x() + (side if end.x() >= a.x() else -side), a.y() + (side if end.y() >= a.y() else -side))
        self._box = (min(a.x(), end.x()), min(a.y(), end.y()), max(a.x(), end.x()), max(a.y(), end.y()))
        self.update()

    # ---- window -------------------------------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        if _native_windows():
            winutil.make_click_through(int(self.winId()))
            winutil.exclude_from_capture(int(self.winId()))
        self._timer.start(POLL_MS)

    def closeEvent(self, event):
        self._timer.stop()
        if not self._finished:
            self._finished = True
            self.cancelled.emit()  # any close without SAVE counts as cancel
        super().closeEvent(event)

    def _save(self) -> None:
        bp = self.current_bp()
        if geometry_from_bp(self._client, bp) is None or not all(0 <= v <= BP for v in bp):
            return  # too small or outside: keep the window open
        self._finished = True
        self._timer.stop()
        self.saved.emit(bp)
        self.close()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self._qbox(), QColor(0, 0, 0, 0))   # the minimap itself stays clear
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setPen(QPen(GOLD, 2))
        p.drawRect(self._qbox())
        draw_outlined_text(p, HELP, max(16, self.height() // 40), self.width() / 2, self.height() * 0.12)
        font = QFont("Segoe UI", weight=QFont.Weight.Bold)
        for name, label, fill in (("save", "SAVE", QColor(70, 160, 95)), ("cancel", "CANCEL", QColor(60, 66, 76))):
            r = self.button_rect(name)
            path = QPainterPath()
            path.addRoundedRect(r, 5, 5)
            p.fillPath(path, fill)
            p.setPen(QPen(GOLD, 1.5))
            p.drawPath(path)
            font.setPixelSize(max(12, round(r.height() * 0.45)))
            p.setFont(font)
            p.setPen(QColor(245, 245, 245))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
        p.end()
