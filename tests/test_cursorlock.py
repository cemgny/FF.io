from lolhelper.cursorlock import CursorLock


class FakeWin:
    def __init__(self, lol, fg, rect):
        self.lol, self.fg, self.rect, self.clips = lol, fg, rect, []

    def find_lol_window(self):
        return self.lol

    def foreground_window(self):
        return self.fg

    def get_client_rect(self, hwnd):
        return self.rect

    def clip_cursor(self, rect):
        self.clips.append(rect)


def test_clips_when_lol_foreground():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 5120, 1440))
    c = CursorLock(w)
    c.tick()
    c.tick()
    assert w.clips == [(0, 0, 5120, 1440)] * 2


def test_releases_when_lol_not_foreground():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100))
    c = CursorLock(w)
    c.tick()
    w.fg = 2
    c.tick()
    c.tick()
    assert w.clips == [(0, 0, 100, 100), None]


def test_releases_when_lol_window_gone():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100))
    c = CursorLock(w)
    c.tick()
    w.lol = None
    c.tick()
    assert w.clips[-1] is None


def test_toggle_off_releases_and_stops():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100))
    c = CursorLock(w)
    c.tick()
    assert c.toggle() is False
    c.tick()
    c.tick()
    assert w.clips == [(0, 0, 100, 100), None]


def test_toggle_back_on_clips_again():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100))
    c = CursorLock(w, enabled=False)
    assert c.toggle() is True and c.enabled
    c.tick()
    assert w.clips == [(0, 0, 100, 100)]


def test_release_on_shutdown():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100))
    c = CursorLock(w)
    c.tick()
    c.release()
    assert w.clips[-1] is None


def test_never_clips_when_disabled():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100))
    c = CursorLock(w, enabled=False)
    c.tick()
    assert w.clips == []
