"""Entry point: poll the game, route alerts to the overlay, run tray, hotkeys and cursor lock."""

from __future__ import annotations

import argparse
import atexit
import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPoint, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from . import APP_NAME, winutil
from .config import (MISS_UNSEEN_MAX, MISS_UNSEEN_MIN, MISS_UNSEEN_STEP, OVERLAY_SCALE_MAX, OVERLAY_SCALE_MIN,
                     OVERLAY_SCALE_STEP, SettingsStore, log_path, settings_path)
from .cursorlock import CursorLock
from .dragon import Alert
from .hotkeys import HotkeyManager
from .champselect.controller import ChampSelectController
from .champselect.ddragon import StaticData
from .champselect.images import ImageStore
from .champselect.lcu import LcuClient, LcuWorker, find_lockfile
from .champselect.panel import ChampSelectPanel
from .champselect.stats import StatsService
from .postgame.controller import PostGameController
from .postgame.info import ChampionInfo
from .postgame.panel import PostGamePanel
from .liveclient import LiveClientSource, ReplaySource, SnapshotSource
from .minimap.calibrate import CalibrationWindow
from .minimap.controller import MinimapController
from .minimap.icons import IconStore
from .minimap.mirror import MinimapMirror, MirrorController, MirrorGrabber
from .minimap.overlay import MinimapOverlay
from .minimap.tracker import JunglerTracker
from .minimap.worker import VisionWorker
from .objective_tiles import ICON_URLS as OBJECTIVE_ICON_URLS
from .objective_tiles import ObjectiveTiles, ObjectiveTilesController, row_origin
from .lane.controller import LaneController
from .dragger import TICK_MS as DRAG_TICK_MS
from .dragger import ShiftDrag, ShiftResize, panel_target, scale_target, tiles_group_target, visible_rect
from .hints import HintBubble, Hints
from .quick_settings import Gear, QuickSettings, SettingsPanel, Stepper
from .lane.dots import LaneDots
from .lane.hud import LaneHud
from .lane.route import RouteTracker, route, route_for
from .benchmark import TIERS, LiveBenchmark
from .champselect.plan import PlanController
from .scout import ScoutController, ScoutPanel
from .lane.jungle import map_side
from .voice import VoiceCalls, clip_for_alert, clip_for_jungler, clip_for_reminder
from .postgame.history import average_cs
from .build.controller import BuildController
from .calls import ObjectiveCalls, PowerSpikes
from .skills import SkillController, SkillMarker
from . import VERSION
from .spike_feed import SpikeFeed
from .update import Updater, run_setup, temp_dir
from .vision import CONTROL_WARD, VisionReminders
from .build.panel import BuildPanel
from .overlay import AlertOverlay, set_capture_hidden
from .session import GameSession
from .sound import AlertSound, QtPlayer, sound_for
from .tray import build_tray

log = logging.getLogger("lolhelper")
CURSOR_TICK_MS = 100
MINIMAP_TICK_MS = 200
OBJECTIVES_TICK_MS = 250
TOGGLE_FEEDBACK_MS = 1500


class Poller(QThread):
    raw = Signal(object)

    def __init__(self, source: SnapshotSource, interval_s: float):
        super().__init__()
        self._source = source
        self._interval = interval_s
        self._stop = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            self.raw.emit(self._source.fetch())
            self._stop.wait(poll_wait(self._interval, time.monotonic() - started))

    def stop(self) -> None:
        self._stop.set()


def poll_wait(interval_s: float, elapsed_s: float) -> float:
    """Sleep that keeps polls on a fixed rate, so countdown seconds arrive evenly."""
    return round(max(0.0, interval_s - elapsed_s), 6)


def safe_shutdown(*steps: Callable[[], object]) -> None:
    """Run every shutdown step even if an earlier one fails (e.g. settings disk error)."""
    for step in steps:
        try:
            step()
        except Exception:  # noqa: BLE001 - shutdown must always reach app.quit()
            log.exception("shutdown step failed")


