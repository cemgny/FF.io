"""A live copy of the minimap that can sit anywhere on screen at any size (made for ultrawide screens, where the
real one is a long look away).

It is a picture of the screen (the same read-only capture the jungler tracker uses) drawn in our own window, with
our marks on top. Click-through like every overlay: it shows the map, it is not a second minimap to click on.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QImage, QPainter, QPen

from .. import theme
from ..overlay import OverlayWindow
from .geometry import MinimapGeometry, Rect, geometry_from_bp
from .overlay import paint_marks, paint_route

log = logging.getLogger(__name__)
MIRROR_FPS = 20.0
IDLE_WAIT_S = 0.25
DEFAULT_BP = [5900, 6600]   # top-left in 1/10000 of the client: right of the centred HUD, above the bottom edge
MIN_SIDE, MAX_SIDE = 80, 1400


def frame_image(frame: np.ndarray) -> QImage:
    """A BGR capture as an image that owns its pixels (the array is reused by the grabber)."""
    h, w = frame.shape[:2]
    return QImage(frame.data, w, h, 3 * w, QImage.Format.Format_BGR888).copy()


class MirrorGrabber(QThread):
    """Captures the minimap rectangle a few times a second while the mirror is on; idle otherwise."""

    frame = Signal(object)   # QImage

    def __init__(self, fps: float = MIRROR_FPS, grab: Callable[[Rect], np.ndarray] | None = None):
        super().__init__()
        self._fps = fps
        self._grab = grab
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._rect: Rect | None = None

    def set_rect(self, rect: Rect | None) -> None:
        with self._lock:
            self._rect = rect

    def stop(self) -> None:
        self._stop.set()

    def step(self) -> bool:
        with self._lock:
            rect = self._rect
        if rect is None:
            return False
        if self._grab is None:
            from .worker import MssGrab

            self._grab = MssGrab()
        self.frame.emit(frame_image(self._grab(rect)))
        return True

    def run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                busy = self.step()
            except Exception:  # noqa: BLE001 - one bad capture must not end the mirror for the game
                log.exception("minimap mirror frame failed")
                busy = True
            wait = (1.0 / self._fps) - (time.monotonic() - started) if busy else IDLE_WAIT_S
            self._stop.wait(max(0.0, wait))


class MinimapMirror(OverlayWindow):
    CAPTURE_ALWAYS_HIDDEN = True   # never in a capture: placed over the real minimap it would otherwise copy itself

    def __init__(self):
        super().__init__()
        self._frame: QImage | None = None
        self._view = None
        self._marks: tuple = ()
        self.setFixedSize(300, 300)

    @property
    def has_frame(self) -> bool:
        return self._frame is not None

    def set_frame(self, image: QImage | None) -> None:
        self._frame = image
        self.update()

    def set_marks(self, view, marks, route=()) -> None:
        """The jungler tracker's view, the "?" spots and the first-clear route, drawn here as on the real minimap."""
        marks, route = tuple(marks), tuple(route)
        if view != self._view or marks != self._marks or route != getattr(self, "_route", ()):
            self._view, self._marks, self._route = view, marks, route
            self.update()

    def place(self, client: Rect, bp: list[int], side: int) -> None:
        side = max(MIN_SIDE, min(MAX_SIDE, side))
        if self.width() != side:
            self.setFixedSize(side, side)
        bx, by = bp if isinstance(bp, list) and len(bp) == 2 else DEFAULT_BP
        cl, ct, cr, cb = client
        x, y = cl + round(bx * (cr - cl) / 10000), ct + round(by * (cb - ct) / 10000)
        x, y = max(cl, min(x, cr - side - 1)), max(ct, min(y, cb - side - 1))
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        if self._frame is None:
            p.fillRect(r, theme.with_alpha(theme.INK, 200))
        else:
            p.drawImage(r, self._frame)
            g = MinimapGeometry((0, 0, self.width(), self.height()))
            paint_route(p, g, getattr(self, "_route", ()))
            paint_marks(p, g, self._view, self._marks, self.width())
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(theme.with_alpha(theme.GOLD, 150), 1))
        p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        p.end()


class MirrorController:
    """Shows the mirror while a game is on screen and the minimap is calibrated; feeds the grabber its rectangle."""

    def __init__(self, settings, mirror, grabber):
        self._s, self._mirror, self._grabber = settings, mirror, grabber

    def tick(self, in_game: bool, client: Rect | None, view=None, marks=(), route=()) -> None:
        geom = geometry_from_bp(client, self._s.minimap_rect_bp) if client is not None else None
        if not (self._s.minimap_mirror_enabled and in_game and geom is not None):
            self._grabber.set_rect(None)
            if self._mirror.isVisible():
                self._mirror.hide()
            self._mirror.set_frame(None)   # never show a stale map when it comes back
            return
        self._grabber.set_rect(geom.rect)
        self._mirror.place(client, self._s.minimap_mirror_bp, round(geom.size * self._s.minimap_mirror_scale / 100))
        self._mirror.set_marks(view, marks, route)
        if not self._mirror.isVisible():
            self._mirror.show()
