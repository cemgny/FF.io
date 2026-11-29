"""Record the Live Client Data API during a game, for replaying later.

Usage: python tools/record_game.py [--interval 1.0]
Waits for a game, writes recordings/YYYYmmdd-HHMMSS.jsonl, stops after the game ends.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lolhelper.liveclient import LiveClientSource, Recorder  # noqa: E402

END_AFTER_NONES = 10


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args(argv)

    source = LiveClientSource()
    print("Waiting for a game...")
    while (data := source.fetch()) is None:
        time.sleep(args.interval)

    out = Path(__file__).resolve().parents[1] / "recordings" / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    recorder = Recorder(out)
    print(f"Recording to: {out}")
    start = time.monotonic()
    nones = 0
    while nones < END_AFTER_NONES:
        recorder.write(data, round(time.monotonic() - start, 2))
        nones = nones + 1 if data is None else 0
        time.sleep(args.interval)
        data = source.fetch()
    print("Game over, recording finished.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
