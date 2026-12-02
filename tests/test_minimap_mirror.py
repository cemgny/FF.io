import numpy as np
from PySide6.QtGui import QColor, QImage

from lolhelper.config import Settings
from lolhelper.dragger import RESIZE_STEP_PX, ShiftDrag, ShiftResize, panel_target, scale_target
from lolhelper.minimap.geometry import MAP_SIZE
from lolhelper.minimap.mirror import MinimapMirror, MirrorController, MirrorGrabber, frame_image
from lolhelper.minimap.overlay import MISS_MARK

CLIENT = (0, 0, 5120, 1440)
CALIBRATED = [9000, 6800, 9900, 10000]    # a 461 px square at the bottom right of a 5120x1440 client


class FakeGrabber:
    def __init__(self):
        self.rects = []

    def set_rect(self, rect):
        self.rects.append(rect)


def setup(qtbot, **settings):
    s = Settings(minimap_rect_bp=list(CALIBRATED), minimap_mirror_enabled=True, **settings)
    mirror, grabber = MinimapMirror(), FakeGrabber()
    qtbot.addWidget(mirror)
    return s, mirror, grabber, MirrorController(s, mirror, grabber)


def red_frame(side=40):
    frame = np.zeros((side, side, 3), dtype=np.uint8)
    frame[:, :, 2] = 255     # BGR: red
    return frame


def test_a_capture_becomes_an_image_with_the_same_colours():
    img = frame_image(red_frame())
    assert (img.width(), img.height()) == (40, 40) and img.pixelColor(5, 5) == QColor(255, 0, 0)


def test_the_grabber_captures_only_while_it_has_a_rectangle():
    asked, frames = [], []
    g = MirrorGrabber(grab=lambda rect: (asked.append(rect), red_frame())[1])
    g.frame.connect(frames.append)
    assert g.step() is False and asked == []
    g.set_rect((10, 20, 50, 60))
    assert g.step() is True and asked == [(10, 20, 50, 60)] and isinstance(frames[0], QImage)


def test_the_mirror_shows_in_game_at_the_minimaps_size_and_feeds_the_grabber(qtbot):
    s, mirror, grabber, c = setup(qtbot)
    c.tick(True, CLIENT)
    assert mirror.isVisible() and mirror.width() == mirror.height() == 461
    assert grabber.rects[-1] == (4608, 979, 5069, 1440)
    assert 0 <= mirror.x() and mirror.x() + mirror.width() < 5120 and mirror.y() + mirror.height() < 1440


def test_it_is_off_outside_a_game_when_switched_off_or_uncalibrated(qtbot):
    s, mirror, grabber, c = setup(qtbot)
    c.tick(True, CLIENT)
    c.tick(False, CLIENT)
    assert not mirror.isVisible() and grabber.rects[-1] is None and not mirror.has_frame
    s.minimap_mirror_enabled = False
    c.tick(True, CLIENT)
    assert not mirror.isVisible()
    s.minimap_mirror_enabled, s.minimap_rect_bp = True, []
    c.tick(True, CLIENT)
    assert not mirror.isVisible() and grabber.rects[-1] is None
    assert Settings().minimap_mirror_enabled is False      # opt-in


def test_it_goes_where_it_was_put_and_follows_its_size(qtbot):
    s, mirror, _, c = setup(qtbot, minimap_mirror_bp=[5000, 2500], minimap_mirror_scale=150)
    c.tick(True, CLIENT)
    assert (mirror.x(), mirror.y()) == (2560, 360) and mirror.width() == round(461 * 1.5)


def test_shift_drag_moves_it_and_shift_right_drag_resizes_it(qtbot):
    s, mirror, _, c = setup(qtbot, minimap_mirror_bp=[5000, 2500])
    saves = []
    c.tick(True, CLIENT)

    class Inp:
        shift, down, pos = True, False, (2600, 400)

        def __call__(self):
            return self.shift, self.down, self.pos

    inp = Inp()
    drag = ShiftDrag([panel_target(s, mirror, lambda: CLIENT, lambda: saves.append("moved"), "minimap_mirror_bp",
                                   "minimap mirror")], inp)
    drag.tick()
    inp.down = True
    drag.tick()
    inp.pos = (1600, 500)
    drag.tick()
    inp.down = False
    drag.tick()
    assert (mirror.x(), mirror.y()) == (1560, 460) and saves == ["moved"]
    c.tick(True, CLIENT)
    assert (mirror.x(), mirror.y()) == (1560, 460)          # the next tick agrees with the saved spot

    inp.pos = (1600, 500)
    size = ShiftResize([scale_target("minimap mirror", [mirror], s, "minimap_mirror_scale",
                                     lambda: saves.append("sized"), lambda: c.tick(True, CLIENT))], inp)
    size.tick()
    inp.down = True
    size.tick()
    inp.pos = (1600 - 3 * RESIZE_STEP_PX, 500)
    size.tick()
    inp.down = False
    size.tick()
    assert s.minimap_mirror_scale == 70 and mirror.width() == round(461 * 0.7) and saves[-1] == "sized"


def test_it_draws_the_map_and_our_marks_on_it(qtbot):
    s, mirror, _, c = setup(qtbot)
    c.tick(True, CLIENT)
    mirror.set_frame(frame_image(red_frame()))
    mirror.set_marks(None, [(MAP_SIZE / 2, MAP_SIZE / 2)])
    img = QImage(mirror.width(), mirror.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    mirror.render(img)
    assert img.pixelColor(40, 40) == QColor(255, 0, 0)                    # the captured map, stretched
    mid = mirror.width() // 2
    yellow = sum(1 for x in range(mid - 30, mid + 30) for y in range(mid - 30, mid + 30)
                 if img.pixelColor(x, y) == MISS_MARK)
    assert yellow > 10                                                    # the "?" where a laner went missing
