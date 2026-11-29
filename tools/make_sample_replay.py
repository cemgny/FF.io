"""Write recordings/sample_first_dragon.jsonl: game time 225..305 s in 1 s steps (first dragon at 300)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from lolhelper.liveclient import Recorder  # noqa: E402
from tests.helpers import raw  # noqa: E402


def main() -> int:
    out = ROOT / "recordings" / "sample_first_dragon.jsonl"
    out.unlink(missing_ok=True)
    rec = Recorder(out)
    for i, t in enumerate(range(225, 306)):
        rec.write(raw(t), float(i))
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
