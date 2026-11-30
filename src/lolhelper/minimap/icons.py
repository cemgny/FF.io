"""Skin-specific minimap circle icons from CommunityDragon, cached on disk."""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
import requests

from ..fileutil import atomic_write

log = logging.getLogger(__name__)

CDN = "https://raw.communitydragon.org/latest/game/assets/characters/{key}/hud/{name}"
USER_AGENT = "feeder.io"
ICON_TTL_S = 14 * 24 * 3600  # re-check icons now and then (champion visual updates)
MISS_TTL_S = 24 * 3600       # a skin icon missing on patch day may be published a day later
LISTING_FILE = "circle_icons.txt"   # the circle icons the champion's CDN folder has (cached listing)
_CIRCLE_ANY = re.compile(rb'href="([a-z0-9]+_circle(?:_[0-9]+)?\.png)"')
_NUMBERED = re.compile(r"^[a-z0-9]+_circle_([0-9]+)\.png$")
_PLAIN = re.compile(r"^[a-z0-9]+_circle\.png$")


def http_fetch(url: str) -> bytes | None:
    """200 -> content, 404 -> b"" (does not exist), anything else -> None (try again later)."""
    try:
        resp = requests.get(url, timeout=5, headers={"User-Agent": USER_AGENT})
    except requests.RequestException:
        return None
    if resp.status_code == 200:
        return resp.content
    if resp.status_code == 404:
        return b""
    return None


def _decode(data: bytes) -> np.ndarray | None:
    if not data:
        return None
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None or img.ndim != 3 or img.shape[2] < 3:
        return None
    return np.ascontiguousarray(img[:, :, :3])


class IconStore:
    def __init__(self, cache_dir: Path, fetch: Callable[[str], bytes | None] = http_fetch):
        self._dir = Path(cache_dir)
        self._fetch = fetch

    def icon(self, champion_key: str, skin_id: int) -> np.ndarray | None:
        key = champion_key.lower()
        names = dict.fromkeys((f"{key}_circle_{skin_id}.png", f"{key}_circle_0.png", f"{key}_circle.png"))
        for name in names:
            img = self._load(key, name)
            if img is not None:
                return img
        return None

    def icons(self, champion_key: str, skin_id: int) -> list[np.ndarray]:
        """The skin's icon and the default icon; the matcher tries both and keeps the better. (Practice-tool bots
        report a skin id but show the default skin.) A chroma has no icon of its own: the minimap shows its
        skin's, which is the closest icon at or below its id (chromas are numbered right after their skin)."""
        key = champion_key.lower()
        out = []
        if skin_id:
            skin = self._load(key, f"{key}_circle_{skin_id}.png")
            if skin is None:
                skin = self._parent_skin(key, skin_id)
            if skin is not None:
                out.append(skin)
        for name in (f"{key}_circle_0.png", f"{key}_circle.png"):
            base = self._load(key, name)
            if base is not None:
                out.append(base)
                break
        else:
            base = self._listed_default(key)
            if base is not None:
                out.append(base)
        return out

    def _listing(self, key: str) -> list[str] | None:
        """Names of the champion's circle icons, from its CDN folder listing (cached); None on network trouble."""
        note = self._dir / key / LISTING_FILE
        if note.exists() and _age(note) < ICON_TTL_S:
            return note.read_text(encoding="utf-8").split()
        page = self._fetch(CDN.format(key=key, name=""))
        if page is None:
            return None
        names = sorted({n.decode() for n in _CIRCLE_ANY.findall(page or b"")})
        note.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(note, "\n".join(names).encode())
        return names

    def _parent_skin(self, key: str, skin_id: int) -> np.ndarray | None:
        numbered = [(int(m.group(1)), n) for n in self._listing(key) or () if (m := _NUMBERED.match(n))]
        below = [(num, n) for num, n in numbered if 0 < num <= skin_id]
        return self._load(key, max(below)[1]) if below else None

    def _listed_default(self, key: str) -> np.ndarray | None:
        """Some default icons go by the champion's internal name (Blitzcrank: steamgolem_circle.png)."""
        name = next((n for n in self._listing(key) or () if _PLAIN.match(n)), None)
        return self._load(key, name) if name else None

    def _load(self, key: str, name: str) -> np.ndarray | None:
        path = self._dir / key / name
        miss = path.with_name(name + ".miss")
        cached = _decode(path.read_bytes()) if path.exists() else None
        if cached is not None and _age(path) < ICON_TTL_S:
            return cached
        if cached is None and miss.exists() and _age(miss) < MISS_TTL_S:
            return None
        data = self._fetch(CDN.format(key=key, name=name))
        if data is None:  # network trouble: not cached, retried next time; a stale icon still works
            return cached
        path.parent.mkdir(parents=True, exist_ok=True)
        if data == b"":
            if cached is None:
                miss.touch()
            return cached
        img = _decode(data)
        if img is None:
            log.warning("icon %s is not a valid image", name)
            return cached
        atomic_write(path, data)
        miss.unlink(missing_ok=True)
        return img


def _age(path: Path) -> float:
    return time.time() - path.stat().st_mtime
