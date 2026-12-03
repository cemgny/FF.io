from lolhelper.config import Settings
from lolhelper.session import GameSession
from lolhelper.vision import CONTROL_WARD, VisionReminders
from tests.helpers import raw


def game(t, items=(), dead=False):
    r = raw(t)
    r["allPlayers"][0]["items"] = [{"itemID": i} for i in items]
    r["allPlayers"][0]["isDead"] = dead
    return r


def run(settings=None):
    s = settings or Settings()
    shown = []
    return s, VisionReminders(s, lambda title, text: shown.append((title, text))), GameSession(s), shown


def test_a_reminder_comes_once_before_each_spawn():
    s, v, session, shown = run()
    session.on_raw(game(200.0), now=10.0)                   # first dragon at 5:00: 100 s away
    assert v.tick(session, 10.0, True) is None
    session.on_raw(game(230.0), now=40.0)
    assert v.tick(session, 40.0, True) == "dragon"
    assert shown == [("Dragon in 1:10", "No control ward: buy one and sweep the pit")]
    session.on_raw(game(240.0), now=50.0)
    assert v.tick(session, 50.0, True) is None and len(shown) == 1


def test_with_a_ward_in_the_bag_it_says_where_to_put_it():
    s, v, session, shown = run()
    session.on_raw(game(235.0, items=[CONTROL_WARD]), now=10.0)
    v.tick(session, 10.0, True)
    assert shown[0][1] == "Place your control ward at the pit"


def test_dying_without_a_control_ward_is_a_reminder_to_buy_one():
    s, v, session, shown = run()
    session.on_raw(game(700.0), now=10.0)
    v.tick(session, 10.0, True)
    shown.clear()
    session.on_raw(game(702.0, dead=True), now=12.0)
    assert v.tick(session, 12.0, True) == "buy" and shown[0][0] == "No control ward"
    session.on_raw(game(704.0, dead=True), now=14.0)
    v.tick(session, 14.0, True)
    assert len(shown) == 1                                   # once per death
    s2, v2, session2, shown2 = run()
    session2.on_raw(game(100.0), now=1.0)
    v2.tick(session2, 1.0, True)
    session2.on_raw(game(102.0, dead=True), now=3.0)
    assert v2.tick(session2, 3.0, True) is None              # too early in the game to nag


def test_the_switch_and_the_focus_are_respected():
    s, v, session, shown = run(Settings(vision_reminders_enabled=False))
    session.on_raw(game(235.0), now=10.0)
    assert v.tick(session, 10.0, True) is None
    s.vision_reminders_enabled = True
    assert v.tick(session, 10.0, False) is None and shown == []
