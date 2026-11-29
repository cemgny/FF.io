"""Shift + left-drag moves our overlays, right in game.

While the game is the foreground window it can keep the mouse clicks to itself, so our windows may never see a
click. Instead of waiting for one, this polls the global Shift / left-button state and the cursor position
(read-only OS queries: nothing is sent to the game) and moves the overlay under the cursor while both are held.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .objective_tiles import clamp_into, pos_from_point, row_origin

Rect = tuple[int, int, int, int]
TICK_MS = 16


@dataclass
class DragTarget:
    name: str
    areas: Callable[[], list[Rect]]           # screen rects that start a drag (hidden windows give none)
    origin: Callable[[], tuple[int, int]]     # current top-left, read when the drag starts
    move_to: Callable[[int, int], None]       # follows the cursor
    drop: Callable[[int, int], None]          # button released: keep it there


class ShiftDrag:
    def __init__(self, targets: list[DragTarget], read_input: Callable[[], tuple[bool, bool, tuple[int, int]]]):
        self._targets = targets
        self._read = read_input
        self._was_down = False
        self._active: DragTarget | None = None
        self._grab = (0, 0)
        self._last: tuple[int, int] | None = None

    @property
    def dragging(self) -> bool:
        return self._active is not None

    def tick(self) -> None:
        shift, down, (cx, cy) = self._read()
        pressed = down and not self._was_down   # a fresh press: holding the button, then Shift, is not a drag
        self._was_down = down
        if self._active is None:
            if pressed and shift:
                self._start(cx, cy)
            return
        x, y = cx - self._grab[0], cy - self._grab[1]
        if down:
            if (x, y) != self._last:
                self._active.move_to(x, y)
                self._last = (x, y)
            return
        target, self._active, self._last = self._active, None, None
        target.drop(x, y)

    def _start(self, cx: int, cy: int) -> None:
        for target in self._targets:
            if any(l <= cx < r and t <= cy < b for l, t, r, b in target.areas()):
                ox, oy = target.origin()
                self._active, self._grab, self._last = target, (cx - ox, cy - oy), (ox, oy)
                return


def visible_rect(w) -> list[Rect]:
    return [(w.x(), w.y(), w.x() + w.width(), w.y() + w.height())] if w.isVisible() else []


def tiles_group_target(settings, tiles, followers: list, client_fn: Callable[[], Rect],
                       persist: Callable[[], None]) -> DragTarget:
    """The objective tiles plus what hangs off them (status dots, lane HUD): grabbing any of them moves the group."""
    state: dict = {"client": None, "at": (0, 0)}

    def areas() -> list[Rect]:
        return [r for w in (tiles, *followers) for r in visible_rect(w)]

    def origin() -> tuple[int, int]:
        state["client"] = client_fn()
        at = (tiles.x(), tiles.y()) if tiles.isVisible() else row_origin(state["client"], settings)[:2]
        state["at"] = at
        return at

    def move_to(x: int, y: int) -> None:
        client = state["client"]
        x, y = clamp_into(client, x, y, tiles.width(), tiles.height())
        dx, dy = x - state["at"][0], y - state["at"][1]
        state["at"] = (x, y)
        # the next tick places everything from it; a bigger overlay size raised the row by tiles.lift
        settings.objective_tiles_pos = pos_from_point(client, (x, y + getattr(tiles, "lift", 0)))
        for w in (tiles, *followers):
            if w.isVisible():
                w.move(w.x() + dx, w.y() + dy)

    def drop(x: int, y: int) -> None:
        move_to(x, y)
        persist()

    return DragTarget("objective tiles", areas, origin, move_to, drop)


def panel_target(settings, panel, client_fn: Callable[[], Rect], persist: Callable[[], None]) -> DragTarget:
    state: dict = {"client": None}

    def origin() -> tuple[int, int]:
        state["client"] = client_fn()
        return panel.x(), panel.y()

    def move_to(x: int, y: int) -> None:
        cl, ct, cr, cb = client = state["client"]
        x, y = clamp_into(client, x, y, panel.width(), panel.height())
        panel.move(x, y)
        settings.build_panel_bp = [round((x - cl) * 10000 / (cr - cl)), round((y - ct) * 10000 / (cb - ct))]

    def drop(x: int, y: int) -> None:
        move_to(x, y)
        persist()

    return DragTarget("build panel", lambda: visible_rect(panel), origin, move_to, drop)
