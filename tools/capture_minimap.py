"""Developer tool: save calibrated-minimap crops with the matching API response, for test fixtures.

Usage: python tools/capture_minimap.py [--every 3] [--count 40]
Writes samples/minimap/<time>.png (minimap only) and <time>.json (API response) in pairs.
Run it during a game after calibrating the minimap in Feeder.io (Ctrl+Alt+M).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2  # noqa: E402

from lolhelper import winutil  # noqa: E402
from lolhelper.config import load_settings, settings_path  # noqa: E402
from lolhelper.liveclient import LiveClientSource  # noqa: E402
from lolhelper.minimap.geometry import geometry_from_bp  # noqa: E402
from lolhelper.minimap.worker import MssGrab  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--every", type=float, default=3.0)
    ap.add_argument("--count", type=int, default=40)
    args = ap.parse_args(argv)

    settings = load_settings(settings_path())
    hwnd = winutil.find_lol_window()
    if not hwnd:
        print("League of Legends game window not found.")
        return 1
    geom = geometry_from_bp(winutil.get_client_rect(hwnd), settings.minimap_rect_bp)
    if geom is None:
        print("Minimap not calibrated: press Ctrl+Alt+M in Feeder.io.")
        return 1

    out = ROOT / "samples" / "minimap"
    out.mkdir(parents=True, exist_ok=True)
    grab, source = MssGrab(), LiveClientSource()
    for i in range(args.count):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        cv2.imwrite(str(out / f"{stamp}.png"), grab(geom.rect))
        (out / f"{stamp}.json").write_text(json.dumps(source.fetch(), ensure_ascii=False), encoding="utf-8")
        print(f"{i + 1}/{args.count} {stamp}")
        time.sleep(args.every)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
