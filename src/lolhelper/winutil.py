"""Thin ctypes wrappers over the Win32 calls the app needs.

Nothing here touches the game process: we only look up its window, read its
rectangle, and use system-wide cursor/window APIs.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

Rect = tuple[int, int, int, int]  # left, top, right, bottom (screen pixels)

_user32 = ctypes.WinDLL("user32", use_last_error=True)

_user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.FindWindowW.restype = wintypes.HWND
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetClientRect.restype = wintypes.BOOL
_user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_user32.ClientToScreen.restype = wintypes.BOOL
_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.ClipCursor.argtypes = [ctypes.POINTER(wintypes.RECT)]
_user32.ClipCursor.restype = wintypes.BOOL
_user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4

LOL_WINDOW_CLASS = "RiotWindowClass"
LOL_WINDOW_TITLE = "League of Legends (TM) Client"


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(
            ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
        )
    except (AttributeError, OSError):
        pass


def find_lol_window() -> int | None:
    hwnd = _user32.FindWindowW(LOL_WINDOW_CLASS, None) or _user32.FindWindowW(None, LOL_WINDOW_TITLE)
    if not hwnd or _user32.IsIconic(hwnd):
        return None
    return int(hwnd)


CLIENT_WINDOW_CLASS = "RCLIENT"  # the League Client (lobby / champion select), not the game


def find_client_window() -> int | None:
    hwnd = _user32.FindWindowW(CLIENT_WINDOW_CLASS, None)
    if not hwnd or _user32.IsIconic(hwnd):
        return None
    return int(hwnd)


def get_client_rect(hwnd: int) -> Rect | None:
    """The window's client area on screen; None when the window is gone or has no area (minimised)."""
    rc = wintypes.RECT()
    origin = wintypes.POINT(0, 0)
    if not _user32.GetClientRect(hwnd, ctypes.byref(rc)) or not _user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    if rc.right <= 0 or rc.bottom <= 0:
        return None
    return (origin.x, origin.y, origin.x + rc.right, origin.y + rc.bottom)


def foreground_window() -> int:
    return int(_user32.GetForegroundWindow() or 0)


def clip_cursor(rect: Rect | None) -> None:
    if rect is None:
        _user32.ClipCursor(None)
        return
    _user32.ClipCursor(ctypes.byref(wintypes.RECT(*rect)))


def make_click_through(hwnd: int) -> None:
    style = _user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
    _user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style)


_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD


def window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD(0)
    if hwnd:
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def set_no_activate(hwnd: int, enabled: bool = True) -> None:
    """enabled: clicks on this window do not take focus away from the window behind it (the game).
    Disabled while the user moves it, so it can be the foreground window."""
    style = _user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    style = (style | WS_EX_NOACTIVATE) if enabled else (style & ~WS_EX_NOACTIVATE)
    _user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW)


def set_click_through(hwnd: int, enabled: bool) -> None:
    """enabled: the mouse passes through and clicks never activate it (normal overlay).
    Disabled in move mode: it takes clicks and may become the foreground window."""
    style = _user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    bits = WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
    style = (style | bits) if enabled else (style & ~bits)
    _user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TOOLWINDOW)


def bring_to_front(hwnd: int) -> None:
    """Make one of our windows the foreground window. While the game is in front it may keep every mouse click
    for itself, so a window the user should drag has to take the foreground first. Our own windows only."""
    _user32.BringWindowToTop(hwnd)
    _user32.SetForegroundWindow(hwnd)


WDA_EXCLUDEFROMCAPTURE = 0x11
_user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.SetWindowDisplayAffinity.restype = wintypes.BOOL


WDA_NONE = 0x0


def exclude_from_capture(hwnd: int) -> None:
    """Keep a window out of screen captures, so the minimap reader never sees its own drawings."""
    _user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)


def set_capture_hidden(hwnd: int, hidden: bool) -> None:
    """Hidden: screen shares, recordings and screenshots skip this window. Otherwise it shows like any window."""
    _user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE if hidden else WDA_NONE)


def register_hotkey(id: int, mods: int, vk: int) -> bool:
    return bool(_user32.RegisterHotKey(None, id, mods, vk))


def unregister_hotkey(id: int) -> None:
    _user32.UnregisterHotKey(None, id)


VK_SHIFT, VK_LBUTTON, VK_RBUTTON = 0x10, 0x01, 0x02
SM_SWAPBUTTON = 23
_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]


def drag_input() -> tuple[bool, bool, tuple[int, int]]:
    """(Shift held, primary mouse button held, cursor position): read-only OS state, nothing is sent anywhere."""
    primary = VK_RBUTTON if _user32.GetSystemMetrics(SM_SWAPBUTTON) else VK_LBUTTON  # left-handed mouse setting
    shift = bool(_user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
    down = bool(_user32.GetAsyncKeyState(primary) & 0x8000)
    pt = wintypes.POINT(0, 0)
    _user32.GetCursorPos(ctypes.byref(pt))
    return shift, down, (int(pt.x), int(pt.y))


def resize_input() -> tuple[bool, bool, tuple[int, int]]:
    """(Shift held, secondary mouse button held, cursor position): read-only OS state, like drag_input."""
    secondary = VK_LBUTTON if _user32.GetSystemMetrics(SM_SWAPBUTTON) else VK_RBUTTON
    shift = bool(_user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
    down = bool(_user32.GetAsyncKeyState(secondary) & 0x8000)
    pt = wintypes.POINT(0, 0)
    _user32.GetCursorPos(ctypes.byref(pt))
    return shift, down, (int(pt.x), int(pt.y))
