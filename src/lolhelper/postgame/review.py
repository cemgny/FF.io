"""Every player's game reviewed by Claude after it ends, with the one thing each should fix.

Nothing is sent from the app itself: it runs the Claude Code program already installed and signed in on this PC
(`claude -p`), so the review uses that account's own allowance. No key is stored here, no player names leave the
PC (champions and roles only), and it only ever runs after a game has ended.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .history import Record, habits
from .report import MatchReport

log = logging.getLogger(__name__)

TIMEOUT_S = 480
MAX_LEN = 600           # per field: a note, not an essay
MAX_POINTS = 4          # per list
SYSTEM = (
    "You are a League of Legends coach reviewing one finished game from its numbers and event list. "
    "You cannot see the replay: reason only from the data given, and never invent an event or a number. "
    "Write a review for every player in the data, judged against their own role and champion. "
    "Be concrete: name times, places and champions from the data. Be fair: say what was good as plainly as "
    "what was not. For the player marked is_me, prefer a fix that also shows in recent_games. "
    "Also give the verdict on the whole game: who carried and who fed (the player who cost their team the "
    "most; in a clean game, simply the weakest one), each with the numbers that prove it. "
    "Tone: a friend roasting the lobby after the game. Light gamer banter and teasing are welcome in the "
    "headline, the titles and the summaries; the evidence stays exact and the advice stays useful. Tease the "
    "play, never the person: no slurs, nothing about anyone's real life, nothing cruel. "
    'Answer with one JSON object and nothing else: {"verdict": {"headline": "...", "carried": 1, '
    '"carried_why": "...", "fed": 2, "fed_why": "..."}, "players": [{"id": 1, "title": "...", "summary": "...", '
    '"did_well": ["..."], "to_fix": ["..."], "fix": "...", "why": "...", "next_game": "..."}]}. '
    "headline: the game in one teasing sentence. carried and fed: player ids from the data. "
    "id: the player's id from the data. title: a teasing nickname of two to five words earned this game. summary: how their game went, two or three sentences. "
    "did_well and to_fix: two to four points each, one sentence per point, each with its evidence. "
    "fix: the single change that would have mattered most, one sentence. why: the evidence for it, two "
    "sentences at most. next_game: one specific thing to do next game, one sentence. Plain English, no markdown."
)


@dataclass(frozen=True)
class Review:
    fix: str
    why: str
    next_game: str
    summary: str = ""
    did_well: tuple[str, ...] = ()
    to_fix: tuple[str, ...] = ()
    title: str = ""             # a teasing nickname earned this game


@dataclass(frozen=True)
class Verdict:
    headline: str
    carried: int | None         # participant ids
    carried_why: str
    fed: int | None
    fed_why: str


@dataclass(frozen=True)
class GameReview:
    players: dict               # participant id -> Review
    verdict: Verdict | None = None

    def __bool__(self) -> bool:
        return bool(self.players)


def desktop_claude(appdata: str | None = None) -> str | None:
    """The Claude Code that the Claude desktop app keeps for itself: the newest version it has downloaded.
    Its folder is the app's own business and may move; whether it counts as signed in outside the app is not
    known either. A fallback, nothing more."""
    base = appdata if appdata is not None else os.environ.get("APPDATA", "")
    root = Path(base) / "Claude" / "claude-code" if base else None
    if root is None or not root.is_dir():
        return None

    def version(path: Path) -> tuple[int, ...]:
        return tuple(int(n) for n in re.findall(r"\d+", path.name))

    try:
        for folder in sorted((d for d in root.iterdir() if d.is_dir()), key=version, reverse=True):
            found = sorted(folder.glob("*/claude.exe")) + sorted(folder.glob("claude.exe"))
            if found:
                return str(found[0])
    except OSError:
        pass
    return None


def find_claude(which: Callable[[str], str | None] = shutil.which,
                desktop: Callable[[], str | None] = desktop_claude) -> str | None:
    """The Claude Code program (the user signs in to it themselves): the installed one, else the desktop app's."""
    return which("claude") or desktop()


