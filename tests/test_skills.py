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


def test_the_marker_points_at_the_ability_while_a_point_is_free(qtbot):
    s, marker, session = Settings(), SkillMarker(), GameSession(Settings())
    qtbot.addWidget(marker)
    c = SkillController(s, marker)
    session.on_raw(game(2, (0, 0, 1, 0)), now=1.0)
    assert c.tick(session, CLIENT, True, ORDER) == "Q" and marker.isVisible() and marker.next_slot == "Q"
    assert marker.cell_rect("Q").left() == 0 and abs(marker.cell_rect("R").right() - marker.width()) < 1
    assert 1280 - 400 < marker.x() < 1280 and marker.y() > 1150          # over the ability bar, left of centre
    session.on_raw(game(2, (1, 0, 1, 0)), now=2.0)
    assert c.tick(session, CLIENT, True, ORDER) is None and not marker.isVisible()
    assert c.tick(session, CLIENT, True, ORDER, sample=True) is None and marker.isVisible()   # lining it up
    session.on_raw(game(3, (1, 0, 1, 0)), now=3.0)
    assert c.tick(session, CLIENT, False, ORDER) is None and not marker.isVisible()           # alt-tabbed
    s.skill_marker_enabled = False
    assert c.tick(session, CLIENT, True, ORDER) is None
    s.skill_marker_enabled, s.skill_arrow_bp, s.skill_arrow_scale = True, [1000, 5000], 200
    w = marker.width()
    assert c.tick(session, CLIENT, True, ORDER) == "W" and (marker.x(), marker.y()) == (256, 720) and marker.width() > 1.9 * w
    assert c.tick(session, CLIENT, True, ()) is None                      # no build known: no guess


def test_the_strip_fits_the_games_abilities_at_hud_scale_100(qtbot):
    marker = SkillMarker()
    qtbot.addWidget(marker)
    for client in ((0, 0, 5120, 1440), (0, 0, 2560, 1440)):
        marker.place(client, [])
        centre = client[2] / 2
        for i, slot in enumerate("QWER"):          # measured: 78 px squares, 88.7 px apart, Q 309 px left of the centre
            r, a = marker.cell_rect(slot), marker.arrow(slot).boundingRect()
            assert abs(marker.x() + r.left() - (centre - 309 + 88.7 * i)) < 1 and abs(marker.y() + r.top() - 1267) < 1
            assert abs(a.center().x() - r.center().x()) < 0.5 and 0 <= a.top() and a.bottom() < r.top()
    marker.place((0, 0, 1920, 1080), [])
    assert abs(marker.cell_rect("Q").width() - 58.5) < 0.1


def test_the_overlay_size_does_not_move_the_arrow_off_the_abilities(qtbot):
    s, marker, session = Settings(overlay_scale=150), SkillMarker(), GameSession(Settings())
    qtbot.addWidget(marker)
    session.on_raw(game(2, (0, 0, 1, 0)), now=1.0)
    SkillController(s, marker).tick(session, CLIENT, True, ORDER)
    assert abs(marker.cell_rect("Q").width() - 78) < 0.1
    marker.grab()
