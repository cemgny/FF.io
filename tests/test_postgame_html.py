import re

from lolhelper.postgame.html import render_html
from lolhelper.postgame.report import build_report
from tests.test_postgame_report import GAME, TIMELINE, Info


class HtmlInfo(Info):
    map_url = "https://example.invalid/map11.png"

    def icon_url(self, cid):
        return f"https://example.invalid/champion/{cid}.png"


def page(who="puuid-me"):
    r = build_report(GAME, TIMELINE, who, HtmlInfo())
    return r, render_html(r, HtmlInfo())


def test_header_stats_and_both_note_lists():
    r, html = page()
    assert html.startswith("<!doctype html>") and "<title>" in html
    assert "VICTORY" in html and "Morgana" in html and "Support" in html and "29:05" in html
    assert "Ranked Solo/Duo" in html
    assert "What went well" in html and "What to work on" in html
    for note in r.praise + r.tips:
        assert note.replace("'", "&#x27;") in html


def test_gold_graph_has_a_point_per_minute():
    r, html = page()
    points = re.search(r'<polyline class="gold"[^>]*points="([^"]+)"', html).group(1).split()
    assert len(points) == len(r.team_gold_diff)


def test_map_marks_every_death_and_takedown():
    r, html = page()
    assert html.count('class="death"') == len(r.deaths)
    assert html.count('class="takedown"') == len(r.takedowns)
    assert HtmlInfo.map_url in html


def test_jungle_section_only_for_junglers():
    _, support = page()
    _, jungler = page("puuid-7")
    assert "Gank map" not in support and "Gank map" in jungler


def test_text_is_escaped():
    r, _ = page()
    r.praise.append("<script>alert(1)</script>")
    html = render_html(r, HtmlInfo())
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html
