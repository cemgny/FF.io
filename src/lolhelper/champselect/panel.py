"""Champion select side panel: a modern, icon-first overlay beside the League Client.

Icons are only read from disk here (ImageStore.local); the controller downloads them beforehand.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from ..overlay import ALERT_FONT_FAMILY, load_fonts
from .session import ChampSelectView
from .stats import POSITION_NAME

WIDTH = 310  # fits the 320 px left beside a 1280x720 client on a 1080p screen
GAP = 8
GOLD = QColor(200, 170, 110)
GOLD_DARK = QColor(120, 90, 40)
TEXT = QColor(205, 214, 224)
MUTED = QColor(140, 150, 160)
GOOD = QColor(110, 200, 140)
BG = QColor(9, 13, 19, 238)
TILE_BG = QColor(30, 35, 40)

STYLE = f"""
QLabel {{ color: rgb({TEXT.red()},{TEXT.green()},{TEXT.blue()}); font-family: 'Segoe UI'; font-size: 12px; }}
QLabel#brand {{ color: rgb(200,170,110); font-family: '{ALERT_FONT_FAMILY}'; font-size: 15px; font-weight: 700; }}
QLabel#subtitle {{ color: rgb(140,150,160); font-size: 10px; letter-spacing: 2px; }}
QLabel#section {{ color: rgb(200,170,110); font-family: '{ALERT_FONT_FAMILY}'; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QLabel#champ {{ color: white; font-size: 15px; font-weight: 600; }}
QLabel#meta {{ color: rgb(140,150,160); font-size: 11px; }}
QLabel#arrow {{ color: rgb(120,90,40); font-size: 16px; }}
QLabel#status {{ color: rgb(110,200,140); font-size: 11px; }}
QFrame#rule {{ background: rgba(120,90,40,140); max-height: 1px; min-height: 1px; border: 0; }}
QPushButton#import {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #d7b86e, stop:1 #a8823c);
    color: #0b0f14; font-family: '{ALERT_FONT_FAMILY}'; font-weight: 700; font-size: 13px; letter-spacing: 1px;
    border: 1px solid #f0e6d2; border-radius: 4px; padding: 7px; }}
QPushButton#import:disabled {{ background: #2a2f36; color: #6b7280; border: 1px solid #3a3f46; }}
QPushButton#choose {{ background: #1e2328; color: #c8aa6e; border: 1px solid #785a28; border-radius: 3px; padding: 4px 8px; }}
QComboBox {{ background: #1e2328; color: #cdd6e0; border: 1px solid #3a3f46; padding: 3px; }}
QPushButton#option {{ background: #1e2328; color: #8c96a0; border: 1px solid #3a3f46; border-radius: 3px;
    padding: 2px 6px; font-family: 'Segoe UI'; font-size: 11px; font-weight: 600; }}
