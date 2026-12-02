"""When a game ends: wait for it in the client's match history, build the report, save the page, show the panel."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..fileutil import atomic_write
from .html import render_html
from .report import build_all, participant_id

log = logging.getLogger(__name__)

END_PHASES = frozenset({"PreEndOfGame", "WaitingForStats", "EndOfGame"})
GAME_PHASES = frozenset({"GameStart", "InProgress"})
NEXT_GAME_PHASES = frozenset({"Lobby", "Matchmaking", "ReadyCheck", "ChampSelect", "GameStart", "InProgress"})
HISTORY = "/lol-match-history/v1/products/lol/current-summoner/matches?begIndex=0&endIndex=1"
SUMMONERS_RIFT = 11
START_SLACK_MS = 5 * 60 * 1000   # a game is created a little before the client says it started
POLL_S = 5.0            # the finished game takes a few seconds to reach the match history
WAIT_S = 120.0


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="post-game", daemon=True).start()


class PostGameController(QObject):
    _ready = Signal(object)

    def __init__(self, settings, lcu, info_factory: Callable[[], object], panel, reports_dir: Path,
                 place: Callable[[object], None], run_async=start_thread, open_url: Callable[[Path], None] = None,
                 sleep: Callable[[float], None] = time.sleep):
        super().__init__()
        self._s = settings
        self._lcu = lcu
        self._info_factory = info_factory
        self._panel = panel
        self._dir = Path(reports_dir)
        self._place = place
        self._run = run_async
        self._open = open_url or (lambda p: None)
        self._sleep = sleep
        self._baseline: int | None = None   # newest game in the history while this one was played
        self._awaiting = False              # a game was seen running: report it when it ends
        self._started_ms = 0                # wall clock when it was first seen running
        self._path: Path | None = None
        self._ready.connect(self._on_ready)

    # ---- client phases -------------------------------------------------------------------------------------
    def on_lcu(self, phase: str, session=None) -> None:
        if phase in NEXT_GAME_PHASES:
            self._panel.hide()
        if phase in GAME_PHASES and not self._awaiting:
            self._awaiting = True
            self._baseline = None               # never judge this game by the one before it
            self._started_ms = int(time.time() * 1000)
            self._run(self._note_baseline)
        elif phase in END_PHASES and self._awaiting:
            self._awaiting = False
            if self._s.postgame_report_enabled:
                baseline, started = self._baseline, self._started_ms
                self._run(lambda: self._report_game(baseline, started))
        elif phase in ("Lobby", "Matchmaking", "ReadyCheck", "ChampSelect") and self._awaiting:
            self._awaiting = False              # the game ended without an end screen (crash, remake, dodge)

    def _newest(self) -> tuple[int, int] | None:
        """(game id, creation time in ms; 0 when unknown) of the newest game in the match history."""
        status, body = self._lcu.get(HISTORY)
        try:
            game = body["games"]["games"][0] if status == 200 else None
            return (int(game["gameId"]), int(game.get("gameCreation") or 0)) if game else None
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            return None

    def _newest_game(self) -> int | None:
        newest = self._newest()
        return newest[0] if newest else None

    def _note_baseline(self) -> None:
        self._baseline = self._newest_game()

    def _report_game(self, baseline: int | None, started_ms: int = 0) -> None:
        try:
            status, me = self._lcu.get("/lol-summoner/v1/current-summoner")
            puuid = me.get("puuid") if status == 200 and isinstance(me, dict) else None
            game_id = None
            for _ in range(int(WAIT_S / POLL_S) + 1):
                newest = self._newest()
                # Without a baseline (the history could not be read at game start) the newest entry may still
                # be the game before this one: then only a game created around this one's start counts.
                fresh = newest is not None and newest[0] != baseline and (
                    baseline is not None or not newest[1] or not started_ms
                    or newest[1] >= started_ms - START_SLACK_MS)
                if fresh:
                    game_id = newest[0]
                    break
                self._sleep(POLL_S)
            if game_id is None or puuid is None:
                log.info("post-game: the finished game never reached the match history")
                return
            g_status, game = self._lcu.get(f"/lol-match-history/v1/games/{game_id}")
            t_status, timeline = self._lcu.get(f"/lol-match-history/v1/game-timelines/{game_id}")
            if g_status != 200 or t_status != 200 or not isinstance(game, dict) or not isinstance(timeline, dict):
                log.info("post-game: no details for game %s", game_id)
                return
            if game.get("mapId", SUMMONERS_RIFT) != SUMMONERS_RIFT:
                log.info("post-game: no report for map %s (the notes are written for Summoner's Rift)", game.get("mapId"))
                return
            info = self._info_factory()
            players = build_all(game, timeline, info)           # everyone's report: the group reviews together
            report = players.get(participant_id(game, puuid))
            if report is None:
                return
            path = self._dir / _file_name(report, info)
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(path, render_html(report, info, players).encode("utf-8"))
            self._ready.emit((report, info, path, players))
        except Exception:  # noqa: BLE001 - a report must never take the app down
            log.exception("post-game report failed")

    # ---- results ---------------------------------------------------------------------------------------------
    def _on_ready(self, payload) -> None:
        report, info, path, players = payload
        self._path = path
        self._panel.show_report(report, info, path, players)
        self._place(self._panel)
        self._panel.show()

    def last_report(self) -> Path | None:
        if self._path is not None and self._path.exists():
            return self._path
        pages = sorted(self._dir.glob("*.html"), key=lambda p: p.stat().st_mtime) if self._dir.exists() else []
        return pages[-1] if pages else None

    def open_report(self) -> None:
        if self._path is not None:
            self._open(self._path)

    def open_last_report(self) -> None:
        path = self.last_report()
        if path is not None:
            self._open(path)


def _file_name(report, info) -> str:
    when = re.sub(r"[^0-9]", "", report.created[:16])          # 2026-11-30T18:36 -> 202611301836
    try:
        champ = re.sub(r"[^A-Za-z0-9]", "", info.name(report.me.champion_id)) or "game"
    except Exception:  # noqa: BLE001
        champ = "game"
    return f"{when[:8]}_{when[8:12]}_{champ}_{'win' if report.win else 'loss'}_{report.game_id}.html"
