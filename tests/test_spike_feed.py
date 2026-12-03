from PySide6.QtGui import QColor, QImage

from lolhelper import theme
from lolhelper.spike_feed import MAX_ROWS, SHOW_S, SpikeFeed

CLIENT = (100, 50, 5220, 1490)


class Images:
    def __init__(self, tmp_path):
        self.dir, self.fetched = tmp_path, []

    def _path(self, url):
        return self.dir / (url + ".png")

    def local(self, url):
        return self._path(url) if self._path(url).exists() else None

    def fetch(self, url):
        self.fetched.append(url)
        img = QImage(8, 8, QImage.Format.Format_RGB32)
        img.fill(QColor(255, 0, 0))
        img.save(str(self._path(url)))


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def feed(qtbot, tmp_path):
    clock, images = Clock(), Images(tmp_path)
    f = SpikeFeed(images, clock, run_async=lambda fn: fn())
    qtbot.addWidget(f)
    return f, clock, images


def test_a_spike_shows_in_the_top_left_corner_and_leaves_after_a_while(qtbot, tmp_path):
    f, clock, _ = feed(qtbot, tmp_path)
    f.place(CLIENT)
    f.push("item3072", "Draven", "Bloodthirster")
    assert f.isVisible() and (f.x(), f.y()) == (114, 64)
    clock.t += SHOW_S - 1
    f.push("item3031", "Zed", "Infinity Edge")
    one_row = f.height()
    f.refresh()
    assert [r.text for r in f.rows] == ["Bloodthirster", "Infinity Edge"]
    clock.t += 1.5
    f.refresh()
    assert [r.text for r in f.rows] == ["Infinity Edge"] and f.height() < one_row
    clock.t += SHOW_S
    f.refresh()
    assert not f.isVisible() and f.rows == []


def test_only_the_newest_lines_are_kept_and_clear_hides_it(qtbot, tmp_path):
    f, _, _ = feed(qtbot, tmp_path)
    for i in range(MAX_ROWS + 2):
        f.push(None, "Zed", f"item {i}")
    assert [r.text for r in f.rows] == [f"item {i}" for i in range(2, MAX_ROWS + 2)]
    f.clear()
    assert not f.isVisible()


def test_the_icon_is_fetched_once_and_drawn_left_of_the_message(qtbot, tmp_path):
    f, _, images = feed(qtbot, tmp_path)
    f.push("item3072", "Draven", "Bloodthirster")
    f.push("item3072", "Jinx", "Bloodthirster")
    assert images.fetched == ["item3072"]
    img = QImage(f.width(), f.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    f.render(img)
    assert img.pixelColor(25, 25) == QColor(255, 0, 0)                 # the icon, on the left
    right = [img.pixelColor(x, y) for x in range(60, 200) for y in range(6, 46)]
    assert any(c.red() > 180 and c.green() > 150 for c in right)       # the message, to its right
    assert theme.GOLD in right or any(abs(c.red() - theme.GOLD.red()) < 30 for c in right)
