"""System tray icon: status tooltip, feature toggles, quit."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import overlay

STATUS_TEXT = {
    "waiting": "Feeder.io – Waiting for a game",
    "active": "Feeder.io – Active",
    "unsupported": "Feeder.io – Mode not supported",
}


def _icon() -> QIcon:
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(200, 155, 60))
    p.setPen(QColor(40, 30, 10))
    p.drawEllipse(2, 2, 28, 28)
    p.end()
    return QIcon(pm)


SIZE_PRESETS = (80, 90, 100, 110, 125, 150)   # the gear panel steps through 60-200% in 10s


class LolTray(QSystemTrayIcon):
    def __init__(self, settings, cursor_lock, on_quit: Callable[[], None], on_change: Callable[[], None],
                 on_calibrate: Callable[[], None] | None = None,
                 on_move_objectives: Callable[[bool], None] | None = None,
                 on_move_build_panel: Callable[[bool], None] | None = None,
                 on_last_report: Callable[[], None] | None = None):
        super().__init__(_icon())
        self._settings = settings
        self._cursor_lock = cursor_lock
        self._on_change = on_change
        menu = QMenu()
        self.cursor_action = QAction("Cursor lock", menu, checkable=True)
        self.dragon_action = QAction("Dragon alerts", menu, checkable=True)
        self.jungler_action = QAction("Jungler tracking", menu, checkable=True)
        self.champ_action = QAction("Champion select", menu, checkable=True)
        self.sound_action = QAction("Sound", menu, checkable=True)
        self.objectives_action = QAction("Objective timers", menu, checkable=True)
        self.lane_action = QAction("Lane indicators", menu, checkable=True)
        self.lane_action.toggled.connect(self._lane_toggled)
        self.miss_action = QAction("Miss alerts", menu, checkable=True)
        self.dots_action = QAction("Lane status dots", menu, checkable=True)
        self.dots_action.toggled.connect(self._dots_toggled)
        self.jungler_sound_action = QAction("Jungler spotted sound", menu, checkable=True)
        self.jungler_sound_action.toggled.connect(self._jungler_sound_toggled)
        self.miss_action.toggled.connect(self._miss_toggled)
        self.objectives_action.toggled.connect(self._objectives_toggled)
        self.move_objectives_action = QAction("Move objective timers", menu, checkable=True)
        self.build_action = QAction("Build panel", menu, checkable=True)
        self.build_action.toggled.connect(self._build_toggled)
        self.postgame_action = QAction("Post-game report", menu, checkable=True)
        self.postgame_action.toggled.connect(self._postgame_toggled)
        last_report_action = QAction("Last game report", menu)
        if on_last_report is not None:
            last_report_action.triggered.connect(on_last_report)
        self.capture_action = QAction("Hide from screen capture", menu, checkable=True)
        self.capture_action.toggled.connect(self._capture_toggled)
        self.move_build_action = QAction("Move build panel", menu, checkable=True)
        if on_move_build_panel is not None:
            self.move_build_action.toggled.connect(on_move_build_panel)
        if on_move_objectives is not None:
            self.move_objectives_action.toggled.connect(on_move_objectives)
        self.sound_action.toggled.connect(self._sound_toggled)
        self.champ_action.toggled.connect(self._champ_toggled)
        calibrate_action = QAction("Calibrate minimap", menu)
        self.calibrate_action = calibrate_action
        quit_action = QAction("Quit", menu)
        self.cursor_action.toggled.connect(self._cursor_toggled)
        self.dragon_action.toggled.connect(self._dragon_toggled)
        self.jungler_action.toggled.connect(self._jungler_toggled)
        if on_calibrate is not None:
            calibrate_action.triggered.connect(on_calibrate)
        quit_action.triggered.connect(on_quit)
        menu.addAction(self.cursor_action)
        menu.addAction(self.dragon_action)
        menu.addAction(self.jungler_action)
        menu.addAction(self.champ_action)
        menu.addAction(self.sound_action)
        menu.addAction(self.objectives_action)
        menu.addAction(self.lane_action)
        menu.addAction(self.miss_action)
        menu.addAction(self.dots_action)
        menu.addAction(self.jungler_sound_action)
        menu.addAction(self.build_action)
        menu.addAction(self.capture_action)
        size_menu = menu.addMenu("Overlay size")
        group = QActionGroup(size_menu)
        group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self.size_actions: list[QAction] = []
        for value in SIZE_PRESETS:
            action = QAction(f"{value}%", size_menu, checkable=True)
            action.setActionGroup(group)
            action.triggered.connect(lambda _=False, v=value: self._size_chosen(v))
            size_menu.addAction(action)
            self.size_actions.append(action)
        self._size_group = group
        menu.addSeparator()
        menu.addAction(self.postgame_action)
        menu.addAction(last_report_action)
        menu.addAction(calibrate_action)
        menu.addAction(self.move_objectives_action)
        menu.addAction(self.move_build_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self._menu = menu  # keep a reference: the tray does not own the menu
        self.setContextMenu(menu)
        self.sync()
        self.set_status("waiting")

    def toggle_actions(self) -> list:
        """The on/off switches, in menu order, for the in-game settings panel (no move modes, no Quit)."""
        return [self.cursor_action, self.dragon_action, self.jungler_action, self.champ_action, self.sound_action,
                self.objectives_action, self.lane_action, self.miss_action, self.dots_action,
                self.jungler_sound_action, self.build_action, self.postgame_action, self.capture_action]

    def panel_actions(self) -> list:
        """What the in-game settings panel lists: the switches, then the calibration button."""
        return [*self.toggle_actions(), self.calibrate_action]

    def sync(self) -> None:
        """Reflect the current state (e.g. after a hotkey toggled something)."""
        for action, value in (
            (self.cursor_action, self._cursor_lock.enabled),
            (self.dragon_action, self._settings.dragon_alerts_enabled),
            (self.jungler_action, self._settings.minimap_tracking_enabled),
            (self.champ_action, self._settings.champ_select_enabled),
            (self.sound_action, self._settings.sound_enabled),
            (self.objectives_action, self._settings.objective_tiles_enabled),
            (self.lane_action, self._settings.lane_hud_enabled),
            (self.miss_action, self._settings.miss_alerts_enabled),
            (self.dots_action, self._settings.lane_dots_enabled),
            (self.jungler_sound_action, self._settings.jungler_sound_enabled),
            (self.build_action, self._settings.build_panel_enabled),
            (self.capture_action, self._settings.hide_from_capture),
            (self.postgame_action, self._settings.postgame_report_enabled),
        ):
            action.blockSignals(True)
            action.setChecked(value)
            action.blockSignals(False)
        for action, preset in zip(getattr(self, "size_actions", []), SIZE_PRESETS):
            action.blockSignals(True)
            action.setChecked(preset == self._settings.overlay_scale)
            action.blockSignals(False)

    def set_status(self, state: str) -> None:
        self.setToolTip(STATUS_TEXT.get(state, STATUS_TEXT["waiting"]))

    def _cursor_toggled(self, checked: bool) -> None:
        if self._cursor_lock.enabled != checked:
            self._cursor_lock.toggle()
        self._settings.cursor_lock_enabled = self._cursor_lock.enabled
        self._on_change()

    def _dragon_toggled(self, checked: bool) -> None:
        self._settings.dragon_alerts_enabled = checked
        self._on_change()

    def _size_chosen(self, value: int) -> None:
        self._settings.overlay_scale = value
        self._on_change()
        self.sync()

    def _postgame_toggled(self, checked: bool) -> None:
        self._settings.postgame_report_enabled = checked
        self._on_change()

    def _capture_toggled(self, checked: bool) -> None:
        self._settings.hide_from_capture = checked
        overlay.set_capture_hidden(checked)
        self._on_change()

    def _build_toggled(self, checked: bool) -> None:
        self._settings.build_panel_enabled = checked
        self._on_change()

    def _jungler_sound_toggled(self, checked: bool) -> None:
        self._settings.jungler_sound_enabled = checked
        self._on_change()

    def _lane_toggled(self, checked: bool) -> None:
        self._settings.lane_hud_enabled = checked
        self._on_change()

    def _miss_toggled(self, checked: bool) -> None:
        self._settings.miss_alerts_enabled = checked
        self._on_change()

    def _dots_toggled(self, checked: bool) -> None:
        self._settings.lane_dots_enabled = checked
        self._on_change()

    def _objectives_toggled(self, checked: bool) -> None:
        self._settings.objective_tiles_enabled = checked
        self._on_change()

    def _sound_toggled(self, checked: bool) -> None:
        self._settings.sound_enabled = checked
        self._on_change()

    def _champ_toggled(self, checked: bool) -> None:
        self._settings.champ_select_enabled = checked
        self._on_change()

    def _jungler_toggled(self, checked: bool) -> None:
        self._settings.minimap_tracking_enabled = checked
        self._on_change()


def build_tray(app, settings, cursor_lock, on_quit, on_change=lambda: None, on_calibrate=None,
               on_move_objectives=None, on_move_build_panel=None, on_last_report=None) -> LolTray:
    tray = LolTray(settings, cursor_lock, on_quit, on_change, on_calibrate, on_move_objectives, on_move_build_panel,
                   on_last_report)
    tray.setParent(app)
    tray.show()
    return tray