def _clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def _place(xy: tuple[int, int]) -> str:
    """A rough, readable place on Summoner's Rift (15000 units square, blue base bottom left)."""
    x, y = xy
    if x + y < 7000:
        return "blue base"
    if x + y > 23000:
        return "red base"
    d = y - x
    if d > 5500:
        return "top lane"
    if d < -5500:
        return "bot lane"
    if abs(d) < 1300:
        return "mid lane"
    if abs(x + y - 15000) < 1700:
        return "top river" if d > 0 else "bot river"
    side = "blue" if x + y < 15000 else "red"
    return f"{side} {'top' if d > 0 else 'bot'} jungle"


def _side(team_id: int) -> str:
    return "blue" if team_id == 100 else "red"


def player_facts(r: MatchReport, info=None) -> dict:
    """One player's game: their numbers, their opponent, where and when they died and scored."""
    name = lambda cid: (info.name(cid) if info else f"#{cid}") if cid else "turret or minions"  # noqa: E731
    me = r.me
    out = {
        "id": me.participant_id, "side": _side(me.team_id), "champion": name(me.champion_id), "role": me.role,
        "kda": f"{me.kills}/{me.deaths}/{me.assists}", "cs": me.cs, "cs_per_min": round(me.cs / r.minutes, 1),
        "gold": me.gold, "damage": me.damage, "damage_share": round(r.damage_share, 2),
        "kill_participation": round(r.kill_participation, 2), "vision": me.vision,
        "vision_per_min": round(me.vision / r.minutes, 1),
        "deaths": [{"time": _clock(d.time), "where": _place(d.xy), "killer": name(d.killer),
                    "assisted_by": [name(c) for c in d.assisters], "enemy_jungler_there": d.by_jungler}
                   for d in r.deaths],
        "takedowns": [{"time": _clock(t.time), "where": _place(t.xy), "victim": name(t.victim), "kill": t.kill}
                      for t in r.takedowns],
        "objectives_joined": [f"{_clock(o.time)} {o.detail} {o.kind}".replace("  ", " ") for o in r.objectives
                              if o.involved],
        "rule_based_notes": {"went_well": r.praise, "to_work_on": r.tips},
    }
    if r.opponent:
        out["lane_opponent"] = name(r.opponent.champion_id)
    for label, diff in (("vs_opponent_at_10", r.at10), ("vs_opponent_at_15", r.at15)):
        if diff:
            out[label] = {"gold": diff.gold, "cs": diff.cs, "xp": diff.xp, "level": diff.level}
    if r.jungle:
        out["jungle"] = {"camps": r.jungle.camps, "enemy_camps_taken": r.jungle.enemy_camps,
                         "opponent_camps": r.jungle.opponent_camps, "lane_takedowns_before_15": r.ganks}
    return out


def facts(r: MatchReport, info=None, records: list[Record] | None = None, players: dict | None = None) -> dict:
    """What Claude is given: the game once, then every player in it (`r` is the one this app belongs to), and
    what repeats over that player's recent games. Champions and roles only: no player names."""
    players = dict(players or {})
    players[r.me.participant_id] = r
    mine = _side(r.me.team_id)
    theirs = "red" if mine == "blue" else "blue"
    people = []
    for pid in sorted(players):
        one = player_facts(players[pid], info)
        if pid == r.me.participant_id:
            one["is_me"] = True
        people.append(one)
    out = {
        "game": {"winner": mine if r.win else theirs, "length": _clock(r.duration_s),
                 "objectives": [{"time": _clock(o.time), "what": f"{o.detail} {o.kind}".strip(),
                                 "taken_by": mine if o.ours else theirs} for o in r.objectives],
                 f"{mine}_gold_lead_every_5_min": r.team_gold_diff[::5]},
        "players": people,
    }
    if records:
        work, good = habits(records)
        out["recent_games"] = {
            "of_player": r.me.participant_id, "count": len(records), "wins": sum(x.win for x in records),
            "repeating_problems": [f"{h.games} of {h.of}: {h.text}" for h in work],
            "repeating_strengths": [f"{h.games} of {h.of}: {h.text}" for h in good]}
    return out


def build_prompt(r: MatchReport, info=None, records: list[Record] | None = None, players: dict | None = None) -> str:
    return "Review this game.\n\n" + json.dumps(facts(r, info, records, players), separators=(",", ":"))


def _text(value) -> str:
    return " ".join(str(value or "").split())[:MAX_LEN]


def _points(value) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return ()
    return tuple(t for t in (_text(v) for v in value) if t)[:MAX_POINTS]


