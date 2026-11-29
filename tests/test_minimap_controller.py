import numpy as np

from lolhelper.config import Settings
from lolhelper.minimap.calibrate import DEFAULT_MINIMAP_BP
from lolhelper.minimap.controller import MinimapController
from lolhelper.minimap.detect import Sighting
from lolhelper.minimap.tracker import JunglerTracker
from lolhelper.session import GameSession

CLIENT = (0, 0, 5120, 1440)


class FakeStore:
    def __init__(self, missing=()):
        self.missing, self.calls = set(missing), []

    def icons(self, key, skin):
        self.calls.append((key, skin))
        return [] if key in self.missing else [np.zeros((8, 8, 3), np.uint8)]


class FakeWorker:
    def __init__(self):
        self.geoms, self.targets = [], []

    def set_geometry(self, g):
        self.geoms.append(g)

    def set_targets(self, team, enemy_t, ally_t):
        self.targets.append((team, set(enemy_t), set(ally_t)))


class FakeOverlay:
    def __init__(self):
        self.geoms, self.views = [], []

    def set_geometry(self, g):
        self.geoms.append(g)

    def set_view(self, v):
        self.views.append(v)


def make(settings=None, store=None):
    s = settings or Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP))
    session = GameSession(s)
    parts = dict(worker=FakeWorker(), overlay=FakeOverlay(), store=store or FakeStore())
    tracker = JunglerTracker(s.jungler_speed, s.jungler_unknown_fraction)
    c = MinimapController(s, parts["store"], parts["worker"], tracker, parts["overlay"], run_async=lambda fn: fn())
    return c, session, parts, tracker


def test_new_roster_loads_icons_and_targets_enemy_team(midgame):
    c, session, parts, tracker = make()
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    team, enemies, allies = parts["worker"].targets[-1]
    assert team == "CHAOS" and enemies == {"Graves", "Zed"} and allies == {"LeeSin", "Ahri"}
    assert tracker.view(700).champion_key == "Graves"
    assert parts["worker"].geoms[-1] is not None and parts["overlay"].geoms[-1] is not None


def test_same_roster_is_loaded_once(midgame):
    store = FakeStore()
    c, session, parts, _ = make(store=store)
    for t in (1.0, 1.5, 2.0):
        session.on_raw(midgame, now=t)
        c.on_raw(session, CLIENT, now=t)
    assert len(parts["worker"].targets) == 1 and len(store.calls) == 4


def test_missing_icon_is_left_out(midgame):
    c, session, parts, _ = make(store=FakeStore(missing={"Zed"}))
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    assert parts["worker"].targets[-1][1] == {"Graves"}


def test_no_calibration_hides_overlay_and_flags_need(midgame):
    c, session, parts, _ = make(settings=Settings(minimap_rect_bp=[]))
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    assert parts["overlay"].geoms[-1] is None and parts["worker"].geoms[-1] is None
    assert c.needs_calibration


def test_tracking_disabled_hides_everything(midgame):
    s = Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP), minimap_tracking_enabled=False)
    c, session, parts, _ = make(settings=s)
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    c.tick(now=1.2)
    assert parts["overlay"].geoms[-1] is None and parts["overlay"].views[-1] is None


def test_sightings_feed_tracker_with_game_clock(midgame):
    c, session, parts, tracker = make()
    session.on_raw(midgame, now=10.0)  # gameTime 700
    c.on_raw(session, CLIENT, now=10.0)
    c.on_sightings(10.33, [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)])
    c.on_sightings(10.5, [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)])  # confirmed by a 2nd frame
    c.tick(now=13.0)  # game clock capped at 702
    v = parts["overlay"].views[-1]
    assert v.status == "seen" and v.pos == (5000.0, 5000.0)


def test_game_over_hides_overlay(midgame):
    c, session, parts, _ = make()
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    for i in range(6):
        session.on_raw(None, now=2.0 + i)
    c.on_raw(session, CLIENT, now=8.0)
    assert parts["overlay"].geoms[-1] is None and parts["worker"].geoms[-1] is None


