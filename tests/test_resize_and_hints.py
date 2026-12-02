from lolhelper.config import ELEMENT_SCALE_MAX, ELEMENT_SCALE_MIN, Settings, _settings_from
from lolhelper.dragger import RESIZE_STEP_PX, ResizeTarget, ShiftResize, scale_target
from lolhelper.hints import HINTS, MIN_SEEN_S, PAUSE_S, SHOW_S, HintBubble, Hints, callout_spot
from lolhelper.lane.state import MissTracker
from lolhelper.minimap.detect import Sighting

CLIENT = (0, 0, 2560, 1440)


class FakeInput:
    """What the watcher reads each tick: (shift held, right button held, cursor)."""

    def __init__(self):
        self.shift, self.down, self.pos = False, False, (0, 0)

    def __call__(self):
        return self.shift, self.down, self.pos


class Knob:
    def __init__(self, value=100, area=(100, 100, 200, 150)):
        self.value, self.area, self.sets, self.drops = value, area, [], 0

    def target(self):
        def drop():
            self.drops += 1
        return ResizeTarget("knob", lambda: [self.area], lambda: self.value,
                            lambda v: (self.sets.append(v), setattr(self, "value", v)), drop)


def pull(watch, inp, start, xs, shift=True):
    inp.shift, inp.pos, inp.down = shift, start, False
    watch.tick()
    inp.down = True
    watch.tick()
    for x in xs:
        inp.pos = (x, start[1])
        watch.tick()
    inp.down = False
    watch.tick()


# ---- Shift + right-drag ---------------------------------------------------------------------------------

def test_pulling_right_grows_step_by_step_and_left_shrinks():
    knob, inp = Knob(), FakeInput()
    watch = ShiftResize([knob.target()], inp)
    pull(watch, inp, (150, 120), [150 + RESIZE_STEP_PX, 150 + 3 * RESIZE_STEP_PX, 150 - 2 * RESIZE_STEP_PX])
    assert knob.sets == [110, 130, 80] and knob.drops == 1 and not watch.resizing


def test_a_small_wobble_changes_nothing():
    knob, inp = Knob(), FakeInput()
    pull(ShiftResize([knob.target()], inp), inp, (150, 120), [150 + RESIZE_STEP_PX - 1, 150 - RESIZE_STEP_PX + 1])
    assert knob.sets == [] and knob.drops == 1


def test_no_shift_or_outside_the_element_does_nothing():
    knob, inp = Knob(), FakeInput()
    watch = ShiftResize([knob.target()], inp)
    pull(watch, inp, (150, 120), [400], shift=False)
    pull(watch, inp, (10, 10), [400])
    assert knob.sets == [] and knob.drops == 0


def test_the_size_stops_at_its_limits():
    knob, inp = Knob(value=ELEMENT_SCALE_MAX - 10), FakeInput()
    watch = ShiftResize([knob.target()], inp)
    pull(watch, inp, (150, 120), [150 + 20 * RESIZE_STEP_PX])
    assert knob.value == ELEMENT_SCALE_MAX
    pull(watch, inp, (150, 120), [150 - 80 * RESIZE_STEP_PX])
    assert knob.value == ELEMENT_SCALE_MIN


def test_resizing_the_champion_select_panel_saves_its_size(qtbot):
    from lolhelper.champselect.panel import WIDTH, ChampSelectPanel

    s, saves = Settings(), []
    panel = ChampSelectPanel()
    qtbot.addWidget(panel)
    panel.set_scale(s.champ_panel_scale / 100)
    panel.show()
    panel.move(300, 200)
    assert s.champ_panel_scale == 150 and panel.width() == round(WIDTH * 1.5)
    target = scale_target("champion select", [panel], s, "champ_panel_scale", lambda: saves.append(1),
                          lambda: panel.set_scale(s.champ_panel_scale / 100))
    inp = FakeInput()
    pull(ShiftResize([target], inp), inp, (320, 220), [320 + 2 * RESIZE_STEP_PX])
    assert s.champ_panel_scale == 170 and panel.width() == round(WIDTH * 1.7) and saves == [1]


