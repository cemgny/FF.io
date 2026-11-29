"""Minion dots on the minimap: small filled blue (ally) / red (enemy) circles, ~6 px on a 435 px map."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..minimap.geometry import MinimapGeometry

DOT_AREA = 30.0      # px² of one dot on a 435 px minimap (scaled with the minimap size)
REF_SIZE = 435.0
DOT_MIN, DOT_MAX = 4.0, 9.0   # px size of one dot on a 435 px minimap
ROW_MAX = 60.0               # touching dots in a row merge into one blob up to this long


@dataclass(frozen=True)
class MinionDot:
    xy: tuple[float, float]   # map units
    team: str


def _masks(img: np.ndarray) -> dict[str, np.ndarray]:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    sat = (s > 120) & (v > 140)
    return {
        "blue": (sat & (h >= 92) & (h <= 116)).astype(np.uint8),
        "red": (sat & ((h < 8) | (h > 172))).astype(np.uint8),
    }


def find_minions(img: np.ndarray, geom: MinimapGeometry, ally_team: str,
                 exclude: list[tuple[int, int]] | None = None) -> list[MinionDot]:
    scale = geom.size / REF_SIZE
    big = 10 * scale
    dot_area = DOT_AREA * scale * scale
    enemy_team = "CHAOS" if ally_team == "ORDER" else "ORDER"
    keep_out = [(x, y, geom.icon_radius + 2) for x, y in (exclude or [])]
    out: list[MinionDot] = []
    for colour, mask in _masks(img).items():
        team = ally_team if colour == "blue" else enemy_team
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        comps = [tuple(int(v) for v in stats[i]) for i in range(1, n)]
        # Structure icons (towers, inhibitors) are bigger shapes of the same colour; their small parts
        # (the crown on top of a tower shield, the dot inside an inhibitor ring) must not count as minions.
        structures = [c for c in comps if max(c[2], c[3]) > big and c[4] / float(c[2] * c[3]) < 0.5]
        for x, y, w, h, area in comps:
            short, long_ = min(w, h), max(w, h)
            fill = area / float(w * h)
            if not (DOT_MIN * scale <= short <= DOT_MAX * scale) or fill < 0.55:
                continue  # outlines, digits, crowns, rings
            if long_ <= DOT_MAX * scale and abs(w - h) > max(1.0, scale):
                continue  # a single minion dot is round
            if long_ > ROW_MAX * scale:
                continue
            if _part_of_structure((x, y, w, h), structures, big):
                continue
            count = max(1, round(area / dot_area))  # touching dots in a row merge into one blob
            for k in range(count):
                f = (k + 0.5) / count
                cx = x + (w * f if w >= h else w / 2)
                cy = y + (h * f if h > w else h / 2)
                if any((cx - ex) ** 2 + (cy - ey) ** 2 <= r * r for ex, ey, r in keep_out):
                    continue
                out.append(MinionDot(geom.px_to_map(cx, cy), team))
    return out


def _part_of_structure(box, structures, big: float) -> bool:
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    for sx, sy, sw, sh, _ in structures:
        if sx - 1 <= cx <= sx + sw + 1 and sy - 1 <= cy <= sy + sh + 1:
            return True  # inside a ring / shield
        if sx <= cx <= sx + sw and 0 <= sy - (y + h) <= big * 0.8:
            return True  # sitting right on top of a shield (tower crown)
    return False
