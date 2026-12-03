"""Champion select side panel: a modern, icon-first overlay beside the League Client.

Icons are only read from disk here (ImageStore.local); the controller downloads them beforehand.
"""

from __future__ import annotations

import re
from functools import partial

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import theme
from ..overlay import ALERT_FONT_FAMILY, load_fonts
from .session import ChampSelectView
from .stats import POSITION_NAME

WIDTH = 310  # at 100%; the panel's own size (Settings.champ_panel_scale, Shift + right-drag) multiplies it
GAP = 8
GOLD = theme.GOLD
GOLD_DARK = theme.GOLD_DEEP
TEXT = theme.TEXT
MUTED = theme.MUTED
GOOD = theme.GOOD
BG = theme.with_alpha(theme.INK, 240)
TILE_BG = theme.SURFACE
TILE_EDGE = QColor(255, 255, 255, 40)

_CSS = f"""
QLabel {{ color: {theme.css(TEXT)}; font-family: '{theme.UI_FAMILY}'; font-size: 12px; }}
QLabel#brand {{ color: {theme.css(GOLD)}; font-family: '{ALERT_FONT_FAMILY}'; font-size: 15px; font-weight: 700; }}
QLabel#subtitle {{ color: {theme.css(MUTED)}; font-size: 11px; }}
QLabel#section {{ color: {theme.css(MUTED)}; font-size: 11px; font-weight: 600; }}
QLabel#welltitle {{ color: {theme.css(theme.FAINT)}; font-size: 10px; font-weight: 600; }}
QLabel#champ {{ color: white; font-size: 16px; font-weight: 600; }}
QLabel#meta {{ color: {theme.css(MUTED)}; font-size: 11px; }}
QLabel#arrow {{ color: {theme.css(theme.FAINT)}; font-size: 14px; }}
QLabel#teamnote {{ color: {theme.css(theme.WARN)}; font-size: 12px; font-weight: 600; }}
QLabel#status {{ color: {theme.css(GOOD)}; font-size: 11px; }}
QLabel#value {{ color: white; font-family: '{theme.NUM_FAMILY}', '{theme.UI_FAMILY}'; font-size: 15px; font-weight: 600; }}
QFrame#rule {{ background: rgba(255,255,255,24); max-height: 1px; min-height: 1px; border: 0; }}
QFrame#well {{ background: rgba(25,33,44,205); border: 1px solid rgba(255,255,255,20); border-radius: 6px; }}
QPushButton#import {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #dcc07c, stop:1 #b08d47);
    color: #0b0f14; font-family: '{theme.UI_FAMILY}'; font-weight: 700; font-size: 13px;
    border: 0; border-radius: 6px; padding: 8px; }}
QPushButton#import:hover {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #ecd596, stop:1 #c09c54); }}
QPushButton#import:pressed {{ background: #a8823c; }}
QPushButton#import:disabled {{ background: rgba(25,33,44,220); color: {theme.css(theme.FAINT)}; }}
QPushButton#option {{ background: transparent; color: {theme.css(MUTED)}; border: 1px solid rgba(255,255,255,28);
    border-radius: 9px; padding: 1px 8px; min-height: 16px; font-family: '{theme.NUM_FAMILY}', '{theme.UI_FAMILY}'; font-size: 11px;
    font-weight: 600; }}
QPushButton#option:checked {{ color: {theme.css(theme.GOLD_BRIGHT)}; border: 1px solid {theme.css(GOLD)};
    background: rgba(200,170,110,40); }}
QPushButton#option:hover {{ border: 1px solid {theme.css(GOLD_DARK)}; }}
QToolTip {{ background: #0b1118; color: {theme.css(TEXT)}; border: 1px solid rgba(255,255,255,45); padding: 4px 6px;
    font-family: '{theme.UI_FAMILY}'; font-size: 12px; }}
"""


def scaled_css(css: str, f: float) -> str:
    """The stylesheet with every pixel size times f (hairlines stay 1 px)."""
    def grow(m) -> str:
        n = int(m.group(1))
        return m.group(0) if n <= 1 else f"{max(2, round(n * f))}px"
    return re.sub(r"(\d+)px", grow, css)


def style(f: float = 1.0) -> str:
    return scaled_css(_CSS, f)


STYLE = style()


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
    urls += [names.champion_icon_url(b.champion_id) for b in getattr(view, "bans", ())]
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
                 border: QColor = TILE_EDGE, round_: bool = False, fallback: str = "", scale: float = 1.0):
        super().__init__()
        self._size, self.caption, self._caption_color = size, caption, caption_color
        self._k = scale
        self._border, self._round = border, round_
        self._fallback = (fallback or tooltip or "?")[:2].upper()
        pix = QPixmap(str(path)) if path else QPixmap()
        self._pix = pix if not pix.isNull() else None
        self.has_image = self._pix is not None
        self.setToolTip(tooltip)
        cap_h = round(15 * scale) if caption else 0
        self.setFixedSize(max(size, round(34 * scale) if caption else size), size + cap_h)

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
            path.addRoundedRect(r, 6 * self._k, 6 * self._k)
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
        p.setPen(QPen(self._border, max(1.2, 1.2 * self._k)))
        p.drawPath(path)
        if self.caption:
            p.setPen(self._caption_color)
            p.setFont(theme.num_font(11 * self._k, QFont.Weight.DemiBold))
            p.drawText(QRectF(0, self._size + 1, self.width(), 14 * self._k), Qt.AlignmentFlag.AlignCenter, self.caption)
        p.end()


