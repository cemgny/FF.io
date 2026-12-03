"""Build the shareable Windows app: dist/Feeder.io-<version>.zip (staged in build/stage/Feeder.io).

Run from the repository root with the project venv (PyInstaller is in the "build" extra):

    .venv\\Scripts\\python tools\\build_exe.py

The zip never contains settings.json, cache/ or feeder.log: every friend starts clean. The app is staged
under build/, so a copy someone is running from dist/ (or anywhere) is never touched.
"""

from __future__ import annotations

import io
import os
import shutil
import struct
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
STAGE = BUILD / "stage"
NAME = "Feeder.io"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
PERSONAL = ("settings.json", "cache", "feeder.log", "feeder-diagnose.log", "reports", "history")   # created by a run; never shipped
DIAGNOSE_BAT = """@echo off
rem Feeder.io teshis: oyun acikken calistir; minimapte ne gordugunu feeder-diagnose.log dosyasina yazar.
cd /d "%~dp0"
Feeder.io.exe --diagnose
start "" notepad "%~dp0feeder-diagnose.log"
"""
# Never used by the app (it reads images, not video; it paints without OpenGL): ~60 MB smaller.
TRIM = ("_internal/cv2/opencv_videoio_ffmpeg*.dll", "_internal/PySide6/opengl32sw.dll")


def _png(size: int) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    p.setBrush(QColor(12, 16, 22))
    p.setPen(QPen(QColor(200, 170, 110), max(1.0, size * 0.06)))
    p.drawEllipse(r)
    font = QFont("Segoe UI", weight=QFont.Weight.Black)
    font.setPixelSize(max(8, round(size * 0.6)))
    p.setFont(font)
    p.setPen(QColor(220, 190, 120))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, "F")
    p.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pm.save(buf, "PNG")
    return bytes(data)


def make_icon(path: Path) -> Path:
    """A multi-size .ico (PNG entries) drawn with Qt."""
    from PySide6.QtGui import QGuiApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication([])
    images = [_png(s) for s in ICON_SIZES]
    out = io.BytesIO()
    out.write(struct.pack("<HHH", 0, 1, len(images)))
    offset = 6 + 16 * len(images)
    for size, png in zip(ICON_SIZES, images):
        out.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
    for png in images:
        out.write(png)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out.getvalue())
    return path


def version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def build() -> Path:
    import PyInstaller.__main__

    icon = make_icon(BUILD / "feeder.ico")
    launcher = BUILD / "feeder_launcher.py"
    launcher.write_text("from lolhelper.app import main\n\nraise SystemExit(main())\n", encoding="utf-8")
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--windowed",
        "--name", NAME,
        "--icon", str(icon),
        "--paths", str(ROOT / "src"),
        "--collect-data", "lolhelper",
        "--distpath", str(STAGE),
        "--workpath", str(BUILD / "pyinstaller"),
        "--specpath", str(BUILD / "pyinstaller"),
        "--exclude-module", "tkinter",
        "--exclude-module", "pytest",
        str(launcher),
    ])
    app_dir = STAGE / NAME
    for pattern in TRIM:
        for f in app_dir.glob(pattern):
            f.unlink()
    shutil.copy2(ROOT / "docs" / "OKU_BENI.txt", app_dir / "OKU_BENI.txt")
    (app_dir / "Teshis.bat").write_text(DIAGNOSE_BAT, encoding="ascii", newline="\r\n")   # Windows line ends
    return app_dir


def make_zip(app_dir: Path) -> Path:
    DIST.mkdir(exist_ok=True)
    target = DIST / f"{NAME}-{version()}.zip"
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(app_dir.rglob("*")):
            rel = f.relative_to(app_dir)
            if rel.parts[0] in PERSONAL or not f.is_file():
                continue
            z.write(f, Path(NAME) / rel)
    return target


def make_setup(payload: Path) -> Path:
    """dist/Feeder.io-<version>-Setup.exe: one file that carries the zip and installs or updates the app."""
    import PyInstaller.__main__

    launcher = BUILD / "setup_launcher.py"
    launcher.write_text("from lolhelper.installer import main\n\nraise SystemExit(main())\n", encoding="utf-8")
    staged = BUILD / "setup_payload" / "payload.zip"
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(payload, staged)
    name = f"{NAME}-{version()}-Setup"
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--windowed", "--onefile",
        "--name", name,
        "--icon", str(BUILD / "feeder.ico"),
        "--paths", str(ROOT / "src"),
        "--add-data", f"{staged}{os.pathsep}.",
        "--distpath", str(DIST),
        "--workpath", str(BUILD / "pyinstaller-setup"),
        "--specpath", str(BUILD / "pyinstaller-setup"),
        *[arg for mod in ("tkinter", "pytest", "PySide6", "cv2", "numpy", "requests", "mss")
          for arg in ("--exclude-module", mod)],
        str(launcher),
    ])
    return DIST / f"{name}.exe"


def main() -> int:
    app_dir = build()
    for name in PERSONAL:                      # in case the folder was run before zipping
        p = app_dir / name
        shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    z = make_zip(app_dir)
    print(f"app: {app_dir}\nzip: {z} ({z.stat().st_size / 1e6:.1f} MB)")
    if "--no-setup" not in sys.argv:
        setup = make_setup(z)
        import hashlib
        print(f"setup: {setup} ({setup.stat().st_size / 1e6:.1f} MB)\nsha256: {hashlib.sha256(setup.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