def _review(data) -> Review | None:
    if not isinstance(data, dict):
        return None
    review = Review(_text(data.get("fix")), _text(data.get("why")), _text(data.get("next_game")),
                    _text(data.get("summary")), _points(data.get("did_well")), _points(data.get("to_fix")),
                    _text(data.get("title"))[:60])
    return review if (review.fix or review.summary) else None


def _pid(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _verdict(data, known) -> Verdict | None:
    if not isinstance(data, dict):
        return None
    carried, fed = (p if p in known else None for p in (_pid(data.get("carried")), _pid(data.get("fed"))))
    v = Verdict(_text(data.get("headline")), carried, _text(data.get("carried_why")) if carried else "",
                fed, _text(data.get("fed_why")) if fed else "")
    return v if (v.headline or v.carried or v.fed) else None


def parse(text: str) -> GameReview:
    """Claude's answer: the reviews by player id and the verdict, from the JSON object wherever it sits."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return GameReview({})
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return GameReview({})
    rows = data.get("players") if isinstance(data, dict) else None
    out: dict[int, Review] = {}
    for row in rows if isinstance(rows, list) else ():
        review = _review(row)
        try:
            pid = int(row["id"])
        except (KeyError, TypeError, ValueError):
            continue
        if review is not None:
            out[pid] = review
    return GameReview(out, _verdict(data.get("verdict"), set(out)) if out else None)


def with_language(system: str, language: str = "") -> str:
    """A brief with the answer language added (the JSON keys stay as they are)."""
    language = " ".join(str(language or "").split())[:40]
    if not language or language.lower() == "english":
        return system
    return (system + f" Write every text value in {language}, the way League players who speak {language} talk "
            "to each other after a game, slang included. Keep champion, item and objective names as they are in "
            "the data, and keep the JSON keys in English.")


def system_prompt(language: str = "") -> str:
    """The coach's brief for the post-game review."""
    return with_language(SYSTEM, language)


def command(exe: str, model: str = "", language: str = "", system: str | None = None) -> list[str]:
    """No tools, no MCP servers, no saved session: one question, one answer."""
    cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
           "--effort", "low",        # a write-up from given numbers: long thinking only makes the wait longer
           "--system-prompt", system if system is not None else system_prompt(language)]
    return cmd + (["--model", model] if model else [])


def run_claude(prompt: str, exe: str, system: str, model: str = "", run=subprocess.run,
               timeout: float = TIMEOUT_S) -> str | None:
    """Claude Code's answer text to one question, or None when it could not be had."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        done = run(command(exe, model, system=system), input=prompt, capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=timeout, cwd=tempfile.gettempdir(),
                   creationflags=flags)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("claude: could not run Claude Code (%s)", str(e)[:200])
        return None
    if done.returncode != 0:
        log.warning("claude: Claude Code exited with %s: %s", done.returncode, (done.stderr or "")[:300])
        return None
    try:
        body = json.loads(done.stdout)
        if body.get("is_error"):
            log.warning("claude: %s", str(body.get("result"))[:300])
            return None
        return str(body.get("result") or "")
    except (ValueError, AttributeError):
        return done.stdout or ""


def ask(prompt: str, exe: str, model: str = "", run=subprocess.run,
        timeout: float = TIMEOUT_S, language: str = "") -> GameReview:
    text = run_claude(prompt, exe, system_prompt(language), model, run, timeout)
    reviews = parse(text) if text is not None else GameReview({})
    if not reviews and text is not None:
        log.warning("claude review: no usable answer")
    return reviews


def review_game(r: MatchReport, info=None, records: list[Record] | None = None, model: str = "",
                players: dict | None = None, which=shutil.which, run=subprocess.run,
                desktop=desktop_claude, language: str = "") -> GameReview:
    """A review for every player in `players` (participant id -> report; `r` alone without it), by player id."""
    exe = find_claude(which, desktop)
    if exe is None:
        log.info("claude review: neither Claude Code nor the Claude desktop app was found")
        return GameReview({})
    log.info("claude review: asking %s", exe)
    known = set(players or {}) | {r.me.participant_id}
    got = ask(build_prompt(r, info, records, players), exe, model, run, language=language)
    kept = {pid: v for pid, v in got.players.items() if pid in known}
    v = got.verdict
    if v is not None:
        v = Verdict(v.headline, v.carried if v.carried in kept else None, v.carried_why,
                    v.fed if v.fed in kept else None, v.fed_why)
    return GameReview(kept, v if kept else None)
