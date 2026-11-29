"""Sources of raw Live Client Data API responses: the live game, or a recording."""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Protocol

import requests
from urllib3.exceptions import InsecureRequestWarning

LIVE_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"


class SnapshotSource(Protocol):
    def fetch(self) -> dict | None: ...


class LiveClientSource:
    """Reads the local game API. Riot serves it with a self-signed certificate on 127.0.0.1."""

    def __init__(self, session: requests.Session | None = None, url: str = LIVE_URL, timeout: float = 0.5):
        self._session = session or requests.Session()
        self._url = url
        self._timeout = timeout

    def fetch(self) -> dict | None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", InsecureRequestWarning)
                resp = self._session.get(self._url, verify=False, timeout=self._timeout)
        except requests.RequestException:
            return None
        if resp.status_code != 200:
            return None
        try:
            data = resp.json()
        except ValueError:
            return None
        return data if isinstance(data, dict) else None


class Recorder:
    """Appends one JSONL line per poll: {"t": seconds_since_start, "data": response-or-null}."""

    def __init__(self, path: Path):
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, data: dict | None, t: float) -> None:
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": t, "data": data}, ensure_ascii=False) + "\n")


class ReplaySource:
    """Plays a recording back, one line per fetch(); None after the end."""

    def __init__(self, path: Path):
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        self._items = [json.loads(line).get("data") for line in lines if line.strip()]
        self._pos = 0

    def fetch(self) -> dict | None:
        if self._pos >= len(self._items):
            return None
        item = self._items[self._pos]
        self._pos += 1
        return item
