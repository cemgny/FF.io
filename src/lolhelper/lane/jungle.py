"""Calls for the jungler: where the enemy jungler was just seen, and which part of their jungle that leaves open.

Everything here follows from what the minimap showed (the jungler tracker) and the game's own player list: the
enemy jungler ganking top cannot be at their bot-side camps for a while, so those are the ones to take. Camp
timers are not known (nothing reads the game), so a call says where it is safe to go, not what is still alive.
Pure functions; nothing here draws.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..minimap.geometry import MAP_SIZE
from .geometry import lane_of

CALLS_FROM_S = 100.0       # camps spawn at 1:30; before that there is nothing to take
FRESH_S = 15.0             # a sighting this recent pins the jungler to that side of the map
MIN_DEAD_S = 12.0          # a shorter death timer is not worth walking into their jungle for
SIDE_BAND = 1300.0         # this close to the mid lane counts as "mid": both sides are within reach
RIVER_BAND = 1200.0        # this close to the river belongs to neither team's jungle

# Which camps sit on which side of each team's jungle (top side = toward the top lane).
CAMPS = {
    ("ORDER", "TOP"): "blue, gromp, wolves",
    ("ORDER", "BOT"): "red, krugs, raptors",
    ("CHAOS", "TOP"): "red, krugs, raptors",
    ("CHAOS", "BOT"): "blue, gromp, wolves",
}
OTHER = {"TOP": "BOT", "BOT": "TOP"}


@dataclass(frozen=True)
class JungleView:
    """One call on the HUD: the headline, its tone ("go", "danger" or "info") and a line of detail under it."""
    headline: str
    tone: str
    detail: str = ""


def map_side(xy: tuple[float, float]) -> str:
    """"TOP" / "BOT" of the mid lane, or "MID" on it (ORDER's base is bottom-left, the top lane runs up the left)."""
    d = xy[1] - xy[0]
    return "TOP" if d > SIDE_BAND else "BOT" if d < -SIDE_BAND else "MID"


def map_half(xy: tuple[float, float]) -> str | None:
    """Whose half of the map: "ORDER", "CHAOS", or None in the river between them."""
    d = xy[0] + xy[1] - MAP_SIZE
    return "ORDER" if d < -RIVER_BAND else "CHAOS" if d > RIVER_BAND else None


def _ago(seconds: float) -> str:
    return f"{int(seconds)}s ago"


def jungle_call(jv, my_team: str, game_time: float, respawn_s: float = 0.0) -> JungleView | None:
    """The call for this moment, or None when there is nothing useful to say.

    `jv` is the tracker's view of the enemy jungler (status, last position, seconds since); `respawn_s` their
    death timer from the game's player list."""
    if jv is None or game_time < CALLS_FROM_S or my_team not in ("ORDER", "CHAOS"):
        return None
    their_team = "CHAOS" if my_team == "ORDER" else "ORDER"
    status = getattr(jv, "status", "never")
    if status == "dead":
        if respawn_s >= MIN_DEAD_S:
            return JungleView(f"INVADE · JUNGLER DEAD {int(respawn_s)}s", "go", "their whole jungle is open")
        return None
    if status == "never" or jv.pos is None:
        return None
    if status == "unknown":
        return JungleView("JUNGLER NOT SEEN", "info", "invade only with vision")
    ago = jv.seconds_ago
    lane = lane_of(jv.pos)
    side = lane if lane in ("TOP", "BOT") else map_side(jv.pos)
    where = "mid" if side == "MID" else f"{side.lower()} side"
    if ago > FRESH_S:
        return JungleView(f"JUNGLER LAST SEEN {where.upper()}", "info", f"{_ago(ago)} · position uncertain")
    if side == "MID":
        doing = "ganking mid" if lane == "MID" else "in the middle"
        return JungleView("JUNGLER MID", "info", f"{doing} {_ago(ago)} · both sides within reach")
    open_side = OTHER[side]
    camps = CAMPS[(their_team, open_side)]
    if lane is None and map_half(jv.pos) == my_team:   # in our jungle, not on a lane
        return JungleView(f"JUNGLER IN YOUR {side} JUNGLE", "danger",
                          f"seen {_ago(ago)} · defend, or trade their {open_side.lower()} side")
    doing = f"ganking {lane.lower()}" if lane else f"{side.lower()} side"
    return JungleView(f"INVADE THEIR {open_side} SIDE", "go", f"jungler {doing} {_ago(ago)} · {camps}")
