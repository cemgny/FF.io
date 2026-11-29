"""Minimap calibration driven by the OS mouse state: in game the game keeps clicks and keys, so the window
never needs focus. Drag a box, then press the on-screen SAVE / CANCEL buttons."""

import pytest
from PySide6.QtCore import Qt

from lolhelper.minimap.calibrate import DEFAULT_MINIMAP_BP, CalibrationWindow


class FakeInput:
    def __init__(self):
        self.shift, self.down, self.pos = False, False, (0, 0)

    def __call__(self):
        return self.shift, self.down, self.pos


def make(qtbot, client=(0, 0, 1000, 500), bp=None):
    inp = FakeInput()
    win = CalibrationWindow(client, bp if bp is not None else [], read_input=inp)
    qtbot.addWidget(win)
    win.poll()               # first look at the mouse: nothing held
    return win, inp


def drag(win, inp, start, end, shift=False):
    inp.shift, inp.pos, inp.down = shift, start, True
    win.poll()
    inp.pos = end
    win.poll()
    inp.down = False
    win.poll()


def press_button(win, inp, name):
    r = win.button_rect(name)
    inp.pos, inp.down = (win.x() + r.center().x(), win.y() + r.center().y()), True
    win.poll()
    inp.down = False
    win.poll()


def test_drag_a_box_then_save(qtbot):
    win, inp = make(qtbot)
    drag(win, inp, (800, 300), (950, 450))
    with qtbot.waitSignal(win.saved, timeout=1000) as blocker:
        press_button(win, inp, "save")
    assert blocker.args[0] == [8000, 6000, 9500, 9000]


def test_starts_from_the_default_box_and_cancel_button_cancels(qtbot):
    win, inp = make(qtbot, client=(0, 0, 5120, 1440))
    assert win.current_bp() == DEFAULT_MINIMAP_BP
    with qtbot.waitSignal(win.cancelled, timeout=1000):
        press_button(win, inp, "cancel")


def test_a_single_click_keeps_the_box(qtbot):
    win, inp = make(qtbot, bp=[8000, 6000, 9500, 9000])
    drag(win, inp, (870, 370), (871, 371))
    assert win.current_bp() == [8000, 6000, 9500, 9000]


def test_shift_makes_it_square(qtbot):
    win, inp = make(qtbot)
    drag(win, inp, (800, 300), (950, 420), shift=True)
    x0, y0, x1, y1 = win._box
    assert x1 - x0 == y1 - y0 == 150


def test_the_click_that_opened_it_is_not_a_drag(qtbot):
    inp = FakeInput()
    inp.down, inp.pos = True, (100, 100)            # still holding the button from the gear panel click
    win = CalibrationWindow((0, 0, 1000, 500), [8000, 6000, 9500, 9000], read_input=inp)
    qtbot.addWidget(win)
    win.poll()
    inp.pos = (400, 400)
    win.poll()
    inp.down = False
    win.poll()
    assert win.current_bp() == [8000, 6000, 9500, 9000]


def test_lets_clicks_through_and_never_needs_focus(qtbot):
    win, _ = make(qtbot)
    assert win.windowFlags() & Qt.WindowType.WindowTransparentForInput


def test_closed_any_way_reports_cancel(qtbot):
    win, _ = make(qtbot)
    win.show()
    with qtbot.waitSignal(win.cancelled, timeout=1000):
        win.close()



@pytest.mark.parametrize("client", [(0, 0, 1920, 1080), (0, 0, 2560, 1440), (0, 0, 3440, 1440), (0, 0, 5120, 1440)])
def test_default_box_sits_on_the_minimap_corner_at_every_resolution(qtbot, client):
    win, _ = make(qtbot, client=client)
    x0, y0, x1, y1 = win._box
    w, h = client[2] - client[0], client[3] - client[1]
    assert x1 - x0 == y1 - y0 == round(435 / 1440 * h)            # LoL's minimap scales with height
    assert w - x1 == round(22 / 1440 * h) and h - y1 == round(23 / 1440 * h)   # bottom-right corner
