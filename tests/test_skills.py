from lolhelper.config import Settings
from lolhelper.session import GameSession
from lolhelper.skills import SkillController, SkillMarker, next_skill, points_available
from tests.helpers import raw

ORDER = ("E", "Q", "W", "Q", "Q", "R", "Q", "E", "Q", "E", "R", "E", "E", "W", "W")   # op.gg's shape
CLIENT = (0, 0, 2560, 1440)


def test_the_order_names_the_next_point():
    assert next_skill(ORDER, (0, 0, 0, 0), 1) == "E"
    assert next_skill(ORDER, (0, 0, 1, 0), 1) is None                # nothing to spend
    assert next_skill(ORDER, (0, 0, 1, 0), 2) == "Q"
    assert next_skill(ORDER, (3, 1, 1, 0), 6) == "R"
    assert next_skill(ORDER, (3, 1, 1, 1), 7) == "Q"
    assert next_skill(ORDER, (5, 2, 5, 2), 15) == "W"


def test_a_point_spent_off_the_order_is_caught_up_within_the_rules():
    assert next_skill(ORDER, (0, 1, 0, 0), 2) == "E"                 # took W first: the order's first entry is still owed
    assert next_skill(ORDER, (1, 1, 1, 0), 4) == "Q"
    assert next_skill(ORDER, (2, 1, 1, 0), 5) == "Q"                 # Q to 3 is legal at 5
    assert next_skill(("Q", "Q", "Q", "W", "E"), (1, 0, 0, 0), 2) == "W"   # Q to 2 is not legal at level 2
    assert next_skill(ORDER, (5, 5, 5, 2), 18) == "R" and next_skill((), (1, 0, 0, 0), 2) in ("Q", "W", "E")


def test_free_ultimates_and_aphelios():
    assert points_available(1, (0, 0, 0, 1), "Karma") == 1 and points_available(1, (1, 0, 0, 1), "Karma") == 0
    assert next_skill(ORDER, (3, 1, 1, 1), 6, "Karma") == "R"
    assert points_available(9, (0, 0, 0, 0), "Aphelios") == 0


def game(level, levels, **kw):
    r = raw(300.0)
    r["activePlayer"].update(level=level, abilities={s: {"abilityLevel": n} for s, n in zip("QWER", levels)})
    r["allPlayers"][0]["level"] = level
    r["allPlayers"][0].update(kw)
    return r


def test_the_marker_frames_the_ability_while_a_point_is_free(qtbot):
    s, marker, session = Settings(), SkillMarker(), GameSession(Settings())
    qtbot.addWidget(marker)
    c = SkillController(s, marker)
    session.on_raw(game(2, (0, 0, 1, 0)), now=1.0)
    assert c.tick(session, CLIENT, True, ORDER) == "Q" and marker.isVisible() and marker.next_slot == "Q"
    assert marker.cell_rect("Q").left() == 0 and marker.cell_rect("R").right() == marker.width()
    assert 1280 - 400 < marker.x() < 1280 and marker.y() > 1200          # over the ability bar, left of centre
    session.on_raw(game(2, (1, 0, 1, 0)), now=2.0)
    assert c.tick(session, CLIENT, True, ORDER) is None and not marker.isVisible()
    assert c.tick(session, CLIENT, True, ORDER, sample=True) is None and marker.isVisible()   # lining it up
    session.on_raw(game(3, (1, 0, 1, 0)), now=3.0)
    assert c.tick(session, CLIENT, False, ORDER) is None and not marker.isVisible()           # alt-tabbed
    s.skill_marker_enabled = False
    assert c.tick(session, CLIENT, True, ORDER) is None
    s.skill_marker_enabled, s.skill_marker_bp, s.skill_marker_scale = True, [1000, 5000], 200
    w = marker.width()
    assert c.tick(session, CLIENT, True, ORDER) == "W" and (marker.x(), marker.y()) == (256, 720) and marker.width() > 1.9 * w
    assert c.tick(session, CLIENT, True, ()) is None                      # no build known: no guess
