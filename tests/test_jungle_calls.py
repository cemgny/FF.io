from lolhelper.lane.jungle import JungleView, jungle_call, map_half, map_side
from lolhelper.minimap.tracker import JunglerView

TOP_LANE = (1100.0, 9000.0)          # on the top lane, ORDER's half
BOT_LANE = (9000.0, 1100.0)
THEIR_TOP_JUNGLE = (7600.0, 11200.0)  # CHAOS's red-buff side
OUR_BOT_JUNGLE = (7400.0, 3900.0)     # ORDER's red-buff side
MID_LANE = (7400.0, 7400.0)


def seen(pos, ago=3.0, status="seen"):
    return JunglerView(status, "LeeSin", pos, ago, 400.0 * ago)


def test_sides_and_halves_of_the_map():
    assert map_side(TOP_LANE) == "TOP" and map_side(BOT_LANE) == "BOT" and map_side(MID_LANE) == "MID"
    assert map_half(OUR_BOT_JUNGLE) == "ORDER" and map_half(THEIR_TOP_JUNGLE) == "CHAOS"
    assert map_half((7400.0, 7470.0)) is None   # the river


def test_a_top_gank_opens_their_bot_side():
    call = jungle_call(seen(TOP_LANE), "ORDER", 400.0)
    assert call == JungleView("INVADE THEIR BOT SIDE", "go", "jungler ganking top 3s ago · blue, gromp, wolves")


def test_the_camps_named_are_the_enemy_teams_own():
    call = jungle_call(seen(BOT_LANE), "CHAOS", 400.0)   # I am red side: ORDER's top side is their blue side
    assert call.headline == "INVADE THEIR TOP SIDE" and call.detail.endswith("blue, gromp, wolves")
    call = jungle_call(seen(TOP_LANE), "CHAOS", 400.0)
    assert call.headline == "INVADE THEIR BOT SIDE" and call.detail.endswith("red, krugs, raptors")


def test_farming_their_own_top_side_also_opens_the_bot_side():
    call = jungle_call(seen(THEIR_TOP_JUNGLE, status="visible", ago=0.2), "ORDER", 400.0)
    assert call.headline == "INVADE THEIR BOT SIDE" and "top side 0s ago" in call.detail


def test_jungler_in_my_jungle_is_a_warning_not_an_invite():
    call = jungle_call(seen(OUR_BOT_JUNGLE), "ORDER", 400.0)
    assert call.tone == "danger" and call.headline == "JUNGLER IN YOUR BOT JUNGLE"
    assert "their top side" in call.detail


def test_mid_leaves_no_side_open():
    call = jungle_call(seen(MID_LANE), "ORDER", 400.0)
    assert call.tone == "info" and call.headline == "JUNGLER MID" and "ganking mid" in call.detail


def test_an_old_sighting_is_only_information():
    call = jungle_call(seen(TOP_LANE, ago=22.0), "ORDER", 400.0)
    assert call.tone == "info" and call.headline == "JUNGLER LAST SEEN TOP SIDE" and "22s ago" in call.detail


def test_dead_jungler_opens_everything_when_the_timer_is_long_enough():
    dead = JunglerView("dead", "LeeSin", TOP_LANE, 0.0, 0.0)
    assert jungle_call(dead, "ORDER", 900.0, respawn_s=31.4).headline == "INVADE · JUNGLER DEAD 31s"
    assert jungle_call(dead, "ORDER", 900.0, respawn_s=5.0) is None


def test_quiet_before_the_camps_spawn_and_when_nothing_is_known():
    assert jungle_call(seen(TOP_LANE), "ORDER", 60.0) is None
    assert jungle_call(JunglerView("never", "LeeSin", None, 0.0, 0.0), "ORDER", 400.0) is None
    assert jungle_call(None, "ORDER", 400.0) is None
    unknown = jungle_call(seen(TOP_LANE, ago=60.0, status="unknown"), "ORDER", 400.0)
    assert unknown.tone == "info" and unknown.headline == "JUNGLER NOT SEEN"


def test_the_hud_draws_a_jungle_call(qtbot):
    from PySide6.QtGui import QColor, QImage

    from lolhelper.lane.hud import LaneHud

    hud = LaneHud()
    qtbot.addWidget(hud)
    hud.set_view(JungleView("INVADE THEIR BOT SIDE", "go", "jungler ganking top 3s ago · blue, gromp, wolves"))
    img = QImage(hud.width(), hud.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    hud.render(img)
    assert hud.last_texts == ["INVADE THEIR BOT SIDE", "jungler ganking top 3s ago · blue, gromp, wolves"]


def test_controller_shows_the_call_to_a_jungler_only():
    from lolhelper.config import Settings
    from lolhelper.lane.controller import LaneController
    from lolhelper.session import GameSession
    from tests.helpers import raw
    from tests.test_lane_controller import FakeHud, FakeStatic

    def run(position, settings=None, smite=False):
        s = settings or Settings()
        r = raw(400.0, extra_events=[{"EventName": "MinionsSpawning", "EventTime": 30.0}])
        r["allPlayers"][0]["position"] = position
        if smite:
            r["allPlayers"][0]["summonerSpells"] = {"summonerSpellOne": {"displayName": "Smite"},
                                                    "summonerSpellTwo": {"displayName": "Flash"}}
        session = GameSession(s)
        session.on_raw(r, now=10.0)
        hud = FakeHud()
        c = LaneController(s, hud, FakeStatic(), profile_loader=lambda key, pos: (None, ()),
                           jungler_view=lambda clock: seen(TOP_LANE), show_alert=lambda a: None,
                           play_sound=lambda a: None, run_async=lambda fn: fn())
        c.on_raw(session, 10.0, lol_in_front=True, anchor=(1000, 800, 44, (0, 0, 2560, 1440)))
        c.tick(10.0)
        return hud.views[-1]

    assert isinstance(run("JUNGLE"), JungleView) and run("JUNGLE").headline == "INVADE THEIR BOT SIDE"
    assert run("JUNGLE", Settings(jungle_calls_enabled=False)) is None
    assert not isinstance(run("MIDDLE"), JungleView)
