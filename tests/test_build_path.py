from lolhelper.build.panel import BuildPanel, gold_text
from lolhelper.build.path import plan, plan_items, remaining_cost
from lolhelper.build.rules import Suggestion

# Bloodthirster-like recipe: 3072 = B.F. Sword (1038) + Vampiric Scepter (1053 = Long Sword 1036 + 550) + 1200
COST = {3072: 3400, 1038: 1300, 1053: 900, 1036: 350, 1037: 875}
FROM = {3072: (1038, 1053), 1053: (1036,)}


class Static:
    def item_cost(self, i):
        return COST.get(i, 0)

    def item_components(self, i):
        return FROM.get(i, ())

    def item_name(self, i):
        return {3072: "Bloodthirster", 1038: "B. F. Sword", 1053: "Vampiric Scepter", 1036: "Long Sword"}.get(i, f"#{i}")

    def item_icon_url(self, i):
        return f"u:{i}"

    def item_description(self, i):
        return ""


class Images:
    def local(self, url):
        return None


def test_what_is_owned_comes_off_the_price_once():
    assert remaining_cost(3072, [], Static()) == 3400
    assert remaining_cost(3072, [1038], Static()) == 2100
    assert remaining_cost(3072, [1036], Static()) == 3050                 # a Long Sword counts inside the Scepter
    assert remaining_cost(3072, [1038, 1053, 1036], Static()) == 1200     # the spare Long Sword does not


def test_the_plan_marks_parts_and_names_the_next_buy():
    p = plan(3072, [1036], 600, Static())
    assert [(q.item_id, q.cost, q.owned, q.affordable) for q in p.parts] == [(1038, 1300, False, False),
                                                                           (1053, 550, False, True)]
    assert (p.remaining, p.missing, p.next_buy) == (3050, 2450, 1053)
    assert gold_text(p, Static()) == "2,450g to go · buy Vampiric Scepter"
    poor = plan(3072, [], 400, Static())
    assert poor.next_buy == 1036 and poor.missing == 3000                 # a piece of a piece
    assert plan(3072, [], 100, Static()).next_buy is None
    rich = plan(3072, [1038, 1053], 1250, Static())
    assert (rich.missing, rich.next_buy) == (0, None) and gold_text(rich, Static()) == "Buy now · 1,200g"
    assert plan_items(3072, Static()) == [1038, 1053, 1036]


def test_the_panel_shows_the_parts_and_follows_the_gold(qtbot):
    panel = BuildPanel()
    qtbot.addWidget(panel)
    sugs = [Suggestion(3072, "Core build"), Suggestion(1037, "Core build")]
    panel.set_plan(plan(3072, [], 400, Static()))
    panel.set_suggestions(sugs, Static(), Images())
    first, second = panel.tiles
    assert len(first.part_tiles) == 2 and first.gold_label.text() == "3,000g to go · buy Long Sword"
    assert second.gold_label is None and not second.part_tiles           # only the next item gets a path
    panel.set_plan(plan(3072, [], 450, Static()))
    panel.set_suggestions(sugs, Static(), Images())
    assert panel.tiles[0] is first and first.gold_label.text() == "2,950g to go · buy Long Sword"   # same row, new figure
    panel.set_plan(plan(3072, [1038], 2200, Static()))
    panel.set_suggestions(sugs, Static(), Images())
    assert panel.tiles[0] is not first and panel.tiles[0].gold_label.text() == "Buy now · 2,100g"
