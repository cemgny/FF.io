from lolhelper.config import Settings
from lolhelper.lane.controller import LaneController
from lolhelper.lane.minions import MinionDot
from lolhelper.minimap.detect import Sighting
from lolhelper.minimap.tracker import JunglerView
from lolhelper.session import GameSession
from tests.helpers import raw

MID = lambda f: (2300 + f * 10200, 2300 + f * 10200)  # noqa: E731


class FakeHud:
    def __init__(self):
        self.views, self.placed = [], []

    def set_view(self, v):
        self.views.append(v)

    def place_above(self, pos, px, client):
        self.placed.append(pos)


class FakeStatic:
    def item_cost(self, i):
        return {3071: 3000, 3044: 1100, 3067: 800, 1037: 875}.get(i, 0)

    def item_components(self, i):
        return {3071: (3044, 3067, 1037)}.get(i, ())

    def item_name(self, i):
        return {3044: "Phage", 3071: "Black Cleaver"}.get(i, f"#{i}")


def game(position="MIDDLE", t=300.0, gold=1150.0, hp=1.0, enemy_mid_pos="MIDDLE"):
    r = raw(t, extra_events=[{"EventName": "MinionsSpawning", "EventTime": 30.0}])
    r["allPlayers"][0]["position"] = position         # A1 = me (ORDER)
    r["allPlayers"][5]["position"] = enemy_mid_pos     # B1 = enemy mid
    r["allPlayers"][5]["championName"] = "Zed"
    r["allPlayers"][5]["rawChampionName"] = "game_character_displayname_Zed"
    r["activePlayer"]["currentGold"] = gold
    r["activePlayer"]["championStats"] = {"currentHealth": 1000 * hp, "maxHealth": 1000.0}
    return r


def make(settings=None, jungler=None):
    s = settings or Settings()
    hud, alerts, sounds = FakeHud(), [], []
    c = LaneController(
        s, hud, FakeStatic(),
        profile_loader=lambda key, position: ("MID", (3071,)),
        jungler_view=lambda clock: jungler,
        show_alert=alerts.append, play_sound=sounds.append, run_async=lambda fn: fn(),
    )
    return c, hud, alerts, sounds


def feed(c, raw_game, now, front=True):
    session = GameSession(Settings())
    session.on_raw(raw_game, now=now)
    c.on_raw(session, now, lol_in_front=front, anchor=(1000, 800, 44, (0, 0, 2560, 1440)))
    return session


def test_mid_laner_gets_wave_push_and_item_hints():
    c, hud, _, _ = make(jungler=JunglerView("dead", "Graves", None, 0, 0))
    feed(c, game(), now=10.0)
    c.on_sightings(10.0, [Sighting("Zed", "CHAOS", MID(0.55), 0.95)])
    c.on_minions(10.0, [MinionDot(MID(0.66), "ORDER"), MinionDot(MID(0.64), "ORDER")])
    c.tick(10.0)
    v = hud.views[-1]
    assert v.lane == "MID" and v.wave_eta is not None
    assert v.push == "SAFE"
    assert v.advice[0] == "BACK" and "Phage" in v.advice[1]
    assert hud.placed[-1] == (1000, 800)


def test_hidden_for_junglers_and_when_lol_is_not_in_front():
    c, hud, _, _ = make()
    feed(c, game(position="JUNGLE"), now=10.0)
    c.tick(10.0)
    assert hud.views[-1] is None
    c, hud, _, _ = make()
    feed(c, game(), now=10.0, front=False)
    c.tick(10.0)
    assert hud.views[-1] is None


def test_disabled_setting_hides_hud():
    c, hud, _, _ = make(Settings(lane_hud_enabled=False))
    feed(c, game(), now=10.0)
    c.tick(10.0)
    assert hud.views[-1] is None


def test_miss_alert_and_sound():
    c, _, alerts, sounds = make(Settings(miss_unseen_s=10.0))
    session = feed(c, game(t=300.0), now=100.0)
    ally = Sighting("ChampA1", "ORDER", MID(0.33), 0.95)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.5), 0.95), ally])
    t = 100.0
    while t < 109.0:  # last frame at 109.5: 9.5 s unseen
        t += 0.5
        session.on_raw(game(t=300.0 + (t - 100.0)), now=t)
        c.on_sightings(t, [ally])
    assert alerts == []
    while t < 111.0:
        t += 0.5
        session.on_raw(game(t=300.0 + (t - 100.0)), now=t)
        c.on_sightings(t, [ally])
    assert [a.text for a in alerts] == ["MID MISSING"] and len(sounds) == 1


