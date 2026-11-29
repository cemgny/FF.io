from pathlib import Path

from lolhelper.champselect.ddragon import StaticData

FIX = Path(__file__).parent / "fixtures" / "ddragon"


class FakeFetch:
    """Serves fixture files by URL suffix; offline=True simulates no network."""

    def __init__(self, offline=False):
        self.offline, self.calls = offline, []

    def __call__(self, url):
        self.calls.append(url)
        if self.offline:
            return None
        name = url.rsplit("/", 1)[-1]
        p = FIX / name
        return p.read_bytes() if p.exists() else None


def test_loads_from_fixtures_and_maps_ids(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    assert s.load() and s.version == "16.23.1"
    c = s.champion(64)
    assert (c.id, c.key, c.name) == (64, "LeeSin", "Lee Sin")
    assert s.champion_name(238) == "Zed"
    assert s.item_name(3047) and not s.item_name(3047).startswith("#")
    assert s.rune_name(8010) and s.rune_name(8000) == "Precision"
    assert s.stat_shard_name(5008) == "Adaptive Force"


def test_offline_uses_newest_cached_version(tmp_path):
    assert StaticData(tmp_path, fetch=FakeFetch()).load()
    s = StaticData(tmp_path, fetch=FakeFetch(offline=True))
    assert s.load() and s.version == "16.23.1" and s.champion_name(64) == "Lee Sin"


def test_cached_files_are_not_downloaded_again(tmp_path):
    StaticData(tmp_path, fetch=FakeFetch()).load()
    f = FakeFetch()
    StaticData(tmp_path, fetch=f).load()
    assert [u for u in f.calls if not u.endswith("versions.json")] == []


def test_unknown_ids_have_fallback_names(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    assert s.champion(99999) is None
    assert s.champion_name(99999) == "#99999"
    assert s.item_name(1) == "#1" and s.rune_name(1) == "#1"


def test_nothing_available_returns_false(tmp_path):
    assert StaticData(tmp_path, fetch=FakeFetch(offline=True)).load() is False


def test_spell_names_and_icons_from_summoner_json(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    assert s.spell_name(4) == "Flash" and s.spell_name(11) == "Smite" and s.spell_name(999) == "#999"
    assert s.spell_icon_url(4) == "https://ddragon.leagueoflegends.com/cdn/16.23.1/img/spell/SummonerFlash.png"


def test_icon_urls(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    assert s.champion_icon_url(64) == "https://ddragon.leagueoflegends.com/cdn/16.23.1/img/champion/LeeSin.png"
    assert s.item_icon_url(3071) == "https://ddragon.leagueoflegends.com/cdn/16.23.1/img/item/3071.png"
    assert s.rune_icon_url(8010).startswith("https://ddragon.leagueoflegends.com/cdn/img/perk-images/")
    assert s.rune_icon_url(8000).endswith("Precision.png")
    assert s.shard_icon_url(5008).endswith("/statmods/statmodsadaptiveforceicon.png")
    assert s.champion_icon_url(99999) is None and s.rune_icon_url(1) is None


def test_abilities_loaded_per_champion_and_cached(tmp_path):
    f = FakeFetch()
    s = StaticData(tmp_path, fetch=f)
    s.load()
    q, w, e = (s.ability("LeeSin", k) for k in "QWE")
    assert q[0] == "Sonic Wave / Resonating Strike" and q[1].endswith("/img/spell/LeeSinQOne.png")
    assert e[1].endswith("LeeSinEOne.png")
    n = len(f.calls)
    s.ability("LeeSin", "R")
    assert len(f.calls) == n
    assert s.ability("Nobody", "Q") is None


def test_rune_page_validation(tmp_path):
    from lolhelper.champselect.stats import RunePage

    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    good = RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001))
    assert s.rune_page_valid(good)
    assert not s.rune_page_valid(RunePage(8000, 8300, (8010, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 9999)))
    assert not s.rune_page_valid(RunePage(8000, 8300, (8112, 9111, 9104, 8014, 8304, 8347, 5005, 5008, 5001)))
    assert not s.rune_page_valid(RunePage(8000, 8000, (8010, 9111, 9104, 8014, 9111, 8014, 5005, 5008, 5001)))


def test_champion_id_for_key(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    assert s.champion_id_for_key("LeeSin") == 64 and s.champion_id_for_key("leesin") == 64
    assert s.champion_id_for_key("Nobody") is None


def test_champion_profile_and_item_tags(tmp_path):
    s = StaticData(tmp_path, fetch=FakeFetch())
    s.load()
    attack, magic, tags = s.champion_profile(238)  # Zed
    assert attack > magic and "Assassin" in tags
    assert s.champion_profile(99999) == (5, 5, ())
    assert "LifeSteal" in s.item_tags(3153) or "Damage" in s.item_tags(3071)
    assert s.item_purchasable(3033) and not s.item_purchasable(99999)
