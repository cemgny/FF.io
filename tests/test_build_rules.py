import json
from pathlib import Path

import pytest

from lolhelper.build.rules import RULES_FILE, enemy_profile, load_rules, suggest
from lolhelper.champselect.ddragon import StaticData
from lolhelper.champselect.stats import Build, RunePage
from lolhelper.snapshot import Player
from tests.test_ddragon import FakeFetch

RUNES = RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001))
LEE_BUILD = Build(64, "JUNGLE", 0.5, 1000, RUNES, (4, 11), (1101,), (6692, 3071, 6333), (3047,), ())
# The same without Black Cleaver: nothing in its core shares the shop's "Last Whisper" group
NO_LAST_WHISPER = Build(64, "JUNGLE", 0.5, 1000, RUNES, (4, 11), (1101,), (6692, 6333, 3053), (3047,), ())


@pytest.fixture
def static(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    assert s.load()
    return s


@pytest.fixture
def rules():
    return load_rules(RULES_FILE)


def enemy(key, items=(), kills=0, deaths=0, name=None):
    return Player(riot_id=key, game_name=key, summoner_name=key, champion=name or key, team="CHAOS", position="",
                  level=10, is_dead=False, respawn_timer=0.0, item_ids=tuple(items), has_smite=False,
                  champion_key=key, kills=kills, deaths=deaths)


FULL_AD = (3071, 6333, 3036)   # Black Cleaver, Death's Dance, LDR: ~9k gold of AD items
ARMOR = (3075, 3143)           # Thornmail, Randuin's


def ids(sugs):
    return [s.item_id for s in sugs]


def test_early_game_is_base_build(static, rules):
    enemies = [enemy("Soraka"), enemy("Zed"), enemy("Darius")]
    sugs = suggest(64, LEE_BUILD, (), enemies, static, rules)
    assert ids(sugs) == [6692, 3047, 3071, 6333]                       # the build's boots right after the first item
    assert all(s.reason.startswith("Core build") for s in sugs if s.item_id != 3047) and "Boots" in sugs[1].reason


def test_healers_trigger_anti_heal_for_my_class(static, rules):
    enemies = [enemy("Soraka", FULL_AD), enemy("Aatrox", FULL_AD)]
    sugs = suggest(64, LEE_BUILD, (), enemies, static, rules)          # Lee Sin: AD
    assert sugs[0].item_id in (3033, 6609) and "Soraka" in sugs[0].reason
    ap = suggest(103, LEE_BUILD, (), enemies, static, rules)            # Ahri: AP
    assert ap[0].item_id == 3165
    tank = suggest(54, LEE_BUILD, (), enemies, static, rules)           # Malphite: tank
    assert tank[0].item_id == 3075


def test_heavy_ad_gives_armor_and_steelcaps(static, rules):
    enemies = [enemy("Zed", FULL_AD), enemy("Darius", FULL_AD), enemy("Jinx", FULL_AD)]
    sugs = suggest(54, LEE_BUILD, (), enemies, static, rules)           # Malphite
    assert sugs[0].item_id in (3143, 3110) and "physical" in sugs[0].reason
    assert 3047 in ids(sugs)  # Plated Steelcaps right after the first armor item (no boots owned)


def test_armor_stackers_trigger_armor_pen(static, rules):
    enemies = [enemy("Malphite", ARMOR + FULL_AD[:1]), enemy("Leona", ARMOR + FULL_AD[:1])]
    sugs = suggest(64, NO_LAST_WHISPER, (), enemies, static, rules)
    assert any(s.item_id in (3036, 6694) and "armor" in s.reason for s in sugs)


def test_fed_assassin_defensive_item(static, rules):
    enemies = [enemy("Zed", FULL_AD, kills=8, deaths=1)]
    sugs = suggest(103, LEE_BUILD, (), enemies, static, rules)          # Ahri vs fed Zed
    assert sugs[0].item_id == 3157 and "Zed" in sugs[0].reason and "8/1" in sugs[0].reason


def test_no_duplicate_group_suggestions(static, rules):
    enemies = [enemy("Soraka", FULL_AD), enemy("Aatrox", FULL_AD)]
    sugs = suggest(64, LEE_BUILD, (3033,), enemies, static, rules)      # already owns Mortal Reminder
    assert not set(ids(sugs)) & {3033, 6609}


def test_owned_items_never_suggested(static, rules):
    sugs = suggest(64, LEE_BUILD, (6692, 3071), [enemy("Zed")], static, rules)
    assert 6692 not in ids(sugs) and 3071 not in ids(sugs) and ids(sugs)[0] == 6333


def test_unknown_rule_items_are_skipped(static, tmp_path):
    data = json.loads(Path(RULES_FILE).read_text(encoding="utf-8"))
    data["items"]["anti_heal"]["ad"] = [999999, 3033]
    p = tmp_path / "rules.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    sugs = suggest(64, NO_LAST_WHISPER, (), [enemy("Soraka", FULL_AD), enemy("Aatrox", FULL_AD)], static,
                   load_rules(p))
    assert sugs[0].item_id == 3033