MOVE_HINT = "DRAG OR ARROW KEYS · ENTER TO LOCK"
MOVE_HINT_MS = 5000


def toggle_alert(label: str, enabled: bool) -> Alert:
    return Alert(f"{label} {'ON' if enabled else 'OFF'}", "big")


def _parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="feeder")
    ap.add_argument("--replay", type=Path, help="play a recording (jsonl) instead of the live game")
    ap.add_argument("--replay-speed", type=float, default=1.0)
    ap.add_argument("--diagnose", action="store_true",
                    help="look at the live game and minimap once, write the report to the log, exit")
    return ap.parse_args(argv)


def _diagnose(settings) -> int:
    import cv2

    from .diagnose import diagnose
    from .minimap.detect import detect_frame
    from .minimap.icons import IconStore
    from .minimap.worker import MssGrab

    cache = settings_path().parent / "cache"
    lines = diagnose(
        settings, cache, find_window=winutil.find_lol_window, client_rect=winutil.get_client_rect,
        foreground=winutil.foreground_window, fetch_game=LiveClientSource(timeout=2.0).fetch,
        icon=IconStore(cache / "icons").icons, grab=MssGrab(), detect=detect_frame,
        save_png=lambda path, img: cv2.imencode(".png", img)[1].tofile(str(path)))
    for line in lines:
        log.info("diagnose: %s", line)
    return 0


