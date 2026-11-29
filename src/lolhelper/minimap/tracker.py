"""Where the enemy jungler was last seen, and how far it could be by now (spec §7.3)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .detect import Sighting
from .geometry import FOUNTAIN, MAP_SIZE

VISIBLE_FOR_S = 0.6      # a sighting this recent still counts as "on the map right now"
JUMP_SLACK = 1500.0      # map units allowed beyond the reach circle (detection noise, flashes)
CONFIRM_WITHIN_S = 1.0   # an impossible jump must be seen again this soon to be believed


@dataclass(frozen=True)
class JunglerView:
    status: str  # "never" | "visible" | "seen" | "unknown" | "dead"
    champion_key: str
    pos: tuple[float, float] | None
    seconds_ago: float
    reach: float


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


class JunglerTracker:
    def __init__(self, speed: float, unknown_fraction: float):
        self._speed = speed
        self._unknown_fraction = unknown_fraction
        self.reset(None, None)

    def reset(self, champion_key: str | None, team: str | None) -> None:
        self._key = champion_key
        self._team = team
        self._pos: tuple[float, float] | None = None
        self._last_time = 0.0
        self._from_sighting = False
        self._dead = False
        self._pending: tuple[tuple[float, float], float] | None = None

    def _reach(self, t: float) -> float:
        return self._speed * max(0.0, t - self._last_time)

    def _accept(self, pos: tuple[float, float], t: float) -> None:
        self._pos, self._last_time, self._from_sighting, self._pending = pos, t, True, None

    def observe(self, game_time: float, sightings: list[Sighting]) -> None:
        if self._key is None or self._dead:
            return
        if self._pending and game_time - self._pending[1] > CONFIRM_WITHIN_S:
            self._pending = None
        hit = next((s for s in sightings if s.champion_key == self._key and s.team == self._team), None)
        if hit is None:
            self._pending = None  # a lone hit needs the very next frame to confirm it
            return
        pos = hit.map_xy
        visible = self._pos is not None and self._from_sighting and game_time - self._last_time <= VISIBLE_FOR_S
        if visible and _dist(pos, self._pos) <= self._reach(game_time) + JUMP_SLACK:
            self._accept(pos, game_time)  # tracking a visible jungler frame by frame
        elif (self._pending and game_time - self._pending[1] <= CONFIRM_WITHIN_S
              and _dist(pos, self._pending[0]) <= JUMP_SLACK):
            self._accept(pos, game_time)  # two consecutive frames agree
        else:
            self._pending = (pos, game_time)

    def set_dead(self, game_time: float, dead: bool) -> None:
        if self._key is None or dead == self._dead:
            return
        self._dead = dead
        self._pending = None
        if not dead and self._team in FOUNTAIN:
            self._pos, self._last_time, self._from_sighting = FOUNTAIN[self._team], game_time, False

    def view(self, game_time: float) -> JunglerView:
        key = self._key or ""
        if self._dead:
            return JunglerView("dead", key, self._pos, 0.0, 0.0)
        if self._key is None or self._pos is None:
            return JunglerView("never", key, None, 0.0, 0.0)
        ago = max(0.0, game_time - self._last_time)
        reach = self._reach(game_time)
        if self._from_sighting and ago <= VISIBLE_FOR_S:
            status = "visible"
        elif math.pi * reach * reach / (MAP_SIZE * MAP_SIZE) > self._unknown_fraction:
            status = "unknown"
        else:
            status = "seen"
        return JunglerView(status, key, self._pos, ago, reach)
