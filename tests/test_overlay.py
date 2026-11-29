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
