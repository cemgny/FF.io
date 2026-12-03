"""The jungler's first clear as numbered stops on the minimap."""

from types import SimpleNamespace

from PySide6.QtGui import QColor, QImage

from lolhelper.config import Settings
from lolhelper.lane.route import CAMPS, ROUTE_UNTIL_S, RouteTracker, remaining, route, route_for
from lolhelper.minimap.geometry import MAP_SIZE, MinimapGeometry
from lolhelper.minimap.mirror import MinimapMirror, frame_image
from lolhelper.minimap.overlay import ROUTE_EDGE, MinimapOverlay

import numpy as np


def snap(team="ORDER", smite=True, t=30.0):
    return SimpleNamespace(game_time=t, active_player=SimpleNamespace(team=team, has_smite=smite))


def test_a_full_clear_from_either_buff_ends_at_the_nearer_scuttle():
    blue = route("ORDER", "blue")
    assert [s.camp for s in blue] == ["blue", "gromp", "wolves", "raptors", "red", "krugs", "scuttle"]
    assert [s.number for s in blue] == [1, 2, 3, 4, 5, 6, 7] and blue[0].label == "Blue"
    assert blue[-1].xy[0] > blue[-1].xy[1]                               # krugs are bot side: the bot river crab
    red = route("ORDER", "red")
    assert [s.camp for s in red][:3] == ["red", "krugs", "raptors"] and red[-1].xy[1] > red[-1].xy[0]   # top river
    chaos = route("CHAOS", "blue")                                       # their krugs are top side: the top crab
    assert chaos[0].xy == CAMPS["CHAOS"]["blue"] and chaos[-1].xy[1] > chaos[-1].xy[0]
    assert route("CHAOS", "red")[-1].xy[0] > route("CHAOS", "red")[-1].xy[1] and route("NOPE") == ()
    assert [s.camp for s in route("ORDER", "sideways")] == [s.camp for s in blue]   # an odd setting: blue start


def test_every_camp_is_in_its_own_teams_jungle():
    for team, camps in CAMPS.items():
        for name, (x, y) in camps.items():
            assert 0 < x < MAP_SIZE and 0 < y < MAP_SIZE
            assert (x + y < MAP_SIZE) == (team == "ORDER"), (team, name)
    for name in CAMPS["ORDER"]:                                          # the map is mirrored through its centre
        (ax, ay), (bx, by) = CAMPS["ORDER"][name], CAMPS["CHAOS"][name]
        assert abs(ax + bx - MAP_SIZE) < 500 and abs(ay + by - MAP_SIZE) < 500, name


def test_only_the_jungler_sees_it_and_only_during_the_first_clear():
    s = Settings()
    assert s.jungle_route_enabled and s.jungle_route_start == "blue"
    assert len(route_for(snap(), s)) == 7 and route_for(snap("CHAOS"), s)[0].xy == CAMPS["CHAOS"]["blue"]
    assert route_for(snap(smite=False), s) == () and route_for(None, s) == ()
    assert route_for(snap(t=ROUTE_UNTIL_S), s) == () and len(route_for(snap(t=ROUTE_UNTIL_S - 1), s)) == 7
    s.jungle_route_start = "red"
    assert route_for(snap(), s)[0].camp == "red"
    s.jungle_route_enabled = False
    assert route_for(snap(), s) == ()
    assert route_for(SimpleNamespace(game_time=5.0, active_player=None), Settings()) == ()


def gold(img, cx, cy, reach=14):
    return sum(1 for x in range(int(cx) - reach, int(cx) + reach) for y in range(int(cy) - reach, int(cy) + reach)
               if img.pixelColor(x, y) == ROUTE_EDGE)


def test_the_overlay_draws_a_numbered_disc_on_every_stop(qtbot):
    overlay = MinimapOverlay()
    qtbot.addWidget(overlay)
    g = MinimapGeometry((0, 0, 460, 460))
    overlay.set_geometry(g)
    img = QImage(460, 460, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    overlay.render(img)
    stops = route("ORDER", "blue")
    assert all(gold(img, *g.map_to_px(*s.xy)) == 0 for s in stops)        # nothing until a route is set
    overlay.set_route(stops)
    img.fill(QColor(0, 0, 0, 0))
    overlay.render(img)
    assert overlay.route == stops and all(gold(img, *g.map_to_px(*s.xy)) > 8 for s in stops)
    assert gold(img, *g.map_to_px(*CAMPS["CHAOS"]["blue"])) == 0          # and none in the other jungle
    overlay.set_route(())
    img.fill(QColor(0, 0, 0, 0))
    overlay.render(img)
    assert all(gold(img, *g.map_to_px(*s.xy)) == 0 for s in stops)


def test_the_mirror_shows_the_same_route(qtbot):
    mirror = MinimapMirror()
    qtbot.addWidget(mirror)
    mirror.setFixedSize(400, 400)
    mirror.set_frame(frame_image(np.zeros((40, 40, 3), dtype=np.uint8)))
    stops = route("CHAOS", "red")
    mirror.set_marks(None, (), stops)
    img = QImage(400, 400, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    mirror.render(img)
    g = MinimapGeometry((0, 0, 400, 400))
    assert all(gold(img, *g.map_to_px(*s.xy)) > 8 for s in stops)


def walk(tracker, stops, steps):
    for clock, where in steps:
        xy = None if where is None else where if isinstance(where, tuple) else CAMPS["ORDER"][where]
        tracker.observe(clock, xy, stops)


def test_a_camp_i_stood_at_and_left_drops_out_and_the_rest_are_numbered_again():
    stops, t = route("ORDER", "blue"), RouteTracker()
    walk(t, stops, [(60, "blue"), (88, "blue"), (92, "blue"), (99, "blue")])     # waiting, then clearing
    assert t.done == frozenset()                                                 # still there: not taken yet
    walk(t, stops, [(101, (3000, 8300))])                                        # walked off toward gromp
    assert t.done == {"blue"}
    left = remaining(stops, t.done)
    assert [(s.number, s.camp) for s in left][:2] == [(1, "gromp"), (2, "wolves")] and len(left) == 6
    s = Settings()
    assert route_for(snap(t=101), s, t.done)[0].camp == "gromp"


def test_passing_by_or_waiting_before_the_spawn_does_not_count():
    stops, t = route("ORDER", "blue"), RouteTracker()
    walk(t, stops, [(30, "blue"), (80, "blue"), (85, (5000, 5000))])             # left before 1:30
    walk(t, stops, [(100, "wolves"), (102, "wolves"), (103, (5000, 6000))])      # 2 s at wolves: walked through
    assert t.done == frozenset()


def test_out_of_order_and_a_lost_icon_and_a_new_game():
    stops, t = route("ORDER", "blue"), RouteTracker()
    walk(t, stops, [(100, "raptors"), (106, "raptors"), (107, "red")])           # started somewhere else
    assert t.done == {"raptors"}
    walk(t, stops, [(108, "red"), (109, None), (114, None), (120, None)])        # seen 1 s, then lost: not taken
    assert t.done == {"raptors"}
    walk(t, stops, [(130, "red"), (136, "red"), (137, None), (150, None)])       # 6 s there, then never seen again
    assert t.done == {"raptors", "red"}
    walk(t, stops, [(200, stops[-1].xy), (209, stops[-1].xy), (212, (9000, 5000))])   # the crab is not up before 3:30
    assert "scuttle" not in t.done
    walk(t, stops, [(215, stops[-1].xy), (221, stops[-1].xy), (222, (9000, 5000))])
    assert "scuttle" in t.done
    t.reset()
    assert t.done == frozenset() and len(remaining(stops, t.done)) == 7
