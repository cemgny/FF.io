import pytest

from lolhelper.config import Settings
from lolhelper.dragon import DragonAlerts, DragonState, compute_dragon_state
from tests.helpers import snap


def test_first_spawn_default():
    st = compute_dragon_state(snap(100), Settings())
    assert st == DragonState(next_spawn=300.0, is_elder=False)


def test_respawn_after_kill():
    assert compute_dragon_state(snap(700, kills=[(612.3, "B1")]), Settings()).next_spawn == pytest.approx(912.3)


def test_soul_makes_elder():
    kills = [(400, "A1"), (800, "A2"), (1200, "B1"), (1600, "A3"), (2000, "A1")]
    st = compute_dragon_state(snap(2100, kills=kills), Settings())
    assert st.is_elder and st.next_spawn == 2360


def test_after_elder_kill_next_is_elder_again():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "A4"), (2000, "B1", "Elder")]
    st = compute_dragon_state(snap(2100, kills=kills), Settings())
    assert st.is_elder and st.next_spawn == 2360


def test_unknown_killer_counts_for_respawn_when_soul_is_not_in_question():
    kills = [(400, "A1"), (800, "B1"), (1600, "??")]
    st = compute_dragon_state(snap(1700, kills=kills), Settings())
    assert not st.is_elder and st.next_spawn == 1900


def test_unknown_killer_that_could_complete_a_soul_is_uncertain():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "??")]
    assert compute_dragon_state(snap(1700, kills=kills), Settings()) is None


def test_any_elder_kill_means_elder_next_even_with_unknown_killers():
    kills = [(400, "??"), (800, "??"), (1200, "??"), (1600, "??"), (2000, "??", "Elder")]
    st = compute_dragon_state(snap(2100, kills=kills), Settings())
    assert st.is_elder and st.next_spawn == 2360


def test_uncertain_state_raises_no_alerts():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "??")]
    a = DragonAlerts(Settings())
    texts = []
    for t in range(1830, 1970):
        texts += [x.text for x in a.update(snap(t, kills=kills))]
    assert texts == []


def test_threshold_sequence():
    a = DragonAlerts(Settings())
    texts = []
    for t in range(230, 302):  # 1 s ticks across first spawn at 300
        texts += [x.text for x in a.update(snap(t))]
    assert texts[:3] == ["DRAGON IN 60s", "DRAGON IN 30s", "DRAGON IN 15s"]
    assert texts[3:13] == [f"DRAGON {n}" for n in range(10, 0, -1)]
    assert len(texts) == 13  # no "spawned" alert: the game announces the spawn itself


def test_alert_kinds():
    a = DragonAlerts(Settings())
    kinds = {}
    for t in range(230, 302):
        for x in a.update(snap(t)):
            kinds[x.text] = x.kind
    assert kinds["DRAGON IN 60s"] == "big" and kinds["DRAGON 5"] == "countdown" and "DRAGON SPAWNED" not in kinds


def test_elder_texts():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "A4")]
    a = DragonAlerts(Settings())
    texts = []
    for t in range(1890, 1962):
        texts += [x.text for x in a.update(snap(t, kills=kills))]
    assert texts[0] == "ELDER IN 60s" and texts[-1] == "ELDER 1"


def test_no_alerts_on_first_update_mid_window():
    a = DragonAlerts(Settings())
    assert a.update(snap(255)) == []  # 45 s remaining: 60 already passed
    assert a.update(snap(256)) == []


def test_lag_jump_fires_only_lowest_threshold():
    a = DragonAlerts(Settings())
    a.update(snap(230))
    assert [x.text for x in a.update(snap(287))] == ["DRAGON IN 15s"]


def test_new_kill_rebases_without_firing():
    a = DragonAlerts(Settings())
    a.update(snap(610))
    assert a.update(snap(613, kills=[(612.3, "B1")])) == []


def test_reset_makes_next_update_silent():
    a = DragonAlerts(Settings())
    a.update(snap(235))
    a.reset()
    assert a.update(snap(241)) == []
