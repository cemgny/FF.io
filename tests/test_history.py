import dataclasses

from lolhelper.postgame.history import HistoryStore, Record, habits, record_from, render_trends
from lolhelper.postgame.report import build_report
from tests.test_postgame_controller import GAME, NEW, TIMELINE, FakeLcu, make
from tests.test_postgame_report import Info


def rec(i, **kw):
    base = dict(game_id=i, created=f"2026-12-{i:02d}T20:00", queue_id=420, champion_id=64, champion="Lee Sin",
                role="JUNGLE", win=i % 2 == 0, minutes=30.0, kills=5, deaths=4, assists=8, cs_min=5.9, vision_min=1.4,
                kp=0.6, dmg_share=0.18, gold10=0, early_deaths=0, ganked_deaths=0, dragons_ours=2, dragons_theirs=1,
                lane_takedowns=2, page="")
    return Record(**{**base, **kw})


def test_a_report_becomes_a_record_and_survives_the_disk(tmp_path):
    report = build_report(GAME, TIMELINE, "puuid-me", Info())
    r = record_from(report, Info(), "page.html")
    assert r.game_id == NEW and r.champion == "Morgana" and r.page == "page.html" and r.minutes > 10
    assert r.cs_min == round(report.me.cs / report.minutes, 2)
    store = HistoryStore(tmp_path / "history")
    store.save(r)
    store.save(dataclasses.replace(r, page=""))            # a later backfill never drops the link
    assert store.has(NEW) and store.load() == [r]
    (tmp_path / "history" / "bad.json").write_text("{", encoding="utf-8")
    assert store.load() == [r]


def test_the_newest_games_come_first_and_only_the_last_ones_count(tmp_path):
    store = HistoryStore(tmp_path)
    for i in range(1, 26):
        store.save(rec(i))
    assert [r.game_id for r in store.load(20)] == list(range(25, 5, -1))


def test_habits_are_what_happens_in_many_of_the_games():
    games = [rec(i, cs_min=4.2, deaths=8, early_deaths=3) for i in range(1, 7)] + [rec(i) for i in range(7, 11)]
    work, good = habits(games)
    texts = [h.text for h in work]
    assert any(t.startswith("Low CS per minute") for t in texts) and any(t.startswith("7 or more deaths") for t in texts)
    low = next(h for h in work if h.text.startswith("Low CS"))
    assert (low.games, low.of) == (6, 10)
    assert any(h.text == "Vision score on target" for h in good)
    assert habits([rec(1, deaths=9), rec(2, deaths=9)]) == ([], [])          # two games are not a habit
    assert not any("ganks" in h.text for h in habits([rec(i, ganked_deaths=3) for i in range(1, 6)])[0])   # a jungler
    laner = [rec(i, role="MID", ganked_deaths=2, early_deaths=2, lane_takedowns=None, cs_min=7.6) for i in range(1, 6)]
    assert any("ganks" in h.text for h in habits(laner)[0])


def test_the_page_lists_habits_champions_and_links_to_saved_reports():
    games = [rec(i, cs_min=4.2, page="a.html" if i == 3 else "") for i in range(1, 6)]
    page = render_trends(games)
    assert "Last 5 games" in page and "Low CS per minute" in page and "5 of 5" in page
    assert "<a href='a.html'>Lee Sin</a>" in page and "By champion" in page
    assert "No games yet" in render_trends([])


def test_each_reported_game_is_saved_and_trends_backfill_from_the_client(tmp_path):
    c, panel, opened = make(tmp_path, FakeLcu(after=1))
    c.on_lcu("InProgress", None)
    c.on_lcu("WaitingForStats", None)
    saved = c.history.load()
    assert [r.game_id for r in saved] == [NEW] and saved[0].page == panel.shown[0][1].name

    c2, _, opened2 = make(tmp_path / "fresh", FakeLcu())     # nothing saved yet: the client's list fills it in
    c2.open_trends()
    assert [r.game_id for r in c2.history.load()] == [NEW]
    assert opened2 and opened2[0].name == "trends.html" and "Morgana" in opened2[0].read_text("utf-8")
    assert c2.last_report() is None                           # the trends page is not a game report
