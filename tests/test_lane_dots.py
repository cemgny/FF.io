from PySide6.QtGui import QColor, QImage

from lolhelper.lane.dots import COLOURS, ROLES, LaneDots

CLIENT = (0, 0, 2560, 1440)
STATES = (("TOP", "ok"), ("JNG", "miss"), ("MID", "dead"), ("BOT", "none"), ("SUP", "ok"))


def render(w: LaneDots) -> QImage:
    img = QImage(w.width(), w.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    w.render(img)
    return img


def make(qtbot, states=STATES):
    w = LaneDots()
    qtbot.addWidget(w)
    w.place_beside((1000, 1290), 44, CLIENT, beside_tiles=True)
    w.set_states(states)
    return w


def test_roles_in_map_order():
    assert ROLES == ("TOP", "JNG", "MID", "BOT", "SUP")


def test_hidden_without_states(qtbot):
    w = make(qtbot)
    assert w.isVisible() and w.last_labels == list(ROLES)
    w.set_states(None)
    assert not w.isVisible()


def test_each_dot_has_its_status_colour(qtbot):
    w = make(qtbot)
    img = render(w)
    for i, (_, status) in enumerate(STATES):
        c = w.dot_center(i)
        got = img.pixelColor(round(c.x()), round(c.y()))
        want = COLOURS[status]
        assert abs(got.red() - want.red()) < 30 and abs(got.green() - want.green()) < 30, (status, got.name())


def test_sits_right_of_the_tiles_at_the_same_height(qtbot):
    w = make(qtbot)
    tiles_w = 2 * 44 + 6 + 2 * 4
    assert w.x() > 1000 + tiles_w and w.x() <= 1000 + tiles_w + 8
    assert w.y() == 1290 and w.height() == 44 + 2 * 4


def test_takes_the_tiles_spot_when_tiles_are_off(qtbot):
    w = make(qtbot)
    w.place_beside((1000, 1290), 44, CLIENT, beside_tiles=False)
    assert (w.x(), w.y()) == (1000, 1290)


def test_goes_left_of_the_tiles_when_no_room_on_the_right(qtbot):
    w = make(qtbot)
    w.place_beside((2500, 1290), 44, CLIENT, beside_tiles=True)
    assert w.geometry().right() < 2500 and w.x() >= 0


def test_gank_column_is_framed_in_gold_and_says_gank(qtbot):
    w = make(qtbot)
    w.set_states(STATES, waves={"TOP": 0.3}, gank=frozenset({"TOP"}))
    assert w.last_labels == ["GANK", "JNG", "MID", "BOT", "SUP"]
    r = w.column_rect(0)
    edge = render(w).pixelColor(round(r.left() + 1), round(r.center().y()))
    assert edge.red() > 150 and edge.green() > 110 and edge.blue() < 120, edge.name()   # gold frame


def test_wave_marker_sits_where_the_waves_meet(qtbot):
    w = make(qtbot)
    w.set_states(STATES, waves={"TOP": 0.2, "MID": 0.8, "BOT": None})
    left, right = w.wave_marker(0, 0.2), w.wave_marker(2, 0.8)
    assert left.x() - w.column_rect(0).left() < right.x() - w.column_rect(2).left()   # left = our end of the lane
    img = render(w)
    c = img.pixelColor(round(left.x()), round(left.y()))
    assert c.red() > 200 and c.green() > 200 and c.blue() > 200, c.name()          # a bright tick


def test_wave_bars_only_under_lanes_with_minions(qtbot):
    w = make(qtbot)
    w.set_states(STATES, waves={"TOP": 0.5, "JNG": 0.5, "SUP": 0.5})
    assert w.wave_columns() == [0]       # JNG and SUP never get a bar, a lane without minions neither