def test_the_panel_is_drawn_again_at_the_new_size(qtbot):
    from lolhelper.champselect.panel import ChampSelectPanel
    from tests.test_champ_panel import VIEW, Images, Names

    p = ChampSelectPanel()
    qtbot.addWidget(p)
    p.show_view(VIEW, Names(), Images(), None, "")
    small_h, small_icon = p.height(), p.item_tiles[0].width()
    p.set_scale(1.5)
    assert p.height() > small_h * 1.3 and p.item_tiles[0].width() == round(small_icon * 1.5)
    assert "font-size: 18px" in p.styleSheet()      # the 12 px body text
    p.set_scale(1.0)
    assert p.height() == small_h


def test_the_tiles_have_their_own_size_on_top_of_the_overlay_size():
    from lolhelper.objective_tiles import row_origin

    base = row_origin(CLIENT, Settings())[2]
    assert row_origin(CLIENT, Settings(tiles_scale=200))[2] == 2 * base
    assert row_origin(CLIENT, Settings(tiles_scale=200, overlay_scale=50))[2] == base


def test_sizes_outside_the_limits_fall_back_to_the_default():
    s = _settings_from({"champ_panel_scale": 5000, "tiles_scale": 10, "build_panel_scale": 180})
    assert (s.champ_panel_scale, s.tiles_scale, s.build_panel_scale) == (150, 100, 180)


# ---- one-time intro hints ---------------------------------------------------------------------------------

class FakeBubble:
    def __init__(self):
        self.shown, self.at, self.said = False, (0, 0), []

    def width(self):
        return 330

    def height(self):
        return 100

    def set_hint(self, title, text):
        self.said.append(title)

    def move(self, x, y):
        self.at = (x, y)

    def show(self):
        self.shown = True

    def hide(self):
        self.shown = False


def make_hints(visible):
    s, bubble, saves, clock = Settings(), FakeBubble(), [], [0.0]
    anchors = {h.key: (lambda k=h.key: (1000, 900, 1100, 950) if k in visible else None) for h in HINTS}
    hints = Hints(s, bubble, anchors, lambda anchor: CLIENT, lambda: saves.append(1), clock=lambda: clock[0])
    return hints, s, bubble, saves, clock


def test_a_hint_shows_once_for_an_element_on_screen():
    visible = {"tiles"}
    hints, s, bubble, saves, clock = make_hints(visible)
    hints.tick()
    assert bubble.shown and bubble.said == ["Objective timers"] and s.hints_seen == 0
    clock[0] = SHOW_S + 0.1
    hints.tick()
    assert not bubble.shown and s.hints_seen == 1 << 1 and saves == [1]
    clock[0] += PAUSE_S + 60
    hints.tick()
    assert not bubble.shown and bubble.said == ["Objective timers"]     # never again


def test_hints_come_one_at_a_time():
    hints, s, bubble, _, clock = make_hints({"tiles", "dots"})
    hints.tick()
    clock[0] = SHOW_S + 0.1
    hints.tick()
    clock[0] += PAUSE_S / 2
    hints.tick()
    assert not bubble.shown                     # a short pause between two
    clock[0] += PAUSE_S
    hints.tick()
    assert bubble.shown and bubble.said == ["Objective timers", "Enemy lanes"]


def test_a_hint_that_only_flashed_is_offered_again():
    visible = {"build"}
    hints, s, bubble, _, clock = make_hints(visible)
    hints.tick()
    visible.clear()
    clock[0] = MIN_SEEN_S - 1
    hints.tick()
    assert not bubble.shown and s.hints_seen == 0
    visible.add("build")
    clock[0] += PAUSE_S + 0.1
    hints.tick()
    assert bubble.shown and bubble.said == ["Next items", "Next items"]


def test_reset_shows_them_all_again():
    hints, s, _, saves, _ = make_hints(set())
    s.hints_seen = 0b1111111
    hints.reset()
    assert s.hints_seen == 0 and saves == [1]