def test_miss_alerts_can_be_turned_off():
    c, _, alerts, _ = make(Settings(miss_alerts_enabled=False))
    session = feed(c, game(t=300.0), now=100.0)
    ally = Sighting("ChampA1", "ORDER", MID(0.33), 0.95)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.5), 0.95), ally])
    for i in range(1, 31):
        session.on_raw(game(t=300.0 + i * 0.5), now=100.0 + i * 0.5)
        c.on_sightings(100.0 + i * 0.5, [ally])
    assert alerts == []


def test_miss_alerts_for_every_lane_even_as_jungler():
    c, hud, alerts, _ = make(Settings(miss_unseen_s=10.0))
    session = feed(c, game(position="JUNGLE", t=300.0, enemy_mid_pos="TOP"), now=100.0)   # B1 (Zed) plays TOP
    ally = Sighting("ChampA2", "ORDER", (1100.0, 6500.0), 0.95)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", (1100.0, 9000.0), 0.95), ally])
    t = 100.0
    while t < 111.0:
        t += 0.5
        session.on_raw(game(position="JUNGLE", t=300.0 + (t - 100.0), enemy_mid_pos="TOP"), now=t)
        c.on_sightings(t, [ally])
    assert [a.text for a in alerts] == ["TOP MISSING"]
    c.tick(t)
    assert hud.views[-1] is None  # no lane HUD for a jungler, but the alert still came


def test_no_miss_alerts_from_frames_taken_while_alt_tabbed():
    c, _, alerts, _ = make()
    session = feed(c, game(t=300.0), now=100.0)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.5), 0.95), Sighting("ChampA1", "ORDER", MID(0.45), 0.95)])
    for t in range(101, 125):
        session.on_raw(game(t=300.0 + (t - 100.0)), now=float(t))
        c.on_raw(session, float(t), lol_in_front=False, anchor=(1000, 800, 44, (0, 0, 2560, 1440)))
        c.on_sightings(float(t), [])                      # the capture shows another app
    assert alerts == []


def test_re_enabling_miss_alerts_does_not_burst():
    s = Settings(miss_alerts_enabled=False)
    c, _, alerts, _ = make(s)
    session = feed(c, game(t=300.0), now=100.0)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.5), 0.95), Sighting("ChampA1", "ORDER", MID(0.45), 0.95)])
    for t in range(101, 116):
        session.on_raw(game(t=300.0 + (t - 100.0)), now=float(t))
        c.on_sightings(float(t), [Sighting("ChampA1", "ORDER", MID(0.45), 0.95)])
    s.miss_alerts_enabled = True
    session.on_raw(game(t=316.0), now=116.0)
    c.on_sightings(116.0, [Sighting("ChampA1", "ORDER", MID(0.45), 0.95)])
    assert alerts == []   # it went missing while alerts were off: no stale alert on re-enable


def test_old_minion_frames_are_not_used():
    c, hud, _, _ = make(jungler=JunglerView("dead", "Graves", None, 0, 0))
    feed(c, game(), now=10.0)
    c.on_sightings(10.0, [Sighting("Zed", "CHAOS", MID(0.55), 0.95)])
    c.on_minions(10.0, [MinionDot(MID(0.7), "ORDER")])
    c.tick(14.0)                                   # 4 s without fresh minion data
    assert hud.views[-1].push is None


def test_push_state_must_hold_before_the_hud_changes():
    c, hud, _, _ = make(jungler=JunglerView("dead", "Graves", None, 0, 0))
    feed(c, game(), now=10.0)
    c.on_sightings(10.0, [Sighting("Zed", "CHAOS", MID(0.55), 0.95)])
    pushing = [MinionDot(MID(0.66), "ORDER"), MinionDot(MID(0.64), "ORDER")]
    even = [MinionDot(MID(0.45), "ORDER"), MinionDot(MID(0.5), "CHAOS")]
    c.on_minions(10.0, pushing)
    c.tick(10.0)
    assert hud.views[-1].push == "SAFE"
    c.on_minions(11.0, even)
    c.tick(11.0)
    assert hud.views[-1].push == "SAFE"      # a one-second blip does not flip the read
    c.on_minions(12.0, pushing)
    c.tick(12.0)
    c.on_minions(13.0, even)
    c.on_sightings(13.0, [Sighting("Zed", "CHAOS", MID(0.55), 0.95)])
    c.tick(13.0)
    c.on_minions(15.6, even)
    c.on_sightings(15.6, [Sighting("Zed", "CHAOS", MID(0.55), 0.95)])
    c.tick(15.6)
    assert hud.views[-1].push == "EVEN"      # held for 2.5 s