QPushButton#option:checked {{ color: #f0e6d2; border: 1px solid #c8aa6e; background: #2a2416; }}
QPushButton#option:hover {{ border: 1px solid #785a28; }}
"""


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def games(n: int) -> str:
    return f"{n:,}"


def skill_max_order(order: tuple[str, ...]) -> list[str]:
    """Order in which Q/W/E get their 5th point (R excluded), e.g. ['Q', 'W', 'E']."""
    counts: dict[str, int] = {}
    finished: list[str] = []
    for s in order:
        if s not in "QWE":
            continue
        counts[s] = counts.get(s, 0) + 1
        if counts[s] == 5:
            finished.append(s)
    rest = sorted((s for s in "QWE" if s not in finished), key=lambda s: -counts.get(s, 0))
    return finished + rest


def view_icon_urls(view: ChampSelectView, names) -> list[str | None]:
    """Every icon the panel will draw for this view, so they can be downloaded first."""
    urls: list[str | None] = []
    if view.enemy_laner:
        urls.append(names.champion_icon_url(view.enemy_laner))
    urls += [names.champion_icon_url(c.champion_id) for c in view.counters]
    b = view.build
    if b is not None:
        urls.append(names.champion_icon_url(b.champion_id))
        urls += [names.rune_icon_url(p) for p in b.runes.perks[:6]]
        urls += [names.shard_icon_url(p) for p in b.runes.perks[6:]]
        urls += [names.spell_icon_url(s) for s in b.spells]
        urls += [names.item_icon_url(i) for i in b.starter + b.core + b.boots]
        for choice in b.rune_choices[1:]:   # the other options, so switching to one shows its icons at once
            urls += [names.rune_icon_url(p) for p in choice.page.perks[:6]]
            urls += [names.shard_icon_url(p) for p in choice.page.perks[6:]]
        for choice in b.core_choices[1:]:
            urls += [names.item_icon_url(i) for i in choice.ids]
        champ = names.champion(b.champion_id)
        if champ is not None:
            for slot in "QWE":
                a = names.ability(champ.key, slot)
                urls.append(a[1] if a else None)
    return urls


class IconTile(QWidget):
    """A rounded icon with an optional caption under it; shows initials until the image is on disk."""

    def __init__(self, size: int, path=None, tooltip: str = "", caption: str = "", caption_color: QColor = TEXT,
                 border: QColor = GOLD_DARK, round_: bool = False, fallback: str = ""):
        super().__init__()
        self._size, self.caption, self._caption_color = size, caption, caption_color
        self._border, self._round = border, round_
        self._fallback = (fallback or tooltip or "?")[:2].upper()
        pix = QPixmap(str(path)) if path else QPixmap()
        self._pix = pix if not pix.isNull() else None
        self.has_image = self._pix is not None
        self.setToolTip(tooltip)
        cap_h = 15 if caption else 0
        self.setFixedSize(max(size, 34 if caption else size), size + cap_h)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        x = (self.width() - self._size) / 2
        r = QRectF(x + 0.5, 0.5, self._size - 1, self._size - 1)
        path = QPainterPath()
        if self._round:
            path.addEllipse(r)
        else:
            path.addRoundedRect(r, 5, 5)
        p.fillPath(path, TILE_BG)
        if self._pix is not None:
            p.save()
            p.setClipPath(path)
            p.drawPixmap(r.toRect(), self._pix)
            p.restore()
        else:
            p.setPen(MUTED)
            f = QFont("Segoe UI", weight=QFont.Weight.DemiBold)
            f.setPixelSize(max(8, self._size // 3))
            p.setFont(f)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._fallback)
        p.setBrush(QBrush())
        p.setPen(QPen(self._border, 1.2))
        p.drawPath(path)
        if self.caption:
            p.setPen(self._caption_color)
            f = QFont("Segoe UI", weight=QFont.Weight.DemiBold)
            f.setPixelSize(10)
            p.setFont(f)
            p.drawText(QRectF(0, self._size + 1, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.caption)
        p.end()


def _row(*widgets, spacing: int = 6) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(spacing)
    row.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        if w is None:
            row.addStretch(1)
        elif isinstance(w, int):
            row.addSpacing(w)
        else:
            row.addWidget(w, 0, Qt.AlignmentFlag.AlignBottom)
    return row


def _label(text: str, name: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        lbl.setObjectName(name)
    return lbl


def _rule() -> QFrame:
    f = QFrame()
    f.setObjectName("rule")
    return f


class ChampSelectPanel(QWidget):
    import_all = Signal()
    page_chosen = Signal(int)
    rune_option_chosen = Signal(int)   # index into build.rune_choices
    core_option_chosen = Signal(int)   # index into build.core_choices

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        load_fonts()
        self.setStyleSheet(STYLE)
        self.setFixedWidth(WIDTH)
        self._capture_excluded = False
        self.counter_tiles: list[IconTile] = []
        self.rune_tiles: list[IconTile] = []
        self.spell_tiles: list[IconTile] = []
        self.item_tiles: list[IconTile] = []
        self.skill_tiles: list[IconTile] = []
        self.rune_option_buttons: list[QPushButton] = []
        self.core_option_buttons: list[QPushButton] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)
        lay.addLayout(_row(_label("FEEDER.IO", "brand"), None, _label("CHAMPION SELECT", "subtitle")))
        lay.addWidget(_rule())

        self.enemy_label = _label("", "meta")
        self.champion_name_label = _label("", "champ")
        self.champion_meta_label = _label("", "meta")
        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(8)
        lay.addWidget(self._content)

        self.chooser = QWidget()
        cl = QVBoxLayout(self.chooser)
        cl.setContentsMargins(0, 2, 0, 0)
        hint = _label("Which rune page may Feeder.io use? Your other pages are never touched.", "meta")
        hint.setWordWrap(True)
        cl.addWidget(hint)
        self.page_combo = QComboBox()
        self.choose_button = QPushButton("Use this page")
        self.choose_button.setObjectName("choose")
        crow = QHBoxLayout()
        crow.addWidget(self.page_combo, 1)
        crow.addWidget(self.choose_button)
        cl.addLayout(crow)
        lay.addWidget(self.chooser)
        self.choose_button.clicked.connect(self._choose)

        self.import_button = QPushButton("IMPORT ALL")
        self.import_button.setObjectName("import")
        self.import_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_button.clicked.connect(self.import_all.emit)
        lay.addWidget(self.import_button)
        self.status_label = _label("", "status")
        self.status_label.setWordWrap(True)
        lay.addWidget(self.status_label)
        self.chooser.hide()

    # ---- content -----------------------------------------------------------------------
    def _clear_content(self) -> None:
        for lbl in (self.enemy_label, self.champion_name_label, self.champion_meta_label):
            lbl.setParent(None)
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            _dispose(item)

    def show_view(self, view: ChampSelectView, names, images, page_choices: list[tuple[int, str]] | None,
                  status: str, picked: tuple[int, int] = (0, 0)) -> None:
        """picked = (rune page, core path) chosen among build.rune_choices / build.core_choices."""
        self._clear_content()
        cl = self._content_layout

        def tile(size, url, tooltip="", **kw):
            return IconTile(size, images.local(url), tooltip, **kw)

        # Counters
        cl.addWidget(_label("COUNTERS", "section"))
        self.counter_tiles = []
        if view.enemy_laner:
            name = names.champion_name(view.enemy_laner)
            self.enemy_label.setText(f"vs {name}")
            enemy = tile(22, names.champion_icon_url(view.enemy_laner), name, round_=True)
            cl.addLayout(_row(enemy, self.enemy_label, None))
            for c in view.counters:
                ours = 1 - c.enemy_win_rate
                cname = names.champion_name(c.champion_id)
                self.counter_tiles.append(tile(
                    38, names.champion_icon_url(c.champion_id),
                    f"{cname} — {pct(ours)} win rate vs {name} ({games(c.games)} games)",
                    caption=pct(ours), caption_color=GOOD if ours >= 0.52 else TEXT, fallback=cname))
            if self.counter_tiles:
                cl.addLayout(_row(*self.counter_tiles, None, spacing=8))
            else:
                cl.addWidget(_label("Not enough data", "meta"))
        else:
            self.enemy_label.setText("Enemy laner not picked yet")
            cl.addWidget(self.enemy_label)
        cl.addWidget(_rule())

        # Build
        full = view.build
        b = full.choose(*picked) if full is not None else None
        self.rune_tiles, self.spell_tiles, self.item_tiles, self.skill_tiles = [], [], [], []
        self.rune_option_buttons, self.core_option_buttons = [], []
        if b is None:
            self.champion_name_label.setText("Pick a champion to see its build")
            self.champion_meta_label.setText("")
            cl.addWidget(self.champion_name_label)
        else:
            champ_name = names.champion_name(b.champion_id)
            self.champion_name_label.setText(champ_name)
            stale = " · cached data" if b.stale else ""
            pos = POSITION_NAME.get(b.position, b.position)
            self.champion_meta_label.setText(f"{pos} · {pct(b.win_rate)} WR · {games(b.games)} games{stale}")
            head_text = QVBoxLayout()
            head_text.setSpacing(0)
            head_text.addWidget(self.champion_name_label)
            head_text.addWidget(self.champion_meta_label)
            head = QHBoxLayout()
            head.setSpacing(10)
            head.addWidget(tile(48, names.champion_icon_url(b.champion_id), champ_name, border=GOLD))
            head.addLayout(head_text, 1)
            cl.addLayout(head)

            r = b.runes
            keystone = tile(34, names.rune_icon_url(r.perks[0]),
                            f"{names.rune_name(r.primary_style)} — {names.rune_name(r.perks[0])}", round_=True, border=GOLD)
            primary = [tile(24, names.rune_icon_url(p), names.rune_name(p), round_=True) for p in r.perks[1:4]]
            secondary = [tile(24, names.rune_icon_url(p), f"{names.rune_name(r.sub_style)} — {names.rune_name(p)}",
                              round_=True) for p in r.perks[4:6]]
            shards = [tile(16, names.shard_icon_url(p), names.stat_shard_name(p), round_=True) for p in r.perks[6:]]
            self.rune_tiles = [keystone, *primary, *secondary, *shards]
            self.rune_option_buttons = self._options(
                [(f"{pct(c.win_rate)}", f"{names.rune_name(c.page.perks[0])} · {pct(c.win_rate)} win rate · "
                  f"{games(c.games)} games", images.local(names.rune_icon_url(c.page.perks[0])))
                 for c in full.rune_choices], picked[0], self.rune_option_chosen)
            cl.addLayout(_row(_label("RUNES", "section"), None, *self.rune_option_buttons, spacing=4))
            cl.addLayout(_row(keystone, *primary, 6, *secondary, 6, *shards, None, spacing=4))

            self.spell_tiles = [tile(28, names.spell_icon_url(s), names.spell_name(s)) for s in b.spells]
            champ = names.champion(b.champion_id)
            for slot in skill_max_order(b.skill_order):
                a = names.ability(champ.key, slot) if champ else None
                self.skill_tiles.append(tile(28, a[1] if a else None, f"{slot} · {a[0]}" if a else slot,
                                             caption=slot, caption_color=GOLD, fallback=slot))
            skills: list = []
            for i, t in enumerate(self.skill_tiles):
                if i:
                    skills.append(_label("›", "arrow"))
                skills.append(t)
            cl.addLayout(_row(_label("SPELLS", "section"), None, _label("SKILL ORDER", "section")))
            cl.addLayout(_row(*self.spell_tiles, None, *skills, spacing=5))

            groups = []
            for title, ids in (("START", b.starter), ("CORE", b.core), ("BOOTS", b.boots)):
                tiles = [tile(28, names.item_icon_url(i), names.item_name(i)) for i in ids]
                self.item_tiles += tiles
                if tiles:
                    groups.append((title, tiles))
            self.core_option_buttons = self._options(
                [(f"#{i + 1} {pct(c.win_rate)}", " › ".join(names.item_name(x) for x in c.ids)
                  + f" · {pct(c.win_rate)} win rate · {games(c.games)} games", None)
                 for i, c in enumerate(full.core_choices)], picked[1], self.core_option_chosen)
            cl.addLayout(_row(_label("ITEMS", "section"), None, *self.core_option_buttons, spacing=4))
            item_row: list = []
            for gi, (_, tiles) in enumerate(groups):
                if gi:
                    item_row.append(_label("›", "arrow"))
                item_row += tiles
            cl.addLayout(_row(*item_row, None, spacing=4))

        # Chooser / button / status
        if page_choices is not None:
            self.page_combo.clear()
            for pid, pname in page_choices:
                self.page_combo.addItem(pname, pid)
            self.chooser.show()
        else:
            self.chooser.hide()
        self.import_button.setEnabled(b is not None and page_choices is None)
        self.status_label.setText(status)
        self._fit_height()

    def _options(self, entries: list[tuple[str, str, object]], picked: int, signal) -> list[QPushButton]:
        """One toggle per choice (none when there is nothing to choose); a click reports its index."""
        if len(entries) < 2:
            return []
        buttons = []
        for i, (text, tooltip, icon_path) in enumerate(entries):
            btn = QPushButton(text)
            btn.setObjectName("option")
            btn.setCheckable(True)
            btn.setChecked(i == picked)
            btn.setToolTip(tooltip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if icon_path:
                btn.setIcon(QIcon(str(icon_path)))
            btn.clicked.connect(lambda _=False, index=i: signal.emit(index))
            buttons.append(btn)
        return buttons

    def _fit_height(self) -> None:
        # Widgets added to an already visible window are shown by a queued event; show them now so
        # the layout measures them. Without a height-for-width item (empty status) the layout returns
        # -1, so fall back to the size hint.
        for child in self._content.findChildren(QWidget):  # nothing inside the content is meant to be hidden
            child.setVisible(True)
        layout = self.layout()
        layout.invalidate()
        layout.activate()
        h = layout.totalHeightForWidth(self.width())
        self.setFixedHeight(h if h > 0 else layout.totalSizeHint().height())

    def _choose(self) -> None:
        page_id = self.page_combo.currentData()
        if page_id:
            self.page_chosen.emit(int(page_id))

    # ---- window ------------------------------------------------------------------------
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

    def place_beside(self, client: tuple[int, int, int, int], screen: tuple[int, int, int, int]) -> None:
        left, top, right, _ = client
        w = self.width()
        if right + GAP + w <= screen[2]:
            x = right + GAP                      # right of the client
        elif left - GAP - w >= screen[0]:
            x = left - GAP - w                   # left of the client
        else:
            x = right - w - GAP                  # no room: inside the client's right edge
        self.move(x, top)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._capture_excluded:
            from ..overlay import _native_windows

            if _native_windows():
                from .. import winutil

                winutil.exclude_from_capture(int(self.winId()))
                winutil.set_no_activate(int(self.winId()))
            self._capture_excluded = True


def _dispose(item) -> None:
    """Remove a layout item and everything under it (labels we keep are re-parented first)."""
    w = item.widget()
    if w is not None:
        w.setParent(None)
        w.deleteLater()
        return
    sub = item.layout()
    if sub is not None:
        while sub.count():
            _dispose(sub.takeAt(0))
        sub.deleteLater()


_ = QSizePolicy  # kept for layout tweaks
