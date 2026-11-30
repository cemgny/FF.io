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
