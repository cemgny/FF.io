import pytest

from lolhelper.quick_settings import Gear, QuickSettings, SettingsPanel, Stepper

CLIENT = (0, 0, 2560, 1440)
TILES = (1500, 1180)   # objective tiles window top-left
PX = 44


class FakeAction:
    def __init__(self, text, checked, checkable=True):
        self._text, self._checked, self.triggered = text, checked, 0
        self._checkable = checkable

    def isCheckable(self):
        return self._checkable

    def text(self):
        return self._text

    def isChecked(self):
        return self._checked

    def trigger(self):
        self.triggered += 1
        self._checked = not self._checked


class FakeInput:
    def __init__(self):
        self.shift, self.down, self.pos = False, False, (0, 0)

    def __call__(self):
        return self.shift, self.down, self.pos


def make(qtbot):
    gear, panel = Gear(), SettingsPanel()
    qtbot.addWidget(gear)
    qtbot.addWidget(panel)
    actions = [FakeAction("Dragon alerts", True), FakeAction("Sound", False), FakeAction("Build panel", True)]
    inp = FakeInput()
    qs = QuickSettings(gear, panel, lambda: [("Alerts", actions)], inp)
    qs.place(TILES, PX, CLIENT)
    qs.set_active(True)
    return qs, gear, panel, actions, inp


def click(qs, inp, pos, shift=False):
    inp.shift, inp.pos, inp.down = shift, pos, False
    qs.tick()
    inp.down = True
    qs.tick()
    inp.down = False
    qs.tick()


def center(w):
    return w.x() + w.width() // 2, w.y() + w.height() // 2


def test_gear_sits_left_of_the_tiles_on_their_row(qtbot):
    _, gear, _, _, _ = make(qtbot)
    assert gear.isVisible() and gear.geometry().right() < TILES[0] and gear.y() >= TILES[1]
    assert gear.y() + gear.height() <= TILES[1] + PX + 8


def test_click_on_the_gear_opens_the_switches_and_again_closes(qtbot):
    qs, gear, panel, actions, inp = make(qtbot)
    click(qs, inp, center(gear))
    assert panel.isVisible() and panel.items == [("Dragon alerts", True), ("Sound", False), ("Build panel", True)]
    assert panel.geometry().bottom() < TILES[1]           # opens upward, above the whole tiles row
    click(qs, inp, center(gear))
    assert not panel.isVisible()


def test_click_on_a_row_flips_that_switch_and_stays_open(qtbot):
    qs, gear, panel, actions, inp = make(qtbot)
    click(qs, inp, center(gear))
    r = panel.row_rect(1)
    click(qs, inp, (panel.x() + r.center().x(), panel.y() + r.center().y()))
    assert actions[1].triggered == 1 and actions[0].triggered == actions[2].triggered == 0
    assert panel.isVisible() and panel.items[1] == ("Sound", True)


def test_click_elsewhere_closes_without_changing_anything(qtbot):
    qs, gear, panel, actions, inp = make(qtbot)
    click(qs, inp, center(gear))
    click(qs, inp, (200, 200))
    assert not panel.isVisible() and all(a.triggered == 0 for a in actions)


def test_shift_click_is_a_drag_not_a_click(qtbot):
    qs, gear, panel, _, inp = make(qtbot)
    click(qs, inp, center(gear), shift=True)
    assert not panel.isVisible()


def test_holding_the_button_does_not_repeat(qtbot):
    qs, gear, panel, actions, inp = make(qtbot)
    click(qs, inp, center(gear))
    r = panel.row_rect(0)
    inp.pos, inp.down = (panel.x() + r.center().x(), panel.y() + r.center().y()), True
    for _ in range(5):
        qs.tick()
    assert actions[0].triggered == 1


def test_nothing_out_of_game_and_the_panel_closes(qtbot):
    qs, gear, panel, actions, inp = make(qtbot)
    click(qs, inp, center(gear))
    qs.set_active(False)                                  # left the game / alt-tabbed
    assert not gear.isVisible() and not panel.isVisible()
    click(qs, inp, (gear.x() + 5, gear.y() + 5))
    assert not panel.isVisible()


def test_panel_stays_on_screen(qtbot):
    qs, gear, panel, _, inp = make(qtbot)
    qs.place((5, 30), PX, CLIENT)                         # tiles dragged to the top-left corner
    click(qs, inp, center(gear))
    g = panel.geometry()
    assert g.left() >= 0 and g.top() >= 0 and g.right() < CLIENT[2] and g.bottom() < CLIENT[3]


