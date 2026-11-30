"""Timings of Summoner's Rift modes that differ from the regular (Settings) ones.

Swiftplay (gameMode "SWIFTPLAY"), 2026 rules. Sources: Riot's "/dev: A Swifter Swiftplay" (2025-12-01), Riot
support "What is Swiftplay?" (2026-01-28), League wiki Swiftplay page:
  - only 2 elemental dragons; Elder at exactly 15:00, then every 6 minutes; a dragon in the pit makes way for it
  - no Voidgrubs, no Rift Herald, no Atakhan; Baron at 12:00
  - minions from 0:30; after 11:35 a wave every 25 s instead of 30 (12:00, 12:25, ...); a cannon in every wave
    after the third
Not published anywhere we found:
  - the first dragon: 5:00, measured in a live Swiftplay game (2026-11-30): the minimap's own countdown in the
    pit read 1:09 at 3:51 and 30 at 4:30, and the dragon icon showed at 5:01
  - the elemental dragon respawn: 300 s (the wiki's 2025 Swiftplay value), confirmed live the same day: a dragon
    killed at 6:33.6 counted down 1:03 / 49 / 33 / 4 at 10:30 / 10:45 / 11:01 / 11:30 and was up at 11:37
  - the Baron respawn: the regular 360 s
"""

from __future__ import annotations

from dataclasses import dataclass

SWIFTPLAY_MODE = "SWIFTPLAY"


@dataclass(frozen=True)
class SwiftplayTimings:
    first_dragon_s: float = 300.0
    dragon_respawn_s: float = 300.0
    elemental_dragons: int = 2
    elder_spawn_s: float = 900.0
    elder_respawn_s: float = 360.0
    baron_spawn_s: float = 720.0
    baron_respawn_s: float = 360.0
    fast_waves_from_s: float = 720.0     # the 12:00 wave is the first of the 25 s ones
    fast_wave_interval_s: float = 25.0
    cannon_from_wave: int = 3            # wave 3 and every one after it


SWIFTPLAY = SwiftplayTimings()


def is_swiftplay(snap) -> bool:
    return getattr(snap, "game_mode", "") == SWIFTPLAY_MODE
