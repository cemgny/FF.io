"""The post-game summary beside the League client: result, key numbers, the top notes, and the full report."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..champselect.panel import BG, GAP, GOLD_DARK, STYLE, WIDTH, _label, _rule
from ..overlay import load_fonts
from .html import QUEUES, ROLE_TITLE, _clock

EXTRA_STYLE = """
QLabel#win { color: rgb(90,205,120); font-size: 20px; font-weight: 700; }
QLabel#loss { color: rgb(235,95,80); font-size: 20px; font-weight: 700; }
QLabel#good { color: rgb(150,215,165); font-size: 12px; }
QLabel#work { color: rgb(240,190,120); font-size: 12px; }
QLabel#mate { color: #f0e6d2; font-size: 13px; font-weight: 700; padding-top: 4px; }
QPushButton#close { background: transparent; color: #8c96a0; border: 0; font-size: 16px; padding: 0 4px; }
QPushButton#close:hover { color: #f0e6d2; }
"""
SHOWN_NOTES = 3


class PostGamePanel(QWidget):
    open_report = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        load_fonts()
        self.setStyleSheet(STYLE + EXTRA_STYLE)
        self.setFixedWidth(WIDTH)
        self.praise_lines: list[str] = []
        self.tip_lines: list[str] = []
        self.team_lines: list[str] = []     # each teammate: name, champion, KDA and their top notes
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(6)
        self.close_button = QPushButton("×")
        self.close_button.setObjectName("close")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.clicked.connect(self.hide)
        top = QHBoxLayout()
        top.addWidget(_label("FEEDER.IO", "brand"))
        top.addStretch(1)
        top.addWidget(_label("POST-GAME", "subtitle"))
        top.addWidget(self.close_button)
        lay.addLayout(top)
        lay.addWidget(_rule())
        self._body = QVBoxLayout()
        self._body.setSpacing(5)
        lay.addLayout(self._body)
        self.report_button = QPushButton("FULL REPORT")
        self.report_button.setObjectName("import")
        self.report_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.report_button.clicked.connect(self.open_report.emit)
        lay.addWidget(self.report_button)

    def _clear(self) -> None:
        while self._body.count():
            item = self._body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _add(self, text: str, name: str = "", wrap: bool = True) -> QLabel:
        lbl = _label(text, name)
        lbl.setWordWrap(wrap)
        self._body.addWidget(lbl)
        return lbl

    def show_report(self, r, info, path, players: dict | None = None) -> None:
        """`r` is this player's report; `players` (participant id -> report) adds the team list for the group review."""
        self._clear()
        me = r.me
        name = lambda cid: info.name(cid) if info else f"#{cid}"  # noqa: E731
        self._add("VICTORY" if r.win else "DEFEAT", "win" if r.win else "loss")
        role = ROLE_TITLE.get(me.role, me.role.title())
        queue = QUEUES.get(r.queue_id, r.game_mode.title())
        self._add(f"{name(me.champion_id)} · {role} · {queue} · {_clock(r.duration_s)}", "meta")
        kda = (me.kills + me.assists) / max(1, me.deaths)
        self._add(f"{me.kills}/{me.deaths}/{me.assists} ({kda:.1f})  ·  {me.cs / r.minutes:.1f} CS/min  ·  "
                  f"{r.kill_participation:.0%} KP  ·  {me.vision / r.minutes:.1f} vision/min")
        if r.opponent and r.at10:
            self._add(f"vs {name(r.opponent.champion_id)} at 10:00: {r.at10.gold:+d} gold, {r.at10.cs:+d} CS, "
                      f"{r.at10.level:+d} level", "meta")
        self.praise_lines = list(r.praise[:SHOWN_NOTES])
        self.tip_lines = list(r.tips[:SHOWN_NOTES])
        self._body.addWidget(_rule())
        self._add("WHAT WENT WELL", "section", wrap=False)
        for t in self.praise_lines or ["Nothing stood out this time"]:
            self._add(f"+  {t}", "good")
        self._add("WHAT TO WORK ON", "section", wrap=False)
        for t in self.tip_lines or ["Nothing to fix this time"]:
            self._add(f"•  {t}", "work")
        self.team_lines = []
        mates = [players[ln.participant_id] for ln in r.allies
                 if players and ln.participant_id != me.participant_id and ln.participant_id in players]
        if mates:
            self._body.addWidget(_rule())
            self._add("TEAM", "section", wrap=False)
            for m in mates:
                who = m.name or name(m.me.champion_id)
                head = f"{who} · {name(m.me.champion_id)} {m.me.kills}/{m.me.deaths}/{m.me.assists}"
                notes = [(f"+  {m.praise[0]}", "good")] if m.praise else []
                notes += [(f"•  {m.tips[0]}", "work")] if m.tips else []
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
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, BG)
        p.setPen(QPen(GOLD_DARK, 1))
        p.drawPath(path)
        p.end()