def test_every_hint_has_its_own_bit():
    assert len({h.bit for h in HINTS}) == len(HINTS) == len({h.key for h in HINTS})


def test_the_callout_stays_on_screen_and_off_other_elements():
    anchor = (1000, 900, 1100, 950)
    assert callout_spot(anchor, (330, 100), CLIENT, []) == (1000, 790)                       # above
    assert callout_spot(anchor, (330, 100), CLIENT, [(1000, 700, 1300, 890)]) == (1000, 960)   # that is taken: below
    x, y = callout_spot((2500, 10, 2550, 40), (330, 100), CLIENT, [])
    assert 0 <= x and x + 330 <= 2560 and 0 <= y and y + 100 <= 1440


def test_the_bubble_grows_with_its_text(qtbot):
    b = HintBubble()
    qtbot.addWidget(b)
    b.set_hint("Short", "One line.")
    short = b.height()
    b.set_hint(HINTS[0].title, HINTS[0].text)
    assert b.height() > short
    b.grab()   # paints without error


# ---- "?" on the minimap where a missing laner was last seen ---------------------------------------------------

MID = (7400.0, 7400.0)


def sight(key, xy, team="CHAOS"):
    return Sighting(key, team, xy, 0.9)


def missing_tracker():
    m = MissTracker(min_unseen_s=5.0)
    m.update(100.0, [sight("Ahri", MID), sight("Garen", (7000.0, 7000.0), "ORDER")], {"Ahri": "MID"}, {"MID": True},
             set(), "CHAOS")
    return m


def test_a_missing_laner_leaves_a_mark_where_they_were_last_seen():
    m = missing_tracker()
    for t in (102.0, 104.0):
        m.update(t, [sight("Garen", (5000.0, 5000.0), "ORDER")], {"Ahri": "MID"}, {"MID": True}, set(), "CHAOS")
    assert m.marks(104.0, set()) == []                 # not long enough yet
    m.update(106.0, [sight("Garen", (5000.0, 5000.0), "ORDER")], {"Ahri": "MID"}, {"MID": True}, set(), "CHAOS")
    assert m.marks(106.0, set()) == [MID]


def test_the_mark_goes_when_they_show_up_die_or_it_gets_old():
    m = missing_tracker()
    quiet = [sight("Garen", (5000.0, 5000.0), "ORDER")]
    for t in (102.0, 104.0, 106.0, 108.0):
        m.update(t, quiet, {"Ahri": "MID"}, {"MID": True}, set(), "CHAOS")
    assert m.marks(108.0, set()) == [MID]
    assert m.marks(108.0, {"Ahri"}) == []
    m.update(110.0, [sight("Ahri", (9000.0, 3000.0))], {"Ahri": "MID"}, {"MID": True}, set(), "CHAOS")
    assert m.marks(110.0, set()) == []
    m = missing_tracker()
    t = 100.0
    while t < 150.0:
        t += 2.0
        m.update(t, quiet, {"Ahri": "MID"}, {"MID": True}, set(), "CHAOS")
    assert m.marks(t, set()) == []                      # 45 s on, the spot means nothing


def test_the_overlay_draws_a_yellow_question_mark(qtbot):
    from PySide6.QtGui import QColor, QImage

    from lolhelper.minimap.geometry import MAP_SIZE, MinimapGeometry
    from lolhelper.minimap.overlay import MISS_MARK, MinimapOverlay

    o = MinimapOverlay()
    qtbot.addWidget(o)
    o.set_geometry(MinimapGeometry((0, 0, 300, 300)))
    o.set_marks([(MAP_SIZE / 2, MAP_SIZE / 2)])
    img = QImage(300, 300, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    o.render(img)
    yellow = sum(1 for x in range(130, 170) for y in range(130, 170) if img.pixelColor(x, y) == MISS_MARK)
    assert yellow > 10
    o.set_marks([])
    img.fill(QColor(0, 0, 0, 0))
    o.render(img)
    assert all(img.pixelColor(x, y).alpha() == 0 for x in range(130, 170, 4) for y in range(130, 170, 4))
