"""In-game "NEXT ITEMS" panel: three item icons with reasons; hovering an item shows its details.

The panel takes mouse hover (for the tooltips) but never focus, so the game keeps the keyboard.
It is small and movable (tray "Move build panel"); clicks on it do nothing in the game.
"""

from __future__ import annotations

import html

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..champselect.panel import IconTile
from ..minimap.geometry import Rect, bp_from_rect
from .. import theme, winutil
from ..overlay import ALERT_FONT_FAMILY, FOCUS_DELAY_MS, _native_windows, apply_capture, load_fonts, move_key

DEFAULT_BP = [8900, 2200]   # right side, upper half: away from the ability bar and the minimap
WIDTH = 250
ICON = 36
BG = QColor(9, 13, 19, 225)
GOLD_DARK = QColor(120, 90, 40)


def _style(k: float = 1.0) -> str:
    small, big = max(8, round(11 * k)), max(9, round(12 * k))
    return f"""
QLabel {{ color: {theme.css(theme.MUTED)}; font-family: '{theme.UI_FAMILY}'; font-size: {small}px; }}
QLabel#title {{ color: {theme.css(theme.GOLD)}; font-family: '{ALERT_FONT_FAMILY}'; font-size: {big}px; font-weight: 700; }}
QLabel#name {{ color: white; font-size: {big}px; font-weight: 600; }}
QLabel#gold {{ color: {theme.css(theme.GOLD)}; font-size: {small}px; font-weight: 600; }}
QLabel#ready {{ color: {theme.css(theme.GOOD)}; font-size: {small}px; font-weight: 700; }}
QToolTip {{ background: #0b1118; color: {theme.css(theme.TEXT)}; border: 1px solid rgba(255,255,255,45); padding: 4px 6px;
    font-family: '{theme.UI_FAMILY}'; font-size: 12px; }}
"""


STYLE = _style()


def item_tooltip(item_id: int, names) -> str:
    name = html.escape(names.item_name(item_id))
    desc = html.escape(names.item_description(item_id)).replace("\n", "<br>")
    return f"<b>{name}</b> · {names.item_cost(item_id)}g<br><br>{desc}"


def gold_text(plan, names) -> str:
    """"Buy now · 3,300g" or "850g to go · buy Pickaxe"."""
    if plan.missing <= 0:
        return f"Buy now · {plan.remaining:,}g"
    text = f"{plan.missing:,}g to go"
    return f"{text} · buy {names.item_name(plan.next_buy)}" if plan.next_buy else text


def plan_key(plan, names, images) -> tuple:
    """What the row's layout depends on (not the gold figure: that is only a label)."""
    if plan is None:
        return ()
    return (plan.item_id, tuple((q.item_id, q.owned, q.affordable, images.local(names.item_icon_url(q.item_id)) is not None)
                                for q in plan.parts))


class BuildRow(QWidget):
    def __init__(self, item_id: int, reason: str, names, images, icon: int = ICON, plan=None):
        super().__init__()
        self.item_id, self.reason = item_id, reason
        self.plan_key = plan_key(plan, names, images)
        self.gold_label: QLabel | None = None
        self.part_tiles: list[IconTile] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(round(icon * 0.12))
        row = QHBoxLayout()
        outer.addLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(round(icon * 0.22))
        tile = IconTile(icon, images.local(names.item_icon_url(item_id)), "", fallback=names.item_name(item_id))
        self.has_icon = tile.has_image   # False: still downloading; the panel rebuilds the row when it is there
        row.addWidget(tile)
        text = QVBoxLayout()
        text.setSpacing(0)
        name = QLabel(names.item_name(item_id))
        name.setObjectName("name")
        why = QLabel(reason)
        why.setWordWrap(True)
        text.addWidget(name)
        text.addWidget(why)
        row.addLayout(text, 1)
        self.setToolTip(item_tooltip(item_id, names))
        if plan is not None:
            small = round(icon * 0.6)
            parts = QHBoxLayout()
            parts.setSpacing(round(icon * 0.1))
            for q in plan.parts:      # green: owned; gold: the gold in hand buys it; grey: not yet
                edge = theme.GOOD if q.owned else theme.GOLD if q.affordable else theme.FAINT
                state = "owned" if q.owned else f"{q.cost:,}g" + (" · affordable" if q.affordable else "")
                tile = IconTile(small, images.local(names.item_icon_url(q.item_id)),
                                f"{names.item_name(q.item_id)} · {state}", border=edge,
                                fallback=names.item_name(q.item_id))
                self.part_tiles.append(tile)
                parts.addWidget(tile)
            self.gold_label = QLabel()
            parts.addSpacing(round(icon * 0.1))
            parts.addWidget(self.gold_label, 1)
            outer.addLayout(parts)
            self.set_gold(plan, names)

    def set_gold(self, plan, names) -> None:
        if self.gold_label is None:
            return
        name = "ready" if plan.missing <= 0 else "gold"
        if self.gold_label.objectName() != name:
            self.gold_label.setObjectName(name)
            self.gold_label.style().unpolish(self.gold_label)
            self.gold_label.style().polish(self.gold_label)
        text = gold_text(plan, names)
        if self.gold_label.text() != text:
            self.gold_label.setText(text)


