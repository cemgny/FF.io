"""Clickable side panel shown beside the League Client during champion select."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .session import ChampSelectView
from .stats import POSITION_NAME

WIDTH = 320
GAP = 8
STYLE = """
QWidget#panel { background: #14181f; border: 1px solid #c8a44d; border-radius: 6px; }
QLabel { color: #e6e2d8; font-family: 'Segoe UI'; font-size: 12px; }
QLabel#title { color: #c8a44d; font-size: 13px; font-weight: 700; }
QLabel#section { color: #c8a44d; font-weight: 700; margin-top: 6px; }
QLabel#status { color: #9fd18b; }
QPushButton { background: #c8a44d; color: #14181f; font-weight: 700; border: 0; padding: 6px; border-radius: 4px; }
QPushButton:disabled { background: #4a4a4a; color: #9a9a9a; }
QComboBox { background: #222833; color: #e6e2d8; padding: 3px; }
"""


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def games(n: int) -> str:
    return f"{n:,}"


def skill_max_order(order: tuple[str, ...]) -> str:
    """Order in which Q/W/E get their 5th point (R excluded), e.g. 'Q > W > E'."""
    counts: dict[str, int] = {}
    finished: list[str] = []
    for s in order:
        if s not in "QWE":
            continue
        counts[s] = counts.get(s, 0) + 1
        if counts[s] == 5:
            finished.append(s)
    rest = sorted((s for s in "QWE" if s not in finished), key=lambda s: -counts.get(s, 0))
    return " > ".join(finished + rest)


class ChampSelectPanel(QWidget):
    import_all = Signal()
    page_chosen = Signal(int)

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(WIDTH)
        self._capture_excluded = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(3)
        self._label(lay, "Feeder.io — Champion Select", "title")
        self.counter_title = self._label(lay, "", "section")
        self.counter_rows = self._label(lay, "")
        self.build_title = self._label(lay, "", "section")
        self.build_rows = self._label(lay, "")

        self.chooser = QWidget()
        cl = QVBoxLayout(self.chooser)
        cl.setContentsMargins(0, 6, 0, 0)
        self._label(cl, "Which rune page may Feeder.io use? (your other pages are never touched)")
        row = QHBoxLayout()
        self.page_combo = QComboBox()
        self.choose_button = QPushButton("Use this page")
        row.addWidget(self.page_combo, 1)
        row.addWidget(self.choose_button)
        cl.addLayout(row)
        lay.addWidget(self.chooser)
        self.choose_button.clicked.connect(self._choose)

        self.import_button = QPushButton("Import all")
        self.import_button.clicked.connect(self.import_all.emit)
        lay.addWidget(self.import_button)
        self.status_label = self._label(lay, "", "status")
        self.chooser.hide()

    def _label(self, layout, text: str, name: str = "") -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.TextFormat.PlainText)
        if name:
            lbl.setObjectName(name)
        layout.addWidget(lbl)
        return lbl

    def _choose(self) -> None:
        page_id = self.page_combo.currentData()
        if page_id:
            self.page_chosen.emit(int(page_id))

    def show_view(self, view: ChampSelectView, names, page_choices: list[tuple[int, str]] | None, status: str) -> None:
        if view.enemy_laner:
            self.counter_title.setText(f"Against: {names.champion_name(view.enemy_laner)}")
            rows = [f"{names.champion_name(c.champion_id)}   {pct(1 - c.enemy_win_rate)}   ({games(c.games)} games)"
                    for c in view.counters]
            self.counter_rows.setText("\n".join(rows) if rows else "Not enough data")
        else:
            self.counter_title.setText("Enemy laner not picked yet")
            self.counter_rows.setText("")

        b = view.build
        if b is None:
            self.build_title.setText("Pick a champion to see its build")
            self.build_rows.setText("")
        else:
            stale = " · cached data" if b.stale else ""
            pos = POSITION_NAME.get(b.position, b.position)
            self.build_title.setText(f"{names.champion_name(b.champion_id)} · {pos} · {pct(b.win_rate)} WR · {games(b.games)} games{stale}")
            r = b.runes
            lines = [
                f"{names.rune_name(r.primary_style)}: " + ", ".join(names.rune_name(p) for p in r.perks[:4]),
                f"{names.rune_name(r.sub_style)}: " + ", ".join(names.rune_name(p) for p in r.perks[4:6]),
                "Shards: " + ", ".join(names.stat_shard_name(p) for p in r.perks[6:]),
                f"Spells: {self._spell(b.spells[0])} + {self._spell(b.spells[1])}",
                f"Start: {', '.join(names.item_name(i) for i in b.starter) or '-'}",
                f"Core: {', '.join(names.item_name(i) for i in b.core) or '-'}",
                f"Boots: {', '.join(names.item_name(i) for i in b.boots) or '-'}",
                f"Skills: {skill_max_order(b.skill_order)}",
            ]
            self.build_rows.setText("\n".join(lines))

        if page_choices is not None:
            self.page_combo.clear()
            for pid, name in page_choices:
                self.page_combo.addItem(name, pid)
            self.chooser.show()
        else:
            self.chooser.hide()
        self.import_button.setEnabled(b is not None and page_choices is None)
        self.status_label.setText(status)
        self._fit_height()

    def _fit_height(self) -> None:
        """Word-wrapped labels need height-for-width; adjustSize() alone cuts the last lines."""
        layout = self.layout()
        layout.activate()
        self.setFixedHeight(layout.totalHeightForWidth(WIDTH))

    @staticmethod
    def _spell(spell_id: int) -> str:
        return SPELLS.get(spell_id, f"#{spell_id}")

    def place_beside(self, client: tuple[int, int, int, int], screen: tuple[int, int, int, int]) -> None:
        left, top, right, _ = client
        x = right + GAP
        if x + self.width() > screen[2]:
            x = right - self.width() - GAP
        self.move(x, top)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._capture_excluded:
            from ..overlay import _native_windows

            if _native_windows():
                from .. import winutil

                winutil.exclude_from_capture(int(self.winId()))
            self._capture_excluded = True


SPELLS = {1: "Cleanse", 3: "Exhaust", 4: "Flash", 6: "Ghost", 7: "Heal", 11: "Smite", 12: "Teleport",
          13: "Clarity", 14: "Ignite", 21: "Barrier", 32: "Mark"}
