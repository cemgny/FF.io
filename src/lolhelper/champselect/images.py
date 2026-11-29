"""Icon images (champions, items, spells, runes, abilities) downloaded once and kept on disk.

Network access happens only in fetch()/prefetch(), which the controller runs off the GUI thread;
the panel only ever calls local().
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable, Iterable
from pathlib import Path

from PySide6.QtGui import QImage

from .ddragon import http_get


class ImageStore:
    def __init__(self, cache_dir: Path, fetch: Callable[[str], bytes | None] = http_get):
        self._dir = Path(cache_dir)
        self._fetch = fetch

    def _path(self, url: str) -> Path:
        suffix = Path(url.split("?")[0]).suffix or ".png"
        return self._dir / (hashlib.sha1(url.encode()).hexdigest()[:20] + suffix)

    def local(self, url: str | None) -> Path | None:
        if not url:
            return None
        p = self._path(url)
        return p if p.exists() else None

    def fetch(self, url: str | None) -> Path | None:
        if not url:
            return None
        p = self._path(url)
        if p.exists():
            return p
        data = self._fetch(url)
        if not data or QImage.fromData(data).isNull():
            return None
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)
        return p

    def prefetch(self, urls: Iterable[str | None]) -> None:
        for url in dict.fromkeys(u for u in urls if u):
            self.fetch(url)
