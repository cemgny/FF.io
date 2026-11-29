from lolhelper.config import Settings
from lolhelper.dragon import Alert
from lolhelper.session import GameSession
from tests.helpers import raw


def test_waiting_then_active():
    g = GameSession(Settings())
    g.on_raw(None)
    assert g.state == "waiting"
    g.on_raw(raw(100))
    assert g.state == "active"


def test_loading_screen_counts_as_waiting():
    g = GameSession(Settings())
    g.on_raw({"gameData": {"gameTime": 0}, "allPlayers": []})
    assert g.state == "waiting"


def test_unsupported_mode_is_silent():
    g = GameSession(Settings())
    g.on_raw(raw(230, mode="ARAM", map_number=12))
    assert g.on_raw(raw(241, mode="ARAM", map_number=12)) == [] and g.state == "unsupported"


def test_new_game_resets_dragon_alerts():
    g = GameSession(Settings())
    g.on_raw(raw(600, kills=[(500, "B1")]))
    g.on_raw(raw(601, kills=[(500, "B1")]))
    g.on_raw(raw(230))
    assert g.on_raw(raw(241)) == [Alert("EJDERHA 60 SN", "big")]


def test_long_api_gap_resets_dragon_alerts():
    g = GameSession(Settings())
    g.on_raw(raw(235))
    for _ in range(6):  # ~3 s of no answers at 0.5 s polling
        g.on_raw(None)
    assert g.state == "waiting"
    assert g.on_raw(raw(241)) == []  # first update after the gap only rebases


def test_single_missed_poll_keeps_the_next_alert():
    g = GameSession(Settings())
    g.on_raw(raw(240.3 - 0.5))
    g.on_raw(None)  # one request timed out
    assert g.state == "active"
    assert g.on_raw(raw(240.8)) == [Alert("EJDERHA 60 SN", "big")]


def test_disabled_dragon_alerts_return_nothing():
    g = GameSession(Settings(dragon_alerts_enabled=False))
    g.on_raw(raw(230))
    assert g.on_raw(raw(241)) == []


def test_reenabling_dragon_alerts_does_not_burst():
    s = Settings(dragon_alerts_enabled=False)
    g = GameSession(s)
    g.on_raw(raw(230))
    g.on_raw(raw(241))
    s.dragon_alerts_enabled = True
    assert g.on_raw(raw(272)) == []  # 30 s mark crossed while disabled: stays silent
    assert g.on_raw(raw(286)) == [Alert("EJDERHA 15 SN", "big")]