def _log_handlers(name: str = "feeder.log") -> list[logging.Handler]:
    """The console when there is one; plus feeder.log for the packaged app (rewritten at every start)."""
    handlers: list[logging.Handler] = []
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    path = log_path(name)
    if path is not None:
        try:
            handlers.append(logging.FileHandler(path, mode="w", encoding="utf-8"))
        except OSError:
            pass
    return handlers


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=_log_handlers("feeder-diagnose.log" if args.diagnose else "feeder.log")
                        or [logging.NullHandler()])

    # Qt 6 already makes the process per-monitor-v2 DPI aware; turning its scaling off
    # keeps Qt coordinates equal to the physical pixels Win32 reports for the LoL window.
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)

    store = SettingsStore(settings_path())
    settings = store.load()
    if args.diagnose:
        return _diagnose(settings)
    set_capture_hidden(settings.hide_from_capture)   # before any overlay window opens

    def persist() -> None:
        store.save(settings)

    if args.replay:
        source: SnapshotSource = ReplaySource(args.replay)
        interval = settings.poll_interval_s / max(args.replay_speed, 0.01)
    else:
        source = LiveClientSource()
        interval = settings.poll_interval_s

    session = GameSession(settings)
    overlay = AlertOverlay()
    sound = AlertSound(settings_path().parent / "cache" / "sounds")
    sound.prepare()
    voice = VoiceCalls(settings, QtPlayer())

    def alert_sound(alert) -> None:
        """An alert's spoken call when it has one, else its usual sound."""
        said = voice.say(clip_for_alert(alert.text))
        if not said or sound_for(alert) == "roar":       # the dragon roar always plays, call or no call
            sound.play(alert, settings.sound_enabled, settings.sound_volume)

    def jungler_sound() -> None:
        if not voice.say(clip_for_jungler(minimap.spotted_at, map_side)):
            sound.play_kind("caution", settings.sound_enabled, settings.sound_volume)

    def remind(title: str, text: str) -> None:
        spike_feed.push(static.item_icon_url(CONTROL_WARD), title, text)
        voice.say(clip_for_reminder(title))
    cursor_lock = CursorLock(winutil, enabled=settings.cursor_lock_enabled)
    atexit.register(winutil.clip_cursor, None)  # never leave the cursor trapped

    poller = Poller(source, interval)
    hotkeys = HotkeyManager()

    vision = VisionWorker(fps=settings.vision_fps)
    route_tracker = RouteTracker()
    minimap_overlay = MinimapOverlay()
    mirror_window, mirror_grabber = MinimapMirror(), MirrorGrabber()
    mirror_grabber.frame.connect(mirror_window.set_frame)
    mirror = MirrorController(settings, mirror_window, mirror_grabber)
    minimap = MinimapController(
        settings,
        IconStore(settings_path().parent / "cache" / "icons"),
        vision,
        JunglerTracker(settings.jungler_speed, settings.jungler_unknown_fraction),
        minimap_overlay,
        on_jungler_spotted=jungler_sound,
    )
    calibration: dict[str, CalibrationWindow | None] = {"window": None}
    calibration_offered = {"done": False}

    lcu = LcuClient(locate=lambda: find_lockfile(settings.league_dir))
    lcu_worker = LcuWorker(lcu)
    champ_panel = ChampSelectPanel()
    cache = settings_path().parent / "cache"
    img_store = ImageStore(cache / "img")

    def place_champ_panel(panel) -> None:
        hwnd = winutil.find_client_window()
        rect = winutil.get_client_rect(hwnd) if hwnd else None
        if rect:
            screen = app.screenAt(QPoint(rect[0] + 10, rect[1] + 10)) or app.primaryScreen()
        else:  # client not found: top-right corner of the main screen
            screen = app.primaryScreen()
            g = screen.geometry()
            rect = (g.x(), g.y() + 80, g.x() + g.width(), g.y() + g.height())
        g = screen.geometry()
        panel.place_beside(rect, (g.x(), g.y(), g.x() + g.width(), g.y() + g.height()))

    static = StaticData(cache / "ddragon")  # shared by champion select and the lane HUD
    champ = ChampSelectController(
        settings, persist, lcu, static,
        lambda version: StatsService(cache / "stats", version, settings.stats_tier),
        champ_panel, place=place_champ_panel, images=img_store,
    )
    lcu_worker.changed.connect(champ.on_lcu)

    # After the game: summary beside the client, full page in the browser, kept in reports/
    def postgame_info():
        if not static.version:
            static.load()
        return ChampionInfo(static, StatsService(cache / "stats", static.version, settings.stats_tier))

    postgame_panel = PostGamePanel()
    postgame = PostGameController(
        settings, lcu, info_factory=postgame_info, panel=postgame_panel,
        reports_dir=settings_path().parent / "reports", place=place_champ_panel,
        open_url=lambda path: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))),
    )
    postgame_panel.open_report.connect(postgame.open_report)
    lcu_worker.changed.connect(postgame.on_lcu)
    scout_panel = ScoutPanel(static.champion_name)

    def role_rates(champion_ids):
        """Where these champions are usually played. Background threads only (it may download stats)."""
        if not static.version:
            static.load()
        return StatsService(cache / "stats", static.version, settings.stats_tier).role_rates(champion_ids)

    scout = ScoutController(settings, lcu, scout_panel, role_rates=role_rates)
    lcu_worker.changed.connect(scout.on_lcu)

    def show_plan(plan) -> None:
        champ_panel.set_plan(plan)
        scout.set_plan(plan)

    game_plan = PlanController(settings, static, show_plan)
    lcu_worker.changed.connect(game_plan.on_lcu)
    champ_panel.import_all.connect(champ.on_import_all)
    champ_panel.rune_option_chosen.connect(champ.on_rune_option)
    champ_panel.core_option_chosen.connect(champ.on_core_option)

    tiles_window = ObjectiveTiles()
    objectives = ObjectiveTilesController(
        settings, tiles_window, icons_loader=lambda: {k: img_store.fetch(u) for k, u in OBJECTIVE_ICON_URLS.items()},
        on_move_end=lambda: tray.move_objectives_action.setChecked(False),   # tray exists before the first tick
    )

    def save_tiles_position(bp: list[int]) -> None:
        settings.objective_tiles_pos = bp
        persist()

    tiles_window.moved.connect(save_tiles_position)

    cursor_timer = QTimer()
    minimap_timer = QTimer()
    champ_focus_timer = QTimer()

    def champ_focus() -> None:
        client = winutil.find_client_window()
        fg = winutil.foreground_window()
        ours = fg != 0 and winutil.window_pid(fg) == os.getpid()  # e.g. the rune page list we opened
        champ.on_focus(bool(client) and (fg == client or ours))
    objectives_timer = QTimer()
    drag_timer = QTimer()

    def quit_app() -> None:
        safe_shutdown(
            cursor_timer.stop,  # first, so nothing re-clips the cursor during shutdown
            cursor_lock.release,
            minimap_timer.stop,
            champ_focus_timer.stop,
            objectives_timer.stop,
            drag_timer.stop,
            poller.stop,
            vision.stop,
            mirror_grabber.stop,
            lcu_worker.stop,
            lambda: poller.wait(2000),
            lambda: vision.wait(2000),
            lambda: mirror_grabber.wait(2000),
            lambda: lcu_worker.wait(3000),
            hotkeys.unregister_all,
            persist,
            app.quit,
        )

    def lol_client_rect():
        hwnd = winutil.find_lol_window()
        return winutil.get_client_rect(hwnd) if hwnd else None

    def open_calibration() -> None:
        if calibration["window"] is not None:
            return
        client = lol_client_rect()
        if client is None:
            g = app.primaryScreen().geometry()
            client = (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())
        cursor_lock.release()  # the user needs the mouse to draw the box
        win = CalibrationWindow(client, settings.minimap_rect_bp)

        def saved(bp: list[int]) -> None:
            settings.minimap_rect_bp = bp
            persist()
            overlay.show_alert(Alert("MINIMAP SAVED", "big"), TOGGLE_FEEDBACK_MS)

        def closed(*_args) -> None:
            calibration["window"] = None

        win.saved.connect(saved)
        win.saved.connect(closed)
        win.cancelled.connect(closed)
        calibration["window"] = win
        win.show()

    def screen_rect():
        g = app.primaryScreen().geometry()
        return (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())

    def move_objectives(on: bool) -> None:
        objectives.set_move_mode(on, lol_client_rect() or screen_rect())
        if on:
            overlay.show_alert(Alert(MOVE_HINT, "big"), MOVE_HINT_MS)

    def tick_objectives() -> None:
        hwnd = winutil.find_lol_window()
        client = winutil.get_client_rect(hwnd) if hwnd else None
        now = time.monotonic()
        front = bool(hwnd) and winutil.foreground_window() == hwnd
        objectives.tick(session, client, now, lol_in_front=front)
        scale = settings.overlay_scale / 100
        lane_hud.set_scale(scale * settings.lane_hud_scale / 100)
        build_panel.set_scale(scale * settings.build_panel_scale / 100)
        overlay.set_scale(scale)
        row = row_origin(client, settings) if client else None
        anchor = (*row, client) if row else None
        lane.on_raw(session, now, lol_in_front=front, anchor=anchor)
        lane.tick(now)
        marks = lane.miss_marks(now)
        minimap_overlay.set_marks(marks)
        if session.state != "active":
            route_tracker.reset()
        clear = route_for(session.snapshot if session.state == "active" else None, settings, route_tracker.done)
        minimap_overlay.set_route(clear)
        builds.tick(session, client, now, front)
        in_game = client is not None and front and session.state == "active"
        mirror.tick(in_game, client, minimap_overlay.current_view, marks, clear)
        clock = session.game_clock(now)
        objective_calls.tick(session, now, front, minimap.jungler_view(clock) if clock is not None else None)
        power_spikes.tick(session, now, front)
        vision_reminders.tick(session, now, front)
        benchmark.tick(session, now, front)
        scout_panel.set_scale(scale * settings.scout_scale / 100)
        if session.state == "active":
            scout.on_snapshot(session.snapshot, static.champion_id_for_key)
        scout.tick(client, front, clock if session.state == "active" else None)
        spike_feed.set_scale(scale * settings.feed_scale / 100)
        base = builds.base_build
        skills.tick(session, client, front, base.skill_order if base else (), adjusting(skill_marker))
        if in_game:
            spike_feed.place(client, settings.feed_bp)
            spike_feed.set_sample(adjusting(spike_feed))
        else:
            spike_feed.set_sample(False)
            if spike_feed.isVisible():
                spike_feed.clear()
        if row is not None:
            quick.place(row[:2], row[2], client)
        quick.set_active(in_game)

    def adjusting(widget) -> bool:
        """Shift is held with the cursor over `widget`'s spot (shown or not): show it, so it can be moved or sized."""
        shift, _down, (cx, cy) = winutil.drag_input()
        over = widget.x() <= cx < widget.x() + widget.width() and widget.y() <= cy < widget.y() + widget.height()
        return over and (shift or shift_drag.dragging or shift_resize.resizing)

    def role_build(champion_key: str, position: str | None):
        """(role, op.gg build for it): the position the game gave us, else the champion's main role.
        Background threads only (it may download stats)."""
        if not static.version:
            static.load()
        cid = static.champion_id_for_key(champion_key)
        if cid is None:
            return None, None
        stats = StatsService(cache / "stats", static.version, settings.stats_tier)
        role = position or stats.main_position(cid)
        build = stats.build(cid, role) if role else None
        picked = champ.chosen_core(cid)   # the core path imported in champion select, if another one was picked
        if build is not None and picked:
            build = replace(build, core=picked)
        return role, build

    def lane_profile(champion_key: str, position: str | None):
        role, build = role_build(champion_key, position)
        return role, (build.core if build else ())

    build_panel = BuildPanel()
    builds = BuildController(settings, build_panel, static, img_store,
                             base_build_loader=lambda key, position: role_build(key, position)[1],
                             on_move_end=lambda: tray.move_build_action.setChecked(False))

    def save_build_panel_position(bp: list[int]) -> None:
        settings.build_panel_bp = bp
        persist()

    build_panel.moved.connect(save_build_panel_position)

    def move_build_panel(on: bool) -> None:
        builds.set_move_mode(on, lol_client_rect() or screen_rect())
        if on:
            overlay.show_alert(Alert(MOVE_HINT, "big"), MOVE_HINT_MS)

    def toggle_build_panel() -> None:
        on = builds.toggle()
        tray.sync()
        persist()
        overlay.show_alert(toggle_alert("BUILD PANEL", on), TOGGLE_FEEDBACK_MS)

    lane_hud, lane_dots = LaneHud(), LaneDots()
    lane = LaneController(
        settings, lane_hud, static, profile_loader=lane_profile,
        jungler_view=minimap.jungler_view,
        show_alert=lambda alert: overlay.show_alert(alert, settings.alert_duration_ms),
        play_sound=alert_sound,
        dots=lane_dots,
    )

    objective_calls = ObjectiveCalls(
        settings, lambda alert: overlay.show_alert(alert, settings.alert_duration_ms),
        alert_sound)
    spike_feed = SpikeFeed(img_store)

    def show_spike(spike) -> None:
        """Top-left feed: the item's icon (the champion's for a level) on the left, who and what on the right."""
        cid = static.champion_id_for_key(spike.champion_key)
        url = static.item_icon_url(spike.item_id) if spike.item_id else (static.champion_icon_url(cid) if cid else None)
        spike_feed.push(url, spike.champion, spike.text)

    power_spikes = PowerSpikes(settings, static, show_spike)
    vision_reminders = VisionReminders(settings, remind)
    rank = {"tier": ""}

    def read_rank(phase: str, _session=None) -> None:
        """My solo-queue tier, read from the client once a game starts (for the 10 and 20 minute check)."""
        if phase not in ("GameStart", "InProgress") or rank.get("phase") == phase:
            rank["phase"] = phase
            return
        rank["phase"] = phase

        def work() -> None:
            try:
                status, body = lcu.get("/lol-ranked/v1/current-ranked-stats")
                tier = str(body["queueMap"]["RANKED_SOLO_5x5"]["tier"] or "") if status == 200 else ""
                rank["tier"] = tier if tier.upper() in TIERS else ""
            except Exception:  # noqa: BLE001 - unranked or the client is closed: the default target is used
                rank["tier"] = ""

        threading.Thread(target=work, name="rank", daemon=True).start()

    lcu_worker.changed.connect(read_rank)
    benchmark = LiveBenchmark(
        settings, static, lambda title, text: spike_feed.push(None, title, text), lambda: rank["tier"],
        lambda role, at: average_cs(postgame.history.load(), role, at))
    skill_marker = SkillMarker()
    skills = SkillController(settings, skill_marker)

    # Shift + left-drag moves the overlays in game (the game keeps plain clicks, so this reads the OS state)
    def drag_client():
        return lol_client_rect() or screen_rect()

    gear, settings_panel = Gear(), SettingsPanel()   # in-game settings, left of the objective tiles
    shift_drag = ShiftDrag(
        [panel_target(settings, scout_panel, drag_client, persist, "scout_bp", "scouting"),
         tiles_group_target(settings, tiles_window, [lane_dots, lane_hud, gear], drag_client, persist),
         panel_target(settings, build_panel, drag_client, persist),
         panel_target(settings, mirror_window, drag_client, persist, "minimap_mirror_bp", "minimap mirror"),
         panel_target(settings, spike_feed, drag_client, persist, "feed_bp", "news feed"),
         panel_target(settings, skill_marker, drag_client, persist, "skill_arrow_bp", "skill marker")],
        winutil.drag_input,
    )

    # Shift + right-drag sideways resizes the element under the cursor, one step per stretch of travel
    def size_client_panels() -> None:
        for panel, percent in ((champ_panel, settings.champ_panel_scale), (postgame_panel, settings.postgame_panel_scale)):
            panel.set_scale(percent / 100)
            if panel.isVisible():
                place_champ_panel(panel)

    size_client_panels()
    shift_resize = ShiftResize(
        [scale_target("scouting", [scout_panel], settings, "scout_scale", persist, tick_objectives),
         scale_target("lane HUD", [lane_hud], settings, "lane_hud_scale", persist, tick_objectives),
         scale_target("objective tiles", [tiles_window, lane_dots, gear], settings, "tiles_scale", persist, tick_objectives),
         scale_target("build panel", [build_panel], settings, "build_panel_scale", persist, tick_objectives),
         scale_target("minimap mirror", [mirror_window], settings, "minimap_mirror_scale", persist, tick_objectives),
         scale_target("news feed", [spike_feed], settings, "feed_scale", persist, tick_objectives),
         scale_target("skill marker", [skill_marker], settings, "skill_arrow_scale", persist, tick_objectives, step=2),
         scale_target("champion select", [champ_panel], settings, "champ_panel_scale", persist, size_client_panels),
         scale_target("post-game", [postgame_panel], settings, "postgame_panel_scale", persist, size_client_panels)],
        winutil.resize_input,
    )

    # One-time intro hints beside each element the first time it is on screen
    def hint_screen(anchor):
        screen = app.screenAt(QPoint(anchor[0] + 4, anchor[1] + 4)) or app.primaryScreen()
        g = screen.geometry()
        return (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())

    def hint_anchor(widget):
        return lambda: (visible_rect(widget) or [None])[0]

    hints = Hints(settings, HintBubble(), {
        "champ": hint_anchor(champ_panel), "tiles": hint_anchor(tiles_window), "dots": hint_anchor(lane_dots),
        "lane": hint_anchor(lane_hud), "build": hint_anchor(build_panel), "gear": hint_anchor(gear),
        "postgame": hint_anchor(postgame_panel), "mirror": hint_anchor(mirror_window),
        "feed": hint_anchor(spike_feed), "skill": hint_anchor(skill_marker),
        "scout": hint_anchor(scout_panel),
    }, hint_screen, persist)

    tray = build_tray(app, settings, cursor_lock, on_quit=quit_app, on_change=persist, on_calibrate=open_calibration,
                      on_move_objectives=move_objectives, on_move_build_panel=move_build_panel,
                      on_last_report=postgame.open_last_report, on_reset_hints=hints.reset,
                      on_trends=postgame.open_trends, on_update=lambda: update_clicked())
    tiles_window.finish_requested.connect(lambda: tray.move_objectives_action.setChecked(False))
    def set_overlay_scale(value: float) -> None:
        settings.overlay_scale = int(value)
        persist()
        tray.sync()

    def set_miss_time(value: float) -> None:
        settings.miss_unseen_s = float(value)
        persist()

    def set_sound_volume(value: float) -> None:
        settings.sound_volume = int(value)
        persist()
        sound.play_kind("chime", settings.sound_enabled, settings.sound_volume)   # hear what was just set

    def set_voice_volume(value: float) -> None:
        settings.voice_volume = int(value)
        persist()
        voice.sample()

    # New versions: only when settings.json names the GitHub repository they are published in
    updater = Updater(settings, VERSION, temp_dir())

    def tell(text: str, ms: int = 6000) -> None:
        tray.showMessage(APP_NAME, text, QSystemTrayIcon.MessageIcon.Information, ms)

    def update_checked(release, asked: bool) -> None:
        if release is not None:
            tray.update_action.setText(f"Install update {release.version}")
            tell(f"Version {release.version} is available. Tray menu: Install update {release.version}.")
        elif asked:
            tell(f"You have the newest version ({VERSION}).")

    def update_fetched(setup) -> None:
        if setup is None:
            tell("The update could not be downloaded or did not match its checksum. Nothing was changed.")
            return
        run_setup(setup, settings_path().parent, os.getpid())
        quit_app()

    def update_clicked() -> None:
        if not updater.configured:
            tell('No update source yet: set "update_repo" in settings.json to the GitHub repository (owner/name).')
        elif not getattr(sys, "frozen", False):
            tell("Updates install into the packaged app; this copy runs from source.")
        elif updater.release is None:
            updater.check(asked=True)
        elif session.state == "active":
            tell("Finish the game first: the update restarts the app.")
        else:
            tell(f"Downloading version {updater.release.version}. The app restarts when it is ready.")
            updater.fetch()

    updater.checked.connect(update_checked)
    updater.fetched.connect(update_fetched)
    if updater.configured and getattr(sys, "frozen", False):
        QTimer.singleShot(8000, updater.check)

    quick = QuickSettings(gear, settings_panel, tray.sections, winutil.drag_input, steppers={
        "On screen": [Stepper("Overlay size", lambda: settings.overlay_scale, set_overlay_scale,
                              OVERLAY_SCALE_MIN, OVERLAY_SCALE_MAX, OVERLAY_SCALE_STEP, "{}%")],
        "Alerts": [Stepper("MISS after", lambda: settings.miss_unseen_s, set_miss_time,
                           MISS_UNSEEN_MIN, MISS_UNSEEN_MAX, MISS_UNSEEN_STEP, "{} s")],
        "Sound": [Stepper("Alert volume", lambda: settings.sound_volume, set_sound_volume, 0, 100, 10, "{}%"),
                  Stepper("Voice volume", lambda: settings.voice_volume, set_voice_volume, 0, 100, 10, "{}%")],
    })
    build_panel.finish_requested.connect(lambda: tray.move_build_action.setChecked(False))

    def toggle_cursor_lock() -> None:
        settings.cursor_lock_enabled = cursor_lock.toggle()
        tray.sync()
        persist()
        overlay.show_alert(toggle_alert("CURSOR LOCK", settings.cursor_lock_enabled), TOGGLE_FEEDBACK_MS)

    def toggle_dragon() -> None:
        settings.dragon_alerts_enabled = not settings.dragon_alerts_enabled
        tray.sync()
        persist()
        overlay.show_alert(toggle_alert("DRAGON ALERTS", settings.dragon_alerts_enabled), TOGGLE_FEEDBACK_MS)

    app.installNativeEventFilter(hotkeys)
    for spec, callback in (
        (settings.hotkey_cursor_lock, toggle_cursor_lock),
        (settings.hotkey_dragon, toggle_dragon),
        (settings.hotkey_calibrate, open_calibration),
        (settings.hotkey_build_panel, toggle_build_panel),
        (settings.hotkey_scout, scout.toggle),
    ):
        if not hotkeys.register(spec, callback):
            tray.showMessage(APP_NAME, f"Hotkey unavailable: {spec}", QSystemTrayIcon.MessageIcon.Warning, 4000)

    def on_raw(raw) -> None:
        now = time.monotonic()
        alerts = session.on_raw(raw, now=now)
        tray.set_status(session.state)
        client = lol_client_rect()
        if client:
            overlay.place_on(client)
        else:
            g = app.primaryScreen().geometry()
            overlay.place_on((g.x(), g.y(), g.x() + g.width(), g.y() + g.height()))
        for alert in alerts:
            log.info("alert: %s", alert.text)
            overlay.show_alert(alert, settings.alert_duration_ms)
            alert_sound(alert)
        hwnd = winutil.find_lol_window()
        minimap.on_raw(session, client, now, lol_in_front=bool(hwnd) and winutil.foreground_window() == hwnd)
        if minimap.needs_calibration and settings.minimap_tracking_enabled and not calibration_offered["done"]:
            calibration_offered["done"] = True
            tray.showMessage(APP_NAME, "Minimap not calibrated — press Ctrl+Alt+M",
                             QSystemTrayIcon.MessageIcon.Information, 6000)

    poller.raw.connect(on_raw)
    vision.sightings.connect(minimap.on_sightings)
    vision.sightings.connect(lane.on_sightings)

    def on_route_sightings(t: float, sightings: list) -> None:
        """Where my own icon is on the minimap: the camps I stood at and left are taken off the route."""
        snap = session.snapshot
        me = snap.active_player if snap is not None and session.state == "active" else None
        clock = session.game_clock(t)
        if me is None or clock is None or not me.has_smite or not settings.jungle_route_enabled:
            return
        xy = next((s.map_xy for s in sightings if s.champion_key == me.champion_key and s.team == me.team), None)
        route_tracker.observe(clock, xy, route(me.team, settings.jungle_route_start))

    vision.sightings.connect(on_route_sightings)
    vision.minions.connect(lane.on_minions)
    cursor_timer.timeout.connect(cursor_lock.tick)
    cursor_timer.start(CURSOR_TICK_MS)
    minimap_timer.timeout.connect(lambda: minimap.tick(time.monotonic()))
    minimap_timer.start(MINIMAP_TICK_MS)
    champ_focus_timer.timeout.connect(champ_focus)
    champ_focus_timer.start(400)
    objectives_timer.timeout.connect(tick_objectives)
    objectives_timer.start(OBJECTIVES_TICK_MS)
    drag_timer.timeout.connect(shift_drag.tick)
    drag_timer.timeout.connect(shift_resize.tick)
    objectives_timer.timeout.connect(hints.tick)
    drag_timer.timeout.connect(quick.tick)
    drag_timer.timeout.connect(lambda: scout.mouse(winutil.drag_input))
    drag_timer.start(DRAG_TICK_MS)

    poller.start()
    vision.start()
    mirror_grabber.start()
    lcu_worker.start()
    log.info("%s running (%s)", APP_NAME, f"replay: {args.replay}" if args.replay else "live")
    return app.exec()
