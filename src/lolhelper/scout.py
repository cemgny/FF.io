"""Who is in this game, shown over the loading screen: each player's rank, win rate, streak and how much they
have played this champion lately.

Read from the League client once the game starts loading (its own ranked and match-history pages, the same ones
the client shows when you open a profile). Champions only on screen, no player names. Nothing is read from the
game, and the panel goes away as the game begins.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QPainter

from . import theme
from .overlay import OverlayWindow

log = logging.getLogger(__name__)

GAME_PHASES = frozenset({"GameStart", "InProgress"})
FLOW = "/lol-gameflow/v1/session"
ME = "/lol-summoner/v1/current-summoner"
RANKED = "/lol-ranked/v1/ranked-stats/{puuid}"
MATCHES = "/lol-match-history/v1/products/lol/{puuid}/matches?begIndex=0&endIndex={last}"
RECENT = 10                 # games looked at for the streak and the champion count
HOT, COLD = 3, -3           # a streak this long gets its colour
SHOW_GAME_S = 20.0          # the panel stays this long into the game itself
ROW_H, COL_W, PAD, HEAD_H = 30, 430, 14, 30     # px at 100%
PLAN_LINE_H = 20
APEX = frozenset({"MASTER", "GRANDMASTER", "CHALLENGER"})


@dataclass(frozen=True)
class ScoutLine:
    ally: bool
    champion_id: int
    tier: str = ""              # "Gold II", "Master", "" when unranked or unknown
    wins: int = 0               # this season, solo queue
    losses: int = 0
    streak: int = 0             # +3: three wins in a row, -2: two losses
    champ_games: int = 0        # of the last `recent` games, how many on this champion
    recent: int = 0
    me: bool = False

    @property
    def games(self) -> int:
        return self.wins + self.losses

    @property
    def win_rate(self) -> float | None:
        return self.wins / self.games if self.games else None


def tier_text(entry) -> str:
    if not isinstance(entry, dict):
        return ""
    tier = str(entry.get("tier") or "").upper()
    if not tier or tier in ("NONE", "UNRANKED"):
        return ""
    division = str(entry.get("division") or "")
    return tier.title() if tier in APEX or division in ("", "NA") else f"{tier.title()} {division}"


def streak_of(results: list[bool]) -> int:
    """Newest first: +n wins in a row, or -n losses."""
    if not results:
        return 0
    n = 0
    for won in results:
        if won != results[0]:
            break
        n += 1
    return n if results[0] else -n


def _players(flow: dict) -> list[tuple[int, dict]]:
    """(team number, player) for both teams, with each player's champion filled in."""
    data = flow.get("gameData") if isinstance(flow, dict) else None
    if not isinstance(data, dict):
        return []
    picked = {}
    for sel in data.get("playerChampionSelections") or []:
        if isinstance(sel, dict):
            for key in ("puuid", "summonerInternalName"):
                if sel.get(key):
                    picked[str(sel[key]).casefold()] = int(sel.get("championId") or 0)
    out = []
    for number, name in ((1, "teamOne"), (2, "teamTwo")):
        for p in data.get(name) or []:
            if not isinstance(p, dict):
                continue
            champ = int(p.get("championId") or 0)
            for key in ("puuid", "summonerInternalName"):
                champ = champ or picked.get(str(p.get(key) or "").casefold(), 0)
            out.append((number, {**p, "championId": champ}))
    return out


def _scout_one(lcu, puuid: str, champion_id: int) -> dict:
    out: dict = {}
    status, ranked = lcu.get(RANKED.format(puuid=puuid))
    if status == 200 and isinstance(ranked, dict):
        solo = (ranked.get("queueMap") or {}).get("RANKED_SOLO_5x5") or {}
        out.update(tier=tier_text(solo), wins=int(solo.get("wins") or 0), losses=int(solo.get("losses") or 0))
    status, body = lcu.get(MATCHES.format(puuid=puuid, last=RECENT - 1))
    try:
        games = body["games"]["games"] if status == 200 else []
    except (KeyError, TypeError):
        games = []
    results, on_champ = [], 0
    for g in sorted((g for g in games if isinstance(g, dict)), key=lambda g: g.get("gameCreation") or 0, reverse=True):
        try:
            part = g["participants"][0]
            results.append(bool(part["stats"]["win"]))
            on_champ += int(part.get("championId") or 0) == champion_id
        except (KeyError, IndexError, TypeError):
            continue
    out.update(streak=streak_of(results), champ_games=on_champ, recent=len(results))
    return out


