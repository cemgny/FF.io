"""Where the minimap is on screen, and how its pixels map to game units."""

from __future__ import annotations

from dataclasses import dataclass

Rect = tuple[int, int, int, int]  # left, top, right, bottom (screen pixels)

MAP_SIZE = 14870.0
ICON_RADIUS_FRACTION = 19 / 445  # measured: 38 px icons on a 445 px minimap
FOUNTAIN = {"ORDER": (400.0, 420.0), "CHAOS": (14340.0, 14390.0)}
MIN_SIDE_PX = 80
MAX_ASPECT_ERROR = 0.05
BP = 10000


@dataclass(frozen=True)
class MinimapGeometry:
    rect: Rect

    @property
    def size(self) -> int:
        left, top, right, bottom = self.rect
        return min(right - left, bottom - top)

    @property
    def icon_radius(self) -> int:
        return max(6, round(self.size * ICON_RADIUS_FRACTION))

    def px_to_map(self, x: float, y: float) -> tuple[float, float]:
        """Minimap-image pixels (y down, origin top-left) -> game units (y up, origin bottom-left)."""
        scale = MAP_SIZE / self.size
        return (x * scale, (self.size - y) * scale)

    def map_to_px(self, mx: float, my: float) -> tuple[float, float]:
        scale = self.size / MAP_SIZE
        return (mx * scale, self.size - my * scale)

    def units_to_px(self, d: float) -> float:
        return d * self.size / MAP_SIZE


def bp_from_rect(client: Rect, rect: Rect) -> list[int]:
    cl, ct, cr, cb = client
    w, h = cr - cl, cb - ct
    l, t, r, b = rect
    return [round((l - cl) * BP / w), round((t - ct) * BP / h), round((r - cl) * BP / w), round((b - ct) * BP / h)]


def geometry_from_bp(client: Rect, bp: list[int]) -> MinimapGeometry | None:
    if not isinstance(bp, list) or len(bp) != 4 or not all(isinstance(v, int) for v in bp):
        return None
    l, t, r, b = bp
    if not (0 <= l < r <= BP and 0 <= t < b <= BP):
        return None
    cl, ct, cr, cb = client
    w, h = cr - cl, cb - ct
    rect = (cl + round(l * w / BP), ct + round(t * h / BP), cl + round(r * w / BP), ct + round(b * h / BP))
    w_px, h_px = rect[2] - rect[0], rect[3] - rect[1]
    if w_px < MIN_SIDE_PX or h_px < MIN_SIDE_PX:
        return None
    if abs(w_px - h_px) / max(w_px, h_px) > MAX_ASPECT_ERROR:
        return None  # calibrated for another resolution/aspect: the minimap is square, so recalibrate
    return MinimapGeometry(rect)
