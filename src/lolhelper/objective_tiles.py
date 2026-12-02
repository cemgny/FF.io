"""Two ability-style tiles next to the HUD: Dragon/Elder and Voidgrubs → Herald → Baron, with a LoL-like
cooldown sweep. Click-through, except in "move" mode where the user drags them into place once."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap

from . import theme, winutil
from .minimap.geometry import Rect
from .objectives import ObjectiveState, format_remaining, objective_tiles
from .overlay import FOCUS_DELAY_MS, OverlayWindow, _native_windows, apply_capture, draw_outlined_text, move_key

CDN = "https://raw.communitydragon.org/latest/game/assets/ux"
ICON_URLS = {
    "dragon": f"{CDN}/announcements/dragon_circle.png",
    "elder": f"{CDN}/minimap/icons/dragon_elder.png",
    "grubs": f"{CDN}/announcements/sru_voidgrub_circle.png",
    "herald": f"{CDN}/announcements/sruriftherald_circle.png",
    "baron": f"{CDN}/announcements/baron_circle.png",
}
# Position = (offset from the client's centre, offset from its top), both in 1/10000 of the client height:
# LoL's HUD is centred and scales with height, so this lands right above the item panel (its top edge is at ~86%
# of the height at the default HUD scale) at 16:9, 21:9 and 32:9.
DEFAULT_POS = [1700, 8200]
FIRST_DEFAULT_POS = (1700, 8960)  # the first default, on top of the item slots; saved as-is when move mode closed
LEGACY_SLACK = 30
REF_HEIGHT = 1440
REF_TILE_PX = 44
GAP = 6
MARGIN = 4
GOLD = theme.GOLD
GOLD_DARK = theme.GOLD_DEEP
TILE_BG = theme.with_alpha(theme.INK, 236)
SWEEP = QColor(0, 0, 0, 165)
SOON_S = 30.0   # a timer this close to zero turns gold: time to walk there


def tiles_origin(client: Rect, pos: list[int]) -> tuple[int, int]:
    dx, dy = pos if isinstance(pos, list) and len(pos) == 2 else DEFAULT_POS
    if abs(dx - FIRST_DEFAULT_POS[0]) <= LEGACY_SLACK and abs(dy - FIRST_DEFAULT_POS[1]) <= LEGACY_SLACK:
        dx, dy = DEFAULT_POS
    cl, ct, cr, cb = client
    h = cb - ct
    return round((cl + cr) / 2 + dx * h / 10000), round(ct + dy * h / 10000)


def pos_from_point(client: Rect, point: tuple[int, int]) -> list[int]:
    cl, ct, cr, cb = client
    h = max(1, cb - ct)
    return [round((point[0] - (cl + cr) / 2) * 10000 / h), round((point[1] - ct) * 10000 / h)]


def tile_size(client: Rect, configured_px: int, scale: float = 100) -> int:
    """The configured size, or (0 = auto) the size of an ability icon at this height; times the overlay size."""
    base = configured_px if configured_px > 0 else REF_TILE_PX * (client[3] - client[1]) / REF_HEIGHT
    return max(12, round(base * scale / 100))


def tiles_scale(settings) -> float:
    """Overlay size times the tiles' own size (Shift + right-drag), in percent."""
    return settings.overlay_scale * getattr(settings, "tiles_scale", 100) / 100


def row_origin(client: Rect, settings) -> tuple[int, int, int]:
    """(x, y, tile px) of the objective tiles row at the user's overlay size. A resized row keeps its bottom edge
    (it grows upward, away from the item panel), so the saved spot means the same at every size."""
    base = tile_size(client, settings.objective_tile_px)
    px = tile_size(client, settings.objective_tile_px, tiles_scale(settings))
    x, y = tiles_origin(client, settings.objective_tiles_pos)
    return x, y - (px - base), px


def clamp_into(client: Rect, x: int, y: int, w: int, h: int) -> tuple[int, int]:
    cl, ct, cr, cb = client
    return max(cl, min(x, cr - w - 1)), max(ct, min(y, cb - h - 1))