def test_no_advice_while_dead_or_before_1_30():
    c, hud, _, _ = make(jungler=JunglerView("dead", "Graves", None, 0, 0))
    r = game(hp=0.0)
    r["allPlayers"][0]["isDead"] = True
    feed(c, r, now=10.0)
    c.tick(10.0)
    assert hud.views[-1].advice is None
    c, hud, _, _ = make()
    feed(c, game(t=60.0), now=10.0)
    c.tick(10.0)
    assert hud.views[-1].advice is None


def test_no_back_in_our_base():
    c, hud, _, _ = make(jungler=JunglerView("dead", "Graves", None, 0, 0))
    feed(c, game(hp=0.2), now=10.0)
    c.on_sightings(10.0, [Sighting("ChampA1", "ORDER", (900.0, 900.0), 0.95)])   # me, in our fountain
    c.tick(10.0)
    assert hud.views[-1].advice is None or hud.views[-1].advice[0] != "BACK"


def test_profile_uses_the_real_position_from_the_game():
    calls = []
    s = Settings()
    c = LaneController(s, FakeHud(), FakeStatic(), profile_loader=lambda key, pos: calls.append((key, pos)) or ("MID", ()),
                       jungler_view=lambda clock: None, show_alert=lambda a: None, play_sound=lambda a: None,
                       run_async=lambda fn: fn())
    feed(c, game(position="BOTTOM"), now=10.0)
    assert calls == [("ChampA1", "ADC")]
    feed(c, game(position=""), now=11.0)       # Practice Tool: no position → main role
    assert calls[-1] == ("ChampA1", None)


class FakeDots:
    def __init__(self):
        self.states, self.placed, self.waves, self.ganks = [], [], [], []

    def set_states(self, s, waves=None, gank=frozenset(), leads=None):
        self.states.append(s)
        self.waves.append(waves)
        self.ganks.append(gank)
        self.leads = leads

    def place_beside(self, pos, px, client, beside_tiles):
        self.placed.append((pos, px, beside_tiles))


def make_with_dots(settings=None, jungler=None):
    s = settings or Settings()
    dots = FakeDots()
    c = LaneController(
        s, FakeHud(), FakeStatic(),
        profile_loader=lambda key, position: ("MID", (3071,)),
        jungler_view=lambda clock: jungler,
        show_alert=lambda a: None, play_sound=lambda a: None, run_async=lambda fn: fn(), dots=dots,
    )
    return c, dots


def test_status_dots_for_every_role_even_as_jungler():
    c, dots = make_with_dots(jungler=JunglerView("seen", "Graves", (7000.0, 7000.0), 3.0, 1140.0))
    feed(c, game(position="JUNGLE", t=300.0), now=100.0)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.5), 0.95)])
    c.tick(100.2)
    assert dots.states[-1] == (("TOP", "none"), ("JNG", "ok"), ("MID", "ok"), ("BOT", "none"), ("SUP", "none"))
    assert dots.placed[-1] == ((1000, 800), 44, True)


def test_status_dot_is_red_when_the_enemy_is_dead():
    c, dots = make_with_dots()
    r = game(t=300.0)
    r["allPlayers"][5]["isDead"] = True
    feed(c, r, now=100.0)
    c.tick(100.0)
    assert dict(dots.states[-1])["MID"] == "dead"


def test_status_dots_hidden_when_off_or_alt_tabbed():
    c, dots = make_with_dots(Settings(lane_dots_enabled=False))
    feed(c, game(t=300.0), now=100.0)
    c.tick(100.0)
    assert dots.states[-1] is None
    c, dots = make_with_dots()
    feed(c, game(t=300.0), now=100.0, front=False)
    c.tick(100.0)
    assert dots.states[-1] is None


PUSHED_MID = [MinionDot(MID(0.30), "CHAOS"), MinionDot(MID(0.33), "CHAOS"), MinionDot(MID(0.27), "ORDER")]


def test_gank_call_for_a_jungler_when_mid_is_pushed_in():
    c, dots = make_with_dots(jungler=JunglerView("seen", "Graves", (7000.0, 7000.0), 3.0, 1140.0))
    feed(c, game(position="JUNGLE", t=300.0), now=100.0)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.32), 0.95)])
    c.on_minions(100.0, PUSHED_MID)
    c.tick(100.2)
    assert dots.ganks[-1] == frozenset({"MID"})
    assert dots.waves[-1]["MID"] < 0.4 and dots.waves[-1]["TOP"] is None