def scout(lcu) -> list[ScoutLine]:
    """Everyone in the game that is loading: my team first, each in the order the client lists them."""
    status, flow = lcu.get(FLOW)
    if status != 200:
        return []
    status, me = lcu.get(ME)
    mine = str(me.get("puuid") or "") if status == 200 and isinstance(me, dict) else ""
    players = _players(flow)
    my_team = next((n for n, p in players if mine and p.get("puuid") == mine), 1)
    lines = []
    for number, p in players:
        puuid, champ = str(p.get("puuid") or ""), int(p.get("championId") or 0)
        facts: dict = {}
        if puuid:
            try:
                facts = _scout_one(lcu, puuid, champ)
            except Exception:  # noqa: BLE001 - one odd profile must not cost the panel
                log.exception("scout: could not read a player")
        lines.append(ScoutLine(ally=number == my_team, champion_id=champ, me=bool(mine) and puuid == mine, **facts))
    return sorted(lines, key=lambda ln: not ln.ally)


def row_text(ln: ScoutLine) -> tuple[str, str, str]:
    """(rank, win rate, on this champion) as shown in a row."""
    wr = ln.win_rate
    rate = f"{wr:.0%} · {ln.games} games" if wr is not None else "no ranked games"
    champ = f"{ln.champ_games} of last {ln.recent} on this champion" if ln.recent else ""
    return ln.tier or "Unranked", rate, champ


def streak_text(ln: ScoutLine) -> str:
    return f"W{ln.streak}" if ln.streak >= 2 else f"L{-ln.streak}" if ln.streak <= -2 else ""


class ScoutPanel(OverlayWindow):
    def __init__(self, names: Callable[[int], str] = lambda cid: f"#{cid}"):
        super().__init__()
        self._names = names
        self._lines: tuple[ScoutLine, ...] = ()
        self._plan: tuple[tuple[str, str], ...] = ()
        self._scale = 1.0

    @property
    def lines(self) -> tuple[ScoutLine, ...]:
        return self._lines

    @property
    def plan(self) -> tuple[tuple[str, str], ...]:
        return self._plan

    def set_scale(self, f: float) -> None:
        if abs(f - self._scale) > 1e-6:
            self._scale = f
            self._resize()

    def set_lines(self, lines) -> None:
        self._lines = tuple(lines)
        self._resize()

    def set_plan(self, plan) -> None:
        """Claude's game plan from champion select, as (label, text) lines under the players."""
        self._plan = tuple(plan or ())
        self._resize()

    def _rows(self) -> int:
        return max(sum(ln.ally for ln in self._lines), sum(not ln.ally for ln in self._lines), 1)

    def _resize(self) -> None:
        k = self._scale
        plan_h = (len(self._plan) * PLAN_LINE_H + HEAD_H) if self._plan else 0
        self.setFixedSize(round((2 * COL_W + 3 * PAD) * k),
                          round((HEAD_H + self._rows() * ROW_H + 2 * PAD + plan_h) * k))
        self.update()

    def place(self, client: tuple[int, int, int, int]) -> None:
        """Centred near the top of the game window."""
        cl, ct, cr, cb = client
        x, y = cl + (cr - cl - self.width()) // 2, ct + round((cb - ct) * 0.04)
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def paintEvent(self, event):
        if not self._lines and not self._plan:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self._scale
        theme.paint_panel(p, QRectF(self.rect()), radius=10 * k)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for col, (ally, title) in enumerate(((True, "Your team"), (False, "Enemy team"))):
            x0 = (PAD + col * (COL_W + PAD)) * k
            p.setFont(theme.ui_font(max(8, 11 * k)))
            p.setPen(theme.MUTED)
            p.drawText(QRectF(x0, PAD * k, COL_W * k, HEAD_H * k * 0.8), left, title)
            y = (PAD + HEAD_H) * k
            for ln in (ln for ln in self._lines if ln.ally == ally):
                rank, rate, champ = row_text(ln)
                p.setFont(theme.ui_font(max(9, 13 * k), ))
                p.setPen(theme.GOLD_BRIGHT if ln.me else theme.TEXT)
                p.drawText(QRectF(x0, y, 120 * k, ROW_H * k), left,
                           p.fontMetrics().elidedText(self._names(ln.champion_id), Qt.TextElideMode.ElideRight, int(118 * k)))
                p.setPen(theme.GOLD)
                p.drawText(QRectF(x0 + 124 * k, y, 96 * k, ROW_H * k), left, rank)
                wr = ln.win_rate
                p.setPen(theme.MUTED if wr is None else theme.GOOD if wr >= 0.53 else theme.BAD if wr <= 0.47 else theme.TEXT)
                p.setFont(theme.ui_font(max(8, 12 * k)))
                p.drawText(QRectF(x0 + 222 * k, y, 130 * k, ROW_H * k * 0.55), left, rate)
                p.setPen(theme.MUTED)
                p.setFont(theme.ui_font(max(7, 10 * k)))
                p.drawText(QRectF(x0 + 222 * k, y + ROW_H * k * 0.5, 170 * k, ROW_H * k * 0.45), left, champ)
                streak = streak_text(ln)
                if streak:
                    p.setFont(theme.num_font(max(9, 13 * k)))
                    p.setPen(theme.GOOD if ln.streak >= HOT else theme.BAD if ln.streak <= COLD else theme.MUTED)
                    p.drawText(QRectF(x0, y, COL_W * k, ROW_H * k), right, streak)
                y += ROW_H * k
        if self._plan:
            y = (PAD + HEAD_H + self._rows() * ROW_H) * k
            p.setPen(theme.HAIRLINE)
            p.drawLine(int(PAD * k), int(y + 4 * k), int(self.width() - PAD * k), int(y + 4 * k))
            p.setFont(theme.ui_font(max(8, 11 * k)))
            p.setPen(theme.MUTED)
            p.drawText(QRectF(PAD * k, y + 6 * k, COL_W * k, HEAD_H * k * 0.8), left, "Game plan · Claude")
            y += HEAD_H * k
            for label, text in self._plan:
                p.setFont(theme.ui_font(max(8, 12 * k)))
                p.setPen(theme.GOLD)
                p.drawText(QRectF(PAD * k, y, 120 * k, PLAN_LINE_H * k), left, label)
                p.setPen(theme.TEXT)
                width = self.width() - (2 * PAD + 124) * k
                p.drawText(QRectF((PAD + 124) * k, y, width, PLAN_LINE_H * k), left,
                           p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(width)))
                y += PLAN_LINE_H * k
        p.end()


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="scout", daemon=True).start()


