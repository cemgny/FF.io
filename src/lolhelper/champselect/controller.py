"""Glue: LCU session -> view (fetched off the GUI thread) -> panel; panel clicks -> client writes."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from ..config import Settings
from .importer import editable_pages, import_item_set, import_runes, import_spells
from .panel import view_icon_urls
from .session import ChampSelectState, ChampSelectView, build_view, parse_session

log = logging.getLogger(__name__)
CHOOSE_PAGE = "Choose the rune page Feeder.io may use"


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="champ-select", daemon=True).start()


class ChampSelectController(QObject):
    _view_ready = Signal(object)
    _choices_ready = Signal(object)
    _import_done = Signal(object)

    def __init__(self, settings: Settings, persist: Callable[[], None], lcu, static, stats_factory, panel,
                 run_async: Callable[[Callable[[], None]], None] = start_thread,
                 place: Callable[[object], None] | None = None, images=None):
        super().__init__()
        self._s = settings
        self._persist = persist
        self._lcu = lcu
        self._static = static
        self._stats_factory = stats_factory
        self._stats = None
        self._stats_version = None
        self._panel = panel
        self._run = run_async
        self._place = place or (lambda p: None)
        self._images = images or _NoImages()
        self._state: ChampSelectState | None = None
        self._view: ChampSelectView | None = None
        self._choices: list[tuple[int, str]] | None = None
        self._status = ""
        self._busy = False
        self._view_ready.connect(self._on_view)
        self._choices_ready.connect(self._on_choices)
        self._import_done.connect(self._on_import_done)

    # ---- session -> view ---------------------------------------------------------------
    def on_lcu(self, phase: str, session: dict | None) -> None:
        if phase != "ChampSelect" or not self._s.champ_select_enabled:
            self._state, self._view, self._choices, self._status = None, None, None, ""
            self._panel.hide()
            return
        state = parse_session(session)
        if state is None or state == self._state:
            return
        self._state = state

        def work() -> None:
            try:
                view = build_view(state, self._stats_for_patch())
                self._images.prefetch(view_icon_urls(view, self._static))  # icons on disk before showing
            except Exception:  # noqa: BLE001 - bad data must not kill the panel
                log.exception("champion select view failed")
                return
            self._view_ready.emit((state, view))

        self._run(work)

    def _stats_for_patch(self):
        if not self._static.version:
            self._static.load()
        if self._stats is None or self._stats_version != self._static.version:
            self._stats = self._stats_factory(self._static.version)
            self._stats_version = self._static.version
        return self._stats

    def _on_view(self, payload) -> None:
        state, view = payload
        if state != self._state:
            return  # the session moved on while this was being fetched
        self._view = view
        self._refresh()

    def _refresh(self) -> None:
        if self._view is None:
            return
        self._panel.show_view(self._view, self._static, self._images, self._choices, self._status)
        self._place(self._panel)
        self._panel.show()

    # ---- clicks -> client writes -------------------------------------------------------
    def on_import_all(self) -> None:
        if self._busy or self._view is None or self._view.build is None or self._state is None:
            return
        if not self._s.rune_page_id:
            self._ask_for_page()
            return
        state, build, page_id = self._state, self._view.build, self._s.rune_page_id
        champion = self._static.champion(build.champion_id)
        key = champion.key if champion else str(build.champion_id)
        name = champion.name if champion else f"#{build.champion_id}"
        self._busy = True
        self._status = "Importing…"
        self._refresh()

        def work() -> None:
            runes, new_page = import_runes(self._lcu, page_id, build.runes,
                                           valid=getattr(self._static, "rune_page_valid", None))
            spells = import_spells(self._lcu, state.my_spells, build.spells)
            items = import_item_set(self._lcu, state.summoner_id, build, key, name)
            self._import_done.emit((runes, new_page, spells, items))

        self._run(work)

    def _on_import_done(self, payload) -> None:
        runes, new_page, spells, items = payload
        self._busy = False
        if new_page != self._s.rune_page_id:
            self._s.rune_page_id = new_page
            self._persist()
        self._status = " · ".join(r.message for r in (runes, spells, items))
        if not new_page:
            self._ask_for_page()  # the dedicated page is gone: choose again, nothing else was overwritten
            return
        self._refresh()

    def _ask_for_page(self) -> None:
        def work() -> None:
            self._choices_ready.emit(editable_pages(self._lcu))

        self._run(work)

    def _on_choices(self, choices) -> None:
        self._choices = list(choices)
        self._status = CHOOSE_PAGE if choices else "No editable rune page found"
        self._refresh()

    def on_page_chosen(self, page_id: int) -> None:
        self._s.rune_page_id = int(page_id)
        self._persist()
        self._choices = None
        self._status = ""
        self.on_import_all()


class _NoImages:
    def prefetch(self, urls) -> None:
        pass

    def local(self, url):
        return None
