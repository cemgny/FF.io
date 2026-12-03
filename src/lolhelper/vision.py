"""Vision reminders in the corner feed: a control ward before an objective spawns, and one to buy when you die
without any. Read from the objective timers and the player's own inventory; no ward on the map is tracked."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from .calls import NAMES
from .objectives import objective_tiles

CONTROL_WARD = 2055
PREP_S = 75.0             # this long before a spawn
PREP_MIN_S = 40.0         # too late to set anything up after this
BUY_FROM_S = 300.0        # no "buy a control ward" before 5:00


class VisionReminders:
    def __init__(self, settings, show: Callable[[str, str], None]):
        self._s, self._show = settings, show
        self._done: set[tuple[str, int]] = set()
        self._was_dead = False

    def tick(self, session, now: float, lol_in_front: bool) -> str | None:
        snap = session.snapshot if session is not None else None
        me = snap.active_player if snap is not None else None
        clock = session.game_clock(now) if session is not None else None
        if session is None or session.state != "active" or me is None or clock is None:
            self._done, self._was_dead = set(), False
            return None
        died, self._was_dead = me.is_dead and not self._was_dead, me.is_dead
        if not self._s.vision_reminders_enabled or not lol_in_front:
            return None
        has_ward = CONTROL_WARD in me.item_ids
        if died and not has_ward and clock >= BUY_FROM_S:
            self._show("No control ward", "Buy one before you leave base (75g)")
            return "buy"
        for st in objective_tiles(replace(snap, game_time=clock), self._s):
            if st.status != "cooldown" or not PREP_MIN_S <= st.remaining <= PREP_S:
                continue
            key = (st.kind, int((clock + st.remaining) / 30))      # one reminder per spawn
            if key in self._done:
                continue
            self._done.add(key)
            m, s = divmod(int(st.remaining), 60)
            title = f"{NAMES.get(st.kind, st.kind.upper()).title()} in {m}:{s:02d}"
            self._show(title, "Place your control ward at the pit" if has_ward
                       else "No control ward: buy one and sweep the pit")
            return st.kind
        return None
