"""Spoken calls: the alerts the app already raises, said in two or three words by a recorded voice.

No speech is made while playing: every call is a short clip shipped with the app (assets/sounds/voice). A call
replaces the alert's usual sound, never adds to it, and one without a clip falls back to that sound. Calls never
queue: one that would talk over another, or repeat itself within a few seconds, is dropped.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

VOICE_DIR = Path(__file__).parent / "assets" / "sounds" / "voice"
GAP_S = 1.6             # nothing is said this soon after another call
REPEAT_S = 8.0          # ... and the same call not again within this
OBJECTIVES = ("dragon", "elder", "baron", "herald", "grubs", "atakhan")
SPOKEN_AS = {"grubs": ("VOIDGRUBS", "GRUBS")}     # how the alerts on screen name them

# clip name -> the words to record (the list the clips are made from)
SCRIPT: dict[str, str] = {
    "top_miss": "Top miss.", "mid_miss": "Mid miss.", "bot_miss": "Bottom miss.",
    "jungler_top": "Jungler top.", "jungler_mid": "Jungler mid.", "jungler_bot": "Jungler bottom.",
    "jungler_spotted": "Jungler spotted.",
    "dragon_one_minute": "Dragon, one minute.", "elder_one_minute": "Elder, one minute.",
    "baron_one_minute": "Baron, one minute.", "herald_one_minute": "Herald, one minute.",
    "grubs_one_minute": "Grubs, one minute.", "atakhan_one_minute": "Atakhan, one minute.",
    "dragon_free": "Dragon is free.", "elder_free": "Elder is free.", "baron_free": "Baron is free.",
    "herald_free": "Herald is free.", "grubs_free": "Grubs are free.", "atakhan_free": "Atakhan is free.",
    "control_ward": "Buy a control ward.",
}
VOICES = ("skye", "juno")                         # one folder of clips each; the player picks one
DEFAULT_OFF = ("dragon_one_minute", "elder_one_minute")   # the dragon roar already says these
GROUP_TITLES = {"miss": "Miss calls", "jungler": "Enemy jungler", "objectives": "Objectives"}


def group_of(clip: str) -> str:
    return "miss" if clip.endswith("_miss") else "jungler" if clip.startswith("jungler_") else "objectives"


def clip_for_alert(text: str) -> str | None:
    """The call for an on-screen alert, or None when it has none (it keeps its usual sound)."""
    words = text.upper()
    for lane in ("TOP", "MID", "BOT"):
        if words == f"{lane} MISSING":
            return f"{lane.lower()}_miss"
    for kind in ("dragon", "elder"):
        if words == f"{kind.upper()} IN 60S":
            return f"{kind}_one_minute"
    head = words.split(" · ")[0]
    for kind in OBJECTIVES:                       # "DRAGON FREE · ..." and "5v4 · 30s · TAKE DRAGON"
        for name in SPOKEN_AS.get(kind, (kind.upper(),)):
            if head == f"{name} FREE" or words.endswith(f"TAKE {name}"):
                return f"{kind}_free"
    return None


def clip_for_reminder(title: str) -> str | None:
    """The call for a vision reminder in the feed ("Baron in 1:10", "No control ward")."""
    words = title.lower()
    if words.startswith("no control ward"):
        return "control_ward"
    for kind in ("baron", "herald", "grubs", "atakhan"):    # the dragon has its own one-minute alert
        if words.startswith(f"{kind} in ") or words.startswith(f"void{kind} in "):
            return f"{kind}_one_minute"
    return None


def clip_for_jungler(pos: tuple[float, float] | None, side_of: Callable[[tuple[float, float]], str]) -> str:
    """"Jungler top / mid / bot" from where they were seen; plain "Jungler spotted" without a place."""
    if pos is None:
        return "jungler_spotted"
    return {"TOP": "jungler_top", "MID": "jungler_mid", "BOT": "jungler_bot"}.get(side_of(pos), "jungler_spotted")


class VoiceCalls:
    def __init__(self, settings, play: Callable[[Path, float], None], directory: Path = VOICE_DIR,
                 clock: Callable[[], float] = time.monotonic):
        self._s, self._play, self._dir, self._clock = settings, play, Path(directory), clock
        self._last_any: float | None = None
        self._last: dict[str, float] = {}

    def folder(self) -> Path:
        name = self._s.voice_name if self._s.voice_name in VOICES else VOICES[0]
        return self._dir / name

    def available(self) -> list[str]:
        return sorted(c for c in SCRIPT if (self.folder() / f"{c}.wav").exists())

    def sample(self) -> None:
        """One harmless call at the current volume, for whoever is setting it (repeats are not held back)."""
        path = self.folder() / "control_ward.wav"
        if self._s.sound_enabled and path.exists():
            try:
                self._play(path, max(0, min(100, self._s.voice_volume)) / 100)
            except Exception as exc:  # noqa: BLE001
                log.warning("could not play the sample: %s", exc)

    def say(self, clip: str | None) -> bool:
        """Play the clip. True when this call is handled (said, or held back so two calls do not overlap):
        the usual sound must not play either. False: no clip for it, or calls or this call switched off: use the usual sound."""
        s = self._s
        if clip is None or not s.sound_enabled or not s.voice_calls_enabled or clip in s.voice_off:
            return False
        path = self.folder() / f"{clip}.wav"
        if not path.exists():
            return False
        now = self._clock()
        if self._last_any is not None and now - self._last_any < GAP_S:
            return True
        if clip in self._last and now - self._last[clip] < REPEAT_S:
            return True
        self._last_any = self._last[clip] = now
        try:
            self._play(path, max(0, min(100, s.voice_volume)) / 100)
        except Exception as exc:  # noqa: BLE001 - a sound problem must never break the game loop
            log.warning("could not play %s: %s", clip, exc)
        return True
