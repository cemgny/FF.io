"""One-time intro hints: the first time an element is on screen, a small callout beside it says what it is.

Each hint is shown once (Settings.hints_seen keeps a bit per hint); "Show the intro tips again" in the tray menu
clears them. The callout is a click-through overlay like the rest: it never takes a click or the focus.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QFontMetricsF, QPainter

from . import theme
from .overlay import OverlayWindow

Rect = tuple[int, int, int, int]
SHOW_S = 10.0        # how long one hint stays
MIN_SEEN_S = 4.0     # shown at least this long counts as seen; a shorter flash is offered again
PAUSE_S = 1.5        # between two hints
GAP = 10             # px between the element and its callout
WIDTH = 330
PAD = 14
RESIZE_TIP = "Hold Shift and drag to move it, Shift and right-drag sideways to resize it."


@dataclass(frozen=True)
class Hint:
    key: str      # which element (the app maps it to a window)
    bit: int      # its place in Settings.hints_seen
    title: str
    text: str


HINTS = (
    Hint("champ", 0, "Champion select",
         "Best picks against your lane and the build with the highest win rate. One click on Import writes the "
         "runes, spells and items over the rune page selected in the client. Shift and right-drag resizes this panel."),
    Hint("tiles", 1, "Objective timers",
         "Dragon on the left, Voidgrubs, Herald and Baron on the right. A gold timer means less than 30 seconds. "
         + RESIZE_TIP),
    Hint("dots", 2, "Enemy lanes",
         "One dot per enemy laner. MISS means they left the map; a gold frame warns that a gank is likely."),
    Hint("lane", 3, "Lane and jungle calls",
         "In lane: the next wave and whether to push or back. As the jungler: where their jungler was just seen and "
         "which side of their jungle that leaves open."),
    Hint("build", 4, "Next items",
         "What to buy next, adjusted to the enemy team. " + RESIZE_TIP),
    Hint("gear", 5, "Quick settings",
         "Point at the gear to switch features on or off and change sizes without leaving the game."),
    Hint("postgame", 6, "After each game",
         "What went well and what to work on, for you and your team. The full report opens in the browser and is "
         "kept in the reports folder."),
    Hint("mirror", 7, "Minimap mirror",
         "A live copy of the minimap with the jungler marks on it. It only shows the map: clicks go through to the "
         "game. " + RESIZE_TIP),
    Hint("feed", 8, "News feed",
         "Enemy items and levels worth knowing about, and vision reminders before an objective. Hold Shift over "
         "this corner to move or resize it."),
    Hint("skill", 9, "Level-up marker",
         "The bright arrow points at the ability to level next. If it is off (another HUD scale): hold Shift over the "
         "ability bar, drag the four cells onto Q W E R and right-drag to size them."),
    Hint("scout", 10, "Scouting",
         "Everyone's rank, win rate and streak. It stays until you close it: X puts it away for this game, the "
         "line folds it to a small bar. Hold Shift and drag to move it."),
)


def _overlaps(a: Rect, b: Rect) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def callout_spot(anchor: Rect, size: tuple[int, int], screen: Rect, avoid: list[Rect]) -> tuple[int, int]:
    """Top-left for a callout of `size` beside `anchor`: above, below, right or left of it, the first that fits the
    screen without covering another element; when none does, above (or below), kept on screen."""
    w, h = size
    l, t, r, b = anchor
    sl, st, sr, sb = screen
    spots = [(l, t - GAP - h), (l, b + GAP), (r + GAP, t), (l - GAP - w, t)]

    def clamp(x: int, y: int) -> tuple[int, int]:
        return max(sl, min(x, sr - w)), max(st, min(y, sb - h))

    for x, y in spots:
        fits = sl <= x and x + w <= sr and st <= y and y + h <= sb
        if fits and not any(_overlaps((x, y, x + w, y + h), o) for o in avoid):
            return x, y
    for x, y in spots[:2]:
        if st <= y and y + h <= sb:
            return clamp(x, y)
    return clamp(*spots[0])


class HintBubble(OverlayWindow):
    def __init__(self):
        super().__init__()
        self.title, self.text = "", ""
        self.setFixedSize(WIDTH, 80)

    def _fonts(self) -> tuple[QFont, QFont]:
        return theme.ui_font(14, QFont.Weight.DemiBold), theme.ui_font(13)

    def set_hint(self, title: str, text: str) -> None:
        self.title, self.text = title, text
        title_font, text_font = self._fonts()
        flags = int(Qt.TextFlag.TextWordWrap)
        inner = WIDTH - 2 * PAD
        body = QFontMetricsF(text_font).boundingRect(QRectF(0, 0, inner, 10000), flags, text)
        self._title_h = QFontMetricsF(title_font).height()
        self.setFixedSize(WIDTH, round(2 * PAD + self._title_h + 6 + body.height()))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.paint_panel(p, QRectF(self.rect()), radius=10, alpha=246)
        title_font, text_font = self._fonts()
        inner = self.width() - 2 * PAD
        p.setFont(title_font)
        p.setPen(theme.GOLD_BRIGHT)
        p.drawText(QRectF(PAD, PAD, inner, self._title_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.title)
        p.setFont(text_font)
        p.setPen(theme.TEXT)
        top = PAD + self._title_h + 6
        p.drawText(QRectF(PAD, top, inner, self.height() - top - PAD + 4),
                   int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), self.text)
        p.end()


class Hints:
    """Shows each hint once, one at a time, while its element is on screen."""

    def __init__(self, settings, bubble, anchors: dict[str, Callable[[], Rect | None]],
                 screen: Callable[[Rect], Rect], persist: Callable[[], None], clock: Callable[[], float] = time.monotonic,
                 hints: tuple[Hint, ...] = HINTS):
        self._s, self._bubble, self._anchors = settings, bubble, anchors
        self._screen, self._persist, self._clock, self._hints = screen, persist, clock, hints
        self._active: Hint | None = None
        self._since = 0.0
        self._next_at = 0.0

    @property
    def active(self) -> Hint | None:
        return self._active

    def reset(self) -> None:
        """Show every hint again."""
        self._s.hints_seen = 0
        self._persist()

    def _rect(self, key: str) -> Rect | None:
        fn = self._anchors.get(key)
        return fn() if fn is not None else None

    def _place(self, hint: Hint, anchor: Rect) -> None:
        others = [r for k in self._anchors if k != hint.key and (r := self._rect(k)) is not None]
        size = (self._bubble.width(), self._bubble.height())
        self._bubble.move(*callout_spot(anchor, size, self._screen(anchor), others))

    def tick(self) -> None:
        now = self._clock()
        if self._active is not None:
            anchor = self._rect(self._active.key)
            shown_for = now - self._since
            if anchor is not None and shown_for < SHOW_S:
                self._place(self._active, anchor)
                return
            if shown_for >= MIN_SEEN_S:
                self._s.hints_seen |= 1 << self._active.bit
                self._persist()
            self._active = None
            self._bubble.hide()
            self._next_at = now + PAUSE_S
            return
        if now < self._next_at:
            return
        for hint in self._hints:
            if self._s.hints_seen & (1 << hint.bit):
                continue
            anchor = self._rect(hint.key)
            if anchor is None:
                continue
            self._active, self._since = hint, now
            self._bubble.set_hint(hint.title, hint.text)
            self._place(hint, anchor)
            self._bubble.show()
            return
