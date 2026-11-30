"""Champion facts the report needs: names, classes and icons (Data Dragon), role averages and matchups (op.gg)."""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)
MAP_URL = "https://ddragon.leagueoflegends.com/cdn/{version}/img/map/map11.png"


class ChampionInfo:
    """Background threads only: the op.gg lookups may download."""

    def __init__(self, static, stats=None):
        self._static, self._stats = static, stats
        self.map_url = MAP_URL.format(version=static.version) if getattr(static, "version", "") else ""

    def name(self, cid: int) -> str:
        return self._static.champion_name(cid)

    def tags(self, cid: int) -> tuple[str, ...]:
        return tuple(self._static.champion_profile(cid)[2])

    def icon_url(self, cid: int) -> str | None:
        return self._static.champion_icon_url(cid)

    def avg_kda(self, cid: int, role: str) -> float | None:
        return self._ask("avg_kda", cid, role)

    def matchup(self, cid: int, role: str, opponent: int) -> float | None:
        return self._ask("matchup_win_rate", cid, role, opponent)

    def _ask(self, what: str, *args) -> float | None:
        if self._stats is None:
            return None
        try:
            return getattr(self._stats, what)(*args)
        except Exception:  # noqa: BLE001 - no op.gg data: the notes stay generic
            log.warning("op.gg %s failed for %s", what, args)
            return None
