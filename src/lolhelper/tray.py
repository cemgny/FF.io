"""System tray icon: status tooltip, feature toggles, quit."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import overlay, theme, voice

STATUS_TEXT = {
    "waiting": "Feeder.io – Waiting for a game",
    "active": "Feeder.io – Active",
    "unsupported": "Feeder.io – Mode not supported",
}


def _icon() -> QIcon:
    """A gold F on dark glass, drawn here so the app ships no image files."""
    icon = QIcon()
    for size in (16, 24, 32, 64):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(theme.INK)
        p.setPen(QPen(theme.GOLD, max(1.0, size / 16)))
        p.drawRoundedRect(QRectF(1.5, 1.5, size - 3, size - 3), size * 0.22, size * 0.22)
        u = size / 16
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.GOLD_BRIGHT)
        p.drawRect(QRectF(5 * u, 4 * u, 2 * u, 8.5 * u))       # stem
        p.drawRect(QRectF(5 * u, 4 * u, 6.5 * u, 2 * u))       # top arm
        p.drawRect(QRectF(5 * u, 7.5 * u, 5 * u, 1.8 * u))     # middle arm
        p.end()
        icon.addPixmap(pm)
    return icon


SIZE_PRESETS = (80, 90, 100, 110, 125, 150)   # the gear panel steps through 60-200% in 10s


class LolTray(QSystemTrayIcon):
    def __init__(self, settings, cursor_lock, on_quit: Callable[[], None], on_change: Callable[[], None],
                 on_calibrate: Callable[[], None] | None = None,
                 on_move_objectives: Callable[[bool], None] | None = None,
                 on_move_build_panel: Callable[[bool], None] | None = None,
                 on_last_report: Callable[[], None] | None = None,
                 on_reset_hints: Callable[[], None] | None = None,
                 on_trends: Callable[[], None] | None = None,
                 on_update: Callable[[], None] | None = None):
        super().__init__(_icon())
        self._settings = settings
        self._cursor_lock = cursor_lock
        self._on_change = on_change
        menu = QMenu()
        self.cursor_action = QAction("Cursor lock", menu, checkable=True)
        self.dragon_action = QAction("Dragon alerts", menu, checkable=True)
        self.jungler_action = QAction("Jungler tracking", menu, checkable=True)
        self.mirror_action = QAction("Minimap mirror", menu, checkable=True)
        self.mirror_action.toggled.connect(self._mirror_toggled)
        self.champ_action = QAction("Champion select", menu, checkable=True)
        self.sound_action = QAction("Sound", menu, checkable=True)
        self.objectives_action = QAction("Objective timers", menu, checkable=True)
        self.lane_action = QAction("Lane indicators", menu, checkable=True)
        self.lane_action.toggled.connect(self._lane_toggled)
        self.objective_calls_action = QAction("Objective calls", menu, checkable=True)
        self.objective_calls_action.toggled.connect(lambda on: self._set("objective_calls_enabled", on))
        self.spikes_action = QAction("Power spikes", menu, checkable=True)
        self.spikes_action.toggled.connect(lambda on: self._set("power_spike_alerts_enabled", on))
        self.vision_action = QAction("Vision reminders", menu, checkable=True)
        self.vision_action.toggled.connect(lambda on: self._set("vision_reminders_enabled", on))
        self.benchmark_action = QAction("10 and 20 minute check", menu, checkable=True)
        self.benchmark_action.toggled.connect(lambda on: self._set("benchmark_enabled", on))
        self.skill_action = QAction("Skill order marker", menu, checkable=True)
        self.skill_action.toggled.connect(lambda on: self._set("skill_marker_enabled", on))
        self.jungle_action = QAction("Jungle calls", menu, checkable=True)
        self.jungle_action.toggled.connect(self._jungle_toggled)
        self.route_action = QAction("Jungle route (first clear)", menu, checkable=True)
        self.route_action.toggled.connect(lambda on: self._set("jungle_route_enabled", on))
        self.route_red_action = QAction("Route starts at red buff", menu, checkable=True)
        self.route_red_action.toggled.connect(lambda on: self._set("jungle_route_start", "red" if on else "blue"))
        self.miss_action = QAction("Miss alerts", menu, checkable=True)
        self.dots_action = QAction("Lane status dots", menu, checkable=True)
        self.dots_action.toggled.connect(self._dots_toggled)
        self.voice_action = QAction("Voice calls", menu, checkable=True)
        self.voice_action.toggled.connect(lambda on: self._set("voice_calls_enabled", on))
        self.voice_list_action = QAction("Show voice call list", menu, checkable=True)   # in-game panel only
        self.voice_list_action.toggled.connect(lambda _on: self._on_change())
        self.voice_juno_action = QAction("Voice artist: Juno (off: Skye)", menu, checkable=True)
        self.voice_juno_action.toggled.connect(lambda on: self._voice_chosen("juno" if on else "skye"))
        self.voice_clip_actions: dict[str, QAction] = {}
        self.voice_name_actions: dict[str, QAction] = {}
        self.jungler_sound_action = QAction("Jungler spotted sound", menu, checkable=True)
        self.jungler_sound_action.toggled.connect(self._jungler_sound_toggled)
        self.miss_action.toggled.connect(self._miss_toggled)
        self.objectives_action.toggled.connect(self._objectives_toggled)
        self.move_objectives_action = QAction("Move objective timers", menu, checkable=True)
        self.build_action = QAction("Build panel", menu, checkable=True)
        self.build_action.toggled.connect(self._build_toggled)
        self.postgame_action = QAction("Post-game report", menu, checkable=True)
        self.postgame_action.toggled.connect(self._postgame_toggled)
        self.review_action = QAction("Claude review after each game", menu, checkable=True)
        self.review_action.toggled.connect(lambda on: self._set("ai_review_enabled", on))
        self.plan_action = QAction("Claude game plan in champion select", menu, checkable=True)
        self.plan_action.toggled.connect(lambda on: self._set("ai_plan_enabled", on))
        self.scout_action = QAction("Loading screen scouting", menu, checkable=True)
        self.scout_action.toggled.connect(lambda on: self._set("scout_enabled", on))
        last_report_action = QAction("Last game report", menu)
        if on_last_report is not None:
            last_report_action.triggered.connect(on_last_report)
        trends_action = QAction("Trends: last 20 games", menu)
        if on_trends is not None:
            trends_action.triggered.connect(on_trends)
        self.update_action = QAction("Check for updates", menu)
        if on_update is not None:
            self.update_action.triggered.connect(on_update)
        hints_action = QAction("Show the intro tips again", menu)
        if on_reset_hints is not None:
            hints_action.triggered.connect(on_reset_hints)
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
        for i, (_title, actions) in enumerate(self.sections()):
            if i:
                menu.addSeparator()
            for action in actions:
                if action is not self.voice_list_action:     # the menu has the list as a submenu instead
                    menu.addAction(action)
        menu.addSeparator()
        calls_menu = menu.addMenu("Voice call list")       # every spoken call, each with its own switch
        for group, title in voice.GROUP_TITLES.items():
            calls_menu.addSection(title)
            for clip, words in voice.SCRIPT.items():
                if voice.group_of(clip) != group:
                    continue
                action = QAction(words.rstrip("."), calls_menu, checkable=True)
                action.toggled.connect(lambda on, c=clip: self._voice_clip_toggled(c, on))
                calls_menu.addAction(action)
                self.voice_clip_actions[clip] = action
        voice_menu = menu.addMenu("Voice")
        voice_group = QActionGroup(voice_menu)
        for name in voice.VOICES:
            action = QAction(name.title(), voice_menu, checkable=True)
            action.setActionGroup(voice_group)
            action.triggered.connect(lambda _=False, n=name: self._voice_chosen(n))
            voice_menu.addAction(action)
            self.voice_name_actions[name] = action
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
        menu.addAction(last_report_action)
        menu.addAction(trends_action)
        menu.addAction(calibrate_action)
        menu.addAction(self.move_objectives_action)
        menu.addAction(self.move_build_action)
        menu.addAction(hints_action)
        menu.addAction(self.update_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self._menu = menu  # keep a reference: the tray does not own the menu
        self.setContextMenu(menu)
        self.sync()
        self.set_status("waiting")

    def sections(self) -> list[tuple[str, list]]:
        """The on/off switches grouped by what they are about: the tray menu and the in-game panel share this."""
        calls = [("Voice calls", [self.voice_juno_action, *self.voice_clip_actions.values()])]             if self.voice_list_action.isChecked() else []
        return [
            ("Alerts", [self.dragon_action, self.objective_calls_action, self.spikes_action, self.vision_action,
                        self.benchmark_action,
                        self.miss_action, self.jungler_sound_action, self.sound_action, self.voice_action,
                        self.voice_list_action]),
            *calls,
            ("On screen", [self.objectives_action, self.dots_action, self.lane_action, self.jungle_action,
                           self.route_action, self.route_red_action,
                           self.build_action, self.skill_action, self.jungler_action, self.mirror_action]),
            ("League client", [self.champ_action, self.plan_action, self.scout_action, self.postgame_action,
                               self.review_action]),
            ("System", [self.cursor_action, self.capture_action]),
        ]

    def toggle_actions(self) -> list:
        """The on/off switches, in menu order, for the in-game settings panel (no move modes, no Quit)."""
        return [action for _title, actions in self.sections() for action in actions]

    def panel_groups(self) -> dict[int, str]:
        """Row index -> heading for the in-game settings panel."""
        out, at = {}, 0
        for title, actions in self.sections():
            out[at] = title
            at += len(actions)
        return out

    def panel_actions(self) -> list:
        """What the in-game settings panel lists: the switches, then the calibration button."""
        return [*self.toggle_actions(), self.calibrate_action]

    def sync(self) -> None:
        """Reflect the current state (e.g. after a hotkey toggled something)."""
        for clip, action in self.voice_clip_actions.items():
            action.setChecked(clip not in self._settings.voice_off)
        chosen = self._settings.voice_name if self._settings.voice_name in voice.VOICES else voice.VOICES[0]
        for name, action in self.voice_name_actions.items():
            action.setChecked(name == chosen)
        self.voice_juno_action.setChecked(chosen == "juno")
        for action, value in (
            (self.cursor_action, self._cursor_lock.enabled),
            (self.dragon_action, self._settings.dragon_alerts_enabled),
            (self.jungler_action, self._settings.minimap_tracking_enabled),
            (self.mirror_action, self._settings.minimap_mirror_enabled),
            (self.champ_action, self._settings.champ_select_enabled),
            (self.sound_action, self._settings.sound_enabled),
            (self.objectives_action, self._settings.objective_tiles_enabled),
            (self.lane_action, self._settings.lane_hud_enabled),
            (self.jungle_action, self._settings.jungle_calls_enabled),
            (self.route_action, self._settings.jungle_route_enabled),
            (self.route_red_action, self._settings.jungle_route_start == "red"),
            (self.objective_calls_action, self._settings.objective_calls_enabled),
            (self.spikes_action, self._settings.power_spike_alerts_enabled),
            (self.vision_action, self._settings.vision_reminders_enabled),
            (self.voice_action, self._settings.voice_calls_enabled),
            (self.benchmark_action, self._settings.benchmark_enabled),
            (self.skill_action, self._settings.skill_marker_enabled),
            (self.miss_action, self._settings.miss_alerts_enabled),
            (self.dots_action, self._settings.lane_dots_enabled),
            (self.jungler_sound_action, self._settings.jungler_sound_enabled),
            (self.build_action, self._settings.build_panel_enabled),
            (self.capture_action, self._settings.hide_from_capture),
            (self.postgame_action, self._settings.postgame_report_enabled),
            (self.review_action, self._settings.ai_review_enabled),
            (self.plan_action, self._settings.ai_plan_enabled),
            (self.scout_action, self._settings.scout_enabled),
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

    def _voice_clip_toggled(self, clip: str, on: bool) -> None:
        if on == (clip not in self._settings.voice_off):
            return
        off = set(self._settings.voice_off) - {clip} if on else set(self._settings.voice_off) | {clip}
        self._settings.voice_off = sorted(off)
        self._on_change()

    def _voice_chosen(self, name: str) -> None:
        if name != self._settings.voice_name:
            self._settings.voice_name = name
            self._on_change()
            self.sync()

    def _set(self, field: str, checked: bool) -> None:
        setattr(self._settings, field, checked)
        self._on_change()

    def _mirror_toggled(self, checked: bool) -> None:
        self._settings.minimap_mirror_enabled = checked
        self._on_change()

    def _jungle_toggled(self, checked: bool) -> None:
        self._settings.jungle_calls_enabled = checked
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
               on_move_objectives=None, on_move_build_panel=None, on_last_report=None,
               on_reset_hints=None, on_trends=None, on_update=None) -> LolTray:
    tray = LolTray(settings, cursor_lock, on_quit, on_change, on_calibrate, on_move_objectives, on_move_build_panel,
                   on_last_report, on_reset_hints, on_trends, on_update)
    tray.setParent(app)
    tray.show()
    return tray
