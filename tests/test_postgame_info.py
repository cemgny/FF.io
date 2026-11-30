from lolhelper.postgame.info import ChampionInfo


class Static:
    version = "16.23.1"

    def champion_name(self, cid):
        return {25: "Morgana"}.get(cid, f"#{cid}")

    def champion_profile(self, cid):
        return (1, 8, ("Mage", "Support"))

    def champion_icon_url(self, cid):
        return f"u:champ:{cid}"


class Stats:
    def avg_kda(self, cid, role):
        return 2.5 if (cid, role) == (25, "SUPPORT") else None

    def matchup_win_rate(self, cid, role, opp):
        return 0.47 if opp == 89 else None


def test_champion_facts_for_the_report():
    info = ChampionInfo(Static(), Stats())
    assert info.name(25) == "Morgana" and info.tags(25) == ("Mage", "Support") and info.icon_url(25) == "u:champ:25"
    assert info.avg_kda(25, "SUPPORT") == 2.5 and info.matchup(25, "SUPPORT", 89) == 0.47
    assert info.map_url.endswith("/cdn/16.23.1/img/map/map11.png")


def test_without_stats_the_averages_are_unknown():
    info = ChampionInfo(Static(), None)
    assert info.avg_kda(25, "SUPPORT") is None and info.matchup(25, "SUPPORT", 89) is None


def test_a_failing_stats_service_never_breaks_the_report():
    class Broken(Stats):
        def avg_kda(self, cid, role):
            raise OSError("offline")

    assert ChampionInfo(Static(), Broken()).avg_kda(25, "SUPPORT") is None