class ObjectiveTiles(OverlayWindow):
    moved = Signal(list)
    finish_requested = Signal()   # Enter/Esc in move mode

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._states: tuple[ObjectiveState, ObjectiveState] | None = None
        self._icons: dict[str, QPixmap | None] = {}
        self._client: Rect = (0, 0, 1, 1)
        self._px = 44
        self.lift = 0          # how far a bigger overlay size raised the row (the saved spot is the 100% one)
        self._move_mode = False
        self._press: QPoint | None = None
        self.last_texts: list[str] = []

    # ---- state -------------------------------------------------------------------------
    def set_states(self, states: tuple[ObjectiveState, ObjectiveState] | None, icons: dict[str, Path | None]) -> None:
        if states is None and not self._move_mode:
            self._states = None
            self.hide()
            return
        self._states = states
        for kind, path in icons.items():
            if kind not in self._icons or self._icons[kind] is None:
                pix = QPixmap(str(path)) if path else QPixmap()
                self._icons[kind] = None if pix.isNull() else pix
        if not self.isVisible():
            self.show()
        self.update()

    def place(self, client: Rect, pos: list[int], tile_px: int, lift: int = 0) -> None:
        x, y = tiles_origin(client, pos)
        self.place_at(client, x, y - lift, tile_px, lift)

    def place_at(self, client: Rect, x: int, y: int, tile_px: int, lift: int = 0) -> None:
        self._client, self._px, self.lift = client, tile_px, lift
        self.setFixedSize(2 * tile_px + GAP + 2 * MARGIN, tile_px + 2 * MARGIN)
        if self._move_mode:
            return
        self.move(*clamp_into(client, x, y, self.width(), self.height()))

    def tile_rect(self, i: int) -> QRect:
        return QRect(MARGIN + i * (self._px + GAP), MARGIN, self._px, self._px)

    # ---- move mode ---------------------------------------------------------------------
    def set_move_mode(self, on: bool) -> None:
        if on == self._move_mode:
            return
        self._move_mode = on
        visible = self.isVisible() or on
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, not on)
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, not on)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not on)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not on)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus if on else Qt.FocusPolicy.NoFocus)
        self._click_through_applied = False
        if visible:
            self.show()
        if _native_windows():
            winutil.set_click_through(int(self.winId()), not on)
        self.update()
        if on:
            QTimer.singleShot(FOCUS_DELAY_MS, self._take_focus)
        else:
            x, y = clamp_into(self._client, self.x(), self.y(), self.width(), self.height())
            self.move(x, y)
            self.moved.emit(pos_from_point(self._client, (x, y + self.lift)))

    def showEvent(self, event):
        if self._move_mode:
            # keep input while the user drags
            super(OverlayWindow, self).showEvent(event)
            apply_capture(self)
            return
        super().showEvent(event)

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

    # ---- drawing -----------------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.last_texts = []
        states = self._states or (ObjectiveState("dragon", "unknown", 0, 0), ObjectiveState("grubs", "unknown", 0, 0))
        for i, st in enumerate(states):
            self._draw_tile(p, QRectF(self.tile_rect(i)), st)
        if self._move_mode:
            p.setPen(QPen(GOLD, 1, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        p.end()

    def _draw_tile(self, p: QPainter, r: QRectF, st: ObjectiveState) -> None:
        radius = max(4.0, r.width() * 0.14)
        path = theme.rounded(r, radius)
        p.fillPath(path, TILE_BG)
        pix = self._icons.get(st.kind)
        if pix is not None:
            p.save()
            p.setClipPath(path)
            p.drawPixmap(r.toRect(), pix)
            p.restore()

        if st.status == "cooldown":
            frac = max(0.0, min(1.0, st.remaining / st.total)) if st.total else 1.0
            p.save()
            p.setClipPath(path)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(SWEEP)
            big = r.adjusted(-r.width(), -r.height(), r.width(), r.height())
            # LoL wipes the dark clockwise from 12 o'clock: the elapsed part is lit, the rest stays dark
            p.drawPie(big, int((90 - (1 - frac) * 360) * 16), int(-frac * 360 * 16))
            p.restore()
            text = format_remaining(st.remaining)
            soon = st.remaining <= SOON_S
            draw_outlined_text(p, text, int(r.height() * 0.38), r.center().x(), r.center().y() - r.height() * 0.19,
                               fill=theme.GOLD_BRIGHT if soon else QColor(255, 255, 255), outline_px=2,
                               family=theme.NUM_FAMILY, weight=QFont.Weight.Bold)
            border, width = (GOLD, 1.5) if soon else (theme.HAIRLINE, 1.0)
        elif st.status == "up":
            text = "UP"
            h = r.height() * 0.3   # a small gold tag on the bottom edge; the icon stays readable
            tag = QRectF(r.center().x() - r.width() * 0.29, r.bottom() - h - r.height() * 0.07, r.width() * 0.58, h)
            p.fillPath(theme.rounded(tag, h * 0.3), GOLD)
            p.setFont(theme.num_font(h * 0.86, QFont.Weight.Bold, spacing=0.8))
            p.setPen(theme.INK)
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
            border, width = GOLD, 2.0
        else:
            p.fillPath(path, QColor(0, 0, 0, 150))
            text = "?"
            draw_outlined_text(p, text, int(r.height() * 0.4), r.center().x(), r.center().y() - r.height() * 0.2,
                               fill=theme.MUTED, outline_px=2, family=theme.NUM_FAMILY, weight=QFont.Weight.Bold)
            border, width = theme.HAIRLINE, 1.0
        self.last_texts.append(text)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(border, width))
        p.drawPath(path)


ICON_RETRY_S = 30.0


def _start_thread(fn) -> None:
    import threading

    threading.Thread(target=fn, name="objective-icons", daemon=True).start()


class ObjectiveTilesController:
    """Decides when the tiles are shown and with which state; loads (and retries) the icons."""

    def __init__(self, settings, tiles, icons_loader, run_async=_start_thread, on_move_end=None):
        self._s = settings
        self._on_move_end = on_move_end   # the app unchecks the tray item (which calls set_move_mode(False))
        self._game_on = False
        self._tiles = tiles
        self._loader = icons_loader
        self._run = run_async
        self._icons: dict = {}
        self._loading = False
        self._next_load = 0.0
        self.move_mode = False

    def _maybe_load(self, now: float) -> None:
        complete = bool(self._icons) and all(self._icons.values())
        if complete or self._loading or now < self._next_load:
            return
        self._loading = True

        def work() -> None:
            try:
                self._icons = dict(self._loader())  # one atomic swap; never mutated afterwards
            finally:
                self._loading = False

        self._next_load = now + ICON_RETRY_S
        self._run(work)

    def _place(self, client) -> None:
        px = tile_size(client, self._s.objective_tile_px, tiles_scale(self._s))
        self._tiles.place(client, self._s.objective_tiles_pos, px, lift=px - tile_size(client, self._s.objective_tile_px))

    def set_move_mode(self, on: bool, client) -> None:
        self.move_mode = on
        if client is not None:
            self._place(client)
        self._tiles.set_move_mode(on)

    def tick(self, session, client, now: float, lol_in_front: bool) -> None:
        self._maybe_load(now)
        game_on = session.state == "active"
        game_ended, self._game_on = self._game_on and not game_on, game_on
        if self.move_mode and game_ended:  # never leave dashed, focus-taking windows over the client after a match
            if self._on_move_end is not None:
                self._on_move_end()
            else:
                self.set_move_mode(False, client)
        snap = session.snapshot
        clock = session.game_clock(now)
        active = (self._s.objective_tiles_enabled and session.state == "active" and snap is not None
                  and client is not None and clock is not None)
        if self.move_mode:
            states = objective_tiles(replace(snap, game_time=clock), self._s) if active else None
            self._tiles.set_states(states, self._icons)
            return
        if not active or not lol_in_front:
            self._tiles.set_states(None, {})
            return
        self._place(client)
        self._tiles.set_states(objective_tiles(replace(snap, game_time=clock), self._s), self._icons)