class ScoutController(QObject):
    _ready = Signal(object)

    def __init__(self, settings, lcu, panel, run_async=start_thread, scout_fn=scout):
        super().__init__()
        self._s, self._lcu, self._panel, self._run, self._scout = settings, lcu, panel, run_async, scout_fn
        self._phase = "None"
        self._game = 0                      # counts games, so a slow answer never lands on the next one
        self._ready.connect(self._on_ready)

    def on_lcu(self, phase: str, _session=None) -> None:
        was, self._phase = self._phase in GAME_PHASES, phase
        now = phase in GAME_PHASES
        if now and not was:
            self._game += 1
            if self._s.scout_enabled:
                game = self._game
                self._run(lambda: self._fetch(game))
        elif was and not now:
            self._panel.set_lines(())
            self._panel.set_plan(())
            self._panel.hide()

    def _fetch(self, game: int) -> None:
        try:
            self._ready.emit((game, self._scout(self._lcu)))
        except Exception:  # noqa: BLE001
            log.exception("scout failed")

    def _on_ready(self, payload) -> None:
        game, lines = payload
        if game == self._game and self._phase in GAME_PHASES:
            self._panel.set_lines(lines)

    def set_plan(self, plan) -> None:
        self._panel.set_plan(plan)

    def tick(self, client, lol_in_front: bool, in_game_clock: float | None) -> bool:
        """Show over the loading screen and the first seconds of the game; `in_game_clock` is None while loading."""
        started = in_game_clock is not None and in_game_clock > SHOW_GAME_S
        has = bool(self._panel.lines) or bool(self._panel.plan)
        show = (self._s.scout_enabled and has and self._phase in GAME_PHASES and client is not None
                and lol_in_front and not started)
        if show:
            self._panel.place(client)
            if not self._panel.isVisible():
                self._panel.show()
        elif self._panel.isVisible():
            self._panel.hide()
        return show