def _row(*widgets, spacing: int = 6, scale: float = 1.0) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(round(spacing * scale))
    row.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        if w is None:
            row.addStretch(1)
        elif isinstance(w, int):
            row.addSpacing(round(w * scale))
        else:
            row.addWidget(w, 0, Qt.AlignmentFlag.AlignBottom)
    return row


def _label(text: str, name: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        lbl.setObjectName(name)
    return lbl


def _well(title: str, widgets, spacing: int = 4, scale: float = 1.0) -> QFrame:
    """A quiet box that groups icons under a small title (Start / Core / Boots)."""
    f = QFrame()
    f.setObjectName("well")
    lay = QVBoxLayout(f)
    k = scale
    lay.setContentsMargins(round(6 * k), round(4 * k), round(6 * k), round(6 * k))
    lay.setSpacing(round(3 * k))
    lay.addWidget(_label(title, "welltitle"))
    lay.addLayout(_row(*widgets, spacing=spacing, scale=k))
    return f


def _rule() -> QFrame:
    f = QFrame()
    f.setObjectName("rule")
    return f


class ChampSelectPanel(QWidget):
    import_all = Signal()
    rune_option_chosen = Signal(int)   # index into build.rune_choices
    core_option_chosen = Signal(int)   # index into build.core_choices

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        load_fonts()
        self._f = 1.0
        self._last: tuple | None = None   # the last show_view arguments, to draw them again at a new size
        self._capture_excluded = False
        self.counter_tiles: list[IconTile] = []
        self.ban_tiles: list[IconTile] = []
        self.team_note_labels: list[QLabel] = []
        self.rune_tiles: list[IconTile] = []
        self.spell_tiles: list[IconTile] = []
        self.item_tiles: list[IconTile] = []
        self.skill_tiles: list[IconTile] = []
        self.rune_option_buttons: list[QPushButton] = []
        self.core_option_buttons: list[QPushButton] = []

        lay = QVBoxLayout(self)
        lay.addLayout(_row(_label("FEEDER.IO", "brand"), None, _label("Champion select", "subtitle")))
        lay.addWidget(_rule())

        self.enemy_label = _label("", "meta")
        self.champion_name_label = _label("", "champ")
        self.champion_meta_label = _label("", "meta")
        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(8)
        lay.addWidget(self._content)

        self.import_button = QPushButton("Import runes, spells and items")
        self.import_button.setObjectName("import")
        self.import_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_button.clicked.connect(self.import_all.emit)
        lay.addWidget(self.import_button)
        self.status_label = _label("", "status")
        self.status_label.setWordWrap(True)
        lay.addWidget(self.status_label)
        self._apply_metrics()

    # ---- size --------------------------------------------------------------------------
    def _apply_metrics(self) -> None:
        f = self._f
        self.setStyleSheet(style(f))
        self.setFixedWidth(round(WIDTH * f))
        self.layout().setContentsMargins(round(14 * f), round(12 * f), round(14 * f), round(14 * f))
        self.layout().setSpacing(round(9 * f))
        self._content_layout.setSpacing(round(8 * f))

    def set_scale(self, f: float) -> None:
        """The panel's size (1.0 = 100%): type, icons, spacing and width all follow it."""
        if abs(f - self._f) < 1e-6:
            return
        self._f = f
        self._apply_metrics()
        if self._last is not None:
            self.show_view(*self._last)

    # ---- content -----------------------------------------------------------------------
    def _clear_content(self) -> None:
        for lbl in (self.enemy_label, self.champion_name_label, self.champion_meta_label):
            lbl.setParent(None)
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            _dispose(item)

    def set_plan(self, plan) -> None:
        """Claude's game plan as (label, text) lines; drawn with the next view, and at once when one is showing."""
        self.plan_lines = tuple(plan or ())
        if getattr(self, "_last", None) is not None:
            self.show_view(*self._last)

    def show_view(self, view: ChampSelectView, names, images, page_choices: list[tuple[int, str]] | None,
                  status: str, picked: tuple[int, int] = (0, 0)) -> None:
        """picked = (rune page, core path) chosen among build.rune_choices / build.core_choices.
        `page_choices` is no longer used: an import writes the page selected in the client."""
        self._last = (view, names, images, page_choices, status, picked)
        self._clear_content()
        cl = self._content_layout
        f = self._f
        row = partial(_row, scale=f)

        def tile(size, url, tooltip="", **kw):
            return IconTile(round(size * f), images.local(url), tooltip, scale=f, **kw)

        # Bans (only while a ban of mine is still to come) and what the team is missing
        self.ban_tiles, self.team_note_labels = [], []
        bans = getattr(view, "bans", ())
        if bans:
            cl.addWidget(_label("Worth banning", "section"))
            for ban in bans:
                bname, vname = names.champion_name(ban.champion_id), names.champion_name(ban.versus_id)
                self.ban_tiles.append(tile(
                    38, names.champion_icon_url(ban.champion_id),
                    f"{bname} — wins {pct(ban.win_rate)} against your {vname} ({games(ban.games)} games)",
                    caption=pct(ban.win_rate), caption_color=theme.BAD, fallback=bname))
            cl.addLayout(row(*self.ban_tiles, None, spacing=8))
            cl.addWidget(_rule())
        for note in getattr(view, "team_notes", ()):
            lbl = _label(note, "teamnote")
            lbl.setWordWrap(True)
            self.team_note_labels.append(lbl)
            cl.addWidget(lbl)
        if self.team_note_labels:
            cl.addWidget(_rule())
        self.plan_labels = []
        plan = getattr(self, "plan_lines", ())
        if plan:
            cl.addWidget(_label("Game plan · Claude", "section"))
            for label, text in plan:
                lbl = _label(f"{label}: {text}", "teamnote")
                lbl.setWordWrap(True)
                self.plan_labels.append(lbl)
                cl.addWidget(lbl)
            cl.addWidget(_rule())

        # Counters
        cl.addWidget(_label("Best picks against your lane", "section"))
        self.counter_tiles = []
        if view.enemy_laner:
            name = names.champion_name(view.enemy_laner)
            self.enemy_label.setText(f"vs {name}")
            enemy = tile(22, names.champion_icon_url(view.enemy_laner), name, round_=True)
            cl.addLayout(row(enemy, self.enemy_label, None))
            for c in view.counters:
                ours = 1 - c.enemy_win_rate
                cname = names.champion_name(c.champion_id)
                self.counter_tiles.append(tile(
                    38, names.champion_icon_url(c.champion_id),
                    f"{cname} — {pct(ours)} win rate vs {name} ({games(c.games)} games)",
                    caption=pct(ours), caption_color=GOOD if ours >= 0.52 else TEXT, fallback=cname))
            if self.counter_tiles:
                cl.addLayout(row(*self.counter_tiles, None, spacing=8))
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
            head.setSpacing(round(10 * f))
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
            cl.addLayout(row(_label("Runes", "section"), None, *self.rune_option_buttons, spacing=4))
            cl.addLayout(row(keystone, *primary, 6, *secondary, 6, *shards, None, spacing=4))

            self.spell_tiles = [tile(28, names.spell_icon_url(s), names.spell_name(s)) for s in b.spells]
            champ = names.champion(b.champion_id)
            ability = getattr(names, "ability_local", names.ability)   # this runs on the GUI thread: no downloads
            for slot in skill_max_order(b.skill_order):
                a = ability(champ.key, slot) if champ else None
                self.skill_tiles.append(tile(28, a[1] if a else None, f"{slot} · {a[0]}" if a else slot,
                                             caption=slot, caption_color=GOLD, fallback=slot))
            skills: list = []
            for i, t in enumerate(self.skill_tiles):
                if i:
                    skills.append(_label("›", "arrow"))
                skills.append(t)
            cl.addLayout(row(_label("Spells", "section"), None, _label("Max order", "section")))
            cl.addLayout(row(*self.spell_tiles, None, *skills, spacing=5))

            groups = []
            for title, ids in (("Start", b.starter), ("Core", b.core), ("Boots", b.boots)):
                tiles = [tile(28, names.item_icon_url(i), names.item_name(i)) for i in ids]
                self.item_tiles += tiles
                if tiles:
                    groups.append((title, tiles))
            self.core_option_buttons = self._options(
                [(f"#{i + 1} {pct(c.win_rate)}", " › ".join(names.item_name(x) for x in c.ids)
                  + f" · {pct(c.win_rate)} win rate · {games(c.games)} games", None)
                 for i, c in enumerate(full.core_choices)], picked[1], self.core_option_chosen)
            cl.addLayout(row(_label("Items", "section"), None, *self.core_option_buttons, spacing=4))
            cl.addLayout(row(*[_well(title, tiles, scale=f) for title, tiles in groups], None, spacing=6))

        self.import_button.setEnabled(b is not None)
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
                btn.setIconSize(QSize(round(14 * self._f), round(14 * self._f)))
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

    # ---- window ------------------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.paint_panel(p, QRectF(self.rect()), radius=10)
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
            from ..overlay import _native_windows, apply_capture

            if _native_windows():
                from .. import winutil

                apply_capture(self)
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
