"""League Client local API (LCU): lockfile discovery, authenticated requests, champion-select polling.

This talks to the League *client* (lobby/champion select) on 127.0.0.1, never to the game.
"""

from __future__ import annotations

import logging
import threading
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests
from PySide6.QtCore import QThread, Signal
from urllib3.exceptions import InsecureRequestWarning

log = logging.getLogger(__name__)

PHASE_PATH = "/lol-gameflow/v1/gameflow-phase"
SESSION_PATH = "/lol-champ-select/v1/session"
GAMEFLOW_SESSION_PATH = "/lol-gameflow/v1/session"
CLIENT_EXE = "leagueclientux.exe"
DEFAULT_DIRS = [Path(f"{d}:/Riot Games/League of Legends") for d in "CDEF"]
PHASE_POLL_S = 2.0
SESSION_POLL_S = 0.7


@dataclass(frozen=True)
class Lockfile:
    port: int
    password: str
    protocol: str


def parse_lockfile(text: str) -> Lockfile | None:
    parts = text.strip().split(":")
    if len(parts) != 5 or not parts[2].isdigit():
        return None
    return Lockfile(port=int(parts[2]), password=parts[3], protocol=parts[4])


def find_lockfile(league_dir: str = "") -> Path | None:
    """Configured folder, then the usual install folders; only then look for the running client process."""
    for d in ([Path(league_dir)] if league_dir else []) + DEFAULT_DIRS:
        lf = d / "lockfile"
        if lf.exists():
            return lf
    try:
        import psutil

        for proc in psutil.process_iter(["name"]):
            if (proc.info.get("name") or "").lower() == CLIENT_EXE:
                try:
                    lf = Path(proc.exe()).parent / "lockfile"
                except (psutil.Error, OSError):
                    return None
                return lf if lf.exists() else None
    except ImportError:
        pass
    return None


class LcuClient:
    def __init__(self, locate: Callable[[], Path | None] = find_lockfile,
                 session_factory: Callable[[], requests.Session] = requests.Session):
        self._locate = locate
        self._session = session_factory()
        self._lock: Lockfile | None = None
        self._mutex = threading.Lock()  # the poll thread and import threads share one HTTP session

    def _load_lockfile(self) -> Lockfile | None:
        path = self._locate()
        if path is None:
            return None
        try:
            return parse_lockfile(Path(path).read_text(encoding="utf-8"))
        except OSError:
            return None

    def _send(self, method: str, path: str, body: object) -> tuple[int, object | None] | None:
        lf = self._lock
        if lf is None:
            return None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", InsecureRequestWarning)
                resp = self._session.request(
                    method, f"{lf.protocol}://127.0.0.1:{lf.port}{path}",
                    auth=("riot", lf.password), verify=False, timeout=2, json=body,
                )
        except requests.RequestException:
            return None
        if resp.status_code == 401:
            return None
        try:
            data = resp.json() if resp.content else None
        except ValueError:
            data = None
        return resp.status_code, data

    def request(self, method: str, path: str, json: object = None) -> tuple[int, object | None]:
        with self._mutex:
            return self._request(method, path, json)

    def _request(self, method: str, path: str, json: object = None) -> tuple[int, object | None]:
        if self._lock is None:
            self._lock = self._load_lockfile()
        result = self._send(method, path, json)
        if result is None:  # client restarted (new port/password) or gone: read the lockfile again once
            self._lock = self._load_lockfile()
            result = self._send(method, path, json)
        return result if result is not None else (0, None)

    def get(self, path: str):
        return self.request("GET", path)

    def put(self, path: str, json: object):
        return self.request("PUT", path, json)

    def post(self, path: str, json: object):
        return self.request("POST", path, json)

    def patch(self, path: str, json: object):
        return self.request("PATCH", path, json)

    def delete(self, path: str):
        return self.request("DELETE", path)


class LcuWorker(QThread):
    changed = Signal(str, object)

    def __init__(self, client):
        super().__init__()
        self._client = client
        self._stop = threading.Event()
        self._last: tuple[str, object] | None = None
        self.phase = "None"
        self._map_id: int | None = None

    def step(self) -> None:
        status, phase = self._client.get(PHASE_PATH)
        phase = phase if status == 200 and isinstance(phase, str) else "None"
        session = None
        if phase != "ChampSelect":
            self._map_id = None
        else:
            if self._map_id is None:  # which map this lobby is for (11 = Summoner's Rift); once per lobby
                g_status, flow = self._client.get(GAMEFLOW_SESSION_PATH)
                try:
                    self._map_id = int(flow["gameData"]["queue"]["mapId"]) if g_status == 200 else None
                except (KeyError, TypeError, ValueError):
                    self._map_id = None
            s_status, body = self._client.get(SESSION_PATH)
            session = dict(body) if s_status == 200 and isinstance(body, dict) else None
            if session is not None and self._map_id is not None:
                session["_mapId"] = self._map_id
        self.phase = phase
        if (phase, session) != self._last:
            self._last = (phase, session)
            self.changed.emit(phase, session)

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                self.step()
            except Exception:  # noqa: BLE001 - the client can answer anything mid-update
                log.exception("LCU poll failed")
            self._stop.wait(SESSION_POLL_S if self.phase == "ChampSelect" else PHASE_POLL_S)
