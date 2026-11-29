"""System tray icon: status tooltip, feature toggles, quit."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

STATUS_TEXT = {
    "waiting": "LoL Helper – Oyun bekleniyor",
    "active": "LoL Helper – Aktif",
    "unsupported": "LoL Helper – Bu mod desteklenmiyor",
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


class LolTray(QSystemTrayIcon):
    def __init__(self, settings, cursor_lock, on_quit: Callable[[], None], on_change: Callable[[], None]):
        super().__init__(_icon())
        self._settings = settings
        self._cursor_lock = cursor_lock
        self._on_change = on_change
        menu = QMenu()
        self.cursor_action = QAction("İmleç kilidi", menu, checkable=True)
        self.dragon_action = QAction("Ejderha uyarıları", menu, checkable=True)
        quit_action = QAction("Çıkış", menu)
        self.cursor_action.toggled.connect(self._cursor_toggled)
        self.dragon_action.toggled.connect(self._dragon_toggled)
        quit_action.triggered.connect(on_quit)
        menu.addAction(self.cursor_action)
        menu.addAction(self.dragon_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self._menu = menu  # keep a reference: the tray does not own the menu
        self.setContextMenu(menu)
        self.sync()
        self.set_status("waiting")

    def sync(self) -> None:
        """Reflect the current state (e.g. after a hotkey toggled something)."""
        for action, value in (
            (self.cursor_action, self._cursor_lock.enabled),
            (self.dragon_action, self._settings.dragon_alerts_enabled),
        ):
            action.blockSignals(True)
            action.setChecked(value)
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


def build_tray(app, settings, cursor_lock, on_quit, on_change=lambda: None) -> LolTray:
    tray = LolTray(settings, cursor_lock, on_quit, on_change)
    tray.setParent(app)
    tray.show()
    return tray
