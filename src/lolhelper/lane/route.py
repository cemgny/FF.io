"""The jungler's first clear as numbered stops on the minimap: 1, 2, 3 ... from the first buff to the scuttle.

A plan drawn before the camps spawn: a full clear from the blue buff or from the red buff, whichever the player
picked. Nothing is read from the game for it beyond "I have Smite" and the clock. Which camps are done comes from
the minimap picture alone: the player's own icon stayed on a camp for a few seconds and then walked away. Done
camps drop out and the rest are numbered again, so 1 is always where to go next; taken out of order works too.
The fastest clear differs by champion and patch; this is the standard order, not a champion's own.
Pure functions; nothing here draws.
"""

from __future__ import annotations

from dataclasses import dataclass

ROUTE_UNTIL_S = 270.0      # 4:30: the first clear and its scuttle are over by now, tracked or not
CAMPS_SPAWN_S = 90.0       # 1:30; standing at a buff before that is waiting, not clearing
SCUTTLE_SPAWN_S = 210.0    # 3:30
CAMP_RADIUS = 750.0        # this close to a camp's spot counts as being at it
DWELL_S = 4.0              # at a camp at least this long, then gone: it is taken
LOST_S = 6.0               # my icon unseen this long while at a camp: no longer counted as there

# Camp positions in map units (blue base bottom left). To be checked against the real minimap once in a game.
CAMPS: dict[str, dict[str, tuple[float, float]]] = {
    "ORDER": {"blue": (3821, 8101), "gromp": (2288, 8448), "wolves": (3783, 6495),
              "raptors": (6943, 5422), "red": (7813, 4051), "krugs": (8370, 2718)},
    "CHAOS": {"blue": (11035, 6909), "gromp": (12703, 6444), "wolves": (11008, 8387),
              "raptors": (7986, 9471), "red": (7139, 10779), "krugs": (6317, 12146)},
}
SCUTTLES = {"top": (4400, 9600), "bot": (10500, 5170)}
ORDERS = {
    "blue": ("blue", "gromp", "wolves", "raptors", "red", "krugs"),
    "red": ("red", "krugs", "raptors", "wolves", "blue", "gromp"),
}
LABELS = {"blue": "Blue", "gromp": "Gromp", "wolves": "Wolves", "raptors": "Raptors", "red": "Red",
          "krugs": "Krugs", "scuttle": "Scuttle"}


@dataclass(frozen=True)
class Stop:
    number: int
    camp: str                       # blue, gromp, wolves, raptors, red, krugs, scuttle
    xy: tuple[float, float]

    @property
    def label(self) -> str:
        return LABELS.get(self.camp, self.camp.title())


def route(team: str, start: str = "blue") -> tuple[Stop, ...]:
    """The full clear for `team` ("ORDER" / "CHAOS") from the `start` buff, ending at the nearer scuttle."""
    camps = CAMPS.get(team)
    if camps is None:
        return ()
    order = ORDERS.get(start, ORDERS["blue"])
    stops = [Stop(i + 1, camp, camps[camp]) for i, camp in enumerate(order)]
    lx, ly = stops[-1].xy
    crab = min(SCUTTLES.values(), key=lambda p: (p[0] - lx) ** 2 + (p[1] - ly) ** 2)
    return (*stops, Stop(len(stops) + 1, "scuttle", crab))


def remaining(stops, done) -> tuple[Stop, ...]:
    """The stops still to do, numbered again from 1 (the next one)."""
    left = [s for s in stops if s.camp not in done]
    return tuple(Stop(i + 1, s.camp, s.xy) for i, s in enumerate(left))


def route_for(snap, settings, done=frozenset()) -> tuple[Stop, ...]:
    """The stops to draw right now: only for the jungler, only during the first clear, only when switched on."""
    if snap is None or not getattr(settings, "jungle_route_enabled", False):
        return ()
    me = snap.active_player
    if me is None or not me.has_smite or snap.game_time >= ROUTE_UNTIL_S:
        return ()
    return remaining(route(me.team, getattr(settings, "jungle_route_start", "blue")), done)


class RouteTracker:
    """Which camps of the route are taken, from where my own icon was on the minimap."""

    def __init__(self):
        self.done: frozenset[str] = frozenset()
        self._at: str | None = None         # the camp I am standing at
        self._since = 0.0                   # game clock when I got there (never before it spawned)
        self._seen = 0.0                    # last time my icon was seen there

    def reset(self) -> None:
        self.done, self._at = frozenset(), None

    def _leave(self, clock: float) -> None:
        if self._at is not None and self._seen - self._since >= DWELL_S:
            self.done = self.done | {self._at}
        self._at = None

    def observe(self, clock: float, xy: tuple[float, float] | None, stops) -> None:
        """`xy`: where my icon is on the map right now (None: not seen this frame); `stops`: the full route."""
        if clock >= ROUTE_UNTIL_S:
            return
        if xy is None:
            if self._at is not None and clock - self._seen > LOST_S:
                self._leave(clock)
            return
        here = next((s for s in stops if s.camp not in self.done
                     and (s.xy[0] - xy[0]) ** 2 + (s.xy[1] - xy[1]) ** 2 <= CAMP_RADIUS ** 2), None)
        camp = here.camp if here else None
        if camp != self._at:
            self._leave(clock)
            self._at = camp
            self._since = clock
        if camp is not None:
            spawn = SCUTTLE_SPAWN_S if camp == "scuttle" else CAMPS_SPAWN_S
            self._since = max(self._since, spawn)
            self._seen = clock
