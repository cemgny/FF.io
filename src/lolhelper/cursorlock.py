"""Keep the cursor inside the LoL window while LoL is in the foreground (spec §7.9)."""

from __future__ import annotations


class CursorLock:
    """Pure logic over an injected Win32 API (the winutil module in production).

    While locked, the clip is re-applied on every tick because Windows drops
    cursor clips on focus changes, resizes and some system dialogs.
    """

    def __init__(self, win, enabled: bool = True):
        self._win = win
        self._enabled = enabled
        self._clipped = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    def toggle(self) -> bool:
        self._enabled = not self._enabled
        if not self._enabled:
            self.release()
        return self._enabled

    def tick(self) -> None:
        if self._enabled:
            hwnd = self._win.find_lol_window()
            if hwnd and self._win.foreground_window() == hwnd:
                rect = self._win.get_client_rect(hwnd)
                if rect:
                    self._win.clip_cursor(rect)
                    self._clipped = True
                    return
        self.release()

    def release(self) -> None:
        if self._clipped:
            self._win.clip_cursor(None)
            self._clipped = False
