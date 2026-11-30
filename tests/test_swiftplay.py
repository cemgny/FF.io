"""Swiftplay (gameMode SWIFTPLAY on Summoner's Rift): two elemental dragons, Elder at 15:00 then every 6 minutes,
no voidgrubs or Rift Herald, Baron at 12:00, waves every 25 s from 12:00, a cannon in every wave after the third."""

import pytest

from lolhelper.config import Settings
from lolhelper.dragon import DragonState, compute_dragon_state
from lolhelper.lane.state import wave_timer
from lolhelper.modes import SWIFTPLAY
from lolhelper.objectives import objective_tiles
from tests.helpers import snap

S = Settings()


def swift(t, kills=(), events=()):
    return snap(t, kills=kills, mode="SWIFTPLAY", extra_events=events)


def test_swiftplay_is_supported():
    assert swift(100).is_supported_mode


def test_first_dragon():
    assert compute_dragon_state(swift(100), S) == DragonState(SWIFTPLAY.first_dragon_s, False)


def test_second_dragon_after_the_respawn():
    st = compute_dragon_state(swift(400, kills=[(330, "A1")]), S)
    assert st == DragonState(330 + SWIFTPLAY.dragon_respawn_s, False)


def test_after_both_dragons_elder_comes_at_15_minutes():
    assert compute_dragon_state(swift(700, kills=[(330, "A1"), (640, "B1")]), S) == DragonState(900.0, True)


def test_a_respawn_past_15_minutes_gives_way_to_elder():
    assert compute_dragon_state(swift(750, kills=[(700, "A1")]), S) == DragonState(900.0, True)


def test_a_dragon_left_in_the_pit_makes_way_for_elder():
    assert compute_dragon_state(swift(950), S) == DragonState(900.0, True)


def test_elder_comes_back_6_minutes_after_a_kill():
    kills = [(330, "A1"), (640, "B1"), (950, "A2", "Elder")]
    assert compute_dragon_state(swift(1000, kills=kills), S) == DragonState(1310.0, True)


def test_classic_dragons_are_unchanged():
    assert compute_dragon_state(snap(100), S) == DragonState(300.0, False)


def test_second_tile_is_baron_from_the_start():
    _, second = objective_tiles(swift(100), S)
    assert second.kind == "baron" and second.status == "cooldown" and second.remaining == pytest.approx(620.0)


def test_baron_respawns_after_a_kill():
    kill = {"EventName": "BaronKill", "EventTime": 800.0, "KillerName": "A1"}
    _, second = objective_tiles(swift(900, events=[kill]), S)
    assert second.kind == "baron" and second.remaining == pytest.approx(800 + SWIFTPLAY.baron_respawn_s - 900)


def test_waves_every_25_seconds_from_12_minutes():
    eta, cannon = wave_timer(swift(721), "MID", S)           # the 12:00 wave reaches mid at 12:26
    assert eta == pytest.approx(720 + 26 - 721) and cannon
    eta, _ = wave_timer(swift(747), "MID", S)                # then 12:25
    assert eta == pytest.approx(745 + 26 - 747)


def test_a_cannon_in_every_wave_after_the_third():
    for spawn, cannon in ((60, False), (90, True), (120, True), (150, True)):
        _, got = wave_timer(swift(spawn + 1), "MID", S)    # the wave spawned at `spawn` is the next to arrive
        assert got is cannon, spawn
    _, classic_wave_4 = wave_timer(snap(121), "MID", S)
    assert classic_wave_4 is False                           # classic: every third wave only
