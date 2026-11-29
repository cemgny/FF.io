"""Summoner's Rift lanes as polylines in map units (ORDER base bottom-left), and where a point sits on them."""

from __future__ import annotations

import math

LANES: dict[str, list[tuple[float, float]]] = {
    "TOP": [(1100.0, 2600.0), (1100.0, 13700.0), (12200.0, 13700.0)],
    "MID": [(2300.0, 2300.0), (12500.0, 12500.0)],
    "BOT": [(2600.0, 1100.0), (13700.0, 1100.0), (13700.0, 12200.0)],
}
MAX_LANE_DIST = 1500.0  # lanes are wide, widest at the inner corners of the side lanes


def _project(poly: list[tuple[float, float]], p: tuple[float, float]) -> tuple[float, float]:
    """(distance along the polyline to the closest point, distance from p to it)."""
    best = (0.0, math.inf)
    walked = 0.0
    for (ax, ay), (bx, by) in zip(poly, poly[1:]):
        dx, dy = bx - ax, by - ay
        seg = math.hypot(dx, dy)
        t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (seg * seg))) if seg else 0.0
        cx, cy = ax + t * dx, ay + t * dy
        d = math.hypot(p[0] - cx, p[1] - cy)
        if d < best[1]:
            best = (walked + t * seg, d)
        walked += seg
    return best


def _length(poly) -> float:
    return sum(math.hypot(bx - ax, by - ay) for (ax, ay), (bx, by) in zip(poly, poly[1:]))


def lane_progress(lane: str, xy: tuple[float, float], team: str) -> tuple[float, float] | None:
    """0 = the player's own end of the lane, 1 = the enemy end; None if xy is not in that lane."""
    poly = LANES.get(lane)
    if poly is None:
        return None
    along, dist = _project(poly, xy)
    if dist > MAX_LANE_DIST:
        return None
    progress = along / _length(poly)
    return (progress if team == "ORDER" else 1.0 - progress), dist


def lane_of(xy: tuple[float, float]) -> str | None:
    best = None
    for lane, poly in LANES.items():
        _, d = _project(poly, xy)
        if d <= MAX_LANE_DIST and (best is None or d < best[1]):
            best = (lane, d)
    return best[0] if best else None
