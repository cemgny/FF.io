"""Short sound cues for dragon alerts: a soft chime for 60/30/15 s, a tick for the last 3 seconds.

The sounds are synthesised (no game audio is copied) and written once to the cache folder.
"""

from __future__ import annotations

import math
import struct
import wave
from collections.abc import Callable
from pathlib import Path

from .dragon import Alert

RATE = 44100
TICK_FROM = 3


def sound_for(alert: Alert) -> str | None:
    if alert.kind == "big":
        return "chime"
    if alert.kind == "countdown":
        try:
            n = int(alert.text.rsplit(" ", 1)[-1])
        except ValueError:
            return None
        return "tick" if n <= TICK_FROM else None
    return None


def _samples(kind: str) -> list[float]:
    if kind == "chime":  # two soft bell partials (A5 + E6), quick attack, ~0.6 s decay
        n = int(RATE * 0.6)
        return [
            (0.55 * math.sin(2 * math.pi * 880 * t / RATE) + 0.35 * math.sin(2 * math.pi * 1318.5 * t / RATE))
            * min(1.0, t / (RATE * 0.005)) * math.exp(-t / (RATE * 0.18))
            for t in range(n)
        ]
    n = int(RATE * 0.06)  # tick: short, bright click
    return [math.sin(2 * math.pi * 1600 * t / RATE) * math.exp(-t / (RATE * 0.012)) for t in range(n)]


def make_wav(path: Path, kind: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 0.8 * 32767)) for s in _samples(kind))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)
    return path


class QtPlayer:
    """Plays wav files through QSoundEffect (keeps one effect per file alive)."""

    def __init__(self):
        self._effects: dict[Path, object] = {}

    def __call__(self, path: Path, volume: float) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QSoundEffect

        effect = self._effects.get(path)
        if effect is None:
            effect = QSoundEffect()
            effect.setSource(QUrl.fromLocalFile(str(path)))
            self._effects[path] = effect
        effect.setVolume(volume)
        effect.play()


class AlertSound:
    def __init__(self, cache_dir: Path, play: Callable[[Path, float], None] | None = None):
        self._dir = Path(cache_dir)
        self._play = play or QtPlayer()

    def play(self, alert: Alert, enabled: bool, volume: int) -> None:
        kind = sound_for(alert)
        if not enabled or kind is None:
            return
        path = self._dir / f"{kind}.wav"
        if not path.exists():
            make_wav(path, kind)
        self._play(path, max(0, min(100, volume)) / 100)