def test_missing_icon_is_retried_during_the_game(midgame):
    store = FakeStore(missing={"Graves"})
    c, session, parts, tracker = make(store=store)
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    assert parts["worker"].targets[-1][1] == {"Zed"}
    store.missing.clear()  # the CDN answers again
    session.on_raw(midgame, now=20.0)
    c.on_raw(session, CLIENT, now=20.0)
    assert len(parts["worker"].targets) == 1  # not yet: retry waits
    session.on_raw(midgame, now=40.0)
    c.on_raw(session, CLIENT, now=40.0)
    assert parts["worker"].targets[-1][1] == {"Graves", "Zed"}


def test_overlay_hidden_while_lol_is_not_in_front(midgame):
    c, session, parts, _ = make()
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0, lol_in_front=False)
    assert parts["overlay"].geoms[-1] is None
    assert parts["worker"].geoms[-1] is not None  # keep tracking while alt-tabbed


def test_next_game_with_same_jungler_starts_clean(midgame):
    c, session, parts, tracker = make()
    session.on_raw(midgame, now=1.0)
    c.on_raw(session, CLIENT, now=1.0)
    c.on_sightings(1.2, [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)])
    c.on_sightings(1.4, [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)])
    for i in range(6):  # game over
        session.on_raw(None, now=2.0 + i)
        c.on_raw(session, CLIENT, now=2.0 + i)
    session.on_raw(midgame, now=60.0)  # same ten champions again
    c.on_raw(session, CLIENT, now=60.0)
    assert tracker.view(700).status == "never"


def test_jungler_coming_into_view_plays_caution_once_per_appearance(midgame):
    spotted = []
    s = Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP))
    session = GameSession(s)
    tracker = JunglerTracker(s.jungler_speed, s.jungler_unknown_fraction)
    c = MinimapController(s, FakeStore(), FakeWorker(), tracker, FakeOverlay(), run_async=lambda fn: fn(),
                          on_jungler_spotted=lambda: spotted.append(1))
    session.on_raw(midgame, now=10.0)
    c.on_raw(session, CLIENT, now=10.0)
    g = lambda t: [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)]  # noqa: E731
    c.on_sightings(10.1, g(0))
    c.on_sightings(10.3, g(0))
    c.tick(now=10.4)
    assert spotted == [1]
    c.tick(now=11.5)                       # still the same appearance (or just faded): no repeat
    c.on_sightings(11.6, g(0))
    c.tick(now=11.7)
    assert spotted == [1]
    c.tick(now=12.5)


def test_caution_needs_the_jungler_to_have_been_out_of_sight(midgame):
    spotted = []
    s = Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP))
    session = GameSession(s)
    tracker = JunglerTracker(s.jungler_speed, s.jungler_unknown_fraction)
    c = MinimapController(s, FakeStore(), FakeWorker(), tracker, FakeOverlay(), run_async=lambda fn: fn(),
                          on_jungler_spotted=lambda: spotted.append(1))
    session.on_raw(midgame, now=10.0)
    c.on_raw(session, CLIENT, now=10.0)
    sight = [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)]
    c.on_sightings(10.1, sight)
    c.on_sightings(10.3, sight)
    c.tick(now=10.4)
    session.on_raw(midgame, now=25.0)       # 15 s of fog later it shows up again
    c.on_raw(session, CLIENT, now=25.0)
    c.on_sightings(25.1, sight)
    c.on_sightings(25.3, sight)
    c.tick(now=25.4)
    assert spotted == [1, 1]


def test_caution_respects_the_setting(midgame):
    spotted = []
    s = Settings(minimap_rect_bp=list(DEFAULT_MINIMAP_BP), jungler_sound_enabled=False)
    session = GameSession(s)
    tracker = JunglerTracker(s.jungler_speed, s.jungler_unknown_fraction)
    c = MinimapController(s, FakeStore(), FakeWorker(), tracker, FakeOverlay(), run_async=lambda fn: fn(),
                          on_jungler_spotted=lambda: spotted.append(1))
    session.on_raw(midgame, now=10.0)
    c.on_raw(session, CLIENT, now=10.0)
    sight = [Sighting("Graves", "CHAOS", (5000.0, 5000.0), 0.95)]
    c.on_sightings(10.1, sight)
    c.on_sightings(10.3, sight)
    c.tick(now=10.4)
    assert spotted == []
