"""Atomic file writes that are safe when several threads write the same cache file at once."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path


def atomic_write(path: Path, data: bytes) -> None:
    """Write to a unique temp file next to `path`, then swap it in. If another thread wins the race
    and the target is momentarily locked (Windows), the other copy is just as good: keep it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if path.exists() and attempt == 4:
                    return
                time.sleep(0.02)
        if not path.exists():
            raise PermissionError(f"could not write {path}")
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
