"""Entry point: poll the game, route alerts to the overlay, run tray, hotkeys and cursor lock."""

from __future__ import annotations

import argparse
import atexit
import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from . import winutil
from .config import load_settings, save_settings, settings_path
from .cursorlock import CursorLock
from .hotkeys import HotkeyManager
from .liveclient import LiveClientSource, ReplaySource, SnapshotSource
from .overlay import AlertOverlay
from .session import GameSession
from .tray import build_tray

log = logging.getLogger("lolhelper")
CURSOR_TICK_MS = 100


class Poller(QThread):
    raw = Signal(object)

    def __init__(self, source: SnapshotSource, interval_s: float):
        super().__init__()
        self._source = source
        self._interval = interval_s
        self._stop = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            self.raw.emit(self._source.fetch())
            self._stop.wait(self._interval)

    def stop(self) -> None:
        self._stop.set()


def _parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="lolhelper")
    ap.add_argument("--replay", type=Path, help="kayıt dosyasını (jsonl) oyun yerine oynat")
    ap.add_argument("--replay-speed", type=float, default=1.0)
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # Qt 6 already makes the process per-monitor-v2 DPI aware; turning its scaling off
    # keeps Qt coordinates equal to the physical pixels Win32 reports for the LoL window.
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)

    path = settings_path()
    settings = load_settings(path)

    def persist() -> None:
        save_settings(settings, path)

    if args.replay:
        source: SnapshotSource = ReplaySource(args.replay)
        interval = settings.poll_interval_s / max(args.replay_speed, 0.01)
    else:
        source = LiveClientSource()
        interval = settings.poll_interval_s

    session = GameSession(settings)
    overlay = AlertOverlay()
    cursor_lock = CursorLock(winutil, enabled=settings.cursor_lock_enabled)
    atexit.register(winutil.clip_cursor, None)  # never leave the cursor trapped

    poller = Poller(source, interval)
    hotkeys = HotkeyManager()

    def quit_app() -> None:
        poller.stop()
        poller.wait(2000)
        cursor_lock.release()
        hotkeys.unregister_all()
        persist()
        app.quit()

    tray = build_tray(app, settings, cursor_lock, on_quit=quit_app, on_change=persist)

    def toggle_cursor_lock() -> None:
        settings.cursor_lock_enabled = cursor_lock.toggle()
        tray.sync()
        persist()

    def toggle_dragon() -> None:
        settings.dragon_alerts_enabled = not settings.dragon_alerts_enabled
        tray.sync()
        persist()

    app.installNativeEventFilter(hotkeys)
    for spec, callback in (
        (settings.hotkey_cursor_lock, toggle_cursor_lock),
        (settings.hotkey_dragon, toggle_dragon),
    ):
        if not hotkeys.register(spec, callback):
            tray.showMessage("LoL Helper", f"Kısayol kullanılamıyor: {spec}", QSystemTrayIcon.MessageIcon.Warning, 4000)

    def on_raw(raw) -> None:
        alerts = session.on_raw(raw)
        tray.set_status(session.state)
        hwnd = winutil.find_lol_window()
        if hwnd:
            overlay.place_on(winutil.get_client_rect(hwnd))
        else:
            g = app.primaryScreen().geometry()
            overlay.place_on((g.x(), g.y(), g.x() + g.width(), g.y() + g.height()))
        for alert in alerts:
            log.info("uyarı: %s", alert.text)
            overlay.show_alert(alert, settings.alert_duration_ms)

    poller.raw.connect(on_raw)
    cursor_timer = QTimer()
    cursor_timer.timeout.connect(cursor_lock.tick)
    cursor_timer.start(CURSOR_TICK_MS)

    poller.start()
    log.info("LoL Helper çalışıyor (%s)", f"replay: {args.replay}" if args.replay else "canlı")
    return app.exec()
