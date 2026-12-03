"""Two champion-select reads: what the team is missing, and which champions are worth a ban.

Team notes come from Data Dragon's own champion classes (Tank, Mage, Marksman, ...) and attack/magic ratings: a
rough but honest picture. There is no crowd-control data there, so nothing is said about CC.
Ban suggestions come from op.gg matchups: the champions that beat the ones this player plays most.
"""

from __future__ import annotations

from dataclasses import dataclass

MIN_TEAM = 3              # say nothing before this many picks are known
POOL_SIZE = 4             # most-played champions of the role that count
MIN_POOL_ROLE_RATE = 0.1  # a mastery champion counts for a role it is actually played in
BANS = 3
INTENT_WEIGHT = 2.0       # the champion being hovered matters most


@dataclass(frozen=True)
class Ban:
    champion_id: int      # ban this
    versus_id: int        # because it beats this champion of yours
    win_rate: float       # how often it wins that matchup
    games: int


def damage_type(profile: tuple[int, int, tuple[str, ...]]) -> str:
    """"AP" or "AD", from the champion's class and its attack/magic ratings."""
    attack, magic, tags = profile
    primary = tags[0] if tags else ""
    if primary == "Mage":
        return "AP"
    if primary == "Marksman":
        return "AD"
    return "AP" if magic > attack else "AD"


# Champions with crowd control a team can count on (a stun, root, knock-up, charm, fear, taunt or suppression on a
# basic ability or ultimate). Hand-kept, by Data Dragon id: the game's data has no such field.
RELIABLE_CC = frozenset("""
Aatrox Ahri Alistar Amumu Anivia Annie Ashe AurelionSol Azir Bard Blitzcrank Brand Braum Camille Cassiopeia Chogath
Darius Diana Elise Fiddlesticks Galio Gnar Gragas Hecarim Heimerdinger Irelia Ivern Janna JarvanIV Jax Karma Kennen
Kled LeeSin Leona Lillia Lissandra Lulu Lux Malphite Malzahar Maokai Milio Mordekaiser Morgana Nami Nautilus Neeko
Nocturne Nunu Ornn Orianna Pantheon Poppy Pyke Qiyana Rakan Rammus RekSai Rell Renata Renekton Riven Sejuani Senna
Seraphine Sett Shen Singed Sion Skarner Sona Soraka Swain Syndra TahmKench Taliyah Taric Thresh Trundle TwistedFate
Udyr Urgot Varus Veigar Velkoz Vex Vi Viego Viktor Volibear Warwick MonkeyKing Xerath XinZhao Yasuo Yone Zac Zilean
Zoe Zyra KSante Nilah Jhin Hwei Ambessa Mel Ekko Fizz Evelynn Rengar Shaco Leblanc Ryze Sylas Xayah Briar Belveth Kayn
""".split())
LITTLE_CC_TEAM = 4        # with this many picks known, a single CC champion is still "little"


def team_notes(champions, profile, key_of=None) -> tuple[str, ...]:
    """What the picks so far lack. `profile(id)` -> (attack, magic, class tags); `key_of(id)` -> Data Dragon id
    ("LeeSin"), for the crowd-control note."""
    known = [c for c in champions if c]
    champions = [c for c in champions if c]
    if profile is None or len(champions) < MIN_TEAM:
        return ()
    profiles = [profile(c) for c in champions]
    profiles = [p for p in profiles if p[2]]       # unknown champions say nothing
    if len(profiles) < MIN_TEAM:
        return ()
    notes = []
    kinds = [damage_type(p) for p in profiles]
    if "AP" not in kinds:
        notes.append("Team is all physical damage: magic damage would help")
    elif "AD" not in kinds:
        notes.append("Team is all magic damage: physical damage would help")
    tanks = sum(1 for p in profiles if "Tank" in p[2])
    fighters = sum(1 for p in profiles if "Fighter" in p[2])
    if tanks == 0 and fighters < 2:
        notes.append("No front line: a tank would help")
    if key_of is not None:
        keys = [key_of(c) for c in known]
        if all(keys):                                   # an unknown champion would make the count a guess
            with_cc = sum(1 for k in keys if k in RELIABLE_CC)
            if with_cc == 0:
                notes.append("No crowd control: a pick with a stun or knock-up would help")
            elif with_cc == 1 and len(keys) >= LITTLE_CC_TEAM:
                notes.append("Little crowd control: one more stun or knock-up would help")
    return tuple(notes)


def ban_suggestions(state, position: str, stats, pool: tuple[int, ...]) -> tuple[Ban, ...]:
    """The champions that beat this player's champions in this role most often, not yet banned or picked."""
    mine: list[tuple[int, float]] = []
    if state.my_champion:
        mine.append((state.my_champion, INTENT_WEIGHT))
    for champion in pool:
        if len(mine) >= POOL_SIZE:
            break
        if champion != state.my_champion and stats.role_rate(champion, position) >= MIN_POOL_ROLE_RATE:
            mine.append((champion, 1.0))
    taken = set(state.unavailable) | {c for c, _ in mine} | set(state.ally_champions)
    score: dict[int, float] = {}
    worst: dict[int, Ban] = {}
    for champion, weight in mine:
        # for my champion, the list is sorted by my win rate: the lowest are the matchups I lose
        for row in stats.counters_against(champion, position, limit=8):
            their_rate = 1 - row.enemy_win_rate
            if row.champion_id in taken or their_rate <= 0.5:
                continue
            score[row.champion_id] = score.get(row.champion_id, 0.0) + weight * (their_rate - 0.5)
            ban = Ban(row.champion_id, champion, their_rate, row.games)
            if row.champion_id not in worst or ban.win_rate > worst[row.champion_id].win_rate:
                worst[row.champion_id] = ban
    best = sorted(score, key=lambda c: -score[c])[:BANS]
    return tuple(worst[c] for c in best)
