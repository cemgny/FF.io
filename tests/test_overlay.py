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