def test_enemy_profile_damage_share(static, rules):
    p = enemy_profile([enemy("Zed", FULL_AD), enemy("Ahri", (3165,))], static, rules)
    assert 0.5 < p.ad_share < 1.0
    assert p.healers == ()


def test_no_base_build_still_counters(static, rules):
    sugs = suggest(64, None, (), [enemy("Soraka", FULL_AD), enemy("Aatrox", FULL_AD)], static, rules)
    assert sugs and sugs[0].item_id in (3033, 6609)


ARMOR_STACKERS = [enemy("Malphite", ARMOR + ARMOR + FULL_AD), enemy("Rammus", ARMOR + ARMOR + FULL_AD)]


def test_no_counter_item_that_the_core_build_would_lock(static, rules):
    # Lee's core has Black Cleaver; Lord Dominik's / Mortal Reminder share its "Last Whisper" group, so once
    # Black Cleaver is bought the shop locks them: never suggest them next to it.
    sugs = suggest(64, LEE_BUILD, (), ARMOR_STACKERS, static, rules)
    assert not any(static.item_conflicts(s.item_id, {3071}) for s in sugs)


def test_no_suggestion_locked_by_what_i_own(static, rules):
    owned = (3053,)                                     # Sterak's Gage (Lifeline)
    build = Build(64, "JUNGLE", 0.5, 1000, RUNES, (4, 11), (1101,), (6692, 6673, 6333), (3047,), ())
    sugs = suggest(64, build, owned, [enemy("Zed"), enemy("Darius")], static, rules)
    assert 6673 not in ids(sugs)                        # Shieldbow is Lifeline too: it would be locked


# ---- boots --------------------------------------------------------------------------------------------------
def boots_in(sugs, static):
    return [s.item_id for s in sugs if "Boots" in static.item_tags(s.item_id)]


def test_boots_stay_suggested_until_a_finished_pair_is_owned(static, rules):
    enemies = [enemy("Zed"), enemy("Darius")]
    for owned in ((), (1001,), (1001, 6692)):                           # plain Boots are only the first half
        assert boots_in(suggest(64, LEE_BUILD, owned, enemies, static, rules), static) == [3047]
    assert boots_in(suggest(64, LEE_BUILD, (3047,), enemies, static, rules), static) == []
    assert boots_in(suggest(64, LEE_BUILD, (3111,), enemies, static, rules), static) == []


def test_plain_boots_do_not_lock_their_own_upgrade(static, rules, monkeypatch):
    monkeypatch.setattr(static, "item_conflicts",                       # the shop's rule: one pair of boots
                        lambda item, others: "Boots" in static.item_tags(item)
                        and any("Boots" in static.item_tags(o) for o in others if o != item))
    assert boots_in(suggest(64, LEE_BUILD, (1001,), [enemy("Zed")], static, rules), static) == [3047]


def test_boots_follow_the_enemy_team(static, rules):
    magic = [enemy("Ahri", (3165, 3157)), enemy("Lux", (3165, 3157))]
    sugs = suggest(64, LEE_BUILD, (), magic, static, rules)
    assert boots_in(sugs, static) == [3111] and "magic" in next(s.reason for s in sugs if s.item_id == 3111)


def test_no_boots_for_cassiopeia(static, rules):
    assert boots_in(suggest(69, LEE_BUILD, (), [enemy("Zed", FULL_AD)], static, rules), static) == []


def test_boots_listed_among_the_core_items_are_shown_once(static, rules):
    build = Build(64, "JUNGLE", 0.5, 1000, RUNES, (4, 11), (1101,), (3006, 6692, 6333), (3006,), ())
    assert ids(suggest(64, build, (), [enemy("Zed")], static, rules)) == [6692, 3006, 6333]
