"""Every finished game kept as a small record (history/<game id>.json), and what repeats across the last ones:
the habits page ("Low CS/min in 12 of 20 games"). Built from the same match details as the post-game report."""

from __future__ import annotations

import dataclasses
import json
import logging
from dataclasses import dataclass
from html import escape
from pathlib import Path

from ..fileutil import atomic_write
from .html import CSS, QUEUES, ROLE_TITLE
from .report import EARLY_S, ROLE_TARGETS, MatchReport

log = logging.getLogger(__name__)
TREND_GAMES = 20
MIN_GAMES = 3           # fewer games than this say nothing about habits
HABIT_SHARE = 0.4       # ... and a habit is something that happens in at least this share of them


@dataclass(frozen=True)
class Record:
    game_id: int
    created: str
    queue_id: int
    champion_id: int
    champion: str
    role: str
    win: bool
    minutes: float
    kills: int
    deaths: int
    assists: int
    cs_min: float
    vision_min: float
    kp: float
    dmg_share: float
    gold10: int | None        # gold difference to the lane opponent at 10:00
    early_deaths: int         # before 15:00
    ganked_deaths: int        # of those, with their jungler involved
    dragons_ours: int
    dragons_theirs: int
    lane_takedowns: int | None   # junglers: kills and assists in a lane before 15:00
    page: str = ""            # the report's file name, when one was saved
    cs10: int | None = None   # CS at 10:00 and 20:00
    cs20: int | None = None


def record_from(r: MatchReport, info=None, page: str = "") -> Record:
    try:
        name = info.name(r.me.champion_id) if info else ""
    except Exception:  # noqa: BLE001
        name = ""
    early = [d for d in r.deaths if d.time < EARLY_S]
    dragons = [o for o in r.objectives if o.kind == "dragon"]
    return Record(
        game_id=r.game_id, created=r.created, queue_id=r.queue_id, champion_id=r.me.champion_id,
        champion=name or f"#{r.me.champion_id}", role=r.me.role, win=r.win, minutes=round(r.minutes, 1),
        kills=r.me.kills, deaths=r.me.deaths, assists=r.me.assists, cs_min=round(r.me.cs / r.minutes, 2),
        vision_min=round(r.me.vision / r.minutes, 2), kp=round(r.kill_participation, 3),
        dmg_share=round(r.damage_share, 3), gold10=r.at10.gold if r.at10 else None, early_deaths=len(early),
        ganked_deaths=sum(d.by_jungler for d in early), dragons_ours=sum(o.ours for o in dragons),
        dragons_theirs=sum(not o.ours for o in dragons),
        lane_takedowns=sum(r.ganks.values()) if r.me.role == "JUNGLE" else None, page=page,
        cs10=getattr(r, "cs10", None), cs20=getattr(r, "cs20", None))


class HistoryStore:
    def __init__(self, directory: Path):
        self._dir = Path(directory)

    def has(self, game_id: int) -> bool:
        return (self._dir / f"{game_id}.json").exists()

    def save(self, record: Record) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        if not record.page and self.has(record.game_id):
            return                                    # never lose the link to a saved report
        atomic_write(self._dir / f"{record.game_id}.json",
                     json.dumps(dataclasses.asdict(record), indent=1).encode("utf-8"))

    def load(self, limit: int = TREND_GAMES) -> list[Record]:
        """The newest `limit` games, newest first."""
        names = {f.name for f in dataclasses.fields(Record)}
        out = []
        for path in self._dir.glob("*.json") if self._dir.exists() else ():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                out.append(Record(**{k: v for k, v in data.items() if k in names}))
            except (OSError, ValueError, TypeError):
                log.warning("unreadable history record %s", path.name)
        out.sort(key=lambda r: (r.created, r.game_id), reverse=True)
        return out[:limit]


def average_cs(records: list[Record], role: str, at: float) -> float | None:
    """My own average CS at 10:00 (at=600) or 20:00 in this role, over the saved games; None under 3 games."""
    field = {600.0: "cs10", 1200.0: "cs20"}.get(at)
    values = [getattr(r, field) for r in records if field and r.role == role and getattr(r, field) is not None]
    return sum(values) / len(values) if len(values) >= MIN_GAMES else None


# ---- what repeats ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Habit:
    text: str
    games: int      # how many games it happened in
    of: int         # ... out of how many it could have


