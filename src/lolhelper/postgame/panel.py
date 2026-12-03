"""The post-game summary beside the League client: result, key numbers, the top notes, and the full report."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import theme
from ..champselect.panel import GAP, WIDTH, _label, _rule, scaled_css, style
from ..overlay import load_fonts
from .html import QUEUES, ROLE_TITLE, _clock

EXTRA_STYLE = f"""
QLabel#win {{ color: {theme.css(theme.GOOD)}; font-family: '{theme.BRAND_FAMILY}'; font-size: 22px; font-weight: 700; }}
QLabel#loss {{ color: {theme.css(theme.BAD)}; font-family: '{theme.BRAND_FAMILY}'; font-size: 22px; font-weight: 700; }}
QLabel#good {{ color: {theme.css(theme.TEXT)}; font-size: 12px; padding-left: 10px; }}
QLabel#work {{ color: {theme.css(theme.TEXT)}; font-size: 12px; padding-left: 10px; }}
QLabel#mate {{ color: {theme.css(theme.GOLD_BRIGHT)}; font-size: 12px; font-weight: 700; padding-top: 4px; }}
QLabel#caption {{ color: {theme.css(theme.MUTED)}; font-size: 10px; }}
QPushButton#close {{ background: transparent; color: {theme.css(theme.MUTED)}; border: 0; font-size: 16px; padding: 0 4px; }}
QPushButton#close:hover {{ color: {theme.css(theme.GOLD_BRIGHT)}; }}
"""
SHOWN_NOTES = 3


class NoteLabel(QLabel):
    """A note with a coloured bar on its left: green for what went well, amber for what to work on."""

    def __init__(self, text: str, bar):
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self._bar = bar

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._bar)
        w = max(2.5, self.fontMetrics().height() * 0.16)
        p.drawRoundedRect(QRectF(1, 2, w, self.height() - 4), w / 2, w / 2)
        p.end()


class PostGamePanel(QWidget):
    open_report = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        load_fonts()
        self._f = 1.0
        self._last: tuple | None = None   # the last show_report arguments, to draw them again at a new size
        self.praise_lines: list[str] = []
        self.tip_lines: list[str] = []
        self.review_lines: list[str] = []
        self.verdict_lines: list[str] = []
        self.team_lines: list[str] = []     # each teammate: name, champion, KDA and their top notes
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(7)
        self.close_button = QPushButton("×")
        self.close_button.setObjectName("close")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.clicked.connect(self.hide)
        top = QHBoxLayout()
        top.addWidget(_label("FEEDER.IO", "brand"))
        top.addStretch(1)
        top.addWidget(_label("Post-game", "subtitle"))
        top.addWidget(self.close_button)
        lay.addLayout(top)
        lay.addWidget(_rule())
        self._body = QVBoxLayout()
        self._body.setSpacing(5)
        lay.addLayout(self._body)
        self.report_button = QPushButton("Open the full report")
        self.report_button.setObjectName("import")
        self.report_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.report_button.clicked.connect(self.open_report.emit)
        lay.addWidget(self.report_button)
        self._apply_metrics()

    def _apply_metrics(self) -> None:
        f = self._f
        self.setStyleSheet(style(f) + scaled_css(EXTRA_STYLE, f))
        self.setFixedWidth(round(WIDTH * f))
        self.layout().setContentsMargins(round(14 * f), round(12 * f), round(14 * f), round(14 * f))
        self.layout().setSpacing(round(7 * f))
        self._body.setSpacing(round(5 * f))

    def set_scale(self, f: float) -> None:
        """The panel's size (1.0 = 100%): type, spacing and width follow it."""
        if abs(f - self._f) < 1e-6:
            return
        self._f = f
        self._apply_metrics()
        if self._last is not None:
            self.show_report(*self._last)

    def _clear(self) -> None:
        while self._body.count():
            item = self._body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _add(self, text: str, name: str = "", wrap: bool = True) -> QLabel:
        if name in ("good", "work"):
            lbl = NoteLabel(text, theme.GOOD if name == "good" else theme.WARN)
            lbl.setObjectName(name)
        else:
            lbl = _label(text, name)
        lbl.setWordWrap(wrap)
        self._body.addWidget(lbl)
        return lbl

    def _stats(self, pairs: list[tuple[str, str]]) -> None:
        """The key numbers as a row of small tiles: the value, and under it what it is."""
        holder = QWidget()
        row = QHBoxLayout(holder)
        k = self._f
        row.setContentsMargins(0, round(2 * k), 0, round(2 * k))
        row.setSpacing(round(5 * k))
        for value, caption in pairs:
            tile = QFrame()
            tile.setObjectName("well")
            col = QVBoxLayout(tile)
            col.setContentsMargins(round(4 * k), round(5 * k), round(4 * k), round(5 * k))
            col.setSpacing(0)
            for text, name in ((value, "value"), (caption, "caption")):
                lbl = _label(text, name)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                col.addWidget(lbl)
            row.addWidget(tile, 1)
        self._body.addWidget(holder)

    def show_report(self, r, info, path, players: dict | None = None) -> None:
        """`r` is this player's report; `players` (participant id -> report) adds the team list for the group review."""
        self._last = (r, info, path, players)
        self._clear()
        me = r.me
        name = lambda cid: info.name(cid) if info else f"#{cid}"  # noqa: E731
        self._add("VICTORY" if r.win else "DEFEAT", "win" if r.win else "loss")
        role = ROLE_TITLE.get(me.role, me.role.title())
        queue = QUEUES.get(r.queue_id, r.game_mode.title())
        self._add(f"{name(me.champion_id)} · {role} · {queue} · {_clock(r.duration_s)}", "meta")
        kda = (me.kills + me.assists) / max(1, me.deaths)
        self._stats([(f"{me.kills}/{me.deaths}/{me.assists}", f"{kda:.1f} KDA"),
                     (f"{me.cs / r.minutes:.1f}", "CS / min"),
                     (f"{r.kill_participation:.0%}", "kill part."),
                     (f"{me.vision / r.minutes:.1f}", "vision / min")])
        if r.opponent and r.at10:
            self._add(f"vs {name(r.opponent.champion_id)} at 10:00: {r.at10.gold:+d} gold, {r.at10.cs:+d} CS, "
                      f"{r.at10.level:+d} level", "meta")
        self.review_lines = []
        self.verdict_lines = []
        if getattr(r, "verdict", None):
            v, by_id = r.verdict, {ln.participant_id: ln for ln in r.allies + r.enemies}
            self.verdict_lines = [v.headline] if v.headline else []
            for pid, label in ((v.carried, "Carried"), (v.fed, "Fed")):
                if pid in by_id:
                    ln = by_id[pid]
                    self.verdict_lines.append(f"{label}: {name(ln.champion_id)} {ln.kills}/{ln.deaths}/{ln.assists}")
            self._body.addWidget(_rule())
            self._add("Claude's verdict", "section", wrap=False)
            for t in self.verdict_lines:
                self._add(t, "meta")
        if getattr(r, "review", None):
            self.review_lines = [t for t in (r.review.fix, r.review.next_game and f"Next game: {r.review.next_game}") if t]
            self._body.addWidget(_rule())
            self._add("One thing to fix · Claude", "section", wrap=False)
            for t in self.review_lines:
                self._add(t, "work")
        self.praise_lines = list(r.praise[:SHOWN_NOTES])
        self.tip_lines = list(r.tips[:SHOWN_NOTES])
        self._body.addWidget(_rule())
        self._add("What went well", "section", wrap=False)
        for t in self.praise_lines or ["Nothing stood out this time"]:
            self._add(t, "good")
        self._add("What to work on", "section", wrap=False)
        for t in self.tip_lines or ["Nothing to fix this time"]:
            self._add(t, "work")
        self.team_lines = []
        mates = [players[ln.participant_id] for ln in r.allies
                 if players and ln.participant_id != me.participant_id and ln.participant_id in players]
        if mates:
            self._body.addWidget(_rule())
            self._add("Your team", "section", wrap=False)
            for m in mates:
                who = m.name or name(m.me.champion_id)
                head = f"{who} · {name(m.me.champion_id)} {m.me.kills}/{m.me.deaths}/{m.me.assists}"
                notes = [(m.praise[0], "good")] if m.praise else []
                notes += [(m.tips[0], "work")] if m.tips else []
                self.team_lines.append("\n".join([head] + [t for t, _ in notes]))
                self._add(head, "mate")
                for text, style in notes:
                    self._add(text, style)
        self._fit()

    def _fit(self) -> None:
        for child in self.findChildren(QWidget):
            child.setVisible(True)
        layout = self.layout()
        layout.invalidate()
        layout.activate()
        h = layout.totalHeightForWidth(self.width())
        self.setFixedHeight(h if h > 0 else layout.totalSizeHint().height())

    def all_text(self) -> str:
        return "\n".join(lbl.text() for lbl in self.findChildren(QLabel))

    def place_beside(self, client: tuple[int, int, int, int], screen: tuple[int, int, int, int]) -> None:
        left, top, right, _ = client
        w = self.width()
        if right + GAP + w <= screen[2]:
            x = right + GAP
        elif left - GAP - w >= screen[0]:
            x = left - GAP - w
        else:
            x = right - w - GAP
        self.move(x, top)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.paint_panel(p, QRectF(self.rect()), radius=10)
        p.end()
