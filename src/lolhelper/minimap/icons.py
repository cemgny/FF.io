"""Skin-specific minimap circle icons from CommunityDragon, cached on disk."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
import requests

log = logging.getLogger(__name__)

CDN = "https://raw.communitydragon.org/latest/game/assets/characters/{key}/hud/{name}"
USER_AGENT = "lolhelper"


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
        for name in (f"{key}_circle_{skin_id}.png", f"{key}_circle_0.png", f"{key}_circle.png"):
            img = self._load(key, name)
            if img is not None:
                return img
        return None

    def _load(self, key: str, name: str) -> np.ndarray | None:
        path = self._dir / key / name
        miss = path.with_name(name + ".miss")
        if path.exists():
            img = _decode(path.read_bytes())
            if img is not None:
                return img
        if miss.exists():
            return None
        data = self._fetch(CDN.format(key=key, name=name))
        if data is None:  # network trouble: not cached, retried next time
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        if data == b"":
            miss.touch()
            return None
        img = _decode(data)
        if img is None:
            log.warning("icon %s is not a valid image", name)
            return None
        path.write_bytes(data)
        return img
