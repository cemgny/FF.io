from pathlib import Path

from lolhelper.postgame.panel import PostGamePanel
from lolhelper.postgame.report import build_report
from tests.test_postgame_report import GAME, TIMELINE, Info


def shown(qtbot, who="puuid-me"):
    p = PostGamePanel()
    qtbot.addWidget(p)
    r = build_report(GAME, TIMELINE, who, Info())
    p.show_report(r, Info(), Path("x.html"))
    return p, r


def test_summary_shows_result_champion_and_key_numbers(qtbot):
    p, r = shown(qtbot)
    text = p.all_text()
    assert "VICTORY" in text and "Morgana" in text and "Support" in text and "29:05" in text
    assert "2/7/21" in text and "vs Leona at 10:00" in text


def test_top_three_notes_of_each_kind(qtbot):
    p, r = shown(qtbot, "puuid-7")
    assert p.praise_lines == r.praise[:3] and p.tip_lines == r.tips[:3]


def test_full_report_button_and_close(qtbot):
    p, _ = shown(qtbot)
    p.show()
    with qtbot.waitSignal(p.open_report, timeout=1000):
        p.report_button.click()
    p.close_button.click()
    assert not p.isVisible()


def test_panel_fits_its_content(qtbot):
    p, _ = shown(qtbot)
    assert 200 < p.height() < 900


def test_team_list_for_the_group_review(qtbot):
    from lolhelper.postgame.report import build_all

    players = build_all(GAME, TIMELINE, Info())
    p = PostGamePanel()
    qtbot.addWidget(p)
    p.show_report(players[10], Info(), Path("x.html"), players)
    assert [line.split(" ")[0] for line in p.team_lines] == ["Player6", "Player7", "Player8", "Player9"]
    graves = next(line for line in p.team_lines if line.startswith("Player7"))
    assert "Graves" in graves and "15/5/11" in graves and players[7].praise[0] in graves
