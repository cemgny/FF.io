"""Feeder.io-Setup.exe: one file that installs or updates the app.

Standard library only (this module is frozen on its own, without Qt). The app's files travel inside the setup as
payload.zip; they are unpacked into the install folder, a Start Menu shortcut is made and the app is started.
An update keeps everything a run created (settings.json, cache, reports, history, logs).

    Feeder.io-Setup.exe                      ask, install to %LOCALAPPDATA%\\Programs\\Feeder.io, start the app
    Feeder.io-Setup.exe --update --wait-pid N --dir PATH     what the app runs to update itself: no questions
"""

from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

APP = "Feeder.io"
EXE = "Feeder.io.exe"
KEEP = ("settings.json", "cache", "reports", "history", "feeder.log", "feeder-diagnose.log")   # the user's own
WAIT_S = 30.0


def default_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / APP


def payload_path() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "payload.zip"


def message(text: str, ask: bool = False, error: bool = False) -> bool:
    """A plain Windows message box; True for OK."""
    flags = (0x1 if ask else 0x0) | (0x10 if error else 0x40)
    return ctypes.windll.user32.MessageBoxW(None, text, f"{APP} Setup", flags) == 1


def wait_for_exit(pid: int, timeout_s: float = WAIT_S) -> bool:
    """Wait until process `pid` is gone (the running app, before its files are replaced)."""
    if pid <= 0 or os.name != "nt":
        return True
    handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
    if not handle:
        return True                                                       # already gone
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(handle, int(timeout_s * 1000)) == 0
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def install(payload: Path, target: Path, retries: int = 20, pause_s: float = 0.5) -> None:
    """Unpack `payload` into `target`. The old program files go first (no stale modules); KEEP stays."""
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(payload) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        top = {n.split("/", 1)[0] for n in names}
        strip = len(top) == 1 and all("/" in n for n in names)            # the zip holds one folder: Feeder.io/
        for attempt in range(retries):                                     # the old exe may still be closing
            try:
                for old in target.iterdir():
                    if old.name in KEEP:
                        continue
                    shutil.rmtree(old) if old.is_dir() else old.unlink()
                break
            except OSError:
                if attempt == retries - 1:
                    raise
                time.sleep(pause_s)
        root = target.resolve()
        for name in names:
            rel = name.split("/", 1)[1] if strip else name
            if not rel or rel.split("/", 1)[0] in KEEP:
                continue
            dest = (target / rel).resolve()
            if root not in dest.parents:
                raise ValueError(f"unsafe path in the package: {name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)


def make_shortcut(target: Path) -> None:
    """Start Menu entry (no admin rights needed). Failing to make one is not worth failing the install."""
    programs = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    if not programs.exists():
        return
    link, exe = programs / f"{APP}.lnk", target / EXE
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:FEEDER_LINK); "
              "$s.TargetPath = $env:FEEDER_EXE; $s.WorkingDirectory = $env:FEEDER_DIR; $s.Save()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=20, check=False,
                       env={**os.environ, "FEEDER_LINK": str(link), "FEEDER_EXE": str(exe), "FEEDER_DIR": str(target)},
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=f"{APP}-Setup")
    parser.add_argument("--dir", type=Path, default=None)
    parser.add_argument("--update", action="store_true", help="no questions (the app updating itself)")
    parser.add_argument("--wait-pid", type=int, default=0)
    parser.add_argument("--no-launch", action="store_true")
    parser.add_argument("--no-shortcut", action="store_true")
    args = parser.parse_args(argv)
    target = args.dir or default_dir()
    quiet = args.update
    if not quiet and not message(f"Install {APP} to\n{target} ?\n\nYour settings are kept when you update.", ask=True):
        return 1
    try:
        if not wait_for_exit(args.wait_pid):
            raise OSError(f"{APP} is still running. Close it from the tray icon and run the setup again.")
        install(payload_path(), target)
    except Exception as exc:  # noqa: BLE001 - whatever went wrong, say it: there is no console
        message(f"Setup could not finish:\n{exc}", error=True)
        return 2
    if not args.no_shortcut:
        make_shortcut(target)
    if not args.no_launch:
        subprocess.Popen([str(target / EXE)], cwd=str(target), close_fds=True)
    elif not quiet:
        message(f"{APP} is installed in\n{target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
