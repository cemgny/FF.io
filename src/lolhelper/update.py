"""New versions: look at the GitHub repository named in settings.json ("update_repo": "owner/name"), and install
its newest release's Feeder.io-…-Setup.exe when the user says so. Nothing is checked while that setting is empty.

The setup is run only after its SHA-256 matches the one GitHub publishes for the file.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests
from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)
API = "https://api.github.com/repos/{repo}/releases/latest"
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SETUP_SUFFIX = "-Setup.exe"
ALLOWED_HOSTS = ("https://github.com/", "https://objects.githubusercontent.com/",
                 "https://release-assets.githubusercontent.com/")
HEADERS = {"User-Agent": "feeder.io", "Accept": "application/vnd.github+json"}


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    sha256: str | None
    size: int


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text.split("-")[0].split("+")[0]))


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    return bool(a) and a > b


def parse_release(body: object) -> Release | None:
    """The setup file of a GitHub "latest release" answer (None: no usable release)."""
    if not isinstance(body, dict) or body.get("draft") or body.get("prerelease"):
        return None
    version = str(body.get("tag_name") or "").lstrip("vV")
    for asset in body.get("assets") or []:
        if not isinstance(asset, dict) or not str(asset.get("name", "")).endswith(SETUP_SUFFIX):
            continue
        url = str(asset.get("browser_download_url") or "")
        digest = str(asset.get("digest") or "")
        if version and url.startswith(ALLOWED_HOSTS[0]):
            return Release(version, url, digest[7:].lower() if digest.startswith("sha256:") else None,
                           int(asset.get("size") or 0))
    return None


def http_json(url: str) -> object | None:
    try:
        resp = requests.get(url, timeout=10, headers=HEADERS)
        return resp.json() if resp.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def http_download(url: str, dest: Path) -> bool:
    try:
        with requests.get(url, timeout=30, headers={"User-Agent": HEADERS["User-Agent"]}, stream=True) as resp:
            if resp.status_code != 200 or not resp.url.startswith(ALLOWED_HOSTS):
                return False
            with open(dest, "wb") as out:
                for chunk in resp.iter_content(1 << 20):
                    out.write(chunk)
        return True
    except (requests.RequestException, OSError):
        return False


def latest_release(repo: str, get: Callable[[str], object | None] = http_json) -> Release | None:
    if not REPO.match(repo or ""):
        return None
    return parse_release(get(API.format(repo=repo)))


def fetch_setup(release: Release, folder: Path, download: Callable[[str, Path], bool] = http_download) -> Path | None:
    """Download the setup into `folder`; None unless it arrived whole and its SHA-256 is the published one."""
    if not release.sha256:
        log.warning("update %s has no published SHA-256: not installing it", release.version)
        return None
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"Feeder.io-{release.version}{SETUP_SUFFIX}"
    if not download(release.url, dest):
        dest.unlink(missing_ok=True)
        return None
    digest = hashlib.sha256()
    with open(dest, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != release.sha256:
        log.warning("update %s: checksum mismatch, file dropped", release.version)
        dest.unlink(missing_ok=True)
        return None
    return dest


def run_setup(setup: Path, app_dir: Path, pid: int) -> None:
    """Start the setup detached; it waits for this process to end, replaces the files and starts the app again."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(setup), "--update", "--wait-pid", str(pid), "--dir", str(app_dir)],
                     close_fds=True, creationflags=flags)


def _start_thread(fn) -> None:
    threading.Thread(target=fn, name="update", daemon=True).start()


class Updater(QObject):
    checked = Signal(object, bool)     # (Release or None, asked by the user)
    fetched = Signal(object)           # the setup's path, or None when the download failed

    def __init__(self, settings, current: str, temp_dir: Path, run_async=_start_thread,
                 get=http_json, download=http_download):
        super().__init__()
        self._s, self._current, self._temp = settings, current, Path(temp_dir)
        self._run, self._get, self._download = run_async, get, download
        self.release: Release | None = None

    @property
    def configured(self) -> bool:
        return bool(REPO.match(self._s.update_repo or ""))

    def check(self, asked: bool = False) -> None:
        def work() -> None:
            found = latest_release(self._s.update_repo, self._get)
            newer = found if found is not None and is_newer(found.version, self._current) else None
            self.release = newer
            self.checked.emit(newer, asked)

        self._run(work)

    def fetch(self) -> None:
        release = self.release
        if release is None:
            return
        self._run(lambda: self.fetched.emit(fetch_setup(release, self._temp, self._download)))


def temp_dir() -> Path:
    return Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "Feeder.io-update"


__all__ = ["Release", "Updater", "fetch_setup", "is_newer", "latest_release", "parse_release", "parse_version",
           "run_setup", "temp_dir", "json"]
