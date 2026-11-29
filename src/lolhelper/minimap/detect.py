"""Find champion icons on a minimap image and tell whose they are.

Champion icons are circles with a red (enemy) or blue (ally) ring. We find
circles with Hough, classify the ring hue, then match the inside against the
player's own skin circle icon. Anything ambiguous is dropped (stay silent).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .geometry import MinimapGeometry

MIN_SCORE = 0.85
MIN_SCORE_SINGLE = 0.92  # with one template there is no margin check, so demand more
MIN_MARGIN = 0.05
INNER = 0.80          # fraction of the icon radius used for matching (skips the ring)
TEMPLATE_CROP = 0.10  # cut this much off each side of a CDN circle icon (its own border)
RING_FRACTION = 0.30  # share of saturated ring pixels needed to call a colour
HOUGH_PARAM1 = 120
HOUGH_PARAM2 = 18
MASK_PARAM2 = 14      # Hough accumulator threshold on the ring-colour mask
SEARCH_PX = 2         # template search radius around each Hough centre


@dataclass(frozen=True)
class Candidate:
    x: int
    y: int
    ring: str  # "red" | "blue"


@dataclass(frozen=True)
class Sighting:
    champion_key: str
    team: str
    map_xy: tuple[float, float]
    score: float


def _annulus(radius: int) -> tuple[np.ndarray, np.ndarray]:
    r_out = radius + 1
    ys, xs = np.mgrid[-r_out : r_out + 1, -r_out : r_out + 1]
    d = np.sqrt(xs**2 + ys**2)
    keep = (d >= radius - 3) & (d <= radius + 1)
    return ys[keep], xs[keep]


def _ring_colour(hsv: np.ndarray, x: int, y: int, offsets: tuple[np.ndarray, np.ndarray]) -> str | None:
    dy, dx = offsets
    ys, xs = y + dy, x + dx
    ok = (ys >= 0) & (ys < hsv.shape[0]) & (xs >= 0) & (xs < hsv.shape[1])
    if ok.sum() < len(dy) * 0.6:
        return None
    px = hsv[ys[ok], xs[ok]]
    h, s, v = px[:, 0], px[:, 1], px[:, 2]
    sat = (s > 110) & (v > 110)
    if np.mean(sat & ((h < 10) | (h > 170))) > RING_FRACTION:
        return "red"
    if np.mean(sat & (h > 90) & (h < 125)) > RING_FRACTION:
        return "blue"
    return None


def _hough(gray: np.ndarray, radius: int, param2: int) -> list[tuple[int, int]]:
    circles = cv2.HoughCircles(
        gray, cv2.HOUGH_GRADIENT, dp=1, minDist=radius * 0.8,
        param1=HOUGH_PARAM1, param2=param2, minRadius=radius - 3, maxRadius=radius + 3,
    )
    return [] if circles is None else [(int(round(x)), int(round(y))) for x, y, _ in circles[0]]


def _ring_mask(hsv: np.ndarray) -> np.ndarray:
    """Saturated red or blue pixels: the ring colours, in high contrast for Hough."""
    h, s, v = cv2.split(hsv)
    sat = (s > 110) & (v > 110)
    mask = sat & ((h < 10) | (h > 170) | ((h > 90) & (h < 125)))
    return cv2.GaussianBlur(mask.astype(np.uint8) * 255, (5, 5), 1.5)


def find_candidates(img: np.ndarray, radius: int) -> list[Candidate]:
    """Circles from the grey image (portrait edge) and from the ring-colour mask (ring itself)."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    gray = cv2.medianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 3)
    centres = _hough(gray, radius, HOUGH_PARAM2) + _hough(_ring_mask(hsv), radius, MASK_PARAM2)
    offsets = _annulus(radius)
    out: list[Candidate] = []
    for x, y in centres:
        if any(abs(x - c.x) <= radius * 0.5 and abs(y - c.y) <= radius * 0.5 for c in out):
            continue
        ring = _ring_colour(hsv, x, y, offsets)
        if ring:
            out.append(Candidate(x, y, ring))
    return out


