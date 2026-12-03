"""The 10:00 and 20:00 check in the feed."""

from types import SimpleNamespace

from lolhelper.benchmark import LiveBenchmark, lines, opponent_of, role_of, target_cs
from lolhelper.config import Settings
from lolhelper.postgame.history import Record, average_cs
from lolhelper.snapshot import GameSnapshot, Player, parse_snapshot


def player(name, team, position, cs, items=(), smite=False, champion=None):
    return Player(riot_id=name, game_name=name, summoner_name=name, champion=champion or name, team=team,
                  position=position, level=6, is_dead=False, respawn_timer=0.0, item_ids=tuple(items), has_smite=smite,
                  cs=cs)


def snap(t=600.0, my_cs=58, their_cs=50):
    players = (player("Me", "ORDER", "JUNGLE", my_cs, (1, 2), smite=True, champion="Graves"),
               player("Mid", "ORDER", "MIDDLE", 70), player("Lee", "CHAOS", "", their_cs, (1,), smite=True, champion="Lee Sin"),
               player("Ahri", "CHAOS", "MIDDLE", 66))
    return GameSnapshot(game_time=t, game_mode="CLASSIC", map_number=11, active_name="Me", current_gold=0.0,
                        players=players, events=())


class Static:
    def item_cost(self, i):
        return {1: 1000, 2: 450}.get(i, 0)


class Session:
    def __init__(self, s, state="active"):
        self.snapshot, self.state = s, state

    def game_clock(self, now):
        return self.snapshot.game_time if self.snapshot else None


def test_targets_rise_with_rank_and_supports_get_none():
    assert target_cs("MID", "GOLD", 600.0) == 62 and target_cs("MID", "diamond", 600.0) > 62 > target_cs("MID", "IRON", 600.0)
    assert target_cs("JUNGLE", "GOLD", 600.0) < target_cs("MID", "GOLD", 600.0) < target_cs("MID", "GOLD", 1200.0)
    assert target_cs("SUPPORT", "GOLD", 600.0) is None and target_cs("MID", "GOLD", 900.0) is None
    assert target_cs("ADC", "", 600.0) == target_cs("ADC", "WOOD", 600.0) == target_cs("ADC", "GOLD", 600.0)


def test_the_opponent_is_the_enemy_in_my_role():
    s = snap()
    me = s.active_player
    assert role_of(me) == "JUNGLE" and opponent_of(s, me).champion == "Lee Sin"      # smite against smite
    mid = s.players[1]
    assert role_of(mid) == "MID" and opponent_of(s, mid).champion == "Ahri"


def test_the_rows_say_cs_target_average_opponent_and_item_gold():
    rows = lines(snap(), 600.0, Static(), "PLATINUM", 54.4)
    assert rows[0] == ("10:00 check · CS", "58 CS · target 56 (Platinum) · your average 54 · Lee Sin 50")
    assert rows[1] == ("10:00 check · items", "1,450g · Lee Sin 1,000g (+450)")
    assert lines(snap(), 1200.0, Static())[0][1].startswith("58 CS · target 108 · Lee Sin 50")   # unranked: no label


def test_each_check_shows_once_at_its_time_and_not_when_late_or_off():
    shown, s = [], Settings()
    b = LiveBenchmark(s, Static(), lambda title, text: shown.append(title), lambda: "GOLD")
    assert b.tick(Session(snap(599.0)), 0, True) == [] and not shown
    assert len(b.tick(Session(snap(601.0)), 0, True)) == 2 and len(shown) == 2
    assert b.tick(Session(snap(605.0)), 0, True) == [] and len(shown) == 2
    assert len(b.tick(Session(snap(1201.0)), 0, True)) == 2 and len(shown) == 4
    b.tick(Session(None, "idle"), 0, True)                                  # next game
    assert b.tick(Session(snap(900.0)), 0, True) == [] and len(shown) == 4  # joined at 15:00: the 10:00 check is stale
    b.tick(Session(None, "idle"), 0, True)
    assert b.tick(Session(snap(601.0)), 0, False) == []                     # another window in front
    b.tick(Session(None, "idle"), 0, True)
    s.benchmark_enabled = False
    assert b.tick(Session(snap(601.0)), 0, True) == [] and len(shown) == 4


def test_cs_is_read_from_the_game_and_my_average_from_saved_games():
    raw = {"gameData": {"gameTime": 5.0, "gameMode": "CLASSIC", "mapNumber": 11},
           "activePlayer": {"riotId": "Me#1"},
           "allPlayers": [{"riotId": "Me#1", "championName": "Graves", "team": "ORDER", "scores": {"creepScore": 37}}]}
    assert parse_snapshot(raw).players[0].cs == 37

    def rec(role, cs10):
        return Record(game_id=1, created="", queue_id=420, champion_id=1, champion="x", role=role, win=True,
                      minutes=30, kills=0, deaths=0, assists=0, cs_min=6, vision_min=1, kp=0.5, dmg_share=0.2,
                      gold10=0, early_deaths=0, ganked_deaths=0, dragons_ours=0, dragons_theirs=0,
                      lane_takedowns=None, cs10=cs10)

    records = [rec("JUNGLE", 50), rec("JUNGLE", 56), rec("JUNGLE", 62), rec("MID", 90), rec("JUNGLE", None)]
    assert average_cs(records, "JUNGLE", 600.0) == 56 and average_cs(records, "MID", 600.0) is None
    assert average_cs(records, "JUNGLE", 1200.0) is None and average_cs(records, "JUNGLE", 900.0) is None
