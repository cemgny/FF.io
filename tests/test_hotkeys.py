import pytest

from lolhelper.hotkeys import parse_hotkey


def test_parse_hotkey():
    assert parse_hotkey("ctrl+alt+l") == (0x0002 | 0x0001 | 0x4000, ord("L"))
    assert parse_hotkey("F9") == (0x4000, 0x78)
    assert parse_hotkey("shift+win+5") == (0x0004 | 0x0008 | 0x4000, ord("5"))
    with pytest.raises(ValueError):
        parse_hotkey("ctrl+banana")


class FakeWin:
    def __init__(self, free=True):
        self.free, self.registered, self.unregistered = free, [], []

    def register_hotkey(self, id, mods, vk):
        self.registered.append((id, mods, vk))
        return self.free

    def unregister_hotkey(self, id):
        self.unregistered.append(id)


def _msg(message, wparam):
    import ctypes
    from ctypes import wintypes

    m = wintypes.MSG()
    m.message, m.wParam = message, wparam
    return m, ctypes.addressof(m)


def test_manager_dispatches_wm_hotkey():
    from lolhelper.hotkeys import WM_HOTKEY, HotkeyManager

    w, hits = FakeWin(), []
    mgr = HotkeyManager(win=w)
    assert mgr.register("ctrl+alt+l", lambda: hits.append("l"))
    m, addr = _msg(WM_HOTKEY, w.registered[0][0])
    assert mgr.nativeEventFilter(b"windows_generic_MSG", addr) == (True, 0)
    m2, addr2 = _msg(0x0100, 1)  # WM_KEYDOWN: ignored
    assert mgr.nativeEventFilter(b"windows_generic_MSG", addr2) == (False, 0)
    assert hits == ["l"]
    mgr.unregister_all()
    assert w.unregistered == [w.registered[0][0]]


def test_manager_reports_taken_or_invalid_keys():
    from lolhelper.hotkeys import HotkeyManager

    assert HotkeyManager(win=FakeWin(free=False)).register("ctrl+alt+l", lambda: None) is False
    assert HotkeyManager(win=FakeWin()).register("ctrl+banana", lambda: None) is False


def test_parse_hotkey_needs_exactly_one_key():
    with pytest.raises(ValueError):
        parse_hotkey("ctrl+alt")
    with pytest.raises(ValueError):
        parse_hotkey("a+b")
    with pytest.raises(ValueError):
        parse_hotkey("")


def test_a_bare_letter_is_refused_so_the_game_keeps_its_keys():
    with pytest.raises(ValueError):
        parse_hotkey("d")
    with pytest.raises(ValueError):
        parse_hotkey("shift+d")
