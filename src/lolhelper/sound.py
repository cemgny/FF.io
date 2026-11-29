"""Short sound cues: a dragon roar for the 60/30/15 s dragon notices, a soft chime for other notices (MISS),
a tick for the last 3 seconds and a caution cue when the enemy jungler shows up.

The sounds are synthesised (no game audio is copied) and written once to the cache folder.
"""

from __future__ import annotations

import math
import wave
from collections.abc import Callable
from pathlib import Path

import logging

import numpy as np

from .dragon import Alert
from .fileutil import atomic_write

log = logging.getLogger(__name__)

RATE = 44100
TICK_FROM = 3
ROAR_PREFIXES = ("DRAGON IN ", "ELDER IN ")
KINDS = ("chime", "tick", "caution", "roar")


def sound_for(alert: Alert) -> str | None:
    if alert.kind == "big":
        return "roar" if alert.text.startswith(ROAR_PREFIXES) else "chime"
    if alert.kind == "countdown":
        try:
            n = int(alert.text.rsplit(" ", 1)[-1])
        except ValueError:
            return None
        return "tick" if n <= TICK_FROM else None
    return None


def _bandpass(x: np.ndarray, freq: float, q: float) -> np.ndarray:
    """RBJ band-pass biquad (0 dB peak): a throat resonance."""
    w0 = 2 * math.pi * freq / RATE
    alpha = math.sin(w0) / (2 * q)
    a0 = 1 + alpha
    b0, b2 = alpha / a0, -alpha / a0
    a1, a2 = -2 * math.cos(w0) / a0, (1 - alpha) / a0
    out = np.empty_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, v in enumerate(x.tolist()):
        y = b0 * v + b2 * x2 - a1 * y1 - a2 * y2
        out[i] = y
        x2, x1, y2, y1 = x1, v, y1, y
    return out


def _roar() -> np.ndarray:
    """A synthesised dragon roar (~1.45 s): a pitch-gliding harmonic growl with a ~30 Hz rattle, breath noise,
    three throat resonances, a sub-octave rumble and soft saturation. Seeded, so the file is always the same."""
    rng = np.random.default_rng(1337)
    dur = 1.45
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    f0 = np.interp(t, [0.0, 0.18, 0.55, dur], [70.0, 120.0, 95.0, 52.0])     # opens up, then drops
    wobble = np.interp(t, np.linspace(0.0, dur, 60), rng.normal(0.0, 1.0, 60))
    f0 = f0 * (1 + 0.04 * wobble + 0.02 * np.sin(2 * math.pi * 6 * t))
    phase = 2 * math.pi * np.cumsum(f0) / RATE
    voiced = sum(np.sin(k * phase) / k for k in range(1, 40))                 # saw-like, below ~5 kHz
    voiced *= 1 + 0.6 * np.sin(2 * math.pi * 31 * t + 2 * np.sin(2 * math.pi * 3 * t))   # the growl rattle
    voiced /= np.abs(voiced).max()
    x = 0.8 * voiced + 0.35 * rng.normal(0.0, 1.0, n)
    out = 0.9 * _bandpass(x, 350, 2.5) + 0.7 * _bandpass(x, 850, 3.0) + 0.35 * _bandpass(x, 2400, 4.0)
    out = out / np.abs(out).max() + 0.5 * np.sin(phase / 2)                  # sub-octave rumble
    out = np.tanh(2.2 * out / np.abs(out).max())
    env = np.interp(t, [0.0, 0.09, 0.35, 0.9, dur], [0.0, 1.0, 0.9, 0.6, 0.0]) ** 1.5
    out *= env
    return out * (0.9 / np.abs(out).max())


def _samples(kind: str):
    if kind == "roar":
        return _roar()
    if kind == "chime":  # two soft bell partials (A5 + E6), quick attack, ~0.6 s decay
        n = int(RATE * 0.6)
        return [
            (0.55 * math.sin(2 * math.pi * 880 * t / RATE) + 0.35 * math.sin(2 * math.pi * 1318.5 * t / RATE))
            * min(1.0, t / (RATE * 0.005)) * math.exp(-t / (RATE * 0.18))
            for t in range(n)
        ]
    if kind == "caution":  # two short descending tones, a little buzzy so it cuts through game audio
        out = []
        for freq, length in ((1318.5, 0.11), (0.0, 0.04), (987.8, 0.16)):
            n = int(RATE * length)
            for t in range(n):
                if not freq:
                    out.append(0.0)
                    continue
                env = min(1.0, t / (RATE * 0.004)) * min(1.0, (n - t) / (RATE * 0.02))
                x = 2 * math.pi * freq * t / RATE
                out.append(env * (0.7 * math.sin(x) + 0.2 * math.sin(2 * x) + 0.1 * math.sin(3 * x)))
        return out
    n = int(RATE * 0.06)  # tick: short, bright click
    return [math.sin(2 * math.pi * 1600 * t / RATE) * math.exp(-t / (RATE * 0.012)) for t in range(n)]


def make_wav(path: Path, kind: str) -> Path:
    import io

    path = Path(path)
    data = np.clip(np.asarray(_samples(kind), dtype=float), -1.0, 1.0)
    frames = (data * 0.8 * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)
    atomic_write(path, buf.getvalue())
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

    def prepare(self) -> None:
        """Write the sound files once at start-up (never on the GUI thread mid-game)."""
        for kind in KINDS:
            path = self._dir / f"{kind}.wav"
            if not path.exists():
                try:
                    make_wav(path, kind)
                except OSError as exc:
                    log.warning("could not prepare %s: %s", path, exc)

    def play(self, alert: Alert, enabled: bool, volume: int) -> None:
        kind = sound_for(alert)
        if kind is not None:
            self.play_kind(kind, enabled, volume)

    def play_kind(self, kind: str, enabled: bool, volume: int) -> None:
        if not enabled:
            return
        path = self._dir / f"{kind}.wav"
        try:
            if not path.exists():
                make_wav(path, kind)
            self._play(path, max(0, min(100, volume)) / 100)
        except Exception as exc:  # noqa: BLE001 - a sound problem must never break the game loop
            log.warning("could not play %s: %s", kind, exc)
