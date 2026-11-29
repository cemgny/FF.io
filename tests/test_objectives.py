import pytest

from lolhelper.config import Settings
from lolhelper.objectives import format_remaining, objective_tiles
from tests.helpers import snap

S = Settings()


def ev(name, t):
    return {"EventName": name, "EventTime": float(t)}


def tiles(t, kills=(), events=()):
    return objective_tiles(snap(t, kills=kills, extra_events=events), S)


def test_dragon_tile_counts_down_then_up():
    d, _ = tiles(240)
    assert (d.kind, d.status, d.remaining, d.total) == ("dragon", "cooldown", 60, 300)
    assert tiles(301)[0].status == "up"
    d, _ = tiles(700, kills=[(612.0, "B1")])
    assert d.status == "cooldown" and d.remaining == pytest.approx(212) and d.total == 300


def test_elder_after_soul():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "A4")]
    d, _ = tiles(1700, kills=kills)
    assert d.kind == "elder" and d.remaining == pytest.approx(260) and d.total == 360


def test_uncertain_soul_is_unknown():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "??")]
    assert tiles(1700, kills=kills)[0].status == "unknown"


def test_grubs_before_8_then_up():
    _, g = tiles(300)
    assert (g.kind, g.status, g.remaining, g.total) == ("grubs", "cooldown", 180, 480)
    assert tiles(500)[1] .status == "up" and tiles(500)[1].kind == "grubs"


def test_grubs_leave_at_1445_then_herald():
    _, h = tiles(886)
    assert (h.kind, h.status) == ("herald", "cooldown") and h.remaining == pytest.approx(14)
    assert tiles(905)[1].status == "up"


def test_three_grub_events_end_grubs_early():
    events = [ev("HordeKill", 520), ev("HordeKill", 530), ev("HordeKill", 545)]
    _, h = tiles(560, events=events)
    assert h.kind == "herald" and h.remaining == pytest.approx(340) and h.total == pytest.approx(355)


def test_herald_kill_switches_to_baron():
    _, b = tiles(1000, events=[ev("HeraldKill", 950)])
    assert (b.kind, b.status) == ("baron", "cooldown") and b.remaining == pytest.approx(200)
    assert tiles(1150, events=[ev("HeraldKill", 950)])[1].kind == "baron"


def test_herald_leaves_at_1945_then_baron():
    _, b = tiles(1190)
    assert b.kind == "baron" and b.remaining == pytest.approx(10)


def test_baron_respawn_after_kill():
    _, b = tiles(1700, events=[ev("HeraldKill", 950), ev("BaronKill", 1570)])
    assert b.kind == "baron" and b.remaining == pytest.approx(230) and b.total == 360


def test_mid_game_start_baron_up():
    _, b = tiles(23 * 60)
    assert (b.kind, b.status) == ("baron", "up")


def test_format_remaining():
    assert format_remaining(83) == "1:23"
    assert format_remaining(45) == "45"
    assert format_remaining(0.4) == "1"
    assert format_remaining(600) == "10:00"