def test_no_gank_call_while_the_laner_is_missing():
    c, dots = make_with_dots(jungler=JunglerView("seen", "Graves", (7000.0, 7000.0), 3.0, 1140.0))
    feed(c, game(position="JUNGLE", t=300.0), now=100.0)
    c.on_minions(100.0, PUSHED_MID)            # Zed never seen in lane
    c.tick(100.2)
    assert dots.ganks[-1] == frozenset()


def test_laners_get_wave_bars_but_no_gank_calls():
    c, dots = make_with_dots()
    feed(c, game(t=300.0), now=100.0)          # I play mid
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.32), 0.95)])
    c.on_minions(100.0, PUSHED_MID)
    c.tick(100.2)
    assert dots.ganks[-1] == frozenset() and dots.waves[-1]["MID"] < 0.4


def test_no_wave_bars_from_old_minion_frames():
    c, dots = make_with_dots()
    feed(c, game(t=300.0), now=100.0)
    c.on_minions(100.0, PUSHED_MID)
    c.tick(103.0)
    assert all(v is None for v in dots.waves[-1].values())


BOT = lambda f: (2600 + f * 22200, 1100.0) if f <= 0.5 else (13700.0, 1100 + (f - 0.5) * 22200)  # noqa: E731
PUSHED_BOT = [MinionDot(BOT(0.30), "CHAOS"), MinionDot(BOT(0.27), "ORDER")]


def bot_game(t):
    r = game(position="JUNGLE", t=t)
    for i, pos, name in ((6, "BOTTOM", "Jinx"), (7, "UTILITY", "Lulu")):
        r["allPlayers"][i].update(position=pos, championName=name, rawChampionName=f"game_character_displayname_{name}")
    return r


def test_bot_gank_ignores_an_unseen_support_but_not_a_missing_one():
    c, dots = make_with_dots(jungler=JunglerView("seen", "Graves", (7000.0, 7000.0), 3.0, 1140.0))
    session = feed(c, bot_game(300.0), now=100.0)
    c.on_sightings(100.0, [Sighting("Jinx", "CHAOS", BOT(0.31), 0.95)])
    c.on_minions(100.0, PUSHED_BOT)
    c.tick(100.2)
    assert dict(dots.states[-1])["SUP"] == "none" and "BOT" in dots.ganks[-1]    # never seen: no blocker
    c.on_sightings(100.5, [Sighting("Jinx", "CHAOS", BOT(0.31), 0.95), Sighting("Lulu", "CHAOS", BOT(0.45), 0.95)])
    t = 100.5
    while t < 111.0:
        t += 0.5
        session.on_raw(bot_game(300.0 + (t - 100.0)), now=t)
        c.on_sightings(t, [Sighting("Jinx", "CHAOS", BOT(0.31), 0.95)])           # Lulu left the lane
        c.on_minions(t, PUSHED_BOT)
    c.tick(t)
    assert dict(dots.states[-1])["SUP"] == "miss" and "BOT" not in dots.ganks[-1]


def test_miss_time_changed_during_a_game_applies_at_once():
    s = Settings(miss_unseen_s=10.0)
    c, _, alerts, _ = make(s)
    session = feed(c, game(t=300.0), now=100.0)
    ally = Sighting("ChampA1", "ORDER", MID(0.33), 0.95)
    c.on_sightings(100.0, [Sighting("Zed", "CHAOS", MID(0.5), 0.95), ally])
    s.miss_unseen_s = 5.0                                       # changed in the gear panel mid-game
    t = 100.0
    while t < 106.0:
        t += 0.5
        session.on_raw(game(t=300.0 + (t - 100.0)), now=t)
        c.on_sightings(t, [ally])
    assert [a.text for a in alerts] == ["MID MISSING"]



def test_status_dots_carry_each_roles_lead():
    from lolhelper.lane.state import LaneLead

    c, dots = make_with_dots()
    r = game(t=300.0)                                          # I play mid against Zed
    r["allPlayers"][0].update(level=3, items=[{"itemID": 3071}])
    feed(c, r, now=100.0)
    c.tick(100.0)
    assert dots.leads == {"MID": LaneLead(2.0, 3000)}          # roles without a position on both sides are left out