def test_tray_lists_its_switches_for_the_in_game_panel(qtbot):
    from lolhelper.config import Settings
    from lolhelper.tray import LolTray

    class Lock:
        enabled = False

    tray = LolTray(Settings(), Lock(), on_quit=lambda: None, on_change=lambda: None)
    texts = [a.text() for a in tray.toggle_actions()]
    assert "Dragon alerts" in texts and "Build panel" in texts and "Lane status dots" in texts
    assert not any(t.startswith("Move") for t in texts) and "Quit" not in texts
    assert all(a.isCheckable() for a in tray.toggle_actions())


def test_hide_from_capture_is_a_switch_in_the_tray_and_the_gear_panel(qtbot, monkeypatch):
    from lolhelper import overlay
    from lolhelper.config import Settings
    from lolhelper.tray import LolTray

    class Lock:
        enabled = False

    applied, saved = [], []
    monkeypatch.setattr(overlay, "set_capture_hidden", applied.append)
    s = Settings()
    tray = LolTray(s, Lock(), on_quit=lambda: None, on_change=lambda: saved.append(1))
    action = next(a for a in tray.toggle_actions() if a.text() == "Hide from screen capture")
    assert not action.isChecked()
    action.trigger()
    assert s.hide_from_capture is True and applied == [True] and saved == [1]


def make_sized(qtbot, scale=100, miss=5):
    gear, panel = Gear(), SettingsPanel()
    qtbot.addWidget(gear)
    qtbot.addWidget(panel)
    actions = [FakeAction("Sound", True)]
    state = {"scale": scale, "miss": miss}
    inp = FakeInput()
    steppers = {"Sound": [
        Stepper("Overlay size", lambda: state["scale"], lambda v: state.update(scale=v), 60, 200, 10, "{}%"),
        Stepper("MISS after", lambda: state["miss"], lambda v: state.update(miss=v), 3, 30, 1, "{} s"),
    ]}
    qs = QuickSettings(gear, panel, lambda: [("Sound", actions)], inp, steppers=steppers)
    qs.place(TILES, PX, CLIENT)
    qs.set_active(True)
    return qs, gear, panel, state, inp


def test_size_row_steps_the_overlay_size(qtbot):
    qs, gear, panel, state, inp = make_sized(qtbot)
    click(qs, inp, center(gear))
    assert panel.stepper_texts == [("Overlay size", "100%"), ("MISS after", "5 s")]
    plus, minus = panel.stepper_button(0, +1), panel.stepper_button(0, -1)
    click(qs, inp, (panel.x() + plus.center().x(), panel.y() + plus.center().y()))
    assert state["scale"] == 110 and panel.isVisible()
    click(qs, inp, (panel.x() + minus.center().x(), panel.y() + minus.center().y()))
    click(qs, inp, (panel.x() + minus.center().x(), panel.y() + minus.center().y()))
    assert state["scale"] == 90


def test_size_stops_at_its_limits(qtbot):
    qs, gear, panel, state, inp = make_sized(qtbot, scale=200)
    click(qs, inp, center(gear))
    plus = panel.stepper_button(0, +1)
    click(qs, inp, (panel.x() + plus.center().x(), panel.y() + plus.center().y()))
    assert state["scale"] == 200


def test_tray_has_overlay_size_presets(qtbot):
    from lolhelper.config import Settings
    from lolhelper.tray import LolTray

    class Lock:
        enabled = False

    saved, s = [], Settings()
    tray = LolTray(s, Lock(), on_quit=lambda: None, on_change=lambda: saved.append(1))
    presets = {a.text(): a for a in tray.size_actions}
    assert "100%" in presets and presets["100%"].isChecked()
    presets["125%"].trigger()
    assert s.overlay_scale == 125 and saved == [1]
    s.overlay_scale = 150
    tray.sync()
    assert presets["150%"].isChecked() and not presets["125%"].isChecked()


def test_a_button_row_runs_its_action_and_closes_the_panel(qtbot):
    gear, panel = Gear(), SettingsPanel()
    qtbot.addWidget(gear)
    qtbot.addWidget(panel)
    calibrate = FakeAction("Calibrate minimap", False, checkable=False)
    actions = [FakeAction("Sound", True), calibrate]
    inp = FakeInput()
    qs = QuickSettings(gear, panel, lambda: [("Alerts", actions)], inp)
    qs.place(TILES, PX, CLIENT)
    qs.set_active(True)
    click(qs, inp, center(gear))
    assert panel.items == [("Sound", True), ("Calibrate minimap", None)]     # no switch on a button row
    r = panel.row_rect(1)
    click(qs, inp, (panel.x() + r.center().x(), panel.y() + r.center().y()))
    assert calibrate.triggered == 1 and not panel.isVisible()            # out of the way of the minimap


