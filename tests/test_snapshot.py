from lolhelper.snapshot import parse_snapshot


def test_parses_core_fields(midgame):
    s = parse_snapshot(midgame)
    assert s.game_time == 700.0 and s.current_gold == 1312.5
    assert s.active_player.champion == "Lee Sin"
    assert len(s.players) == 4


def test_smite_detected_from_raw_name_in_turkish_client(midgame):
    s = parse_snapshot(midgame)
    graves = next(p for p in s.players if p.champion == "Graves")
    ahri = next(p for p in s.players if p.champion == "Ahri")
    assert graves.has_smite and not ahri.has_smite


def test_team_of_matches_game_name_and_riot_id(midgame):
    s = parse_snapshot(midgame)
    assert s.team_of("Veli") == "CHAOS"
    assert s.team_of("veli#euw") == "CHAOS"
    assert s.team_of("Nobody") is None


def test_supported_modes(midgame):
    assert parse_snapshot(midgame).is_supported_mode
    for mode, mapnum in [("ARAM", 12), ("CHERRY", 30), ("CLASSIC", 12), ("URF", 11)]:
        midgame["gameData"].update(gameMode=mode, mapNumber=mapnum)
        assert not parse_snapshot(midgame).is_supported_mode
    midgame["gameData"].update(gameMode="PRACTICETOOL", mapNumber=11)
    assert parse_snapshot(midgame).is_supported_mode


def test_loading_screen_returns_none():
    assert parse_snapshot({}) is None
    assert parse_snapshot({"gameData": {"gameTime": 0}, "allPlayers": []}) is None


def test_old_client_without_riot_id(midgame):
    for p in midgame["allPlayers"]:
        p.pop("riotId", None)
        p.pop("riotIdGameName", None)
    midgame["activePlayer"].pop("riotId", None)
    midgame["activePlayer"]["summonerName"] = midgame["allPlayers"][0]["summonerName"]
    assert parse_snapshot(midgame).active_player is not None


def test_items_and_death_state(midgame):
    s = parse_snapshot(midgame)
    zed = next(p for p in s.players if p.champion == "Zed")
    assert zed.is_dead and zed.respawn_timer == 12.5
    assert zed.item_ids == (3142,)
    assert s.events[-1].name == "DragonKill" and s.events[-1].data["KillerName"] == "Veli"


def test_champion_key_from_raw_name(midgame):
    midgame["allPlayers"][0]["rawChampionName"] = "game_character_displayname_MonkeyKing"
    midgame["allPlayers"][0]["championName"] = "Wukong"
    assert parse_snapshot(midgame).players[0].champion_key == "MonkeyKing"


def test_champion_key_fallback_and_skin(midgame):
    p = midgame["allPlayers"][1]
    p.pop("rawChampionName", None)
    p["championName"] = "Kai'Sa"
    p["skinID"] = 7
    s = parse_snapshot(midgame).players[1]
    assert s.champion_key == "KaiSa" and s.skin_id == 7


def test_position_none_is_empty(midgame):
    midgame["allPlayers"][0]["position"] = "NONE"
    assert parse_snapshot(midgame).players[0].position == ""


def test_jungler_and_enemies(midgame):
    s = parse_snapshot(midgame)
    assert s.jungler_of("CHAOS").champion == "Graves"
    assert {p.champion for p in s.enemies_of("ORDER")} == {"Graves", "Zed"}


def test_active_player_health_and_mana(midgame):
    midgame["activePlayer"]["championStats"].update(currentHealth=450.0, maxHealth=1800.0,
                                                    resourceValue=50.0, resourceMax=200.0, resourceType="MANA")
    s = parse_snapshot(midgame)
    assert s.hp_frac == 0.25 and s.mana_frac == 0.25


def test_energy_users_have_no_mana_fraction(midgame):
    midgame["activePlayer"]["championStats"].update(resourceType="ENERGY", resourceValue=10.0, resourceMax=200.0)
    assert parse_snapshot(midgame).mana_frac is None


def test_scores_are_parsed(midgame):
    midgame["allPlayers"][2]["scores"] = {"kills": 7, "deaths": 1, "assists": 3}
    s = parse_snapshot(midgame)
    assert (s.players[2].kills, s.players[2].deaths) == (7, 1) and s.players[0].kills == 0
