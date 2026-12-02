"""Global hotkeys via RegisterHotKey (system-wide, no keyboard hooks, nothing sent to the game)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter

log = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

_MODS = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}


def _vk(token: str) -> int | None:
    if len(token) == 1 and (token.isascii() and token.isalnum()):
        return ord(token.upper())
    if token.startswith("f") and token[1:].isdigit() and 1 <= int(token[1:]) <= 24:
        return 0x70 + int(token[1:]) - 1
    return None


def parse_hotkey(s: str) -> tuple[int, int]:
    """"ctrl+alt+l" -> (modifier flags | MOD_NOREPEAT, virtual-key code)."""
    mods, vk = MOD_NOREPEAT, None
    for token in (t.strip().lower() for t in s.split("+")):
        if token in _MODS:
            mods |= _MODS[token]
            continue
        code = _vk(token)
        if code is None or vk is not None:
            raise ValueError(f"invalid hotkey: {s!r}")
        vk = code
    if vk is None:
        raise ValueError(f"hotkey has no key: {s!r}")
    if not mods & (MOD_CONTROL | MOD_ALT | MOD_WIN) and not 0x70 <= vk <= 0x87:
        # a bare letter or digit would be taken away from the game (and from chat); function keys may stand alone
        raise ValueError(f"hotkey needs ctrl, alt or win: {s!r}")
    return mods, vk


class HotkeyManager(QAbstractNativeEventFilter):
    """Registers thread-level hotkeys and dispatches WM_HOTKEY from Qt's native event loop."""

    def __init__(self, win=None):
        super().__init__()
        if win is None:
            from . import winutil as win
        self._win = win
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._next_id = 1

    def register(self, spec: str, callback: Callable[[], None]) -> bool:
        try:
            mods, vk = parse_hotkey(spec)
        except ValueError as exc:
            log.warning("%s", exc)
            return False
        hotkey_id = self._next_id
        if not self._win.register_hotkey(hotkey_id, mods, vk):
            log.warning("hotkey already used by another program: %s", spec)
            return False
        self._next_id += 1
        self._callbacks[hotkey_id] = callback
        return True

    def unregister_all(self) -> None:
        for hotkey_id in self._callbacks:
            self._win.unregister_hotkey(hotkey_id)
        self._callbacks.clear()

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG" and self._callbacks:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam in self._callbacks:
                self._callbacks[msg.wParam]()
                return True, 0
        return False, 0
