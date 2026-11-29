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


def _native(monkeypatch):
    from lolhelper import overlay as ov

    calls = []
    monkeypatch.setattr(ov, "_native_windows", lambda: True)
    monkeypatch.setattr(ov.winutil, "make_click_through", lambda h: calls.append(("click", h)))
    monkeypatch.setattr(ov.winutil, "set_capture_hidden", lambda h, hidden: calls.append(("hidden", h, hidden)))
    ov.set_capture_hidden(False)
    return ov, calls


def test_overlays_show_up_in_screen_shares_by_default(qtbot, monkeypatch):
    # Friends watching a stream or a screenshot should see them; only the minimap marks stay out (below).
    _, calls = _native(monkeypatch)
    o = AlertOverlay()
    qtbot.addWidget(o)
    o.show_alert(Alert("X", "big"), 200)
    hwnd = int(o.winId())
    assert ("hidden", hwnd, False) in calls and ("click", hwnd) in calls


def test_minimap_marks_never_show_in_captures(qtbot, monkeypatch):
    # The jungler tracker reads the minimap from a screen capture: it must never see its own circle and text.
    from lolhelper.minimap.overlay import MinimapOverlay

    _, calls = _native(monkeypatch)
    m = MinimapOverlay()
    qtbot.addWidget(m)
    m.show()
    assert ("hidden", int(m.winId()), True) in calls


def test_hide_from_capture_switch_applies_to_open_windows(qtbot, monkeypatch):
    from lolhelper.minimap.overlay import MinimapOverlay

    ov, calls = _native(monkeypatch)
    o, m = AlertOverlay(), MinimapOverlay()
    for w in (o, m):
        qtbot.addWidget(w)
        w.show()
    try:
        calls.clear()
        ov.set_capture_hidden(True)
        assert ("hidden", int(o.winId()), True) in calls and ("hidden", int(m.winId()), True) in calls
        calls.clear()
        ov.set_capture_hidden(False)
        assert ("hidden", int(o.winId()), False) in calls and ("hidden", int(m.winId()), True) in calls
    finally:
        ov.set_capture_hidden(False)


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
