"""One finished match, read from the League client's match details (/lol-match-history/v1/games/{id}) and timeline
(/lol-match-history/v1/game-timelines/{id}): my line, my lane opponent, @10/@15 differences, the team gold curve,
objectives, my deaths and takedowns (with map positions), the jungle section, and notes on what went well and
what to work on, fitted to the champion (op.gg averages, matchup) and the role (role benchmarks)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..lane.geometry import lane_of

ROLE_NAME = {"TOP": "top laner", "JUNGLE": "jungler", "MID": "mid laner", "ADC": "ADC", "SUPPORT": "support"}
# Typical values for a solid Emerald+ game, per role. cs: CS per minute; vision: vision score per minute;
# kp: kill participation; dmg: share of the team's damage to champions.
ROLE_TARGETS = {
    "TOP": {"cs": 7.0, "vision": 0.8, "kp": 0.45, "dmg": 0.20},
    "JUNGLE": {"cs": 5.8, "vision": 1.3, "kp": 0.60, "dmg": 0.17},
    "MID": {"cs": 7.5, "vision": 0.8, "kp": 0.55, "dmg": 0.25},
    "ADC": {"cs": 8.0, "vision": 0.7, "kp": 0.55, "dmg": 0.25},
    "SUPPORT": {"cs": None, "vision": 2.0, "kp": 0.60, "dmg": 0.10},
}
EARLY_S = 15 * 60
DRAGON_NAMES = {"FIRE_DRAGON": "Fire", "WATER_DRAGON": "Ocean", "EARTH_DRAGON": "Mountain", "AIR_DRAGON": "Cloud",
                "HEXTECH_DRAGON": "Hextech", "CHEMTECH_DRAGON": "Chemtech", "ELDER_DRAGON": "Elder"}
MONSTERS = {"DRAGON": "dragon", "BARON_NASHOR": "baron", "RIFTHERALD": "herald", "HORDE": "grubs", "ATAKHAN": "atakhan"}


@dataclass(frozen=True)
class PlayerLine:
    participant_id: int
    champion_id: int
    team_id: int
    role: str
    kills: int
    deaths: int
    assists: int
    cs: int
    gold: int
    damage: int
    vision: int
    mitigated: int


@dataclass(frozen=True)
class Diff:
    gold: int
    cs: int
    xp: int
    level: int


@dataclass(frozen=True)
class Objective:
    time: float
    kind: str        # dragon | elder | baron | herald | grubs | atakhan | tower | inhibitor
    detail: str      # dragon element, turret tier
    ours: bool
    involved: bool   # I killed it or assisted


@dataclass(frozen=True)
class Death:
    time: float
    killer: int                     # champion id (0: a turret or a minion)
    assisters: tuple[int, ...]      # champion ids
    xy: tuple[int, int]
    by_jungler: bool                # their jungler took part


@dataclass(frozen=True)
class Takedown:
    time: float
    victim: int
    xy: tuple[int, int]
    lane: str | None                # TOP / MID / BOT, or None in the jungle
    kill: bool                      # my kill (else an assist)


@dataclass(frozen=True)
class JungleLine:
    camps: int
    own_camps: int | None           # None: the client did not split own / enemy jungle
    enemy_camps: int | None
    opponent_camps: int | None


@dataclass
class MatchReport:
    game_id: int
    queue_id: int
    game_mode: str
    duration_s: float
    created: str
    win: bool
    me: PlayerLine
    opponent: PlayerLine | None
    allies: list[PlayerLine]
    enemies: list[PlayerLine]
    kill_participation: float
    damage_share: float
    at10: Diff | None
    at15: Diff | None
    team_gold_diff: list[int]
    my_gold: list[int]
    opponent_gold: list[int]
    objectives: list[Objective]
    deaths: list[Death]
    takedowns: list[Takedown]
    jungle: JungleLine | None
    ganks: dict[str, int]
    name: str = ""                      # the player's in-game name (for the team review)
    praise: list[str] = field(default_factory=list)
    tips: list[str] = field(default_factory=list)
    cs10: int | None = None             # my CS at 10:00 and 20:00 (None: the game was shorter)
    cs20: int | None = None
    review: object | None = None        # review.Review once Claude has answered
    verdict: object | None = None       # review.Verdict: who carried, who fed (on the app owner's report)

    @property
    def minutes(self) -> float:
        return max(1.0, self.duration_s / 60)


def _role(p: dict) -> str:
    tl = p.get("timeline") or {}
    lane, role = str(tl.get("lane", "")).upper(), str(tl.get("role", "")).upper()
    if lane == "JUNGLE":
        return "JUNGLE"
    if lane == "TOP":
        return "TOP"
    if lane in ("MIDDLE", "MID"):
        return "MID"
    if lane in ("BOTTOM", "BOT"):
        return "SUPPORT" if "SUPPORT" in role else "ADC"
    return ""


def _line(p: dict) -> PlayerLine:
    s = p["stats"]
    return PlayerLine(int(p["participantId"]), int(p["championId"]), int(p["teamId"]), _role(p), int(s["kills"]),
                      int(s["deaths"]), int(s["assists"]), int(s["totalMinionsKilled"]) + int(s["neutralMinionsKilled"]),
                      int(s["goldEarned"]), int(s["totalDamageDealtToChampions"]), int(s.get("visionScore", 0)),
                      int(s.get("damageSelfMitigated", 0)))


def _frame(timeline: dict, minute: int, pid: int) -> dict | None:
    frames = timeline.get("frames") or []
    if minute >= len(frames):
        return None
    return (frames[minute].get("participantFrames") or {}).get(str(pid))


def _cs_at(timeline: dict, minute: int, pid: int) -> int | None:
    f = _frame(timeline, minute, pid)
    return None if f is None else int(f.get("minionsKilled", 0)) + int(f.get("jungleMinionsKilled", 0))


def _diff(timeline: dict, minute: int, me: int, opp: int) -> Diff | None:
    a, b = _frame(timeline, minute, me), _frame(timeline, minute, opp)
    if a is None or b is None:
        return None
    cs = lambda f: int(f.get("minionsKilled", 0)) + int(f.get("jungleMinionsKilled", 0))  # noqa: E731
    return Diff(int(a["totalGold"]) - int(b["totalGold"]), cs(a) - cs(b), int(a["xp"]) - int(b["xp"]),
                int(a["level"]) - int(b["level"]))


def _xy(e: dict) -> tuple[int, int]:
    pos = e.get("position") or {}
    return int(pos.get("x", 0)), int(pos.get("y", 0))


def player_names(game: dict) -> dict[int, str]:
    return {int(i["participantId"]): str((i.get("player") or {}).get("gameName") or "")
            for i in game.get("participantIdentities", [])}


def build_report(game: dict, timeline: dict, puuid: str, info=None) -> MatchReport | None:
    """info (optional) knows champions: name(id), tags(id), avg_kda(id, role), matchup(id, role, opp_id) -> my win
    rate. Without it the notes stay generic. None when `puuid` did not play this game."""
    pid = participant_id(game, puuid)
    return None if pid is None else build_report_for(game, timeline, pid, info)


def participant_id(game: dict, puuid: str) -> int | None:
    """Which participant `puuid` was in this game (None when they did not play it)."""
    pid = next((i["participantId"] for i in game.get("participantIdentities", [])
                if (i.get("player") or {}).get("puuid") == puuid), None)
    return None if pid is None else int(pid)


def build_all(game: dict, timeline: dict, info=None) -> dict[int, MatchReport]:
    """A report for every player of the game (the team review): participant id -> report."""
    out = {}
    for p in game.get("participants", []):
        r = build_report_for(game, timeline, int(p["participantId"]), info)
        if r is not None:
            out[r.me.participant_id] = r
    return out


def build_report_for(game: dict, timeline: dict, pid: int, info=None) -> MatchReport | None:
    """The report from the point of view of participant `pid`."""
    lines = {p["participantId"]: _line(p) for p in game["participants"]}
    if pid not in lines:
        return None
    me = lines[pid]
    allies = [ln for ln in lines.values() if ln.team_id == me.team_id]
    enemies = [ln for ln in lines.values() if ln.team_id != me.team_id]
    opponent = next((ln for ln in enemies if ln.role and ln.role == me.role), None)
    champ = {ln.participant_id: ln.champion_id for ln in lines.values()}
    team_of = {ln.participant_id: ln.team_id for ln in lines.values()}
    their_jungler = next((ln.participant_id for ln in enemies if ln.role == "JUNGLE"), None)

    team_kills = sum(ln.kills for ln in allies)
    team_damage = sum(ln.damage for ln in allies)
    frames = timeline.get("frames") or []
    team_gold, my_gold, opp_gold = [], [], []
    for minute in range(len(frames)):
        pf = frames[minute].get("participantFrames") or {}
        gold = {int(k): int(v.get("totalGold", 0)) for k, v in pf.items()}
        team_gold.append(sum(g for p, g in gold.items() if team_of.get(p) == me.team_id)
                         - sum(g for p, g in gold.items() if team_of.get(p) not in (None, me.team_id)))
        my_gold.append(gold.get(pid, 0))
        opp_gold.append(gold.get(opponent.participant_id, 0) if opponent else 0)

    objectives, deaths, takedowns = [], [], []
    for f in frames:
        for e in f.get("events") or []:
            t = float(e.get("timestamp", 0)) / 1000
            if e.get("type") == "CHAMPION_KILL":
                involved = {e.get("killerId"), *e.get("assistingParticipantIds", [])}
                if e.get("victimId") == pid:
                    deaths.append(Death(t, champ.get(e.get("killerId"), 0),
                                        tuple(champ[a] for a in e.get("assistingParticipantIds", []) if a in champ),
                                        _xy(e), their_jungler is not None and their_jungler in involved))
                elif pid in involved:
                    xy = _xy(e)
                    takedowns.append(Takedown(t, champ.get(e.get("victimId"), 0), xy, lane_of(xy),
                                              e.get("killerId") == pid))
            elif e.get("type") == "ELITE_MONSTER_KILL":
                kind = MONSTERS.get(str(e.get("monsterType")), str(e.get("monsterType", "")).lower())
                sub = str(e.get("monsterSubType", ""))
                if sub == "ELDER_DRAGON":
                    kind = "elder"
                killer_team = team_of.get(e.get("killerId")) or int(e.get("killerTeamId", 0) or 0)
                involved = pid == e.get("killerId") or pid in e.get("assistingParticipantIds", [])
                objectives.append(Objective(t, kind, DRAGON_NAMES.get(sub, ""), killer_team == me.team_id, involved))
            elif e.get("type") == "BUILDING_KILL":
                kind = "inhibitor" if "INHIBITOR" in str(e.get("buildingType")) else "tower"
                tier = str(e.get("towerType", "")).replace("_TURRET", "").title()
                involved = pid == e.get("killerId") or pid in e.get("assistingParticipantIds", [])
                objectives.append(Objective(t, kind, tier, int(e.get("teamId", 0)) != me.team_id, involved))
    objectives.sort(key=lambda o: o.time)

    jungle = None
    ganks: dict[str, int] = {}
    if me.role == "JUNGLE":
        s = next(p["stats"] for p in game["participants"] if p["participantId"] == pid)
        own, enemy = int(s.get("neutralMinionsKilledTeamJungle", 0)), int(s.get("neutralMinionsKilledEnemyJungle", 0))
        split = own + enemy > 0
        opp_stats = next((p["stats"] for p in game["participants"]
                          if opponent and p["participantId"] == opponent.participant_id), None)
        jungle = JungleLine(int(s.get("neutralMinionsKilled", 0)), own if split else None, enemy if split else None,
                            int(opp_stats.get("neutralMinionsKilled", 0)) if opp_stats else None)
        for td in takedowns:
            if td.time < EARLY_S and td.lane:
                ganks[td.lane] = ganks.get(td.lane, 0) + 1

    report = MatchReport(
        game_id=int(game.get("gameId", 0)), queue_id=int(game.get("queueId", 0)), game_mode=str(game.get("gameMode", "")),
        duration_s=float(game.get("gameDuration", 0)), created=str(game.get("gameCreationDate", "")),
        win=next(p["stats"]["win"] for p in game["participants"] if p["participantId"] == pid) in (True, "Win"),
        me=me, opponent=opponent, allies=allies, enemies=enemies,
        kill_participation=(me.kills + me.assists) / team_kills if team_kills else 0.0,
        damage_share=me.damage / team_damage if team_damage else 0.0,
        at10=_diff(timeline, 10, pid, opponent.participant_id) if opponent else None,
        at15=_diff(timeline, 15, pid, opponent.participant_id) if opponent else None,
        team_gold_diff=team_gold, my_gold=my_gold, opponent_gold=opp_gold,
        objectives=objectives, deaths=deaths, takedowns=takedowns, jungle=jungle, ganks=ganks,
    )
    report.name = player_names(game).get(pid, "")
    report.cs10, report.cs20 = _cs_at(timeline, 10, pid), _cs_at(timeline, 20, pid)
    report.praise, report.tips = notes(report, info)
    return report


# ---- notes ----------------------------------------------------------------------------------------------

def _name(info, cid: int) -> str:
    try:
        return info.name(cid) if info else "your champion"
    except Exception:  # noqa: BLE001
        return "your champion"


def notes(r: MatchReport, info=None) -> tuple[list[str], list[str]]:
    """(what went well, what to work on), most telling first."""
    praise: list[tuple[float, str]] = []
    tips: list[tuple[float, str]] = []
    me, role = r.me, r.me.role
    target = ROLE_TARGETS.get(role, ROLE_TARGETS["MID"])
    rn = ROLE_NAME.get(role, "laner")
    a_rn = ("an " if rn[0] in "AEIOUaeiou" else "a ") + rn
    champ = _name(info, me.champion_id)
    opp = _name(info, r.opponent.champion_id) if r.opponent else "your opponent"
    kda = (me.kills + me.assists) / max(1, me.deaths)
    cs_min, vision_min = me.cs / r.minutes, me.vision / r.minutes
    tags = tuple(info.tags(me.champion_id)) if info else ()
    deals_damage = not (role == "SUPPORT" and "Mage" not in tags) and (tags[:1] != ("Tank",))

    avg = info.avg_kda(me.champion_id, role) if info else None
    if avg:
        if kda >= 1.3 * avg:
            praise.append((3, f"KDA {kda:.1f}, above the {avg:.1f} average for {champ} {rn}s"))
        elif kda <= 0.6 * avg and me.deaths >= 6:
            tips.append((3, f"{me.deaths} deaths: {champ} {rn}s average a {avg:.1f} KDA"))
    elif kda >= 4:
        praise.append((2, f"KDA {kda:.1f}"))

    if r.at10:
        if r.at10.gold >= 500 or (r.at10.cs >= 15 and r.at10.gold >= 0):
            praise.append((4, f"Ahead of {opp} at 10:00: {r.at10.gold:+d} gold, {r.at10.cs:+d} CS"))
        elif r.at10.gold <= -500 or (r.at10.cs <= -15 and r.at10.gold <= 0):
            tips.append((4, f"Behind {opp} at 10:00 ({r.at10.gold:+d} gold, {r.at10.cs:+d} CS): review early trades"))
    wr = info.matchup(me.champion_id, role, r.opponent.champion_id) if (info and r.opponent) else None
    if wr is not None and wr < 0.48 and r.at10 and r.at10.gold >= -200:
        praise.append((3, f"Held even in a tough matchup ({champ} wins {wr:.0%} vs {opp})"))

    if target["cs"] is not None:
        if cs_min >= target["cs"]:
            praise.append((2, f"{cs_min:.1f} CS/min, on target for {a_rn} ({target['cs']:.1f})"))
        elif cs_min < target["cs"] - 1:
            tips.append((2, f"{cs_min:.1f} CS/min: {rn}s aim for {target['cs']:.1f}"))

    if vision_min >= target["vision"]:
        praise.append((2, f"Vision {vision_min:.1f}/min, strong for {a_rn}"))
    elif vision_min < target["vision"] * 0.75:
        extra = ""
        if r.opponent and r.opponent.vision / r.minutes > vision_min + 0.3:
            extra = f" ({opp} had {r.opponent.vision / r.minutes:.1f})"
        tips.append((3, f"Vision {vision_min:.1f}/min{extra}: {rn}s aim for {target['vision']:.1f}+"))

    if r.kill_participation >= target["kp"] + 0.1:
        praise.append((2, f"In {r.kill_participation:.0%} of your team's kills"))
    elif r.kill_participation < target["kp"] - 0.15:
        tips.append((2, f"In only {r.kill_participation:.0%} of team kills: join more fights"))

    if deals_damage:
        if r.damage_share >= target["dmg"] + 0.05:
            praise.append((2, f"{r.damage_share:.0%} of your team's damage"))
        elif r.damage_share < target["dmg"] - 0.07:
            tips.append((1, f"Only {r.damage_share:.0%} of team damage for {a_rn}"))
    elif me.mitigated >= 20000:
        praise.append((1, f"Soaked {me.mitigated // 1000}k damage for your team"))

    early_deaths = [d for d in r.deaths if d.time < EARLY_S]
    ganked = [d for d in early_deaths if d.by_jungler]
    if role != "JUNGLE" and len(ganked) >= 2:
        tips.append((4, f"Died to {len(ganked)} ganks before 15:00: ward the river, track their jungler"))
    elif role == "JUNGLE" and len(early_deaths) >= 2:
        tips.append((3, f"{len(early_deaths)} deaths before 15:00: check where their jungler was"))
    if me.deaths <= 2 and r.minutes >= 20:
        praise.append((2, f"Only {me.deaths} deaths in {r.minutes:.0f} minutes"))

    if role == "JUNGLE":
        lanes = sum(r.ganks.values())
        if lanes >= 3:
            spread = ", ".join(f"{k.lower()} {v}" for k, v in sorted(r.ganks.items()))
            praise.append((3, f"{lanes} lane takedowns before 15:00 ({spread})"))
        elif lanes == 0:
            tips.append((3, "No lane takedowns before 15:00: look for ganks after your first clear"))
        if r.jungle and r.jungle.enemy_camps:
            praise.append((1, f"Took {r.jungle.enemy_camps} enemy jungle camps"))

    dragons = [o for o in r.objectives if o.kind == "dragon"]
    ours, theirs = sum(o.ours for o in dragons), sum(not o.ours for o in dragons)
    if ours >= 3:
        praise.append((2, f"Your team took {ours} dragons"))
    elif theirs >= 3:
        tips.append((2, f"They took {theirs} dragons: set up vision a minute before each spawn"))

    praise.sort(key=lambda x: -x[0])
    tips.sort(key=lambda x: -x[0])
    return [t for _, t in praise], [t for _, t in tips]
