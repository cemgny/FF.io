"""Who is in this game, shown over the loading screen: each player's rank, win rate, streak and how much they
have played this champion lately.

Read from the League client once the game starts loading (its own ranked and match-history pages, the same ones
the client shows when you open a profile). Champions only on screen, no player names. Nothing is read from the
game. The panel stays until the player closes it (X), folds to a title bar (–), and moves with Shift + drag.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import permutations

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPen

from . import theme
from .benchmark import ROLE_OF
from .overlay import OverlayWindow

log = logging.getLogger(__name__)

GAME_PHASES = frozenset({"GameStart", "InProgress", "Reconnect"})   # Reconnect: still the same game
FLOW = "/lol-gameflow/v1/session"
ME = "/lol-summoner/v1/current-summoner"
RANKED = "/lol-ranked/v1/ranked-stats/{puuid}"
MATCHES = "/lol-match-history/v1/products/lol/{puuid}/matches?begIndex=0&endIndex={last}"
RECENT = 10                 # games looked at for the streak and the champion count
HOT, COLD = 3, -3           # a streak this long gets its colour
LATE_S = 120.0              # first ready this far into a game (the app was started mid-game): do not pop up
ROW_H, COL_W, PAD, HEAD_H = 30, 430, 14, 30     # px at 100%
ROLE_W = 36                 # "JNG?" before the name
BAR_H, BAR_W, BUTTON_W = 28, 230, 32            # the title bar, its width when folded, its buttons
DEFAULT_TOP = 0.25          # left edge of the game, a quarter down: clear of the news feed and of the champion
MARGIN = 14
PLAN_LINE_H = 20
ROLES = ("TOP", "JUNGLE", "MID", "ADC", "SUPPORT")     # the order of the rows
ROLE_LABEL = {"TOP": "TOP", "JUNGLE": "JNG", "MID": "MID", "ADC": "BOT", "SUPPORT": "SUP"}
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
    role: str = ""              # one of ROLES, "" when nothing says
    role_sure: bool = False     # reported by the client or the game; False: worked out from where it is played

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


def with_roles(lines, rates: dict[int, dict[str, float]] | None = None, live: dict | None = None) -> list[ScoutLine]:
    """The lines in role order, my team first. A reported role counts (`live`: (ally, champion) -> role, from the
    running game; else the client's own); the rest of the team is spread over the open roles the way their
    champions are usually played (`rates`)."""
    rates, live = rates or {}, live or {}
    out = []
    for ally in (True, False):
        team = []
        for ln in (ln for ln in lines if ln.ally == ally):
            role = live.get((ally, ln.champion_id)) or (ln.role if ln.role_sure else "")
            taken = role in {t.role for t in team}         # two of one role cannot both be right: work this one out
            team.append(replace(ln, role="" if taken else role, role_sure=bool(role) and not taken))
        open_roles = [r for r in ROLES if r not in {t.role for t in team}]
        unknown = [i for i, t in enumerate(team) if not t.role]
        if unknown and len(unknown) <= len(open_roles):
            best, score = None, 0.0
            for roles in permutations(open_roles, len(unknown)):
                total = sum(rates.get(team[i].champion_id, {}).get(r, 0.0) for i, r in zip(unknown, roles))
                if total > score:
                    best, score = roles, total
            if best is None and len(unknown) == len(open_roles) == 1:
                best = tuple(open_roles)                   # the only one left
            for i, r in zip(unknown, best or ()):
                team[i] = replace(team[i], role=r)
        out += sorted(team, key=lambda t: ROLES.index(t.role) if t.role else len(ROLES))
    return out


def opponent_of(lines) -> ScoutLine | None:
    """The enemy in my role."""
    mine = next((ln.role for ln in lines if ln.me), "")
    return next((ln for ln in lines if not ln.ally and ln.role == mine), None) if mine else None


def live_roles(snap, champion_id: Callable[[str], int | None]) -> dict[tuple[bool, int], str]:
    """(ally, champion) -> role, as the running game reports it; Smite tells the jungler when it does not."""
    me = snap.active_player if snap is not None else None
    if me is None:
        return {}
    out = {}
    for p in snap.players:
        role = ROLE_OF.get(p.position.upper(), "") or ("JUNGLE" if p.has_smite else "")
        cid = champion_id(p.champion_key) if role else None
        if cid is not None:
            out[(p.team == me.team, cid)] = role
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
        role = ROLE_OF.get(str(p.get("selectedPosition") or "").upper(), "")
        lines.append(ScoutLine(ally=number == my_team, champion_id=champ, me=bool(mine) and puuid == mine,
                               role=role, role_sure=bool(role), **facts))
    return sorted(lines, key=lambda ln: not ln.ally)


def row_text(ln: ScoutLine) -> tuple[str, str, str]:
    """(rank, win rate, on this champion) as shown in a row."""
    wr = ln.win_rate
    rate = f"{wr:.0%} · {ln.games} games" if wr is not None else "no ranked games"
    champ = f"{ln.champ_games} of last {ln.recent} on this champion" if ln.recent else ""
    return ln.tier or "Unranked", rate, champ


def role_text(ln: ScoutLine) -> str:
    """"JNG", or "JNG?" while it is only the likely role."""
    return ROLE_LABEL[ln.role] + ("" if ln.role_sure else "?") if ln.role else ""


def streak_text(ln: ScoutLine) -> str:
    return f"W{ln.streak}" if ln.streak >= 2 else f"L{-ln.streak}" if ln.streak <= -2 else ""


class ScoutPanel(OverlayWindow):
    def __init__(self, names: Callable[[int], str] = lambda cid: f"#{cid}"):
        super().__init__()
        self._names = names
        self._lines: tuple[ScoutLine, ...] = ()
        self._plan: tuple[tuple[str, str], ...] = ()
        self._scale = 1.0
        self._folded = False
        self._hover: str | None = None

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

    @property
    def folded(self) -> bool:
        return self._folded

    def set_folded(self, on: bool) -> None:
        if on != self._folded:
            self._folded = on
            self._resize()

    def button_rect(self, name: str) -> QRectF:
        """The title bar's "close" or "fold" button, in panel coordinates."""
        w, h = BUTTON_W * self._scale, BAR_H * self._scale
        return QRectF(self.width() - w * (1 if name == "close" else 2), 0, w, h)

    def button_at(self, x: int, y: int) -> str | None:
        """What a click on this screen point does: "close", "fold", or None. Folded, the whole bar unfolds."""
        local = QPointF(x - self.x(), y - self.y())
        for name in ("close", "fold"):
            if self.button_rect(name).contains(local):
                return name
        return "fold" if self._folded and QRectF(self.rect()).contains(local) else None

    def set_hover(self, name: str | None) -> None:
        if name != self._hover:
            self._hover = name
            self.update()

    def _rows(self) -> int:
        return max(sum(ln.ally for ln in self._lines), sum(not ln.ally for ln in self._lines), 1)

    def _resize(self) -> None:
        k = self._scale
        if self._folded:
            self.setFixedSize(round(BAR_W * k), round(BAR_H * k))
            self.update()
            return
        plan_h = (len(self._plan) * PLAN_LINE_H + HEAD_H) if self._plan else 0
        self.setFixedSize(round((2 * COL_W + 3 * PAD) * k),
                          round((BAR_H + HEAD_H + self._rows() * ROW_H + PAD + plan_h) * k))
        self.update()

    def place(self, client: tuple[int, int, int, int], bp: list[int] | None = None) -> None:
        """At its saved spot (1/10000 of the client), else at the left edge; always inside the game window."""
        cl, ct, cr, cb = client
        if isinstance(bp, list) and len(bp) == 2:
            x, y = cl + round(bp[0] * (cr - cl) / 10000), ct + round(bp[1] * (cb - ct) / 10000)
        else:
            x, y = cl + MARGIN, ct + round((cb - ct) * DEFAULT_TOP)
        x, y = max(cl, min(x, cr - self.width())), max(ct, min(y, cb - self.height()))
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def _paint_bar(self, p: QPainter) -> None:
        """The title bar: a name on the left, fold and close on the right, like any window."""
        k = self._scale
        p.setFont(theme.ui_font(max(8, 12 * k)))
        p.setPen(theme.GOLD)
        p.drawText(QRectF(PAD * k, 0, self.width() - (2 * BUTTON_W + PAD) * k, BAR_H * k),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Scouting")
        for name in ("fold", "close"):
            r, hot = self.button_rect(name), name == self._hover
            if hot:
                p.fillPath(theme.rounded(r.adjusted(2, 3, -2, -2), 4 * k),
                           theme.BAD if name == "close" else theme.SURFACE_HI)
            c, a = r.center(), 5 * k
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(theme.TEXT if hot else theme.MUTED, max(1.2, 1.5 * k)))
            if name == "close":
                p.drawLine(QPointF(c.x() - a, c.y() - a), QPointF(c.x() + a, c.y() + a))
                p.drawLine(QPointF(c.x() - a, c.y() + a), QPointF(c.x() + a, c.y() - a))
            elif self._folded:
                p.drawRect(QRectF(c.x() - a, c.y() - a, 2 * a, 2 * a))
            else:
                p.drawLine(QPointF(c.x() - a, c.y()), QPointF(c.x() + a, c.y()))

    def paintEvent(self, event):
        if not self._lines and not self._plan:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self._scale
        theme.paint_panel(p, QRectF(self.rect()), radius=8 * k if self._folded else 10 * k)
        self._paint_bar(p)
        if self._folded:
            p.end()
            return
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        rival = opponent_of(self._lines)
        for col, (ally, title) in enumerate(((True, "Your team"), (False, "Enemy team"))):
            x0 = (PAD + col * (COL_W + PAD)) * k
            p.setFont(theme.ui_font(max(8, 11 * k)))
            p.setPen(theme.MUTED)
            p.drawText(QRectF(x0, BAR_H * k, COL_W * k, HEAD_H * k * 0.8), left, title)
            y = (BAR_H + HEAD_H) * k
            for ln in (ln for ln in self._lines if ln.ally == ally):
                rank, rate, champ = row_text(ln)
                if ln.me or ln is rival:         # me and the one I play against stand out from the other rows
                    band = QRectF(x0 - 7 * k, y + 1, (COL_W + 12) * k, ROW_H * k - 2)
                    p.fillPath(theme.rounded(band, 4 * k), theme.with_alpha(theme.SURFACE_HI, 190))
                    p.fillRect(QRectF(band.left(), band.top() + 4 * k, max(2.0, 2 * k), band.height() - 8 * k),
                               theme.GOLD if ln.me else theme.BAD)
                p.setFont(theme.num_font(max(8, 11 * k)))
                p.setPen(theme.TEXT if ln.me or ln is rival else theme.MUTED)
                p.drawText(QRectF(x0, y, ROLE_W * k, ROW_H * k), left, role_text(ln))
                x0 += ROLE_W * k
                p.setFont(theme.ui_font(max(9, 13 * k)))
                p.setPen(theme.GOLD_BRIGHT if ln.me or ln is rival else theme.TEXT)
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
                p.drawText(QRectF(x0 + 222 * k, y + ROW_H * k * 0.5, 150 * k, ROW_H * k * 0.45), left, champ)
                x0 -= ROLE_W * k
                streak = streak_text(ln)
                if streak:
                    p.setFont(theme.num_font(max(9, 13 * k)))
                    p.setPen(theme.GOOD if ln.streak >= HOT else theme.BAD if ln.streak <= COLD else theme.MUTED)
                    p.drawText(QRectF(x0, y, COL_W * k, ROW_H * k), right, streak)
                y += ROW_H * k
        if self._plan:
            y = (BAR_H + HEAD_H + self._rows() * ROW_H) * k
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

    def __init__(self, settings, lcu, panel, run_async=start_thread, scout_fn=scout,
                 role_rates: Callable[[list[int]], dict[int, dict[str, float]]] | None = None):
        super().__init__()
        self._s, self._lcu, self._panel, self._run, self._scout = settings, lcu, panel, run_async, scout_fn
        self._phase = "None"
        self._game = 0                      # counts games, so a slow answer never lands on the next one
        self._closed = False                # by the X (or the hotkey): stays away until the next game
        self._offered = False               # has been on screen in this game
        self._was_down = False
        self._role_rates = role_rates       # may download: only ever called from the fetching thread
        self._raw: list[ScoutLine] = []     # as read from the client; the panel gets them with roles, in order
        self._rates: dict[int, dict[str, float]] = {}
        self._live: dict[tuple[bool, int], str] = {}
        self._ready.connect(self._on_ready)

    def on_lcu(self, phase: str, _session=None) -> None:
        was, self._phase = self._phase in GAME_PHASES, phase
        now = phase in GAME_PHASES
        if now and not was:
            self._game += 1
            self._closed = self._offered = False
            self._panel.set_folded(False)
            self._raw, self._rates, self._live = [], {}, {}
            if self._s.scout_enabled:
                game = self._game
                self._run(lambda: self._fetch(game))
        elif was and not now:
            self._panel.set_lines(())
            self._panel.set_plan(())
            self._panel.hide()

    def _fetch(self, game: int) -> None:
        try:
            lines = self._scout(self._lcu)
            self._ready.emit((game, lines, {}))
            if self._role_rates is not None and lines:     # second, so a slow op.gg never holds the panel back
                self._ready.emit((game, lines, self._role_rates([ln.champion_id for ln in lines])))
        except Exception:  # noqa: BLE001
            log.exception("scout failed")

    def _on_ready(self, payload) -> None:
        game, lines, rates = payload
        if game == self._game and self._phase in GAME_PHASES:
            self._raw, self._rates = list(lines), rates
            self._arrange()

    def _arrange(self) -> None:
        self._panel.set_lines(with_roles(self._raw, self._rates, self._live))

    def on_snapshot(self, snap, champion_id: Callable[[str], int | None]) -> None:
        """The running game knows everyone's position: it replaces what was worked out before."""
        live = live_roles(snap, champion_id) if self._raw else {}
        if live and live != self._live:
            self._live = live
            self._arrange()

    def set_plan(self, plan) -> None:
        self._panel.set_plan(plan)

    def tick(self, client, lol_in_front: bool, in_game_clock: float | None) -> bool:
        """Show from the loading screen on, until the player closes it; `in_game_clock` is None while loading."""
        has = bool(self._panel.lines) or bool(self._panel.plan)
        show = (self._s.scout_enabled and has and self._phase in GAME_PHASES and client is not None
                and lol_in_front)
        if show and not self._offered:
            self._offered = True
            self._closed = in_game_clock is not None and in_game_clock > LATE_S
        show = show and not self._closed
        if show:
            self._panel.place(client, self._s.scout_bp)
            if not self._panel.isVisible():
                self._panel.show()
        elif self._panel.isVisible():
            self._panel.hide()
        return show

    def toggle(self) -> None:
        """The hotkey: put the panel away, or bring a closed one back."""
        self._closed = not self._closed
        if self._closed:
            self._panel.hide()

    def mouse(self, read_input: Callable[[], tuple[bool, bool, tuple[int, int]]]) -> None:
        """The title bar's buttons. The game keeps the clicks, so this reads the OS mouse state (read-only)."""
        shift, down, (x, y) = read_input()
        pressed, self._was_down = down and not self._was_down, down
        if not self._panel.isVisible():
            return
        hit = self._panel.button_at(x, y)
        self._panel.set_hover(hit)
        if not pressed or shift or hit is None:      # Shift + press is a drag
            return
        if hit == "close":
            self._closed = True
            self._panel.hide()
        else:
            self._panel.set_folded(not self._panel.folded)
