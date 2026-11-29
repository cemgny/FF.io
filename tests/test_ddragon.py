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
