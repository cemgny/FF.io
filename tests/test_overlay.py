from lolhelper.dragon import Alert
from lolhelper.overlay import AlertOverlay


def test_big_alert_shows_then_hides(qtbot):
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.place_on((0, 0, 800, 450))
    o.show_alert(Alert("EJDERHA 60 SN", "big"), 200)
    assert o.current_text == "EJDERHA 60 SN"
    qtbot.waitUntil(lambda: o.current_text is None, timeout=1000)


def test_countdown_replaces_text(qtbot):
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.place_on((0, 0, 800, 450))
    o.show_alert(Alert("EJDERHA 3", "countdown"), 2500)
    o.show_alert(Alert("EJDERHA 2", "countdown"), 2500)
    assert o.current_text == "EJDERHA 2"


def test_countdown_survives_a_slow_poll(qtbot):
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.place_on((0, 0, 800, 450))
    o.show_alert(Alert("EJDERHA 3", "countdown"), 2500)
    qtbot.wait(1300)  # two 0.5 s polls plus fetch time can be ~1.2 s apart
    assert o.current_text == "EJDERHA 3"


def test_place_on_sets_geometry(qtbot):
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.place_on((100, 50, 900, 500))
    g = o.geometry()
    assert (g.x(), g.y(), g.width(), g.height()) == (100, 50, 800, 450)


def test_overlays_are_excluded_from_screen_capture(qtbot, monkeypatch):
    # Our own drawings must never be read back by the minimap capture (it would track itself).
    from lolhelper import overlay as ov

    calls = []
    monkeypatch.setattr(ov, "_native_windows", lambda: True)
    monkeypatch.setattr(ov.winutil, "make_click_through", lambda h: calls.append(("click", h)))
    monkeypatch.setattr(ov.winutil, "exclude_from_capture", lambda h: calls.append(("exclude", h)))
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.show_alert(Alert("X", "big"), 200)
    assert ("exclude", int(o.winId())) in calls and ("click", int(o.winId())) in calls


def _ink_rows(o):
    from PySide6.QtGui import QColor, QImage

    img = QImage(o.width(), o.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    o.render(img)
    rows = [y for y in range(0, o.height(), 2) if any(img.pixelColor(x, y).alpha() > 0 for x in range(0, o.width(), 4))]
    return rows


def test_alert_sits_where_the_game_announces_at_announcement_size(qtbot):
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.place_on((0, 0, 2560, 1440))
    o.show_alert(Alert("DRAGON IN 30s", "big"), 2000)
    rows = _ink_rows(o)
    top, bottom = min(rows), max(rows)
    assert 0.15 * 1440 <= top and bottom <= 0.26 * 1440  # upper middle, not the centre of the screen
    assert 25 <= bottom - top <= 70  # about the size of the game's own announcements


def test_alert_uses_league_like_font(qapp):
    from lolhelper.overlay import ALERT_FONT_FAMILY, load_fonts

    assert load_fonts() and ALERT_FONT_FAMILY == "Cinzel"