def test_tray_offers_calibration_in_the_gear_panel(qtbot):
    from lolhelper.config import Settings
    from lolhelper.tray import LolTray

    class Lock:
        enabled = False

    opened = []
    tray = LolTray(Settings(), Lock(), on_quit=lambda: None, on_change=lambda: None,
                   on_calibrate=lambda: opened.append(1))
    button = dict(tray.sections())["Map & jungle"][-1]
    assert button.text() == "Calibrate minimap" and not button.isCheckable()
    button.trigger()
    assert opened == [1]


def test_miss_row_steps_the_miss_time_by_a_second(qtbot):
    qs, gear, panel, state, inp = make_sized(qtbot, miss=5)
    click(qs, inp, center(gear))
    plus, minus = panel.stepper_button(1, +1), panel.stepper_button(1, -1)
    click(qs, inp, (panel.x() + plus.center().x(), panel.y() + plus.center().y()))
    assert state == {"scale": 100, "miss": 6} and panel.stepper_texts[1] == ("MISS after", "6 s")
    for _ in range(5):
        click(qs, inp, (panel.x() + minus.center().x(), panel.y() + minus.center().y()))
    assert state["miss"] == 3                                   # never below 3 s


# ---- categories -------------------------------------------------------------------------------------------
def make_paged(qtbot, long=20):
    gear, panel = Gear(), SettingsPanel()
    qtbot.addWidget(gear)
    qtbot.addWidget(panel)
    pages = [("Alerts", [FakeAction("Dragon alerts", True), FakeAction("Miss alerts", True)]),
             ("Voice calls", [FakeAction(f"Call {i}", True) for i in range(long)])]
    size = {"v": 100}
    inp = FakeInput()
    qs = QuickSettings(gear, panel, lambda: pages, inp, steppers={
        "Alerts": [Stepper("Size", lambda: size["v"], lambda v: size.update(v=v), 60, 200, 10, "{}%")]})
    qs.place(TILES, PX, CLIENT)
    qs.set_active(True)
    return qs, gear, panel, pages, inp


def at(panel, rect):
    return round(panel.x() + rect.center().x()), round(panel.y() + rect.center().y())


def test_a_category_shows_only_its_own_rows_and_the_panel_keeps_its_size(qtbot):
    qs, gear, panel, pages, inp = make_paged(qtbot)
    click(qs, inp, center(gear))
    assert panel.pages == ["Alerts", "Voice calls"] and [t for t, _ in panel.items] == ["Dragon alerts", "Miss alerts"]
    assert panel.stepper_texts == [("Size", "100%")]
    before = panel.geometry()
    click(qs, inp, at(panel, panel.page_rect(1)))
    assert panel.isVisible() and len(panel.items) == 20 and panel.stepper_texts == [] and panel.geometry() == before
    click(qs, inp, at(panel, panel.row_rect(13)))                       # second column
    assert pages[1][1][13].triggered == 1 and sum(a.triggered for a in pages[1][1]) == 1
    click(qs, inp, center(gear))
    click(qs, inp, center(gear))
    assert panel.page == 1                                              # opens where it was left


def test_every_row_and_category_stays_inside_the_panel(qtbot):
    for long in (3, 12, 13, 20):
        qs, gear, panel, pages, inp = make_paged(qtbot, long)
        for page in (0, 1):
            click(qs, inp, center(gear)) if not panel.isVisible() else None
            click(qs, inp, at(panel, panel.page_rect(page)))
            rects = [panel.row_rect(i) for i in range(len(panel.items))] + [panel.page_rect(i) for i in range(2)]
            rects += [panel.stepper_button(i, 1) for i in range(len(panel.stepper_texts))]
            assert all(0 <= r.left() and r.right() <= panel.width() and r.bottom() <= panel.height() for r in rects)
            assert not any(a.intersects(b) for i, a in enumerate(rects) for b in rects[i + 1:])
            panel.grab()


def test_the_real_settings_stay_short_and_the_tray_menu_too(qtbot):
    from lolhelper.config import Settings
    from lolhelper.tray import LolTray

    class Lock:
        enabled = False

    tray = LolTray(Settings(), Lock(), on_quit=lambda: None, on_change=lambda: None)
    actions = [a for _, actions in tray.sections() for a in actions]
    assert len(actions) == len(set(map(id, actions)))                   # each switch in one category
    assert max(SettingsPanel.rows_for(len(a), 1) for _, a in tray.sections()) <= 11
    top = [a for a in tray.contextMenu().actions() if not a.isSeparator()]
    assert len(top) <= 11 and top[-1].text() == "Quit"