class BuildPanel(QWidget):
    moved = Signal(list)
    finish_requested = Signal()   # Enter/Esc in move mode

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        load_fonts()
        self.setStyleSheet(STYLE)
        self.setFixedWidth(WIDTH)
        self.tiles: list[BuildRow] = []
        self._client: Rect = (0, 0, 1, 1)
        self._move_mode = False
        self._press: QPoint | None = None
        self._styled = False
        self._scale = 1.0
        self._last: tuple | None = None   # (suggestions, names, images), to rebuild the rows at a new size
        self._plan = None                 # the way to the first suggestion (components, gold missing)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)
        title = QLabel("Next items")
        title.setObjectName("title")
        lay.addWidget(title)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(6)
        lay.addLayout(self._rows)

    def set_scale(self, f: float) -> None:
        """The user's overlay size (1.0 = 100%): fonts, icons and width follow it."""
        if abs(f - self._scale) < 1e-6:
            return
        self._scale = f
        self.setStyleSheet(_style(f))
        self.setFixedWidth(round(WIDTH * f))
        self.layout().setContentsMargins(round(10 * f), round(8 * f), round(10 * f), round(10 * f))
        if self._last is not None:
            suggestions, names, images = self._last
            for t in self.tiles:
                t.setParent(None)
                t.deleteLater()
            self.tiles = []
            if suggestions or self._move_mode:
                self.set_suggestions(suggestions, names, images)

    def set_plan(self, plan) -> None:
        """Before set_suggestions: how to get to the first suggested item."""
        self._plan = plan

    def place(self, client: Rect, bp: list[int], _icon: int = ICON) -> None:
        self._client = client
        if self._move_mode:
            return
        bx, by = bp if isinstance(bp, list) and len(bp) == 2 else DEFAULT_BP
        cl, ct, cr, cb = client
        self.move(cl + round(bx * (cr - cl) / 10000), ct + round(by * (cb - ct) / 10000))

    def set_suggestions(self, suggestions, names, images) -> None:
        if not suggestions and not self._move_mode:
            self.hide()
            return
        self._last = (suggestions, names, images)
        plans = [self._plan if i == 0 and self._plan is not None and self._plan.item_id == s.item_id else None
                 for i, s in enumerate(suggestions)]
        key = [(s.item_id, s.reason, images.local(names.item_icon_url(s.item_id)) is not None,
                plan_key(pl, names, images)) for s, pl in zip(suggestions, plans)]
        if key != [(t.item_id, t.reason, t.has_icon, t.plan_key) for t in self.tiles]:
            for t in self.tiles:
                t.setParent(None)
                t.deleteLater()
            icon = round(ICON * self._scale)
            self.tiles = [BuildRow(s.item_id, s.reason, names, images, icon, pl) for s, pl in zip(suggestions, plans)]
            for t in self.tiles:
                self._rows.addWidget(t)
                t.show()
            layout = self.layout()
            layout.invalidate()
            layout.activate()
            h = layout.totalHeightForWidth(self.width())
            self.setFixedHeight(h if h > 0 else layout.totalSizeHint().height())
        for t, pl in zip(self.tiles, plans):
            if pl is not None:
                t.set_gold(pl, names)
        if not self.isVisible():
            self.show()

    # ---- move mode (same idea as the objective tiles) ------------------------------------
    def set_move_mode(self, on: bool) -> None:
        if on == self._move_mode:
            return
        self._move_mode = on
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, not on)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not on)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus if on else Qt.FocusPolicy.NoFocus)
        if visible:
            self.show()
        if _native_windows():
            winutil.set_no_activate(int(self.winId()), not on)
        self.update()
        if on:
            QTimer.singleShot(FOCUS_DELAY_MS, self._take_focus)
        else:
            self.moved.emit(bp_from_rect(self._client, (self.x(), self.y(), self.x() + 1, self.y() + 1))[:2])

    def _take_focus(self) -> None:
        """While the game is the foreground window it can keep the clicks; take the foreground so drags work."""
        if not self._move_mode:
            return
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if _native_windows():
            winutil.bring_to_front(int(self.winId()))

    def keyPressEvent(self, event):
        action = move_key(event) if self._move_mode else None
        if action == "finish":
            self.finish_requested.emit()
        elif action is not None:
            self.move(self.x() + action[0], self.y() + action[1])
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self._move_mode and event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self._move_mode and self._press is not None:
            self.move(self.pos() + (event.position().toPoint() - self._press))

    def mouseReleaseEvent(self, event):
        self._press = None

    def showEvent(self, event):
        super().showEvent(event)
        if not self._styled and _native_windows():
            apply_capture(self)
            winutil.set_no_activate(int(self.winId()), not self._move_mode)
            self._styled = True

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.paint_panel(p, QRectF(self.rect()), radius=8, alpha=228, moving=self._move_mode)
        p.end()
