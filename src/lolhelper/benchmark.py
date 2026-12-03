"""A check at 10:00 and 20:00: my CS against a target for my rank, my own average, and my lane opponent.

Two lines in the news feed, once each. Everything comes from the game's own local data (my CS and items, the
opponent's CS and items) plus my rank from the client and my saved games. The rank targets below are round
numbers kept by hand, not measured averages: a yardstick, good to within a few CS.
"""

from __future__ import annotations

from collections.abc import Callable

CHECKS = (600.0, 1200.0)       # game clock, seconds
LATE_S = 45.0                  # joined (or alt-tabbed back) later than this after a check: skip it

TIERS = ("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER")
# CS at 10:00 and at 20:00 by tier, for laners and for junglers (a camp counts as 4).
LANE_CS = {600.0: (48, 52, 57, 62, 66, 70, 74, 78, 80, 82), 1200.0: (100, 108, 118, 128, 137, 145, 153, 162, 166, 170)}
JUNGLE_CS = {600.0: (40, 44, 48, 52, 56, 59, 62, 66, 68, 70), 1200.0: (86, 93, 100, 108, 115, 121, 127, 135, 138, 141)}
DEFAULT_TIER = "GOLD"
ROLE_OF = {"TOP": "TOP", "JUNGLE": "JUNGLE", "MIDDLE": "MID", "BOTTOM": "ADC", "UTILITY": "SUPPORT"}


def target_cs(role: str, tier: str, at: float) -> int | None:
    """The CS to aim for at `at` seconds; None for supports (their CS says nothing)."""
    if role == "SUPPORT" or at not in LANE_CS:
        return None
    table = JUNGLE_CS if role == "JUNGLE" else LANE_CS
    tier = tier.upper() if tier and tier.upper() in TIERS else DEFAULT_TIER
    return table[at][TIERS.index(tier)]


def role_of(player) -> str:
    return "JUNGLE" if player.has_smite else ROLE_OF.get((player.position or "").upper(), "")


def opponent_of(snap, me):
    """The enemy in my role: by the position the game reports, else jungler against jungler."""
    role = role_of(me)
    return next((p for p in snap.players if p.team and p.team != me.team and role and role_of(p) == role), None)


def item_gold(player, static) -> int:
    return sum(static.item_cost(i) for i in player.item_ids)


def lines(snap, at: float, static, tier: str = "", my_average: float | None = None) -> list[tuple[str, str]]:
    """(title, text) rows for the feed at this check."""
    me = snap.active_player
    if me is None:
        return []
    minute = int(at // 60)
    role, opp = role_of(me), opponent_of(snap, me)
    out: list[tuple[str, str]] = []
    target = target_cs(role, tier, at)
    if target is not None:
        known = tier.upper() in TIERS if tier else False
        parts = [f"{me.cs} CS", f"target {target}" + (f" ({tier.title()})" if known else "")]
        if my_average is not None:
            parts.append(f"your average {my_average:.0f}")
        if opp is not None:
            parts.append(f"{opp.champion} {opp.cs}")
        out.append((f"{minute}:00 check · CS", " · ".join(parts)))
    if opp is not None:
        mine, theirs = item_gold(me, static), item_gold(opp, static)
        out.append((f"{minute}:00 check · items", f"{mine:,}g · {opp.champion} {theirs:,}g ({mine - theirs:+,})"))
    return out


class LiveBenchmark:
    def __init__(self, settings, static, show: Callable[[str, str], None],
                 tier: Callable[[], str] = lambda: "", average: Callable[[str, float], float | None] = lambda r, a: None):
        self._s, self._static, self._show = settings, static, show
        self._tier, self._average = tier, average
        self._done: set[float] = set()

    def tick(self, session, now: float, lol_in_front: bool) -> list[tuple[str, str]]:
        snap = session.snapshot if session is not None else None
        clock = session.game_clock(now) if session is not None else None
        if session is None or session.state != "active" or snap is None or clock is None:
            self._done = set()
            return []
        shown: list[tuple[str, str]] = []
        for at in CHECKS:
            if at in self._done or clock < at:
                continue
            self._done.add(at)
            me = snap.active_player
            if clock - at > LATE_S or not self._s.benchmark_enabled or not lol_in_front or me is None:
                continue
            shown = lines(snap, at, self._static, self._tier(), self._average(role_of(me), at))
            for title, text in shown:
                self._show(title, text)
        return shown
