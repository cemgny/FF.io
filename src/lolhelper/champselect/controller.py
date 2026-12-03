"""Glue: LCU session -> view (fetched off the GUI thread) -> panel; panel clicks -> client writes."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from ..config import Settings
from .importer import ImportResult, import_item_set, import_runes, import_spells
from .panel import view_icon_urls
from .session import ChampSelectState, ChampSelectView, build_view, parse_session

log = logging.getLogger(__name__)
SUMMONERS_RIFT = 11  # builds and counters are Summoner's Rift data: hide the panel in ARAM, Arena, …


def start_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="champ-select", daemon=True).start()


BUILD_RETRY_S = 10.0
MASTERY = "/lol-champion-mastery/v1/local-player/champion-mastery"
POOL_SCAN = 15   # look this deep into the mastery list for champions of the assigned role


class ChampSelectController(QObject):
    _view_ready = Signal(object)
    _view_failed = Signal(object)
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
        self._picked = (0, 0)               # (rune page, core path) among the build's top choices
        self._picked_for: tuple | None = None
        self._chosen_core: dict[int, tuple[int, ...]] = {}   # champion id -> core path imported this session
        self._job_lock = threading.Lock()   # one view build at a time; the newest session state wins
        self._latest: ChampSelectState | None = None
        self._computing = False
        self._reload_static = True
        self._mastery: tuple[int, ...] | None = None   # most-played champions, for the ban suggestions
        self._retry_at: float | None = None   # a picked champion came back without a build: ask again then
        self._phase = "None"
        self._client_front = True
        self._view_ready.connect(self._on_view)
        self._view_failed.connect(self._on_view_failed)
        self._import_done.connect(self._on_import_done)

    # ---- session -> view ---------------------------------------------------------------
    def on_lcu(self, phase: str, session: dict | None) -> None:
        entering = phase == "ChampSelect" and self._phase != "ChampSelect"
        self._phase = phase
        if entering:
            self._reload_static = True  # pick up a new patch's champions/items in a long-running app
        rift = not isinstance(session, dict) or session.get("_mapId", SUMMONERS_RIFT) == SUMMONERS_RIFT
        if phase != "ChampSelect" or not self._s.champ_select_enabled or not rift:
            self._state, self._view, self._choices, self._status = None, None, None, ""
            self._panel.hide()
            return
        state = parse_session(session)
        if state is not None and state == self._state and self._retry_at is not None \
                and time.monotonic() >= self._retry_at:
            self._state, self._retry_at = None, None   # same lobby, but the build never arrived: fetch it again
        if state is None or state == self._state:
            return
        if self._state is not None and state.my_champion != self._state.my_champion:
            self._status = ""  # an old "Runes imported" must not describe the new champion
        self._state = state
        with self._job_lock:
            self._latest = state
            if self._computing:
                return  # the running worker will pick the newest state up
            self._computing = True
        self._run(self._build_views)

    def _champion_key(self, champion_id: int) -> str:
        champion = getattr(self._static, "champion", lambda _id: None)(champion_id)
        return champion.key if champion else ""

    def _build_views(self) -> None:
        while True:
            with self._job_lock:
                state = self._latest
            try:
                stats = self._stats_for_patch()
                view = build_view(state, stats, getattr(self._static, "champion_profile", None),
                                  self._pool() if state.banning else (), self._champion_key)
            except Exception:  # noqa: BLE001 - bad data must not kill the panel
                log.exception("champion select view failed")
                with self._job_lock:
                    if self._latest is not state:
                        continue
                    self._computing = False
                self._view_failed.emit(state)
                return
            self._view_ready.emit((state, view))  # text first, icons as they arrive
            try:
                self._images.prefetch(view_icon_urls(view, self._static))
            except Exception:  # noqa: BLE001
                log.exception("icon download failed")
            with self._job_lock:
                if self._latest is not state:
                    continue
                self._computing = False
            self._view_ready.emit((state, view))
            return

    def _pool(self) -> tuple[int, ...]:
        """The champions this player has played most (client mastery list), read once per session of the app."""
        if self._mastery is None:
            status, data = self._lcu.get(MASTERY)
            if status == 200 and isinstance(data, list):
                rows = sorted((r for r in data if isinstance(r, dict)), key=lambda r: -int(r.get("championPoints") or 0))
                self._mastery = tuple(int(r["championId"]) for r in rows[:POOL_SCAN] if r.get("championId"))
        return self._mastery or ()

    def _on_view_failed(self, state) -> None:
        if state == self._state:
            self._state = None  # the next poll (0.7 s) builds it again

    def _stats_for_patch(self):
        if self._reload_static or not self._static.version:
            self._reload_static = False
            self._static.load()
        if self._stats is None or self._stats_version != self._static.version:
            self._stats = self._stats_factory(self._static.version)
            self._stats_version = self._static.version
        return self._stats

    def _on_view(self, payload) -> None:
        state, view = payload
        if state != self._state:
            return  # the session moved on while this was being fetched
        missing = bool(state.my_champion) and view.build is None   # op.gg did not answer (or has no data)
        self._retry_at = time.monotonic() + BUILD_RETRY_S if missing else None
        self._view = view
        key = (view.build.champion_id, view.build.position) if view.build is not None else None
        if key != self._picked_for:          # another champion or role: start from the best options again
            self._picked, self._picked_for = (0, 0), key
        self._refresh()

    def _refresh(self) -> None:
        if self._view is None:
            return
        self._panel.show_view(self._view, self._static, self._images, self._choices, self._status,
                              picked=self._picked)
        self._place(self._panel)
        if self._client_front:
            self._panel.show()

    def on_focus(self, client_in_front: bool) -> None:
        """The panel belongs to the client: hide it while another program is in front."""
        if client_in_front == self._client_front:
            return
        self._client_front = client_in_front
        if not client_in_front:
            self._panel.hide()
        elif self._view is not None and self._state is not None:
            self._refresh()

    # ---- clicks -> client writes -------------------------------------------------------
    def on_rune_option(self, index: int) -> None:
        build = self._view.build if self._view is not None else None
        if build is not None and 0 <= index < len(build.rune_choices):
            self._picked = (index, self._picked[1])
            self._refresh()

    def on_core_option(self, index: int) -> None:
        build = self._view.build if self._view is not None else None
        if build is not None and 0 <= index < len(build.core_choices):
            self._picked = (self._picked[0], index)
            self._refresh()

    def chosen_core(self, champion_id: int | None) -> tuple[int, ...] | None:
        """The core path imported for this champion in this session (the in-game panel follows it)."""
        return self._chosen_core.get(champion_id) if champion_id is not None else None

    def on_import_all(self) -> None:
        with self._job_lock:
            pending = self._computing and self._latest is not None and self._latest.my_champion != (
                self._view.build.champion_id if self._view is not None and self._view.build else None)
        if pending:
            return  # a newer champion is still being looked up: never import the previous one's build
        if self._busy or self._view is None or self._view.build is None or self._state is None:
            return
        state, build, page_id = self._state, self._view.build.choose(*self._picked), self._s.rune_page_id
        champion = self._static.champion(build.champion_id)
        key = champion.key if champion else str(build.champion_id)
        name = champion.name if champion else f"#{build.champion_id}"
        self._busy = True
        self._status = "Importing…"
        self._refresh()

        def work() -> None:
            try:
                runes, new_page = import_runes(self._lcu, page_id, build.runes,
                                               valid=getattr(self._static, "rune_page_valid", None))
                spells = import_spells(self._lcu, state.my_spells, build.spells)
                items = import_item_set(self._lcu, state.summoner_id, build, key, name)
            except Exception:  # noqa: BLE001 - whatever the client answered, the button must work again
                log.exception("import failed")
                failed = ImportResult(False, "Import failed, try again")
                self._import_done.emit((failed, page_id, failed, failed, build))
                return
            self._import_done.emit((runes, new_page, spells, items, build))

        self._run(work)

    def _on_import_done(self, payload) -> None:
        runes, new_page, spells, items, build = payload
        self._busy = False
        if items.ok:
            self._chosen_core[build.champion_id] = build.core
        if new_page and new_page != self._s.rune_page_id:
            self._s.rune_page_id = new_page
            self._persist()
        if self._state is None:
            return  # champion select is over: nothing to report in the next lobby
        self._status = " · ".join(dict.fromkeys(r.message for r in (runes, spells, items)))
        self._refresh()


class _NoImages:
    def prefetch(self, urls) -> None:
        pass

    def local(self, url):
        return None