def _target(r: Record) -> dict:
    return ROLE_TARGETS.get(r.role, ROLE_TARGETS["MID"])


def _avg(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def habits(records: list[Record]) -> tuple[list[Habit], list[Habit]]:
    """(what to work on, what goes well): things true in a large share of the games, most frequent first."""
    work: list[Habit] = []
    good: list[Habit] = []

    def check(pool, bad, bad_text, fine=None, fine_text=None) -> None:
        pool = list(pool)
        if len(pool) < MIN_GAMES:
            return
        for test, text, into in ((bad, bad_text, work), (fine, fine_text, good)):
            if test is None:
                continue
            hits = [r for r in pool if test(r)]
            if len(hits) / len(pool) >= HABIT_SHARE:
                into.append(Habit(text(hits, pool), len(hits), len(pool)))

    cs_games = [r for r in records if _target(r)["cs"] is not None]
    check(cs_games, lambda r: r.cs_min < _target(r)["cs"] - 1,
          lambda h, p: f"Low CS per minute (average {_avg(r.cs_min for r in p):.1f}, "
                       f"aim for {_avg(_target(r)['cs'] for r in p):.1f})",
          lambda r: r.cs_min >= _target(r)["cs"], lambda h, p: f"CS on target (average {_avg(r.cs_min for r in p):.1f}/min)")
    check(records, lambda r: r.vision_min < _target(r)["vision"] * 0.75,
          lambda h, p: f"Low vision score (average {_avg(r.vision_min for r in p):.1f}/min, "
                       f"aim for {_avg(_target(r)['vision'] for r in p):.1f}+)",
          lambda r: r.vision_min >= _target(r)["vision"], lambda h, p: "Vision score on target")
    lane_games = [r for r in records if r.gold10 is not None]
    check(lane_games, lambda r: r.gold10 <= -500,
          lambda h, p: f"Behind your opponent at 10:00 (average {_avg(r.gold10 for r in p):+.0f} gold)",
          lambda r: r.gold10 >= 500, lambda h, p: f"Ahead of your opponent at 10:00 (average {_avg(r.gold10 for r in p):+.0f} gold)")
    check(records, lambda r: r.deaths >= 7, lambda h, p: f"7 or more deaths (average {_avg(r.deaths for r in p):.1f})",
          lambda r: r.deaths <= 3, lambda h, p: "3 deaths or fewer")
    check(records, lambda r: r.early_deaths >= 2,
          lambda h, p: f"Two or more deaths before 15:00 (average {_avg(r.early_deaths for r in p):.1f})")
    check([r for r in records if r.role != "JUNGLE"], lambda r: r.ganked_deaths >= 2,
          lambda h, p: "Died to two or more ganks before 15:00: ward the river, track their jungler")
    check(records, lambda r: r.kp < _target(r)["kp"] - 0.15,
          lambda h, p: f"Low kill participation (average {_avg(r.kp for r in p):.0%})",
          lambda r: r.kp >= _target(r)["kp"] + 0.1, lambda h, p: f"High kill participation (average {_avg(r.kp for r in p):.0%})")
    check(records, lambda r: r.dragons_theirs >= 3,
          lambda h, p: "The enemy took three or more dragons: set up vision a minute before each spawn",
          lambda r: r.dragons_ours >= 3, lambda h, p: "Your team took three or more dragons")
    check([r for r in records if r.lane_takedowns is not None], lambda r: r.lane_takedowns == 0,
          lambda h, p: "No lane takedowns before 15:00: look for a gank after your first clear",
          lambda r: r.lane_takedowns >= 3, lambda h, p: "Three or more lane takedowns before 15:00")
    work.sort(key=lambda h: -h.games / h.of)
    good.sort(key=lambda h: -h.games / h.of)
    return work, good


def _kda(rs) -> float:
    rs = list(rs)
    return (sum(r.kills for r in rs) + sum(r.assists for r in rs)) / max(1, sum(r.deaths for r in rs))


def render_trends(records: list[Record]) -> str:
    n = len(records)
    out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
           "<meta name='viewport' content='width=device-width, initial-scale=1'>",
           f"<title>Feeder.io: last {n} games</title><style>{CSS}",
           ".dot{display:inline-block;width:14px;height:14px;border-radius:3px;margin-right:3px;vertical-align:middle}",
           ".dot.w{background:var(--good)}.dot.l{background:var(--bad)}",
           ".count{font:600 15px var(--num);color:var(--gold-hi);margin-right:8px;white-space:nowrap}",
           "</style></head><body><main>"]
    if not records:
        out.append("<div class='game'><h1>No games yet</h1><div class='sub'>Play a game on Summoner's Rift with the "
                   "League client open: every finished game is saved here.</div></div></main></body></html>")
        return "".join(out)
    wins = sum(r.win for r in records)
    out.append(f"<div class='game'><h1>Last {n} games</h1><div class='sub'>{wins} wins, {n - wins} losses · "
               f"{records[-1].created[:10]} to {records[0].created[:10]}</div><div style='margin-top:12px'>"
               + "".join(f"<span class='dot {'w' if r.win else 'l'}' title='{escape(r.champion)}'></span>"
                         for r in reversed(records)) + "</div></div>")
    out.append("<div class='tiles'>")
    for value, label in ((f"{wins / n:.0%}", "win rate"), (f"{_kda(records):.1f}", "KDA"),
                         (f"{_avg(r.cs_min for r in records):.1f}", "CS per minute"),
                         (f"{_avg(r.vision_min for r in records):.1f}", "vision per minute"),
                         (f"{_avg(r.kp for r in records):.0%}", "kill participation"),
                         (f"{_avg(r.deaths for r in records):.1f}", "deaths per game")):
        out.append(f"<div class='tile'><b>{value}</b><span>{label}</span></div>")
    out.append("</div>")
    work, good = habits(records)
    out.append("<div class='cols' style='margin-top:14px'>")
    for title, cls, items, empty in (("Keeps happening: work on these", "work", work,
                                      "Nothing repeats often enough to call a habit yet."),
                                     ("Keeps going well", "went", good, "Nothing stands out yet.")):
        rows = "".join(f"<li><span class='count'>{h.games} of {h.of}</span>{escape(h.text)}</li>" for h in items)
        out.append(f"<div class='box {cls}'><h2>{title}</h2><ul>{rows or f'<li>{empty}</li>'}</ul></div>")
    out.append("</div>")
    if n < MIN_GAMES:
        out.append(f"<p class='sub'>Habits need at least {MIN_GAMES} games.</p>")

    out.append("<h2>By champion</h2><div class='box'><table><tr><th>Champion</th><th class='n'>Games</th>"
               "<th class='n'>Win rate</th><th class='n'>KDA</th><th class='n'>CS/min</th></tr>")
    by: dict[str, list[Record]] = {}
    for r in records:
        by.setdefault(r.champion, []).append(r)
    for name, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        out.append(f"<tr><td>{escape(name)}</td><td class='n'>{len(rs)}</td><td class='n'>{sum(r.win for r in rs) / len(rs):.0%}</td>"
                   f"<td class='n'>{_kda(rs):.1f}</td><td class='n'>{_avg(r.cs_min for r in rs):.1f}</td></tr>")
    out.append("</table></div><h2>Games</h2><div class='box'><table><tr><th>Date</th><th>Champion</th><th>Role</th>"
               "<th>Queue</th><th>Result</th><th class='n'>K / D / A</th><th class='n'>CS/min</th>"
               "<th class='n'>Gold @10</th></tr>")
    for r in records:
        champ = f"<a href='{escape(r.page)}'>{escape(r.champion)}</a>" if r.page else escape(r.champion)
        gold = "" if r.gold10 is None else f"<span class='{'pos' if r.gold10 >= 0 else 'neg'}'>{r.gold10:+d}</span>"
        out.append(f"<tr class='teamrow'><td>{escape(r.created[:10])}</td><td>{champ}</td>"
                   f"<td>{ROLE_TITLE.get(r.role, '')}</td><td>{escape(QUEUES.get(r.queue_id, ''))}</td>"
                   f"<td class='{'win' if r.win else 'loss'}'>{'Win' if r.win else 'Loss'}</td>"
                   f"<td class='n'>{r.kills} / {r.deaths} / {r.assists}</td><td class='n'>{r.cs_min:.1f}</td>"
                   f"<td class='n'>{gold}</td></tr>")
    out.append("</table></div></main></body></html>")
    return "".join(out)
