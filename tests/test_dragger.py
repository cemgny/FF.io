import sys

import pytest

from lolhelper.config import Settings
from lolhelper.dragger import DragTarget, ShiftDrag, panel_target, tiles_group_target
from lolhelper.objective_tiles import ObjectiveTiles, pos_from_point

CLIENT = (0, 0, 2560, 1440)


class FakeInput:
    """What the watcher reads each tick: (shift held, left button held, cursor)."""

    def __init__(self):
        self.shift, self.down, self.pos = False, False, (0, 0)

    def __call__(self):
        return self.shift, self.down, self.pos


class Box:
    def __init__(self, x=100, y=100, w=50, h=40, visible=True):
        self.x, self.y, self.w, self.h, self.visible = x, y, w, h, visible
        self.moves, self.drops = [], []

    def target(self, name="box"):
        return DragTarget(
            name,
            areas=lambda: [(self.x, self.y, self.x + self.w, self.y + self.h)] if self.visible else [],
            origin=lambda: (self.x, self.y),
            move_to=lambda x, y: (self.moves.append((x, y)), setattr(self, "x", x), setattr(self, "y", y)),
            drop=lambda x, y: self.drops.append((x, y)),
        )


def drag(watch, inp, start, path, shift=True):
    inp.shift, inp.pos, inp.down = shift, start, False
    watch.tick()
    inp.down = True
    watch.tick()
    for p in path:
        inp.pos = p
        watch.tick()
    inp.down = False
    watch.tick()


def test_shift_drag_follows_the_cursor_and_drops_once():
    box, inp = Box(), FakeInput()
    watch = ShiftDrag([box.target()], inp)
    drag(watch, inp, (110, 120), [(160, 120), (210, 70)])
    assert box.moves == [(150, 100), (200, 50)]       # the grab point stays under the cursor
    assert box.drops == [(200, 50)] and not watch.dragging


def test_plain_click_without_shift_does_nothing():
    box, inp = Box(), FakeInput()
    watch = ShiftDrag([box.target()], inp)
    drag(watch, inp, (110, 120), [(300, 300)], shift=False)
    assert box.moves == [] and box.drops == []


def test_click_outside_or_on_a_hidden_overlay_does_nothing():
    box, hidden, inp = Box(), Box(x=500, visible=False), FakeInput()
    watch = ShiftDrag([box.target(), hidden.target()], inp)
    drag(watch, inp, (10, 10), [(300, 300)])
    drag(watch, inp, (510, 110), [(600, 300)])
    assert box.moves == hidden.moves == [] and box.drops == hidden.drops == []


def test_button_already_held_when_shift_goes_down_is_not_a_drag():
    box, inp = Box(), FakeInput()
    watch = ShiftDrag([box.target()], inp)
    inp.pos, inp.down = (110, 120), True      # e.g. holding the button in game, then pressing Shift
    watch.tick()
    inp.shift = True
    watch.tick()
    inp.pos = (300, 300)
    watch.tick()
    assert box.moves == []


def test_letting_go_of_shift_mid_drag_keeps_dragging_until_release():
    box, inp = Box(), FakeInput()
    watch = ShiftDrag([box.target()], inp)
    inp.shift, inp.pos = True, (110, 120)
    watch.tick()
    inp.down = True
    watch.tick()
    inp.shift, inp.pos = False, (130, 120)
    watch.tick()
    inp.down = False
    watch.tick()
    assert box.moves == [(120, 100)] and box.drops == [(120, 100)]


def test_no_move_calls_while_the_cursor_rests():
    box, inp = Box(), FakeInput()
    watch = ShiftDrag([box.target()], inp)
    drag(watch, inp, (110, 120), [(110, 120), (110, 120)])
    assert box.moves == [] and box.drops == [(100, 100)]


# ---- the real overlays ---------------------------------------------------------------------------------

def shown(qtbot, w, x, y):
    qtbot.addWidget(w)
    w.show()
    w.move(x, y)
    return w


def test_dragging_the_tiles_moves_the_group_and_saves(qtbot):
    from lolhelper.lane.dots import LaneDots

    s, saves = Settings(), []
    tiles = shown(qtbot, ObjectiveTiles(), 1000, 1100)
    tiles.place(CLIENT, [], 44)
    tiles.move(1000, 1100)
    dots = shown(qtbot, LaneDots(), 1110, 1100)
    target = tiles_group_target(s, tiles, [dots], lambda: CLIENT, lambda: saves.append(1))
    inp = FakeInput()
    watch = ShiftDrag([target], inp)
    drag(watch, inp, (1120, 1120), [(1220, 1070)])     # grabbed by the dots strip
    assert (tiles.x(), tiles.y()) == (1100, 1050) and (dots.x(), dots.y()) == (1210, 1050)
    assert s.objective_tiles_pos == pos_from_point(CLIENT, (1100, 1050)) and saves == [1]


def test_dragging_the_build_panel_saves_its_spot(qtbot):
    from lolhelper.build.panel import BuildPanel

    s, saves = Settings(), []
    panel = shown(qtbot, BuildPanel(), 2000, 300)
    target = panel_target(s, panel, lambda: CLIENT, lambda: saves.append(1))
    inp = FakeInput()
    watch = ShiftDrag([target], inp)
    drag(watch, inp, (2010, 310), [(1510, 410)])
    assert (panel.x(), panel.y()) == (1500, 400)
    assert s.build_panel_bp == [round(1500 * 10000 / 2560), round(400 * 10000 / 1440)] and saves == [1]


def test_drags_stay_on_screen(qtbot):
    s = Settings()
    tiles = shown(qtbot, ObjectiveTiles(), 1000, 1100)
    tiles.place(CLIENT, [], 44)
    tiles.move(1000, 1100)
    target = tiles_group_target(s, tiles, [], lambda: CLIENT, lambda: None)
    inp = FakeInput()
    drag(ShiftDrag([target], inp), inp, (1010, 1110), [(-500, 5000)])
    assert tiles.x() >= 0 and tiles.geometry().bottom() < 1440


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_drag_input_reads_the_os_state():
    from lolhelper import winutil

    shift, down, (x, y) = winutil.drag_input()
    assert isinstance(shift, bool) and isinstance(down, bool) and isinstance(x, int) and isinstance(y, int)
