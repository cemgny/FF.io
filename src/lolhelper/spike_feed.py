"""The enemy power-spike feed: a short list in the top-left corner of the game, icon on the left, message on the
right ("Draven" / "Bloodthirster"). News for the corner of the eye, so it stays out of the middle of the screen.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPen, QPixmap

from . import theme
from .minimap.geometry import Rect
from .overlay import OverlayWindow

SHOW_S = 7.0          # how long a line stays
FADE_S = 0.6          # ... the last part of it fading out
MAX_ROWS = 5
ICON, PAD, GAP, WIDTH = 40, 6, 5, 300    # px at 100%
MARGIN = 14           # from the corner of the game


@dataclass
class Row:
    icon_url: str | None
    title: str        # who
    text: str         # what
    until: float


class SpikeFeed(OverlayWindow):
    def __init__(self, images=None, clock: Callable[[], float] = time.monotonic, run_async=None):
        super().__init__()
        self._images, self._clock = images, clock
        self._run = run_async or (lambda fn: threading.Thread(target=fn, name="spike-icons", daemon=True).start())
        self._rows: list[Row] = []
        self._pixmaps: dict[str, QPixmap] = {}
        self._asked: set[str] = set()
        self._scale = 1.0
        self._sample = False
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self.refresh)

    @property
    def rows(self) -> list[Row]:
        return list(self._rows)

    def set_scale(self, f: float) -> None:
        if abs(f - self._scale) > 1e-6:
            self._scale = f
            self._resize()

    def place(self, client: Rect, bp: list[int] | None = None) -> None:
        """At its saved spot (1/10000 of the client), else in the top-left corner."""
        cl, ct, cr, cb = client
        if isinstance(bp, list) and len(bp) == 2:
            x, y = cl + round(bp[0] * (cr - cl) / 10000), ct + round(bp[1] * (cb - ct) / 10000)
        else:
            x, y = cl + round(MARGIN * self._scale), ct + round(MARGIN * self._scale)
        x, y = max(cl, min(x, cr - self.width())), max(ct, min(y, cb - self.height()))
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def set_sample(self, on: bool) -> None:
        """A stand-in line while the feed is empty, so there is something to grab when moving or sizing it."""
        if on == self._sample:
            return
        self._sample = on
        if on and not self._rows:
            self._resize()
            self.show()
        elif not on and not self._rows and self.isVisible():
            self.hide()
        self.update()

    def _shown(self) -> list[Row]:
        if self._rows or not self._sample:
            return self._rows
        return [Row(None, "Power spikes and reminders", "Shift + drag: move · right-drag: size", float("inf"))]

    def push(self, icon_url: str | None, title: str, text: str) -> None:
        self._rows.append(Row(icon_url, title, text, self._clock() + SHOW_S))
        del self._rows[:-MAX_ROWS]
        if icon_url and self._images is not None and self._images.local(icon_url) is None and icon_url not in self._asked:
            self._asked.add(icon_url)
            self._run(lambda: self._images.fetch(icon_url))    # painted as soon as it is on disk
        self._resize()
        if not self.isVisible():
            self.show()
        self._timer.start()

    def clear(self) -> None:
        self._rows = []
        self._timer.stop()
        if self.isVisible() and not self._sample:
            self.hide()
        self._resize()

    def refresh(self) -> None:
        now = self._clock()
        kept = [r for r in self._rows if r.until > now]
        if len(kept) != len(self._rows):
            self._rows = kept
            if not kept:
                self.clear()
                return
            self._resize()
        self.update()

    def _resize(self) -> None:
        k = self._scale
        row_h = round((ICON + 2 * PAD) * k)
        n = max(1, len(self._rows))
        self.setFixedSize(round(WIDTH * k), n * row_h + (n - 1) * round(GAP * k))
        self.update()

    def _pixmap(self, url: str | None) -> QPixmap | None:
        if not url or self._images is None:
            return None
        if url not in self._pixmaps:
            path = self._images.local(url)
            if path is None:
                return None
            self._pixmaps[url] = QPixmap(str(path))
        pm = self._pixmaps[url]
        return None if pm.isNull() else pm

    def paintEvent(self, event):
        rows = self._shown()
        if not rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        k, now = self._scale, self._clock()
        icon, pad = round(ICON * k), round(PAD * k)
        row_h, y = icon + 2 * pad, 0
        for r in rows:
            p.setOpacity(max(0.0, min(1.0, (r.until - now) / FADE_S)))
            box = QRectF(0, y, self.width(), row_h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.with_alpha(theme.INK, 215))
            p.drawPath(theme.rounded(box, 6 * k))
            p.fillRect(QRectF(0, y + pad, max(2.0, 2 * k), icon), theme.GOLD)     # a gold tick: enemy news
            square = QRectF(pad + 3 * k, y + pad, icon, icon)
            pm = self._pixmap(r.icon_url)
            if pm is not None:
                p.drawPixmap(square.toRect(), pm)
            else:
                p.fillRect(square, theme.SURFACE)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(theme.GOLD_DEEP, 1))
            p.drawRect(square.adjusted(0.5, 0.5, -0.5, -0.5))
            tx = square.right() + 9 * k
            tw = self.width() - tx - pad
            p.setPen(theme.GOLD)
            p.setFont(theme.ui_font(max(8, 11 * k)))
            p.drawText(QRectF(tx, y + pad, tw, icon / 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       r.title)
            font = theme.ui_font(max(9, 14 * k))
            p.setFont(font)
            p.setPen(theme.TEXT)
            text = p.fontMetrics().elidedText(r.text, Qt.TextElideMode.ElideRight, int(tw))
            p.drawText(QRectF(tx, y + pad + icon / 2, tw, icon / 2),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            y += row_h + round(GAP * k)
        p.end()