class IconMatcher:
    """templates: champion -> icon, or a list of icons (skin and default); a champion scores its best icon."""

    def __init__(self, templates: dict[str, np.ndarray | list[np.ndarray]], radius: int):
        self._inner = max(4, int(radius * INNER))
        size = 2 * self._inner
        self._mask = np.zeros((size, size), np.uint8)
        cv2.circle(self._mask, (self._inner, self._inner), self._inner - 1, 255, -1)
        self._templates: dict[str, list[np.ndarray]] = {}
        for key, icons in templates.items():
            variants = []
            for icon in (icons if isinstance(icons, (list, tuple)) else [icons]):
                h, w = icon.shape[:2]
                c = icon[int(h * TEMPLATE_CROP) : int(h * (1 - TEMPLATE_CROP)),
                         int(w * TEMPLATE_CROP) : int(w * (1 - TEMPLATE_CROP))]
                variants.append(cv2.resize(np.ascontiguousarray(c[:, :, :3]), (size, size),
                                           interpolation=cv2.INTER_AREA))
            if variants:
                self._templates[key] = variants

    def identify(self, img: np.ndarray, cand: Candidate) -> tuple[str, float] | None:
        hit = self.locate(img, cand)
        return None if hit is None else (hit[0], hit[1])

    def locate(self, img: np.ndarray, cand: Candidate) -> tuple[str, float, int, int] | None:
        """Best (key, score, x, y); Hough centres are often 1 px off, so search +-SEARCH_PX."""
        if not self._templates:
            return None
        n, s = self._inner, SEARCH_PX
        patch = img[cand.y - n - s : cand.y + n + s, cand.x - n - s : cand.x + n + s]
        if patch.shape[:2] != (self._mask.shape[0] + 2 * s, self._mask.shape[1] + 2 * s):
            return None
        scores = []
        for key, variants in self._templates.items():
            best_of_key = None
            for t in variants:   # one score per champion: its best icon (skin or default)
                res = cv2.matchTemplate(patch, t, cv2.TM_CCORR_NORMED, mask=self._mask)
                res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
                _, score, _, (bx, by) = cv2.minMaxLoc(res)
                if best_of_key is None or score > best_of_key[0]:
                    best_of_key = (float(score), key, cand.x + bx - s, cand.y + by - s)
            scores.append(best_of_key)
        scores.sort(reverse=True)
        best, key, x, y = scores[0]
        if best < (MIN_SCORE if len(scores) > 1 else MIN_SCORE_SINGLE):
            return None
        if len(scores) > 1 and best - scores[1][0] < MIN_MARGIN:
            return None
        return key, best, x, y


def detect_frame(
    img: np.ndarray,
    geom: MinimapGeometry,
    enemy_team: str,
    enemy_templates: dict[str, np.ndarray],
    ally_templates: dict[str, np.ndarray],
) -> tuple[list[Sighting], list[Candidate]]:
    """Named sightings (one per team+champion) plus nameless ones for rings that could not be identified
    (e.g. an icon half under another one), and the raw candidates (to keep minion dots out of icons)."""
    radius = geom.icon_radius
    ally_team = "ORDER" if enemy_team == "CHAOS" else "CHAOS"
    matchers = {"red": (IconMatcher(enemy_templates, radius), enemy_team), "blue": (IconMatcher(ally_templates, radius), ally_team)}
    found, unknown = [], []
    candidates = find_candidates(img, radius)
    for cand in candidates:
        matcher, team = matchers[cand.ring]
        hit = matcher.locate(img, cand)
        if hit is not None:
            key, score, x, y = hit
            found.append(Sighting(key, team, geom.px_to_map(x, y), score))
        else:
            unknown.append(Sighting("", team, geom.px_to_map(cand.x, cand.y), 0.0))
    return keep_best(found) + unknown, candidates


def detect(
    img: np.ndarray,
    geom: MinimapGeometry,
    enemy_team: str,
    enemy_templates: dict[str, np.ndarray],
    ally_templates: dict[str, np.ndarray],
) -> list[Sighting]:
    """Named sightings only (one per team+champion)."""
    sightings, _ = detect_frame(img, geom, enemy_team, enemy_templates, ally_templates)
    return [s for s in sightings if s.champion_key]


def keep_best(sightings: list[Sighting]) -> list[Sighting]:
    """One sighting per (team, champion): mirror matches keep both sides."""
    best: dict[tuple[str, str], Sighting] = {}
    for s in sightings:
        k = (s.team, s.champion_key)
        if k not in best or s.score > best[k].score:
            best[k] = s
    return list(best.values())
